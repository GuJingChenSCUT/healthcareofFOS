from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.app import app as dev
from backend.public_api import app as public
from 三引擎.app import app as legacy
from deploy.gateway import create_app


DEV = [
    "POST /api/action", "POST /api/chat", "POST /api/preview",
    "GET /api/sleep/records", "GET /api/sleep/records/summary",
    "PUT /api/sleep/records/{record_id}", "PUT /api/sleep/records/{record_id}/feedback",
    "DELETE /api/sleep/records/{record_id}", "POST /api/voice/transcribe",
]
PUBLIC = ["GET /bedside-api/status", "POST /bedside-api/action", "POST /bedside-api/voice",
          "POST /bedside-api/express"]
LEGACY = [
    "POST /api/voice/transcribe", "GET /api/catalog", "POST /api/signals",
    "POST /api/words", "GET /api/state", "DELETE /api/state", "POST /api/rounds",
    "POST /api/rounds/{rid}/events", "PUT /api/plan", "DELETE /api/plan", "POST /api/interrupt",
    "POST /enter", "POST /api/logout"
]


class Retirement(TestCase):
    def test_26_historical_operations_and_gateway(self):
        targets = [(dev, DEV), (public, PUBLIC), (legacy, LEGACY), (create_app(), LEGACY)]
        with patch("sqlite3.connect", side_effect=AssertionError("unexpected persistence")):
            for app, endpoints in targets:
                with TestClient(app) as client:
                    self.assertIn('href="tel:120"',client.get("/").text)
                    for name in endpoints:
                        method,path = name.split()
                        r = client.request(method,path.format(record_id="1",rid="1"),json={"fake":True})
                        self.assertEqual((r.status_code,r.json()),(410,{"status":"suspended"}),name)
                        self.assertEqual(r.headers["cache-control"],"no-store")
