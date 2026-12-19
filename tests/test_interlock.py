"""Contain a lost revocation in a single isolated host."""
from contextlib import closing
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.authority import Store, Verified
from backend.containment import HELP
from backend.integration import build


def setup(db):
    token = db.bind(Verified("test", "first", "unit", db.now() + 600))
    headers = {"Authorization":"Bearer " + token, "X-Device":"unit"}
    with TestClient(build(db, examples=True), headers=headers) as c:
        turn = c.post("/turn", json={"kind":"text"}).json()["turn"]
        text = "我总忘记喝水"
        card = c.post("/decision", json=dict(original=text, edited=text, turn=turn)).json()
    return headers, dict(event=uuid4().hex, decision=card["decision"], confirmed=True)


@pytest.mark.parametrize("queue", [True, False])
@pytest.mark.parametrize("route,body", [
    ("/turn", {"kind":"voice"}), ("/interrupt", {"status":"pause", "text":""}),
    ("/logout", {}), ("/decision", {"turn":1, "original":"突然胸痛", "edited":"更正"})
])
def test_failed_revoke_stops_host_and_survives_restart(tmp_path, queue, route, body):
    db = Store(tmp_path / "lab.db", timeout=0.04)
    headers, data = setup(db)
    other = db if queue else Store(db.path)
    with TestClient(build(db, examples=True), headers=headers) as c:
        with other.transaction():
            failed = c.post(route, json=body)
            assert failed.status_code == 503 and failed.headers["x-request-id"]
        assert db.suspended() and db._marker.read_bytes() == b""
        assert c.post("/finish", json=data).status_code == 503
        assert c.get("/progress").status_code == 503
        assert c.get("/").content == HELP
        assert c.get("/ready").status_code == 503 and c.get("/live").status_code == 200
    again = Store(db.path)
    with TestClient(build(again, examples=True), headers=headers) as c:
        assert c.post("/finish", json=data).status_code == 503
        assert c.get("/").content == HELP
    with pytest.raises(HTTPException):
        again.bind(Verified("test", "next", "unit", db.now()+300))
    with closing(again.connect()) as sql:
        assert not sql.execute("SELECT * FROM events").fetchall()


def test_unverified_device_cannot_suspend_a_readable_host(tmp_path):
    db = Store(tmp_path / "lab.db", timeout=0.05)
    headers, data = setup(db)
    with TestClient(build(db, examples=True), headers=headers) as c:
        with db.transaction():
            r = c.post("/logout", headers={"X-Device":"unknown"})
            assert r.status_code == 503
        assert not db.suspended()
        assert c.post("/finish", json=data).json()["count"] == 1


def test_marker_io_error_and_in_flight_write_fail_closed(tmp_path):
    db = Store(tmp_path / "lab.db")
    headers, data = setup(db)
    with pytest.raises(HTTPException), db.transaction() as tx:
        tx.execute("UPDATE people SET turn=987")
        with patch("pathlib.Path.open", side_effect=OSError), pytest.raises(OSError):
            db.suspend()
    with closing(db.connect()) as sql:
        assert not sql.execute("SELECT * FROM people WHERE turn=987").fetchall()
    assert db.suspended()
