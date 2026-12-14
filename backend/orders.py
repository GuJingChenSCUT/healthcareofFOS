"""Extract verbatim order versions from patient messages, never from model answers."""

import re
from dataclasses import dataclass

ORDER_WORD = re.compile(r"医嘱|出院单|报告|原句|原文|复查|复诊|门诊|处方|用药")
QUOTED = re.compile(r"""[“‘「"『《]([^”’」"』》\n]{1,240})[”’」"』》]""")
CORRECTION = re.compile(
    r"更正(?!过的|的|后|以后)|更正后(?:原文)?[为是：:]|纠正|(?:说|记|写|听|看|输|念|读)错了?"
    r"|改成了?|改为|应该是|实际(?:写的)?是|正确(?:的|写法)?是|不对[，,。]|其实(?:写的)?是"
    r"|不是[^，。；,\n]{1,48}[，,]\s*(?:而?是)"
)
TIME = re.compile(r"(?:[一二三四五六七八九十百零两半\d]+(?:[.点]\d+)?)(?:个)?(?:小时|分钟|星期|周|月|天|日|年|号|次|片|粒|毫克|毫升|mg|ml|克)")
RECALL = re.compile(r"刚才|前面|之前|上次|还?记得|更正以后|写的是几|几(?:周|天|个月)|更正[后过的]|再(?:说|念|读)一遍|按原文|回读")
QUESTION = re.compile(r"能不能|要不要|可不可以|可以.{0,12}吗|改[成为].{0,16}吗|该不该|是否需要|假如|如果|想改成|能改成")
UNCERTAIN = re.compile(r"还是|或是|不确定|记不清|搞不清|看不清|可能是|好像是|[?？]$")
EXPLAIN = re.compile(
    r"[，,。；;]\s*(?:(?:可以|能不能|可不可以|能否|请)?(?:再)?(?:帮我|给我)?(?:解释|读|回读|讲讲|说说)"
    r"|(?:这句话|这|那)?是什么意思|那我什么时候去)[^，,。；;]*[？?。]?$"
)
CHANGE_REQUEST = re.compile(r"(?:可不可以|能否|能不能|可以|想|是否|要不要).{0,8}改[成到为]|改[成到为].{0,20}(?:吗|行不行|可以吗|[?？])$")


def statement(text):
    """An appended request to explain an order does not change its preceding text."""
    return EXPLAIN.sub("", text).strip()


@dataclass(frozen=True)
class Order:
    quote: str = ""
    corrected: bool = False
    ambiguous: bool = False


def _extract(text: str, correcting: bool) -> Order:
    quotes = QUOTED.findall(text)
    if len(quotes) > 1:
        return Order(ambiguous=True)
    if quotes:
        snippet = quotes[0].strip()
    else:
        snippet = re.sub(r"^(?:[，,。：:\s]+|原文|原句|出院单|医嘱|写的|写着|其实|正确的|应为|为|是)+", "", text)
        snippet = re.split(r"[。！？;\n]|[，,]\s*(?:请|帮我|这|我想|能|怎么)", snippet, maxsplit=1)[0].strip()
        if not correcting and not re.search(r"原[文句][是为：:]|写着|写的是|医嘱[：:]|出院单[：:]", text):
            if not re.fullmatch(r"(?:请|建议)?(?:择期|出院后[一二两三四五六七八九十\d]+[天周月])(?:门诊)?复[查诊]", snippet):
                return Order()
    if not quotes and re.search(r"几周|几天|几个月|多[久少]|什么时候|写的什么|怎么写|哪[天句]|是否|吗$|呢$", snippet):
        return Order(ambiguous=correcting)
    if (not snippet or len(snippet) > 240 or UNCERTAIN.search(snippet)
            or (correcting and not (quotes or TIME.search(snippet) or re.search(r"复[诊查]|门诊|停药|随访", snippet)))):
        return Order(ambiguous=True)
    return Order(snippet, correcting)


def resolve_order(question: str, history) -> Order:
    active = Order()
    for message in [*(turn.question for turn in history), question]:
        text = statement(message)
        has_anchor = bool(ORDER_WORD.search(text))
        outside = QUOTED.sub(lambda m: " " * len(m[0]), text)
        corrections = list(CORRECTION.finditer(outside))
        if corrections and (has_anchor or active.quote or active.ambiguous):
            if QUESTION.search(outside) or CHANGE_REQUEST.search(outside):
                continue
            tail = text[corrections[-1].end():].strip()
            if RECALL.search(text) and re.search(r"几周|几天|多久|什么|哪句|哪天|原话", tail) and not QUOTED.search(tail):
                continue
            if UNCERTAIN.search(QUOTED.sub("", tail).rstrip("？?")) or (UNCERTAIN.search(tail) and not QUOTED.search(tail)):
                active = Order(ambiguous=True)
            else:
                active = _extract(tail, True)
        elif RECALL.search(outside) and not QUOTED.search(text) and not TIME.search(text):
            # "请按原文告诉我，刚才写的是几周" is a request, never a new order.
            continue
        elif active.ambiguous and (QUOTED.fullmatch(text) or (has_anchor and TIME.search(text))) and not QUESTION.search(outside):
            active = _extract(text, True)
        elif has_anchor and not QUESTION.search(outside):
            found = _extract(text, False)
            if found.quote or found.ambiguous:
                active = found
    return active


def same_quantities(sentence: str, excerpt: str) -> bool:
    """Never allow a new interval, amount or dose through a patient-source paraphrase."""
    def quantities(value):
        return {item.replace("两", "二") for item in TIME.findall(value.replace(" ", ""))}
    return quantities(sentence) <= quantities(excerpt)
