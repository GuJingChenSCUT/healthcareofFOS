# 床边顾问 FastAPI 服务

> 当前[整合版启动说明](../README.md)使用 18838 端口。默认进入规则优先的床边顾问，POST /api/action 独立于 /api/chat。以下 8770 端口示例沿用历史配置。若需旧版在线知识问答，另行配置模型并在 /bedside/ 后加 ?model=live。

## 本机启动

使用 Python 3.11 或以上版本，在仓库根目录执行。首次运行时创建环境。如需实时咨询，请在启动服务前编辑本机 `.env`。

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
| `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL` | DeepSeek 官方接口密钥与模型名。默认模型为 `deepseek-flash`。 |
| `PRIMARY_BASE_URL`、`PRIMARY_MODEL`、`PRIMARY_API_KEY` | 可选的兼容 Chat Completions 主模型。连接故障、超时、限流或上游服务错误时可以转到 DeepSeek。 |
| `MODEL_TRACKING_ID` | 项目内部留档，不随模型请求发送。 |

咨询服务可调用 `await backend.model_router.complete(client, messages)`，其中 `client` 是服务端的 `httpx.AsyncClient`，`messages` 是本轮允许发送给两家模型的消息。主模型正常时直接返回其答复。遇到连接故障、超时、HTTP 429 或 5xx 时，每轮最多向 DeepSeek 切换一次。主模型完全留空时，服务直接调用已配置的后备模型，在结果中标为 `primary_unconfigured`。配置、鉴权、拒答等错误会返回给调用方。

## 一轮咨询怎样回答

浏览器把本次问题和最近六轮已完成的问答交给同源的 `POST /api/chat`。每个问题最多 1600 字。普通问答不存入睡眠数据库，问题正文不写应用日志。配置的模型服务会收到这次请求的文本。使用浏览器语音时，语音识别还可能经过浏览器厂商的服务。

```json
{
  "question": "那周末也需要按平时的时间起床吗？",
  "history": [
    {"question": "最近起床很累，想聊聊睡眠。", "answer": "您周末的作息和平时一样吗？"}
  ]
}
```

- 模型结合上文拟答，为每条医学陈述选择资料编号。服务端从资料表取得机构、原文链接、章节和中文摘要。第二次模型调用核对适用人群、语义和遗漏的安全条件。候选改写缺乏支持时，只有核对为适用的资料原意才可显示。缺少可靠依据时会请患者向诊疗团队确认。
- 返回值包含 `kind`、`claims`、`sources`、`followup` 和实际 `model`。患者自述的引文标为 `patient`，保留原句。引用资料上的复核编号可与内部复核台对照。[患者对话实现](consultation.py) · [公开来源和章节](evidence.py)
- 急症表述和宿主设备求助信号会在页面本地触发安全提示并停止语音。页面不提供手动求助按钮，也不拨号。页面一次只处理一个咨询请求，停止后到达的结果不会重新打开麦克风。服务端的 `/api/preview` 保留固定复查示例接口。

- [共用求助规则](../docs/prototype/safety-rules.js)由浏览器直接加载，后端只解析其中的 JSON。部署时请保留 `docs/prototype` 目录。修改后重启 FastAPI 并刷新 H5。
- [条件限定资料](safety.py)只在适用条件明确时使用。安全分流、明确更正与原句回读可直接返回，此时 `model` 为 `null`。紧急路径优先，电话接通和消息送达状态未知。
- [医嘱解析](orders.py)仅从患者消息中取原文。确认更正时 `corrected_quote` 返回本轮引用的字句，版本不明时返回空串并暂缓引用。患者手动编辑过的备忘仍由本人选择是否更新。

- 自由交流与就医备忘会另行核验，只有核验通过的模型备忘才放入 `memo` 字段。停止回答会中断页面等待，未完成的轮次不进入后续历史。

## 本机中文语音识别

安装 requirements.txt 后，在项目根目录运行一次 `.\.venv\Scripts\python.exe -m backend.setup_voice`。脚本从 [sherpa-onnx 官方发布页](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models) 下载 Paraformer 中文小模型，校验压缩包的 SHA-256，再把量化模型和词表放在 backend/.data 下。也可将已下载的 sherpa-onnx-paraformer-zh-small-2024-03-09.tar.bz2 路径作为命令的最后一个参数。

启动本机服务后，刷新页面，按钮下方应显示“本机中文识别”或“系统录音”。检查麦克风仅在浏览器中测量音量，试音不会上传。正式提问时，页面向同源 `POST /api/voice/transcribe` 提交一段二进制录音，类型为 `application/octet-stream`，每次最多 30 秒、8 MB。服务在内存解码并识别，只返回 `{"text":"我今天失眠了"}` 这类转写结果，不保存音频文件。静音、无效音频或识别失败时不会发起问询。未安装模型时，页面尝试使用浏览器语音识别，可能使用浏览器厂商服务。

本机浏览器用 127.0.0.1 打开，平板需用受信任的 HTTPS 页面才能在网页内直接使用麦克风。局域网 HTTP 试用页用系统录音或音频文件，依设备支持情况而定。HTTP 传输未加密，仅在可信网络用虚构内容试用。实时咨询开启时，识别后的提问文字和最近 6 轮问答会发给配置的咨询模型。

## 睡眠记录与回访

本人确认后才写入睡眠记录。记录与回访默认保存到 `backend/.data/sleep.sqlite3`，可用环境变量 `BEDSIDE_SLEEP_DB` 指定路径。页面通过 `X-Bedside-Profile` 发送当前浏览器的随机凭据。保存记录和反馈时沿用同一编号。点「记录这次睡眠」后，结构化问询、保存和回访与自由问答分开处理。

| 接口 | 用途 |
| --- | --- |
| GET /api/sleep/records/summary | 首页计数 |
| GET /api/sleep/records | 本人打开记录后读取 |
| PUT /api/sleep/records/{id} | 确认保存 |
| PUT /api/sleep/records/{id}/feedback | 保存回访 |
| DELETE /api/sleep/records/{id} | 删除记录及回访 |

## 复现验证

[项目逐项结果](../docs/validation.md)记录 2026 年 12 月 12 日本机运行。先执行单元测试。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
node --test tests/bedside-consultation.test.cjs tests/bedside-live-chat.test.cjs tests/bedside-voice.test.cjs
```

启动本机服务后运行以下检查。涉及模型调用的检查会使用当前配置的额度。无内部文件时可先运行独立改写的公开测试 `tests/live_corpus.py`。

```powershell
$env:REVIEW_BOARD = Join-Path $HOME "Downloads/三引擎_医学证据复核台.html"
.\.venv\Scripts\python.exe tests/review_board.py --review-board $env:REVIEW_BOARD
.\.venv\Scripts\python.exe tests/live_corpus.py --review-board $env:REVIEW_BOARD
node tests/live-browser.cjs
```

- [复核台原题](../tests/review_board.py)从本机文件提取数据，不执行 HTML 脚本。逐条把场景或原题送入本机 `/api/chat`。普通问答经由配置的模型服务处理。参考答案、复核意见和整份文件不随请求发出。
- [独立改写题](../tests/live_corpus.py)检查另外 25 个表述、9 个风险变体和跨轮回读。此脚本用复核台核对编号和公开资料地址。
- [浏览器检查](../tests/live-browser.cjs)需要 Playwright 和 Chromium，可用 `BEDSIDE_BROWSER_PATH` 指定 Edge 或 Chrome。提供 `REVIEW_BOARD` 时，还会断网检查全部 34 个场景的求助分流。语音事件由测试模拟，不拨出电话。
