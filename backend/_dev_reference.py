import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import httpx
from backend._offline_fixture import ReferenceApp
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict

from . import contracts
from .consultation import router as consultation
from .actions import router as actions, PRIVATE
from .model_router import ModelError, Reply, complete
from .sleep_records import router as sleep_records
from .voice import router as voice


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient() as client:
        app.state.model_client = client
        yield


app = ReferenceApp(title="床边健康顾问", lifespan=lifespan)
contracts.install(app)
app.include_router(consultation)
app.include_router(actions)
app.include_router(sleep_records)
app.include_router(voice)
PATIENT_UI = Path(__file__).resolve().parents[1] / "docs"
MESSAGES = (
    {"role": "system", "content": "你帮助患者准备就诊提问。用简体中文只写一句可直接发给医生的礼貌问句。保留原文，不添加就诊日期、检查项目、病史或治疗建议。"},
    {"role": "user", "content": "虚构出院单原文是“请择期复查”。帮我问医生，什么时候来复查，需要带什么资料？"},
)
ERROR_MESSAGES = {
    "configuration": "请核对主模型的接口地址与模型名。",
    "missing_key": "请在服务端设置 DeepSeek 密钥并重启。",
    "authentication": "鉴权失败，请核对服务端密钥。",
    "insufficient_balance": "账户可用余额不足，补充后可重新生成。",
    "forbidden": "当前账户缺少所需的模型权限。",
    "request_error": "接口拒绝了请求，请核对模型名称和接口参数。",
    "timeout": "请求超时，可以重新生成。",
    "connection": "连接失败，请检查服务端网络后重试。",
    "rate_limit": "请求达到限额，请稍后重试。",
    "server_error": "上游服务暂时不可用，请稍后重试。",
    "refused": "模型未能回答这个问题，可以换个问法。",
    "incomplete": "本次答复不完整，可以重新生成。",
    "invalid_response": "返回的数据格式异常，可以重新生成。",
}


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    example: Literal["follow_up"]


@app.get("/", include_in_schema=False)
async def preview_page():
    return RedirectResponse("/bedside/", headers={"Cache-Control": "no-store"})


@app.post("/api/preview")
async def preview(body: PreviewRequest, request: Request, response: Response) -> Reply:
    response.headers["Cache-Control"] = "no-store"
    return await complete(request.app.state.model_client, MESSAGES, max_tokens=256)


@app.exception_handler(ModelError)
async def model_error(request: Request, exc: ModelError):
    provider = "DeepSeek" if exc.provider == "deepseek" else "主模型"
    return JSONResponse(
        status_code=503 if exc.code in {"timeout", "connection", "rate_limit", "server_error"} else 502,
        content={
            "provider": exc.provider, "code": exc.code, "upstream_status": exc.status,
            "message": f"{provider} · {ERROR_MESSAGES[exc.code]}",
        },
        headers={"Cache-Control": "no-store"},
    )


@app.get("/bedside/prototype/chat-config.js", include_in_schema=False)
async def chat_config():
    primary = bool(os.getenv("PRIMARY_BASE_URL") and os.getenv("PRIMARY_MODEL"))
    enabled = primary or bool(os.getenv("DEEPSEEK_API_KEY", "").strip())
    endpoint = '"/api/chat"' if enabled else "null"
    return Response(
        f"window.BedsideActionApi = '/api/action'; window.BedsideRuleCount = {len(PRIVATE)}; window.BedsideChatEndpoint = {endpoint};\nwindow.BedsideHasPrimary = {str(primary).lower()};",
        media_type="application/javascript", headers={"Cache-Control": "no-store"},
    )


@app.get("/bedside/prototype/sleep-config.js", include_in_schema=False)
async def sleep_config():
    return Response('window.BedsideSleepApi = "/api/sleep/records";',
                    media_type="application/javascript", headers={"Cache-Control": "no-store"})


app.mount("/bedside", StaticFiles(directory=PATIENT_UI, html=True), name="bedside")
