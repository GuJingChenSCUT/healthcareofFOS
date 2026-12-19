# 床边顾问 · 部署入口

从 GitHub 拉取本版请使用[服务器接入、验收与回退手册](review/README.md)。本页以下内容只用于核对旧入口和独立求助页。

## S01 隔离构建

在仓库根目录运行 `python -B -m deploy.offline` 可重建 `docs/one-thing/index.html`。运行 `python -B -m deploy.bedside_demo` 仍生成 `output/床边顾问-点选体验.html`。沿用旧文件名方便查找，内容均为独立求助页。

两条路径只接受审核过的 `docs/index.html`，按 LF 换行校验 SHA-256。摘要不符时构建失败，已有文件不变。若构建失败，不得分发先前的输出。修改求助页时须一起复核内联脚本、内容安全策略和导出摘要。检查方法见[根目录说明](../README.md)。

### 外部旧站的停发准备

运行 `python -B -m deploy.qa_retirement` 只在本机生成 `output/help-only-review.zip`。包中恰有七个路径，均为已核对的求助页。脚本不发布内容，不覆盖不同的现有包。不可将仓库、整个 docs、隔离四屏体验制品或测试文件作为旧站替代包。默认入口和历史测试模块的 ASGI 调用均停发，只有显式的进程内测试适配器用于历史回归。旧服务单元、代理片段和导出命令不会启动旧业务。

已有站点、仓外程序、旧下载和缓存需按地址逐一确认。只有发布方批准后才能在独立发布目录演练替换。先列出版本和恢复求助页的方法，再确认所有旧路由都已停止接收业务。静态文件无法控制独立服务、转发规则或 CDN。不得用拷贝静态包代替服务下线验收。

此分支不打包或部署服务器。旧的 `deploy.check_site` 浏览器旅程依赖已撤下的普通操作，保留作历史对照。以下内容仅供追溯旧版独立部署。

<details>
<summary>旧版公网试用部署与回退说明</summary>

## 原版部署范围

这份发布包适用于有 systemd 的 Linux 主机。应用由独立账户运行，只监听服务器的 `127.0.0.1:18786`。外部通过 HTTPS 反向代理访问。主机的 SSH 端口只用于管理。外部 HTTPS 端口、内部代理端口和证书均需按实际服务器配置核实。

发布包内有应用、10 条动作规则、模型提示词、中文语音模型和运维脚本。打包程序逐个选文件，排除了访问码、API 密钥、本机数据库、录音、评审页、报告和开发文档。部署会建立新的服务器数据库。

### 访问与数据

- 使用随机试用访问码。服务器只保存访问码的 SHA-256 摘要。登录有效期 12 小时，退出或服务重启后会话失效。更换访问码摘要后重启可使全部会话失效。
- 本版本只适合用虚构内容做小范围试用。访问码由试用者共用，不能核实个人身份。共用同一浏览器的人能切换档案。不同设备不会自动同步档案。
- 本次文字和最近最多三轮对话在提交后可能发给 DeepSeek，使用服务端的模型额度。录音由部署主机转写。应用不把日记原文或录音写入记录表。反向代理关闭访问日志与请求缓存，仍需核实外层网关的日志设置。
- 成员昵称和随机档案凭据保存在当前浏览器。打卡、感受和计划保存在服务器 `/var/lib/one-thing/journal.sqlite3`，由服务账户读写。个人中心可清除当前成员记录。清除浏览器数据会失去档案入口，请先删除不再需要的记录。
- 服务器没有自动到期清理。真实用户数据接入前应按使用场景另行确认身份验证、存储加密、数据保留与删除、备份、模型数据处理及内容审核。
- 单进程内每个来源地址每分钟最多尝试 8 次登录，可调用模型及转写接口合计 24 次，全站计算类接口合计 90 次。服务端限流不能替代模型供应商的消费上限。

## 首次发布

