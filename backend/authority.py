"""Authority for the isolated integration run. No browser-supplied subject IDs."""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import secrets
import sqlite3
import time

from fastapi import HTTPException

SCHEMA = """
CREATE TABLE IF NOT EXISTS people(
    owner TEXT PRIMARY KEY,
    turn INTEGER NOT NULL DEFAULT 0,
    blocked TEXT CHECK (blocked IN ('pause','urgent')),
    scope TEXT,
    active_session TEXT,
    phase TEXT NOT NULL DEFAULT 'idle'
);
CREATE TABLE IF NOT EXISTS sessions(
    sid TEXT PRIMARY KEY,
    owner TEXT NOT NULL REFERENCES people(owner),
    device TEXT NOT NULL,
    deadline INTEGER NOT NULL,
    touched INTEGER NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0 CHECK (revoked IN (0,1))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_occupant ON sessions(device) WHERE revoked=0;
CREATE TABLE IF NOT EXISTS audit(
    seq INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL,
    at INTEGER NOT NULL, kind TEXT NOT NULL, turn INTEGER NOT NULL
);
"""


@dataclass(frozen=True)
class Verified:
    """Only an adapter on the trusted side may construct this binding."""
    tenant: str
    subject: str
    device: str
    expires: int


def digest(value):
    return sha256(value.encode()).hexdigest()


def fail(status=409):
    raise HTTPException(status, "request not permitted")


class Store:
    def __init__(self, filename: Path, clock=time.time, timeout=3.0):
        self.path, self.clock, self.timeout = Path(filename), clock, timeout
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=self.timeout, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def now(self):
        return int(self.clock())

    @contextmanager
    def transaction(self):
        with closing(self.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def record(self, db, owner, kind):
        db.execute("INSERT INTO audit(owner,at,kind,turn) SELECT owner,?,?,turn FROM people WHERE owner=?",
                   (self.now(), kind, owner))

    def revoke(self, db, sid, owner):
        db.execute("UPDATE sessions SET revoked=1 WHERE sid=?", (sid,))
        db.execute("""UPDATE people SET active_session=NULL, turn=turn+1, phase='idle'
                      WHERE owner=? AND active_session=?""", (owner, sid))
        self.record(db, owner, "logout")

    def bind(self, verified: Verified):
        # Internal adapter API only. No self-registration, login or test grant route.
        if not isinstance(verified, Verified) or verified.expires <= self.now():
            fail(401)
        if not all(isinstance(x, str) and x.strip() and "\0" not in x
                   for x in (verified.tenant, verified.subject, verified.device)):
            fail(401)
        owner = digest(verified.tenant + "\0" + verified.subject)
        device = digest(verified.device)
        token = secrets.token_urlsafe(32)
        with self.transaction() as db:
            prior = db.execute("SELECT * FROM sessions WHERE device=? AND revoked=0", (device,)).fetchone()
            if prior:
                self.revoke(db, prior["sid"], prior["owner"])
            db.execute("INSERT OR IGNORE INTO people(owner) VALUES(?)", (owner,))
            db.execute("INSERT INTO sessions VALUES(?,?,?,?,?,0)",
                       (digest(token), owner, device, verified.expires, self.now()))
            self.record(db, owner, "bind")
        return token

    def auth(self, db, token, device):
        if not isinstance(token, str) or not isinstance(device, str) or not token or not device:
            fail(401)
        sid, now = digest(token), self.now()
        s = db.execute("""SELECT s.*, p.turn,p.active_session,p.phase,p.blocked FROM sessions s
                          JOIN people p ON p.owner=s.owner WHERE s.sid=? AND s.device=? AND s.revoked=0""",
                       (sid, digest(device))).fetchone()
        if not s or now >= min(s["deadline"], s["touched"] + 300) or now < s["touched"]:
            fail(401)
        db.execute("UPDATE sessions SET touched=? WHERE sid=?", (now, sid))
        return s

    def logout(self, token, device):
        with self.transaction() as db:
            s = self.auth(db, token, device)
            self.revoke(db, s["sid"], s["owner"])
