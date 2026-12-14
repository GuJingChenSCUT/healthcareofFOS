# healthcareofFOS · 床边顾问与家庭主动健康助手

两个中文 H5 原型共用模型路由和语音转写服务。点击下方入口可以直接体验静态版，文字交互无需密钥。请使用虚构资料，语音识别可能调用浏览器厂商服务。**求助卡上的 120 是真实号码，演示时请勿拨出。**

| 选择应用 | 第一次可以这样试 | 设计与实现 |
| --- | --- | --- |
| [床边顾问](https://gujingchenscut.github.io/healthcareofFOS/) | 点「试问复查时间」，选一条示例医嘱，再打开就医备忘。也可以点「我今天失眠了」体验记录和回访。 | [使用与设备接入](docs/bedside.md) · [服务端](backend/README.md) |
| [就这一件](https://gujingchenscut.github.io/healthcareofFOS/one-thing/) | 点「用这三件事试一轮」，核对营养、运动、恢复三个目标，试一次打卡，再去周报查看结果。 | [产品与按键](三引擎/README.md) · [十条动作规则](三引擎/三引擎动作规则表.csv) |

静态版在当前浏览器保存本人确认的睡眠记录或打卡数据。清除站点数据会移除本地记录。床边顾问的普通对话和就医备忘只留在当前页面。想离线体验「就这一件」可下载[单文件 HTML](docs/one-thing/index.html?raw=true)，保存后在浏览器打开。

## 本机启动

仅预览静态页面时，在仓库根目录运行以下命令，打开[床边顾问](http://127.0.0.1:8000/)或[就这一件](http://127.0.0.1:8000/one-thing/)。

~~~sh
python -m http.server 8000 --bind 127.0.0.1 --directory docs
~~~

使用模型、服务端存储或本机语音转写时，准备 Python 3.11 或更高版本。在仓库根目录用 PowerShell 创建一次共享环境。

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
~~~

按需在本机 `.env` 填写[模型配置](backend/README.md#本机启动)。启用模型后，本次文字和最近的对话可能发送给配置的服务商并产生用量。床边顾问最多附带六轮，「就这一件」最多三轮。密钥只放在服务端。两项服务可独立启动，同时运行时分开使用两个终端。

| 应用 | 在仓库根目录运行 | 未配置模型时 |
| --- | --- | --- |
| [床边顾问 · 8770](http://127.0.0.1:8770/) | `.\.venv\Scripts\python.exe -m uvicorn backend.app:app --env-file .env --host 127.0.0.1 --port 8770 --no-access-log` | 体验示例对话、求助卡和睡眠回访 |
| [就这一件 · 8786](http://127.0.0.1:8786/) | `.\.venv\Scripts\python.exe -m 三引擎.app` | 从内容库手动选动作，或使用上面的内置规则版 |

两个服务各自使用 SQLite，浏览器中保存档案凭据。清除浏览器数据前请先在应用里删除不再需要的服务端记录。共用浏览器的试用档案无法核实个人身份。模型文件、录音、数据库、访问码和本机配置均应保留在仓库之外或已忽略的目录内。

## 资料与验证

| 范围 | 入口 |
| --- | --- |
| 产品设计 | [内容架构](docs/content-architecture.md) · [可编辑 Word](docs/content-architecture.docx) · [床边硬件接入评审](docs/hardware-integration.docx) · [家庭助手通用提示词](docs/family-assistant-prompt.txt) |
| 床边顾问 | [咨询工作流](https://gujingchenscut.github.io/healthcareofFOS/workflow/) · [PDF](docs/workflow/workflow.pdf) · [可编辑图](docs/workflow/workflow.drawio) · [历史回归记录](docs/validation.md) |
| 就这一件 | [运行提示词](三引擎/prompts/) · [设计评审](三引擎/评审/) · [100 条虚构样例与复测](三引擎/测试报告/说明.md) · [接口与数据库检查](三引擎/测试报告/接口与数据库检查.md) |
| 交付 | [静态版构建与 Linux 试用部署](deploy/README.md) · [床边语音模型安装](backend/README.md#本机中文语音识别) |

**试用限制**　历史报告记录对应版本的工程测试，临床适用性尚待评估。「就这一件」的服务端在安全中断后仍可能保留进行中的任务，重放旧请求也可能恢复旧计划。详见[验证记录与修复建议](三引擎/测试报告/接口与数据库检查.md)。仅使用虚构场景试用。

### 无需模型额度的检查

安装 Python 依赖并准备 Node.js 22 或更高版本，在仓库根目录执行。第三条使用一次性数据库回放已保存的虚构样例并输出观察结果，已知问题也会显示在输出中。

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
node --test tests/bedside-consultation.test.cjs tests/bedside-live-chat.test.cjs tests/bedside-voice.test.cjs
.\.venv\Scripts\python.exe -m 三引擎.tests.api_db_review
.\.venv\Scripts\python.exe -m deploy.test_gateway
~~~

需要调用真实模型的检查另见[床边咨询验证](backend/README.md#复现验证)和[三引擎复测步骤](三引擎/测试报告/说明.md#5-如何复现)。
