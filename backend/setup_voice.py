"""Install the verified Mandarin recognizer under the local, ignored data directory."""

import hashlib
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path
from urllib.request import urlopen


MODEL = "sherpa-onnx-paraformer-zh-small-2024-03-09"
URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{MODEL}.tar.bz2"
SHA256 = "da92b3db5218c5be53aad53e57d1b6e63e7fc98a0e054fbdd6dbe18e9c6b1450"
MODEL_DIR = Path(__file__).parent / ".data" / MODEL


def install(archive: Path):
    with archive.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != SHA256:
            raise ValueError("语音模型压缩包校验失败，请重新下载。")
    MODEL_DIR.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=MODEL_DIR) as temp, tarfile.open(archive, "r:bz2") as bundle:
        for name in ("tokens.txt", "model.int8.onnx"):
            with bundle.extractfile(f"{MODEL}/{name}") as file, (Path(temp) / name).open("wb") as out:
                shutil.copyfileobj(file, out)
        for path in Path(temp).iterdir():
            path.replace(MODEL_DIR / path.name)
    print(f"已安装中文语音模型 {MODEL_DIR}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        install(Path(sys.argv[1]))
    else:
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / "voice.tar.bz2"
            with urlopen(URL, timeout=90) as source, archive.open("wb") as target:
                shutil.copyfileobj(source, target)
            install(archive)
