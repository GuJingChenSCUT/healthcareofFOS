"""No clinical rules added. Preserve the existing veto on formatting changes."""
import pytest
from backend.policy import select


@pytest.mark.parametrize("separator", ["\u2060", "\u00ad", "\n", "/", "、", "－", "。", "，", "\u202e", "\ufe0f"])
def test_interrupt_unchanged_by_formatting(separator):
    normal = "我总忘记喝水"
    for phrase, expected in [
        ("我突然胸{}痛，想运动", "urgent"),
        ("我喘不{}过气，想运动", "urgent"),
        ("医嘱禁{}止负重，我想运动", "pause"),
        ("护士说不许下{}床，我想运动", "pause"),
        ("我不{}想运动，我想运动", "refused"),
    ]:
        raw = phrase.format(separator)
        # The original mixed refusal was already paused by the clinical guard across whitespace.
        if expected == "refused" and separator.isspace():
            expected = "pause"
        for first, last in [(raw, raw), (normal, raw), (raw, normal)]:
            result = select(first, last, self_confirmed=True)
            assert result["status"] == expected and "decision" not in result


def test_compact_reading_is_veto_only():
    for example in ("没有胸/痛", "假如我胸、痛该怎么办", "如何识别胸\u2060痛"):
        assert select(example)["status"] != "urgent"
    assert select("我没有胸痛，但现在我喘不/过气")["status"] == "urgent"
    assert select("我想做一件/小事")["status"] != "card"
    assert select("我总忘记喝水")["status"] == "card"
