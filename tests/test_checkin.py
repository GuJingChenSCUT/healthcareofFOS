"""Synthetic sessions and reversible state-1 measurements only."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend import recovery
from backend.authority import Store, Verified
from backend.integration import build


def key():
    return uuid4().hex


def survey(event=None, answers=None):
    return dict(form="state-1", stage="after" if event else "before", key=key(), event=event,
                consent=True, answers=answers or [1, 2, 4, 4, 3, 3])


def connect(store, who="a", device="bed"):
    token = store.bind(Verified("lab", who, device, store.now()+5000))
    client = TestClient(build(store, examples=True))
    client.headers.update({"Authorization": "Bearer "+token, "X-Device": device})
    return client


@pytest.fixture
def lab(tmp_path):
    now = [100000]
    store = Store(tmp_path/"isolated.db", clock=lambda: now[0])
    with connect(store) as client:
        yield store, client, now


def issue(c, before=None, text="我总忘记喝水"):
    turn = c.post("/turn", json={"kind": "text"}).json()["turn"]
    return c.post("/decision", json=dict(turn=turn, original=text, edited=text, assessment=before))


def record(c, before=None, text="我总忘记喝水"):
    decision = issue(c, before, text).json()["decision"]
    event = key()
    r = c.post("/finish", json=dict(event=event, decision=decision, confirmed=True))
    assert r.status_code == 200
    return event


def save(c, data):
    r = c.post("/assessment", json=data)
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    assert len(r.headers["x-request-id"]) == 32
    return r.json()


def test_baseline_pair_and_reversal(lab):
    store, c, _ = lab
    assert c.get("/assessment").json()["initial"] is None
    before = survey()
    a = save(c, before)
    assert a == save(c, before)
    assert a["initial"] == a["latest"] == dict(nut=3, mov=8, rec=6)
    assert a["topic"]["keys"] == ["nut"] and a["delta"] is None
    assert c.get("/progress").json()["count"] == 0
    event = record(c, before["key"])
    after = survey(event, [4, 4, 2, 3, 3, 3])
    b = save(c, after)
    assert b == save(c, after)
    assert b["before"] == a["initial"] and b["delta"] == dict(nut=5, mov=-3, rec=0)
    assert b["methods"][0]["median"] == 5 and not b["methods"][0]["highlight"]
    assert b["topic"]["keys"] == ["mov"]
    assert c.get("/progress").json()["count"] == 1
    assert c.post("/assessment", json=survey(event)).status_code == 409
    with store.transaction() as db:
        owner = db.execute("SELECT owner FROM events").fetchone()[0]
        assert db.execute("SELECT count(*) FROM ratings").fetchone()[0] == 2
        assert "answers" not in {r[1] for r in db.execute("PRAGMA table_info(ratings)")}
    store.correct(owner, event, key(), lambda *args: True)
    assert c.get("/assessment").json() == a | {"saved": None}
    assert c.post("/assessment", json=after).status_code == 409


def test_separate_initial_and_action_delta(lab):
    _, c, _ = lab
    base = save(c, survey())["initial"]
    current = survey(answers=[2]*6)
    save(c, current)
    result = save(c, survey(record(c, current["key"]), [3]*6))
    assert result["initial"] == base
    assert result["delta"] == dict(nut=2, mov=2, rec=2)
    assert result["change"] == dict(nut=3, mov=-2, rec=0)


@pytest.mark.parametrize("text,status", [
    ("我现在胸口发紧冒冷汗，想运动", "urgent"), ("喝水就咳，忘记喝水", "pause"),
    ("我不想做任务", "refused"), ("蓝色星球xyz", "clarify"),
    ("随意输入无关文本", "clarify"), ("我午睡后累", "clarify")
])
def test_no_card_from_low_ratings_or_during_hold(lab, text, status):
    store, c, _ = lab
    before = survey(answers=[0]*6)
    save(c, before)
    assert issue(c, before["key"], text).json()["status"] == status
    if status in {"urgent", "pause"}:
        assert c.post("/assessment", json=survey()).status_code == c.get("/assessment").status_code == 409
    with store.transaction() as db:
        for name in ("ratings_links", "events", "grants"):
            assert not db.execute("SELECT 1 FROM "+name).fetchone()


def test_different_users_devices_departures_and_missing_pairs(lab):
    store, c, _ = lab
    b = survey()
    save(c, b)
    event = record(c, b["key"])
    for who in ("a", "b"):
        with connect(store, who, "second") as alt:
            if who == "b":
                assert alt.get("/assessment").json()["latest"] is None
            assert alt.post("/assessment", json=survey(event)).status_code == 409
            assert issue(alt, b["key"]).status_code == 409
    assert c.post("/assessment", json=survey(record(c))).status_code == 409
    assert c.post("/logout", json={}).status_code == 204
    assert c.get("/assessment").status_code == c.post("/assessment", json=survey()).status_code == 401
    assert c.get("/assessment", headers={"Origin":"https://elsewhere.invalid"}).status_code == 403


def test_missing_or_invalid_arguments_do_not_change_ledger(lab):
    store, c, _ = lab
    b = survey()
    for update in [{"consent":False}, {"form":"v2"}, {"answers":[3]*7}, {"owner":"b"}, {"points":9}]:
        assert c.post("/assessment", json=b | update).status_code == 422
    assert c.get("/assessment").json()["latest"] is None
    save(c, b)
    assert c.post("/assessment", json=b | {"answers":[1]*6}).status_code == 409
    assert issue(c, key()).status_code == 409
    with store.transaction() as db:
        assert db.execute("SELECT count(*) FROM grants").fetchone()[0] == 0
    assert c.get("/progress").json()["count"] == 0


def test_replay_cannot_take_a_new_prior_or_change_measurement(lab):
    _, c, _ = lab
    a, b = survey(), survey()
    save(c, a)
    save(c, b)
    assert issue(c, a["key"]).status_code == 409
    event = record(c, b["key"])
    assert issue(c, b["key"]).status_code == 409
    assert c.post("/assessment", json=survey(event)).status_code == 409


def test_simultaneous_followups_are_unique(lab):
    store, c, _ = lab
    a = survey()
    save(c, a)
    event = record(c, a["key"])
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: c.post("/assessment", json=survey(event)).status_code, range(8)))
    assert sorted(results) == [200]+[409]*7
    assert c.get("/progress").json()["count"] == 1
    assert c.get("/assessment").json()["methods"][0]["samples"] == 1


def test_snapshot_deltas_and_rebind(lab, tmp_path):
    store, c, _ = lab
    base, end, dest = [tmp_path/n for n in ["old.db","new.db","restored.db"]]
    b = survey()
    save(c, b)
    recovery.capture(store, base)
    event = record(c, b["key"])
    answer = save(c, survey(event, [5]*6))
    mark = recovery.capture(store, end)
    diff = recovery.make_delta(base, end)
    recovery.recover_batches(base, [diff], dest, seals=[recovery.sha256(diff).hexdigest()], mark=mark)
    recovered = Store(dest, store.clock)
    with connect(recovered) as new:
        assert new.get("/assessment").json()["methods"] == answer["methods"]
        assert new.get("/progress").json()["count"] == 1
    with recovered.transaction() as db:
        db.execute("UPDATE ratings_links SET at=0")
    with pytest.raises(ValueError, match="assessment linkage"):
        recovery.capture(recovered, tmp_path/"bad.db")


def test_neither_stale_measurement_nor_late_followup(lab):
    _, c, now = lab
    for early in (True, False):
        a = survey()
        save(c, a)
        event = None if early else record(c, a["key"])
        for _ in range(5):
            now[0] += 200
            assert c.get("/progress").status_code == 200
        if early:
            assert issue(c, a["key"]).status_code == 409
        else:
            assert c.post("/assessment", json=survey(event)).status_code == 409


def test_multi_day_personal_analysis_with_two_distinct_nutrition_actions(tmp_path):
    now = [100000]
    store = Store(tmp_path/"multi.db", clock=lambda: now[0])
    for day in range(3):
        now[0] += 86400
        with connect(store) as client:
            for text, answers in [("我总忘记喝水", [3, 3, 4, 4, 3, 3]),
                                  ("我今天吃了外卖", [2, 2, 4, 4, 3, 3])]:
                b = survey()
                save(client, b)
                event = record(client, b["key"], text)
                report = save(client, survey(event, answers))
            chosen = [m for m in report["methods"] if m["highlight"]]
            if day < 2:
                assert not chosen
            else:
                assert len(chosen) == 1
                assert chosen[0]["median"] == 3 and chosen[0]["days"] == 3
                assert "杯" in chosen[0]["title"] and chosen[0]["engine"] == "nut"
                assert client.get("/progress").json()["count"] == 6
    with connect(store, "other") as client:
        assert client.get("/assessment").json()["methods"] == []
