"""Disposable local databases only. Never attach an external ledger."""
from concurrent.futures import ThreadPoolExecutor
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
from backend.recovery import capture, cut, make_delta, recover, recover_batches


def exercise(root):
    db = Store(root/"test.db")
    who = Verified("lab", "sample", "fixed", db.now()+1200)
    token = db.bind(who)
    base = root/"base.db"
    marks = [capture(db, base)]
    last = base
    changes, seals = [], []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i in range(3):
            n = db.start(token, "fixed", "text").turn
            text = "我总忘记喝水"
            card = db.decide(token, "fixed", wire.Input(turn=n, original=text, edited=text),
                             (wire.PREFACES[0], "static"))
            data = wire.Confirm(decision=card.decision, event=uuid4().hex, confirmed=True)
            jobs = [pool.submit(db.finish, token, "fixed", data) for _ in range(4)]
            assert all(job.result(timeout=10).count == i+1 for job in jobs)
            if i == 2:
                db.restrict(token, "fixed", wire.Signal(status="pause", text=""))
            target = root/f"batch{i}.db"
            marks.append(capture(db, target))
            changes.append(make_delta(last, target))
            seals.append(sha256(changes[-1]).hexdigest())
            last = target
    restored = root/"clean.db"
    advanced = recover_batches(base, changes, restored, seals=seals, mark=marks[-1])
    fresh = Store(restored)
    with pytest.raises(HTTPException):
        fresh.progress(token, "fixed")
    new = fresh.bind(who)
    ack = fresh.start(new, "fixed", "text")
    state = fresh.progress(new, "fixed")
    assert ack.blocked == "pause" and state.count == 3 and state.cells == 1
    with closing(fresh.connect()) as tx:
        assert tx.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not tx.execute("PRAGMA foreign_key_check").fetchall()
    return dict(checkpoints=[m[0] for m in marks], advanced=advanced, attempts=12, unique=state.count,
                cells=state.cells, blocked=ack.blocked, old_session_denied=True, integrity="ok")


def test_current_committed_snapshot_and_sealed_replay(tmp_path):
    assert exercise(tmp_path)["advanced"] == 10


def test_uncommitted_and_overwrite_never_published(tmp_path):
    db = Store(tmp_path/"qa.db")
    target = tmp_path/"snapshot.db"
    with db.transaction() as tx:
        tx.execute("INSERT INTO people(owner) VALUES('pending')")
        capture(db, target)
    with closing(sqlite3.connect(target)) as db2:
        assert not db2.execute("SELECT 1 FROM people").fetchone()
    with pytest.raises(ValueError):
        capture(db, target)
    db.suspend()
    with pytest.raises(HTTPException):
        capture(db, tmp_path/"blocked.db")
    assert not (tmp_path/"blocked.db").exists()


def test_damaged_associations_rejected_before_publishing(tmp_path):
    db = Store(tmp_path/"live.db")
    t = db.bind(Verified("lab","one","unit",db.now()+600))
    old = tmp_path/"old.db"
    capture(db, old)
    n = db.start(t, "unit", "text").turn
    text = "我总忘记喝水"
    c = db.decide(t,"unit",wire.Input(turn=n,original=text,edited=text),(wire.PREFACES[0],"static"))
    db.finish(t,"unit",wire.Confirm(event=uuid4().hex,decision=c.decision,confirmed=True))
    db.bind(Verified("lab","two","next",db.now()+600))
    for i, statement in enumerate([
        "DELETE FROM grant_info",
        "UPDATE grants SET state='revoked'",
        "UPDATE grants SET owner=(SELECT owner FROM people WHERE turn=0)",
        "UPDATE people SET active_session=(SELECT sid FROM sessions WHERE owner!=people.owner) WHERE turn=0",
    ]):
        src = tmp_path/f"sample{i}.db"
        capture(db, src)
        with closing(sqlite3.connect(src)) as tx:
            tx.execute(statement)
            tx.commit()
            assert not tx.execute("PRAGMA foreign_key_check").fetchall()
            mark = cut(tx)
        dst = tmp_path/f"target{i}.db"
        with pytest.raises(ValueError, match="ownership"):
            recover(old, src, dst, mark)
        assert not dst.exists()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(exercise(Path(tmp))))
