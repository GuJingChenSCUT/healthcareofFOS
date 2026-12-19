"""Operational status must reflect the delivered H5, not just a successful health route."""
import json

import httpx
import pytest

from backend import surface
from deploy.qa_watch import observe, watching


@pytest.mark.parametrize("mode", ["ok","production","microphone","wrong-page","cache","missing","connection"])
def test_profile_and_screen_must_match(mode):
    routes = []
    def respond(req):
        routes.append(req.url.path)
        assert "authorization" not in req.headers
        if mode == "connection":
            raise httpx.ConnectError("discarded-body")
        profile = dict(profile="isolated", production=mode=="production", identity="adapter-required",
                       asr=mode=="microphone", model="offline")
        headers = {"cache-control":"public" if mode=="cache" else "no-store"}
        if req.url.path == "/":
            return httpx.Response(200, text="discarded-body" if mode=="wrong-page" else surface.available(),
                                  headers=headers)
        if req.url.path == "/ready" and mode=="missing":
            return httpx.Response(503, text="discarded-body", headers=headers)
        return httpx.Response(200, json=profile if req.url.path=="/ready" else {"alive":True}, headers=headers)
    with httpx.Client(transport=httpx.MockTransport(respond), base_url="http://127.0.0.1:18080") as client:
        sample = observe(client)
    assert "discarded-body" not in json.dumps(sample)
    assert (sample["state"]=="ready") == (mode=="ok")
    assert set(routes) <= {"/live","/ready","/"}


def test_watcher_rejects_non_local_target(tmp_path):
    with pytest.raises(ValueError), watching("https://remote.invalid", tmp_path/"unused"):
        pytest.fail("unexpected probe")
    assert not (tmp_path/"unused").exists()
