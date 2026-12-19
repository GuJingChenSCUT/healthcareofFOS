"""Run from the workspace root with python -B -m deploy.test_gateway."""
import hashlib
import os
from pathlib import Path
import secrets
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient

from ._gateway_reference import COOKIE, attach_fixture
from backend._offline_fixture import in_process

ORIGIN = "https://192.0.2.1:9443"


def test_gateway(temp):
    secret = secrets.token_urlsafe(20)
    digest = hashlib.sha256(secret.encode()).hexdigest()
    db = Path(temp) / "test.sqlite3"
    with patch.dict(os.environ, PARTNER_DB=str(db), PARTNER_ORIGIN=ORIGIN, PARTNER_CODE_SHA256=digest):
        from 三引擎._reference import app
        attach_fixture(app)
        from 三引擎 import records
        from 三引擎.intelligence import model_router, safety
        for question in ("不用叫救护车", "拨打120时要说什么？", "怎么拨打120？"):
            assert safety(question) != "urgent", question
        assert records.DB == db
        with patch.object(model_router, "complete", side_effect=AssertionError("No paid requests")), \
                TestClient(in_process(app), base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
            initial = c.get("/")
            assert initial.status_code == 200 and "试用访问码" in initial.text
            assert "frame-ancestors 'none'" in initial.headers["content-security-policy"]
            assert c.get("/web/paper.css").status_code == 200
            for path in ("/.env", "/docs", "/openapi.json", "/web/review.html", "/web/index.html",
                         "/prompts/dialogue.txt", "/测试报告/", "/backend/.data/sleep.sqlite3"):
                assert c.get(path).status_code == 404, path
            for path in ("/api/catalog", "/api/state", "/web/app.js"):
                assert c.get(path).status_code == 401
            for path in ("/api/signals", "/api/words", "/api/voice/transcribe", "/api/rounds"):
                assert c.post(path, json={}).status_code == 401
            assert c.get("/", headers={"Host": "attacker.invalid"}).status_code == 403
            assert c.get("http://192.0.2.1:9443/").status_code == 403
            assert c.post("/enter", data={"code": "bad"}).status_code == 401
            assert c.post("/enter", data={"code": secret}, headers={"Origin": "https://example.com"}).status_code == 403
            login = c.post("/enter", data={"code": secret}, follow_redirects=False)
            assert login.status_code == 303 and login.headers["location"] == "/"
            cookie = login.headers["set-cookie"]
            assert all(item in cookie for item in ("Secure", "HttpOnly", "SameSite=strict", "Max-Age=43200"))
            token = c.cookies.get(COOKIE)
            assert "web/app.js" in c.get("/").text
            assert c.get("/web/app.js").status_code == c.get("/voice.js").status_code == 200
            assert c.get("/web/review.html").status_code == 404
            catalog = c.get("/api/catalog").json()
            assert catalog["hosted"] and catalog["gated"] and len(catalog["rules"]) == 10
            assert c.post("/api/signals", content=b"x" * 16385).status_code == 413
            assert c.post("/api/signals", json={"text": "我现在无法呼吸"}).json()["status"] == "urgent"
            bad = c.post("/api/signals", json={"text": "x" * 501, "extra": "no-reflection"})
            assert bad.status_code == 422 and "no-reflection" not in bad.text
            owner, other = ({"X-Profile": secrets.token_hex(32)} for _ in range(2))
            rid = secrets.token_hex(16)
            start = {"id": rid, "items": [{"code": "SIT_LONG", "initial": 2}]}
            r = c.post("/api/rounds", headers=owner, json=start).raise_for_status().json()
            assert c.get("/api/state", headers=other).json()["rounds"] == []
            for op in ("accept", "finish", "rate"):
                data = {"version": r["version"], "op": op}
                if op == "rate":
                    data["rating"] = 2
                r = c.post(f"/api/rounds/{rid}/events", headers=owner, json=data).raise_for_status().json()
            assert r["version"] == 4 and r["stage"] == "closed"
            plan = {"rid": rid, "time": "15:00", "index": 0}
            assert c.put("/api/plan", headers=owner, json=plan).status_code == 200
            assert c.get("/api/state", headers=owner).json()["plan"]["time"] == "15:00"
            assert c.delete("/api/state", headers={**owner, "Origin": "https://example.com"}).status_code == 403
            assert c.delete("/api/state", headers=owner).status_code == 200
            state = c.get("/api/state", headers=owner).json()
            assert not state["rounds"] and state["plan"] is None
            assert c.post("/api/logout").status_code == 200
            assert COOKIE not in c.cookies
            c.cookies.set(COOKIE, token)
            assert c.get("/api/catalog").status_code == 401
            for _ in range(10):
                result = c.post("/enter", data={"code": "invalid"})
            assert result.status_code == 429
            assert db.is_file()
            print("PASS: TLS, host, session/revocation, origin, body limits, private files, "
                  "safety, check-in, member isolation, plan, deletion, throttling")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test_gateway(tmp)
