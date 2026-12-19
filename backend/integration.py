"""Local integration factory. No deployed app instance and no token-issuing route."""
import json
import sqlite3
from typing import Annotated
from uuid import uuid4
from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool
from . import actions, checkin, ratings, contracts, local_help, registry, surface, wire
from .containment import HELP, legacy_request, retired_response
from .authority import ProfileUnavailable, QueueTimeout, Store, fail
from .expression import expression


def build(store: Store, *, expected_rules=None, examples=False, transport=None):
    """Requires a host-authenticated device. Unknown or missing rule profile fails closed."""
    if not examples or actions.PRIVATE:
        registry.verify(expected_rules)
        if not store.suspended():
            store.index_rules(actions.VERSION, actions.PRIVATE)
    app = FastAPI(title="Bedside isolated QA", docs_url=None, redoc_url=None, openapi_url=None)
    contracts.install(app)

    @app.middleware("http")
    async def local(request: Request, call_next):
        origin = request.headers.get("origin")
        if (not request.client or request.client.host not in {"127.0.0.1", "::1", "testclient"}
                or request.url.hostname not in {"127.0.0.1", "localhost", "testserver"}
                or (origin and origin != str(request.base_url).rstrip("/"))):
            return JSONResponse({"status":"denied"}, 403, headers={"Cache-Control":"no-store"})
        if legacy_request(request):
            result = retired_response(request)
            result.headers["X-Request-ID"] = uuid4().hex
            return result
        if store.suspended() and request.url.path != "/live":
            headers = {"Cache-Control":"no-store", "X-Request-ID":uuid4().hex,
                       "X-Content-Type-Options":"nosniff", "Referrer-Policy":"no-referrer"}
            contracts.log_unavailable(headers["X-Request-ID"], request.url.path, "suspended")
            if request.url.path == "/" and request.method in {"GET", "HEAD"}:
                return HTMLResponse(HELP, 503, headers=headers)
            return JSONResponse({"status":"suspended"}, 503, headers=headers)
        return await call_next(request)

    @app.exception_handler(ProfileUnavailable)
    async def profile_unavailable(request, exc):
        request.state.failure = exc.reason
        return JSONResponse({"detail":exc.detail}, status_code=503)

    @app.exception_handler(sqlite3.Error)
    async def unavailable(request, exc):
        # This field is only recorded with the server-generated trace id.
        request.state.sqlite_code = getattr(exc, "sqlite_errorcode", 0)
        request.state.storage_phase = getattr(exc, "store_phase", "other")
        request.state.storage_ms = getattr(exc, "store_ms", 0)
        code = request.state.sqlite_code & 255
        if isinstance(exc, QueueTimeout):
            request.state.outcome = "writer_queue_timeout"
        elif code in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
            request.state.outcome = "database_busy"
        else:
            request.state.outcome = "storage_error"
        if request.url.path in {"/turn", "/interrupt", "/logout", "/decision"}:
            caller = getattr(request.state, "caller", None)
            if caller:
                try:
                    if await run_in_threadpool(store.stop_on_failed_revoke, *caller):
                        request.state.outcome += "_suspended"
                except OSError:
                    request.state.outcome += "_volatile_stop"
        request.state.failure = request.state.outcome
        return JSONResponse({"status":"unavailable"}, 503)

    def principal(request: Request, authorization: Annotated[str, Header()] = "",
                  device: Annotated[str, Header(alias="X-Device")] = ""):
        prefix, space, token = authorization.partition(" ")
        if (prefix == "Leave" and request.url.path == "/logout" and request.method == "POST"
                and space and token and device):
            request.state.caller = (token, device, True)
            return request.state.caller
        if prefix != "Bearer" or not space or not token or not device:
            fail(401)
        request.state.caller = (token, device)
        return token, device

    Caller = Annotated[tuple, Depends(principal)]

    @app.get("/", response_class=HTMLResponse)
    def page(request: Request):
        html = surface.available()
        if not html:
            request.state.failure = "surface_unavailable"
            return HTMLResponse(HELP, status_code=503)
        return HTMLResponse(html,
                            headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                     "script-src 'unsafe-inline'; connect-src 'self'; img-src data:; "
                                     "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})

    @app.get("/live")
    def live():
        return {"alive": True}

    @app.get("/ready")
    def ready():
        if not local_help.explain("亮格") or not local_help.explain("曲线"):
            raise ProfileUnavailable("local_help_unavailable")
        with store.transaction() as db:
            store.require_profile(db)
            db.execute("SELECT owner, balance FROM events LIMIT 0")
            db.execute("SELECT owner,key,sid,form,at,nut,mov,rec,event FROM ratings LIMIT 0")
            db.execute("SELECT decision,owner,prior,at,label,method FROM ratings_links LIMIT 0")
            db.execute("SELECT sid, revoked, deadline FROM sessions LIMIT 0")
            db.execute("SELECT id, state, version FROM grants LIMIT 0")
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
        # Rule and authorization precede any optional wording. No model on a stop.
        answer = await run_in_threadpool(store.decide, *caller, data, (wire.PREFACES[0], "static"))
        if transport is None or not isinstance(answer, wire.Action):
            return answer
        intro, source = await expression(transport)
        await run_in_threadpool(store.can_render, *caller, answer)
        return wire.Action(**(answer.model_dump() | {"intro":intro, "source":source}))

    @app.post("/finish", response_model=wire.Receipt)
    def finish(data: wire.Confirm, caller: Caller):
        return store.finish(*caller, data)

    @app.get("/progress", response_model=wire.Progress)
    def progress(caller: Caller, response: Response):
        snapshot = store.progress(*caller)
        response.headers["X-Departure"] = store.departure_ticket(*caller)
        return snapshot

    @app.get("/assessment", response_model=checkin.Summary)
    def scores(caller: Caller):
        return checkin.read(store, *caller)

    @app.post("/assessment", response_model=checkin.Summary)
    def submit(data: ratings.Survey, caller: Caller):
        return checkin.save(store, *caller, data)

    @app.get("/ledger")
    def ledger(caller: Caller):
        from .local_help import explain
        data = store.ledger(*caller)
        data["tip"] = explain("亮格") if data["count"] < 3 else explain("曲线")
        # Only aggregate fields leave the ledger. A finite, authenticated SSE
        # snapshot needs no background connection and cannot keep an idle session alive.
        def events():
            yield "event: ledger\ndata: " + json.dumps(data, ensure_ascii=False) + "\n\n"
        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"X-Accel-Buffering":"no"})

    @app.post("/logout", status_code=204)
    def logout(caller: Caller, data: wire.Departure | None = None):
        store.logout(*caller, safety=data.safety if data else None)
        return Response(status_code=204)

    return app
