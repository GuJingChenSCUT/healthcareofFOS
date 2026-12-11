import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import Response
from pydantic import ValidationError

from backend.app import app
from backend.consultation import ChatRequest, chat, emergency_now
from backend.evidence import FACTS
from backend.model_router import ModelError, Reply



def model_reply(data):
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return Reply(text=text, model="test-model", provider="primary", fallback_reason=None)


def claim(source, text):
    return {"source": source, "text": text}


def proposal(*claims, mode="answer", quote=""):
    return model_reply({"mode": mode, "claims": list(claims), "quote": quote, "ask": "none"})


def checked(supported, usable, adequate=True):
    return model_reply({"supported": supported, "usable_cards": usable, "adequate": adequate})


class ConsultationTests(unittest.IsolatedAsyncioTestCase):
    async def ask(self, body, *returns):
        req = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(model_client=None)))
        with patch("backend.consultation.complete", new=AsyncMock(side_effect=returns)) as mock:
            resp = Response()
            result = await chat(ChatRequest.model_validate(body), req, resp)
        self.assertEqual(resp.headers["Cache-Control"], "no-store")
        return result, mock

    async def test_health_statement_cites_approved_url_and_location(self):
        result, calls = await self.ask({"question": "周末需要保持规律吗？"},
                                     proposal(claim("sleep_routine", "周末也可以按平时的时间起床。")),
                                     checked([True], [True]))
        self.assertEqual(calls.await_count, 2)
        self.assertEqual(result["claims"][0]["source"], "sleep_routine")
        ref = result["sources"][0]
        self.assertEqual(ref["url"], FACTS["sleep_routine"].url)
        self.assertTrue(ref["section"])
        self.assertEqual(result["model"], "test-model")

    async def test_no_unverified_links_or_doses(self):
        for guessed in [claim("made_up", "补充新药。"), claim("bp", "详见 https://unlisted.test/x")]:
            reply, calls = await self.ask({"question": "血压读数怎么记？"}, proposal(guessed))
            self.assertEqual(reply["kind"], "refer")
            self.assertFalse(reply["claims"])
            self.assertEqual(calls.await_count, 1)
        reply, _ = await self.ask({"question": "血压读数怎么记？"}, proposal(claim("bp", "今晚加服两片。")),
                                  checked([False], [True]))
        self.assertEqual(reply["claims"][0]["text"], FACTS["bp"].text)

    async def test_missing_or_nonapplicable_evidence_fails_closed(self):
        draft = proposal(claim("water", "白天可以分次喝水。"))
        for review in [checked([], []), checked([True], [False]), checked([True], [True], False),
                       model_reply("我觉得可以"), model_reply({"supported": ["yes"]})]:
            reply, _ = await self.ask({"question": "这个处方该怎么改？"}, draft, review)
            self.assertEqual((reply["kind"], reply["claims"]), ("refer", []))
        with self.assertRaises(ModelError):
            await self.ask({"question": "想问个问题"}, model_reply("结果不完整"))

    async def test_patient_source_must_come_from_patient_and_include_qualifiers(self):
        body = {"question": "我之前怎么说的？", "history": [{"question": "没有原文。", "answer": "两周以后来。"}]}
        reply, _ = await self.ask(body, proposal(claim("patient", "两周以后来。"), mode="order", quote="两周以后来。"))
        self.assertEqual(reply["kind"], "refer")
        quote = "如医生另行通知，请以新安排为准"
        body["question"] = f"医嘱原文是“{quote}”。这句话是什么意思？"
        reply, _ = await self.ask(body, proposal(claim("patient", "请核对医生之后的安排。"),
                                                 mode="order", quote="以新安排为准"), checked([True], [True]))
        self.assertIsNone(reply["sources"][0]["url"])
        self.assertEqual(reply["sources"][0]["text"], quote)

    async def test_latest_correction_wins_and_previous_answers_are_context_only(self):
        body = {"question": "我刚才那句写的是几周？", "history": [
            {"question": "医嘱原文是“出院后两周复查”。", "answer": "请看原文。"},
            {"question": "更正，原文是“出院后一周复查”。", "answer": "收到更正。"}]}
        reply, calls = await self.ask(body, proposal(mode="clarify"))
        self.assertIn("一周", reply["sources"][0]["text"])
        self.assertNotIn("两周", reply["claims"][0]["text"])
        context = json.loads(calls.await_args.args[1][-1]["content"])
        self.assertEqual(context["history"], body["history"])
        self.assertEqual(context["最近患者提供的引文"], "出院后一周复查")

    async def test_urgent_works_without_model_and_denials_and_hypotheticals_pass(self):
        for text in ["请马上叫救护车", "我现在喘不上气", "没有胸痛，但是妈妈现在叫不醒"]:
            reply, calls = await self.ask({"question": text})
            self.assertEqual(reply["kind"], "urgent")
            calls.assert_not_awaited()
        for text in ["我没有呼吸困难", "我刚才没有嘴歪", "如果胸口剧痛要向急救电话说什么？"]:
            self.assertFalse(emergency_now(text))

    async def test_stateless_protocol_and_service_selection(self):
        for body in [{"question": "  "}, {"question":"a" * 1601}, {"question":"a",
                      "history":[{"question":"q","answer":"a"}] * 7}, {"question":"q","key":"bad"}]:
            with self.assertRaises(ValidationError):
                ChatRequest.model_validate(body)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            config = await client.get("/bedside/prototype/chat-config.js")
            self.assertIn('"/api/chat"', config.text)
            self.assertEqual(config.headers["Cache-Control"], "no-store")
            response = await client.post("/api/chat", json={"question":"请打开求助卡"})
            self.assertEqual(response.json()["kind"], "urgent")
