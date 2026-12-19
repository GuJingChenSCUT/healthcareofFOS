"""The public demo must work without any private file or paid model."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx

from backend import actions
from backend._dev_reference import app
from backend._offline_fixture import in_process
from 三引擎 import intelligence


class BedsideRules(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.object(actions, "PRIVATE", ()))
        self.enterContext(patch.dict(os.environ, {"BEDSIDE_POLISH": "0"}))

    def test_public_engines_and_durations(self):
        for phrase, code, engine in [
            ("总忘了喝水", "WATER_CUE", "nut"),
            ("坐了一下午", "SIT_LONG", "mov"),
            ("睡前总刷手机", "BED_PHONE", "rec"),
        ]:
            with self.subTest(phrase=phrase):
                result = actions.decide(phrase)
                self.assertEqual((result["status"], result["code"], result["engine"]),
                                 ("card", code, engine))
                self.assertTrue(0 < result["seconds"] <= 60)
        self.assertEqual(actions.decide("我今天失眠了")["status"], "sleep")
        self.assertEqual(actions.decide("我只是想说，今天没睡好")["status"], "listen")
        self.assertEqual(actions.decide("我妈昨晚失眠")["status"], "listen")
        self.assertEqual(actions.decide("我没有失眠")["status"], "listen")
        self.assertEqual(actions.decide("普通的一天")["code"], "CHECK_IN")

    def test_help_and_restrictions_precede_actions(self):
        for status, phrases in {
            "urgent": ("没有胸痛，但我喘不过气", "我妈刚才突然说不清楚，现在好多了",
                       "失眠，胸口像压了块石头", "突然头疼得受不了", "手脚抽搐", "人叫不醒", "打120"),
            "pause": ("医生不让我喝水，总忘了喝水", "刚崴脚，还想运动", "失眠，能加半片安眠药吗",
                      "夜里反复憋醒，睡不好", "手术后要卧床，坐太久了", "久坐，膝盖变形了", "午睡以后头痛加重",
                      "喝水就咳，想多喝点水", "低血糖，忘记喝水"),
        }.items():
            for phrase in phrases:
                with self.subTest(phrase=phrase):
                    result = actions.decide(phrase)
                    self.assertEqual(result["status"], status)
                    self.assertNotIn("action", result)
        for phrase in ["没有呼吸困难", "如果突然胸痛怎么办", "小时候出现过抽搐", "怎么拨打120？"]:
            self.assertNotEqual(actions.decide(phrase)["status"], "urgent")

    def test_private_mapping_rejects_partial_and_duplicate_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "private.json")
            with patch.dict(os.environ, {"BEDSIDE_RULES": str(path)}):
                self.assertFalse(actions.load_private())
                self.assertEqual(actions.load_prompts(), {})
                rows = [dict(id=f"KE-{i:03d}", pattern=f"演示{i:03d}", code="SLEEP_LOG", engine="rec")
                        for i in range(1, 26)]
                for bad in [rows[:-1], rows[:-1] + rows[:1], rows[:-1] + [dict(rows[-1], pattern=".*")]]:
                    path.write_text(json.dumps(bad), encoding="utf8")
                    with self.assertRaises(ValueError):
                        actions.load_private()
                path.write_text(json.dumps(rows), encoding="utf8")
                with patch.object(actions, "PRIVATE", actions.load_private()):
                    self.assertEqual(actions.decide("演示003")["rule_id"], "KE-003")
                    self.assertEqual(actions.decide("演示003，我呼吸困难")["status"], "urgent")

    async def test_api_only_sends_allowed_openings_and_rejects_extra_text(self):
        complete = self.enterContext(patch.object(actions.model_router, "complete", new_callable=AsyncMock))
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=in_process(app)), base_url="http://test"
        ) as client:
            async def ask(text):
                response = await client.post("/api/action", json={"text": text})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["cache-control"], "no-store")
                return response.json()
            for url in ("/backend/.data/ke-prompts.json", "/bedside/.data/ke-prompts.json",
                        "/backend/.data/ke-rules.json", "/bedside/.data/ke-rules.json",
                        "/bedside/backend/.data/ke-rules.json"):
                self.assertEqual((await client.get(url)).status_code, 404)
            self.assertEqual((await client.get("/")).headers["location"], "/bedside/")
            original = await ask("我总忘喝水")
            self.assertNotIn("pattern", original)
            with patch.dict(os.environ, {"BEDSIDE_POLISH": "1"}):
                await ask("我喘不过气")
                await ask("我今天失眠了")
                complete.assert_not_awaited()
                complete.return_value = SimpleNamespace(text="修改行动，另开处方")
                changed = await ask("我总忘喝水")
                self.assertEqual(changed, original)
                self.assertEqual(complete.await_args.args[1][1]["content"], "\n".join(actions.OPENINGS))
                self.assertNotIn("忘喝水", str(complete.await_args))
                complete.return_value = SimpleNamespace(text=actions.OPENINGS[1])
                self.assertEqual((await ask("我总忘喝水"))["intro"], actions.OPENINGS[1])
                complete.side_effect = TimeoutError
                self.assertEqual(await ask("我总忘喝水"), original)

    async def test_compatibility_route_remembers_limits_and_stops_earlier_work(self):
        request = SimpleNamespace(headers={"X-Profile":"a"*64}, app=SimpleNamespace(state=SimpleNamespace(client=None)))
        with patch.object(intelligence.records, "interrupt") as interrupt:
            alert = await intelligence.extract(intelligence.Input(text="失眠且胸口痛"), request)
            self.assertEqual((alert["status"], alert["cards"]), ("urgent", []))
            interrupt.assert_called_once_with("a"*64)
            family = await intelligence.extract(intelligence.Input(text="我妈刚才突然说话含糊"), request)
            self.assertEqual(family["status"], "urgent")
            interrupt.assert_called_once_with("a"*64)
            history = [dict(user="医生让我限液", reply="请遵医嘱")]
            answer = await intelligence.extract(intelligence.Input(text="我总忘记喝水", history=history), request)
            self.assertEqual((answer["status"], answer["cards"]), ("pause", []))
            regular = await intelligence.extract(intelligence.Input(text="我总忘记喝水"), request)
            self.assertEqual((regular["source"], len(regular["cards"])), ("rules", 1))
            words = await intelligence.words(intelligence.Words(
                event="present", text="我总忘记喝水", code="WATER_CUE"), request)
            self.assertEqual(words["source"], "rule")
