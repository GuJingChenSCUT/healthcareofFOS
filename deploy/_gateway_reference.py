"""Retired gateway. The historical middleware is for explicit offline tests only."""
from collections import Counter
import hashlib
import os
from pathlib import Path
import re
import secrets
import time
from urllib.parse import parse_qs, urlsplit

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

LOGIN = Path(__file__).with_name("entry.html").read_text(encoding="utf-8")
COOKIE = "__Host-partner"
TTL = 12 * 3600
STATIC = {"/", "/voice.js", "/bedside/prototype/voice-config.js",
          *("/web/" + name for name in ("app.js", "ui.js", "guard.js", "pages.js", "more.js", "paper.css"))}
ROUTES = {
    "/enter": {"POST"}, "/api/logout": {"POST"}, "/api/catalog": {"GET"},
    "/api/voice/transcribe": {"POST"}, "/api/interrupt": {"POST"}, "/api/signals": {"POST"}, "/api/words": {"POST"},
    "/api/rounds": {"POST"}, "/api/state": {"GET", "DELETE"}, "/api/plan": {"PUT", "DELETE"},
}
HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": ("default-src 'none'; script-src 'self'; style-src 'self'; "
                                "img-src 'self' data:; connect-src 'self'; base-uri 'none'; "
                                "form-action 'self'; frame-ancestors 'none'"),
    # Browsers omit the origin on HTML form POST with no-referrer.
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-Robots-Tag": "noindex, nofollow, noarchive",
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
}


def reject(status, detail):
    return JSONResponse({"detail": detail}, status_code=status)


def entrance(message="", status=200):
    return HTMLResponse(LOGIN.replace("{{message}}", message), status_code=status)


class Access:
    """One process owns the short-lived sessions and per-minute request counters."""
    def __init__(self, origin, code_hash):
        url = urlsplit(origin)
        if (url.scheme != "https" or not url.hostname or "@" in url.netloc or url.netloc.endswith(":")
                or origin != "https://" + url.netloc or url.port == 0):
            raise ValueError("Set PARTNER_ORIGIN to the exact public HTTPS origin, without a path.")
        if not re.fullmatch("[a-f0-9]{64}", code_hash):
            raise ValueError("Set PARTNER_CODE_SHA256 using a random access code.")
        self.host = url.netloc.lower()
        self.origin = origin
        self.code_hash = code_hash
        self.sessions = {}
        self.counts = Counter()
        self.minute = -1

    def limited(self, ip, group, limit):
        minute = int(time.monotonic()) // 60
        if minute != self.minute:
            self.minute = minute
            self.counts.clear()
            now = time.monotonic()
            self.sessions = {k: t for k, t in self.sessions.items() if t > now}
        if len(self.counts) >= 8192:
            return True
        self.counts[ip, group] += 1
        return self.counts[ip, group] > limit

    async def handle(self, request, call_next):
        path, method, headers = request.url.path, request.method, request.headers
        if request.url.scheme != "https" or headers.get("host", "").lower() != self.host:
            return reject(403, "请从指定的 HTTPS 地址打开。")
        allowed = {"GET"} if path in STATIC else ROUTES.get(path, set())
        if re.fullmatch("/api/rounds/[a-f0-9]{32}/events", path):
            allowed = {"POST"}
        if method not in allowed:
            return reject(404, "没有这个页面。")
        ip = request.client.host if request.client else "unknown"
        if self.limited(ip, "all", 240):
            return reject(429, "访问过于频繁，请稍后再试。")
        if method != "GET":
            if headers.get("origin") != self.origin:
                return reject(403, "请在本站提交。")
            size = headers.get("content-length", "0")
            max_size = 8 * 1024 * 1024 if path == "/api/voice/transcribe" else 16384
            if not re.fullmatch("[0-9]{1,10}", size) or int(size) > max_size or "transfer-encoding" in headers:
                return reject(413, "请求过大或没有指定长度。")
        token = request.cookies.get(COOKIE, "")
        if path == "/enter":
            if self.limited(ip, "entry", 8):
                return entrance("尝试次数过多，请稍后再试。", 429)
            if headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
                return reject(415, "请使用访问码表单。")
            try:
                values = parse_qs((await request.body()).decode("ascii"), max_num_fields=1)
            except ValueError:
                return entrance("请检查访问码。", 400)
            code = values.get("code", [""])[0].strip()
            if not code or not secrets.compare_digest(hashlib.sha256(code.encode()).hexdigest(), self.code_hash):
                return entrance("访问码有误，请重新输入。", 401)
            self.sessions.pop(token, None)
            if len(self.sessions) >= 4096:
                return entrance("当前访问人数较多，请稍后重试。", 503)
            token = secrets.token_urlsafe(32)
            self.sessions[token] = time.monotonic() + TTL
            response = RedirectResponse("/", status_code=303)
            response.set_cookie(COOKIE, token, max_age=TTL, secure=True, httponly=True, samesite="strict")
            return response
        if path == "/api/logout":
            self.sessions.pop(token, None)
            response = JSONResponse({"ok": True})
            response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
            return response
        if path != "/web/paper.css" and self.sessions.get(token, 0) <= time.monotonic():
            return entrance() if path == "/" else reject(401, "请重新输入访问码。")
        if path in ("/api/signals", "/api/words", "/api/voice/transcribe"):
            if self.limited(ip, "compute", 24) or self.limited("*", "total", 90):
                return reject(429, "语音或模型请求较多，请稍后再试。")
        return await call_next(request)

    async def __call__(self, request, call_next):
        response = await self.handle(request, call_next)
        response.headers.update(HEADERS)
        return response


def create_app():
    from backend.containment import app
    return app


def attach_fixture(app):
    from backend._offline_fixture import ReferenceApp
    if not isinstance(app, ReferenceApp):
        raise TypeError("Historical fixture required")
    if not Path(os.getenv("PARTNER_DB", "")).is_absolute():
        raise ValueError("Use an absolute PARTNER_DB outside the release directory.")
    gate = Access(os.environ["PARTNER_ORIGIN"], os.environ["PARTNER_CODE_SHA256"])
    app.state.hosted = True
    app.state.gated = True
    app.middleware("http")(gate)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        return reject(422, "请核对输入或刷新页面重试。")

    return app
