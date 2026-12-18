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
    ("backend/ui/controller.js", "be7fe6ca0b2cf5942afc58b0a80d60927505190cd3160ea2bb82fbafb3938a61"),
    ("backend/ui/generated/flow.js", "b2ab71140c0674b2212bd06d1c93eb498726ddc872ca8cf6d9dd7096fe07b908"),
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
