"""Local integration factory. No deployed app instance and no token-issuing route."""
import sqlite3
from pathlib import Path
from typing import Annotated
from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.concurrency import run_in_threadpool
from . import actions, contracts, registry, wire
from .authority import Store, fail
from .expression import expression

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "backend/ui"


def build(store: Store, *, expected_rules=None, examples=False, transport=None):
    """Requires a host-authenticated device. Unknown or missing rule profile fails closed."""
    if not examples or actions.PRIVATE:
        registry.verify(expected_rules)
    app = FastAPI(title="Bedside isolated QA", docs_url=None, redoc_url=None, openapi_url=None)
    contracts.install(app)

    @app.middleware("http")
    async def local(request: Request, call_next):
        origin = request.headers.get("origin")
        if (not request.client or request.client.host not in {"127.0.0.1", "::1", "testclient"}
                or request.url.hostname not in {"127.0.0.1", "localhost", "testserver"}
                or (origin and origin != str(request.base_url).rstrip("/"))):
            return JSONResponse({"status":"denied"}, 403, headers={"Cache-Control":"no-store"})
        return await call_next(request)

    @app.exception_handler(sqlite3.Error)
    async def unavailable(request, exc):
        return JSONResponse({"status":"unavailable"}, 503)

    def principal(authorization: Annotated[str, Header()] = "",
                  device: Annotated[str, Header(alias="X-Device")] = ""):
        prefix, space, token = authorization.partition(" ")
        if prefix != "Bearer" or not space or not token or not device:
            fail(401)
        return token, device

    Caller = Annotated[tuple, Depends(principal)]

    @app.get("/", response_class=HTMLResponse)
    def page():
        html = (UI/"review.html").read_text("utf8")
        scripts = [ROOT/"docs/prototype"/(f+".js") for f in ("safety-rules","activity-list","guard")]
        scripts.extend(UI/(f+".js") for f in ("gate","controller","review"))
        return HTMLResponse(html.replace("/*__APP__*/", "\n".join(f.read_text("utf8") for f in scripts)),
                            headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                     "script-src 'unsafe-inline'; connect-src 'self'; img-src data:; "
                                     "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})

    @app.get("/live")
    def live():
        return {"alive": True}

    @app.get("/ready")
    def ready():
        if actions.VERSION != actions.fingerprint():
            fail(503)
        with store.transaction() as db:
            db.execute("SELECT owner, balance FROM events LIMIT 0")
        return {"profile":"isolated", "production":False, "identity":"adapter-required",
                "asr":False, "model":"offline", "controlled":bool(actions.PRIVATE)}

    @app.post("/turn", response_model=wire.Ack)
    def turn(data: wire.Start, caller: Caller):
        return store.start(*caller, data.kind)

    @app.post("/interrupt", status_code=204)
    def interrupt(data: wire.Signal, caller: Caller):
        store.restrict(*caller, data)
        return Response(status_code=204)

    @app.post("/decision", response_model=wire.Decision)
    async def decide(data: wire.Input, caller: Caller):
        # Only the local substitute can run. Never send the question to a model.
        return await run_in_threadpool(store.decide, *caller, data, await expression(transport))

    @app.post("/finish", response_model=wire.Receipt)
    def finish(data: wire.Confirm, caller: Caller):
        return store.finish(*caller, data)

    @app.get("/progress", response_model=wire.Progress)
    def progress(caller: Caller):
        return store.progress(*caller)

    @app.post("/logout", status_code=204)
    def logout(caller: Caller):
        store.logout(*caller)
        return Response(status_code=204)

    return app
