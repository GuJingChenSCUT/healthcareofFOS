"""Disposable preview. Only the controlled browser gets an ephemeral simulated session."""
from pathlib import Path
import json
import secrets
import subprocess
import sys
import tempfile
from bc_journey import serve, Store, Verified, build


def main():
    with tempfile.TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "temporary.db")
        device = secrets.token_hex(16)
        token = store.bind(Verified("review", "sample", device, store.now()+900))
        with serve(build(store, examples=True)) as url:
            settings=dict(url=url, device=device, token=token, check="--check" in sys.argv)
            subprocess.run(["node",str(Path(__file__).with_suffix(".cjs"))],
                           input=json.dumps(settings).encode(), check=True)


if __name__=="__main__":
    main()
