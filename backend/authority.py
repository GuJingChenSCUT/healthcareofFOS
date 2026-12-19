"""Authority for the isolated integration run. No browser-supplied subject IDs."""
from collections import deque
from contextlib import closing, contextmanager
from threading import Event, Lock
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import hmac
import os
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
CREATE TABLE IF NOT EXISTS grants(
    id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES people(owner),
    sid TEXT NOT NULL REFERENCES sessions(sid), turn INTEGER NOT NULL,
    version TEXT NOT NULL, rule_ref TEXT NOT NULL, deadline INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('issued','revoked','completed')),
    UNIQUE(owner,turn)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_grant ON grants(owner) WHERE state='issued';
CREATE TABLE IF NOT EXISTS ke_index(
    version TEXT NOT NULL, rid TEXT NOT NULL, engine TEXT NOT NULL,
    action_hash TEXT NOT NULL, PRIMARY KEY(version, rid)
);
CREATE TABLE IF NOT EXISTS grant_info(
    id TEXT PRIMARY KEY REFERENCES grants(id), engine TEXT NOT NULL CHECK(engine IN ('nut','mov','rec'))
);
CREATE TABLE IF NOT EXISTS clearances(
    evidence TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES people(owner), turn INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS events(
    owner TEXT NOT NULL REFERENCES people(owner),
    event TEXT NOT NULL, decision TEXT, at INTEGER NOT NULL, target TEXT,
    kind TEXT NOT NULL CHECK(kind IN ('complete','reverse','sleep','followup')),
    balance INTEGER NOT NULL CHECK(balance>=0),
    PRIMARY KEY(owner,event), UNIQUE(owner,decision), UNIQUE(owner,target),
    FOREIGN KEY(owner,target) REFERENCES events(owner,event),
    FOREIGN KEY(decision) REFERENCES grants(id),
    CHECK ((kind='complete')=(decision IS NOT NULL)),
    CHECK ((kind='reverse')=(target IS NOT NULL))
);
CREATE TRIGGER IF NOT EXISTS immutable_updates BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS immutable_deletes BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT,'append only'); END;

CREATE TABLE IF NOT EXISTS ratings(
    owner TEXT NOT NULL REFERENCES people(owner), key TEXT NOT NULL,
    sid TEXT NOT NULL REFERENCES sessions(sid),
    at INTEGER NOT NULL, form TEXT NOT NULL CHECK(form='state-1'),
    nut INTEGER NOT NULL CHECK(nut BETWEEN 0 AND 10),
    mov INTEGER NOT NULL CHECK(mov BETWEEN 0 AND 10),
    rec INTEGER NOT NULL CHECK(rec BETWEEN 0 AND 10),
    event TEXT, PRIMARY KEY(owner,key), UNIQUE(owner,event),
    FOREIGN KEY(owner,event) REFERENCES events(owner,event)
) STRICT;
CREATE TABLE IF NOT EXISTS ratings_links(
    decision TEXT PRIMARY KEY REFERENCES grants(id),
    owner TEXT NOT NULL, prior TEXT NOT NULL, at INTEGER NOT NULL,
    label TEXT NOT NULL CHECK(length(label) BETWEEN 1 AND 120),
    method TEXT NOT NULL CHECK(length(method)=64),
    UNIQUE(owner,prior), FOREIGN KEY(owner,prior) REFERENCES ratings(owner,key)
) STRICT;
CREATE INDEX IF NOT EXISTS ratings_by_time ON ratings(owner,at);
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


def grant_catalog():
    """Use the verified local version, never a client-supplied engine or namespace."""
    from . import actions
    version = actions.VERSION
    entries = {}
    for code in actions.PUBLIC["matches"]:
        if code in actions.RULES:
            rule = actions.RULES[code]
            rid = rule["id"]
            entries[f"public/{version}/{rid}"] = (rule["engine"], "示例 · " + rid)
    for _, rid, engine, code in actions.PRIVATE:
        if code != "SLEEP_LOG":
            entries[f"private/{version}/{rid}"] = (engine, "受控 · " + rid)
    entries[f"general/{version}/CHECK_IN"] = (actions.PUBLIC["fallback"]["engine"], "通用")
    return entries


