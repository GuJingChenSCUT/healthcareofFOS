# 床边顾问 FastAPI 服务

FastAPI 同时提供患者 H5 和模型接口。在这台电脑上打开首页，点 **开始连续说话**，停顿后自动发送，答复朗读结束后继续收音。也可以打字或粘贴医嘱。医学解释可逐句展开依据，患者原话在本次对话内核对。[本机咨询室](http://127.0.0.1:8770/)

## 本机启动

使用 Python 3.11 或以上版本，在仓库根目录执行。首次启动先把服务端模型密钥填写到本机 `.env`，已配置的环境可直接启动。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
```

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --env-file .env --host 127.0.0.1 --port 8770 --no-access-log
```

使用部署环境变量时可以省去 `--env-file .env`。GitHub Pages 提供静态示例。在运行 FastAPI 的电脑上可从示例页打开本机实时咨询，其他设备需要能访问的 HTTPS 后端和支持语音识别的浏览器。麦克风权限由浏览器管理。

| 服务端变量 | 用途 |
| --- | --- |
| `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL` | DeepSeek 官方接口密钥与模型名。本次联调模型为 `deepseek-flash`。 |
| `PRIMARY_BASE_URL`、`PRIMARY_MODEL`、`PRIMARY_API_KEY` | 可选的兼容 Chat Completions 主模型。连接故障、超时、限流或上游服务错误时可以转到 DeepSeek。 |
| `MODEL_TRACKING_ID` | 项目内部留档，不随模型请求发送。 |

## 一轮咨询怎样回答

浏览器把本次问题和最近六轮已完成的问答交给同源的 `POST /api/chat`。每个问题最多 1600 字。服务端无会话数据库，问题正文不写应用日志。配置的模型服务会收到这次请求的文本。使用浏览器语音时，语音识别还可能经过浏览器厂商的服务。

```json
{
  "question": "那周末也需要按平时的时间起床吗？",
  "history": [
    {"question": "最近起床很累，想聊聊睡眠。", "answer": "您周末的作息和平时一样吗？"}
  ]
}
```

- 模型结合上文拟答，为每条医学陈述选择资料编号。服务端从资料表取得机构、原文链接、章节和中文摘要。第二次模型调用核对适用人群、语义和遗漏的安全条件。候选改写缺乏支持时，只有核对为适用的资料原意才可显示；缺少可靠依据时会请患者向诊疗团队确认。
- 返回值包含 `kind`、`claims`、`sources`、`followup` 和实际 `model`。患者自述的引文标为 `patient`，保留原句。引用资料上的复核编号可与内部复核台对照。[患者对话实现](consultation.py) · [公开来源和章节](evidence.py)
- 急症表述和求助键可在页面本地打开急救卡并停止语音。拨号由本人操作。页面一次只处理一个咨询请求，停止后到达的结果不会重新打开麦克风。服务端的 `/api/preview` 保留固定复查示例接口。

## 复现验证

2026 年 12 月 12 日本机通过 FastAPI 实际调用了 DeepSeek 的 `deepseek-flash`。按内部复核台 2026-12-12.r1 的编号核对，25 个独立改写的患者问题全部返回预期主题和可定位的原文出处，跨轮医嘱回读通过。另选的 9 个场景均通过，覆盖短暂卒中表现、立即就医、透析限液、进食呛咳和轮椅活动等情况。这些结果记录交互和引用测试，临床有效性仍待专业评估。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --test tests/bedside-consultation.test.cjs
```

服务启动后可显式运行实模验收。此命令会使用服务端模型额度，按 Q01 至 Q25 逐题检查预期主题、可用出处，再看医嘱追问和额外的风险场景。给定内部复核台时，脚本仅在本机核对编号和公开资料地址，发送给模型的是代码中的独立改写问题。原问答和研究统计保留在内部文件。[验收题和判定条件](../tests/live_corpus.py)

```powershell
.\.venv\Scripts\python.exe tests/live_corpus.py
# 可选，核对本机持有的复核台
.\.venv\Scripts\python.exe tests/live_corpus.py --review-board "三引擎_医学证据复核台.html"
```

装有 Node.js、Playwright 和 Chromium 的环境还可运行 `node tests/live-browser.cjs`。用 `BEDSIDE_BROWSER_PATH` 可指定已安装的 Edge 或 Chrome。这个测试使用模拟的麦克风与朗读事件和真实模型请求，验证单击后能连问两轮、点开依据、打断和重试。实际设备的麦克风拾音与普通话识别效果需要在对应设备上验证。
