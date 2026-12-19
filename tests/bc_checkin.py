"""Verify the optional questionnaire in the four-screen flow with disposable identities."""
from pathlib import Path
import json
import secrets
import subprocess
import sys
import tempfile

from bc_journey import Store, Verified, serve, build
from deploy.qa_watch import watching


def main(out, *, expected_rules=None):
    out.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as t:
        store = Store(Path(t)/"synthetic.db")
        jobs = []
        for key in ("nut", "mov", "rec", "skip", "interrupt", "urgent", "late"):
            device = secrets.token_hex(12)
            token = store.bind(Verified("test", key, device, store.now()+1200))
            jobs.append(dict(key=key, token=token, device=device))
        with serve(build(store, examples=True, expected_rules=expected_rules)) as url, \
                watching(url, out/"probes.jsonl") as watch:
            settings = dict(url=url, jobs=jobs, out=str(out.resolve()))
            subprocess.run(["node", "tests/bc-checkin.cjs"], input=json.dumps(settings).encode(),
                           timeout=210, check=True)
        assert watch["samples"] and not watch["alerts"]
        with store.transaction() as db:
            counts = {name:db.execute("SELECT count(*) FROM "+name).fetchone()[0]
                      for name in ("ratings", "ratings_links", "events")}
            assert counts == dict(ratings=7, ratings_links=3, events=4), counts
            assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
        (out/"summary.json").write_text(json.dumps(dict(watch=watch, counts=counts), indent=2), "utf8")
        print("ratings trips", len(jobs), counts, watch)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
