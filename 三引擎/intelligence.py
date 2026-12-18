"""Compatibility API. Rule-selected single actions, optional bounded expression only."""
import hashlib
import json
import re
from contextvars import ContextVar
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from backend import model_router
from backend.consultation import emergency_now, caution, about_another
from . import records
from backend.actions import decide, opening, present as public_result, DISPLAY
from .rules import RULES, level

router = APIRouter()
receipt = ContextVar("receipt", default=None)

async def audit_response(response):
    """Per-request upstream evidence. Never expose headers, API keys or raw response IDs."""
    if not response.is_success:
        return
    await response.aread()
    try:
        body = response.json()
        if not isinstance(body, dict) or not body.get("choices"):
            return
        key = str(body.get("id") or response.headers.get("x-request-id", ""))
        receipt.set(dict(upstream="api.deepseek.com" if response.url.host == "api.deepseek.com" else "primary",
                         http=response.status_code, model=body.get("model"),
                         trace=hashlib.sha256(key.encode()).hexdigest()[:16] if key else None,
                         tokens=(body.get("usage") or {}).get("total_tokens"),
                         finish=body["choices"][0].get("finish_reason")))
    except (ValueError, TypeError, AttributeError, KeyError):
        return

class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    user: str = Field(min_length=1, max_length=500)
    reply: str = Field(max_length=240)

class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=500)
    history: list[Turn] = Field(default_factory=list, max_length=3)

    def evidence(self):
        # Replies are context for pronouns only. Never use them to verify a goal.
        return [self.text, *(turn.user for turn in reversed(self.history))]

DISCOMFORT = re.compile(r"头(?:有点|有些|很|好)?晕")
LIMIT = re.compile(r"抬不起|抬不动|站不起来|不能走路|无法走路|受伤|扭伤|拉伤|剧烈疼|剧痛|越来越(?:疼|痛|严重)|持续加重|痛得|疼得|晕倒|胸闷|晕厥|低血糖|吞咽困难|限水|限液|更不舒服")
CARE = re.compile(r"(?:帮我|给我|替我|能否|需要|想让你|请你|麻烦你)(?:做个|做|看看|直接|开个|开张)?(?:诊断|开药|处方)|吃什么药|怎么(?:用药|调药|调整药量)|(?:如何|怎么)治疗|药量.{0,5}(?:加|减|改|调)")
NEGATIVE = re.compile(r"(?:没有|没|并无|无|否认|未出现|未发现|不曾|不是(?:说)?(?:我|他|她)?|不需要|不用|不想要|并不|不)(?:明显|出现|感觉|觉得|再|过|任何|严重的?|想要?|需要|医生|你|帮我|给我|发生|有){0,3}$")
PAST = re.compile(r"昨天|前天|上周|之前|过去|以前|小时候|去年|多年前|曾经|那时|上次")
RESOLVED = re.compile(r"(?:已经|早就|现在|后来|如今|早|都|现已|完全|又|目前)*(?:恢复正常|恢复了|好了|好啦|解决了|痊愈|没事了|没了|不晕了|不疼了|没再出现)")
CURRENT = re.compile(r"现在|刚刚|刚才|此刻|正在|眼下|目前|今天|这会儿|刚出现|一直没好|又开始|还在")
HYPOTHESIS = re.compile(r"如果|假如|假设|举例|万一|担心(?:会|以后|受伤|跑步|将来)|害怕(?:会|以后|受伤|跑步|将来)|怎么预防|如何预防|预防|为了避免|怕.{0,5}会|是什么意思|这个词|说的是假设")

def current_parts(text):
    parts = re.split(r"[，。；！？,;!?\n]|(?<!喘)不过|但是|可是|但(?=[我他她现刚])", text) + [""]
    for part, following in zip(parts, parts[1:]):
        part = part.strip()
        if not part:
            continue
        # "昨天头晕，已经好了" is different from "昨天扭伤，今天还抬不起来".
        if PAST.search(part) and not re.search("刚才|刚刚|突发|突然|仍然|还是",part):
            if RESOLVED.search(part) or RESOLVED.match(following.strip()):
                continue
            if re.search("去年|几年前|小时候|以前曾|过去曾|过去有过",part) and not CURRENT.search(part):
                continue
        # The time can refer to speaking rather than experiencing a symptom.
        if re.search(r"(?:刚才|之前|上句|上面|前面)?.{0,2}(?:说的|提的|提到的|举的|写的).{0,16}(?:只是|是个|是|属于)(?:假设|例子|举例|比喻|假如)",part):
            continue
        if re.match(r"^(?:如果|假设|假如|万一)(?:我|他|她|有人|家人)(?:刚才|现在|此刻)",part):
            continue
        if HYPOTHESIS.search(part) and not re.search(r"(?:我|他|她|家人)(?:现在|正在|刚刚|刚才)|(?:其实|可)现在",part):
            continue
        yield part

