"""Assemble the server handoff archive from the exact files used in the HTTPS test."""
import hashlib
from pathlib import Path
import tarfile
import tempfile

from .package import OUT, ROOT, APP, VOICE
from .check_release import unpack

FILES = ("app.tar.gz", "app.tar.gz.sha256", "voice.tar.gz", "voice.tar.gz.sha256")
ADMIN = ("configure.py", "nginx.conf.template", "one-thing.service", "release.sh", "README.md")


def build():
    with tempfile.TemporaryDirectory(dir=OUT) as folder:
        unpack(Path(folder), "app", APP)
        unpack(Path(folder), "voice", VOICE)
        tmp = Path(folder) / "one-thing-linux.tar"
        with tarfile.open(tmp, "w", format=tarfile.USTAR_FORMAT) as tar:
            for name in FILES + ADMIN:
                src = (OUT if name in FILES else ROOT / "deploy") / name
                assert src.is_file() and not src.is_symlink()
                entry = tar.gettarinfo(str(src), arcname="one-thing/" + name)
                entry.uid = entry.gid = entry.mtime = 0
                entry.uname = entry.gname = ""
                entry.mode = 0o755 if name.endswith(".sh") else 0o644
                with src.open("rb") as data:
                    tar.addfile(entry, data)
        archive = OUT / tmp.name
        tmp.replace(archive)
    with archive.open("rb") as data:
        digest = hashlib.file_digest(data, "sha256").hexdigest()
    archive.with_suffix(".tar.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii", newline="\n")
    print(f"{archive}  {archive.stat().st_size} bytes  {digest}")


if __name__ == "__main__":
    build()
