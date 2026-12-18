"""Local capacity sample. One authenticated device per lane. No production credentials."""
import json
import math
import secrets
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from bc_journey import serve, Store, Verified, build, httpx


from deploy.qa_watch import watching


def main(out):
    out.mkdir(exist_ok=True,parents=True)
    threshold={"concurrency":[4,8,12,24],"cycles":72,"errors":0,"p99_ms":5000,
               "receipt_mismatch":0,"scope":"loopback, provisional engineering limits only"}
    (out/"parameters.json").write_text(json.dumps(threshold),"utf8")
    with tempfile.TemporaryDirectory() as tmp:
        store=Store(Path(tmp)/"stress.db")
        summary=[]
        with serve(build(store,examples=True)) as url, watching(url, out/"watch.jsonl") as watch:
            # A source-only checkout lacks the compiled H5. Do not misclassify
            # that release error as a capacity failure or submit test writes.
            from deploy.qa_watch import observe
            with httpx.Client(base_url=url, trust_env=False, timeout=5) as client:
                initial = observe(client)
            (out/"preflight.json").write_text(json.dumps(initial,indent=2),"utf8")
            if initial["state"] != "ready":
                raise RuntimeError("Unverified four-screen build or readiness check failed before load")
            for n in threshold["concurrency"]:
                barrier=Barrier(n)
                logs=[[] for _ in range(n)]
                def lane(index):
                    label=f"d-{n}-{index}"
                    token=store.bind(Verified("test",label,label,store.now()+600))
                    results=logs[index]
                    with httpx.Client(base_url=url,timeout=10,trust_env=False,
                                      headers={"Authorization":"Bearer "+token,"X-Device":label}) as client:
                        def timed(path, body=None):
                            t=time.perf_counter()
                            res=client.post(path,json=body) if body else client.get(path)
                            results.append({"path":path,"status":res.status_code,
                                            "ms":round(1000*(time.perf_counter()-t),2),
                                            "request_id":res.headers.get("X-Request-ID")})
                            res.raise_for_status()
                            return res.json()
                        client.get("/live").raise_for_status()
                        barrier.wait(40)
                        for i in range(threshold["cycles"]//n):
                            num=timed("/turn",{"kind":"shortcut"})["turn"]
                            t="我总忘记喝水"
                            card=timed("/decision",{"turn":num,"original":t,"edited":t})
                            receipt=timed("/finish",{"decision":card["decision"],
                                                   "event":secrets.token_hex(16),"confirmed":True})
                            assert receipt["count"]==i+1 and timed("/progress")["count"]==i+1
                        client.post("/logout").raise_for_status()
                    return results
                try:
                    with ThreadPoolExecutor(n) as pool:
                        list(pool.map(lane,range(n)))
                finally:
                    log=[row for seq in logs for row in seq]
                    (out/f"requests-{n}.json").write_text(json.dumps(log,indent=1),"utf8")
                for path in ["/turn","/decision","/finish","/progress"]:
                    ms=sorted(r["ms"] for r in log if r["path"]==path)
                    summary.append(dict(concurrency=n,operation=path,n=len(ms),p95=ms[math.ceil(.95*len(ms))-1],
                                        p99=ms[math.ceil(.99*len(ms))-1],
                                        errors=sum(r["status"]!=200 for r in log if r["path"]==path)))
                print("concurrency",n,len(log),"responses",summary[-2],flush=True)
        print("runtime watch", watch)
        (out/"watch.json").write_text(json.dumps(watch,indent=2),"utf8")
        assert watch["samples"] and not watch["alerts"]
        with store.transaction() as db:
            count=db.execute("SELECT count(*),count(DISTINCT decision) FROM events").fetchone()
            data={"totals":list(count),"integrity":db.execute("PRAGMA integrity_check").fetchone()[0],
                  "foreignErrors":len(db.execute("PRAGMA foreign_key_check").fetchall()),"rows":summary}
        (out/"capacity.json").write_text(json.dumps(data,indent=2),"utf8")
        assert data["totals"]==[288,288] and data["integrity"]=="ok" and not data["foreignErrors"]
        assert all(x["n"]==72 and not x["errors"] and x["p99"]<=threshold["p99_ms"] for x in summary)


if __name__=="__main__":
    main(Path(sys.argv[1]))
