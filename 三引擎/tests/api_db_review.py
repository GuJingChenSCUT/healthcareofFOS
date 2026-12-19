"""API/database review. Run from the root with python -B -m 三引擎.tests.api_db_review.
No network, production writes, model calls, or edits to previous evaluation output.
"""
import asyncio
import json
import secrets
import shutil
import sqlite3
import tempfile
from contextlib import ExitStack
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import httpx

from .. import records
from .._reference import app, lifespan
from backend._offline_fixture import in_process
from ..intelligence import model_router
from ..rules import ROOT
from . import flows


def member():
    return {"X-Profile": secrets.token_hex(32)}


async def probe(c, db_file):
    result = {}
    async def new(h, *items, rid=None):
        body = {"id": rid or secrets.token_hex(16), "items": list(items)}
        return await c.post("/api/rounds", headers=h, json=body)

    async def event(h, r, op, **fields):
        return await c.post("/api/rounds/" + r["id"] + "/events", headers=h,
                            json={"version": r["version"], "op": op, **fields})

    async def step(h, r, op, **fields):
        return (await event(h, r, op, **fields)).raise_for_status().json()

    async def schedule(h, r, clock="15:00"):
        return await c.put("/api/plan", headers=h, json={"rid": r["id"], "index": 0, "time": clock})

    async def state(h):
        return (await c.get("/api/state", headers=h)).raise_for_status().json()

    async def scored(h, r):
        for op in ("accept", "finish"):
            r = await step(h, r, op)
        return await step(h, r, "rate", rating=2)

    def task(code="SIT_LONG", **kwargs):
        return {"code": code, "initial": 2, **kwargs}

    contracts = [(path, method, op) for path, methods in app.openapi()["paths"].items()
                 if path.startswith("/api/") for method, op in methods.items()]
    result["operations"] = len(contracts)
    result["typed_success_responses"] = sum(bool(
        op["responses"]["200"].get("content", {}).get("application/json", {}).get("schema"))
        for _, _, op in contracts)
    result["voice_body_documented"] = any(path.endswith("/transcribe") and "requestBody" in op
                                           for path, _, op in contracts)
    assert (await c.get("/api/state")).status_code == 422
    assert (await c.post("/api/signals", json={"text": " "})).status_code == 422
    assert (await c.post("/api/signals", json={"text": "甲" * 501})).status_code == 422
    assert (await c.post("/api/voice/transcribe", json={})).status_code in (415, 503)
    assert (await c.post("/api/words", json={"event": "present", "text": "虚构示例"})).status_code == 422
    assert (await c.get("/api/catalog")).headers["cache-control"] == "no-store"

    a, b = member(), member()
    r = (await new(a, task())).raise_for_status().json()
    same = (await new(a, task(), rid=r["id"])).raise_for_status().json()
    assert same == r and len((await state(a))["rounds"]) == 1
    changed = await new(a, task("WATER_CUE"), rid=r["id"])
    result["same_id_different_task"] = [changed.status_code, changed.json().get("items", [{}])[0].get("code")]
    assert (await event(b, r, "accept")).status_code == 404
    other = (await new(b, task("BED_PHONE"), rid=r["id"])).raise_for_status().json()
    assert other["items"][0]["code"] == "BED_PHONE"
    r = await step(a, r, "accept")
    replies = await asyncio.gather(*(event(a, r, "finish") for _ in range(2)))
    result["simultaneous_finish"] = sorted(x.status_code for x in replies)
    assert result["simultaneous_finish"] == [200, 409]
    r = (await state(a))["rounds"][0]
    assert r["stage"] == "rating" and r["version"] == 3
    assert (await event(a, r, "rate", rating=3, feeling="same")).status_code == 409
    r = await step(a, r, "rate", rating=2)
    assert r["scores"] == {"mov": 2} and r["initial"] == {"mov": 2}
    assert (await c.delete("/api/state", headers=a)).status_code == 200
    assert (await state(a))["rounds"] == [] and (await state(b))["rounds"] == [other]
    redundant = await event(b, other, "accept", rating=1)
    result["accept_with_rating"] = redundant.status_code

    h = member()
    r = await scored(h, (await new(h, task(), task("BED_PHONE"))).raise_for_status().json())
    assert r["stage"] == "between"
    result["save_while_between"] = (await schedule(h, r)).status_code
    r = await step(h, r, "end")
    (await schedule(h, r)).raise_for_status()
    p = (await state(h))["plan"]
    assert (date.fromisoformat(p["end"]) - date.fromisoformat(p["start"])).days == 6
    result["plan_fields"] = sorted(p)
    newer = (await schedule(h, r, "17:00")).raise_for_status().json()
    assert newer["time"] == "17:00"
    stale = await schedule(h, r, "15:00")
    result["earlier_save_replayed"] = [stale.status_code, (await state(h))["plan"]["time"]]
    planned = task(planned=True)
    first = (await new(h, planned)).raise_for_status().json()
    assert (await new(h, planned)).status_code == 409
    await scored(h, first)
    assert (await new(h, planned)).status_code == 409
    result["same_plan_completed_today"] = sum(
        bool(i["doneAt"]) and i["planned"] for row in (await state(h))["rounds"] for i in row["items"])
    assert result["same_plan_completed_today"] == 1
    active = (await new(h, task())).raise_for_status().json()
    running = await step(h, active, "accept")
    for phrase in ("下班刚扭伤脚，现在站不起来了。", "我现在突然一侧手脚无力。"):
        if phrase.startswith("我现在"):
            fresh = await scored(h, (await new(h, task())).raise_for_status().json())
            (await schedule(h, fresh)).raise_for_status()
            running = await step(h, (await new(h, planned)).raise_for_status().json(), "accept")
        signal = (await c.post("/api/signals", headers=h, json={"text": phrase})).raise_for_status().json()
        assert signal["source"] == "safety" and not signal["cards"]
        after = await state(h)
        result["after_" + signal["status"]] = {
            "plan_available": after["plan"] is not None,
            "round_stage": next(row["stage"] for row in after["rounds"] if row["id"] == running["id"])}
    result["finish_existing_after_urgent"] = (await event(h, running, "finish")).status_code
    pending = next(row for row in (await state(h))["rounds"] if row["id"] == running["id"])
    assert result["finish_existing_after_urgent"] == 409
    assert all(result["after_"+s]=={"plan_available":False,"round_stage":"closed"} for s in ("pause","urgent"))
    assert pending["reason"] == "stop"
    stopped = await step(h, (await new(h, task())).raise_for_status().json(), "worse")
    assert stopped["stage"] == "closed" and (await state(h))["plan"] is None
    result["old_schedule_after_worse"] = (await schedule(h, r)).status_code
    assert result["old_schedule_after_worse"] == 409
    assert result["earlier_save_replayed"] == [409,"17:00"]

    h = member()
    old = (await new(h, task("WATER_CUE"))).raise_for_status().json()
    later = await scored(h, (await new(h, task("BED_PHONE"))).raise_for_status().json())
    (await schedule(h, later)).raise_for_status()
    await step(h, old, "stop")
    result["unrelated_plan_after_stop"] = (await state(h))["plan"] is not None
    assert result["unrelated_plan_after_stop"]

    # Capacity example with independent synthetic IDs and a fixed-size, 3-goal snapshot.
    h = member()
    example = (await new(h, task(), task("MEAL_VEG"), task("BED_PHONE"))).raise_for_status().json()
    for n in range(3):
        if n:
            example = await step(h, example, "next")
        example = await scored(h, example)
    single = len((await c.get("/api/state", headers=h)).content)
    owner = records.identity(h["X-Profile"])
    assert records.DB == db_file
    with records.connection(True) as db:
        for _ in range(364):
            records.save(db, owner, {**example, "id": secrets.token_hex(16)})
    full = await c.get("/api/state", headers=h)
    result["state_size"] = {"one":single, "count":len(full.json()["rounds"]), "bytes":len(full.content)}
    with records.connection() as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        result["journal_mode"] = db.execute("PRAGMA journal_mode").fetchone()[0]
        result["schema_version"] = db.execute("PRAGMA user_version").fetchone()[0]
        result["invalid_json"] = sum(db.execute("SELECT count(*) FROM "+table+" WHERE NOT json_valid(data)").fetchone()[0]
                                     for table in ("plans", "rounds"))
        result["sqlite"] = sqlite3.sqlite_version
    return result


async def main():
    with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
        scratch = Path(temp)
        db_file = scratch/"review.sqlite3"
        stack.enter_context(patch.object(records, "DB", db_file))
        stack.enter_context(patch.object(model_router, "complete", side_effect=AssertionError("No model calls allowed")))
        rel = Path("测试报告")/"复测"/"完整回执.json"
        (scratch/rel).parent.mkdir(parents=True)
        shutil.copyfile(ROOT/rel, scratch/rel)
        stack.enter_context(patch.object(flows,"ROOT",scratch))
        async with lifespan(app), httpx.AsyncClient(transport=httpx.ASGITransport(app=in_process(app)),base_url="http://test") as client:
            await flows.check(client)
            print(json.dumps(await probe(client, db_file), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
