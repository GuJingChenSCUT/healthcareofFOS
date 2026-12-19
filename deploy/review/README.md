# 服务器接入、部署验收与回退

当前交付分支为 `codex/bedside-deploy-20261219`。可在已有 Linux 主机上用普通账户完成隔离验收。完整流程只用虚构数据、回环地址和临时 SQLite。不会自动安装系统服务、修改代理、开放端口或迁移业务数据。生产准入仍为 NO-GO。

## 1. 接入前核对

以下示例按 Linux、Bash 和 Python 3.12 或 3.13 编写。主机地址、地区、端口映射、系统版本、服务目录和证书需要在目标环境核实。仓库中的历史端口和路径不能用来判断当前服务器的状态。

管理员在自己的终端用已有 SSH 别名登录，先和管理员留档的主机指纹核对。将示例中的 `your-server` 换成已确认的别名。不要在 GitHub、命令行或聊天中填写密码、私钥或模型密钥。

~~~bash
ssh your-server
~~~

在目标机上确认环境和旧服务。这些命令只读，结果留在受控终端。如需转发，只记录版本、可用空间与成功或失败。

~~~bash
uname -sm
cat /etc/os-release
df -h "$HOME"
git --version
python3 --version
python3 -m venv --help >/dev/null
git ls-remote --exit-code https://github.com/GuJingChenSCUT/healthcareofFOS.git refs/heads/codex/bedside-deploy-20261219
~~~

如有旧服务，先记录当前版本、启动方式、代理路由、数据位置及可恢复备份。下文使用独立目录，不覆盖旧站。若已安装的 `python3` 版本不同，可在命令中改用 `python3.12` 或 `python3.13`。没有可用二进制依赖源时先准备与目标机匹配的离线 wheel。

## 2. 首次从 GitHub 拉取

使用一个尚不存在的项目目录。下面的命令在同一个 Bash 会话中运行，任一步报错就停止，保留原有服务。

~~~bash
set -eu
umask 077
base="$HOME/bedside-review"
branch=codex/bedside-deploy-20261219
mkdir -p "$base"
git clone --single-branch --branch "$branch" https://github.com/GuJingChenSCUT/healthcareofFOS.git "$base/source"
cd "$base/source"
git rev-parse HEAD
git status --short
~~~

把完整提交号与交付记录对照，确认 `git status --short` 无输出。只用指定分支，默认分支仍保留旧版本。下列步骤会创建该提交独有的工作目录和虚拟环境，安装依赖并验收。若同一提交已建好，直接用已有目录复验。

~~~bash
rev=$(git rev-parse HEAD)
dir="$base/$rev"
git worktree add --detach "$dir" "$rev"
cd "$dir"
(cd deploy/review && sha256sum -c isolated-review.zip.sha256)
python3 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r deploy/review/requirements.txt
.venv/bin/python -m pip check
.venv/bin/python -I -B -X utf8 deploy/review/verify.py
~~~

## 3. 如何判断通过

| 检查项 | 结果 |
| --- | --- |
| 交付文件和依赖 | `isolated-review.zip: OK`，依赖检查无冲突 |
| 四屏服务 | 只监听随机回环端口，前端与核准内容一致，模型离线，语音与私有配置关闭 |
| 访问边界 | 无身份读账本或自评返回 401，跨来源请求返回 403，旧咨询接口返回 410 |
| 自评、行动和复测 | 8 个模拟会话，共 176 次请求，48 条评分、24 对关联和 24 次有效完成，重复提交未多记 |
| 结束 | 输出 `PASS`，退出码为 0，临时服务和本轮账本随之关闭和清理 |

自检完成后没有常驻业务端口。将提交号、程序包 SHA-256、运行时间、退出码、检查结果和操作人记录到内部交付单。不要附上完整环境变量、原始输入、令牌或数据库。

### 可选的端口联调

在已验收的版本目录执行下列命令。示例端口 18941 可更换，先确认它在本机空闲。程序仅监听服务器的 `127.0.0.1`，不向浏览器签发身份。

~~~bash
.venv/bin/python -I -B -X utf8 deploy/review/verify.py --probe-port 18941
~~~

保留这个终端。在第二个 SSH 终端核对响应。

~~~bash
curl --noproxy '*' -fsS http://127.0.0.1:18941/live
curl --noproxy '*' -fsS http://127.0.0.1:18941/ready
curl --noproxy '*' -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:18941/ledger
~~~

