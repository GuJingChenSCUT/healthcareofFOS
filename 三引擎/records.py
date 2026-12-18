"""Local SQLite journal. Server-owned immutable baseline and transactional events."""
import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .rules import RULES, action_for

router = APIRouter(prefix="/api")
DB = Path(os.getenv("PARTNER_DB") or Path(os.getenv("LOCALAPPDATA", Path.home())) / "HealthPartner" / "journal.sqlite3")
TZ = timezone(timedelta(hours=8))
Owner = Annotated[str, Header(alias="X-Profile", pattern=r"^[a-f0-9]{64}$")]

def now():
    return datetime.now(TZ).isoformat(timespec="milliseconds")

def identity(token):
    return hashlib.sha256(token.encode()).hexdigest()

@contextmanager
def connection(write=False):
    DB.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(DB,timeout=8)
    try:
        if write:
            db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def init():
    with connection() as db:
        db.executescript("""
          PRAGMA journal_mode=WAL;
          CREATE TABLE IF NOT EXISTS rounds(
            owner TEXT NOT NULL, rid TEXT NOT NULL, updated TEXT NOT NULL,
            version INTEGER NOT NULL, data TEXT NOT NULL,
            PRIMARY KEY(owner,rid));
          CREATE INDEX IF NOT EXISTS by_member ON rounds(owner,updated);
          CREATE TABLE IF NOT EXISTS plans(owner TEXT PRIMARY KEY,data TEXT NOT NULL);
        """)

class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)

class Item(Strict):
    code: str
    initial: int|None=Field(default=None,ge=1,le=3)
    alt: bool=False
    fixed: bool=False
    planned: bool=False

class Start(Strict):
    accept: bool = False
    id: str=Field(pattern=r"^[a-f0-9]{32}$")
    items: list[Item]=Field(min_length=1,max_length=3)

class Change(Strict):
    version: int=Field(ge=1)
    op: Literal["swap","accept","finish","rate","skip","next","stop","worse","end"]
    rating: int|None=Field(default=None,ge=1,le=3)
    feeling: Literal["better","same","worse"]|None=None

class Schedule(Strict):
    rid: str=Field(pattern=r"^[a-f0-9]{32}$")
    index: int=Field(ge=0,le=2)
    time: str=Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")

def get(db,owner,rid):
    row=db.execute("SELECT data FROM rounds WHERE owner=? AND rid=?", (owner,rid)).fetchone()
    if not row:
        raise HTTPException(404,"这条记录不属于当前成员，或已被清除。")
    return json.loads(row[0])

def save(db,owner,r):
    r["updated"]=now()
    db.execute("INSERT OR REPLACE INTO rounds VALUES(?,?,?,?,?)",
               (owner,r["id"],r["updated"],r["version"],json.dumps(r,ensure_ascii=False)))
    return r

def require(ok):
    if not ok:
        raise HTTPException(409,"本轮状态有变化，请按最新进度继续。")

def stop_active(db, owner):
    """Invalidate every older schedule source and all live tasks atomically for this member."""
    rows = db.execute("SELECT data FROM rounds WHERE owner=?", (owner,)).fetchall()
    for (raw,) in rows:
        r = json.loads(raw)
        if r.get("planBlocked") and r["stage"] == "closed":
            continue
        r["planBlocked"] = True
        if r["stage"] != "closed":
            r.update(stage="closed", reason="stop")
        r["version"] += 1
        # Preserve original timestamps and completed entries in weekly reports.
        db.execute("UPDATE rounds SET version=?,data=? WHERE owner=? AND rid=?",
                   (r["version"], json.dumps(r,ensure_ascii=False), owner, r["id"]))
    db.execute("DELETE FROM plans WHERE owner=?", (owner,))


@router.post("/interrupt")
def interrupt(profile: Owner):
    with connection(True) as db:
        stop_active(db, identity(profile))
    return {"paused": True}


@router.get("/state")
def state(profile:Owner):
    owner=identity(profile)
    with connection() as db:
        db.execute("BEGIN")
        rows=db.execute("SELECT data FROM rounds WHERE owner=? ORDER BY updated DESC",(owner,))
        rounds=[json.loads(row[0]) for row in rows]
        row=db.execute("SELECT data FROM plans WHERE owner=?", (owner,)).fetchone()
    return {"today":now()[:10],"rounds":rounds,"plan":json.loads(row[0]) if row else None}

@router.delete("/state")
def clear(profile:Owner):
    with connection(True) as db:
        for table in ("plans","rounds"):
            db.execute("DELETE FROM "+table+" WHERE owner=?",(identity(profile),))
    return {"deleted":True}

