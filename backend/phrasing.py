"""Constrained conversational language only. The provider never sees the utterance or a rule."""
import asyncio
from contextvars import ContextVar

result_kind = ContextVar("expression_result",default="disabled")
import os
import re
from time import monotonic

from . import model_router

# Each output must express both required parts of a reviewed question or lead-in.
# The caller chooses the intent. The model may only compose wording within it.
FRAMES = {
    "summary": (
        ("我想问问最近的睡眠。", "我想和您聊聊这段时间的睡眠。", "我想请您看看我的睡眠情况。"),
        ("主要困扰是「{pattern}」，出现频率是「{frequency}」，白天的感受是「{impact}」。",
         "出现的频率是「{frequency}」，最困扰我的是「{pattern}」，白天的情况是「{impact}」。")),
    "night": (
        ("是只有这一晚没睡好", "是偶尔一晚没睡好", "这次是头一晚没睡好", "只是这一晚没睡好"),
        ("还是最近经常这样？", "还是这段时间反复出现？", "还是最近好几晚都这样？")),
    "impact": (
        ("白天会觉得困吗？", "白天精神怎么样？", "白天容易犯困吗？"),
        ("会影响平常做事吗？", "有没有影响日常活动？", "平常的事做起来有影响吗？")),
    "repeat": (
        ("这几晚睡得不踏实", "最近反复睡不好", "这段时间没睡好"),
        ("，白天做事受影响吗？", "，会影响白天的精神或日常活动吗？", "，白天有困到影响平常做事吗？")),
    "order": (
        ("刚才的医嘱可以接着看。", "医嘱我们可以接着聊。"),
        ("您想先聊自己的睡眠吗？", "要先说说这次睡眠的事吗？")),
    "nut": (("聊到饮食习惯", "说到平时的饮食", "关于吃喝这件事"),
            ("，可以先看看哪一步方便做。", "，先看看今天做这一件合不合适。", "，这件小事可以由您自己选。")),
    "rec": (("说到休息", "关于今天的状态", "聊到作息"),
            ("，看看现在方便做这件小事吗？", "，先试着留意一个细节。", "，先从一个小细节说起吧。")),
    "mov": (("关于日常活动", "说到平时的活动"),
            ("，先看看这一步适不适合现在的您。", "，先看一件自己方便做的小事。", "，请按自己的情况选择或跳过。")),
    "clarify": (("我还没弄清您最在意的事。", "能再说具体一点吗？"),
                ("想先聊饮食、活动还是睡眠？", "您想从吃饭、活动还是休息聊起？")),
}

def enabled():
    return os.getenv("BEDSIDE_AI") == "1" and bool(os.getenv("DEEPSEEK_API_KEY") or (
        os.getenv("PRIMARY_BASE_URL") and os.getenv("PRIMARY_MODEL")))


def render(key, choice):
    parts = re.fullmatch(r"([1-9])\s*[,，]\s*([1-9])", choice.strip())
    if not parts:
        return ""
    a, b = [int(i)-1 for i in parts.groups()]
    lead, end = FRAMES[key]
    if a >= len(lead) or b >= len(end):
        return ""
    return lead[a] + ("，" if key == "night" else "") + end[b]


class Expression:
    """Short-lived cache by non-personal template, no transcript, prompt or user id."""
    def __init__(self):
        self.cached = {}
        self.busy = set()
        self.window = 0
        self.calls = 0

    async def compose(self, client, key, style):
        result_kind.set("disabled")
        if not enabled() or key not in FRAMES or style not in ("brief","warm"):
            return ""
        token = key, style
        now = monotonic()
        until, prior = self.cached.get(token, (0, ""))
        if now < until:
            result_kind.set("positive_cache" if prior else "negative_cache")
            return prior
        if now >= self.window:
            self.window, self.calls = now + 3600, 0
        if token in self.busy or len(self.busy) >= 3 or self.calls >= 48:
            result_kind.set("capacity")
            return ""
        self.calls += 1
        self.busy.add(token)
        def lines(values):
            return "\n".join(f"{i+1}. {s}" for i, s in enumerate(values))
        prompt = ("从上下两组各选一句，组成自然、没有重复、容易听懂的中文。"
                  + ("优先简短直接的问法。" if style == "brief" else "语气要温和，适合长辈。")
                  + "只输出两个序号，用英文逗号隔开。第一组\n" + lines(FRAMES[key][0])
                  + "\n第二组\n" + lines(FRAMES[key][1]))
        phrase = ""
        try:
            result = await asyncio.wait_for(model_router.complete(
                client, [{"role":"user", "content":prompt}], max_tokens=24, temperature=0.35), 6)
            phrase = render(key, result.text)
            result_kind.set("upstream" if phrase else "invalid_choice")
        except TimeoutError:
            result_kind.set("timeout")
        except model_router.ModelError as exc:
            result_kind.set("upstream_"+exc.code)
        finally:
            self.busy.discard(token)
        self.cached[token] = (monotonic() + (1800 if phrase else 45), phrase)
        return phrase
