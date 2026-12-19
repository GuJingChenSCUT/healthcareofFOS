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
    ("backend/ui/gate.js", "ffa64a058b96d34a12768dd5c4e398597f2ff477ba8a60b2b0c34dc2c313218b"),
    ("backend/ui/controller.js", "565368df43c817082c177a1013135b73cc16261b662beaa6af25d264bbc4ed4b"),
    ("backend/ui/generated/flow.js", "5606b87cd562e74ae1c6cb70252e1e95eb2f7d3d714c70f809dbf17f7d15785c"),
    ("backend/ui/generated/flow.css", "01a06bf7d3e5e65d1f1b443e41141dc5349e57b2c6f95ad7ff7201b9685a4fb5"),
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
