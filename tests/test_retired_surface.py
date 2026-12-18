"""Frozen historical surfaces. No model, device, patient data or external network."""
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
from fastapi.testclient import TestClient

from backend.authority import Store
from backend.integration import build
from backend.containment import HELP, PATHS
from deploy import package, bundle
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_retirement import DEV, PUBLIC, LEGACY


def evidence(folder):
    root = Path(__file__).resolve().parents[1]
    results = []

    def record(name, expected, actual):
        results.append(dict(name=name, expected=expected, actual=actual, ok=expected==actual))

    for name in ("docs/index.html", "docs/one-thing/index.html", "三引擎/static/index.html",
                 "三引擎/web/index.html", "三引擎/评审/早期原型.html", "deploy/entry.html"):
        record(name,"help", "help" if (root/name).read_bytes().replace(b"\r\n",b"\n")==HELP else "other")
    record("releases archive", [], [f.name for f in (root/"releases").iterdir()
                                     if f.name.lower().endswith((".tar.gz",".tgz",".zip",".tar"))])
    for target, fn in [("package",lambda:package.package("app",[])), ("bundle",bundle.build)]:
        output = folder/target
        output.mkdir()
        state = "ran"
        with patch.object(package,"OUT",output),patch.object(bundle,"OUT",output):
            try:
                fn()
            except SystemExit as exc:
                state = str(exc.code)
            except (OSError,ValueError,AssertionError):
                state = "attempted"
        record(target+" exit","78",state)
        record(target+" output",0,len(list(output.iterdir())))
    app = build(Store(folder/"blank.sqlite"),examples=True)
    with TestClient(app) as c, patch("sqlite3.connect", side_effect=AssertionError("unexpected DB access")):
        pages = (PATHS - {"/"}) | {"/healthcareofFOS/index.html", "/healthcareofFOS/one-thing/index.html"} | {"/?demo=1","/?model=live","/?start=sleep","/one-thing",
                                  "/healthcareofFOS/","/healthcareofFOS/one-thing/"}
        for path in sorted(pages):
            for method in ("GET","HEAD"):
                r=c.request(method,path,follow_redirects=False)
                record(method+" "+path, [200,True,"no-store"], [r.status_code,
                       r.content==(HELP if method=="GET" else b""),r.headers.get("cache-control")])
        for op in DEV+PUBLIC+LEGACY+["GET /bedside/prototype/bedside.js","POST /one-thing/",
                                    "POST /v2/completions","GET /web/app.js"]:
            method,path=op.split()
            r=c.request(method,path.format(record_id="1",rid="1"),follow_redirects=False)
            record(op,[410,"no-store",False],[r.status_code,r.headers.get("cache-control"),"location" in r.headers])
    return results


def test_retired_assets_and_aliases(tmp_path):
    rows = evidence(tmp_path)
    assert not [r for r in rows if not r["ok"]]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        rows = evidence(Path(directory))
        Path(sys.argv[1]).write_text(json.dumps(rows,ensure_ascii=False,indent=2),"utf8")
        print("retirement",sum(r["ok"] for r in rows),"/",len(rows))
