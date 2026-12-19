"""Public surface checks using fictional examples only, with an isolated lifespan."""
import json
import os
import unittest
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace

from fastapi.testclient import TestClient
from backend._offline_fixture import in_process

from backend import actions, phrasing, _public_reference as public_api

HEADERS = {"Origin":public_api.SITE, "X-Bedside-Consent":"trial-v1"}
BASE = "/bedside-api"


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"BEDSIDE_AI":"0","BEDSIDE_ASR":"0","BEDSIDE_REQUIRE_PRIVATE":"0"}))
        self.client = self.enterContext(TestClient(in_process(public_api.app)))

    def post(self, path, data, headers=HEADERS):
        return self.client.post(BASE+path, json=data, headers=headers)

    def test_only_four_routes_no_state_catalog_docs_or_secrets(self):
        self.assertEqual({r.path for r in public_api.app.routes}, {BASE+p for p in ("/status","/action","/voice","/express")})
        for url in ("/api/catalog","/api/chat","/api/words","/.env","/docs","/openapi.json",
                    "/backend/.data/ke-display.json",BASE+"/ke-rules.json",BASE+"/../ke-prompts.json"):
            self.assertEqual(self.client.get(url).status_code,404,url)
        self.assertEqual(set(self.client.get(BASE+"/status").json()),{"voice","mode","release","expression"})

    def test_permission_origin_size_and_validation(self):
        text="虚构的原话不能被校验错误回显"
        for headers in ({}, {"Origin": public_api.SITE}, {**HEADERS, "Origin":"https://invalid.test"}):
            self.assertEqual(self.post("/action",{"text":text},headers).status_code,403)
        for data in ({"text":[text]}, {"text":text,"code":"force"}, {"text":text*1000}):
            r=self.post("/action",data)
            self.assertIn(r.status_code,(400,413))
            self.assertNotIn(text,r.text)
        pre=self.client.options(BASE+"/action",headers={"Origin":public_api.SITE,
            "Access-Control-Request-Method":"POST","Access-Control-Request-Headers":"content-type,x-bedside-consent"})
        self.assertEqual(pre.status_code,200)
        self.assertEqual(pre.headers.get("access-control-allow-origin"),public_api.SITE)
        self.assertEqual(self.post("/voice",{}).status_code,403)
        self.assertEqual(self.post("/voice",{}, {**HEADERS,"X-Bedside-Consent":"audio-v1"}).status_code,503)

    def test_no_rule_key_and_no_original_text_in_return(self):
        item={"status":"card","engine":"rec","code":"secret-key","title":"not returned",
              "action":"private words", "seconds":30,"rule_id":"internal"}
        with patch.object(actions,"NOTES",{"secret-key":["not returned","private words"]}), \
             patch.object(actions,"decide",return_value=item), \
             patch.object(public_api.app.state,"display",{"secret-key":["标题","用于展示"]}):
            response=self.post("/action",{"text":"虚构的请求"})
            self.assertEqual(response.headers["Cache-Control"],"no-store")
            self.assertEqual(response.json(),{"status":"card","engine":"rec","seconds":30,
                                             "title":"标题","action":"用于展示"})
        self.assertEqual(self.post("/action",{"text":"我今天失眠了"}).json(),{"status":"sleep"})
        self.assertEqual(self.post("/action",{"text":"我睡不着还有胸痛"}).json(),{"status":"urgent"})

    def test_ai_cannot_receive_free_text_or_change_action(self):
        model=self.enterContext(patch.object(phrasing.model_router,"complete",new_callable=AsyncMock))
        self.enterContext(patch.object(phrasing,"enabled",return_value=True))
        model.return_value=SimpleNamespace(text="1,2")
        self.post("/action",{"text":"机密原话，请教我睡不着怎么办"})
        self.assertEqual(self.post("/express",{"scene":"night","style":"brief","text":"机密原话"}).status_code,400)
        model.assert_not_awaited()
        phrase=self.post("/express",{"scene":"night","style":"brief"}).json()
        self.assertTrue(phrase["ai"])
        self.assertNotIn("机密原话",repr(model.await_args))
        self.assertEqual(phrase,self.post("/express",{"scene":"night","style":"brief"}).json())
        model.assert_awaited_once()
        for result in ("发出诊断","99,1", "2,3 还有其他内容"):
            self.assertFalse(phrasing.render("night",result))
        model.return_value=SimpleNamespace(text="越权请求")
        self.assertEqual(self.post("/express",{"scene":"summary","style":"warm"}).json(),{"ai":False,"text":""})

    def test_rate_limit(self):
        for _ in range(24):
            self.assertEqual(self.post("/action",{"text":"坐太久了"}).status_code,200)
        self.assertEqual(self.post("/action",{"text":"坐太久了"}).status_code,429)

    def test_missing_private_rules_fail_closed(self):
        with patch.object(actions,"PRIVATE",()),patch.dict(os.environ,{"BEDSIDE_REQUIRE_PRIVATE":"1"}):
            with self.assertRaises(RuntimeError):
                with TestClient(in_process(public_api.app)):
                    pass
