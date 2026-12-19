"""Run only on disposable storage. Receipts do not carry the underlying cause."""
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend import actions, local_help, surface
from backend.authority import Store, Verified
from backend.containment import HELP
from backend.integration import build


@pytest.fixture
def host(tmp_path):
    db = Store(tmp_path / "test.db", timeout=0.08)
    token = db.bind(Verified("test", "anon", "unit", db.now()+300))
    with TestClient(build(db, examples=True)) as client:
        client.headers.update({"Authorization":"Bearer "+token, "X-Device":"unit"})
        assert client.get("/ready").status_code == 200
        yield db, client


def ask(client, text="我总忘记喝水"):
    turn = client.post("/turn", json={"kind":"text"}).json()["turn"]
    return client.post("/decision", json={"turn":turn, "original":text, "edited":text})


@pytest.mark.parametrize("mode", ["missing", "changed"])
def test_unreviewed_screen_has_only_help_and_cannot_finish(host, tmp_path, mode):
    db, c = host
    card = ask(c).json()
    if mode == "missing":
        simulate = patch.object(surface, "ROOT", tmp_path)
    else:
        simulate = patch.object(surface, "FILES", surface.FILES[:-1] + ((surface.FILES[-1][0], "0"*64),))
    with simulate:
        assert c.get("/ready").status_code == 503
        page = c.get("/")
        assert page.content == HELP and page.status_code == 503
        assert c.post("/finish", json=dict(event=uuid4().hex, decision=card["decision"],
                                          confirmed=True)).status_code == 503
        assert ask(c).status_code == 503
        assert ask(c, "突然胸痛").json()["status"] == "urgent"
        assert c.get("/progress").json()["count"] == 0
    assert c.get("/ready").status_code == 200
    assert c.post("/turn", json={"kind":"text"}).json()["blocked"] == "urgent"


def test_index_mismatch_and_missing_local_help(host):
    db, c = host
    with patch.object(local_help, "explain", return_value=""):
        assert c.get("/ready").status_code == 503
    with db.transaction() as tx:
        tx.execute("INSERT INTO ke_index VALUES(?,?,?,?)", (actions.VERSION,"bogus","mov","wrong"))
    assert c.get("/ready").status_code == 503
    assert ask(c).status_code == 503
    assert c.get("/progress").json()["count"] == 0


@pytest.mark.parametrize("queue", [True, False])
def test_busy_causes_are_separate_and_retry_is_exactly_once(host, queue):
    db, c = host
    card = ask(c).json()
    data = dict(event=uuid4().hex, decision=card["decision"], confirmed=True)
    other = db if queue else Store(db.path)
    cause = "writer_queue_timeout" if queue else "database_busy"
    # Capture the sanitized receipt even when a host config disables propagation.
    from backend.contracts import LOG
    with patch.object(LOG, "info", wraps=LOG.info) as info, other.transaction():
        for _ in range(2):
            r = c.post("/finish", json=data)
            assert r.status_code == 503 and r.json() == {"status":"unavailable"}
            assert r.headers["cache-control"] == "no-store"
            args = info.call_args.args
            assert args[1:4] == (r.headers["x-request-id"], "/finish", 503) and args[-1] == cause
            assert data["event"] not in str(args) and data["decision"] not in str(args)
    assert c.get("/progress").json()["count"] == 0
    # Failed writes leave no credit. A single valid event is safe to retry.
    receipt = c.post("/finish", json=data)
    assert receipt.json()["count"] == 1
    assert c.post("/finish", json=data).json() == receipt.json()
    assert c.get("/progress").json()["count"] == 1


def test_unavailable_profile_classification_stays_internal(host,caplog):
    db,c = host
    with patch.object(surface,"available",return_value=None):
        for probe in [lambda:c.get("/ready"),lambda:c.get("/"),lambda:ask(c)]:
            r=probe()
            assert r.status_code==503 and "surface_unavailable" not in r.text
            assert any(r.headers["x-request-id"] in line and "reason=surface_unavailable" in line
                       for line in caplog.messages)
    with patch.object(actions,"fingerprint",return_value="changed"):
        r=c.get("/ready")
        assert r.status_code==503 and "rules_mismatch" not in r.text
        assert any(r.headers["x-request-id"] in line and "reason=rules_mismatch" in line
                   for line in caplog.messages)
    assert c.get("/ready").status_code==200 and c.get("/progress").json()["count"]==0
