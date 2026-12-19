**历史资料 · 生产 NO-GO。** 下列旧版地址、启动、安装及试用说明均已停用。不得按本文恢复服务。外部旧站仍需由实际发布方逐一核查。隔离分支以根目录 README 和 BC-BOUNDARY.md 为准。

# 床边顾问 1.1.0 · 服务器管理员交接

**公开包只含应用程序、10 条既有公开示例、安装脚本及验收工具。** 单独索取加密配置包与语音资源，解密口令经另一条受控渠道传递。模型密钥由管理员在服务器填写。任何一个文件都不要放到 GitHub、网站根目录、公开网盘或用户可下载的附件中，公开程序包除外。

## 发布方式

保留现有服务与数据库。新建服务 `bedside-trial.service`，只监听 `127.0.0.1:18842`，独立用户运行。现有 HTTPS 站点仅代理 `/bedside-api/` 路径。无需关闭原有 8802 服务，也不向公网开放新监听端口。没有有效 HTTPS 入口时先在本机完成验收，保持 GitHub Pages 的本机示例模式。

适用于 Linux x86-64、systemd、Nginx 与 Python 3.11–3.14。需 venv、curl、7-Zip、sha256sum、runuser 和可用的 Python 二进制依赖源。安装前核对第三方软件和模型的使用许可。运行前检查服务名、用户名和目录是否与其他业务重名。无 root 权限或使用托管容器时，由平台管理员按本页路径和隔离要求创建等价服务。

## 1　文件和密钥

- [公开程序包](https://raw.githubusercontent.com/GuJingChenSCUT/healthcareofFOS/main/releases/bedside-server-1.1.0.tar.gz)与 [SHA-256](https://raw.githubusercontent.com/GuJingChenSCUT/healthcareofFOS/main/releases/bedside-server-1.1.0.tar.gz.sha256)
- 线下交接 `bedside-private-1.1.0.7z`、`bedside-mandarin-1.1.0.tar.gz` 和各自的 `.sha256`。前者使用加密文件头，含三个 JSON，后者仅有中文识别权重与词表。口令分开传递，不写到命令行或脚本。
- 下面的命令从同一个权限为 0700 的私有交接目录执行。更换版本时先将原有 `/etc/bedside-trial` 安全备份到站点外。涉及配置变更时同时留存对应旧程序。

~~~bash
umask 077
sha256sum -c bedside-server-1.1.0.tar.gz.sha256
sha256sum -c bedside-private-1.1.0.7z.sha256
sha256sum -c bedside-mandarin-1.1.0.tar.gz.sha256
tar -xzf bedside-server-1.1.0.tar.gz
cd bedside-server-1.1.0
sha256sum -c SHA256SUMS
sudo bash install.sh prepare
~~~

确认校验都通过后再继续。`prepare` 仅建立服务账户和受限目录。首次安装使用下列步骤。已有配置请先核对版本，避免覆盖正在使用的文件。7-Zip 命令有些系统名为 `7zz`。

~~~bash
sudo 7z x -o/etc/bedside-trial/private ../bedside-private-1.1.0.7z
sudo tar --no-same-owner -xzf ../bedside-mandarin-1.1.0.tar.gz -C /etc/bedside-trial/speech
sudoedit /etc/bedside-trial/server.env
sudo bash install.sh
curl --fail http://127.0.0.1:18842/bedside-api/status
~~~

在受限编辑器里填写 `DEEPSEEK_API_KEY`，使用项目专用、可限额和轮换的密钥。默认模型为 `deepseek-flash`。`BEDSIDE_ASR=1` 和 `BEDSIDE_AI=1` 分别启用中文转写和 AI 措辞。可暂设为 0 做局部排障，完整切换检查要求二者均开启。重启后生效。运维时不要打印环境文件、请求体或口令。程序不提供规则查询、开发文档、数据库、静态目录或通用模型调用接口。

## 2　把新接口接到 HTTPS

1. 在已有受信任证书的 HTTPS 站点上备份 Nginx 配置。独立 HTTPS 域名或带公信证书的 IP 均可。证书需匹配访问地址并安排续期。
2. 审阅 `bedside-api.nginx`，把里面的 location 放在目标 TLS server 块中。不要将整个网站根路径代理到 FastAPI，不要把 `runtime`、`/etc`、.env 或交接包映射成静态文件。新路径要避开原有服务。
3. 如有负载均衡器，统一配置 HTTPS、请求体上限、超时与可信客户端地址。代理必须覆写 X-Real-IP。核查网关和监控的日志、缓存和录音策略。本服务关闭访问日志。服务仅信任环回代理。多进程或多实例需在入口统一限流。
4. 测试配置，只有通过后才平滑加载。

~~~bash
sudo nginx -t && sudo systemctl reload nginx
~~~

## 3　验证后接通原链接

用合成的中文短录音做检查，例如“我今天失眠了”。仅使用虚构资料。替换下面的域名与音频文件路径。不要带结尾斜线或接口路径。

~~~bash
python3 verify.py https://YOUR-API-HOST --voice /path/to/fictional.wav --write-config
~~~

脚本验证证书、禁止跳转、来源预检、睡眠与紧急表达、行动字段、实际模型输出、语音转写和未开放的目录及文档路由。会消耗少量模型额度。成功后只生成一个含 HTTPS 来源的 `online-config.js`，已有同名文件时会拒绝覆盖。请核实域名归属，再将生成的这个文件替换源码仓库的 `docs/prototype/online-config.js`，单独提交至 main。不要提交其他服务器文件。未核实的来源不能写进前端。

GitHub Pages 刷新后，仍打开 [原手机和平板链接](https://gujingchenscut.github.io/healthcareofFOS/)，点「开启在线试用」并同意后查看「在线试用 · 已开启」。选「我今天失眠了」，核对 AI 标识、两轮追问、本人确认与同浏览器回访。另试「看懂医嘱」时顺口提到睡眠、麦克风拒绝、重新试音和断网求助。不要实际拨出急救电话。打开纯点选演示 `?demo=1` 始终使用本机示例。

## 4　保密和回退

公开接口只出示本轮结果。访问者仍然可以看到给自己的建议，反复提问也可能推测部分行为。CORS 和限流无法验证身份。若试用限于受邀者，请在独立网关再配置身份验证、额度和告警。服务端只接收本轮输入，记录与回访保留在浏览器，语音在内存中处理。模型只看到固定的候选词组，不接收用户原话、音频或私有配置。AI 仅组合措辞，不能改变医疗安全分支。输出缓存按场景和语气区分，不按用户保存。

- 前端退回本机模式，把 `docs/prototype/online-config.js` 改回 `window.BedsidePublicOrigin = '';` 后重新发布。
- 首次上线失败时从原站点移除新增的 location，执行 `sudo nginx -t && sudo systemctl reload nginx` 后运行 `sudo systemctl disable --now bedside-trial.service`。保留原服务和用户记录。
- 后续升级可用 `sudo bash install.sh rollback` 恢复上一个程序版本。若本次更换了专用配置、模型或代理，需要同时恢复相应备份。核对 `systemctl status bedside-trial.service` 和状态接口。
- 若密钥或私有配置误公开，立即停用相应入口并轮换密钥。撤下文件不能撤回已下载的副本。
