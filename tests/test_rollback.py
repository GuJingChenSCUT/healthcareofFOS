"""No publicly addressable listener and no application proxy after the switch."""
import pytest
from fastapi.testclient import TestClient
from backend.authority import Store
from backend.containment import HELP, PATHS
from backend.integration import build
from deploy.qa_stop import prepare, render


def test_help_only_target_has_no_business_upstream(tmp_path):
    (tmp_path/"error").mkdir()
    (tmp_path/"error/stop.html").write_bytes(HELP)
    config = render(18080, tmp_path)
    assert "listen 127.0.0.1:18080;" in config and "proxy_pass" not in config
    assert "location / { return 410; }" in config and "no-store" in config
    assert all(f"location = {p} " in config for p in PATHS)
    for bad in [80, "18080", -1, 65536]:
        with pytest.raises(ValueError):
            render(bad, tmp_path)


@pytest.mark.parametrize("missing", [True, False])
def test_invalid_switch_target_still_stops_authority(tmp_path, missing):
    db = Store(tmp_path/"lab.db")
    if not missing:
        (tmp_path/"error").mkdir()
        (tmp_path/"error/stop.html").write_bytes(b"incomplete")
    with TestClient(build(db, examples=True)) as client:
        with pytest.raises((FileNotFoundError, ValueError)):
            prepare(db, 18080, tmp_path)
        assert db.suspended() and client.get("/").content == HELP
        assert client.get("/ready").status_code == 503
        assert client.post("/finish", json={}).status_code == 503
