"""The CSV is the sole source of eligible actions and their completion criteria."""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENGINES = {"营养": "nut", "运动": "mov", "恢复": "rec"}
# Each benefit describes the habit being practised, never a measured outcome.
EXTRA = {
    "MEAL_VEG": ("11:30", "给蔬菜留一个位置，方便把食物多样性放进点餐选择。", "你先选好了菜名，下次点餐时可以直接搜它。", "下次点餐时，找一份配有蔬菜的餐。"),
    "SNACK_CHOICE": ("14:30", "想吃甜的那一刻，多了一个自己愿意选的加餐。", "先想好一个备选，下午就少做一次临时决定。", "下午加餐前，想好一个自己喜欢的备选。"),
    "WATER_CUE": ("10:00", "把水杯放进视线，给忙碌中的自己留下喝水的提示。", "便签替你留了个提示，忙时也有机会想起水杯。", "开始忙之前，把水杯放到抬眼能看见的地方。"),
    "SIT_LONG": ("15:00", "你打断了持续保持同一坐姿的状态。日常多留一点活动机会，有助于减少久坐。", "选好能活动的时机，为久坐之间留个空档。", "如果走动方便，到门外轻松走 30 秒。"),
    "MOVE_START": ("18:00", "你找到了下班后能开始活动的一小步，方便慢慢养成活动习惯。", "给下班后的活动留了一个可行的时间。", "坐稳后，双脚在舒适范围内轻踏地面 10 秒。"),
    "MOVE_ROUTINE": ("17:30", "让运动鞋成为一个看得见的提示，下次出门活动少一步准备。", "你给下一次活动留了时间提示。", "把运动鞋摆在出门能看见又不挡路的位置。"),
    "BED_PHONE": ("21:30", "给刷屏留了一个停止的信号，有助于为睡前收尾腾出时间。", "选定停下的时间，给睡前留一点自己的空间。", "在自己选好的收屏时刻，把手机放回固定位置。"),
    "MIND_BUSY": ("21:30", "把惦记的事放到明天的清单里，给睡前留个停顿。", "说出一句收尾的话，给惦记的事留了个暂停点。", "写下明天再处理的一件事。"),
    "POST_TRAIN": ("18:30", "你给这次训练留了休息间隔，也给自己留出观察感受的时间。", "你给本次活动画了句号。", "训练日结束时，给自己留出休息间隔。"),
    "SLEEP_SHORT": ("21:00", "提前选好收尾时间，有助于把规律作息落实到日程里。", "你选好了开始收尾的时刻，给今晚的休息留出了时间。", "在日程里标出今晚开始收尾的时间。"),
}

def load_rules():
    rules = {}
    with (ROOT / "三引擎动作规则表.csv").open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            code = row["标准信号"]
            clock, benefit, alternative, plan = EXTRA[code]
            choices = []
            for prefix, info in [("", benefit), ("替代", alternative)]:
                seconds = int(row[prefix + ("秒数" if prefix else "预计秒数")])
                if not 0 < seconds <= 60 or code in rules:
                    raise ValueError(code)
                choices.append(dict(title=row["替代事项" if prefix else "打卡事项"],
                                    action=row[prefix + "动作"], done=row[prefix + "完成条件"],
                                    seconds=seconds, benefit=info))
            rules[code] = dict(id=row["规则编号"], code=code, engine=ENGINES[row["引擎"]],
                               situation=row["情境"], direction=row["改善方向"],
                               goal=row["本次小目标"], choices=choices, time=clock, plan=plan)
    if set(EXTRA) != set(rules):
        raise ValueError("规则与反馈内容不一致")
    return rules

RULES = load_rules()

# A follow-on action can differ from the introductory card. Keep the two
# contracts separate so that a walk cannot count as a seated adjustment.
FOLLOW = {
    "SIT_LONG": ("走一小段", 30, "在舒适范围内走 30 秒就好，觉得不适随时停。", "你给久坐留了一个活动间隙。"),
    "BED_PHONE": ("放下手机", 10, "把手机放回固定位置一次就完成。", "你给刷屏划了一个结束点。"),
    "SNACK_CHOICE": ("想好一种加餐", 10, "想好一种适合自己的加餐就完成。", "你给下午的加餐留了一个选择。"),
}
for _code, (_title, _seconds, _done, _benefit) in FOLLOW.items():
    RULES[_code]["follow"] = dict(title=_title,seconds=_seconds,action=RULES[_code]["plan"],
                                   done=_done,benefit=_benefit)

def action_for(it):
    rule = RULES[it["code"]]
    if it.get("planned") and not it["alt"] and "follow" in rule:
        return rule["follow"]
    return rule["choices"][int(it["alt"])]

def alternative(code, text):
    if code == "MEAL_VEG":
        return bool(re.search("吃完了|已经吃|下好单|下单了|已经下单|点完|不能点|没法点|现在不点", text))
    if code == "WATER_CUE":
        return bool(re.search("没(?:有|带|拿|有带)?(?:自己的)?水?杯|水?杯.{0,5}(?:不在|落在|忘在|找不到|没带)", text))
    if code == "BED_PHONE":
        return bool(re.search("不能设|不想设|不方便设|没带手机", text))
    if code == "MOVE_ROUTINE" and re.search("没.{0,4}运动鞋", text):
        return True
    if code in {"MIND_BUSY", "SNACK_CHOICE", "SLEEP_SHORT"} and re.search("不方便写|没法写|不想写|没带笔|没有纸|没法记", text):
        return True
    return RULES[code]["engine"] == "mov" and bool(re.search("轮椅|腿脚不便|不能动|行动不便|膝盖不舒服|不方便动|不能活动|不方便换|无法挪|不方便挪|不能换|腿疼|腿痛", text))

def level(quote, hint):
    exact = re.search(r"(?<![\d零一二两三四五六七八九十])([一二两三123])\s*分(?!钟)", quote)
    if exact:
        return {"一": 1, "二": 2, "两": 2, "三": 3}.get(exact[1]) or int(exact[1])
    patterns = {1: "还差挺远|很远|特别难|总是|总忘|非常难|几乎没|根本没|完全做不到|总忍不住",
                2: "有点|有一点|有些|偶尔|差一点|稍微|轻微",
                3: "基本满意|已经接近|很满意|基本达到"}
    return hint if hint and re.search(patterns[hint], quote) else None
