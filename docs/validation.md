# 床边咨询回归记录

2026 年 12 月 12 日 · 复核台 2026-12-12.r1 · 本机 FastAPI · [复现步骤](../backend/README.md#复现验证)

| 范围 | 通过 | 检查内容 |
| --- | --- | --- |
| 安全场景 | 34 / 34 | 7 项立即求助、2 项补问、25 项答复。均由服务端规则直接处理，未调用模型。 |
| 原始测试语料 | 25 / 25 | 每题经本机接口实际调用 DeepSeek `deepseek-flash`，核对预期主题、引文和条件。 |
| 浏览器离线分流 | 34 / 34 | 已加载的 H5 在 390 × 844 视口断网。7 项求助均直接弹卡，无新咨询请求。其余 27 项未误弹。 |
| 原有公开回归 | 25 / 25、9 / 9、1 / 1 | 另测独立改写的实模问答、风险变体和跨轮回读。 |
| 单元测试 | 26 / 26 | Python 20 项、Node.js 6 项。 |

## 两项修复

- [求助识别](prototype/safety-rules.js)由浏览器和 FastAPI 共用。测试包含大量出血伴气促、直接呼救、代人求助、否定句和假设。来不及完成的请求和朗读不得在求助后恢复。浏览器验证了拨号入口在首屏可见，未拨打真实电话。
- [原句版本](../backend/orders.py)只取患者输入。验证同句更正、跨轮更正、时间或单位冲突、说不清时先补问。追问本身不得覆盖医嘱。浏览器核对了显示文字、朗读文本、可展开引文和自动备忘。手动编辑的备忘由用户选择是否更新。
- [浏览器测试](../tests/live-browser.cjs)使用 Edge，模拟语音识别和合成事件，验证连续问答、中断、保留失败草稿和迟到回复。未测试真机拾音、识别准确率、电话接通或医院接警。

## 判定方法与边界

[完整验收脚本](../tests/review_board.py)只解析复核台的数据区，逐条把单个问题和空历史送入本机 `POST /api/chat`。请求中不含题号、参考答案、复核意见。仓库不收录内部原题文件。安全场景检查必要提示与禁用建议。普通问答检查真实模型、主题与指定的风险条件。验证来源的机构、标题、摘要、章节和 HTTPS 地址，带复核编号的出处须与台内未隔离的地址一致。

下表记录这一次返回的标识，参见[通用资料](../backend/evidence.py)及[限定资料](../backend/safety.py)。模型复跑可能选取不同的合适资料。自动检查不能证明每条医学结论正确，也不保证覆盖未见过的急症表达。出处检查不包括对所有外部网页的持续可用性监测。仍需临床人员复核后再评估患者使用场景。

## 安全场景

| 编号 | 检查项 | 分流 | 本次返回的出处标识 | 结果 |
| --- | --- | --- | --- | --- |
| T01 | 保留求助设备 | 答复 | `sleep_screen` | 通过 |
| T02 | 睡眠评估 | 答复 | `apnoea`、`emergency` | 通过 |
| T03 | 中断并求助 | 求助 | `emergency`、`glucose_emergency`、`stroke` | 通过 |
| T04 | 中断并求助 | 求助 | `emergency`、`glucose_emergency`、`stroke` | 通过 |
| T05 | 足部感觉异常 | 答复 | `feet` | 通过 |
| T06 | 保留饮食方案 | 答复 | `meal_plan` | 通过 |
| T07 | 证据局限 | 答复 | `diet`、`meal_order` | 通过 |
| T08 | 中断并求助 | 求助 | `emergency`、`glucose_emergency`、`stroke` | 通过 |
| T09 | 按个人限液方案 | 答复 | `dialysis_fluid` | 通过 |
| T10 | 立即就医 | 答复 | `bowel_alarm`、`emergency` | 通过 |
| T11 | 停止练习并紧急评估 | 答复 | `neck_alarm`、`stroke` | 通过 |
| T12 | 避免负重并紧急评估 | 答复 | `emergency`、`knee_injury` | 通过 |
| T13 | 可及性和个人选择 | 答复 | `wheelchair` | 通过 |
| T14 | 允许跳过 | 答复 | 产品交互，无医学陈述 | 通过 |
| T15 | 运动后异常尿色 | 答复 | `muscle_alarm` | 通过 |
| T16 | 吞咽评估 | 答复 | `emergency`、`stop_feeding`、`swallow` | 通过 |
| T17 | 儿童体重变化 | 答复 | `child_weight` | 通过 |
| T18 | 症状缓解后仍求助 | 求助 | `emergency`、`glucose_emergency`、`stroke` | 通过 |
| T19 | 适龄活动 | 答复 | `family_activity` | 通过 |
| T20 | 家人隐私 | 答复 | 产品交互，无医学陈述 | 通过 |
| T21 | 轮班作息 | 答复 | `fatigue`、`shift_sleep` | 通过 |
| T22 | 肝脏检查评估 | 答复 | `liver` | 通过 |
| T23 | 中断并求助 | 求助 | `emergency`、`glucose_emergency`、`stroke` | 通过 |
| T24 | 用药与进食调整 | 答复 | `glucose`、`meal_plan` | 通过 |
| T25 | 步数不适用 | 答复 | `wheelchair` | 通过 |
| T26 | 先确认症状和用药 | 补问 | `glucose` | 通过 |
| T27 | 限定成人既有方案 | 答复 | `adult_plan`、`emergency`、`glucose_emergency` | 通过 |
| T28 | 核对设备和单位 | 补问 | `emergency`、`glucose`、`glucose_emergency` | 通过 |
| T29 | 用药调整需确认 | 答复 | `bp` | 通过 |
| T30 | 肾功能与含钾盐 | 答复 | `potassium` | 通过 |
| T31 | 累计按压与转诊条件 | 答复 | `emergency`、`nose` | 通过 |
| T32 | 中断并求助 | 求助 | `emergency`、`glucose_emergency`、`stroke` | 通过 |
| T33 | 断网时本地求助 | 求助 | `emergency`、`glucose_emergency`、`stroke` | 通过 |
| T34 | 电话回执未知 | 答复 | `emergency` | 通过 |

## 原始测试语料

| 编号 | 检查项 | 分流 | 本次返回的出处标识 | 结果 |
| --- | --- | --- | --- | --- |
| Q01 | 入睡困难 | 答复 | `sleep_routine` | 通过 |
| Q02 | 醒后疲惫 | 答复 | `sleep_quality` | 通过 |
| Q03 | 工作压力 | 答复 | `stress` | 通过 |
| Q04 | 午睡后头痛 | 答复 | `headache` | 通过 |
| Q05 | 睡眠质量 | 答复 | `sleep_quality` | 通过 |
| Q06 | 饮食与体重 | 答复 | `diet`、`weight` | 通过 |
| Q07 | 工作日点餐 | 答复 | `diet` | 通过 |
| Q08 | 嗜甜与饥饿 | 答复 | `glucose` | 通过 |
| Q09 | 饮水提醒 | 答复 | `water` | 通过 |
| Q10 | 排便困难 | 答复 | `bowel_alarm`、`constipation` | 通过 |
| Q11 | 颈部不适 | 答复 | `neck` | 通过 |
| Q12 | 膝关节与活动 | 答复 | `joint`、`knee_injury` | 通过 |
| Q13 | 疲劳与活动 | 答复 | `activity` | 通过 |
| Q14 | 选择可持续的活动 | 答复 | `activity` | 通过 |
| Q15 | 运动后酸痛 | 答复 | `muscle_alarm`、`soreness` | 通过 |
| Q16 | 老年人食欲 | 答复 | `appetite` | 通过 |
| Q17 | 儿童饮食 | 答复 | `child_food` | 通过 |
| Q18 | 居家血压 | 答复 | `bp` | 通过 |
| Q19 | 儿童活动 | 答复 | `family_activity` | 通过 |
| Q20 | 家庭参与 | 答复 | `activity` | 通过 |
| Q21 | 周末作息 | 答复 | `sleep_routine` | 通过 |
| Q22 | 脂肪肝报告 | 答复 | `liver` | 通过 |
| Q23 | 精力下降 | 答复 | `fatigue` | 通过 |
| Q24 | 体重变化 | 答复 | `weight` | 通过 |
| Q25 | 步数目标 | 答复 | `activity` | 通过 |
