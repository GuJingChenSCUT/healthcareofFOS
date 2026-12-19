"""Build an offline help-only handover for review. Never publish or edit a site."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import zipfile

from . import offline


PAGES = (
    "404.html",
    "index.html", "one-thing/index.html",
    "bedside/index.html", "bedside/one-thing/index.html",
    "healthcareofFOS/index.html", "healthcareofFOS/one-thing/index.html",
)


def _payload():
    data = offline.SOURCE.read_bytes().replace(b"\r\n", b"\n")
    if sha256(data).hexdigest() != offline.HELP_SHA256:
        raise ValueError("Unapproved help source")
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path in PAGES:
            info = zipfile.ZipInfo(path, (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    return buffer.getvalue()


def verify(archive):
    approved = _payload()
    if Path(archive).read_bytes() != approved:
        raise ValueError("Only the exact help-only archive is allowed")
    return sha256(approved).hexdigest()


def build(archive):
    data = _payload()
    archive = Path(archive)
    if archive.exists():
        return verify(archive)
    archive.parent.mkdir(exist_ok=True, parents=True)
    with archive.open("xb") as output:
        output.write(data)
    return verify(archive)


if __name__ == "__main__":
    print(build(offline.ROOT / "output/help-only-review.zip"))
