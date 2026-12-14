"""Verify the packaged app over loopback HTTPS with a disposable DB and certificate."""
import argparse
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tarfile
import tempfile
import time

import httpx

from .package import ROOT, OUT, APP, VOICE


def unpack(folder, name, expected):
    archive = OUT / (name + ".tar.gz")
    with archive.open("rb") as inp:
        digest = hashlib.file_digest(inp, "sha256").hexdigest()
    assert digest == (OUT / (archive.name + ".sha256")).read_text().split()[0]
    with tarfile.open(archive) as bundle:
        assert bundle.getnames() == expected and all(f.isfile() for f in bundle)
        bundle.extractall(folder, filter="data")
    for item in expected:
        assert (folder / item).read_bytes() == (ROOT / item).read_bytes(), "Rebuild " + name


def check(folder, browser, audio):
    unpack(folder, "app", APP)
    unpack(folder, "voice", VOICE)
    openssl = shutil.which("openssl") or r"C:\Program Files\Git\usr\bin\openssl.exe"
    pem = str(folder / "local.pem")
    key = str(folder / "local.key")
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", key, "-out", pem, "-subj", "/CN=127.0.0.1", "-days", "1",
                    "-addext", "subjectAltName=IP:127.0.0.1"], check=True, cwd=folder,
                   stderr=subprocess.PIPE)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    origin = "https://127.0.0.1:" + port
    code = secrets.token_urlsafe(22)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DEEPSEEK_", "PRIMARY_", "PYTHONPATH"))}
    env.update(PARTNER_DB=str(folder / "smoke.sqlite3"), PARTNER_ORIGIN=origin,
               PARTNER_CODE_SHA256=hashlib.sha256(code.encode()).hexdigest())
    server = subprocess.Popen([sys.executable, "-B", "-m", "uvicorn", "deploy.gateway:create_app",
                               "--factory", "--host", "127.0.0.1", "--port", port, "--no-access-log",
                               "--ssl-certfile", pem, "--ssl-keyfile", key],
                              env=env, cwd=folder)
    try:
        with httpx.Client(base_url=origin, headers={"Origin": origin}, trust_env=False, timeout=25,
                          verify=ssl.create_default_context(cafile=pem)) as c:
            for _ in range(70):
                if server.poll() is not None:
                    raise RuntimeError("Packaged service failed to start")
                try:
                    reply = c.get("/")
                    break
                except httpx.ConnectError:
                    time.sleep(.2)
            else:
                raise TimeoutError("Local HTTPS did not start")
            assert "试用访问码" in reply.raise_for_status().text
            assert c.get("/api/catalog").status_code == 401
            assert c.post("/enter", data={"code": code}).status_code == 303
            catalog = c.get("/api/catalog").raise_for_status().json()
            assert len(catalog["rules"]) == 10 and not catalog["configured"]
            assert "/api/voice/transcribe" in c.get("/bedside/prototype/voice-config.js").text
            assert c.get("/web/review.html").status_code == 404
            if audio:
                result = c.post("/api/voice/transcribe", content=audio.read_bytes(),
                                headers={"Content-Type": "application/octet-stream"})
                assert result.raise_for_status().json()["text"].strip()
                print("PASS: audio file transcribed by bundled recognizer")
            print("PASS: trusted local TLS, both archive manifests, authentication, voice model, catalog")
        if browser:
            subprocess.run(["node", str(ROOT / "deploy/browser.cjs"), origin], input=code,
                           text=True, env=env, cwd=OUT, check=True, timeout=65)
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--audio", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        check(Path(directory), args.browser, args.audio)
