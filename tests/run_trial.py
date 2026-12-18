"""Loopback-only browser tests. The local server is stopped before the command returns."""
import argparse
import mimetypes
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

from dotenv import load_dotenv
from fastapi import Response
from fastapi.staticfiles import StaticFiles
import uvicorn


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ai", action="store_true")
    parser.add_argument("--asr", action="store_true")
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    os.chdir(root)
    sys.path.insert(0, str(root))
    browser_env = {k:v for k,v in os.environ.items() if not k.endswith("_KEY")}
    if args.ai:
        load_dotenv(root/".env")
    os.environ.update(BEDSIDE_ASR=str(int(args.asr)),BEDSIDE_AI=str(int(args.ai)),BEDSIDE_REQUIRE_PRIVATE="1")
    from backend import public_api
    host="http://127.0.0.1:18843"
    public_api.ORIGINS.add(host)
    app=public_api.app

    @app.get("/prototype/online-config.js")
    def local_config():
        return Response('window.BedsidePublicOrigin="'+host+'";',media_type="application/javascript")

    mimetypes.add_type("text/javascript",".js")
    app.mount("/", StaticFiles(directory=root/"docs",html=True))
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=18843,
                                          access_log=False, proxy_headers=False,log_level="warning"))
    worker = threading.Thread(target=server.run,daemon=True)
    worker.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        if not server.started:
            raise RuntimeError("Trial server did not start")
        subprocess.run(["node","tests/public-trial.cjs",*sys.argv[1:]],env=browser_env,check=True,timeout=110)
    finally:
        server.should_exit=True
        worker.join(timeout=8)


if __name__ == "__main__":
    main()
