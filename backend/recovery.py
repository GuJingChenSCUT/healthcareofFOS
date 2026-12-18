"""Offline drill for a quiescent test database and externally held high-water mark."""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from .authority import Store


def cut(db):
    audit = list(db.execute("SELECT seq,kind,turn,owner,at FROM audit ORDER BY seq"))
    rows = {name:[list(row) for row in db.execute("SELECT * FROM "+name+" ORDER BY rowid")]
            for name in ["people","sessions","grants","grant_info","ke_index","clearances","events"]}
    rows["audit"]=[list(row) for row in audit]
    return len(audit),sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def recover(snapshot, authoritative, destination, mark):
    """Reject missing/scrambled log prefixes. Never open the earlier image for service."""
    if destination.exists() or not mark:
        raise ValueError("New target and trusted checkpoint required")
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        path = Path(folder)/"stage.db"
        with closing(sqlite3.connect(snapshot.resolve().as_uri()+"?mode=ro",uri=True)) as old, \
                closing(sqlite3.connect(authoritative.resolve().as_uri()+"?mode=ro",uri=True)) as src, \
                closing(sqlite3.connect(path)) as staged:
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
            staged.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        # Link without replacing an existing target.
        os.link(path, destination)
    return len(current)-len(prefix)
