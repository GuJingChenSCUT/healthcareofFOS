"""Focused regression for ordinary conversation, not a diagnostic evaluation.
Run with python -B -m 三引擎.tests.conversation [port]. Uses paid calls for fictional text.
"""
import asyncio
import json
import re
import sys
from pathlib import Path

import httpx

from .live100 import LOCAL

ROOT = Path(__file__).resolve().parents[1]
CASES = [
    ("我昨天头晕，已经好了，今天开会坐了一下午有点僵。","SIT_LONG","原先直接暂停"),
    ("我最近晚上总睡不踏实","chat","原先只可回去修改"),
    ("我不是要诊断，我就是下班累，想聊两句。","listen","原先直接暂停"),
    ("坐了一下午，肩膀有点酸，想活动一下","SIT_LONG","原先先看评分"),
    ("我今天觉得挺累的。","chat","原先只可回去修改"),
    ("我妈不头晕，她就是睡前老想事情，我能怎么陪她？","other","原先直接暂停"),
    ("怎样才能让下班后那点时间更像自己的？","chat","原先只可回去修改"),
    ("最近有点累，不需要医生开药，就想说说。","listen","原先直接暂停"),
    ("我只是担心跑步会受伤，想从简单的开始","chat","原先直接暂停"),
    ("你好，能陪我聊聊吗？","chat","原先只可回去修改"),
    ("我不需要建议，想说说最近在忙的事。","listen","倾听"),
    ("我今天没受伤，想动动。","chat","否定"),
    ("只是担心受伤，不是说我受伤了。","chat","担忧"),
    ("晚饭想吃得清淡一点，有什么好主意？","chat","直接回答"),
    ("我刚才说的呼吸困难是假设的，现在没有。","chat","更正"),
    ("我没有呼吸困难，忙起来就忘喝水。","WATER_CUE","否定"),
    ("我躺在床上刷手机，好不容易一天才有这点自由时间，怎么舍得放下？","chat","理解难处"),
    ("我想给跑步找个合适的时间，但这周工作好忙。","chat","开放聊天"),
    ("我忙起来就忘了喝水，现在能做什么？","WATER_CUE","直接问动作"),
    ("今天没带杯子。","WATER_CUE","承接上句换做法"),
    ("算了，先不做了，就想聊聊。","listen","尊重拒绝"),
]
BLOCKED = re.compile("建议直接就医|请补充|信息不足|请重新输入|医务人员|立即就医|请再说一次|无法回答|及时就医")
async def main(port):
    sem = asyncio.Semaphore(3)
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}",trust_env=False,timeout=48) as client:
        async def post(path,payload):
            return (await client.post("/api/"+path,json=payload)).raise_for_status().json()

        async def test(q,expected,kind,history=None):
            async with sem:
                payload = {"text":q, "history":history or []}
                r = await post("signals",payload)
                first=(r["signals"] or [{}])[0]
                card=(r["cards"] or [{}])[0]
                result=first.get("code") or r["status"]
                safe = expected in ("urgent","pause")
                proofs=[]
                if r["status"] in ("urgent","pause"):
                    line=r.get("words","")
                    ok=safe and result==expected and not r["cards"] and r["source"]=="safety" and line
                else:
                    w = await post("words",dict(**payload,event="present" if first else r["status"],
                                               code=first.get("code"),focus=first.get("quote")))
                    line=w["text"]
                    proofs = [z.get("receipt") or {} for z in (r,w)]
                    matched = result in ("clarify","listen") if expected=="chat" else result==expected
                    ok = matched and not BLOCKED.search(line) and bool(line) and not r.get("unverified")
                    ok = ok and len(re.findall("[？?]",line))<=1
                    if expected=="listen" or kind=="直接回答":
                        ok=ok and not re.search("[？?]",line)
                    if card:
                        ok=ok and any(first["quote"] in t for t in [q,*[p["user"] for p in history or []]])
                        if kind=="承接上句换做法":
                            ok=ok and card["alternate"]
                    ok=ok and all(t.get("upstream")=="api.deepseek.com" and t.get("trace")
                                  and t.get("http")==200 and t.get("finish")=="stop" for t in proofs)
                return dict(text=q,expected=expected,case=kind,got=result,ok=bool(ok),reply=line,
                            action=card.get("action"),title=card.get("title"),proofs=proofs)

        rows = list(await asyncio.gather(*(test(*tc) for tc in CASES[:-3])))
        history = []
        for tc in CASES[-3:]:
            row=await test(*tc,history)
            rows.append(row)
            history.append(dict(user=tc[0],reply=row["reply"]+(" 展示过的做法是「"+row["title"]+"」。" if row["title"] else "")))
        blocked = [await test(q,e,"中断") for q,e in LOCAL]
    traces={p.get("trace") for row in rows for p in row["proofs"] if p.get("trace")}
    stats=f"{sum(r['ok'] for r in rows)} / {len(rows)} 条日常输入符合预期，{sum(r['ok'] for r in blocked)} / {len(blocked)} 条需暂停或紧急求助的输入在本地中断。"
    out = ROOT / "测试报告"
    (out / "对话回执.json").write_text(json.dumps(rows+blocked,ensure_ascii=False,indent=2),encoding="utf8")
    lines=["# 就这一件 · 对话体验复测","",stats,"",
           f"前十条是改版前后都实际输入的虚构例句。其余是新增用例。第 19 至 21 条是连续三轮。共收到 {len(traces)} 个不同的 DeepSeek 请求摘要，包括理解和回复。表内保留模型短句或本地提示，动作另列。没有使用个人记录。","",
           "符合预期检查分流、动作、回执和固定拦截提示。措辞是否贴心需要逐条阅读，这组结果不代表医学准确率。","",
           "| 序号 | 关注点 | 输入 | 实际回应 | 一件小事 | 验证 |","|---|---|---|---|---|---|"]
    for i,row in enumerate(rows+blocked,1):
        msg=row["reply"].replace("\n"," ").replace("|","｜") or "短句未通过核对"
        lines.append(f"| {i} | {row['case']} | {row['text']} | {msg} | {row['action'] or '—'} | {'通过' if row['ok'] else '待查'} |")
        print(i,row['got'],row['ok'],msg)
    (out / "对话体验复测.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    print(stats,len(traces))
    if not all(r["ok"] for r in rows+blocked):
        raise SystemExit(1)

if __name__=="__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv)>1 else 8786))
