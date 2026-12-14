"""From the workspace root run .venv/Scripts/python.exe -m 三引擎.app."""
import os
import mimetypes
from contextlib import asynccontextmanager
import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend import voice
from . import intelligence, records
from .rules import ROOT, RULES

PROJECT = ROOT.parent
load_dotenv(PROJECT / ".env")

@asynccontextmanager
async def lifespan(app: FastAPI):
    records.init()
    async with httpx.AsyncClient(event_hooks={"response":[intelligence.audit_response]}) as client:
        app.state.client = client
        yield

app = FastAPI(title="就这一件 · 家庭主动健康伙伴", lifespan=lifespan)
app.include_router(voice.router)
app.include_router(intelligence.router)
app.include_router(records.router)

@app.middleware("http")
async def private(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response

@app.get("/api/catalog")
def catalog(request: Request):
    return dict(rules=RULES, configured=bool(os.getenv("DEEPSEEK_API_KEY") or os.getenv("PRIMARY_MODEL")),
                hosted=getattr(request.app.state, "hosted", False),
                gated=getattr(request.app.state, "gated", False))

@app.get("/voice.js")
def speech():
    return FileResponse(PROJECT / "docs/prototype/voice-input.js", media_type="text/javascript")

@app.get("/")
def home():
    return FileResponse(ROOT / "web/index.html", media_type="text/html")

mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
app.mount("/web",StaticFiles(directory=ROOT / "web"),name="web")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8786, access_log=False)
