import json
import os
import unittest
from unittest.mock import patch

import httpx

from backend._dev_reference import app
from backend._offline_fixture import in_process
from backend.model_router import ModelError, complete


MESSAGES = [{"role": "user", "content": "整理一句就医提问。"}]
PRIMARY = {"PRIMARY_BASE_URL": "https://primary.test/v1", "PRIMARY_MODEL": "main",
           "PRIMARY_API_KEY": "primary-test-value"}
FALLBACK = {"DEEPSEEK_API_KEY": "fallback-test-value", "MODEL_TRACKING_ID": "local-only-id"}


def success(model):
    return httpx.Response(200, json={
        "model": model,
        "choices": [{"finish_reason": "stop", "message": {"content": "可以什么时候复查？"}}],
    })


class ModelRouterTests(unittest.IsolatedAsyncioTestCase):
    async def run_route(self, env, handler):
        with patch.dict(os.environ, env, clear=True):
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await complete(client, MESSAGES)

    async def test_deepseek_as_primary_uses_deepseek_options(self):
        def respond(request):
            self.assertEqual(json.loads(request.content)["thinking"], {"type": "disabled"})
            return success("deepseek-flash")

        for base_url in ("https://api.deepseek.com", "https://api.deepseek.com/v1/"):
            with self.subTest(base_url=base_url):
                env = PRIMARY | {"PRIMARY_BASE_URL": base_url, "PRIMARY_MODEL": "deepseek-flash"}
                reply = await self.run_route(env, respond)
                self.assertEqual((reply.provider, reply.fallback_reason), ("primary", None))

    async def test_healthy_primary_needs_no_backup_key(self):
        def respond(request):
            self.assertEqual(str(request.url), "https://primary.test/v1/chat/completions")
            self.assertEqual(request.headers["Authorization"], "Bearer primary-test-value")
            self.assertNotIn("thinking", json.loads(request.content))
            return success("main")

        reply = await self.run_route(PRIMARY, respond)
        self.assertEqual((reply.provider, reply.fallback_reason), ("primary", None))

    async def test_transient_failure_switches_once_and_keeps_credentials_separate(self):
        for failure, reason in [(408, "timeout"), (429, "rate_limit"), (503, "server_error"),
                                ("read", "timeout"), ("connect", "connection")]:
            with self.subTest(failure=failure):
                calls = []

                def respond(request):
                    calls.append(request.url.host)
                    if request.url.host == "primary.test":
                        if failure == "read":
                            raise httpx.ReadTimeout("test")
                        if failure == "connect":
                            raise httpx.ConnectError("test")
                        return httpx.Response(failure)
                    self.assertEqual(str(request.url), "https://api.deepseek.com/chat/completions")
                    self.assertEqual(request.headers["Authorization"], "Bearer fallback-test-value")
                    body = json.loads(request.content)
                    self.assertEqual(body["messages"], MESSAGES)
                    self.assertEqual(body["model"], "deepseek-flash")
                    self.assertNotIn("local-only-id", str(request.headers) + str(body))
                    return success("deepseek-flash")

                reply = await self.run_route(PRIMARY | FALLBACK, respond)
                self.assertEqual(calls, ["primary.test", "api.deepseek.com"])
                self.assertEqual((reply.provider, reply.fallback_reason), ("deepseek", reason))

    async def test_request_errors_refusals_and_partial_answers_do_not_switch(self):
        cases = [
            (httpx.Response(401), "authentication"),
            (httpx.Response(400), "request_error"),
            (httpx.Response(200, json={"choices": [{"finish_reason": "content_filter", "message": {}}]}), "refused"),
            (httpx.Response(200, json={"choices": [{"finish_reason": "length", "message": {"content": "半句"}}]}), "incomplete"),
            (httpx.Response(200, json={"choices": []}), "invalid_response"),
        ]
        for upstream, code in cases:
            with self.subTest(code=code):
                def respond(request):
                    self.assertEqual(request.url.host, "primary.test")
                    return upstream

                with self.assertRaises(ModelError) as error:
                    await self.run_route(PRIMARY | FALLBACK, respond)
                self.assertEqual((error.exception.provider, error.exception.code), ("primary", code))

    async def test_absent_primary_is_reported_and_partial_config_is_rejected(self):
        reply = await self.run_route(FALLBACK, lambda _: success("deepseek-flash"))
        self.assertEqual(reply.fallback_reason, "primary_unconfigured")
        with self.assertRaises(ModelError) as error:
            await self.run_route(FALLBACK | {"PRIMARY_MODEL": "main"}, lambda _: self.fail("unexpected API call"))
        self.assertEqual(error.exception.code, "configuration")

    async def test_backup_error_does_not_expose_upstream_body_or_retry(self):
        calls = []

        def respond(request):
            calls.append(request.url.host)
            return httpx.Response(503 if request.url.host == "primary.test" else 402,
                                  text="private upstream response")

        with self.assertRaises(ModelError) as error:
            await self.run_route(PRIMARY | FALLBACK, respond)
        self.assertEqual(calls, ["primary.test", "api.deepseek.com"])
        self.assertEqual((error.exception.provider, error.exception.code, error.exception.status),
                         ("deepseek", "insufficient_balance", 402))
        self.assertNotIn("private", str(error.exception))


class PreviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_the_fixed_example_can_trigger_the_preview(self):
        transport = httpx.ASGITransport(app=in_process(app))
        with patch.dict(os.environ, {}, clear=True):
            async with app.router.lifespan_context(app), httpx.AsyncClient(
                transport=transport, base_url="http://test", follow_redirects=True
            ) as client:
                page = await client.get("/")
                self.assertEqual(page.status_code, 200)
                self.assertEqual(page.url.path, "/bedside/")
                self.assertNotIn("model", page.url.params)
                self.assertIn("咨询对话", page.text)
                for body in ({"json": {"example": "follow_up", "text": "其他内容"}},
                             {"data": {"example": "follow_up"}}):
                    invalid = await client.post("/api/preview", **body)
                    self.assertEqual(invalid.status_code, 422)
                result = await client.post("/api/preview", json={"example": "follow_up"})
            self.assertEqual(result.status_code, 502)
            self.assertEqual(result.json()["code"], "missing_key")
