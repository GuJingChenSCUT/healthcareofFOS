"""The recovery credential may only end its current session with an optional hold."""
import pytest
from fastapi.testclient import TestClient
from backend.authority import Store, Verified
from backend.integration import build


@pytest.fixture
def host(tmp_path):
    now = [1000]
    db = Store(tmp_path/"lab.db", clock=lambda: now[0])
    user = Verified("lab", "one", "desk", 1800)
    token = db.bind(user)
    auth = {"Authorization":"Bearer "+token, "X-Device":"desk"}
    with TestClient(build(db, examples=True)) as client:
        read = client.get("/progress", headers=auth)
        proof = read.headers["x-departure"]
        assert read.status_code == 200 and read.headers["cache-control"] == "no-store"
        assert len(proof) == 64 and proof not in read.text and token not in proof
        leave = {"Authorization":"Leave "+proof, "X-Device":"desk"}
        yield db, user, client, auth, leave, now


def test_exit_capability_is_single_use_and_cannot_read_or_write(host):
    db, user, c, auth, leave, _ = host
    for path in ["/progress", "/ledger"]:
        assert c.get(path, headers=leave).status_code == 401
    assert c.post("/turn", headers=leave, json={"kind":"text"}).status_code == 401
    assert c.post("/logout", headers=leave | {"X-Device":"other"}).status_code == 401
    assert c.post("/logout", headers=leave, json={"safety":"clear"}).status_code == 422
    assert c.post("/logout", headers=leave, json={"text":"discard"}).status_code == 422
    assert c.post("/logout", headers=leave, json={"safety":"urgent"}).status_code == 204
    assert c.post("/logout", headers=leave).status_code == 401
    assert c.get("/progress", headers=auth).status_code == 401
    assert db.start(db.bind(user), "desk", "text").blocked == "urgent"


def test_reassigned_device_not_affected_by_old_exit(host):
    db, _, c, auth, leave, _ = host
    fresh = db.bind(Verified("lab", "different", "desk", 1750))
    assert c.post("/logout", headers=leave, json={"safety":"urgent"}).status_code == 401
    assert c.get("/progress", headers=auth).status_code == 401
    assert db.start(fresh, "desk", "text").blocked is None


def test_expiry_and_restart_do_not_extend_a_ticket(host):
    db, _, c, auth, leave, now = host
    with TestClient(build(Store(db.path, clock=db.now), examples=True)) as restarted:
        assert restarted.post("/logout", headers=leave).status_code == 401
    now[0] += 300
    assert c.post("/logout", headers=leave).status_code == 401
    assert c.get("/progress", headers=auth).status_code == 401


def test_late_pause_never_weakens_urgent_state(host):
    db, user, c, auth, leave, _ = host
    assert c.post("/interrupt", headers=auth, json={"status":"urgent","text":""}).status_code == 204
    assert c.post("/logout", headers=leave, json={"safety":"pause"}).status_code == 204
    assert db.start(db.bind(user), "desk", "text").blocked == "urgent"
