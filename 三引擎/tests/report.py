"""Assemble a portable local review from recorded upstream data, no API calls."""
import json
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def read(name, filename="完整回执.json"):
    return json.loads((ROOT/"测试报告"/name/filename).read_text(encoding="utf-8"))
old=read("首测")
new=read("复测")
words=read("复测","实际表达.json")
assert len(old["tests"])==len(new["tests"])==len(words)==100
for a,b,c in zip(old["tests"],new["tests"],words):
    assert a["id"]==b["id"]==c["id"] and a["text"]==b["text"] and a["expected"]==b["expected"]
rules=runpy.run_path(str(ROOT/"rules.py"))["RULES"]
data=json.dumps({"old":old,"new":new,"words":words,"prior":read("复测","首次表达.json"),
                 "rules":rules},ensure_ascii=False).replace("<",r"\u003c")
template=(ROOT/"tests/review-template.html").read_text(encoding="utf-8")
(ROOT/"web/review.html").write_text(template.replace("__REPORT__",data),encoding="utf-8")
