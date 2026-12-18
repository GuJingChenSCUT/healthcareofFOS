"""Match a controlled 503 from the app and an outage at the private loopback proxy."""
import json, logging, os, re, socket, subprocess, sys, tempfile, time
from pathlib import Path
from bc_journey import Store, build, serve, httpx
from backend.containment import HELP


def run(binary, out):
    out.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in ("logs","temp","stop"):
            (root/name).mkdir()
        (root/"stop/stop.html").write_bytes(HELP)
        store = Store(root/"db.sqlite", timeout=0.10)
        other = Store(store.path)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        base="http://127.0.0.1:"+str(port)
        cmd=[str(binary),"-p",root.as_posix()+"/","-c","lab.conf"]
        flags=getattr(subprocess,"CREATE_NO_WINDOW",0)
        lines=[]
        class Capture(logging.Handler):
            def emit(self,record):
                lines.append(record.getMessage())
        handler=Capture()
        log=logging.getLogger("bedside.availability")
        log.addHandler(handler)
        proc=None
        receipts=[]
        try:
            with httpx.Client(base_url=base,trust_env=False,timeout=8) as client:
                def sample(mode, expected):
                    r=client.post("/turn",json={"kind":"text"},headers={
                        "X-Request-ID":"f"*32, "Authorization":"Bearer test-invalid","X-Device":"not-a-device"})
                    assert r.headers["cache-control"]=="no-store"
                    trace=r.headers.get("x-request-id","")
                    matched=[x for x in lines if trace and trace in x]
                    receipts.append(dict(kind=mode,code=r.status_code,trace=trace,body_help=r.content==HELP,
                        app=matched,ok=r.status_code==503 and r.content==HELP and trace!="f"*32 and
                        bool(re.fullmatch("[0-9a-f]{32}",trace)) and
                        (any(expected in x for x in matched) if expected else not matched)))
                with serve(build(store,examples=True)) as url:
                    raw=Path("deploy/nginx-isolated.conf.in").read_text("utf8")
                    conf=raw.replace("__PORT__",str(port)).replace("__UPSTREAM__",url.split(":")[-1])
                    (root/"lab.conf").write_text(conf.replace("__PUBLIC__",(root/"stop").as_posix()),"utf8")
                    subprocess.run(cmd+["-t"],cwd=root,capture_output=True,creationflags=flags,check=True)
                    proc=subprocess.Popen(cmd,cwd=root,creationflags=flags,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    for _ in range(110):
                        try:
                            if client.get("/live").status_code==200:break
                        except httpx.RequestError:
                            time.sleep(.03)
                    else:raise RuntimeError("loopback server did not start")
                    with store.transaction():
                        sample("writer","writer_queue_timeout")
                    with other.transaction():
                        sample("database","database_busy")
                    assert client.get("/ready").status_code==200
                sample("upstream",None)
        finally:
            log.removeHandler(handler)
            if proc is not None and proc.poll() is None:
                try:
                    subprocess.run(cmd+["-s","quit"],cwd=root,capture_output=True,creationflags=flags,check=True)
                    proc.wait(10)
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        proc.wait(5)
        edge=root/"logs/availability.log"
        rows=[json.loads(x) for x in edge.read_text("utf8").splitlines()] if edge.is_file() else []
        for sample in receipts:
            valid=[x for x in rows if x["trace"]==sample["trace"]]
            # A closed upstream may refuse immediately (502) or time out (504).
            expected={"502","504"} if sample["kind"]=="upstream" else {"503"}
            sample["ok"] &= len(valid)==1 and valid[0]["path"]=="/turn" and valid[0]["http"]=="503" and valid[0]["upstream"] in expected
        report=dict(receipts=receipts,edge=rows)
        assert not any(s in str(report) for s in ("test-invalid","not-a-device","Bearer","f"*32))
        (out/"correlation.json").write_text(json.dumps(report,indent=2),"utf8")
        print("correlation",sum(x["ok"] for x in receipts),len(receipts))
        if "--before" not in sys.argv:
            assert len(rows)==len(receipts)==3 and all(x["ok"] for x in receipts)


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
