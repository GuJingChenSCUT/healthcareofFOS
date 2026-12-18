import unittest

from backend.policy import select


class PolicyTests(unittest.TestCase):
    def test_channels_preserve_restriction(self):
        for first in ["医生说禁止活动，我想运动", "喝水就咳，忘记喝水", "给我开药", "医嘱禁止负重"]:
            assert select(first, "总忘了喝水")["status"] == "pause"
            assert select(first, "突然胸痛")["status"] == "urgent"

    def test_normal_and_uncertain(self):
        assert select("我总忘记喝水")["status"] == "card"
        for phrase in ["我不想运动", "我妈失眠了", "我没有忘记喝水", "假如我想运动", "说不清"]:
            assert select(phrase)["status"] in {"clarify", "refused"}
