"""Reproducible evaluation bundle. Never creates an installer or ships a rule table."""
from hashlib import sha256
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "LICENSE", "NOTICE.md", "client/THIRD_PARTY.txt", "BC-BOUNDARY.md", "requirements.txt",
    "三引擎/rules.py", "三引擎/三引擎动作规则表.csv",
    "docs/index.html", "docs/one-thing/index.html",
    "deploy/qa_stop.py", "deploy/qa_watch.py", "deploy/nginx-isolated.conf.in",
    *(f"docs/prototype/{n}.js" for n in ["safety-rules", "activity-list", "guard"]),
    *(f"backend/{n}.py" for n in ["app","public_api","actions","authority","contracts","containment",
      "consultation","evidence","expression","integration","model_router","orders","policy",
      "recovery","checkin","ratings","registry","safety","surface","wire","local_help"]),
    *(f"backend/ui/{n}" for n in ["controller.js","gate.js","review.html","generated/flow.js","generated/flow.css"]),
)


def contents():
    return {k:(ROOT/k).read_bytes().replace(b"\r\n",b"\n") for k in sorted(FILES)}


def verify(archive, expected):
    if not expected or sha256(archive.read_bytes()).hexdigest() != expected:
        raise ValueError("No approved digest")
    approved = contents()
    with zipfile.ZipFile(archive) as z:
        if z.namelist() != list(approved) or any(z.read(k)!=v for k,v in approved.items()):
            raise ValueError("Unexpected artifact contents")
    return True


def build(output):
    output.parent.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(output,"w",compression=zipfile.ZIP_STORED) as z:
        for name,data in contents().items():
            item=zipfile.ZipInfo(name,(2026,1,1,0,0,0))
            item.create_system=3
            item.external_attr=0o100644 << 16
            z.writestr(item,data)
    digest=sha256(output.read_bytes()).hexdigest()
    verify(output,digest)
    return digest


if __name__=="__main__":
    print(build(ROOT/"output/isolated-review.zip"))
