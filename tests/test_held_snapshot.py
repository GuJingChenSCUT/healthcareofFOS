"""Exercise live snapshots while a held subject changes devices. No real identities."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi import HTTPException
import pytest

from backend import wire
from backend.authority import Store, Verified
from backend.recovery import capture, recover


def request(turn, text="我总忘记喝水"):
    return wire.Input(turn=turn, original=text, edited=text)


def exercise(folder, level, kind):
    a = Store(folder / "live.db")
    b = Store(a.path)
    first = a.bind(Verified("lab", "one", "left", a.now()+600))
    token = b.bind(Verified("lab", "one", "right", b.now()+600))
    other = b.bind(Verified("lab", "two", "shared", b.now()+600))
    words = (wire.PREFACES[0], "static")
    old = a.decide(first, "left", request(a.start(first, "left", "text").turn), words)
    confirm = wire.Confirm(decision=old.decision, event=uuid4().hex, confirmed=True)
    base = folder / "base.db"
    capture(a, base)
    a.restrict(first, "left", wire.Signal(status=level, text=""))
    ack = b.start(token, "right", kind)
    assert ack.blocked == level
    if kind != "cancel":
        assert b.decide(token, "right", request(ack.turn), words).status == level
    try:
        a.finish(first, "left", confirm)
        raise AssertionError("revoked card accepted")
    except HTTPException as e:
        assert e.status_code == 409
    assert a.progress(first, "left").count == 0
    assert b.start(other, "shared", "text").blocked is None
    with b.transaction() as db:
        row = b.auth(db, token, "right")
        assert db.execute("SELECT count(*) FROM grants WHERE state='issued'").fetchone()[0] == 0
    end, restored = folder / "end.db", folder / "restored.db"
    receipt = dict(level=level, kind=kind, active=row["active_session"] is not None,
                   blocked=row["blocked"], count=0, stale=409, snapshot=False, ok=False)
    try:
        mark = capture(a, end)
    except ValueError as exc:
        receipt["error"] = str(exc)
        return receipt
    receipt["snapshot"] = True
    recover(base, end, restored, mark)
    copy = Store(restored)
    with pytest.raises(HTTPException) as denied:
        copy.progress(token, "right")
    assert denied.value.status_code == 401
    who = copy.bind(Verified("lab", "one", "new", copy.now()+600))
    response = copy.start(who, "new", "voice")
    assert response.blocked == level and copy.progress(who, "new").count == 0
    capture(copy, folder / "after-reconnect.db")
    with copy.transaction() as db:
        owner = copy.auth(db, who, "new")["owner"]
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    with pytest.raises(HTTPException):
        copy.release(owner, response.turn-1, "outdated", lambda *_: True)
    copy.release(owner, response.turn, "lab-approval", lambda *_: True)
    assert copy.start(who, "new", "text").blocked is None
    receipt.update(recovered=response.blocked, old_auth=401, reviewed=True, ok=not receipt["active"])
    return receipt


@pytest.mark.parametrize("level", ["urgent", "pause"])
@pytest.mark.parametrize("kind", ["text", "shortcut", "followup", "voice", "cancel"])
def test_held_subject_never_reopens_an_action_session(tmp_path, level, kind):
    assert exercise(tmp_path, level, kind)["ok"]


def test_hold_still_allows_escalation_but_never_an_ordinary_decision(tmp_path):
    store = Store(tmp_path / "live.db")
    token = store.bind(Verified("lab", "one", "unit", store.now()+600))
    store.restrict(token, "unit", wire.Signal(status="pause", text=""))
    ack = store.start(token, "unit", "text")
    assert ack.blocked == "pause"
    words = (wire.PREFACES[0], "static")
    result = store.decide(token, "unit", request(ack.turn, "突然胸痛"), words)
    assert result.status == "urgent"
    with pytest.raises(HTTPException):
        store.decide(token, "unit", request(ack.turn), words)
    assert store.start(token, "unit", "shortcut").blocked == "urgent"
    capture(store, tmp_path / "safe.db")


if __name__ == "__main__":
    rows = []
    for level in ("pause", "urgent"):
        for kind in ("text", "shortcut", "followup", "voice", "cancel"):
            with TemporaryDirectory() as folder:
                rows.append(exercise(Path(folder), level, kind))
    Path(sys.argv[1]).write_text(json.dumps(rows, indent=2), encoding="utf8")
    print(sum(x["ok"] for x in rows), "/", len(rows))
