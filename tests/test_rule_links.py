"""Exercise only deliberately inconsistent copies of a temporary test ledger."""
import json
from pathlib import Path
import sys
import tempfile
from uuid import uuid4

from fastapi import HTTPException
from backend import wire, recovery
from backend.authority import Store, Verified


def drill(folder):
    cases = []
    for scenario, change in [
        ("ordinary", None),
        ("general", None),
        ("lost_engine", "DELETE FROM grant_info"),
        ("wrong_engine", "UPDATE grant_info SET engine='mov'"),
        ("unknown_source", "UPDATE grants SET rule_ref='invented/'||version||'/KE-999'"),
        ("private_in_example", "UPDATE grants SET rule_ref='private/'||version||'/KE-009'"),
        ("wrong_version", "UPDATE grants SET rule_ref='public/0000/KE-009'"),
        ("unknown_code", "UPDATE grants SET rule_ref='public/'||version||'/KE-999'"),
        ("general_mismatch", "UPDATE grants SET rule_ref='general/'||version||'/CHECK_IN'"),
    ]:
        store = Store(folder/(scenario+".db"))
        token = store.bind(Verified("lab","subject","unit",store.now()+600))
        ack = store.start(token,"unit","text")
        text = "我想做一件小事" if scenario=="general" else "我总忘记喝水"
        card = store.decide(token,"unit",wire.Input(turn=ack.turn,original=text,edited=text),
                            (wire.PREFACES[0],"static"))
        if change:
            with store.transaction() as tx:
                tx.execute(change)
                assert not tx.execute("pragma foreign_key_check").fetchall()
        copy = folder/(scenario+".snapshot")
        try:
            recovery.capture(store,copy)
        except ValueError:
            assert not copy.exists()
        try:
            store.can_render(token,"unit",card)
            render=True
        except HTTPException:
            render=False
        proof = wire.Confirm(decision=card.decision, event=uuid4().hex, confirmed=True)
        try:
            saved=store.finish(token,"unit",proof)
            assert store.finish(token,"unit",proof) == saved
            finish=200
        except HTTPException as e:
            finish=e.status_code
        count=store.progress(token,"unit").count
        expect=change is None
        ok=(copy.exists()==render==expect and count==int(expect)
            and finish==(200 if expect else 503))
        cases.append(dict(case=scenario,snapshot=copy.exists(),render=render,finish=finish,
                          count=count,allowed=expect,ok=ok))
    return cases


def test_engine_and_reference_before_display_credit_and_backup(tmp_path):
    for row in drill(tmp_path):
        assert row["ok"],row


def test_incorrect_balance_not_exported(tmp_path):
    store = Store(tmp_path/"lab.db")
    token = store.bind(Verified("demo","person","device",store.now()+600))
    ack = store.start(token,"device","text")
    text = "我总忘记喝水"
    card = store.decide(token,"device",wire.Input(turn=ack.turn,original=text,edited=text),
                        (wire.PREFACES[0],"static"))
    with store.transaction() as tx:
        row = tx.execute("SELECT owner FROM grants WHERE id=?",(card.decision,)).fetchone()
        tx.execute("UPDATE grants SET state='completed' WHERE id=?",(card.decision,))
        tx.execute("INSERT INTO events VALUES(?,?,?,?,NULL,'complete',?)",
                   (row[0],uuid4().hex,card.decision,store.now(),12))
    out = tmp_path/"invalid.db"
    try:
        recovery.capture(store,out)
    except ValueError as exc:
        assert "balance" in str(exc)
    assert not out.exists()


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as d:
        rows=drill(Path(d))
    Path(sys.argv[1]).write_text(json.dumps(rows,indent=2),"utf8")
    print("profile",sum(x['ok'] for x in rows),len(rows))
