"""Local BM25 ranks only interface help, with no role in KE selection."""
from functools import lru_cache
from rank_bm25 import BM25Okapi

HELP = (
    ("打卡 完成 记录 能量", "只有收到完成回执才记一件，重复确认不会多记。"),
    ("亮格 三件 进度 累计", "每完成三件点亮一格，跨天也保留累计进度。"),
    ("引擎 营养 运动 恢复", "今天的三项数字分别统计营养、运动和恢复。"),
    ("曲线 账本 趋势 总数", "曲线记录完成件数的变化，不表示健康水平。"),
    ("跳过 暂停 放弃", "可以随时跳过，不会扣除已经记录的件数。"),
)


@lru_cache(maxsize=1)
def index():
    return BM25Okapi([list(q.replace(" ", "")) for q, _ in HELP])


def explain(query):
    scores = index().get_scores(list(query))
    best = max(range(len(scores)), key=scores.__getitem__)
    return HELP[best][1] if scores[best] > 0 else ""
