"""Exercise only the reviewed public examples, on loopback, with disposable data."""
import argparse
from contextlib import chdir
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
TESTS = HERE.parents[1] / "tests"
EXPECTED = "58e0d5b77a7e319409593f87b58f03861207c21e3f1e7c6de2b4fcbc337aba19"


def prepare(folder):
    for name in tuple(os.environ):
        if name.startswith(("PRIMARY_", "BEDSIDE_", "OPENAI_", "DEEPSEEK_", "PARTNER_",
                            "UVICORN_", "OTEL_")) or name in ("MODEL_TRACKING_ID", "NODE_OPTIONS"):
            del os.environ[name]
    os.environ.update(PYTHON_DOTENV_DISABLED="1", BEDSIDE_AI="0", BEDSIDE_ASR="0",
                      BEDSIDE_POLISH="0", OPENBLAS_NUM_THREADS="1")
    data = (HERE / "isolated-review.zip").read_bytes()
    if sha256(data).hexdigest() != EXPECTED:
        raise SystemExit("Artifact digest mismatch. Stop and check the selected commit.")
    with ZipFile(BytesIO(data)) as archive:
        archive.extractall(folder)
    host = folder / "tests"
    host.mkdir()
    for name in ("bc_journey.py", "bc_edge.py", "bc_preview.cjs", "bc_checkin_load.py"):
        shutil.copyfile(TESTS / name, host / name)
    sys.path[:0] = [str(folder), str(host)]


def check():
    from bc_journey import Store, build, serve, httpx
    from deploy.qa_watch import observe
    import bc_checkin_load

    app = build(Store(Path.cwd() / "probe.db"), examples=True)
    with serve(app) as url, httpx.Client(base_url=url, trust_env=False, timeout=8) as client:
        if observe(client)["state"] != "ready":
            raise SystemExit("Unexpected readiness, UI or cache policy.")
        if client.get("/ready").json()["controlled"] is not False:
            raise SystemExit("Unexpected private profile.")
        for route, headers, expected in (
            ("/ledger", {}, 401), ("/assessment", {}, 401),
            ("/progress", {"Origin": "https://other.invalid"}, 403),
            ("/api/chat", {}, 410), ("/docs", {}, 404), ("/.env", {}, 404),
        ):
            if client.get(route, headers=headers).status_code != expected:
                raise SystemExit(f"Unexpected response on {route}")
    bc_checkin_load.run(Path.cwd() / "results")
    print("PASS | isolated | offline | public examples | temporary database")


def main():
    if not __debug__ or not sys.flags.isolated:
        raise SystemExit("Run with python -I -B and without -O.")
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--probe-port", type=int, help="run a local unauthenticated readiness probe")
    modes.add_argument("--nginx", type=Path, help="open the desktop demo with a local Nginx binary")
    parser.add_argument("--check", action="store_true", help="run the desktop demo headlessly")
    args = parser.parse_args()
    if args.check and not args.nginx:
        parser.error("--check requires --nginx")
    if args.probe_port is not None and not 1024 <= args.probe_port <= 65535:
        parser.error("choose a free port in 1024..65535")
    nginx = args.nginx.resolve(strict=True) if args.nginx else None
    with TemporaryDirectory(prefix="bedside-review-") as temp:
        folder = Path(temp).resolve()
        prepare(folder)
        with chdir(folder):
            if nginx:
                import bc_edge
                sys.argv[:] = ["bc_edge.py", "--preview"] + (["--check"] if args.check else [])
                bc_edge.run(nginx, folder / "results")
            elif args.probe_port is not None:
                import uvicorn
                from backend.authority import Store
                from backend.integration import build
                # No device binding or session issuance on the diagnostic listener.
                app = build(Store(folder / "probe.db"), examples=True)
                uvicorn.run(app, host="127.0.0.1", port=args.probe_port, workers=1,
                            ws="none", access_log=False, proxy_headers=False)
            else:
                check()


if __name__ == "__main__":
    main()
