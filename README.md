# healthcareofFOS · AI 健康与医疗顾问

我们为患者及家属设计了一款健康与医疗顾问。患者可以在康复辅具的床边终端或手机上说明哪里不舒服、询问医嘱的含义、准备就诊问题，需要时可以打开求助入口。

**[本机实时模型咨询](http://127.0.0.1:8770/) · [公开 H5 示例](https://gujingchenscut.github.io/healthcareofFOS/) · [软件流程](https://gujingchenscut.github.io/healthcareofFOS/#workflow)**

启动 FastAPI 后，打开本机实时咨询，点 **开始连续说话**，可以先问“出院单写着‘出院后两周门诊复查’，这是什么意思？”，再追问“刚才写的是几周？”。也可以打字。健康问题的回答附有可展开的依据和机构原文，医嘱解释可核对本人提供的原句。点 **整理给医生** 可编辑就医备忘，**立即求助** 随时打开本地求助卡。[启动与验证说明](backend/README.md)

## 咨询工作流与验证

[查看交互工作流图](https://gujingchenscut.github.io/healthcareofFOS/workflow/) · [三页 PDF](docs/workflow/workflow.pdf) · [可编辑源图](docs/workflow/workflow.drawio) · [逐题验收结果](docs/validation.md)

页面和 FastAPI 使用同一份紧急识别规则。明确更正医嘱后，答复、引用、朗读和自动备忘都采用最新原句。原文无法确认时先补问。复核台 34 个安全场景和 25 道原题已逐项通过本机工程验收，临床适用性仍需专业评估。

[![床边咨询工作流](docs/workflow/overview.png)](https://gujingchenscut.github.io/healthcareofFOS/workflow/)

## 患者可以从哪里开始

| 患者的需要 | 产品设计 |
| --- | --- |
| 我现在不舒服 | 优先打开求助入口。已经加载的床边页面可在断网时展示本地求助卡。 |
| 我想看懂检查或医嘱 | 围绕患者提供的原文解释术语，标明依据，把需要由诊疗团队确认的问题列出来。 |
| 我想准备就医 | 帮助患者整理想说明的情况和想问的问题，由本人决定是否分享。 |
| 我想问一个健康问题 | 用通俗语言解释经过审核的资料，提供出处，说明回答适用的范围。 |

## 当前进度

实时版通过 FastAPI 使用配置的模型，随本轮问题带上最近六轮已完成的问答。点一次主按钮，浏览器识别说完的一句话后自动发送，朗读结束后继续收音。再点同一按钮可停止。权限受限或没有听清时，可用文字继续。语音识别可能使用浏览器厂商的服务，请用虚构信息体验。

GitHub Pages 入口通过本地示例回答，适合公开体验医嘱解读与求助流程。实时版使用服务端保存的密钥。两种模式的求助卡均可在页面加载后离线打开。拨号由本人操作。文字对话和备忘保存在当前页面内存中。

## 软件端与后续硬件衔接

| 本轮软件操作 | 后续硬件对应 |
| --- | --- |
| 点主按钮开始连续问答，再点结束 | 物理按键可触发同一主操作，设备识别结果可进入同一咨询接口。 |
| 同一对话内补问、解释医嘱、核对出处 | FastAPI 调用模型并逐句核对资料，医嘱原话只取自患者输入。个人诊断及用药调整由诊疗团队确认。 |
| 中途打开本地求助卡，取消旧轮语音回调 | 设备求助键可直接打开同一卡片。拨号与医务接单状态需按真机和实际渠道联调。 |

静态入口位于 [docs/index.html](docs/index.html)，样式、交互和示例规则位于 [docs/prototype](docs/prototype/)。在仓库根目录运行 `python -m http.server 8000 --directory docs`，然后在浏览器打开 `http://localhost:8000/`。手机语音请用上方 HTTPS 地址和支持语音识别的浏览器。示例分流可运行 `node --test tests/bedside-consultation.test.cjs` 核对。

睡眠习惯、轻微鼻出血与急救沟通示例的答复卡附有公开出处，供内容评审。[CDC 睡眠资料](https://www.cdc.gov/sleep/about/index.html) · [NHS 鼻出血资料](https://www.nhs.uk/conditions/nosebleed/) · [北京市卫生健康委员会急救电话说明](https://wjw.beijing.gov.cn/bmfw_20143/jkzs/jzjj/202108/t20210816_2469247.html)

## 实物样本与后续工作

团队积累了 20 年相关经验，并在诊疗过程中自行收集了实物样本。具体样本类型及其可用信息将由团队后续补充。计划在明确来源和可用范围后，整理样本的数字化资料，经专业审核后评估其在内容建设、模型评测和后续训练中的用途。

## 设计文档

- [在线阅读《健康与医疗顾问内容架构》](docs/content-architecture.md)
- [下载可编辑的 Word 设计稿](docs/content-architecture.docx?raw=true)
