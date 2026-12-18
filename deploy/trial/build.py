"""Reproducible public code bundle, with a positive allowlist. Never archive a directory."""
import gzip
from hashlib import sha256
import io
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[2]
NAME = "bedside-server-1.1.0"
RUNTIME = [
    "requirements.txt", "三引擎/rules.py", "三引擎/三引擎动作规则表.csv",
    "docs/prototype/safety-rules.js", "docs/prototype/activity-list.js",
    *("backend/"+name+".py" for name in (
        "public_api","actions","phrasing","setup_voice","voice","model_router","consultation",
        "evidence","safety","orders"
    )),
]
ADMIN = ("install.sh","verify.py","bedside-trial.service","bedside-api.nginx","server.env.example","README.md")


def load(path):
    f=ROOT / path
    if f.is_symlink() or not f.resolve().is_relative_to(ROOT):
        raise ValueError("Only reviewed files in this checkout are allowed")
    return f.read_bytes().replace(b"\r\n",b"\n")


def build():
    files={"runtime/"+name:load(name) for name in RUNTIME}
    files.update({f:load("deploy/trial/"+f) for f in ADMIN})
    files.update({f:load(f) for f in ("LICENSE","NOTICE.md")})
    files["SHA256SUMS"]="".join(sha256(b).hexdigest()+"  "+name+"\n" for name,b in files.items()).encode()
    dest = ROOT / "releases" / (NAME+".tar.gz")
    dest.parent.mkdir(exist_ok=True)
    with dest.open("wb") as stream, gzip.GzipFile(filename="",mode="wb",fileobj=stream,mtime=0) as gz:
        with tarfile.open(fileobj=gz,mode="w",format=tarfile.PAX_FORMAT) as archive:
            for name,data in files.items():
                info=tarfile.TarInfo(NAME+"/"+name)
                info.size=len(data)
                info.mode=0o755 if name=="install.sh" else 0o644
                archive.addfile(info,io.BytesIO(data))
    digest=sha256(dest.read_bytes()).hexdigest()
    dest.with_suffix(".gz.sha256").write_text(digest+"  "+dest.name+"\n",encoding="ascii",newline="\n")
    print(dest.name,len(files),digest)


if __name__=="__main__":
    build()
