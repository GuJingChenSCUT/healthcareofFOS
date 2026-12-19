"""Network and device simulation with a temporary ledger. No login endpoints."""
from contextlib import contextmanager
from pathlib import Path
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time

import uvicorn
import httpx

sys.path.insert(0, str(Path.cwd()))
from backend.authority import Store, Verified
from backend.integration import build


@contextmanager
def serve(app):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, proxy_headers=False, log_level="critical"))
        thread = threading.Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(300):
                if server.started:
                    break
                time.sleep(0.02)
            if not server.started:
                raise RuntimeError("loopback server failed")
            yield "http://127.0.0.1:" + str(sock.getsockname()[1])
        finally:
            server.should_exit = True
            thread.join(10)


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        store=Store(Path(tmp)/"events.db")
        ids=["O"+str(i) for i in range(1,10)]+["V"+str(i) for i in range(1,5)]
        jobs=[]
        for i, key in enumerate(ids+list(reversed(ids))+["V5","V6","V7","V8"]):
            device=secrets.token_hex(12)
            token=store.bind(Verified("sim",str(i),device,store.now()+300))
            jobs.append(dict(key=key,token=token,device=device))
        with serve(build(store,examples=True)) as url:
            with httpx.Client(base_url=url,trust_env=False) as client:
                for path in ["/live","/ready","/"]:
                    r=client.get(path)
                    assert r.status_code==200 and r.headers["cache-control"]=="no-store"
            proc=subprocess.run(["node",str(Path(__file__).with_name("bc-browser.cjs")),str(out)],
                                input=json.dumps(dict(jobs=jobs,url=url)).encode(),timeout=240)
            if proc.returncode:
                raise SystemExit(proc.returncode)
        with store.transaction() as db:
            totals = {k:db.execute("SELECT count(*) FROM "+k).fetchone()[0]
                      for k in ("events","audit","grants")}
            totals['owners']=db.execute("SELECT COUNT(DISTINCT owner) FROM events").fetchone()[0]
            totals['integrity']=db.execute("PRAGMA integrity_check").fetchone()[0]
            totals['fk']=len(db.execute("PRAGMA foreign_key_check").fetchall())
            totals['active']=db.execute("SELECT count(*) FROM grants WHERE state='issued'").fetchone()[0]
            traces=[dict(row) for row in db.execute("SELECT seq,turn,kind FROM audit ORDER BY seq")]
        (out/"ledger.json").write_text(json.dumps(dict(totals=totals,trace=traces),indent=2),"utf8")
        print(totals)
        assert totals["events"]==totals["owners"]==2 and totals["integrity"]=="ok" and not totals["fk"]
        assert not totals["active"]


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve())