def verified_link(catalog, version, reference, engine):
    from .actions import VERSION
    expected = catalog.get(reference)
    return version == VERSION and expected is not None and engine == expected[0]


class ProfileUnavailable(HTTPException):
    """Internal cause only. Every unverified profile has the same wire response."""
    def __init__(self, reason):
        super().__init__(status_code=503, detail="request not permitted")
        self.reason = reason


class QueueTimeout(sqlite3.OperationalError):
    pass


class Store:
    def __init__(self, filename: Path, clock=time.time, timeout=3.0):
        self.path, self.clock, self.timeout = Path(filename), clock, timeout
        self._waiting = deque()
        self._mutex = Lock()
        self._publish = Lock()
        self._departure_key = secrets.token_bytes(32)
        self._halted = Event()
        self._marker = self.path.with_name(self.path.name + ".suspended")
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    def suspended(self):
        if self._halted.is_set():
            return True
        try:
            self._marker.stat()
        except FileNotFoundError:
            return False
        except OSError:
            pass
        self._halted.set()
        return True

    def suspend(self):
        """Terminal for this isolated instance. No web or automatic resume."""
        with self._publish:
            self._halted.set()
            # No session id, subject or text. Independent of SQLite writer admission.
            with self._marker.open("ab") as flag:
                flag.flush()
                os.fsync(flag.fileno())

    def _proof(self, sid, device_hash):
        message = ("logout/" + sid + "/" + device_hash).encode("ascii")
        return hmac.digest(self._departure_key, message, "sha256").hex()

    def departure_ticket(self, token, device):
        # Return only after authenticated progress. Never accepted for ordinary operations.
        return self._proof(digest(token), digest(device))

    def _departing(self, db, proof, device):
        row = db.execute("""SELECT s.*,p.blocked FROM sessions s JOIN people p ON p.owner=s.owner
                            WHERE s.device=? AND s.revoked=0""", (digest(device),)).fetchone()
        if (not row or not proof.isascii() or
                not hmac.compare_digest(proof, self._proof(row["sid"], row["device"]))):
            return None
        return row

    def stop_on_failed_revoke(self, token, device, departure_only=False):
        # A read-only WAL snapshot can authenticate even while a writer is busy.
        # Unknown credentials must not be able to take an operating host offline.
        try:
            with closing(self.connect(0)) as db:
                db.execute("PRAGMA query_only=ON")
                if departure_only:
                    row = self._departing(db, token, device)
                else:
                    row = db.execute("""SELECT deadline,touched FROM sessions
                                  WHERE sid=? AND device=? AND revoked=0""",
                                  (digest(token), digest(device))).fetchone()
                if not row or self.now() >= min(row["deadline"], row["touched"] + 300):
                    return False
        except sqlite3.Error:
            # Authority is unverifiable. No ordinary actions can be trusted.
            pass
        self.suspend()
        return True

    def ensure_active(self):
        if self.suspended():
            fail(503)

    def connect(self, remaining=None):
        wait = self.timeout if remaining is None else remaining
        db = sqlite3.connect(self.path, timeout=wait, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def now(self):
        return int(self.clock())

    @contextmanager
    def _writer(self):
        # BEGIN IMMEDIATE admits only one writer. Queue per Store in arrival order
        # instead of having the same process compete for the SQLite busy handler.
        # Cross-process exclusion remains in SQLite. Never retry a mutation.
        waiter = Event()
        deadline = time.monotonic() + self.timeout
        with self._mutex:
            self._waiting.append(waiter)
            if len(self._waiting) == 1:
                waiter.set()
        try:
            if not waiter.wait(max(0, deadline - time.monotonic())):
                raise QueueTimeout("writer queue timed out")
            yield max(0, deadline - time.monotonic())
        finally:
            with self._mutex:
                self._waiting.remove(waiter)
                if self._waiting:
                    self._waiting[0].set()

    @contextmanager
    def transaction(self):
        started = time.monotonic()
        phase = "writer_queue"
        try:
            with self._writer() as wait:
                phase = "connect"
                with closing(self.connect(wait)) as db:
                    phase = "begin"
                    db.execute("BEGIN IMMEDIATE")
                    try:
                        phase = "statement"
                        yield db
                        with self._publish:
                            if db.total_changes:
                                self.ensure_active()
                            phase = "commit"
                            db.commit()
                    except BaseException:
                        db.rollback()
                        raise
        except sqlite3.Error as exc:
            # No SQL, filenames, caller tokens or user content in diagnostics.
            exc.store_phase = phase
            exc.store_ms = round((time.monotonic() - started) * 1000, 1)
            raise

    def record(self, db, owner, kind):
        db.execute("INSERT INTO audit(owner,at,kind,turn) SELECT owner,?,?,turn FROM people WHERE owner=?",
                   (self.now(), kind, owner))

    def revoke(self, db, sid, owner):
        db.execute("UPDATE grants SET state='revoked' WHERE sid=? AND state='issued'", (sid,))
        db.execute("UPDATE sessions SET revoked=1 WHERE sid=?", (sid,))
        db.execute("""UPDATE people SET active_session=NULL, turn=turn+1, phase='idle'
                      WHERE owner=? AND active_session=?""", (owner, sid))
        self.record(db, owner, "logout")

    def bind(self, verified: Verified):
        self.ensure_active()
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
        self.ensure_active()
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

    def logout(self, token, device, departure_only=False, *, safety=None):
        with self.transaction() as db:
            if departure_only:
                s = self._departing(db, token, device)
                now = self.now()
                if not s or now < s["touched"] or now >= min(s["deadline"], s["touched"]+300):
                    fail(401)
            else:
                s = self.auth(db, token, device)
            if safety is not None:
                if safety not in {"urgent", "pause"}:
                    fail(422)
                if not s["blocked"] or (safety == "urgent" and s["blocked"] != "urgent"):
                    self._block(db, s, safety, "all")
            self.revoke(db, s["sid"], s["owner"])

    def _invalidate(self, db, owner):
        db.execute("UPDATE grants SET state='revoked' WHERE owner=? AND state='issued'", (owner,))

    def start(self, token, device, kind):
        from .wire import Ack, Start
        Start(kind=kind)
        with self.transaction() as db:
            s = self.auth(db, token, device)
            self._invalidate(db, s["owner"])
            # A held user may receive a stop acknowledgement, never an active
            # action session. This must also be true at a backup boundary.
            if s["blocked"]:
                active, phase = None, "blocked" if kind == "cancel" else "held"
            else:
                active, phase = s["sid"], "idle" if kind == "cancel" else "open"
            db.execute("UPDATE people SET turn=turn+1, active_session=?, phase=? WHERE owner=?",
                       (active, phase, s["owner"]))
            self.record(db, s["owner"], "begin:" + kind)
            return Ack(turn=s["turn"]+1, revoked=True, blocked=s["blocked"])

    def _block(self, db, s, status, scope):
        self._invalidate(db, s["owner"])
        if s["blocked"] == "urgent":
            status = "urgent"
        db.execute("""UPDATE people SET blocked=?, scope=?, phase='blocked', turn=turn+1,
                      active_session=NULL WHERE owner=?""", (status, scope, s["owner"]))
        self.record(db, s["owner"], status)
        return status

    def restrict(self, token, device, signal):
        from .policy import classify
        decision = classify(signal.text) if signal.text else {}
        status = "urgent" if "urgent" in (signal.status, decision.get("status")) else "pause"
        with self.transaction() as db:
            s = self.auth(db, token, device)
            return self._block(db, s, status, decision.get("scope", "all"))

    def release(self, owner, turn, proof, verifier=None):
        # Internal only. A trusted reviewer must bind the full scope, turn and unique reference.
        if verifier is None or not proof or verifier(owner, turn, proof) is not True:
            fail(403)
        with self.transaction() as db:
            changed = db.execute("""UPDATE people SET blocked=NULL, scope=NULL, phase='idle',
                active_session=NULL, turn=turn+1 WHERE owner=? AND turn=? AND blocked IS NOT NULL""",
                (owner, turn)).rowcount
            if changed != 1:
                fail()
            db.execute("INSERT INTO clearances VALUES(?,?,?)", (digest(proof), owner, turn))
            self.record(db, owner, "cleared")

    def index_rules(self, version, rules):
        # Only after controlled-profile verification on the trusted host.
        rows = sorted((version,rid,engine,digest(code)) for _,rid,engine,code in rules)
        if len(rows) != 25:
            fail(503)
        with self.transaction() as db:
            db.executemany("INSERT OR IGNORE INTO ke_index VALUES(?,?,?,?)", rows)
            actual = db.execute("SELECT * FROM ke_index WHERE version=? ORDER BY rid",(version,))
            if [tuple(row) for row in actual] != rows:
                fail(503)

    @staticmethod
    def require_profile(db):
        from . import actions, surface
        # Validate inside the transaction, including all other active KE entries.
        expected = sorted((rid, engine, digest(code)) for _, rid, engine, code in actions.PRIVATE)
        current = db.execute("""SELECT rid,engine,action_hash FROM ke_index
                           WHERE version=? ORDER BY rid""", (actions.VERSION,))
        if [tuple(r) for r in current] != expected or (expected and len(expected) != 25):
            raise ProfileUnavailable("index_mismatch")
        try:
            if actions.VERSION != actions.fingerprint():
                raise ProfileUnavailable("rules_mismatch")
        except OSError:
            raise ProfileUnavailable("rules_unavailable") from None
        if not surface.available():
            raise ProfileUnavailable("surface_unavailable")

    def ledger(self, token, device):
        # Fixed UTC+8 day boundary in this simulation. No invented past entries.
        with self.transaction() as db:
            s = self.auth(db, token, device)
            now = self.now()
            start = (now+28800)//86400*86400-28800
            today = dict(nut=0, mov=0, rec=0)
            rows = db.execute("""SELECT i.engine, count(*) AS n FROM events e
                     LEFT JOIN grant_info i ON e.decision=i.id
                     WHERE e.owner=? AND e.kind='complete' AND e.at>=? AND e.at<?
                     AND NOT EXISTS(SELECT 1 FROM events r WHERE r.owner=e.owner AND r.target=e.event)
                     GROUP BY i.engine""",(s["owner"], start, start+86400))
            for row in rows:
                if row["engine"] not in today:
                    fail(503)
                today[row["engine"]] = row["n"]
            recent = db.execute("""SELECT balance FROM events WHERE owner=?
                       AND kind IN ('complete','reverse') ORDER BY rowid DESC LIMIT 14""",(s["owner"],))
            curve = [r[0] for r in recent][::-1]
            n = self.balance(db, s["owner"])
            if (curve and curve[-1]!=n) or sum(today.values())>n:
                fail(503)
            return dict(count=n, cells=n//3, today=today, curve=curve, zone="UTC+08:00")

    def _apply_safety(self, accepted, turn, candidate):
        """A validated safety report belongs to the subject who submitted it.

        An ordinary answer must still match the current session and turn. A
        safety report can only revoke. It cannot transfer to a replacement
        occupant or undo a later reviewed clearance.
        """
        from .wire import Block
        with self.transaction() as db:
            self.ensure_active()
            owner = accepted["owner"]
            if db.execute("SELECT 1 FROM clearances WHERE owner=? AND turn>=?",
                          (owner, turn)).fetchone():
                fail()
            current = db.execute("SELECT owner, blocked FROM people WHERE owner=?", (owner,)).fetchone()
            if not current:
                fail()
            outcome = self._block(db, current, candidate["status"], candidate["scope"])
            session = db.execute("""SELECT deadline,touched FROM sessions
                        WHERE sid=? AND owner=? AND device=? AND revoked=0""",
                        (accepted["sid"], owner, accepted["device"])).fetchone()
            now = self.now()
            valid = session and session["touched"] <= now < min(session["deadline"], session["touched"] + 300)
        # Do not roll back the veto on logout. No reply data to a departed user.
        if not valid:
            fail(401)
        return Block(turn=turn, status=outcome)

    def decide(self, token, device, request, wording, *, evaluate=None):
        from . import actions, policy, wire
        # First authenticate without holding a write lock during rule evaluation.
        def check(db):
            s = self.auth(db, token, device)
            if request.turn != s["turn"]:
                fail()
            if s["blocked"]:
                # This turn can only acknowledge a hold or make it stronger.
                if s["phase"] != "held" or s["active_session"] is not None:
                    fail()
            elif s["active_session"] != s["sid"] or s["phase"] != "open":
                fail()
            return s

        with self.transaction() as db:
            accepted = check(db)
        if evaluate is None:
            candidate = policy.select(request.original, request.edited, self_confirmed=request.self_confirmed)
        else:
            candidate = evaluate(request.original, request.edited)
        turn, status = request.turn, candidate["status"]
        if status in ("urgent", "pause"):
            return self._apply_safety(accepted, turn, candidate)
        with self.transaction() as db:
            s = check(db)
            owner = s["owner"]
            if s["blocked"]:
                db.execute("UPDATE people SET phase='blocked' WHERE owner=?", (owner,))
                return wire.Block(turn=turn, status=s["blocked"])
            db.execute("UPDATE people SET phase='answered' WHERE owner=?", (owner,))
            if status != "card":
                return wire.Block(turn=turn, status=status)
            self.require_profile(db)
            visible = actions.present(candidate, actions.DISPLAY)
            ref = candidate.get("rule_id")
            origin = candidate.get("namespace")
            if origin == "private":
                if not db.execute("""SELECT 1 FROM ke_index WHERE
                       version=? AND rid=? AND engine=? AND action_hash=?""",
                       (actions.VERSION,ref,visible["engine"],digest(candidate["code"]))).fetchone():
                    fail(503)
                reference = "受控 · " + ref
            elif origin == "public" and ref:
                reference = "示例 · " + ref
            elif origin == "general" and candidate.get("code") == "CHECK_IN":
                reference = "通用"
            else:
                fail(503)
            card = wire.Action(**visible, reference=reference, decision=secrets.token_hex(16), turn=turn,
                               intro=wording[0], source=wording[1])
            db.execute("INSERT INTO grants VALUES(?,?,?,?,?,?,?,'issued')",
                       (card.decision, owner, s["sid"], turn, actions.VERSION,
                        actions.identity(candidate), self.now()+90))
            db.execute("INSERT INTO grant_info VALUES(?,?)", (card.decision,card.engine))
            from .checkin import link
            link(self, db, s, request.assessment, card)
            self.record(db, owner, "issued")
            return card

    @staticmethod
    def _require_grant_link(db, decision, card=None):
        row = db.execute("""SELECT g.version,g.rule_ref,i.engine FROM grants g
                            LEFT JOIN grant_info i ON i.id=g.id WHERE g.id=?""",
                         (decision,)).fetchone()
        catalog = grant_catalog()
        if not row or not verified_link(catalog, *row):
            raise ProfileUnavailable("invalid_rule_link")
        if card is not None and (card.engine, card.reference) != catalog[row["rule_ref"]]:
            raise ProfileUnavailable("card_link_mismatch")

    def can_render(self, token, device, card):
        from . import actions
        with self.transaction() as db:
            s = self.auth(db, token, device)
            active = db.execute("""SELECT id FROM grants WHERE id=? AND owner=? AND sid=?
                  AND turn=? AND state='issued' AND deadline>? AND version=?""",
                  (card.decision, s["owner"], s["sid"], s["turn"], self.now(), actions.VERSION)).fetchone()
            if s["blocked"] or s["phase"] != "answered" or not active:
                fail()
            self.require_profile(db)
            self._require_grant_link(db, card.decision, card)

    @staticmethod
    def balance(db, owner):
        return db.execute("""SELECT coalesce(sum(CASE kind WHEN 'complete' THEN 1
            WHEN 'reverse' THEN -1 ELSE 0 END),0) FROM events WHERE owner=?""", (owner,)).fetchone()[0]

    def progress(self, token, device):
        from .wire import Progress
        with self.transaction() as db:
            s = self.auth(db, token, device)
            n = self.balance(db, s["owner"])
            return Progress(count=n, cells=n // 3)

    def finish(self, token, device, confirmation):
        from . import actions, wire
        if not isinstance(confirmation, wire.Confirm) or confirmation.confirmed is not True:
            fail(422)
        event, decision = confirmation.event, confirmation.decision

        def receipt(n):
            return wire.Receipt(status="credited", event=event, decision=decision, count=n, cells=n // 3)

        with self.transaction() as db:
            s = self.auth(db, token, device)
            owner = s["owner"]
            previous = db.execute("SELECT * FROM events WHERE owner=? AND event=?", (owner, event)).fetchone()
            if previous:
                if previous["decision"] != decision or previous["kind"] != "complete":
                    fail()
                self.require_profile(db)
                self._require_grant_link(db, decision)
                return receipt(previous["balance"])
            if s["blocked"] or s["active_session"] != s["sid"] or s["phase"] != "answered":
                fail()
            self.require_profile(db)
            updated = db.execute("""UPDATE grants SET state='completed'
                WHERE id=? AND owner=? AND sid=? AND turn=? AND version=?
                AND deadline>? AND state='issued'""",
                (decision, owner, s["sid"], s["turn"], actions.VERSION, self.now())).rowcount
            if updated != 1:
                fail()
            self._require_grant_link(db, decision)
            n = self.balance(db, owner) + 1
            db.execute("INSERT INTO events VALUES(?,?,?,?,NULL,'complete',?)",
                       (owner, event, decision, self.now(), n))
            self.record(db, owner, "complete")
            return receipt(n)

    def correct(self, owner, target, event, authorize=None):
        # Never exposed as a client action. A second reversal cannot reduce the total.
        if authorize is None or authorize(owner, target, event) is not True:
            fail(403)
        with self.transaction() as db:
            prior = db.execute("SELECT * FROM events WHERE owner=? AND event=?", (owner,event)).fetchone()
            if prior:
                if prior["target"] != target or prior["kind"] != "reverse":
                    fail()
                return prior["balance"]
            found = db.execute("SELECT kind FROM events WHERE owner=? AND event=?", (owner,target)).fetchone()
            duplicate = db.execute("SELECT 1 FROM events WHERE owner=? AND target=?", (owner,target)).fetchone()
            if not found or found["kind"] != "complete" or duplicate:
                fail()
            n = self.balance(db, owner)-1
            db.execute("INSERT INTO events VALUES(?,?,NULL,?,?,'reverse',?)",
                       (owner, event, self.now(), target, n))
            self.record(db, owner, "reverse")
            return n

    def reconcile(self, legacy):
        """Read-only shadow comparison. Unattributed history never creates a credit."""
        with self.transaction() as db:
            checked = []
            for record in legacy:
                key = (record.get("owner"), record.get("event"), record.get("decision"))
                exact = all(key) and db.execute("""SELECT 1 FROM events WHERE owner=? AND event=?
                      AND decision=? AND kind='complete'""", key).fetchone()
                checked.append("matched" if exact else "quarantined")
            return checked
