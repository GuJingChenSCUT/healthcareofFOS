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
