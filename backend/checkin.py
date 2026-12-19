"""Optional, authenticated self-reports. The action ledger remains independent."""
from typing import Literal

from pydantic import Field

from .authority import fail, digest
from .ratings import ENGINES, FORM, ITEMS, WINDOW, difference, focus, observations
from .wire import Wire

class Points(Wire):
    nut: int = Field(ge=0, le=10)
    mov: int = Field(ge=0, le=10)
    rec: int = Field(ge=0, le=10)


class Delta(Wire):
    nut: int = Field(ge=-10, le=10)
    mov: int = Field(ge=-10, le=10)
    rec: int = Field(ge=-10, le=10)


class Topic(Wire):
    keys: list[Literal["nut", "mov", "rec"]]
    reason: Literal["drop", "relative", "equal"]


class Method(Wire):
    engine: Literal["nut", "mov", "rec"]
    title: str = Field(min_length=1, max_length=120)
    days: int = Field(ge=1)
    samples: int = Field(ge=1)
    improved: int = Field(ge=0)
    lower: int = Field(ge=0)
    median: float = Field(ge=-10, le=10)
    highlight: bool


class Summary(Wire):
    form: Literal["state-1"]
    items: dict[str, list[str]] = Field(default_factory=lambda: {k: list(v) for k, v in ITEMS.items()})
    initial: Points | None
    latest: Points | None
    change: Delta | None
    topic: Topic | None
    methods: list[Method]
    before: Points | None = None
    delta: Delta | None = None
    saved: Points | None = None


def points(row):
    return {k: row[k] for k in ENGINES}


def link(store, db, s, key, card):
    """Called only after all safety checks, in the same transaction as the grant."""
    if key is None:
        return
    now = store.now()
    row = db.execute("""SELECT key,sid,event,at FROM ratings WHERE owner=?
                        ORDER BY rowid DESC LIMIT 1""", (s["owner"],)).fetchone()
    if (not row or row["key"] != key or row["sid"] != s["sid"] or row["event"] is not None
            or not 0 <= now-row["at"] <= WINDOW or
            db.execute("SELECT 1 FROM ratings_links WHERE owner=? AND prior=?",
                       (s["owner"], key)).fetchone()):
        fail()
    method = digest(f"{card.title}\0{card.action}\0{card.seconds}")
    db.execute("INSERT INTO ratings_links VALUES(?,?,?,?,?,?)",
               (card.decision, s["owner"], key, now, card.title, method))


def _active(store, db, token, device):
    s = store.auth(db, token, device)
    if s["blocked"]:
        fail()
    store.require_profile(db)
    return s


def _completed(store, db, s, event):
    row = db.execute("""SELECT b.*, e.at AS finished, g.id AS decision, g.turn AS linked_turn
        FROM events e JOIN grants g ON g.id=e.decision AND e.owner=g.owner
        JOIN ratings_links l ON l.decision=g.id AND l.owner=e.owner
        JOIN ratings b ON b.owner=e.owner AND b.key=l.prior AND b.sid=g.sid
        WHERE e.owner=? AND g.sid=? AND e.event=? AND e.kind='complete'
          AND g.state='completed' AND e.at>=l.at AND b.event IS NULL
          AND NOT EXISTS(SELECT 1 FROM events r WHERE r.owner=e.owner AND r.target=e.event)""",
        (s["owner"], s["sid"], event)).fetchone()
    if (not row or s["turn"] != row["linked_turn"] or s["active_session"] != s["sid"]
            or not 0 <= store.now()-row["finished"] <= WINDOW):
        fail()
    store._require_grant_link(db, row["decision"])
    return row


