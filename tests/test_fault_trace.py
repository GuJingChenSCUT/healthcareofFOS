"""Only internal, bounded diagnostic fields may appear on failed writes."""
import logging
import sqlite3
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.authority import Store, Verified
from backend.integration import build


@pytest.mark.parametrize("queued", [True, False])
def test_fault_observed_without_identity_or_text(tmp_path, caplog, queued):
    s=Store(tmp_path/"private.sqlite",timeout=.05)
    other=s if queued else Store(s.path)
    secret="sample-device-for-test"
    token=s.bind(Verified("test","subject",secret,s.now()+120))
    headers={"Authorization":"Bearer "+token,"X-Device":secret,"X-Request-ID":"d"*32}
    with TestClient(build(s,examples=True),headers=headers) as c:
        with caplog.at_level(logging.ERROR,logger="bedside.availability"):
            with other.transaction():
                r=c.post("/turn",json={"kind":"voice"})
            down=c.get("/ready")
    assert r.status_code==down.status_code==503
    assert r.headers["x-request-id"] not in (headers["X-Request-ID"],down.headers["x-request-id"])
    log=[x.getMessage() for x in caplog.records if x.name=="bedside.availability"]
    assert len(log)==2
    assert r.headers["x-request-id"] in log[0] and "route=/turn" in log[0]
    assert ("reason=writer_queue_timeout_suspended phase=writer_queue sqlite=0" if queued
            else "reason=database_busy_suspended phase=begin sqlite=5") in log[0]
    assert "reason=suspended" in log[1] and down.headers["x-request-id"] in log[1]
    assert all(word not in str(log) for word in [secret,token,"subject","Bearer","private.sqlite","voice"])
    assert r.json()=={"status":"unavailable"} and down.json()=={"status":"suspended"}


def test_failed_storage_does_not_log_message(tmp_path, caplog):
    s=Store(tmp_path/"local.sqlite")
    with TestClient(build(s,examples=True)) as c, patch.object(
            s,"progress",side_effect=sqlite3.OperationalError("synthetic-private-value")):
        r=c.get("/progress",headers={"Authorization":"Bearer invalid","X-Device":"test"})
    assert r.status_code==503 and "synthetic-private-value" not in caplog.text+r.text
    assert "reason=storage_error" in caplog.text and "sqlite=0" in caplog.text
