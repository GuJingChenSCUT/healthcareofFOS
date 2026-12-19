from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.app import app as dev
from backend.public_api import app as public


class Containment(TestCase):
    def test_retired_clients_cannot_flush_events(self):
        with patch("sqlite3.connect", side_effect=AssertionError("database reached")):
            for app in (dev, public):
                with TestClient(app) as client:
                    for url in ["/", "/?demo=1", "/bedside/?start=sleep", "/one-thing/"]:
                        result = client.get(url)
                        self.assertIn('href="tel:120"', result.text)
                        self.assertEqual(result.headers["cache-control"], "no-store")
                    for method, path in [
                        ("POST", "/api/action"), ("POST", "/bedside-api/action"),
                        ("PUT", "/api/sleep/records/1"), ("DELETE", "/api/sleep/records/1"),
                        ("POST", "/api/rounds/1/events"), ("POST", "/v2/completions"),
                        ("GET", "/api/sleep/records"), ("POST", "/bedside-api/voice"),
                        ("GET", "/bedside/prototype/bedside.js"), ("POST", "/enter")
                    ]:
                        response = client.request(method, path, json={"input": "dummy-secret"})
                        self.assertEqual(response.status_code, 410)
                        self.assertEqual(response.headers["cache-control"], "no-store")
                        self.assertNotIn("dummy-secret", response.text)
