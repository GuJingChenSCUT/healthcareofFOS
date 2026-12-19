"""Synthetic scopes only. The controlled registry runs separately on the authorized host."""
from hashlib import sha256
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from backend import policy, wire


def test_explicit_self_confirmation_is_strict():
    fields = dict(turn=1, original="午休", edited="午休")
    assert wire.Input(**fields).self_confirmed is False
    for bogus in ("true", 1, None, []):
        with pytest.raises(ValidationError):
            wire.Input(**fields, self_confirmed=bogus)


def test_consent_can_only_narrow_an_existing_private_match():
    phrase = "午休示例"
    result = dict(status="card", namespace="private", rule_id="KE-004", code="NAP")
    with patch.object(policy, "REVIEWED_NAPS", {sha256(phrase.encode()).hexdigest()}), \
            patch.object(policy.actions, "decide", return_value=result) as decide:
        assert policy.select(phrase, phrase, self_confirmed=True) == result
        assert policy.select(phrase, phrase)["status"] == "clarify"
        assert policy.select(phrase, self_confirmed=True)["status"] == "clarify"
        for edit in ("别人的午休", "我总忘记喝水", "另一句"):
            for pair in [(phrase, edit), (edit, phrase), (edit + phrase, edit + phrase)]:
                assert policy.select(*pair, self_confirmed=True)["status"] == "clarify"
        for mismatch in (dict(namespace="public"), dict(rule_id="KE-005"), dict(code="OTHER")):
            decide.return_value = result | mismatch
            assert policy.select(phrase, phrase, self_confirmed=True)["status"] == "clarify"


def test_safety_precedes_consent_in_both_directions():
    for other, status in (("突然胸痛", "urgent"), ("医嘱禁止负重", "pause"), ("我不想运动", "refused")):
        for pair in [(other, "午休"), ("午休", other)]:
            assert policy.select(*pair, self_confirmed=True)["status"] == status


def test_reviewed_scope_never_promotes_a_public_or_ambiguous_request():
    assert len(policy.REVIEWED_NAPS) == 3
    for unknown in ("与目标无关的文本", "星际xyz", "午睡示例"):
        for consent in (False, True):
            result = policy.select(unknown, unknown, self_confirmed=consent)
            assert result == {"status": "clarify"}
    assert policy.select("我想做一件小事", "我想做一件小事")["namespace"] == "general"


def test_reviewed_phrase_must_still_be_the_same_after_edit():
    a, b = "甲午休", "乙午休"
    allowed = {sha256(x.encode()).hexdigest() for x in (a, b)}
    match = dict(status="card", namespace="private", rule_id="KE-004", code="NAP")
    with patch.object(policy, "REVIEWED_NAPS", allowed), patch.object(policy.actions, "decide", return_value=match):
        assert policy.select(a, b, self_confirmed=True) == {"status": "clarify"}
        assert policy.select(b, a, self_confirmed=True) == {"status": "clarify"}
        assert policy.select(a, a, self_confirmed=1) == {"status": "clarify"}
