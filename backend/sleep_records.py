"""Confirmed sleep observations for the bedside trial. Draft dialogue stays in the H5."""

import hashlib
import os
import sqlite3
import logging
from threading import Lock
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator


def no_cache(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/sleep/records", tags=["睡眠记录"], dependencies=[Depends(no_cache)])
Text = Annotated[str, Field(min_length=1, max_length=1600)]
Outcome = Literal["better", "same", "worse", "unsure"]
ActionResult = Literal["done", "partly", "not_done", "unsure"]


class ConfirmedRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    confirmed: StrictBool

    @field_validator("confirmed")
    @classmethod
    def require_confirmation(cls, value):
        if value is not True:
            raise ValueError("需要本人确认")
        return value
    note: Text
    frequency: Text
    daytime: Text
    action: Literal["wake_time", "sleep_onset", "night_waking", "early_waking"] | None
    follow_up: StrictBool


class FollowUp(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: Outcome
    action_result: ActionResult | None = None


def owner_key(x_bedside_profile: Annotated[str, Header(pattern=r"^[a-f0-9]{64}$")]) -> str:
    return hashlib.sha256(x_bedside_profile.encode("ascii")).hexdigest()


Owner = Annotated[str, Depends(owner_key)]


_writer = Lock()
_schema = Lock()
_initialized = set()
_LOG = logging.getLogger("uvicorn.error.bedside")


def initialize(path):
    with _schema:
        if path in _initialized and path.is_file():
            return
        with closing(sqlite3.connect(path,timeout=2.5)) as db, db:
            if db.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower()!="wal":
                raise RuntimeError("WAL unavailable")
            db.execute("""CREATE TABLE IF NOT EXISTS sleep_records (
                owner TEXT NOT NULL, id TEXT NOT NULL, created_at TEXT NOT NULL,
                note TEXT NOT NULL, frequency TEXT NOT NULL, daytime TEXT NOT NULL,
                action TEXT, follow_up INTEGER NOT NULL, outcome TEXT, action_result TEXT,
                feedback_at TEXT, PRIMARY KEY (owner, id)
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS sleep_by_owner_time ON sleep_records(owner,created_at DESC,id DESC)")
        _initialized.add(path)


@contextmanager
def database(*,write=True):
    """Single worker. Bound both writer admission time and external lock wait."""
    default_path = Path(__file__).parent / ".data" / "sleep.sqlite3"
    path = Path(os.getenv("BEDSIDE_SLEEP_DB") or default_path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    acquired=False
    try:
        initialize(path)
        if write:
            acquired=_writer.acquire(timeout=3)
            if not acquired:
                _LOG.warning("storage=writer_queue_timeout")
                raise HTTPException(503,"保存繁忙，请使用原记录编号重试。",headers={"Retry-After":"1"})
        with closing(sqlite3.connect(path,timeout=2.5)) as db, db:
            db.row_factory=sqlite3.Row
            if not write:
                db.execute("PRAGMA query_only=ON")
            yield db
    except sqlite3.OperationalError as exc:
        _LOG.warning("storage=%s",getattr(exc,"sqlite_errorname","operational"))
        raise HTTPException(503,"记录服务暂不可用，请稍后核对。",headers={"Retry-After":"1"}) from None
    finally:
        if acquired:
            _writer.release()


def read_one(db, owner, record_id):
    row = db.execute(
        "SELECT * FROM sleep_records WHERE owner = ? AND id = ?", (owner, str(record_id))
    ).fetchone()
    if row is None:
        raise HTTPException(404, "记录已删除或不在当前试用档案中。")
    return row


def present(row):
    data = dict(row)
    del data["owner"]
    data["follow_up"] = bool(data["follow_up"])
    return data


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str
    created_at: str
    note: Text
    frequency: Text
    daytime: Text
    action: Literal["wake_time", "sleep_onset", "night_waking", "early_waking"] | None
    follow_up: StrictBool
    outcome: Outcome | None
    action_result: ActionResult | None
    feedback_at: str | None


class Summary(BaseModel):
    total: int = Field(ge=0)
    pending: int = Field(ge=0)


@router.get("", response_model=list[Record])
def list_records(owner: Owner):
    with database(write=False) as db:
        rows = db.execute("SELECT * FROM sleep_records WHERE owner = ? ORDER BY created_at DESC, id DESC", (owner,))
        return [present(row) for row in rows]


@router.get("/summary",response_model=Summary)
def summary(owner: Owner):
    with database(write=False) as db:
        row = db.execute("""SELECT COUNT(*) AS total,
            COUNT(CASE WHEN follow_up = 1 AND outcome IS NULL THEN 1 END) AS pending
            FROM sleep_records WHERE owner = ?""", (owner,)).fetchone()
        return dict(row)


@router.put("/{record_id}",response_model=Record)
def confirm_record(record_id: UUID, body: ConfirmedRecord, owner: Owner):
    fields = body.model_dump(exclude={"confirmed"})
    with database() as db:
        db.execute("""INSERT INTO sleep_records
            (owner, id, created_at, note, frequency, daytime, action, follow_up)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(owner, id) DO NOTHING""",
            (owner, str(record_id), datetime.now(timezone.utc).isoformat(), body.note,
             body.frequency, body.daytime, body.action, body.follow_up))
        record = present(read_one(db, owner, record_id))
        if any(record[key] != value for key, value in fields.items()):
            raise HTTPException(409, "这条记录已按先前确认的内容保存。请重新查看记录。")
        return record


@router.put("/{record_id}/feedback",response_model=Record)
def save_feedback(record_id: UUID, body: FollowUp, owner: Owner):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = read_one(db, owner, record_id)
        if not row["follow_up"] or (row["action"] == "wake_time") != bool(body.action_result):
            raise HTTPException(409, "请按这条记录约定的回访项目填写。")
        if row["outcome"] is None:
            db.execute("""UPDATE sleep_records SET outcome = ?, action_result = ?, feedback_at = ?
                WHERE owner = ? AND id = ?""",
                (body.outcome, body.action_result, datetime.now(timezone.utc).isoformat(), owner, str(record_id)))
        elif (row["outcome"], row["action_result"]) != (body.outcome, body.action_result):
            raise HTTPException(409, "这条回访已经保存，请重新查看记录。")
        return present(read_one(db, owner, record_id))


@router.delete("/{record_id}", status_code=204)
def delete_record(record_id: UUID, owner: Owner):
    with database() as db:
        db.execute("DELETE FROM sleep_records WHERE owner = ? AND id = ?", (owner, str(record_id)))
