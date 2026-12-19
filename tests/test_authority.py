import tempfile
import unittest
from pathlib import Path
from fastapi import HTTPException
from backend.authority import Store, Verified


class Fixture(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / "isolated.db"
        self.time = 1000
        self.store = Store(self.path, clock=lambda: self.time)
        self.t = self.bind()

    def bind(self, subject="a", device="bed1", tenant="unit"):
        return self.store.bind(Verified(tenant, subject, device, self.time + 3600))

    def check(self, token, device="bed1"):
        with self.store.transaction() as db:
            return self.store.auth(db, token, device)["owner"]


class BindingTests(Fixture):
    def test_cross_device_replacement_and_departure(self):
        a = self.check(self.t)
        with self.assertRaises(HTTPException):
            self.check(self.t, "bed2")
        second = self.bind(device="bed2")
        self.assertEqual(self.check(second, "bed2"), a)
        b = self.bind("b")
        self.assertNotEqual(self.check(b), a)
        with self.assertRaises(HTTPException):
            self.check(self.t)
        other = self.bind(tenant="other")
        self.assertNotEqual(self.check(other), a)
        self.store.logout(second, "bed2")
        with self.assertRaises(HTTPException):
            self.check(second, "bed2")
        self.assertNotEqual(self.check(other), a)

    def test_timeout_and_unknown_tokens(self):
        self.time += 300
        for token in [self.t, "", "old-browser-id"]:
            with self.assertRaises(HTTPException):
                self.check(token)
        with self.assertRaises(HTTPException):
            self.store.bind(Verified("unit","a","bed1",self.time))
        self.assertNotIn(self.t.encode(), self.path.read_bytes())

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from backend import wire, policy


class GrantFixture(Fixture):
    def decide(self, number, text="我总忘记喝水", **kwargs):
        data = wire.Input(turn=number, original=text, edited=text)
        return self.store.decide(self.t, "bed1", data, (wire.PREFACES[0], "static"), **kwargs)

    def issue(self):
        n = self.store.start(self.t, "bed1", "text").turn
        return self.decide(n)

    def count(self, table="grants", where="state='issued'"):
        with self.store.transaction() as db:
            return db.execute(f"SELECT count(*) FROM {table} WHERE {where}").fetchone()[0]


class GrantTests(GrantFixture):
    def test_two_devices_serialize_new_turns_before_evaluation(self):
        second = self.bind(device="bed2")
        first = self.store.start(self.t, "bed1", "voice").turn
        began, resume = Event(), Event()
        def slow(a, b):
            began.set()
            assert resume.wait(5)
            return policy.select(a,b)
        with ThreadPoolExecutor(2) as pool:
            old = pool.submit(self.decide, first, evaluate=slow)
            assert began.wait(5)
            new = self.store.start(second, "bed2", "shortcut").turn
            r = self.store.decide(second,"bed2",wire.Input(turn=new,original="我总忘记喝水",edited="我总忘记喝水"),
                                  (wire.PREFACES[0],"static"))
            self.assertEqual(r.status,"card")
            resume.set()
            with self.assertRaises(HTTPException):
                old.result()
        self.assertEqual(self.count(), 1)

    def test_restriction_survives_new_device_logout_and_stale_clearance(self):
        self.issue()
        self.store.restrict(self.t,"bed1",wire.Signal(status="pause",text="喝水就咳"))
        self.assertEqual(self.count(), 0)
        owner = self.check(self.t)
        self.store.logout(self.t,"bed1")
        self.t = self.bind()
        reply = self.store.start(self.t,"bed1","followup")
        self.assertEqual(reply.blocked,"pause")
        self.assertEqual(self.decide(reply.turn).status,"pause")
        for revision, verifier in [(reply.turn,None),(reply.turn-1, lambda *_: True)]:
            with self.assertRaises(HTTPException):
                self.store.release(owner,revision,"approval",verifier)
        self.store.release(owner,reply.turn,"approval",lambda *args: args==(owner,reply.turn,"approval"))
        self.assertEqual(self.count(),0)
        self.assertEqual(self.issue().status,"card")

    def test_logout_and_replacement_void_grant(self):
        self.issue()
        self.bind("b")
        self.assertEqual(self.count(),0)

from uuid import uuid4
import sqlite3


class LedgerTests(GrantFixture):
    def confirm(self, card, event=None):
        return wire.Confirm(decision=card.decision,event=event or uuid4().hex,confirmed=True)

    def finish(self, c):
        return self.store.finish(self.t, "bed1", c)

    def test_six_actions_skip_and_non_scoring_events(self):
        grid = []
        for _ in range(6):
            self.issue()
            self.store.start(self.t,"bed1","cancel")
            grid.append(self.finish(self.confirm(self.issue())).cells)
        self.assertEqual(grid,[0,0,1,1,1,2])
        owner = self.check(self.t)
        with self.store.transaction() as db:
            for kind in ("sleep","followup"):
                db.execute("INSERT INTO events VALUES(?,?,NULL,?,NULL,?,?)",
                           (owner,uuid4().hex,self.time,kind,6))
        self.assertEqual(self.store.progress(self.t,"bed1").count,6)

    def test_simultaneous_duplicates_and_same_key_conflict(self):
        c = self.confirm(self.issue())
        with ThreadPoolExecutor(8) as pool:
            receipts = list(pool.map(self.finish, [c]*8))
        self.assertEqual(len({r.model_dump_json() for r in receipts}),1)
        with self.assertRaises(HTTPException):
            self.finish(c.model_copy(update={"event":uuid4().hex}))
        with self.assertRaises(HTTPException):
            self.finish(self.confirm(self.issue(),c.event))
        self.assertEqual(self.count("events","1=1"),1)
        self.assertEqual(self.finish(c),receipts[0])

    def test_concurrent_commit_order(self):
        for withdraw_first in [True, False]:
            c = self.confirm(self.issue())
            go = Event()
            def finish():
                if not withdraw_first:
                    return self.finish(c)
                assert go.wait(5)
                return self.finish(c)
            def withdraw():
                if not withdraw_first:
                    assert go.wait(5)
                return self.store.start(self.t,"bed1","voice")
            with ThreadPoolExecutor(2) as pool:
                a,b=pool.submit(finish),pool.submit(withdraw)
                (b if withdraw_first else a).result()
                go.set()
                if withdraw_first:
                    with self.assertRaises(HTTPException):
                        a.result()
                else:
                    b.result()
                    self.assertEqual(self.finish(c),a.result())
            self.assertEqual(self.count("events","1=1"),int(not withdraw_first))

    def test_cross_day_reverse_replay_and_reconciliation(self):
        owner = self.check(self.t)
        c = self.confirm(self.issue())
        self.finish(c)
        self.time += 86400
        self.t = self.bind()
        event = uuid4().hex
        permit = lambda *args: True
        self.assertEqual(self.store.correct(owner,c.event,event,permit),0)
        self.assertEqual(self.store.correct(owner,c.event,event,permit),0)
        with self.assertRaises(HTTPException):
            self.store.correct(owner,c.event,uuid4().hex,permit)
        self.assertEqual(self.store.progress(self.t,"bed1").count,0)
        self.assertEqual(self.store.reconcile([{"owner":owner,**c.model_dump()}, {"cells":5}]),
                         ["matched","quarantined"])
        with self.assertRaises(sqlite3.IntegrityError), self.store.transaction() as db:
            db.execute("DELETE FROM events")

    def test_expiry_revocation_and_other_owner(self):
        c = self.confirm(self.issue())
        self.time += 90
        with self.assertRaises(HTTPException):
            self.finish(c)
        c = self.confirm(self.issue())
        self.store.restrict(self.t,"bed1",wire.Signal(status="pause",text=""))
        with self.assertRaises(HTTPException):
            self.finish(c)
        self.t = self.bind("b")
        with self.assertRaises(HTTPException):
            self.finish(c)
        self.assertEqual(self.count("events","1=1"),0)

from fastapi.testclient import TestClient
from backend.integration import build


class HttpTests(GrantFixture):
    def test_http_permissions_and_ledger(self):
        with TestClient(build(self.store, examples=True)) as c:
            self.assertEqual(c.get('/progress').status_code,401)
            c.headers.update({"Authorization":"Bearer "+self.t,"X-Device":"bed1"})
            self.assertEqual(c.get('/ready').status_code,200)
            self.assertEqual(c.get('/progress').json(),{"count":0,"cells":0})
            n=c.post('/turn',json={"kind":"text"}).json()["turn"]
            text="我总忘记喝水"
            r=c.post('/decision',json={"turn":n,"original":text,"edited":text})
            self.assertEqual(r.status_code,200)
            self.assertNotIn("rule",r.text)
            card = r.json()
            body = dict(event=uuid4().hex,decision=card["decision"],confirmed=True)
            for changes in [dict(confirmed=1), dict(confirmed="true"), dict(note="sensitive"), dict(decision=" ")]:
                bad=c.post('/finish',json=body | changes)
                self.assertEqual(bad.status_code,422)
                self.assertEqual(bad.headers["cache-control"],"no-store")
                self.assertNotIn("sensitive",bad.text)
            self.assertEqual(c.get('/progress').json()["count"],0)
            self.assertEqual(c.post('/finish',json=body).json()['count'],1)
            self.assertEqual(c.get('/progress').json()['count'],1)
            self.assertEqual(c.post('/interrupt',json={"status":"urgent","text":""}).status_code,204)
            self.assertEqual(c.post('/logout').status_code,204)
            self.assertEqual(c.post('/finish',json=body).status_code,401)
            self.assertEqual(c.get('/progress',headers={"Origin":"https://example.invalid"}).status_code,403)

import sqlite3
from contextlib import closing
from fastapi.testclient import TestClient
from backend.recovery import recover, cut
from deploy.qa_bundle import build as bundle, verify


class RecoveryTests(GrantFixture):
    def test_old_snapshot_is_not_a_safe_rollback(self):
        before = self.path.with_name("before.db")
        target = self.path.with_name("restored.db")
        self.issue()
        with closing(self.store.connect()) as src, closing(sqlite3.connect(before)) as dest:
            src.backup(dest)
        c = self.issue()
        self.store.finish(self.t, "bed1", wire.Confirm(event=uuid4().hex,decision=c.decision,confirmed=True))
        self.store.restrict(self.t,"bed1",wire.Signal(status="urgent",text=""))
        with closing(self.store.connect()) as db:
            mark=cut(db)
        with self.assertRaises(ValueError):
            recover(before,before,target,mark)
        self.assertFalse(target.exists())
        self.assertGreater(recover(before,self.path,target,mark),0)
        restored=Store(target,clock=lambda:self.time)
        with self.assertRaises(HTTPException):
            restored.progress(self.t,"bed1")
        token=restored.bind(Verified("unit","a","bed1",self.time+300))
        self.assertEqual(restored.start(token,"bed1","voice").blocked,"urgent")
        self.assertEqual(restored.progress(token,"bed1").count,1)
        with self.assertRaises(ValueError):
            recover(before,self.path,target,mark)

    def test_busy_writer_fails_ready_but_preserves_help(self):
        store=Store(self.path,timeout=0.03)
        with TestClient(build(store,examples=True)) as client:
            with self.store.transaction():
                self.assertTrue(client.get("/live").json()["alive"])
                r=client.get("/ready")
                self.assertEqual(r.status_code,503)
                self.assertEqual(r.headers["cache-control"],"no-store")
                self.assertNotIn("sqlite",r.text)
                self.assertIn("紧急求助",client.get("/").text)
            self.assertEqual(client.get("/ready").status_code,200)

    def test_package_and_rejection_of_bad_rollback(self):
        a,b=self.path.with_name("a.zip"),self.path.with_name("b.zip")
        pin=bundle(a)
        self.assertEqual(pin,bundle(b))
        with self.assertRaises(ValueError):
            verify(a,"stale")
        a.write_bytes(b"interrupted")
        with self.assertRaises(ValueError):
            verify(a,pin)


    def test_bounded_writer_wait_cannot_steal_next_slot(self):
        store = Store(self.path, clock=lambda: self.time, timeout=0.04)
        with store.transaction():
            with ThreadPoolExecutor(1) as pool:
                request = pool.submit(store.start, self.t, "bed1", "text")
                with self.assertRaisesRegex(sqlite3.OperationalError, "writer queue"):
                    request.result(timeout=2)
        self.assertEqual(store.start(self.t, "bed1", "text").turn, 1)
        self.assertFalse(store._waiting)

    def test_transaction_rolls_back_and_releases_slot(self):
        with self.assertRaises(RuntimeError), self.store.transaction() as db:
            db.execute("UPDATE people SET turn=999")
            raise RuntimeError("cancel")
        self.assertEqual(self.store.start(self.t, "bed1", "voice").turn, 1)
        self.assertFalse(self.store._waiting)
