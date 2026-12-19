"""Exercise paired ratings through real loopback HTTP, with no real identities."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile
import time
from uuid import uuid4

from bc_journey import Verified, Store, build, serve, httpx
from deploy.qa_watch import watching


def key():
    return uuid4().hex


def run(out):
    out.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        store = Store(Path(tmp)/"qa.db")
        with serve(build(store, examples=True)) as url, watching(url, out/"probes.jsonl") as watch:
            def lane(i):
                device = "device" + str(i)
                token = store.bind(Verified("sample", str(i), device, store.now()+300))
                log = []
                with httpx.Client(base_url=url, trust_env=False, timeout=6, headers={
                        "Authorization":"Bearer "+token, "X-Device":device}) as client:
                    def call(path, body=None):
                        t = time.monotonic()
                        r = client.post(path, json=body) if body is not None else client.get(path)
                        log.append(dict(path=path, status=r.status_code, trace=r.headers["x-request-id"],
                                        ms=round(1000*(time.monotonic()-t), 1)))
                        assert r.headers["cache-control"] == "no-store"
                        r.raise_for_status()
                        return r.json()
                    assert call("/assessment")["initial"] is None
                    for n in range(3):
                        engine, text = [("nut","我总忘记喝水"), ("mov","我今天坐了一下午"),
                                        ("rec","我睡前总刷手机")][n]
                        before = dict(form="state-1", consent=True, key=key(), stage="before",
                                      answers=[i%6, 2, 3, 3, 3, 3])
                        assert call("/assessment", before)["saved"]["nut"] == i%6+2
                        turn = call("/turn", {"kind":"text"})["turn"]
                        card = call("/decision", dict(original=text, edited=text, turn=turn,
                                                      assessment=before["key"]))
                        assert card["engine"] == engine and card["source"] == "static"
                        event = key()
                        receipt = call("/finish", dict(decision=card["decision"], event=event, confirmed=True))
                        assert receipt["count"] == n+1
                        after = dict(before, stage="after", event=event, key=key(), answers=[i%6,3,4,3,2,3])
                        pair = call("/assessment", after)
                        assert pair["delta"] == {"nut":1,"mov":1,"rec":-1}
                        assert call("/assessment", after) == pair
                        assert len(pair["methods"]) == n+1
                        assert call("/progress")["count"] == n+1
                    assert all(not r["highlight"] for r in pair["methods"])
                return log
            with ThreadPoolExecutor(8) as pool:
                rows = [r for batch in pool.map(lane, range(8)) for r in batch]
        with store.transaction() as db:
            counts = {t:db.execute("SELECT count(*) FROM "+t).fetchone()[0]
                      for t in ("ratings", "ratings_links", "events")}
            assert counts == {"ratings":48, "ratings_links":24, "events":24}
            assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert len(rows) == len({r["trace"] for r in rows}) == 176
        assert watch["samples"] and not watch["alerts"]
        summary = dict(requests=len(rows), sessions=8, counts=counts, watch=watch,
                       max_ms=max(r["ms"] for r in rows), integrity="ok")
        print("check-in cycles", summary)
        (out/"requests.json").write_text(json.dumps(rows, indent=2), "utf8")
        (out/"summary.json").write_text(json.dumps(summary, indent=2), "utf8")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
