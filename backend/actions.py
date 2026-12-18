"""Deterministic routing. Never serve the private matcher table or send it to a provider."""
import asyncio
import hashlib
import unicodedata
from . import contracts
import json
import os
import re
from pathlib import Path

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from 三引擎.rules import RULES, alternative
from . import model_router
from .consultation import emergency_now, caution
from .safety import screen

router = APIRouter()
ROOT = Path(__file__).resolve().parents[1]
PUBLIC = json.loads((ROOT/"docs/prototype/activity-list.js").read_text("utf8").split(" = ", 1)[1].strip().removesuffix(";"))
def rule_path():
    return Path(os.getenv("BEDSIDE_RULES") or ROOT / "backend/.data/ke-rules.json")


def load_prompts():
    # Local-only copy. The public checkout has neither the private mappings nor their actions.
    path = rule_path().with_name("ke-prompts.json")
    if not path.is_file():
        return {}
    prompts = json.loads(path.read_text("utf8"))
    if not isinstance(prompts, dict) or any(
        not isinstance(pair, list) or len(pair) != 2
        or not all(isinstance(value, str) and value.strip() for value in pair)
        for pair in prompts.values()
    ):
        raise ValueError("本机动作文案格式错误")
    return prompts


NOTES = load_prompts()


def load_private():
    path = rule_path()
    if not path.is_file():
        return ()
    rows = json.loads(path.read_text("utf8"))
    if len(rows) != 25 or {row["id"] for row in rows} != {f"KE-{n:03d}" for n in range(1,26)}:
        raise ValueError("私有规则编号缺少或重复")
    # Frozen mapping for this reviewed release. No raw private entry in the checkout.
    if path.name == "ke-rules.json" or path.with_name("ke-prompts.json").is_file():
        identity = sorted((row["id"],row["code"],row["engine"]) for row in rows)
        digest = hashlib.sha256(json.dumps(identity,separators=(",",":")).encode()).hexdigest()
        if digest != "74bb5d83a8e79347356fcbd2a817ebe6efcce19d746b3e66bbb4ac567a41d13d":
            raise ValueError("规则映射未通过本版校验")
    checked = []
    for row in rows:
        code = row["code"]
        if code not in {*RULES, *NOTES, "SLEEP_LOG"} or row["engine"] not in {"nut","rec","mov"}:
            raise ValueError("规则的动作或引擎无效")
        if code=="SLEEP_LOG" and row["engine"]!="rec":
            raise ValueError("睡眠流程引擎不匹配")
        pattern = re.compile(row["pattern"])
        if pattern.search("") or (code in RULES and RULES[code]["engine"] != row["engine"]):
            raise ValueError("规则与动作不匹配")
        checked.append((pattern, row["id"], row["engine"], code))
    return tuple(checked)

PRIVATE = load_private()
OPENINGS = ("先从这一件小事开始。", "选一件现在方便做的事吧。", "按自己的节奏来就好。")
DENY = re.compile(PUBLIC["deny"])
def personal(text):
    if any(re.search(PUBLIC[key],text) for key in ("deny","conditional","unclear")):
        return ""
    text=re.sub(r"[^\S\n]+", "", text)
    kept=[]
    excluded=False
    for part in re.split(PUBLIC["parts"],text):
        if not part:
            continue
        if re.search(PUBLIC["actor"],part):
            excluded=True
            continue
        if re.match("^(?:现在|今天|最近|其实)?我",part):
            excluded=False
        if not excluded and not any(re.search(PUBLIC[key],part) for key in ("negated","indirect")):
            kept.append(part)
    return "，".join(kept)


