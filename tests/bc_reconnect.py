"""Simulated loss on a loopback connection, using one disposable subject per case."""
from pathlib import Path
import json
import secrets
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path.cwd()/"tests"))
from bc_journey import build, Store, Verified, serve, httpx


def run(out):
    out.mkdir(exist_ok=True, parents=True)
    checks = []
    with tempfile.TemporaryDirectory() as tmp:
        db = Store(Path(tmp)/"lab.db")
        jobs = []
        for kind in ("offline", "unsent", "unsent-stop"):
            device = secrets.token_hex(16)
            token = db.bind(Verified("lab", kind, device, db.now()+600))
            jobs.append(dict(kind=kind, token=token, device=device))
        with serve(build(db, examples=True)) as url:
            proc = subprocess.run(["node", str(Path(__file__).with_name("bc-reconnect.cjs"))],
                input=json.dumps(dict(url=url, jobs=jobs, before=False)).encode(),
                stdout=subprocess.PIPE, check=True, timeout=120)
            observed = json.loads(proc.stdout)
            with httpx.Client(base_url=url, trust_env=False) as c:
                for data, x in zip(jobs, observed, strict=True):
                    hdr = {"Authorization":"Bearer " + data["token"], "X-Device":data["device"]}
                    old = c.get("/progress", headers=hdr).status_code
                    fresh = db.bind(Verified("lab", data["kind"], data["device"], db.now()+600))
                    ack = db.start(fresh, data["device"], "text")
                    required = {"unsent":"urgent", "unsent-stop":"pause"}.get(data["kind"])
                    checks.append(dict(**x, old_status=old, blocked=ack.blocked, required=required,
                                       passed=old==401 and ack.blocked==required))
        with db.transaction() as conn:
            assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0
            assert not conn.execute("PRAGMA foreign_key_check").fetchall()
    (out/"reconnect.json").write_text(json.dumps(checks, indent=2), "utf8")
    print("reconnection", sum(row["passed"] for row in checks), "/", len(checks))
    assert len(checks)==3 and all(row["passed"] for row in checks)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
