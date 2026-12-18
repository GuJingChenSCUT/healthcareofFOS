"""Transport-free scheduling for two authenticated devices and one temporary ledger."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4
from pathlib import Path
import json
import sys
import tempfile

from fastapi import HTTPException
from backend import policy, wire
from backend.authority import Store, Verified

normal = "我总忘记喝水"
wording = (wire.PREFACES[0], "static")


def request(turn, text=normal):
    return wire.Input(turn=turn, original=text, edited=normal)


def run_case(path, scenario, level):
    first = Store(path)
    second = Store(path)
    a = first.bind(Verified("lab", "A", "left", first.now()+600))
    b = second.bind(Verified("lab", "A", "right", second.now()+600))
    turn = first.start(a, "left", "voice").turn
    evaluating, resume = Event(), Event()

    def delayed(original, edited):
        evaluating.set()
        assert resume.wait(10)
        return policy.select(original, edited)

    raw = "突然胸痛" if level == "urgent" else "医嘱禁止负重"
    with ThreadPoolExecutor(1) as pool:
        task = pool.submit(first.decide, a, "left", request(turn, raw), wording, evaluate=delayed)
        assert evaluating.wait(10)
        try:
            if scenario == "replace":
                next_user = second.bind(Verified("lab", "B", "left", second.now()+600))
            if scenario == "logout":
                first.logout(a, "left")
            if scenario == "stronger":
                second.restrict(b, "right", wire.Signal(status="urgent", text=""))
            if scenario == "clear":
                second.restrict(b, "right", wire.Signal(status="pause", text=""))
                with second.transaction() as db:
                    who = second.auth(db,b,"right")
                second.release(who["owner"],who["turn"],"local-check",lambda *_:True)
            n = second.start(b,"right","shortcut").turn
            card = second.decide(b,"right",request(n),wording)
        finally:
            resume.set()
        try:
            feedback = task.result().status
        except HTTPException as exc:
            feedback = exc.status_code
    status = "no-card"
    if card.status == "card":
        try:
            status = second.finish(b, "right", wire.Confirm(
                decision=card.decision, event=uuid4().hex, confirmed=True)).status
        except HTTPException as exc:
            status = exc.status_code
    follow = second.start(b, "right", "text").blocked
    other = None
    if scenario == "replace":
        other = second.start(next_user, "left", "text").blocked
    expected = None if scenario == "clear" else "urgent" if scenario == "stronger" else level
    credits = second.progress(b,"right").count
    ok = (follow == expected and other is None and credits == int(scenario=="clear")
          and (feedback == 401 if scenario in ("replace","logout") else True)
          and (status == "credited" if scenario == "clear" else status in (409,"no-card")))
    return dict(scenario=scenario, level=level, expected=expected, actual=follow, other=other,
                feedback=feedback, finish=status, credits=credits, ok=ok)


def evidence():
    with tempfile.TemporaryDirectory() as td:
        return [run_case(Path(td)/(s+k+".db"),s,k) for s in
                ["other-device","replace","logout","stronger","clear"] for k in ["urgent","pause"]]


def test_accepted_safety_turns_survive_handoff():
    for result in evidence():
        assert result["ok"], result


if __name__ == "__main__":
    rows=evidence()
    Path(sys.argv[1]).write_text(json.dumps(rows,indent=2),"utf8")
    print("handoff",sum(x["ok"] for x in rows),"/",len(rows))