def decide(text):
    text=re.sub(r"[\u200b-\u200f\ufeff]", "", unicodedata.normalize("NFKC",text))
    if emergency_now(text):
        return dict(status="urgent", text="请立即求助，中国内地请拨打 120。")
    if advice := caution(text):
        return dict(status="pause", text=advice["text"], source=advice["source"])
    if plan := screen(text):
        # Preserve the existing conditional clinical safeguards ahead of any lifestyle action.
        facts = [fact for _,fact in plan.cards]
        parts = [plan.message, *(f.text for f in facts), plan.question]
        source = {"label":facts[0].institution, "url":facts[0].url} if facts else None
        return dict(status="pause", text=" ".join(filter(None,parts)), source=source)
    if re.search(PUBLIC["stop"], text):
        return dict(status="pause", text=PUBLIC["stopText"])
    text=personal(text)
    if not text:
        return dict(status="listen", text="我在听。先不安排这件事。")
    # Explicit precedence independent of private file order. Specific nap before generic waking.
    nap = bool(re.search(r"午(?:睡|休)", text))
    if nap:
        text=re.sub(r"(午(?:睡|休))醒来",r"\1后",text)
    def rank(row):
        return (0 if nap and row[1]=="KE-004" else 1,row[1])
    source="private"
    for pattern, rid, engine, code in sorted(PRIVATE,key=rank):
        if pattern.search(text):
            break
    else:
        source="public"
        code = next((k for k,v in PUBLIC["matches"].items() if re.search(v,text)), None)
        if not code:
            return dict(status="fallback", **PUBLIC["fallback"])
        if code == "SLEEP_LOG":
            return dict(status="sleep",engine="rec",code=code,rule_id=None)
        rid,engine = RULES[code]["id"],RULES[code]["engine"]
    info = dict(engine=engine, code=code, rule_id=rid, namespace=source)
    if code == "SLEEP_LOG":
        return dict(status="sleep", **info)
    if code in RULES:
        alt = alternative(code,text)
        if engine == "mov" and re.search(r"疼|痛|受限|难受|不适|膝盖|轮椅",text):
            alt = True
        card = RULES[code]["choices"][int(alt)]
        action = {k:card[k] for k in ("title","action","seconds")}
    else:
        title, detail = NOTES[code]
        alt = False
        action = dict(title=title, action=detail, seconds=30)
    return dict(status="card", **info, **action, alternate=alt)

def load_display():
    if not PRIVATE:
        return {}
    path = rule_path().with_name("ke-display.json")
    data = json.loads(path.read_text("utf8"))
    if not isinstance(data, dict) or set(data) != set(NOTES):
        raise ValueError("独立公开措辞不完整")
    for code, pair in data.items():
        if (not isinstance(pair, list) or len(pair) != 2
            or any(not isinstance(x, str) or not 1 <= len(x) <= 120 or
                   any(y in x for group in NOTES.values() for y in group)
                   or re.search(r"KE-\d|https?://|[<>]", x) for x in pair)):
            raise ValueError("公开措辞需要复核")
    return data


def _project(result, display):
    state=result["status"]
    if state == "urgent":
        return {"status":"urgent"}
    if state == "sleep":
        return {"status":"sleep"}
    if state in ("pause","listen"):
        reply={"status":state, "text":result["text"]}
        source=result.get("source")
        if source and source["url"].startswith("https://"):
            reply["source"]={k:source[k] for k in ("label","url")}
        return reply
    if state not in ("card","fallback"):
        return {"status":"listen","text":"请再说具体一点。"}
    code=result["code"]
    if code in NOTES:
        title, detail = display[code]
    else:
        title, detail = result["title"],result["action"]
    return {"status":state, "engine":result["engine"], "title":title,
            "action":detail, "seconds":result["seconds"]}


def present(result, display):
    packet = _project(result, display)
    return contracts.decision.validate_python(packet).model_dump(exclude_none=True)


DISPLAY = load_display()


def fingerprint():
    from .consultation import RULE_FILE
    paths = [Path(__file__), RULE_FILE, RULE_FILE.with_name("activity-list.js"),
             ROOT/"三引擎/三引擎动作规则表.csv", ROOT/"三引擎/rules.py",
             ROOT/"backend/safety.py", ROOT/"backend/consultation.py", ROOT/"backend/policy.py"]
    if PRIVATE:
        paths += [rule_path(),rule_path().with_name("ke-prompts.json"),rule_path().with_name("ke-display.json")]
    h=hashlib.sha256()
    for path in paths:
        h.update(hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).digest())
    return h.hexdigest()


VERSION = fingerprint()


def identity(result):
    return "/".join((result.get("namespace","system"),VERSION,
                     result.get("rule_id") or result.get("code") or result["status"]))


def evaluate(request, text, display):
    raw=decide(text)
    request.state.outcome=raw["status"]+" "+identity(raw)
    return present(raw,display)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    text: str = Field(min_length=1,max_length=1600)

async def opening(client):
    """Only optional phrasing, after the decision. No patient, rule, or action data."""
    if os.getenv("BEDSIDE_POLISH") != "1":
        return ""
    try:
        reply = await asyncio.wait_for(model_router.complete(client, [
            {"role":"system","content":"请只选一句鼓励语，逐字返回。不添加任何其他内容。"},
            {"role":"user","content":"\n".join(OPENINGS)}], max_tokens=45,temperature=0), 1.2)
        return reply.text.strip() if reply.text.strip() in OPENINGS else ""
    except (model_router.ModelError, TimeoutError):
        return ""

@router.post("/api/action",response_model=contracts.Decision,response_model_exclude_none=True)
async def action(body: Input,request: Request,response: Response):
    response.headers["Cache-Control"]="no-store"
    result=evaluate(request,body.text,DISPLAY)
    if result["status"]=="card":
        result["intro"]=await opening(request.app.state.model_client)
    return result
