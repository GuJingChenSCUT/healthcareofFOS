"""Validation at the integration boundary. No rule text is returned by the UI."""
import hashlib
import json
from . import actions


def canonical(rows, prompts, display):
    ids = {f"KE-{i:03}" for i in range(1, 26)}
    if not isinstance(rows, list) or len(rows) != 25 or {r["id"] for r in rows} != ids:
        raise ValueError("rule ids")
    if not prompts or set(prompts) != set(display):
        raise ValueError("display mapping")
    material = [sorted(rows, key=lambda r:r["id"]), prompts, display]
    return hashlib.sha256(json.dumps(material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def verify(expected):
    if not expected or not actions.PRIVATE:
        raise ValueError("controlled rules unavailable")
    if actions.fingerprint() != actions.VERSION:
        raise ValueError("runtime configuration changed")
    rows = json.loads(actions.rule_path().read_text("utf8"))
    if canonical(rows, actions.NOTES, actions.DISPLAY) != expected:
        raise ValueError("unreviewed configuration")
    return actions.VERSION
