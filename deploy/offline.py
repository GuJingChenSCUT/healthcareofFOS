"""Export the S01 help screen only. Never fall back to the old app bundle."""
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "index.html"
OUTPUT = ROOT / "docs" / "one-thing" / "index.html"
# Review the HTML and the inline script's CSP together before changing this pin.
HELP_SHA256 = "df91f24cada492255d898500ce0f84fbef92b6a58f34f1d98031531ddeee5a50"


def export_help(destination: Path) -> Path:
    data = SOURCE.read_bytes().replace(b"\r\n", b"\n")
    if sha256(data).hexdigest() != HELP_SHA256:
        raise ValueError("S01 help page changed. Refusing to export unreviewed content.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)
    return destination


def build() -> Path:
    return export_help(OUTPUT)


if __name__ == "__main__":
    print(build().relative_to(ROOT))
