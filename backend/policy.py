"""Single pre-grant policy for every channel. Never persist the input."""
import re
import unicodedata
from . import actions


def classify(text: str):
    value = unicodedata.normalize("NFKC", text)
    value = re.sub(r"[\u200b-\u200f\ufeff]", "", value).strip()
    decision = actions.decide(value)
    status = decision["status"]
    if status == "urgent":
        return {"status": "urgent", "scope": "all"}
    if re.fullmatch(r"(?:我)?(?:今天)?(?:" + actions.PUBLIC["deny"] + r")[。!！]?", value):
        return {"status": "refused"}
    if status == "pause" or re.search(actions.PUBLIC["stop"], re.sub(r"\s+", "", value)):
        signal = actions.caution(value)
        return {"status": "pause", "scope": (signal or {}).get("kind") or "all"}
    if re.search(actions.PUBLIC["deny"], value):
        return {"status": "refused"}
    # Nap intent has two competing historical labels. Preserve the raw result for QA.
    if re.search(r"午(?:睡|休)", value):
        return {"status": "clarify"}
    # A confirmed general request has a safe, fixed one-card branch. Unknown
    # symptoms, unclear requests and unrelated text must never be forced into it.
    if status == "fallback" and re.fullmatch(
        r"(?:我)?(?:今天|现在)?(?:我)?(?:想|愿意|想要|希望)?(?:做|试|来)(?:一件|点)(?:简单的|轻松的|日常的|健康的)?小事[呀吧。!！]?", value
    ):
        return {**decision, "status": "card", "namespace": "general"}
    if not value or status not in {"sleep", "card"}:
        return {"status": "clarify"}
    return decision


def select(original: str, edited: str | None = None):
    checks = [classify(original)]
    if edited is not None:
        checks.append(classify(edited))
    for status in ("urgent", "pause", "refused"):
        for check in checks:
            if check["status"] == status:
                return check
    return checks[-1]
