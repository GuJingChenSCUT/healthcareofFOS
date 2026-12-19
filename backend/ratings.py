"""Six voluntary self-ratings. No diagnosis, eligibility, credit, or model input."""
from collections import defaultdict
from statistics import median
from typing import Annotated, Literal

from pydantic import Field, StrictBool, model_validator

from .wire import Key, Wire

FORM = "state-1"
ENGINES = ("nut", "mov", "rec")
ITEMS = {
    "nut": ("进食时的舒适感", "饮水的满足感"),
    "mov": ("保持姿势的舒适感", "日常活动的轻松程度"),
    "rec": ("此刻的精力", "身心放松的程度"),
}
# These are product heuristics for this isolated exercise, not clinical cutoffs.
WINDOW = 15 * 60
MIN_DAYS = 3
Rating = Annotated[int, Field(ge=0, le=5)]


class Survey(Wire):
    form: Literal["state-1"]
    key: Key
    consent: StrictBool
    answers: list[Rating] = Field(min_length=6, max_length=6)
    stage: Literal["before", "after"]
    event: Key | None = None

    @model_validator(mode="after")
    def authorized(self):
        if not self.consent or (self.stage == "after") != (self.event is not None):
            raise ValueError("Require consent and an event only for a follow-up")
        return self

    def points(self):
        return {k: sum(self.answers[i:i + 2]) for k, i in zip(ENGINES, (0, 2, 4))}


def difference(new, previous):
    return {k: new[k] - previous[k] for k in ENGINES}


def focus(points, initial):
    """A conversation topic only. Never manufacture a complaint or break a tie."""
    changes = difference(points, initial)
    low = min(changes.values())
    values = changes if low < 0 else points
    keys = [k for k in ENGINES if values[k] == min(values.values())]
    return dict(keys=[] if len(keys) == len(ENGINES) else keys, reason=(
        "equal" if len(keys) == len(ENGINES) else "drop" if low < 0 else "relative"
    ))


def observations(pairs):
    """Compare within a dimension. Weight days equally, not repeated taps.

    Each pair has a validated version + rule + action identity and two actual
    measurements. No imputation. An observation can never issue an action.
    """
    grouped = defaultdict(lambda: defaultdict(list))
    for key, engine, title, completed_at, change in pairs:
        day = (completed_at + 28800) // 86400
        grouped[engine, key, title][day].append(change)
    results = []
    for (engine, _, title), days in grouped.items():
        shifts = [median(v) for v in days.values()]
        results.append(dict(engine=engine, title=title, days=len(days),
                            samples=sum(map(len, days.values())),
                            improved=sum(n > 0 for n in shifts),
                            lower=sum(n < 0 for n in shifts),
                            median=median(shifts), highlight=False))
    for engine in ENGINES:
        eligible = [r for r in results if r["engine"] == engine and r["days"] >= MIN_DAYS]
        if len(eligible) < 2:
            continue
        ranked = sorted(eligible, key=lambda r: r["median"], reverse=True)
        best = ranked[0]
        if (best["median"] > max(0, ranked[1]["median"]) and
                best["improved"] > best["days"] / 2 and not best["lower"]):
            best["highlight"] = True
    return sorted(results, key=lambda r: (r["engine"], -r["median"], r["title"]))
