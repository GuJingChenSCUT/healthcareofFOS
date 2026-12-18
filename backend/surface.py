"""The four-screen application may serve only the reviewed build."""
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Digests cover the decoded, newline-normalized bytes shipped by qa_bundle.
FILES = (
    ("backend/ui/review.html", "7661401b12ad1748c944a85581f554a0f9e3e95fd1c311aacb4917907cfdaf0c"),
    ("docs/prototype/safety-rules.js", "167d2e06a0a18b71b00fb0b259ee9d410d6e25cb0dbe640a03d8b6751e3b8312"),
    ("docs/prototype/activity-list.js", "b53aec00506f947bcc6afe3cd4ce7205b566d2d2428813c7cb7f065bbc8fdd50"),
    ("docs/prototype/guard.js", "aa418a05ebec22900ed997419f240f93aa00daa77ab5e41553e0e2e83d62a932"),
    ("backend/ui/gate.js", "41f7e9575ed4f45005829fdddf3ba5519be953318a08ea49c606fbe0ba2f1198"),
    ("backend/ui/controller.js", "0e858bd186ea63e687df36396f99ad16f2f48508249160bef12bc11554cdd4a9"),
    ("backend/ui/generated/flow.js", "b535938720d8732a434ec8084d63da7a853a0cb7dbf29beff2b6f695cf4a1d7e"),
    ("backend/ui/generated/flow.css", "b22181171fd3d560dafbd716225b4e23cac27bbd6695ae08f0f337543105bc40"),
)


def render():
    parts = []
    for name, expected in FILES:
        data = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
        if sha256(data).hexdigest() != expected:
            raise ValueError("unreviewed UI")
        parts.append(data.decode("utf-8"))
    html, *scripts, style = parts
    return html.replace("/*__STYLE__*/", style).replace("/*__APP__*/", "\n".join(scripts))


def available():
    try:
        return render()
    except (ValueError, OSError):
        return None
