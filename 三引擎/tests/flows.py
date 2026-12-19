"""Run with python -m 三引擎.tests.flows. No model calls or changes to the user database."""
import asyncio
import csv
import json
import secrets
import tempfile
from pathlib import Path

import httpx

from .._reference import app, lifespan
from backend._offline_fixture import in_process
from .. import records
from ..rules import ROOT, RULES

async def check(client):
    folder = ROOT/"测试报告"/"复测"
    test = json.loads((folder/"完整回执.json").read_text(encoding="utf-8"))
    owner={"X-Profile":secrets.token_hex(32)}
    other={"X-Profile":secrets.token_hex(32)}
    evidence=[]

    async def start(items,ok=200):
        data={"id":secrets.token_hex(16),"items":items}
        r=await client.post("/api/rounds",headers=owner,json=data)
        assert r.status_code==ok, r.text
        return r.json()

    async def event(r,op,ok=200,who=owner,**kw):
        reply=await client.post("/api/rounds/"+r["id"]+"/events",headers=who,
                                json=dict(version=r["version"],op=op,**kw))
        assert reply.status_code==ok,(op,reply.text)
        return reply.json()

    async def set_plan(r,t="15:00",ok=200):
        resp=await client.put("/api/plan",headers=owner,json={"rid":r["id"],"index":0,"time":t})
        assert resp.status_code==ok,resp.text
        return resp.json()

    async def state(who=owner):
        return (await client.get("/api/state",headers=who)).raise_for_status().json()

    total=0
    for x in test["tests"]:
        data=x["response"]
        cards=data["cards"]
        assert x["valid"] and bool(cards)==(data["status"]=="match")
        if not cards:
            evidence.append([x["id"],data["status"],0,"不派卡","—","—","—"])
            continue
        entries=[dict(code=c["code"],alt=c["alternate"],fixed=c["alternate"],initial=sg["level_hint"] or 2)
                 for c,sg in zip(cards,data["signals"])]
        r=await start(entries)
        baseline=r["initial"]
        assert len(baseline)==len(entries)
        for j,c in enumerate(cards):
            assert r["stage"]=="card" and r["index"]==j
            if c["alternate"]:
                await event(r,"swap",409)
            await event(r,"finish",409)
            r=await event(r,"accept")
            prior=r["scores"]
            assert r["stage"]=="doing" and not r["items"][j]["doneAt"]
            previous=r
            r=await event(r,"finish")
            await event(previous,"finish",409)
            assert r["stage"]=="rating" and r["items"][j]["before"]==prior
            assert r["items"][j]["card"]["action"]==c["action"]
            new_score=min(3,prior[c["engine"]]+(1 if j%2==0 else 0))
            r=await event(r,"rate",rating=new_score)
            assert r["initial"]==baseline
            assert r["items"][j]["after"]=={**prior,c["engine"]:new_score}==r["scores"]
            if j+1<len(cards):
                assert r["stage"]=="between"
                r=await event(r,"next")
            total+=1
        assert r["stage"]=="closed" and all(i["feedback"] for i in r["items"])
        evidence.append([x["id"],data["status"],len(cards),"模拟逐件确认并反馈",
                         sum(baseline.values()),sum(r["scores"].values()),3*len(baseline)])
    count=len((await state())["rounds"])
    assert count==sum(bool(x["response"]["cards"]) for x in test["tests"])
    assert len(evidence)==100
    assert (await state(other))["rounds"]==[]
    await event(r,"finish",404,who=other)
    await start([dict(code="SIT_LONG"),dict(code="MOVE_ROUTINE")],422)
    await start([dict(code="FAKE")],422)
    await start([dict(code="SIT_LONG",initial=4)],422)
    unscored=await start([dict(code="SIT_LONG")])
    swapped=await event(unscored,"swap")
    assert swapped["items"][0]["card"]["title"]=="挑个活动时机"
    restored=await event(swapped,"swap")
    done=await event(await event(restored,"accept"),"finish")
    await event(done,"rate",409,rating=3)
    done=await event(done,"rate",feeling="same")
    assert done["scores"]=={} and done["items"][0]["feedback"]=="same"
    await set_plan(done,t="25:00",ok=422)
    p=await set_plan(done)
    assert (await state())["plan"]==p and (await state(other))["plan"] is None
    follow=await start([dict(code="SIT_LONG",planned=True)])
    assert follow["items"][0]["card"]["title"]=="走一小段"
    stopped=await event(follow,"worse")
    assert stopped["stage"]=="closed" and (await state())["plan"] is None
    await event(stopped,"accept",409)
    await start([dict(code="SIT_LONG",planned=True)],409)
    r=await start([dict(code="BED_PHONE",initial=2),dict(code="WATER_CUE",initial=1)])
    r=await event(r,"skip")
    assert r["scores"]==r["initial"] and r["stage"]=="between"
    r=await event(await event(await event(r,"next"),"accept"),"finish")
    r=await event(r,"rate",rating=1)
    assert r["items"][0]["skipped"] and r["scores"]==r["initial"]
    r=await start([dict(code="SIT_LONG",initial=3),dict(code="WATER_CUE")])
    r=await event(await event(await event(r,"accept"),"finish"),"rate",rating=2)
    assert r["reason"]=="worse" and r["stage"]=="closed"
    await set_plan(r,ok=409)
    assert (await client.delete("/api/state",headers=owner)).status_code==200
    assert (await state())["rounds"]==[]
    with (folder/"模拟打卡验证.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["编号","判断","动作数","模拟结果","模拟初始","模拟结束","分母"])
        writer.writerows(evidence)
    print(f"100 routed, {count} simulated rounds, {total} completed actions. SQL isolation, retries, plans, stopping and deletion passed.")

async def main():
    old=records.DB
    with tempfile.TemporaryDirectory() as tmp:
        try:
            records.DB=Path(tmp)/"test.sqlite3"
            async with lifespan(app), httpx.AsyncClient(transport=httpx.ASGITransport(app=in_process(app)),base_url="http://test") as client:
                await check(client)
        finally:
            records.DB=old

if __name__=="__main__":
    asyncio.run(main())
