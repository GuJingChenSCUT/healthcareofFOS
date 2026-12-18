"""Fail closed, including requests replayed by obsolete clients. No application DB."""
from pathlib import Path
from hashlib import sha256

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
HELP = (Path(__file__).resolve().parents[1] / "docs/index.html").read_bytes().replace(b"\r\n", b"\n")
if sha256(HELP).hexdigest() != "df91f24cada492255d898500ce0f84fbef92b6a58f34f1d98031531ddeee5a50":
    raise RuntimeError("Unverified help artifact")

PATHS = {"/", "/index.html", "/bedside", "/bedside/", "/one-thing/", "/one-thing/index.html",
         "/bedside/index.html", "/bedside/one-thing/", "/bedside/one-thing/index.html"}


@app.middleware("http")
async def gate(request: Request, call_next):
    if request.method in {"GET", "HEAD"} and request.url.path in PATHS:
        response = HTMLResponse(HELP if request.method == "GET" else b"")
    else:
        response = JSONResponse({"status": "suspended"}, status_code=410)
    response.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                             "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY"})
    return response
