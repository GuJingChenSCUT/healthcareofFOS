"""Offline drill with only example actions, temp databases and trusted local checkpoints."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import tempfile
from uuid import uuid4

import pytest
from fastapi import HTTPException

from backend import wire
from backend.authority import Store, Verified
from backend.recovery import cut, make_delta, recover_batches


def save(db, path):
    with closing(db.connect()) as live, closing(sqlite3.connect(path)) as image:
        live.backup(image)
        return cut(image)


def create(folder):
    db = Store(folder/"sample.db")
    owner = Verified("lab", "a", "bed", db.now()+500)
    token = db.bind(owner)
    with db.transaction() as tx:
        person = db.auth(tx, token, "bed")["owner"]

    def issue():
        n = db.start(token, "bed", "text").turn
        text = "我总忘记喝水"
        req = wire.Input(turn=n, original=text, edited=text)
        return db.decide(token, "bed", req, (wire.PREFACES[0], "static"))

    def credit():
        req = wire.Confirm(decision=issue().decision, event=uuid4().hex, confirmed=True)
        db.finish(token, "bed", req)
        return req

    first = credit()
    base, middle, end = [folder/f"backup{i}.db" for i in range(3)]
    mark0 = save(db, base)
    credit()
    issue()
    save(db, middle)
    db.correct(person, first.event, uuid4().hex, lambda *_: True)
    db.restrict(token, "bed", wire.Signal(status="urgent", text=""))
    db.bind(Verified("lab", "b", "other", db.now()+500))
    mark = save(db, end)
    batches = [make_delta(base, middle), make_delta(middle, end)]
    seals = [sha256(raw).hexdigest() for raw in batches]
    return base, batches, seals, mark0, mark, owner, token


def drill(folder):
    base, batches, seals, old, mark, owner, token = create(folder)
    dst = folder/"restored.db"
    replayed = recover_batches(base, batches, dst, seals=seals, mark=mark)
    assert replayed == mark[0] - old[0]
    restored = Store(dst)
    with pytest.raises(HTTPException):
        restored.progress(token, "bed")
    with restored.transaction() as tx:
        assert not tx.execute("SELECT 1 FROM sessions WHERE revoked=0").fetchone()
        assert not tx.execute("SELECT 1 FROM grants WHERE state='issued'").fetchone()
        assert tx.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not tx.execute("PRAGMA foreign_key_check").fetchall()
        assert [r[0] for r in tx.execute("SELECT balance FROM events ORDER BY rowid")] == [1,2,1]
    fresh = restored.bind(owner)
    assert restored.progress(fresh, "bed").count == 1
    assert restored.start(fresh, "bed", "voice").blocked == "urgent"
    return dict(base=old[0], high_water=mark[0], batches=len(batches), audit_advanced=replayed,
                balances=[1,2,1], old_session_denied=True, blocked="urgent", active_grants=0,
                integrity="ok", foreign_errors=0)


def test_replay_two_sealed_batches_preserves_hold_and_reversal(tmp_path):
    drill(tmp_path)


@pytest.mark.parametrize("issue", ["missing", "duplicate", "reordered", "tampered", "wrong_mark",
                                   "stale", "existing", "suspended", "changed_schema", "wrong_base"])
def test_no_partial_publication(tmp_path, issue):
    base, batches, seals, old, mark, _, _ = create(tmp_path)
    dst = tmp_path/"target.db"
    if issue == "missing":
        batches, seals = batches[1:], seals[1:]
    elif issue == "duplicate":
        batches.insert(0, batches[0])
        seals.insert(0, seals[0])
    elif issue == "reordered":
        batches.reverse()
        seals.reverse()
    elif issue == "tampered":
        batches[0] += b" "
    elif issue == "wrong_mark":
        mark = (mark[0], "0"*64)
    elif issue == "stale":
        mark = old
    elif issue == "existing":
        dst.write_bytes(b"keep")
    elif issue == "suspended":
        base.with_name(base.name+".suspended").touch()
    elif issue == "changed_schema":
        with closing(sqlite3.connect(base)) as db:
            db.execute("DROP TRIGGER immutable_updates")
    else:
        with closing(sqlite3.connect(base)) as db, db:
            db.execute("UPDATE people SET turn=turn+1")
    with pytest.raises(ValueError):
        recover_batches(base, batches, dst, seals=seals, mark=mark)
    assert dst.read_bytes() == b"keep" if issue == "existing" else not dst.exists()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(drill(Path(tmp))))
