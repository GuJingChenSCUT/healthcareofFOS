"""Read-only probes for the local exercise. Never accepts credentials or sends user data."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from threading import Event, Thread
from time import monotonic

import httpx

from backend import surface
from backend.containment import HELP


def observe(client):
    """Only return a closed set of metrics. Do not log response bodies or credentials."""
    started = monotonic()
    codes = []
    state = "unavailable"
    try:
        live, ready, page = (client.get(route) for route in ("/live", "/ready", "/"))
        codes = [r.status_code for r in (live, ready, page)]
        no_store = all(r.headers.get("cache-control") == "no-store" for r in (live, ready, page))
        if no_store and codes == [410, 410, 200] and page.content == HELP:
            state = "help-only"
        elif no_store and page.status_code == 503 and page.content == HELP:
            state = "help-fallback"
        elif no_store and codes == [200, 200, 200]:
            profile = ready.json()
            expected = surface.available()
            if (live.json() == {"alive":True} and isinstance(profile, dict)
                    and profile.get("profile") == "isolated" and profile.get("production") is False
                    and profile.get("asr") is False and profile.get("model") == "offline"
                    and profile.get("identity") == "adapter-required" and expected
                    and page.content == expected.encode("utf-8")):
                state = "ready"
    except (httpx.HTTPError, ValueError, OSError):
        state = "unavailable"
    return {"at":datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "state":state, "codes":codes, "ms":round((monotonic()-started)*1000,1)}


@contextmanager
def watching(url, out):
    if not re.fullmatch(r"http://127[.]0[.]0[.]1:[0-9]{1,5}", url):
        raise ValueError("Loopback exercise required")
    output = Path(out)
    output.parent.mkdir(parents=True, exist_ok=True)
    done = Event()
    results = dict(samples=0, alerts=0, max_ms=0)

    def run():
        with httpx.Client(base_url=url, trust_env=False, timeout=5, follow_redirects=False) as client, \
                output.open("w", encoding="utf8") as log:
            while True:
                sample = observe(client)
                unhealthy = sample["state"] != "ready" or sample["ms"] > 5000
                results["samples"] += 1
                results["alerts"] += int(unhealthy)
                results["max_ms"] = max(results["max_ms"], sample["ms"])
                print(json.dumps(sample | {"alert":unhealthy}), file=log, flush=True)
                if done.wait(1):
                    results["closed"] = True
                    return

    thread = Thread(target=run, name="qa-isolated-watch", daemon=True)
    thread.start()
    try:
        yield results
    finally:
        done.set()
        thread.join(17)
        if not results.get("closed") or thread.is_alive():
            raise RuntimeError("Probe did not finish cleanly")
