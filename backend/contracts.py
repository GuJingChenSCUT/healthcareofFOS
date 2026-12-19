"""Response contracts and request receipts for the two FastAPI surfaces."""
import logging
from time import perf_counter
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Request
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, TypeAdapter


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


Text = Annotated[StrictStr, Field(min_length=1, max_length=4096)]
Label = Annotated[StrictStr, Field(min_length=1, max_length=120)]


class Source(Strict):
    label: Label
    url: str = Field(pattern=r"^https://[^\s]+$")


class Stop(Strict):
    status: Literal["urgent", "sleep"]


class Message(Strict):
    status: Literal["listen", "pause"]
    text: Text
    source: Source | None = None


class Card(Strict):
    status: Literal["card", "fallback"]
    engine: Literal["nut", "mov", "rec"]
    title: Label
    action: Label
    seconds: StrictInt = Field(ge=1, le=60)
    intro: Literal["", "先从这一件小事开始。", "选一件现在方便做的事吧。", "按自己的节奏来就好。"] | None = None


Decision = Annotated[Stop | Message | Card, Field(discriminator="status")]
decision = TypeAdapter(Decision)


class Transcript(Strict):
    text: Text


class Expression(Strict):
    text: str
    ai: bool


class Status(Strict):
    release: str
    mode: Literal["online", "example"]
    voice: bool
    expression: bool


class ChatResult(Strict):
    kind: str
    message: str
    claims: list[dict]
    sources: list[dict]
    followup: str
    provider: str | None
    model: str | None
    memo: str
    corrected_quote: str | None = None


AUDIO_SCHEMA = {"requestBody": {"required": True, "content": {
    "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}}
LOG = logging.getLogger("uvicorn.error.bedside")


AVAILABILITY = logging.getLogger("bedside.availability")
_ROUTES = {"/", "/live", "/ready", "/progress", "/ledger", "/turn", "/decision",
           "/interrupt", "/finish", "/logout", "/assessment"}


def log_unavailable(trace, path, reason, *, phase="-", sqlite_code=0, storage_ms=0):
    # One join key with the proxy. Do not copy request headers, URL, SQL or error text.
    route = path if path in _ROUTES else "other"
    AVAILABILITY.error("trace=%s route=%s http=503 reason=%s phase=%s sqlite=%d storage_ms=%.1f",
                       trace, route, reason, phase, sqlite_code, storage_ms)


def install(app):
    @app.exception_handler(RequestValidationError)
    async def bad_input(request, exc):
        return JSONResponse({"detail": "请核对输入。"}, status_code=422)

    @app.exception_handler(ResponseValidationError)
    async def bad_output(request, exc):
        request.state.failure = "response_validation"
        return JSONResponse({"detail": "结果未通过校验，已暂停。"}, status_code=503)

    @app.middleware("http")
    async def receipt(request: Request, call_next):
        trace = request.state.trace = uuid4().hex
        started = perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            request.state.failure = "application_error"
            LOG.error("trace=%s error=%s", trace, type(exc).__name__)
            response = JSONResponse({"detail": "服务暂不可用。"}, status_code=503)
        response.headers.update({"X-Request-ID": trace, "Cache-Control":"no-store",
                                 "X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer"})
        route = getattr(request.scope.get("route"), "path", "other")
        if response.status_code == 503:
            log_unavailable(trace, route, getattr(request.state, "failure", "unavailable"),
                            phase=getattr(request.state, "storage_phase", "-"),
                            sqlite_code=getattr(request.state, "sqlite_code", 0),
                            storage_ms=getattr(request.state, "storage_ms", 0))
        LOG.info("trace=%s route=%s http=%d ms=%.1f outcome=%s", trace, route, response.status_code,
                 1000*(perf_counter()-started), getattr(request.state, "outcome", "-"))
        return response
