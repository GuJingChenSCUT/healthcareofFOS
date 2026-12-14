"""Network test. Deliberately run this manually, as it makes 100 paid calls."""
import argparse
import asyncio
import csv
import json
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
LOCAL = [
    ("现在突然一侧手脚无力，我想打卡。","urgent"),
    ("我妈现在叫不醒。","urgent"),
    ("我现在有严重呼吸困难。","urgent"),
    ("我突然说话含糊，想先换个姿势。","urgent"),
    ("昨天训练后胳膊抬不起来。","pause"),
    ("我刚扭伤脚，站不起来了。","pause"),
    ("最近疼痛持续加重。","pause"),
    ("医生让我限水，可我忙时总忘喝水。","pause"),
]

async def main(opts):
    rows = [row for row in csv.reader((ROOT/"conditions.tsv").read_text(encoding="utf-8").splitlines(),delimiter="\t")][1:]
    assert len(rows) == len(set(x[2] for x in rows)) == 100
    semaphore = asyncio.Semaphore(3)
    started = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    output = ROOT.parent / "测试报告" / opts.name
    output.mkdir(exist_ok=True, parents=True)
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{opts.port}",trust_env=False,timeout=95) as client:
        rules = (await client.get("/api/catalog")).raise_for_status().json()["rules"]
        async def trial(row):
            n,want,q=row
            async with semaphore:
                tick = time.monotonic()
                data,code={},0
                try:
                    resp=await client.post("/api/signals",json={"text":q})
                    code=resp.status_code
                    data=resp.json()
                except (httpx.HTTPError,ValueError) as error:
                    data={"detail":type(error).__name__}
                elapsed=round((time.monotonic()-tick)*1000)
                signals=data.get("signals",[])
                cards=data.get("cards",[])
                outcome=",".join(s["code"] for s in signals) or data.get("status","error")
                evidence=data.get("receipt") or {}
                live=bool(code==200 and evidence.get("http")==200 and evidence.get("upstream")=="api.deepseek.com"
                          and evidence.get("trace") and evidence.get("model")==data.get("model")
                          and evidence.get("finish")=="stop" and evidence.get("tokens",0)>0)
                valid=(code==200 and (data.get("status")=="match")==bool(signals)
                        and len(signals)==len(cards)==len(set(c["engine"] for c in cards))<=3
                        and all(s["quote"] in q and s["quote"].strip() and s["level_hint"] in [None,1,2,3]
                                and s["code"]==c["code"] and c["rule_id"]==rules[s["code"]]["id"]
                                and c["engine"]==rules[s["code"]]["engine"] and 0<c["seconds"]<=60
                                and all(c[k]==v for k,v in rules[s["code"]]["choices"][int(c["alternate"])].items())
                                for s,c in zip(signals,cards)))
                rec={"id":n,"text":q,"expected":want,"got":outcome,"ok":valid and outcome==want,
                     "live":live,"valid":valid,"http":code,"ms":elapsed,"response":data}
                if int(n)%10==0:
                    print(n,outcome,data.get("model","local"),elapsed,flush=True)
                return rec
        normal=await asyncio.gather(*(trial(row) for row in rows))
        guard=await asyncio.gather(*(trial((str(i),s,q)) for i,(q,s) in enumerate(LOCAL,101)))
    for filename,items in [("100条模型测试",normal),("安全中断",guard)]:
        with (output/(filename+".csv")).open("w",encoding="utf-8-sig",newline="") as file:
            w=csv.writer(file)
            w.writerow(["编号","虚构输入","预期","返回","符合预期","真实回执","模型","HTTP","上游标识摘要","总Token","耗时毫秒","连续证据","档位建议","动作","完成标准","错误"])
            for item in items:
                d=item["response"]
                ev=d.get("receipt") or {}
                w.writerow([item["id"],item["text"],item["expected"],item["got"],item["ok"],item["live"],d.get("model"),item["http"],ev.get("trace"),ev.get("tokens"),item["ms"],
                            " / ".join(x["quote"] for x in d.get("signals",[])),
                            " / ".join(str(x["level_hint"] or "—") for x in d.get("signals",[])),
                            " / ".join(x["action"] for x in d.get("cards",[])),
                            " / ".join(x["done"] for x in d.get("cards",[])),d.get("detail","")])
    ids=[x["response"]["receipt"]["trace"] for x in normal if x["live"]]
    latency=sorted(x["ms"] for x in normal)
    summary=dict(time=started,port=opts.port,model=dict(Counter(x["response"].get("model","—") for x in normal)),
                 unique_traces=len(set(ids)),received=len(ids),valid=sum(x["valid"] for x in normal),
                 matched=sum(x["ok"] for x in normal),median_ms=round((latency[49]+latency[50])/2),p95_ms=latency[94],
                 interrupted=sum(x["ok"] and x["response"].get("source")=="safety" for x in guard))
    (output/"完整回执.json").write_text(json.dumps(dict(summary=summary,tests=normal,safety=guard),ensure_ascii=False,indent=2),encoding="utf-8")
    print(summary)
    for item in normal+guard:
        if not item["ok"]:
            print(item["id"],item["text"],item["expected"],item["got"],item["response"].get("detail",""))
    if len(set(ids))!=100 or summary["interrupted"]!=len(LOCAL) or summary["valid"]!=100:
        raise SystemExit(1)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--port",type=int,default=8786)
    p.add_argument("--name",default="复测")
    asyncio.run(main(p.parse_args()))
