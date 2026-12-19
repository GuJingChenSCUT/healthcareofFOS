# 床边顾问 · 四屏版交付

**[服务器接入、部署与回退手册](deploy/review/README.md)　·　[环境变量示例](.env.example)　·　[程序包校验值](deploy/review/isolated-review.zip.sha256)　·　[使用边界](BC-BOUNDARY.md)**

交付分支为 `codex/bedside-deploy-20261219`。程序基于 [cad29cfc](https://github.com/GuJingChenSCUT/healthcareofFOS/commit/cad29cfc1059914f7c23bc6645da7b4a0120e8be)，包括六题自评、核对输入、单张行动卡、完成回执和可选复测。自评与打卡分开计算。

服务器从本分支拉取后可在独立目录执行隔离验收。已附带编译后的前端，无需在服务器安装 Node.js、Edge、语音模型或填写 API key。使用公开虚构样例，数据库只在本轮检查期间存在。

| 需要做的事 | 对应文件 |
| --- | --- |
| 初次拉取、检查、更新、回退 | [运维手册](deploy/review/README.md) |
| 运行公开样例、检测本机端口 | [验收入口](deploy/review/verify.py) 与 [运行依赖](deploy/review/requirements.txt) |
| 修改四屏与评分逻辑 | [前端](client/src/) · [服务入口](backend/integration.py) · [自评](backend/ratings.py) · [回执关联](backend/checkin.py) |
| 核对来源与测试 | [制品清单](deploy/qa_bundle.py) · [测试](tests/) · [只读 CI](.github/workflows/bc-qa.yml) |
| 查看开源范围 | [许可](LICENSE) · [说明](NOTICE.md) · [前端第三方声明](client/THIRD_PARTY.txt) |

## 当前使用范围

**生产 NO-GO。** 本分支验证床边健康行为助手的单次自愿行动、独立求助与服务端记账。限定营养、运动、恢复三个方向。请先阅读 [产品与事务边界](BC-BOUNDARY.md)。

## 可达入口

面向旧客户端的开发、公开试用、三引擎和网关默认入口只返回求助页或 410。历史处理器已分离至带 reference 后缀的模块，仅供原有测试比对，禁止部署。其他线上站点、原有发布包、离线文件、长期开启的旧标签不会自动变化。

隔离应用位于 `backend.integration.build`。需要受控宿主提供身份。测试程序使用临时设备凭据和临时数据库，未提供网络发证端点。自带测试模式没有真实收音、供应商付费调用、正式身份、临床签核和生产写入权限。关闭页面或离席后请重启模拟会话。不能凭本分支移除生产阻断。

## 五层与四屏

1. H5 用 Vue 3、Vite 与 Vant。说一句 → 先听懂 → 一张卡 → 打卡完成。例句只填入，核对时可更改。确认前不请求普通决策。触发求助和限制时立即中断。
2. 接入层使用同源 Nginx。隔离模板只监听本机，关闭缓冲与缓存。运行 python -B tests/bc_edge.py <nginx 可执行文件> output/edge 可从浏览器验证同源代理、断开上游、求助和记分。没有发布云站。
3. FastAPI 校验会话与轮次，按优先级执行规则，核对卡片结构。只有服务端签发的有效授权可以完成。GET /ledger 返回有限 SSE 快照，按 UTC+8 展示今日三引擎及最近 14 笔累计件数。
4. 能力层由受控 KE 规则、本地 rank_bm25 与可选表达适配器构成。检索只解释页面功能。模型只在规则和授权完成后选一句文案，迟到时再核权。此版本不连接付费服务。明确请求通用小事才可收到通用卡。含义不清先澄清，风险优先。
5. SQLite 隔离账本按机构、主体、设备校验。正式模式只索引已校验的 25 条规则编号、引擎、版本及动作摘要，规则内容留在授权宿主。普通体验使用标明来源的示例，未收集真实个人信息。

## 回归与预览

使用独立的干净副本，安装 Python 3.12 或 3.13 及 requirements.txt、pytest 9.2.0、Node.js 22 以上、playwright-core 1.62.1 与 Edge。也可将 S01_CHANNEL 设为 chrome。不要向测试进程注入真实业务环境或模型密钥。

~~~text
npm --prefix client ci --include=dev --ignore-scripts --no-audit --no-fund
npm --prefix client run build
python -B -m deploy.offline
python -B -m deploy.bedside_demo
python -B -m pytest tests -q -p no:cacheprovider
node --test tests/bedside-*.test.cjs tests/bc-*.test.cjs
node tests/s01-help.cjs output/help
python -B tests/bc_journey.py output/journey
python -B tests/bc_capacity.py output/load
python -B -m deploy.qa_bundle
python -B tests/bc_preview.py --check
~~~

运行 `python -B tests/bc_edge.py <nginx可执行文件> output/preview --preview` 可打开五层临时模拟窗口。`tests/bc_preview.py` 供直连诊断。仅使用虚构示例。真实拨号在预览宿主中已阻止，关闭窗口后服务停止。

[分支检查](.github/workflows/bc-qa.yml) 在推送时核对原始提交及停发版本祖先、主分支、构建摘要、拒写策略和浏览器旅程。检查无发布权限。生产安装脚本在本分支明确退出。压力测试与受控语料仅在本地使用。发布前仍需独立质量、产品、临床、隐私、数据和平台复核。

<details>
<summary>历史停发版本与旧产品对照说明</summary>

# 床边顾问 · S01 隔离验证

**仅提供求助指引，生产准入为 NO-GO。** 此分支用于验证暂停派卡的效果。主分支、现有对外站点、独立服务器及旧副本不会随此分支更新。请勿在此页面输入真实信息或试拨急救电话。

- [主页面](docs/index.html)和[旧版入口](docs/one-thing/index.html)提供手动拨号入口、床边呼叫铃提示与大字求助语。页面不会代为通知他人。
- 演示、睡眠等参数不再开启对话。设备求助键只聚焦指引，其他输入均被拒绝。旧标签页、历史安装包和已下载文件可能保留旧功能。
- 无需启动服务。用浏览器打开本地的 `docs/index.html` 即可预览。离线首次访问远端网址仍需网络。
- 本次未修改规则、语音识别、模型、后端 API、正式身份或数据库。隔离检查通过不代表这些能力已经通过生产验收。

## 复测

在仓库根目录运行。浏览器测试需要 Node.js、可解析的 `playwright-core@1.62.1` 和 Edge。已安装 Google Chrome 时可将环境变量 `S01_CHANNEL` 设为 `chrome`。

~~~text
python -B -m unittest discover -s tests -p "test_s01*.py" -v
npm --prefix client ci --include=dev --ignore-scripts --no-audit --no-fund
npm --prefix client run build
python -B -m deploy.offline
python -B -m deploy.bedside_demo
node tests/s01-help.cjs output/s01
~~~

[分支检查](.github/workflows/s01-help.yml)在本隔离分支每次推送时运行，核对基线和修改范围，验证两种导出，运行浏览器与原有单元测试。检查只读，不发布。若主分支前进，下一次推送需要重新核对基线。

[许可与发布范围](NOTICE.md) · [重建说明](deploy/README.md) · [北京市卫生健康委关于拨打急救电话的说明](https://wjw.beijing.gov.cn/bmfw_20143/jkzs/jzjj/202108/t20210816_2469247.html)

<details>
<summary>历史版本 1.1.0 的产品、开发及测试说明（原流程已在本分支暂停）</summary>

基于营养、运动、恢复三引擎与 25 条本机私有规则的主动健康行为干预助手。说一句或点一下，拿到一张卡，选一件 1 分钟内能完成的小事。判断交给规则，模型只辅助组织追问、行动引导和就医沟通用语。产品不做医疗诊断。


### 1.1.0 更新与部署

[管理员程序包](https://raw.githubusercontent.com/GuJingChenSCUT/healthcareofFOS/main/releases/bedside-server-1.1.0.tar.gz) · [校验文件](releases/bedside-server-1.1.0.tar.gz.sha256) · [安装、验收与回退](deploy/trial/README.md) · [上线前复核](docs/trial-review.md)

首页显示「本机示例」时，文字和点选在浏览器内处理，问句及就医表述采用预先生成的措辞。语音识别取决于浏览器支持，可能使用浏览器厂商的服务。拒绝麦克风后可以重新试音、复制试用链接到系统浏览器，或继续点选。

管理员完成独立 HTTPS 部署和验证、更新前端配置后，原链接会出现「开启在线试用」。本人同意后，本轮输入送到专用规则服务。语音单独征得同意。经校验的在线模型组句标记为「AI 辅助表达」，服务不可用时使用清楚标记的本机示例。GitHub Pages 上的记录均保存在当前浏览器，用同一设备和浏览器回访。服务器程序包、前端和仓库都不含 25 条私有配置。

仅限虚构资料试用。求助卡上的 120 是中国内地真实急救号码，演示时请勿拨出。

## 试一遍「我今天失眠了」

1. 在首页点「我今天失眠了」，也可以点「看懂医嘱」后输入「医嘱是“出院后两周门诊复查”，对了，我今天失眠了」。后者会先问是否愿意聊自己的睡眠。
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

- `/` 自动进入[本机床边顾问](http://127.0.0.1:18838/bedside/)。普通模式支持语音，识别能力取决于设备、权限和模型配置。`?demo=1` 隐藏语音操作，适合现场点选。平板模拟入口在「更多」。
- FastAPI 默认将已确认的睡眠记录放在 `backend/.data/sleep.sqlite3`，可用 `BEDSIDE_SLEEP_DB` 指定独立数据库。当前浏览器保存试用档案凭据。浏览器清除站点数据后会失去访问凭据，请先在界面删除不再需要的服务端记录。普通行动打卡只在本浏览器记录日期和引擎。未接入真实身份核验。

## 本机开发版的规则、安全和数据边界

| 环节 | 实现与核对位置 |
| --- | --- |
| 优先判断 | [共用规则](docs/prototype/safety-rules.js)和[本地求助](docs/prototype/guard.js)先判断危险表达，再核对限水、活动限制、用药和夜间呼吸异常。已加载的页面可断网打开求助卡，停止收音、播报和待返回的行动。不会自动拨号。 |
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
| 床边顾问 | [咨询工作流](https://gujingchenscut.github.io/healthcareofFOS/workflow/) · [PDF](docs/workflow/workflow.pdf) · [可编辑图](docs/workflow/workflow.drawio) · [历史回归记录](docs/validation.md) |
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

浏览器使用虚构转写，核对语音确认保护、医嘱插话、纠正和放弃、回访、三引擎统计、限水、断网求助及延迟响应。实际收音效果、真实患者场景和外部模型不在该测试范围内。

</details>

</details>
