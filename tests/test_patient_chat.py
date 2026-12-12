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
        calls.assert_not_awaited()
        self.assertEqual(reply["corrected_quote"], "出院后一周复查")

    async def test_question_about_an_order_cannot_replace_the_order(self):
        for first in ("医嘱是“三周后门诊复查”。", "医嘱是“两周后复诊”，更正为“三周后门诊复查”。"):
            history = [{"question":first, "answer":"请核对。"}]
            for question in ("这句话写的是几周？请按原文回答。", "原句是几周后复查来着？", "再读一遍刚才的原句。"):
                result, calls = await self.ask({"question": question, "history": history})
                self.assertEqual(result["sources"][0]["text"], "三周后门诊复查")
                self.assertNotIn("两周", str(result))
                calls.assert_not_awaited()

    async def test_same_turn_correction_and_readback_use_only_latest_words(self):
        for text in ["出院单原文是“两周后复查”，更正，实际是“一周后复查”。",
                     "医嘱原文：两周后复查。说错了，是一周后复查。",
                     "医嘱写着两周后复查，更正为一周后复查。",
                     "出院单写着“两周后复查”，更正为“一周后复查”，可以帮我解释吗？",
                     "医嘱原文是两周后复查，我说错了，是一周后复查。那我什么时候去？",
                     "出院单是“两周后复查”。不对，是“一周后复查”，请按我更正的内容解释。"]:
            reply, calls = await self.ask({"question": text})
            calls.assert_not_awaited()
            self.assertEqual(reply["sources"][0]["text"], "一周后复查")
            self.assertNotIn("两周", str(reply))
            history = [{"question": text, "answer": reply["claims"][0]["text"]}]
            again, _ = await self.ask({"question":"刚才更正后写的是几周？", "history":history})
            self.assertEqual(again["sources"], reply["sources"])
        adjust = {"question":"我能不能改成五天后复查？", "history":history}
        actual, calls = await self.ask(adjust)
        self.assertEqual((actual["kind"], actual["sources"]), ("refer", []))
        calls.assert_not_awaited()
        history.append({"question":adjust["question"], "answer":actual["message"]})
        recalled, _ = await self.ask({"question":"我刚才确认的原句是几周？", "history":history})
        self.assertEqual(recalled["sources"][0]["text"], "一周后复查")

    async def test_vague_correction_invalidates_prior_quote_and_urgency_takes_priority(self):
        history = [{"question":"原句是“出院两周后复诊”", "answer":"好的。"}]
        for text in ["更正，我说错了。", "是我记错了，一周还是三周我记不清。"]:
            reply, _ = await self.ask({"question":text, "history":history})
            self.assertEqual((reply["kind"], reply["sources"]), ("clarify", []))
        reply, _ = await self.ask({"question":"更正，是下周复诊，但现在他叫不醒。", "history":history})
        self.assertEqual(reply["kind"], "urgent")

    async def test_time_unit_conflict_never_reaches_patient_or_verifier(self):
        answer, calls = await self.ask({"question":"出院单原句是“三天后复诊”"},
                                       proposal(claim("patient","请三周后复诊。"),mode="order",quote="三天后复诊"))
        self.assertEqual(calls.await_count, 1)
        self.assertIn("三天",answer["claims"][0]["text"])
        self.assertNotIn("三周",str(answer))

    async def test_ambiguous_then_confirmed_never_reinstates_previous_order(self):
        turns = [{"question": "原句为“出院两周后复诊”", "answer": "收到"},
                 {"question": "更正，我看错了。", "answer": "请只发确认过的原文。"}]
        reply, _ = await self.ask({"question": "那是几周？", "history": turns})
        self.assertEqual(reply["kind"], "clarify")
        reply, _ = await self.ask({"question": "三天后复诊", "history": turns})
        self.assertEqual(reply["sources"][0]["text"], "三天后复诊")
        self.assertNotIn("两周", str(reply))

    async def test_number_alone_or_missing_eligibility_never_enables_adult_plan(self):
        text = "成人糖尿病患者，血糖3.5 mmol/L，清醒可以安全吞咽，医生确认用15规则"
        valid, calls = await self.ask({"question": text})
        self.assertIn("adult_plan", str(valid))
        calls.assert_not_awaited()
        for question in [text.replace("成人", "儿童"), text.replace("清醒", ""), text.replace("医生确认", "未确认"),
                         text.replace("可以安全吞咽", "不能吞咽"), text.replace("mmol/L", "，单位不明"),
                         text.replace("3.5 mmol/L", "8 mmol/L，另有3.1 mmol/L")]:
            actual, calls = await self.ask({"question": question})
            self.assertIn(actual["kind"], ("urgent", "clarify"))
            self.assertNotIn("adult_plan", str(actual))
            self.assertNotIn("15 克", str(actual))
            calls.assert_not_awaited()

    async def test_safety_rules_also_handle_unseen_requests(self):
        for question in ("请帮忙叫一辆救护车", "我现在需要急救", "爸爸突然说不出话了",
                         "妈妈鼻子流血特别多", "他糖尿病，现在不能安全吞咽"):
            result, calls = await self.ask({"question": question})
            self.assertEqual(result["kind"], "urgent")
            calls.assert_not_awaited()
        for question in ("请问怎么拨打120？", "他没有呼吸困难", "如果突然嘴歪该怎么办？", "不用叫救护车"):
            self.assertFalse(emergency_now(question), question)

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
