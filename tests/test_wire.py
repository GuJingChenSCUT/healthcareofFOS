import unittest
import httpx
from pydantic import ValidationError
from backend import wire
from backend.expression import expression


class StrictTests(unittest.TestCase):
    def test_reject_synthetic_cards(self):
        item = dict(turn=1, status="card", decision="a"*32, engine="nut", title="T",
                    action="a", seconds=10, intro=wire.PREFACES[0], source="static")
        wire.Action(**item)
        for patch in ({"title": ""}, {"action": " "}, {"engine": "other"}, {"seconds": 0},
                      {"seconds": 61}, {"seconds": True}, {"status": "fallback"}, {"intro": "alien"},
                      {"code": 7}, {"decision": "x"}):
            with self.assertRaises(ValidationError):
                wire.Action(**(item | patch))

    def test_explicit_confirmation(self):
        for value in (0, 1, "true", "1", None, False):
            with self.assertRaises(ValidationError):
                wire.Confirm(decision="a"*32, event="b"*32, confirmed=value)


class ExpressionTests(unittest.IsolatedAsyncioTestCase):
    async def test_faults_and_control(self):
        observed = []
        def mock(request):
            observed.append(request.content)
            if isinstance(value, Exception):
                raise value
            if type(value) is int:
                return httpx.Response(value)
            return httpx.Response(200, content=value)
        faults = [httpx.ReadTimeout("test"), httpx.ConnectError("test"), 401, 429, 500, 503,
                  b"", b"null", b"{}", b'{"pick":false}', b'{"pick":3}', b'{"pick":-1}',
                  b'{"pick":"1"}', b'{"pick":1,"action":"x"}', b'{"pick":0,"pick":2}']
        for value in faults:
            self.assertEqual(await expression(httpx.MockTransport(mock)), (wire.PREFACES[0], "fallback"))
        value = b'{"pick":2}'
        self.assertEqual(await expression(httpx.MockTransport(mock)), (wire.PREFACES[2], "substitute"))
        self.assertEqual(len(observed), 16)
        self.assertEqual(set(observed), {b'{"template_ids":[0,1,2]}'})
