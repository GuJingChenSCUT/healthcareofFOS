"""Offline drill for a quiescent test database and externally held high-water mark."""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time

from .authority import SCHEMA, Store, grant_catalog, verified_link


def cut(db):
    audit = list(db.execute("SELECT seq,kind,turn,owner,at FROM audit ORDER BY seq"))
    rows = {name:[list(row) for row in db.execute("SELECT * FROM "+name+" ORDER BY rowid")]
            for name in ["people","sessions","grants","grant_info","ke_index","clearances","events","ratings","ratings_links"]}
    rows["audit"]=[list(row) for row in audit]
    return len(audit),sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def verify_links(db):
    """Foreign keys alone do not enforce subject identity or receipt semantics."""
    from .checkin import verify_records
    verify_records(db)
    checks = (
        """SELECT 1 FROM grants g
           LEFT JOIN sessions s ON s.sid=g.sid
           LEFT JOIN people p ON p.owner=g.owner
           LEFT JOIN grant_info i ON i.id=g.id
           LEFT JOIN events e ON e.decision=g.id
           WHERE s.owner IS NOT g.owner OR p.owner IS NULL OR i.id IS NULL
              OR (g.state='completed') != (e.decision IS NOT NULL)
              OR (e.decision IS NOT NULL AND (e.owner!=g.owner OR e.kind!='complete'))
              OR (g.state='issued' AND (s.revoked!=0 OR p.blocked IS NOT NULL
                  OR p.phase!='answered' OR p.turn!=g.turn OR p.active_session IS NOT g.sid))
           LIMIT 1""",
        """SELECT 1 FROM people p LEFT JOIN sessions s ON s.sid=p.active_session
           WHERE p.active_session IS NOT NULL AND
                 (s.owner IS NOT p.owner OR s.revoked!=0 OR p.blocked IS NOT NULL)
           LIMIT 1""",
        """SELECT 1 FROM events r LEFT JOIN events target
           ON target.event=r.target AND target.owner=r.owner
           WHERE r.kind='reverse' AND (target.kind IS NOT 'complete' OR target.rowid>=r.rowid)
           LIMIT 1""",
    )
    for query in checks:
        if db.execute(query).fetchone():
            raise ValueError("Ledger ownership or receipt mismatch")
    # Do not infer an old version from today's index. Unrecognized historical
    # grants need their own reviewed catalog before they can be restored.
    catalog = grant_catalog()
    bindings = db.execute("""SELECT DISTINCT g.version,g.rule_ref,i.engine FROM grants g
                             LEFT JOIN grant_info i ON i.id=g.id""")
    if any(not verified_link(catalog, *row) for row in bindings):
        raise ValueError("Unverified version, rule source or engine")
    mismatch = db.execute("""SELECT 1 FROM (
        SELECT balance, SUM(CASE kind WHEN 'complete' THEN 1 WHEN 'reverse' THEN -1 ELSE 0 END)
               OVER (PARTITION BY owner ORDER BY rowid ROWS UNBOUNDED PRECEDING) AS expected
        FROM events) WHERE balance != expected LIMIT 1""").fetchone()
    if mismatch:
        raise ValueError("Event balance mismatch")


def capture(store, destination, *, timeout=5.0):
    """Bounded online copy into a new snapshot. Caller retains the returned cut separately."""
    destination = Path(destination)
    if destination.exists() or timeout <= 0:
        raise ValueError("New snapshot target and positive timeout required")
    store.ensure_active()
    _eligible(store.path, destination)
    until = time.monotonic() + timeout

    def check(*_):
        if time.monotonic() >= until:
            raise TimeoutError("Snapshot deadline reached")
        store.ensure_active()

    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        path = Path(folder)/"copy.db"
        with closing(store.connect(0)) as live, closing(sqlite3.connect(path)) as staged:
            live.execute("PRAGMA query_only=ON")
            live.backup(staged, pages=128, progress=check, sleep=0.02)
            _schema(staged)
            if (staged.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
                    or staged.execute("PRAGMA foreign_key_check").fetchone()):
                raise ValueError("Invalid database")
            verify_links(staged)
            mark = cut(staged)
            staged.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        check()
        _eligible(store.path, destination)
        os.link(path, destination)
    return mark


