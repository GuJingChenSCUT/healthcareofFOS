"""Minimal public surface. Never mount the development app, the private directory, or the catalog."""
import json
import os
import time
from collections import deque
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

import httpx
from backend._offline_fixture import ReferenceApp
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from . import contracts, actions, phrasing, voice

BASE = "/bedside-api"
SITE = "https://gujingchenscut.github.io"
RELEASE = "1.1.1-rc.1"
MAX_JSON = 8192
ORIGINS = {SITE}
for origin in os.getenv("BEDSIDE_ORIGINS", "").split(","):
    if not origin:
        continue
    parts = urlsplit(origin)
    if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password
        or origin != "https://" + parts.netloc or "*" in origin):
        raise ValueError("只接受完整 HTTPS 来源")
    ORIGINS.add(origin)


load_display = actions.load_display
present = actions.present


class Quota:
    """Per-client and global caps, one worker. Only timestamps in memory, no request bodies."""
    def __init__(self):
        self.windows = {}

    def permits(self, client, kind):
        now = time.monotonic()
        limit = {"voice": (5, 24), "action": (24, 200), "express": (35, 260)}[kind]
        if len(self.windows) > 3000:
            self.windows = {k:v for k,v in self.windows.items() if v and v[-1] > now - 60}
            if len(self.windows) > 3000:
                return False
        for who, cap in zip((client, "*"), limit):
            stamps = self.windows.setdefault((who, kind), deque())
            while stamps and stamps[0] <= now - 60:
                stamps.popleft()
            if len(stamps) >= cap:
                return False
            stamps.append(now)
        return True


@asynccontextmanager
async def lifespan(app):
    if os.environ.get("BEDSIDE_REQUIRE_PRIVATE", "1") != "0" and len(actions.PRIVATE) != 25:
        raise RuntimeError("未载入完整的专用配置，已停止提供服务")
    if os.getenv("BEDSIDE_AI") == "1" and not phrasing.enabled():
        raise RuntimeError("未配置模型密钥")
    app.state.display = load_display()
    app.state.quota = Quota()
    app.state.words = phrasing.Expression()
    app.state.asr = os.getenv("BEDSIDE_ASR") == "1" and voice.installed()
    if os.getenv("BEDSIDE_ASR") == "1" and not app.state.asr:
        raise RuntimeError("语音组件未就绪")
    async with httpx.AsyncClient(trust_env=False) as client:
        app.state.client = client
        yield


app = ReferenceApp(lifespan=lifespan, openapi_url=None, docs_url=None, redoc_url=None,
              redirect_slashes=False)
app.add_middleware(CORSMiddleware, allow_origins=sorted(ORIGINS), allow_methods=["GET","POST"],
                   allow_headers=["Content-Type","X-Bedside-Consent"], max_age=300)


def error(code):
    return JSONResponse({"detail": "请求未完成，请重试或改用本机示例。"}, status_code=code)


@app.middleware("http")
async def protect(request, call_next):
    origin = request.headers.get("origin")
    if origin and origin not in ORIGINS:
        return error(403)
    if request.method == "POST":
        kind = request.url.path.removeprefix(BASE + "/")
        if kind not in ("voice","action","express"):
            return error(404)
        consent = "audio-v1" if kind == "voice" else "trial-v1"
        if origin not in ORIGINS or request.headers.get("x-bedside-consent") != consent:
            return error(403)
        if request.url.query:
            return error(400)
        # The loopback reverse proxy must overwrite this header, never append to it.
        client = request.client.host if request.client else "unknown"
        if client in ("127.0.0.1","::1") and os.getenv("BEDSIDE_PROXY") == "1":
            client = request.headers.get("x-real-ip", client)[:64]
        if not app.state.quota.permits(client, kind):
            return error(429)
    try:
        response = await call_next(request)
    except Exception:
        return error(503)
    response.headers.update({"Cache-Control":"no-store", "X-Content-Type-Options":"nosniff",
                             "Referrer-Policy":"no-referrer", "X-Robots-Tag":"noindex"})
    return response


async def read_bytes(request, mime, limit):
    if request.headers.get("content-type","").split(";")[0].strip().lower() != mime:
        raise HTTPException(415, "不支持的格式")
    size = request.headers.get("content-length","0")
    if not size.isdigit() or len(size)>10 or int(size)>limit:
        raise HTTPException(413, "内容过长")
    data = bytearray()
    async for block in request.stream():
        if len(data) + len(block)>limit:
            raise HTTPException(413, "内容过长")
        data.extend(block)
    return bytes(data)


async def fields(request, keys):
    try:
        obj = json.loads(await read_bytes(request,"application/json",MAX_JSON))
        if (not isinstance(obj,dict) or set(obj)!=set(keys)
            or any(not isinstance(v,str) or not v.strip() for v in obj.values())):
            raise ValueError
        return {k:v.strip() for k,v in obj.items()}
    except (UnicodeError, ValueError, RecursionError):
        # Never echo a validation error containing any part of the request.
        raise HTTPException(400, "请核对输入") from None


@app.get(BASE+"/status",response_model=contracts.Status)
async def status():
    return {"release":RELEASE, "mode":"online" if actions.PRIVATE else "example",
            "voice":app.state.asr, "expression":phrasing.enabled()}


@app.post(BASE+"/action",response_model=contracts.Decision,response_model_exclude_none=True)
async def action(request:Request):
    text=(await fields(request, ["text"]))["text"]
    if len(text)>1600:
        return error(413)
    return actions.evaluate(request, text, app.state.display)


@app.post(BASE+"/express",response_model=contracts.Expression,response_model_exclude_none=True)
async def express(request:Request):
    inputs=await fields(request,["scene","style"])
    if inputs["scene"] not in phrasing.FRAMES or inputs["style"] not in ("brief","warm"):
        return error(400)
    line=await app.state.words.compose(app.state.client, inputs["scene"], inputs["style"])
    request.state.outcome = phrasing.result_kind.get()
    return {"text":line, "ai":bool(line)}


@app.post(BASE+"/voice",response_model=contracts.Transcript,response_model_exclude_none=True)
async def transcribe(request:Request):
    if not app.state.asr:
        return error(503)
    audio=await read_bytes(request,"application/octet-stream",voice.MAX_BYTES)
    try:
        text=await run_in_threadpool(voice.transcribe, audio)
        if len(text)>1600:
            return error(413)
        return {"text":text}
    except HTTPException as exc:
        return error(exc.status_code)


# Outermost middleware also covers CORS preflight and early errors.
contracts.install(app)
