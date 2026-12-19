# 床边顾问 · 湾区版首页

此目录只用于本地设计预览。它与四屏应用、停发页和发布流水线相互独立。没有部署入口，不上传原画、会话、凭据或预览成品。仅用虚构信息测试，预览内不拨号。

- 首页使用文字输入。空白禁发，输入后可点击发送或按回车。首页不展示求助和朗读按钮，也不开放语音入口。咨询中保留原有控件。
- 恢复、营养、运动各保留一条可点击的纯文字例句。首页主图、行动卡和近七天的插图保持原样。
- 求助文字仍由原有规则优先拦截。测试同时检查明确求助、危险描述、重置和从模拟页返回。

## 本地复核

已有单文件预览时，用 Node 和 Playwright 在安装 Edge 的机器上运行以下命令。脚本在当前目录的 checks 子目录存放失败截图。

    node design/baycare-home/qa.cjs /path/to/BayCare-v1/index.html

## 本地重建

在现有湾区版设计工作区的 tmp/BayCare-v1 目录执行下面的命令。模板从本目录读取，输入与输出相对工作目录定位。需要 Node、sharp、Playwright 和 Edge。

    node /path/to/design/baycare-home/build.cjs
    node /path/to/design/baycare-home/qa.cjs
    node /path/to/design/baycare-home/publish.cjs

1. 本地原版素材来自提交 35b1f8051cdeae9e3cfd3265e1ae2a688157d1fd 的独立副本，路径为 ../../healthcareofFOS。仅作为模板输入，不能用隔离分支的停发页替换它。
2. preview/prototype 需有上述原版 docs/prototype 中的 JS 模块，以及本地已有的 river.webp、river-mobile.webp、topics.webp。保留原样的图片仅用于主图和后续内容。build.cjs 在本地生成 preview/index.html 及配套资源，覆盖 ../../output/BayCare-v1/index.html。
3. publish.cjs 仅为原工作区的本地截图脚本，依赖原有的 ../../output/BayCare-v1/mobile.html 手机外框。它会更新本地桌面、手机流程和周视图截图，不发布到站点。

浏览器用例检查 320、390 和 1366 像素的交互及 22 种宽度的排版。验收范围局限于预览，线上运行和真实终端未据此放行。