def _summarize(db, owner):
    # Reversals remove the affected observation without rewriting the history.
    query = """SELECT nut,mov,rec FROM ratings q WHERE owner=? AND
        (event IS NULL OR NOT EXISTS(
         SELECT 1 FROM events r WHERE r.owner=q.owner AND r.target=q.event)) ORDER BY q.rowid """
    first = db.execute(query + "ASC LIMIT 1", (owner,)).fetchone()
    if not first:
        return dict(form=FORM, initial=None, latest=None, change=None, topic=None, methods=[])
    initial = points(first)
    latest = points(db.execute(query + "DESC LIMIT 1", (owner,)).fetchone())
    rows = db.execute("""SELECT g.rule_ref,l.method,l.label,e.at,i.engine,
        a.nut-b.nut AS nut,a.mov-b.mov AS mov,a.rec-b.rec AS rec
        FROM ratings_links l JOIN grants g ON g.id=l.decision AND g.owner=l.owner
        JOIN grant_info i ON i.id=g.id
        JOIN events e ON e.decision=g.id AND e.owner=l.owner AND e.kind='complete'
        JOIN ratings b ON b.owner=l.owner AND b.key=l.prior AND b.sid=g.sid
        JOIN ratings a ON a.owner=l.owner AND a.event=e.event AND a.sid=g.sid
        WHERE l.owner=? AND g.state='completed' AND b.event IS NULL
          AND NOT EXISTS(SELECT 1 FROM events r WHERE r.owner=e.owner AND r.target=e.event)
        ORDER BY a.rowid DESC LIMIT 200""", (owner,))
    pairs = [((r["rule_ref"], r["method"]), r["engine"], r["label"], r["at"], r[r["engine"]]) for r in rows]
    return dict(form=FORM, initial=initial, latest=latest, change=difference(latest, initial),
                topic=focus(latest, initial), methods=observations(pairs))


def read(store, token, device):
    with store.transaction() as db:
        s = _active(store, db, token, device)
        return Summary(**_summarize(db, s["owner"]))


def save(store, token, device, survey):
    with store.transaction() as db:
        s = _active(store, db, token, device)
        owner = s["owner"]
        scores = survey.points()
        prior = _completed(store, db, s, survey.event) if survey.event else None
        old = db.execute("SELECT * FROM ratings WHERE owner=? AND key=?",
                         (owner, survey.key)).fetchone()
        if old:
            if old["sid"] != s["sid"] or points(old) != scores or old["event"] != survey.event:
                fail()
        else:
            if prior:
                last = db.execute("SELECT key FROM ratings WHERE owner=? ORDER BY rowid DESC LIMIT 1",
                                  (owner,)).fetchone()
                if last["key"] != prior["key"]:
                    fail()
            elif db.execute("SELECT 1 FROM grants WHERE owner=? AND state='issued'", (owner,)).fetchone():
                fail()
            db.execute("INSERT INTO ratings VALUES(?,?,?,?,?,?,?,?,?)",
                       (owner, survey.key, s["sid"], store.now(), FORM,
                        *(scores[k] for k in ENGINES), survey.event))
            store.record(db, owner, "rating:" + survey.stage)
        before = points(prior) if prior else None
        return Summary(**_summarize(db, owner), saved=scores, before=before,
                       delta=difference(scores, before) if prior else None)


def verify_records(db):
    # Validate the tenant/session, time order and actual completion in a restored image.
    queries = (
        """SELECT 1 FROM ratings a LEFT JOIN sessions s ON s.sid=a.sid
           LEFT JOIN events e ON e.owner=a.owner AND e.event=a.event
           LEFT JOIN ratings_links l ON l.decision=e.decision
           LEFT JOIN grants g ON g.id=l.decision
           WHERE s.owner IS NOT a.owner OR (a.event IS NOT NULL AND
             (e.kind IS NOT 'complete' OR l.owner IS NOT a.owner OR g.sid IS NOT a.sid
               OR e.at<l.at OR a.at-e.at NOT BETWEEN 0 AND ?)) LIMIT 1""",
        """SELECT 1 FROM ratings_links l LEFT JOIN grants g ON g.id=l.decision
           LEFT JOIN ratings b ON b.owner=l.owner AND b.key=l.prior
           WHERE g.owner IS NOT l.owner OR g.sid IS NOT b.sid OR b.event IS NOT NULL
              OR l.at-b.at NOT BETWEEN 0 AND ? OR l.at>g.deadline LIMIT 1""",
    )
    for query in queries:
        if db.execute(query, (WINDOW,)).fetchone():
            raise ValueError("Invalid assessment linkage")