依次应看到 `alive=true`，`profile=isolated`、`production=false`、`model=offline`、`asr=false`、`controlled=false`，以及 401。需要从管理员电脑复核时，在本机另一终端运行 `ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18942:127.0.0.1:18941 your-server`，访问本机 `http://127.0.0.1:18942/ready`。保持管理隧道仅供本次检查使用，完成后对隧道及服务分别按 Ctrl+C。无需开放公网端口。

### 可选的桌面四屏体验

在有图形界面的独立电脑上拉取相同提交并安装上面的 Python 依赖。另需 Node.js 22 以上、Edge、Nginx 和可由 Node 加载的 `playwright-core@1.62.1`。Windows PowerShell 示例使用已安装的 Nginx，请替换示例路径。

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r deploy/review/requirements.txt
npm install --prefix .venv/browser --ignore-scripts --no-audit --no-fund playwright-core@1.62.1
$env:NODE_PATH = (Resolve-Path .venv/browser/node_modules).Path
$nginx = 'C:\Tools\nginx\nginx.exe'
.\.venv\Scripts\python.exe -I -B -X utf8 deploy/review/verify.py --nginx $nginx --check
.\.venv\Scripts\python.exe -I -B -X utf8 deploy/review/verify.py --nginx $nginx
~~~

首条验收命令用无头浏览器检查打卡和离席，后一条打开交互窗口。只用虚构资料，按「自评或跳过 → 例句 → 先听懂 → 确认这句话 → 我做完了，打卡 → 复测或跳过」核对。最后点击「离席并退出」并关闭体验窗口。身份和数据只存在于当次桌面环境中。

## 4. 配置与运行边界

- [环境变量模板](../../.env.example)只说明字段。无需复制成 `.env`。公开验收入口会忽略模型密钥、私有配置和语音开关。历史服务端模板不适用于此入口。
- 后续接入在线模型时，由管理员通过服务器密钥管理工具注入，或使用代码目录及网站根目录之外、仅服务账户可读的独立文件。GitHub 仓库、前端、构建产物和日志不保存密钥。只填密钥不会启用本版在线推理。
- 当前缺少正式身份和设备授权、持久数据迁移及恢复验收、生产监测与审核。接通实际业务前需分别完成这些工作，再核对 HTTPS、访问范围、数据处理、密钥轮换、回退演练及发布授权。请勿将临时端口代理到公网。
- 旧的 `backend.app:app` 仅提供求助页及 410。历史安装脚本停止执行属于预期行为。不要使用旧安装脚本接通本版，也不要把仓库目录直接作为网站根目录。

## 5. 更新与回退

在新的 Bash 会话运行以下命令。保留上一版的完整提交号和版本目录。

~~~bash
set -eu
umask 077
base="$HOME/bedside-review"
cd "$base/source"
test -z "$(git status --porcelain)"
git rev-parse HEAD
git pull --ff-only origin codex/bedside-deploy-20261219
git rev-parse HEAD
~~~

提交变化时，先核对新版本，再从第 2 节的 `rev=$(git rev-parse HEAD)` 开始执行。新目录验收失败时，停止本次联调，切回上一次验收通过的目录并复测。

~~~bash
cd "$HOME/bedside-review/替换为上次通过的完整提交号"
.venv/bin/python -I -B -X utf8 deploy/review/verify.py
~~~

如出现校验失败，使用新目录重新拉取并核对提交，禁止手工修改校验值。依赖安装失败时检查 Python 版本、CPU 架构和包源。若 `/ready` 返回 503 或出现非预期模式，停止验收并保留脱敏错误信息。此流程不触碰旧业务库，对生产数据的恢复需要独立验证。

## 6. 程序包来源

[四屏程序包](isolated-review.zip)由仓库内 [qa_bundle.py](../qa_bundle.py) 按文件清单生成，包含前端产物、后端、公开规则和许可说明。需要复建时在干净的源码根目录运行以下命令。CI 将结果与本目录的 ZIP 逐字节比对。

~~~bash
npm --prefix client ci --include=dev --ignore-scripts --no-audit --no-fund
npm --prefix client run build
python3 -B -m deploy.qa_bundle
cmp output/isolated-review.zip deploy/review/isolated-review.zip
~~~
