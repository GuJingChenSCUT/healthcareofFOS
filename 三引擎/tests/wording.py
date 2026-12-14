"""Collect the short conversational copy shown alongside the deterministic action."""
import asyncio
import csv
import json
import time
from pathlib import Path
import httpx

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"测试报告"/"复测"
notices={
    "listen":"我听着。今天可以只说说，不用安排任务。",
    "clarify":"你最想先让一天里的哪个时刻轻松一些？",
    "other":"你想帮家人。可以聊聊怎么支持对方，打卡和感受需要由本人确认。",
    "urgent":"请现在联系当地急救服务。在中国内地请拨打 120，请身边的人帮忙。",
    "pause":"这件事先停下来。请及时联系医务人员，确认适合你的处理方式。"
}
async def run():
    raw=json.loads((OUT/"完整回执.json").read_text(encoding="utf-8"))
    sem=asyncio.Semaphore(3)
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8786",trust_env=False,timeout=5) as client:
        async def collect(record):
            data=record["response"]
            cards=data.get("cards",[])
            event="present" if cards else data.get("status")
            fallback="你想先从“"+cards[0]["direction"]+"”开始。" if cards else notices.get(event,"此次没有可核对结果")
            result=dict(id=record["id"],event=event,display=fallback,source="页面预设",model=None,text="")
            if event in ("urgent","pause",None):
                return result
            async with sem:
                start=time.monotonic()
                try:
                    quote=data["signals"][0]["quote"] if cards else None
                    resp=await client.post("/api/words",json={"text":quote if len(cards)>1 else record["text"],"focus":quote,"event":event,"code":cards[0]["code"] if cards else None})
                    result["http"]=resp.status_code
                    reply=resp.raise_for_status().json()
                    result.update(model=reply["model"],text=reply["text"])
                    if reply["text"]:
                        result.update(display=reply["text"],source="DeepSeek" if reply["model"] else "程序确认提示")
                except (httpx.HTTPError,ValueError) as e:
                    result["error"]=type(e).__name__
                result["ms"]=round((time.monotonic()-start)*1000)
                if int(record["id"])%20==0:
                    print(record["id"],result["source"],flush=True)
                return result
        words=await asyncio.gather(*(collect(x) for x in raw["tests"]))
    (OUT/"实际表达.json").write_text(json.dumps(words,ensure_ascii=False,indent=2),encoding="utf-8")
    with (OUT/"逐题内容审阅.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        w.writerow(["编号","虚构原话","展示短句","短句来源","信号顺序","符合预期","首张卡的方向","动作","怎样算完成","预计秒数","人工批注"])
        for x,z in zip(raw["tests"],words):
            c=(x["response"].get("cards") or [{}])[0]
            w.writerow([x["id"],x["text"],z["display"],z["source"],x["got"],x["ok"],c.get("direction"),c.get("action"),c.get("done"),c.get("seconds"),""])
    print("DeepSeek wording",sum(x["source"]=="DeepSeek" for x in words))
if __name__=="__main__":
    asyncio.run(run())
