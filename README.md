# 三引擎·就做这一件｜家庭主动健康伙伴

基于营养、运动、恢复三引擎与 25 条本机私有规则的主动健康行为干预助手。输入一句话或点选例句，拿到一张卡，选一件 1 分钟内能完成的小事。判断交给规则，模型只辅助组织追问、行动引导和就医沟通用语。产品不做医疗诊断。

**[手机、平板直接试用](https://gujingchenscut.github.io/healthcareofFOS/)　·　[纯点选体验](https://gujingchenscut.github.io/healthcareofFOS/?demo=1)　·　[设备接口](docs/bedside.md)　·　[许可范围](NOTICE.md)**

### 湾区版首页

点击「广州 · 珠江」可切换香港维港或澳门东望洋。首页支持打字和三个纯文字例句。右上角可调大字号或开启朗读，进入对话后可使用语音输入。清空对话后回到文字首页。完成行动后会出现醒狮反馈。

页面不提供手动求助按钮。输入内容触发危险情况规则时，页面自动展示安全提示，不会拨号。

### 1.1.0 服务器部署

[管理员程序包](https://raw.githubusercontent.com/GuJingChenSCUT/healthcareofFOS/main/releases/bedside-server-1.1.0.tar.gz) · [校验文件](releases/bedside-server-1.1.0.tar.gz.sha256) · [安装、验收与回退](deploy/trial/README.md) · [上线前复核](docs/trial-review.md)

首页显示「本机示例」时，文字和点选在浏览器内处理，问句及就医表述采用预先生成的措辞。语音识别取决于浏览器支持，可能使用浏览器厂商的服务。拒绝麦克风后可以重新试音、复制试用链接到系统浏览器，或继续点选。

管理员完成独立 HTTPS 部署和验证、更新前端配置后，原链接会出现「开启在线试用」。本人同意后，本轮输入送到专用规则服务。语音单独征得同意。经校验的在线模型组句标记为「AI 辅助表达」，服务不可用时使用清楚标记的本机示例。GitHub Pages 上的记录均保存在当前浏览器，用同一设备和浏览器回访。服务器程序包、前端和仓库都不含 25 条私有配置。

仅限虚构资料试用。求助卡上的 120 是中国内地真实急救号码，演示时请勿拨出。

## 试一遍「昨晚没睡好」

1. 在首页点「昨晚没睡好」，也可以点「看懂医嘱」后输入「医嘱是“出院后两周门诊复查”，对了，我今天失眠了」。后者会先问是否愿意聊自己的睡眠。
2. 回答出现频率和白天影响。如果原话已经包含这些信息，页面会跳过已回答的问题。反复发生或影响白天时，回答会提示就医并提供可打开的资料出处。
3. 在一张恢复卡上标记难入睡、夜醒后难再睡或早醒，约需 10 秒。也可只记录情况或放弃。先核对原话、频率和白天影响，点「确认保存，下次回访」。语音说出确认词仍需要本人点选。
4. 同一浏览器、同一地址重新打开，点「本人继续回访」。反馈与原记录关联，可延后或删除。仅保存的记录不提醒。若原来正在看医嘱，保存或放弃睡眠草稿后回到原话题。
5. 另开一轮试「忙忘了喝水」和「坐得太久了」。营养、运动、恢复一次只给一件小事。「近七天」只统计本人明确完成的行动或已确认的睡眠标记，不给身体状况打分。

## 本机开发版启动

在本仓库根目录使用 Python 3.11 或以上版本。已有虚拟环境时直接运行最后一行。无需模型密钥。

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 18838 --no-access-log
~~~

- `/` 自动进入[本机咨询页](http://127.0.0.1:18838/bedside/)。普通模式支持语音，识别能力取决于设备、权限和模型配置。`?demo=1` 隐藏语音操作，适合现场点选。平板模拟入口在「更多」。
- FastAPI 默认将已确认的睡眠记录放在 `backend/.data/sleep.sqlite3`，可用 `BEDSIDE_SLEEP_DB` 指定独立数据库。当前浏览器保存试用档案凭据。浏览器清除站点数据后会失去访问凭据，请先在界面删除不再需要的服务端记录。普通行动打卡只在本浏览器记录日期和引擎。未接入真实身份核验。
- 运行 `python -m deploy.bedside_demo` 生成 `output/三引擎-点选体验.html`。此单文件使用公开动作和静态睡眠问询，不含私有匹配表。请在同一浏览器从同一路径打开，浏览器需允许本地存储。
- 仅预览静态网页时，可运行 `python -m http.server 8000 --bind 127.0.0.1 --directory docs`。打开[静态入口](http://127.0.0.1:8000/)，由浏览器本地匹配公开示例，睡眠记录存入 IndexedDB。原有[独立版](docs/one-thing/index.html)保留供旧流程回归，两版的打卡数据各自独立。

## 本机开发版的规则、安全和数据边界

| 环节 | 实现与核对位置 |
| --- | --- |
| 优先判断 | [共用规则](docs/prototype/safety-rules.js)和[本地求助](docs/prototype/guard.js)先判断危险表达，再核对限水、活动限制、用药和夜间呼吸异常。已加载的页面可在断网时自动显示安全提示，停止收音、播报和待返回的行动。不会自动拨号。 |
| 行动选择 | [POST /api/action](backend/actions.py)先检查求助、限制与已有条件化指引，再匹配私有规则及[公开动作](三引擎/三引擎动作规则表.csv)。识别不明时只提供中性观察。服务异常时不自动补发身体活动。 |
| 私有配置 | 默认从 `backend/.data/ke-rules.json` 读取，也可用 `BEDSIDE_RULES` 指向库外文件。JSON 数组须有 25 个唯一编号 `KE-001` 至 `KE-025`。各条含 `id`、`engine`（nut / mov / rec）、`pattern` 和 `code`。专用动作文案从同目录的 `ke-prompts.json` 单独读取。展示措辞从同一受限目录单独加载，服务只返回当前一条展示内容。缺少文件时仍有 10 条公开动作和睡眠问询。 |
| 表达 | 行动接口默认关闭模型。配置[服务端模型](backend/README.md)并设 `BEDSIDE_POLISH=1` 后，模型只在预设开场白中选择。该接口不向模型发送用户原话、规则和行动。超时或返回清单以外内容时仍使用规则结果。历史咨询接口 `/api/chat` 与语音转写是独立功能，启用前需核对服务商和数据去向。 |
| 确认和回访 | [睡眠问询](docs/prototype/sleep-conversation.js)管理内存草稿。[记录服务](backend/sleep_records.py)只接受已确认记录。中途求助清除未确认草稿。家属代述、否定和假设句不能直接写成本人记录。 |

### 供专业人员复核的依据

- 睡眠频率、白天影响与就医提示参考[全国爱卫办睡眠健康资料](https://wjw.shanxi.gov.cn/tzgg/sjzcwj/202503/t20250319_9791500.shtml)，记录项目参考 [NHLBI 睡眠日记说明](https://www.nhlbi.nih.gov/health/insomnia/diagnosis)，睡前屏幕与作息参考 [CDC 睡眠资料](https://www.cdc.gov/sleep/about/index.html)。
- 求助边界参考[国家卫生健康委健康素养释义](https://www.nhc.gov.cn/xcs/c100123/202404/c30d31cb877749ce94ce23d2c55ad973/files/1733220375762_77083.pdf#page=48)和[北京卫健委卒中科普](https://wjw.beijing.gov.cn/bmfw_20143/jkzs/jksh/202606/t20260605_4686921.html)。其他情境可核对[头痛提示](https://www.nhs.uk/symptoms/headaches/)、[限液说明](https://www.cuh.nhs.uk/patient-information/restricting-your-fluid-intake/)与[安全用药说明](https://www.guysandstthomas.nhs.uk/health-information/medicines-and-how-to-manage-them)。
- 一分钟是交互目标，页面上的秒数是完成动作的估计。匹配 25 条原句只验证规则编号。产品依赖用户表达，无法持续监测、排除疾病或保证识别所有危险情况。面向患者前需由临床人员逐项审核内容、适用范围及升级条件。

## 开源范围

本次新增的原创演示代码采用 [MIT](LICENSE)，详细范围见 [NOTICE.md](NOTICE.md)。私有规则、测试原文、个人记录、语音模型和第三方资料独立管理。请勿将本机工作目录直接压缩为公开发布包。

关键词　主动健康、行为干预、AI 健康助手、规则优先、开源合规、MIT

## 资料与验证

| 范围 | 入口 |
| --- | --- |
| 产品设计 | [内容架构](docs/content-architecture.md) · [可编辑 Word](docs/content-architecture.docx) · [床边硬件接入评审](docs/hardware-integration.docx) · [家庭助手通用提示词](docs/family-assistant-prompt.txt) |
| 早期床边顾问 | [咨询工作流](https://gujingchenscut.github.io/healthcareofFOS/workflow/) · [PDF](docs/workflow/workflow.pdf) · [可编辑图](docs/workflow/workflow.drawio) · [历史回归记录](docs/validation.md) |
| 就这一件 | [运行提示词](三引擎/prompts/) · [设计评审](三引擎/评审/) · [100 条虚构样例与复测](三引擎/测试报告/说明.md) · [接口与数据库检查](三引擎/测试报告/接口与数据库检查.md) |
| 交付 | [静态版构建与 Linux 试用部署](deploy/README.md) · [床边语音模型安装](backend/README.md#本机中文语音识别) |

以上设计、提示词、验证报告与独立版部署均保留作历史参考。当前主入口与运行行为以本说明和代码为准。

### 无需模型额度的检查

安装 Python 依赖并准备 Node.js 22 或更高版本，在仓库根目录执行。第三条使用一次性数据库回放已保存的虚构样例并输出观察结果，已知问题也会显示在输出中。

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
node --test tests/bedside-consultation.test.cjs tests/bedside-live-chat.test.cjs tests/bedside-voice.test.cjs
.\.venv\Scripts\python.exe -m 三引擎.tests.api_db_review
.\.venv\Scripts\python.exe -m deploy.test_gateway
~~~

### 浏览器端到端测试

已安装 Playwright 和 Edge 时，用另一个本机端口和独立的临时 SQLite 文件执行。第一个终端中启动服务，第二个终端中运行测试。需要其他浏览器时可设 BROWSER_CHANNEL。

~~~powershell
# 第一个终端
$env:BEDSIDE_SLEEP_DB = Join-Path $env:TEMP ("bedside-qa-" + [guid]::NewGuid() + ".sqlite3")
$env:BEDSIDE_POLISH = '0'
.\.venv\Scripts\python.exe -B -m uvicorn backend.app:app --host 127.0.0.1 --port 18837 --no-access-log

# 第二个终端
$env:BEDSIDE_TEST_URL = 'http://127.0.0.1:18837/bedside/'
node tests/bedside-journey.cjs
~~~

静态首页回归测试可在 `docs` 目录的本机静态服务启动后运行。将 `BAY_TEST_URL` 设为本机页面地址（默认 `http://127.0.0.1:8080/`），按需将 `CHROMIUM_PATH` 设为浏览器可执行文件路径，执行 `node tests/bay-smoke.cjs`。

浏览器使用虚构转写，核对语音确认保护、医嘱插话、纠正和放弃、回访、三引擎统计、限水、断网求助及延迟响应。实际收音效果、真实患者场景和外部模型不在该测试范围内。
