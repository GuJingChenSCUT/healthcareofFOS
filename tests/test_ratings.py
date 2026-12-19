from itertools import product

import pytest
from pydantic import ValidationError

from backend.ratings import ENGINES, Survey, difference, focus, observations

BASE = dict(form="state-1", key="a"*32, consent=True, stage="before", answers=[1, 2, 3, 4, 5, 5])


def test_every_possible_complete_response():
    for values in product(range(6), repeat=6):
        ratings = Survey(**(BASE | {"answers": list(values)})).points()
        assert list(ratings.values()) == [values[0]+values[1], values[2]+values[3], values[4]+values[5]]
        assert min(ratings.values()) >= 0 and max(ratings.values()) <= 10


@pytest.mark.parametrize("bad", [
    dict(answers=[1]*5), dict(answers=[1]*7), dict(answers=[None]*6),
    dict(answers=[True]*6), dict(answers=[-1]*6), dict(answers=[6]*6),
    dict(answers=[1.2]*6), dict(answers=["4"]*6), dict(consent=False), dict(consent=1),
    dict(form="other"), dict(event="f"*32), dict(stage="after"), dict(stage="auto"),
    dict(owner="me"), dict(points=10), dict(engine="nut"), dict(action="run"),
])
def test_no_guesses_or_client_supplied_results(bad):
    with pytest.raises(ValidationError):
        Survey(**(BASE | bad))


def test_delta_focus_and_ties():
    a = Survey(**BASE).points()
    b = Survey(**(BASE | dict(stage="after", event="b"*32, answers=[3, 4, 3, 4, 4, 4]))).points()
    assert difference(b, a) == dict(nut=4, mov=0, rec=-2)
    assert focus(a, a) == dict(keys=["nut"], reason="relative")
    assert focus(b, a) == dict(keys=["rec"], reason="drop")
    assert focus(b, b) == dict(keys=["nut", "mov"], reason="relative")
    same = dict.fromkeys(ENGINES, 8)
    assert focus(same, same) == dict(keys=[], reason="equal")


def series(tag, changes, engine="nut"):
    return [(tag, engine, tag, day*86400, value) for day, value in enumerate(changes)]


def test_separate_engines_and_independent_days():
    one = series("杯子", [3, 2, 1])
    assert observations([]) == []
    assert not any(r["highlight"] for r in observations(one + series("放松", [1]*3, "rec")))
    other = series("餐具", [1]*3)
    assert [r["title"] for r in observations(one + other) if r["highlight"]] == ["杯子"]
    repeated = series("重复", [5])*60
    entry = next(r for r in observations(one + repeated) if r["title"] == "重复")
    assert (entry["days"], entry["samples"], entry["highlight"]) == (1, 60, False)
    # Daily medians are 0, -0.5, -1, -3, -3, -3. The middle pair is -3 and -1.
    assert observations(one + series("杯子", [-3]*6))[0]["median"] == -2


@pytest.mark.parametrize("a,b", [
    ([2, 2, 2], [2, 1, 2]), ([2, -1, 3], [1, 1, 1]), ([0]*3, [-2]*3),
    ([-1]*3, [-2]*3), ([3]*2, [1]*3), ([3, 3, 0, 0], [1]*4)
])
def test_no_favorite_on_tie_or_limited_or_mixed_evidence(a, b):
    assert not any(r["highlight"] for r in observations(series("a", a) + series("b", b)))
