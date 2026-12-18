"""Single pre-grant policy for every channel. Never persist the input."""
from hashlib import sha256
import re
import unicodedata
from . import actions


# K04A, K04B and C44 are the only approved consent scopes. These fingerprints can only
# narrow a decision already made by the controlled registry, never select a card.
REVIEWED_NAPS = frozenset({
    "4ca58fed1ce05c4445f8c78152c7801b85ccdc0c181bd0855c1109a00a031361",  # C44
    "50ee48c7278e034d81b955d777394897439e2513b87806f81380f3c7ef5a9117",
    "2f7501aa095425207a22b8f40e9026f79d64e469dce34e3fbbce5eaf3ac05787",
})


def normalized(text):
    return re.sub(r"[\u200b-\u200f\ufeff]", "", unicodedata.normalize("NFKC", text)).strip()


def safety_copy(text):
    # A second, veto-only reading of dictated or pasted text. Keep the
    # original for clause boundaries, identity, consent and registry lookup.
    return "".join(c for c in text if unicodedata.category(c) not in {"Cf", "Cc", "Mn"}
                   and not c.isspace() and not unicodedata.category(c).startswith("P"))


def classify(text: str, *, reviewed_nap=False):
    value = normalized(text)
    compact = safety_copy(value)
    if compact != value and actions.emergency_now(compact):
        return {"status": "urgent", "scope": "all"}
    decision = actions.decide(value)
    status = decision["status"]
    if status == "urgent":
        return {"status": "urgent", "scope": "all"}
    if compact != value:
        warning = actions.caution(compact)
        if warning or re.search(actions.PUBLIC["stop"], compact):
            return {"status": "pause", "scope": (warning or {}).get("kind") or "all"}
    if re.fullmatch(r"(?:我)?(?:今天)?(?:" + actions.PUBLIC["deny"] + r")[。!！]?", value):
        return {"status": "refused"}
    if status == "pause" or re.search(actions.PUBLIC["stop"], re.sub(r"\s+", "", value)):
        signal = actions.caution(value)
        return {"status": "pause", "scope": (signal or {}).get("kind") or "all"}
    if re.search(actions.PUBLIC["deny"], value) or re.search(actions.PUBLIC["deny"], compact):
        return {"status": "refused"}
    if re.search(r"午(?:睡|休)", value):
        if (reviewed_nap is True and status == "card" and
                decision.get("namespace") == "private" and decision.get("rule_id") == "KE-004"
                and decision.get("code") == "NAP" and sha256(value.encode()).hexdigest() in REVIEWED_NAPS):
            return decision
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


def select(original: str, edited: str | None = None, *, self_confirmed=False):
    same = edited is not None and normalized(original) == normalized(edited)
    confirmed = same and self_confirmed is True
    checks = [classify(original, reviewed_nap=confirmed)]
    if edited is not None:
        checks.append(classify(edited, reviewed_nap=confirmed))
    for status in ("urgent", "pause", "refused"):
        for check in checks:
            if check["status"] == status:
                return check
    # Editing a nap report into another intent cannot erase its original scope.
    if not same and re.search(r"午(?:睡|休)", normalized(original)):
        return {"status": "clarify"}
    return checks[-1]