1. 核实服务器系统、Python 版本、授权使用的公网 IP 和端口映射、现有代理及证书。脚本需要 root、systemd、Python 3.11 或更高版本及 venv、curl、tar、flock、sha256sum，并需从软件包源安装兼容的 Python 二进制依赖。建议先按已测试的 Python 3.13 环境准备。机器无 systemd 时，请按现有进程管理器适配服务配置。
2. 在服务器的私有暂存目录放入 `one-thing-linux.tar` 和 `one-thing-linux.tar.sha256`。对照发布端校验值，使用一个全新的目录解包。

~~~bash
sha256sum --check one-thing-linux.tar.sha256
tar -xf one-thing-linux.tar
cd one-thing
~~~

3. 根据实际公网地址创建初始配置。下列地址为文档示例，假设公网 9443 映射到主机 8443。公网使用标准 443 时，地址不要附加 `:443`。不能使用 HTTP 传输访问码或健康输入。

~~~bash
python3 configure.py --origin https://192.0.2.42:9443 --listen 8443
bash release.sh install
~~~

配置程序会隐式读取访问码和专用 DeepSeek 密钥。请在密码管理器中生成并保存 20 至 80 位的随机访问码，可用英文字母、数字、下划线和短横线。不要把访问码和密钥写在命令行上。首次配置程序会拒绝覆盖已有文件。生成的 `/etc/one-thing/partner.env` 仅 root 可读写。安装脚本校验文件、建立独立虚拟环境、加载语音模型、启动服务并在回环地址检查登录页。后续只更新代码时无需重新生成配置。

4. 检查 `/etc/one-thing/nginx.conf.proposed`，按现有代理调整监听端口和证书路径。证书需覆盖实际 IP 或域名。若使用 IP 证书，请先核实该公网 IP 的管理权限、验证请求是否能到本机及自动续期设置，可参考 [Let's Encrypt 的 IP 证书指南](https://letsencrypt.org/2026/03/11/shorter-certs-certbot)。共享公网 IP 时需由管理员确认 TLS 入口。仅有一条 SSH 映射不能证明具备此能力。
5. 按现有 Nginx 的站点目录新建独立配置，保留原有服务。先执行 `nginx -t`，通过后再平滑重载。其他代理需要原样传递包含外部端口的 Host，覆盖转发协议和来源地址，限制请求不超过 8 MB，禁用上传缓存。脚本不会自动修改代理、证书、端口映射或防火墙。

## 验收与回退

从外网打开 HTTPS 地址并核实证书。未登录时应看到访问码页面，`/api/catalog` 应为 401，`/docs`、`/web/review.html` 和 `/.env` 应为 404。使用虚构内容验证语音转写、模型回执、打卡、刷新后的周报和计划、清除记录及退出。若浏览器要求忽略证书错误，请先修复证书。

~~~bash
systemctl status one-thing.service --no-pager
journalctl -u one-thing.service -n 40 --no-pager
~~~

新版本检查失败时脚本会尝试切回旧版本。成功更新后可运行 `bash release.sh rollback` 退回上一版应用代码。数据库和代理设置保持不变。没有上一版时，可先关闭新增的代理入口并执行 `systemctl disable --now one-thing.service`。涉及数据库结构变更前，请用 SQLite 备份接口另行做好备份并验证恢复流程。

## 在开发机重建

先按照[语音模型安装说明](../backend/README.md#本机中文语音识别)准备模型，再在仓库根目录使用项目 Python 环境运行以下命令。设置 `PARTNER_DIST` 可将输出放到空间充足的磁盘，同时可将 `TEMP` 和 `TMP` 指向同一目录。浏览器测试使用 Edge 和 Playwright，语音测试录音由本机提供，均不会打包。没有测试录音时省略 `--audio` 和对应路径。

~~~powershell
$py = '.\.venv\Scripts\python.exe'
& $py -B -m deploy.test_gateway
& $py -B -m deploy.package --voice-only
& $py -B -m deploy.package
& $py -B -m deploy.check_release --browser --audio .\tmp\three-check\test.wav
& $py -B -m deploy.bundle
~~~

</details>
