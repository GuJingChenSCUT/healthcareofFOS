"""Retired release inventory retained only for historical package checks."""
import os
from pathlib import Path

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
    raise SystemExit(78)


if __name__ == "__main__":
    print("NO-GO. Old server and voice exports retired.")
    raise SystemExit(78)
