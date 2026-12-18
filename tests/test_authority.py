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