@router.post("/rounds")
def start(body:Start,profile:Owner):
    items,engines,initial=[],set(),{}
    for item in body.items:
        rule=RULES.get(item.code)
        if not rule or rule["engine"] in engines or (item.fixed and not item.alt):
            raise HTTPException(422,"请每个维度选择一件适用的事。")
        key=rule["engine"]
        engines.add(key)
        if item.initial is not None:
            initial[key]=item.initial
        record=dict(**item.model_dump(),engine=key,doneAt=None,skipped=False,feedback=None)
        record["card"]=action_for(record)
        items.append(record)
    owner=identity(profile)
    with connection(True) as db:
        if db.execute("SELECT 1 FROM rounds WHERE owner=? AND rid=?",(owner,body.id)).fetchone():
            return get(db,owner,body.id)
        if any(i["planned"] for i in items):
            row=db.execute("SELECT data FROM plans WHERE owner=?",(owner,)).fetchone()
            require(row and len(items)==1)
            plan=json.loads(row[0])
            today = now()[:10]
            require(plan["start"]<=today<=plan["end"] and
                    all(items[0][k]==plan[k] for k in ("code","alt","fixed")))
            # Check under the same write transaction that creates the round.
            source = plan.get("rid") or plan["start"]
            for (raw,) in db.execute("SELECT data FROM rounds WHERE owner=? AND updated>=?", (owner,today)):
                prior = json.loads(raw)
                for it in prior["items"]:
                    if (it["planned"] and it["code"] == plan["code"] and it.get("planSource",source) == source
                            and (prior["stage"] != "closed" or (it.get("doneAt") or "").startswith(today))):
                        raise HTTPException(409,"该计划已在进行或今天已完成，请查看原记录。")
            items[0]["planSource"] = source
        return save(db,owner,dict(id=body.id,items=items,created=now(),version=1,index=0,
                                  initial=initial,scores=initial.copy(),stage="doing" if body.accept else "card",reason=None))

@router.post("/rounds/{rid}/events")
def change(rid:str,body:Change,profile:Owner):
    owner=identity(profile)
    with connection(True) as db:
        r=get(db,owner,rid)
        stage=r["stage"]
        require(r["version"]==body.version and stage!="closed")
        it=r["items"][r["index"]]
        op=body.op
        if op=="swap":
            require(stage=="card" and not it["fixed"] and not it["planned"])
            it["alt"]=not it["alt"]
            it["card"]=action_for(it)
        elif op=="accept":
            require(stage=="card")
            r["stage"]="doing"
        elif op=="finish":
            require(stage=="doing" and not it["doneAt"])
            it.update(doneAt=now(),before=r["scores"].copy(),after=None)
            r["stage"]="rating"
        elif op in ("skip","rate"):
            if op=="skip":
                require(stage in ("card","doing"))
                it.update(skipped=True,before=r["scores"].copy(),after=r["scores"].copy())
            else:
                require(stage=="rating" and not it["feedback"])
                if it["initial"] is None:
                    require(body.feeling is not None and body.rating is None)
                    outcome=body.feeling
                else:
                    require(body.rating is not None and body.feeling is None)
                    score=body.rating
                    outcome="better" if score>it["initial"] else "same" if score==it["initial"] else "worse"
                    r["scores"][it["engine"]]=score
                it.update(feedback=outcome,after=r["scores"].copy(),ratedAt=now())
                if outcome=="worse":
                    r["reason"]="worse"
            r["stage"]="closed" if r["reason"] or r["index"]+1==len(r["items"]) else "between"
        elif op=="next":
            require(stage=="between")
            r["index"]+=1
            r["stage"]="card"
        elif op in ("worse","stop","end"):
            require(op!="worse" or stage in ("rating","doing","card"))
            r.update(stage="closed",reason=op)
        if r["reason"] == "worse":
            stop_active(db,owner)
            r["planBlocked"] = True
        elif r["reason"] == "stop":
            # Manual stop affects this round only. Safety interrupts use stop_active().
            r["planBlocked"] = True
            row = db.execute("SELECT data FROM plans WHERE owner=?", (owner,)).fetchone()
            if row:
                plan = json.loads(row[0])
                if plan.get("rid") == rid or (it.get("planSource") and it["planSource"] == (plan.get("rid") or plan["start"])):
                    db.execute("DELETE FROM plans WHERE owner=?", (owner,))
        r["version"]+=1
        return save(db,owner,r)

@router.put("/plan")
def plan(body:Schedule,profile:Owner):
    owner=identity(profile)
    with connection(True) as db:
        r=get(db,owner,body.rid)
        require(r["stage"] == "closed" and not r.get("planBlocked"))
        require(r["reason"] not in ("stop","worse") and body.index<len(r["items"]))
        item=r["items"][body.index]
        require(item["feedback"] in ("same","better"))
        # A retry must never restore an old plan after a replacement or an interruption.
        key = str(body.index) + "/" + body.time
        used = r.setdefault("usedSchedules", [])
        current = db.execute("SELECT data FROM plans WHERE owner=?", (owner,)).fetchone()
        if key in used:
            active = json.loads(current[0]) if current else {}
            require(active.get("rid") == body.rid and active.get("request") == key)
            return active
        used.append(key)
        db.execute("UPDATE rounds SET data=? WHERE owner=? AND rid=?", (json.dumps(r,ensure_ascii=False),owner,r["id"]))
        today=datetime.now(TZ).date()
        plan={"rid":body.rid,"request":key,"time":body.time,"code":item["code"],"alt":item["alt"],"fixed":item["fixed"],
              "start":today.isoformat(),"end":(today+timedelta(days=6)).isoformat()}
        db.execute("INSERT OR REPLACE INTO plans VALUES(?,?)",(owner,json.dumps(plan)))
    return plan

@router.delete("/plan")
def remove_plan(profile:Owner):
    with connection(True) as db:
        db.execute("DELETE FROM plans WHERE owner=?",(identity(profile),))
    return {"deleted":True}
