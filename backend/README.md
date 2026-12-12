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

- [共用求助规则](../docs/prototype/safety-rules.js)由浏览器直接加载，后端只解析其中的 JSON。部署时请保留 `docs/prototype` 目录。修改后重启 FastAPI 并刷新 H5。
- [条件限定资料](safety.py)只在适用条件明确时使用。安全分流、明确更正与原句回读可直接返回，此时 `model` 为 `null`。紧急路径优先，电话接通和消息送达状态未知。
- [医嘱解析](orders.py)仅从患者消息中取原文。确认更正时 `corrected_quote` 返回本轮引用的字句，版本不明时返回空串并暂缓引用。患者手动编辑过的备忘仍由本人选择是否更新。

## 复现验证

[项目逐项结果](../docs/validation.md)记录 2026 年 12 月 12 日本机运行。先执行单元测试。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
node --test tests/bedside-consultation.test.cjs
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
