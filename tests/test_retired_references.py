"""Ensure a historical test module cannot serve the retired application."""
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.containment import HELP


def audit():
    rows = []
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
        "PARTNER_DB": str(Path(tmp) / "old.db"), "BEDSIDE_SLEEP_DB": str(Path(tmp) / "sleep.db"),
        "BEDSIDE_AI": "0", "BEDSIDE_ASR": "0", "PYTHON_DOTENV_DISABLED": "1",
    }):
        from backend import _dev_reference, _public_reference
        from deploy import _gateway_reference
        from 三引擎 import _reference
        with patch("sqlite3.connect", side_effect=AssertionError("unexpected persistence")), \
             patch("三引擎.records.init", side_effect=AssertionError("unexpected startup")), \
             patch("httpx.AsyncClient", side_effect=AssertionError("unexpected model client")):
            try:
                gateway = _gateway_reference.create_app()
            except (KeyError, ValueError):
                gateway = None
            for entry, app in (("dev", _dev_reference.app), ("public", _public_reference.app),
                               ("three", _reference.app), ("gateway", gateway)):
                clean = False
                items = []
                try:
                    if app is not None:
                        with TestClient(app, raise_server_exceptions=False) as c:
                            for method, path in [("GET", "/"), ("HEAD", "/bedside/"),
                                                 ("POST", "/api/action"), ("GET", "/bedside-api/status"),
                                                 ("POST", "/api/signals"), ("GET", "/web/app.js")]:
                                r = c.request(method, path)
                                expected = 200 if path in ("/", "/bedside/") else 410
                                body = (r.content == (HELP if method == "GET" else b"")
                                        if expected == 200 else r.content == b'{"status":"suspended"}')
                                items.append([method, path, r.status_code, body and r.status_code == expected
                                              and r.headers.get("cache-control") == "no-store"])
                        clean = True
                except (AssertionError, ValueError, KeyError, RuntimeError):
                    clean = False
                rows.append(dict(entry=entry, startup=clean, probes=items,
                                 ok=clean and len(items)==6 and all(item[-1] for item in items)))
    return rows


def test_importable_historical_surfaces_never_open_the_old_services():
    for row in audit():
        assert row["ok"], row


if __name__ == "__main__":
    results = audit()
    Path(sys.argv[1]).write_text(json.dumps(results, indent=2), "utf8")
    print("safe reference entries", sum(x["ok"] for x in results), len(results))