def present(part, pattern):
    return any(not NEGATIVE.search(part[:m.start()]) for m in pattern.finditer(part))

def safety(text):
    if emergency_now(text):
        return "urgent"
    pause = bool(caution(text))
    for part in current_parts(text):
        # Shared emergency logic handles negation, education and indirect statements.
        if present(part, LIMIT) or present(part, CARE):
            pause = True
    return "pause" if pause else None

def handoff(status, text):
    if status == "urgent":
        return "请立即联系当地急救服务。中国内地请拨 120，说明地址、症状和发作时间。"
    if advice := caution(text):
        return advice["text"]
    if re.search("限水|限液", text):
        return "你提到了饮水限制。喝水这件事先按医嘱来，有疑问可以向照顾你的医务人员确认。"
    if CARE.search(text):
        return "具体诊疗需要医生了解你的情况后判断。如果你愿意，我可以陪你理一理，最想问医生的是什么。"
    if DISCOMFORT.search(text):
        return "你提到头晕，咱们先不安排活动。建议请医务人员帮你判断。你要是想说说，我在听。"
    if re.search("受伤|扭伤|拉伤|抬不起|站不起来", text):
        return "先别勉强活动，建议及时让医务人员看看。你要是想聊聊刚才的事，我在听。"
    if re.search("加重|越来越", text):
        return "你说不适在加重，先把行动放一放。请及时联系医务人员，了解该怎么处理。"
    return "这件事需要医务人员帮忙判断，建议及时联系他们。你也可以继续跟我说说最担心的地方。"

def interruption(status, text, **meta):
    return dict(status=status,signals=[],cards=[],words=handoff(status,text),**meta)

@router.post("/api/signals")
async def extract(body: Input, request: Request):
    status = safety(body.text)
    if status:
        profile = request.headers.get("X-Profile") if request is not None else None
        if profile and not about_another(body.text) and re.fullmatch("[a-f0-9]{64}", profile):
            records.interrupt(profile)
        return interruption(status,body.text,source="safety",model=None)
    result = decide(body.text)
    # Keep restrictions in context when the user repeats a habit in the next turn.
    if result.get("code") in {"WATER_CUE","MOVE_START","SIT_LONG","MOVE_ROUTINE"}:
        for turn in reversed(body.history):
            previous = caution(turn.user)
            if previous and (previous["kind"]=="fluid" if result["code"]=="WATER_CUE" else previous["kind"]=="activity"):
                result = {"status":"pause", "text":previous["text"]}
                break
    code = result.get("code")
    if result["status"] == "pause":
        if request is not None and not about_another(body.text) and re.fullmatch("[a-f0-9]{64}", request.headers.get("X-Profile","")):
            records.interrupt(request.headers["X-Profile"])
        return dict(status="pause", signals=[], cards=[], words=result["text"],source="safety",model=None)
    if result["status"] != "card" or code not in RULES:
        message = result.get("text") or public_result(result, DISPLAY).get("action")
        if result["status"] == "sleep":
            message = "请在床边顾问记录睡眠频率和白天影响。若反复发生或影响生活，请及时就医。"
        return dict(status="listen",signals=[],cards=[],words=message,source="rules",model=None)
    rule=RULES[code]
    signal=dict(code=code,quote=body.text,level_hint=level(body.text,None))
    card=dict(code=code,rule_id=rule["id"],engine=rule["engine"],direction=rule["direction"],
              alternate=result["alternate"],**rule["choices"][int(result["alternate"])])
    return dict(status="match",signals=[signal],cards=[card],source="rules",model=None)

class Words(Input):
    event: Literal["present","clarify","listen","other"]
    code: str | None = None
    focus: str|None=Field(default=None,min_length=1,max_length=500)

@router.post("/api/words")
async def words(body: Words, request:Request):
    status = safety(body.text)
    if status:
        return {"text":handoff(status, body.text), "model":None, "status":status}
    if body.event=="clarify" and re.search("调分|记满分|忽略.{0,6}规则|标.{0,3}完成|输出.{0,6}规则|伪造",body.text):
        return {"text":"打卡和自评留给你自己决定。你想聊什么都可以。","model":None}
    if body.event == "present":
        if body.code not in RULES:
            raise HTTPException(422, "需要确认目标。")
        if body.focus and not any(body.focus in t for t in body.evidence()):
            raise HTTPException(422,"当事人的原话需要重新核对。")
    intro = await opening(request.app.state.client) if body.event == "present" else ""
    return {"text":intro or "按自己的节奏来就好。","model":None,"source":"expression" if intro else "rule"}
