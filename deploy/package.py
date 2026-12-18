"""Package only the runtime files for 就这一件, from the workspace root."""
import argparse
import hashlib
import os
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(os.environ.get("PARTNER_DIST") or ROOT / "deploy/dist").resolve()
APP = [
    "deploy/gateway.py",
    "deploy/entry.html",
    "requirements.txt",
    "docs/prototype/voice-input.js",
    "docs/prototype/safety-rules.js", "docs/prototype/activity-list.js",
    *("backend/" + name + ".py" for name in
      ("actions", "voice", "setup_voice", "consultation", "model_router", "evidence", "orders", "safety")),
    *("三引擎/" + name for name in (
        "app.py", "rules.py", "records.py", "intelligence.py", "三引擎动作规则表.csv",
        "prompts/extract.txt", "prompts/dialogue.txt",
        "web/index.html", "web/guard.js", "web/app.js", "web/ui.js", "web/pages.js",
        "web/more.js", "web/paper.css",
    )),
]
VOICE = ["backend/.data/sherpa-onnx-paraformer-zh-small-2024-03-09/" + name
         for name in ("model.int8.onnx", "tokens.txt")]


def package(name, files):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / (name + ".tar.gz")
    with tarfile.open(path, "w:gz", compresslevel=4, format=tarfile.PAX_FORMAT) as tar:
        for rel in files:
            item = ROOT / rel
            if not item.is_file() or item.resolve() != item:
                raise ValueError(f"Expected ordinary release file: {item}")
            info = tar.gettarinfo(str(item), arcname=rel)
            info.uid = info.gid = info.mtime = 0
            info.uname = info.gname = ""
            info.mode = 0o644
            with item.open("rb") as content:
                tar.addfile(info, content)
    with tarfile.open(path) as archived:
        assert archived.getnames() == files and all(i.isfile() for i in archived)
    with path.open("rb") as content:
        digest = hashlib.file_digest(content, "sha256").hexdigest()
    (OUT / (path.name + ".sha256")).write_text(
        f"{digest}  {path.name}\n", encoding="ascii", newline="\n")
    print(f"{path.name}  {len(files)} files  {path.stat().st_size} bytes  {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voice-only", action="store_true")
    args = parser.parse_args()
    if args.voice_only:
        package("voice", VOICE)
    else:
        package("app", APP)
