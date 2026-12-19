import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import httpx

from backend._dev_reference import app
from backend._offline_fixture import in_process


class SleepRecordsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, {"BEDSIDE_SLEEP_DB": str(Path(folder.name) / "trial.sqlite")})
        env.start()
        self.addCleanup(env.stop)
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=in_process(app)), base_url="http://test",
            headers={"X-Bedside-Profile": "a" * 64}))
        self.path = "/api/sleep/records"
        self.url = f"{self.path}/{uuid4()}"
        self.record = dict(confirmed=True, note="我今天失眠了", frequency="这一晚",
                           daytime="白天有点困", action="wake_time", follow_up=True)

    async def test_confirm_retry_follow_up_and_delete(self):
        rejected = await self.client.put(self.url, json=self.record | {"confirmed": False})
        self.assertEqual(rejected.status_code, 422)
        self.assertEqual((await self.client.get(self.path)).json(), [])
        saved = await self.client.put(self.url, json=self.record)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json(), (await self.client.put(self.url, json=self.record)).json())
        conflict = await self.client.put(self.url, json=self.record | {"note": "修改"})
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual((await self.client.get(self.path + "/summary")).json(), {"total": 1, "pending": 1})
        self.assertIsNone((await self.client.get(self.path)).json()[0]["outcome"])
        incomplete = await self.client.put(self.url + "/feedback", json={"outcome": "better"})
        self.assertEqual(incomplete.status_code, 409)
        answers = {"outcome": "same", "action_result": "partly"}
        follow = await self.client.put(self.url + "/feedback", json=answers)
        self.assertEqual(follow.status_code, 200)
        repeat = await self.client.put(self.url + "/feedback", json=answers)
        self.assertEqual(follow.json(), repeat.json())
        self.assertEqual((await self.client.get(self.path + "/summary")).json(), {"total": 1, "pending": 0})
        self.assertEqual((await self.client.delete(self.url)).status_code, 204)
        self.assertEqual((await self.client.get(self.path)).json(), [])

    async def test_profiles_are_isolated_and_observation_only_is_not_scheduled(self):
        await self.client.put(self.url, json=self.record | {"follow_up": False, "action": None})
        self.assertEqual((await self.client.get(self.path + "/summary")).json()["pending"], 0)
        unscheduled = await self.client.put(self.url + "/feedback", json={"outcome": "better"})
        self.assertEqual(unscheduled.status_code, 409)
        other = {"X-Bedside-Profile": "b" * 64}
        self.assertEqual((await self.client.get(self.path, headers=other)).json(), [])
        hidden = await self.client.put(self.url + "/feedback", json={"outcome": "same"}, headers=other)
        self.assertEqual(hidden.status_code, 404)
        await self.client.delete(self.url, headers=other)
        self.assertEqual(len((await self.client.get(self.path)).json()), 1)