def recover(snapshot, authoritative, destination, mark):
    """Reject missing/scrambled log prefixes. Never open the earlier image for service."""
    _eligible(snapshot, authoritative, destination)
    if destination.exists() or not mark:
        raise ValueError("New target and trusted checkpoint required")
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        path = Path(folder)/"stage.db"
        with closing(sqlite3.connect(snapshot.resolve().as_uri()+"?mode=ro",uri=True)) as old, \
                closing(sqlite3.connect(authoritative.resolve().as_uri()+"?mode=ro",uri=True)) as src, \
                closing(sqlite3.connect(path)) as staged:
            _schema(old)
            _schema(src)
            prefix=list(old.execute("SELECT * FROM audit ORDER BY seq"))
            current=list(src.execute("SELECT * FROM audit ORDER BY seq"))
            if current[:len(prefix)] != prefix or [r[0] for r in current] != list(range(1,len(current)+1)):
                raise ValueError("Ledger prefix mismatch")
            # Require the complete end-state image as well as the ordered prefix.
            src.backup(staged)
            if cut(staged) != mark or staged.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                raise ValueError("Untrusted or incomplete snapshot")
            if staged.execute("PRAGMA foreign_key_check").fetchall():
                raise ValueError("Referential integrity failed")
            verify_links(staged)
            for owner, in staged.execute("SELECT owner FROM people"):
                n=0
                for kind, recorded in staged.execute("SELECT kind,balance FROM events WHERE owner=? ORDER BY rowid",
                                                      (owner,)):
                    n += {"complete":1,"reverse":-1}.get(kind,0)
                    if n != recorded:
                        raise ValueError("Receipt mismatch")
                if n != Store.balance(staged,owner):
                    raise ValueError("Reconciliation failed")
            with staged:
                staged.execute("UPDATE sessions SET revoked=1")
                staged.execute("UPDATE grants SET state='revoked' WHERE state='issued'")
                staged.execute("UPDATE people SET active_session=NULL,phase='idle',turn=turn+1")
                staged.execute("INSERT INTO audit(owner,at,kind,turn) SELECT owner,unixepoch(),'recovery',turn FROM people")
            verify_links(staged)
            staged.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        # Link without replacing an existing target.
        _eligible(snapshot, authoritative, destination)
        os.link(path, destination)
    return len(current)-len(prefix)


# Offline snapshots must be closed/stable. No SQL is read from the delta.
_TABLES = ("people", "sessions", "grants", "grant_info", "ke_index", "clearances", "events", "ratings", "ratings_links", "audit")
_MUTABLE = {"people", "sessions", "grants"}


def _eligible(*paths):
    for path in paths:
        if path.with_name(path.name + ".suspended").exists():
            raise ValueError("Quarantined image requires independent review")


def _schema(db):
    def definition(conn):
        return [tuple(r) for r in conn.execute(
            "SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name")]
    with closing(sqlite3.connect(":memory:")) as model:
        model.executescript(SCHEMA)
        if definition(db) != definition(model):
            raise ValueError("Unexpected schema")


def _image(path):
    _eligible(path)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        _schema(db)
        rows = {name: {row[0]: row[1:] for row in db.execute(
            "SELECT rowid,* FROM " + name + " ORDER BY rowid")} for name in _TABLES}
        return cut(db), rows


def make_delta(previous, current):
    """Capture a batch between consistent backups. Store seals separately from the batches."""
    old, a = _image(previous)
    new, b = _image(current)
    if new[0] <= old[0]:
        raise ValueError("No audit advance")
    change = {}
    for name in _TABLES:
        if a[name].keys() - b[name].keys():
            raise ValueError("Rows removed")
        changes = []
        for key, row in b[name].items():
            prior = a[name].get(key)
            if prior == row:
                continue
            if prior and (name not in _MUTABLE or prior[0] != row[0]):
                raise ValueError("Immutable history changed")
            changes.append((key, row))
        change[name] = changes
    return json.dumps(dict(before=old, after=new, rows=change),
                      sort_keys=True, separators=(",", ":")).encode()


def _apply(db, batch):
    start = cut(db)
    if (tuple(batch["before"]) != start or batch["after"][0] <= start[0]
            or set(batch["rows"]) != set(_TABLES)):
        raise ValueError("Non-contiguous batch")
    for name in _TABLES:
        columns = [r[1] for r in db.execute("PRAGMA table_info(" + name + ")")]
        for key, row in batch["rows"][name]:
            if type(key) is not int or key <= 0 or len(row) != len(columns):
                raise ValueError("Malformed record")
            existing = db.execute("SELECT * FROM " + name + " WHERE rowid=?", (key,)).fetchone()
            if existing:
                if name not in _MUTABLE or existing[0] != row[0]:
                    raise ValueError("Unexpected overwrite")
                assignments = ",".join(c + "=?" for c in columns)
                db.execute(f"UPDATE {name} SET {assignments} WHERE rowid=?", [*row, key])
            elif name == "audit":
                if key != row[0]:
                    raise ValueError("Changed audit sequence")
                db.execute("INSERT INTO audit VALUES(?,?,?,?,?)", row)
            else:
                fields = ",".join(["rowid", *columns])
                values = ",".join(["?"] * (len(columns) + 1))
                db.execute(f"INSERT INTO {name} ({fields}) VALUES ({values})", [key, *row])
    if cut(db) != tuple(batch["after"]):
        raise ValueError("Batch reconciliation failed")


def recover_batches(base, batches, destination, *, seals, mark):
    """Replay offline deltas without the latest database. Require independent ordered digests."""
    _eligible(base, destination)
    if (destination.exists() or not mark or not batches or len(seals) != len(batches)
            or any(sha256(raw).hexdigest() != seal for raw, seal in zip(batches, seals))):
        raise ValueError("Invalid recovery chain")
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        path = Path(folder)/"candidate.db"
        with closing(sqlite3.connect(base.resolve().as_uri()+"?mode=ro", uri=True)) as src, \
                closing(sqlite3.connect(path)) as staged:
            _schema(src)
            src.backup(staged)
            staged.execute("PRAGMA foreign_keys=ON")
            for raw in batches:
                with staged:
                    _apply(staged, json.loads(raw))
        # The final reconciler enforces all receipt balances, a full audit
        # prefix and fresh credentials before publishing without replacement.
        return recover(base, path, destination, mark)
