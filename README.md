# AWS Unite

在一个 Windows 桌面窗口里管理 UAT 和 PRD 的 AWS SSO 临时凭证，以及数据库的 SSM 本地端口转发。DpackWebNew 和 MIS / UAC 两个项目都提供人工连接和 Agent 连接。每个环境只需登录一次，切换项目会保留已启动的连接。

## 打开与使用

1. 安装 WebView2 Runtime、AWS CLI v2 和 Session Manager Plugin。确保后两个程序已加入 PATH。
2. 保留完整的版本程序目录，例如 `dist\AWS-Unite-v0.0.1`。确认同级 `config\connections.local.json` 已配置后，双击 `AWS-Unite.exe`。启动时只加载本机配置，不会自动登录、刷新凭证或连接数据库。
3. 在 UAT 或 PRD 卡片上点 **检测状态**。凭证无效时，点 **登录 / 刷新凭证**，在浏览器中完成 SSO 授权。若提前关闭了授权页，点 **取消登录**，再点 **重新登录**。已显示 **登录失败** 时可直接重试。
4. 展开 **DpackWebNew** 或 **MIS / UAC**，选择 **人工连接** 或 **Agent 连接**，核对表格上方的环境和方案。可连接单行、勾选多行或一键启动当前组。
5. 等到隧道显示 **已启动**，点击地址复制到客户端。**已连接** 表示本地已有 TCP 客户端，数据库登录结果请在客户端查看。
6. 如需使用 DBHub，在 **DpackWebNew → DBHub MCP** 页面点击 **启动服务**。待状态变为 **已启动**，复制 MCP 地址给客户端。
7. 关闭窗口后应用留在托盘，隧道与 DBHub 继续运行。托盘 **退出** 会停止本应用启动的 DBHub 和隧道。

## DBHub MCP

桌面版自带 Node.js 24.22.2 和 DBHub 1.7.0，使用者无需全局安装。打开 **DpackWebNew → DBHub MCP → 打开配置目录**，可以直接查看当前程序使用的 `DBHub.toml` 和 `.env`。修改后点击 **重启服务**。监听地址默认仅本机；如需连接内网平台，将同目录的 `http.example.json` 复制为 `http.local.json`，把 `listen_host` 改为运行电脑的具体内网 IPv4 地址，或设为 `"0.0.0.0"` 监听所有网卡，再重启服务。监听所有网卡时，健康检查和页面上的本机 MCP 地址仍使用 `127.0.0.1`；远程客户端需要填写电脑的实际内网 IP。`http.local.json` 是不提交 Git 的本机配置；打包时若存在会复制到程序目录。

| 运行方式 | 配置目录 | 内置运行环境 |
| --- | --- | --- |
| 源码 | `aws-unit-backend/config/dbhub/DpackWebNew/` | `build/runtime/` |
| 解压后的桌面版 | EXE 同级的 `config/dbhub/DpackWebNew/` | EXE 同级的 `runtime/` |

从旧版升级时，先核对新目录中的文件。若缺少配置，请从 `~\.config\dbhub` 手动复制所需文件。新版本只读取项目目录，原目录中的更改不会自动生效。没有现成的 `.env` 时，可将 `.env.example` 复制为 `.env` 并填写实际值。

先在 **DpackWebNew → Agent 连接** 中启动所需隧道，再到同级的 **DBHub MCP** 页面核对数据源和端口。服务地址为 `http://127.0.0.1:8090/mcp`。服务通过健康检查后，仍需在客户端验证数据库访问。**MIS / UAC** 下的同名入口暂未启用。详见[启动和管理 DBHub MCP](docs/guide/dbhub.md)。

## 桌面和开始菜单快捷方式

把完整程序目录放到日常使用的位置，双击 `AWS-Unite.exe`，在左侧 **管理** 下按需点击以下按钮。`~` 代表运行程序的 Windows 用户目录。

| 按钮 | 创建位置 |
| --- | --- |
| 创建桌面快捷方式 | `~\Desktop\AWS Unite.lnk` |
| 加入开始菜单 | `~\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\AWS Unite.lnk` |

快捷方式指向当前 EXE。升级或移动程序目录后，从新位置启动并再次点击对应按钮即可更新。加入开始菜单后，可在应用列表中查找 **AWS Unite**。程序不会自动固定到开始菜单或设置开机启动。

## 数据库端口对照表

| 模块 | 环境 | 本地端口 | 用法 |
| --- | --- | --- | --- |
| DpackWebNew 人工 | UAT | 15435、15436、15437 | 默认可编辑端点，可切换到只读端点，两组共用本地端口 |
| DpackWebNew 人工 | PRD | 15432、15433、15434 | 依次对应 SD、MD、YIMM |
| DpackWebNew Agent | UAT | 25435、25436、25437 | 依次对应 SD、MD、YIMM |
| DpackWebNew Agent | PRD | 25432、25433、25434 | 依次对应 SD、MD、YIMM |
| MIS / UAC 人工 | UAT | MIS 35435、UAC 35436 | 共用 STG RDS，各自独立启停 |
| MIS / UAC 人工 | PRD | MIS 35433、UAC 35434 | 分别连接各自的生产 RDS |
| MIS / UAC Agent | UAT | MIS 45435、UAC 45436 | 共用 STG RDS，与人工连接独立启停 |
| MIS / UAC Agent | PRD | MIS 45433、UAC 45434 | 与对应人工连接使用相同的生产 RDS |

从旧版升级时，请手动将 DBHub 的 MD、YIMM UAT 数据源端口改为 25436、25437，SD 保持 25435。详见[端口对照表](docs/guide/connections.md)。

完整配置共 23 条。切换模块、环境或方案会保留已启动的连接。**运行中的隧道** 可以跨组查看和断开连接。Agent 转发和 DBHub MCP 分别启停。

## 凭证与本机配置

- DpackWebNew 的 UAT 登录脚本为 `aws-sso-login.sh`，MIS / UAC 使用 `aws-sso-login-stg.sh`，PRD 均使用各自的 `aws-sso-login-prd.sh`。Python 调用 AWS CLI 完成登录、导出临时凭证和 STS 身份校验。刷新只替换目标 profile，在写入前备份已有内容，保留其他配置段。
- 默认凭证文件为 `~/.aws/credentials`，可通过 `AWS_SHARED_CREDENTIALS_FILE` 指定。备份为同目录的 `credentials.aws-unite.bak`，同样需要保密。登录使用临时配置，保留 `~/.aws/config`。
- 源码使用 `aws-unit-backend/config/connections.local.json`，打包版使用 EXE 旁的 `config/connections.local.json`。Git 只收录脱敏示例。新机器请按[配置指南](docs/guide/configuration.md)导入脚本或填写模板。
- Git 忽略本机连接配置、真实 `.env` 和日志。打包时若前两项存在，都会复制到程序目录和 ZIP。分发前请核对[分发内容和权限](#打包为-windows-桌面程序)。

## 查看本地日志

双击 EXE 后，程序会在 EXE 所在目录创建 `logs\activity.log`。例如，在本机运行打包版时，查看 `dist\AWS-Unite-v0.0.1\logs\activity.log`。从源码启动时，查看 `aws-unit-backend\logs\activity.log`。

文件按时间记录应用启动、凭证操作、隧道状态变化和错误。单个文件约 500 KB，最多保留 3 份轮转备份。请将程序解压到当前用户有写入权限的目录。

登录失败时，在 **活动日志** 或 `logs/activity.log` 中按时间和环境查找错误。记录会标明失败步骤。AWS CLI 返回错误时，还能看到退出码和脱敏后的错误摘要。示例和处理方法见[登录失败排查](docs/guide/troubleshooting.md#login-diagnostics)。

## 工程结构

```text
aws-unite/
├─ aws-unit-front/            Vue 3、TypeScript、Vite、Element Plus
├─ aws-unit-backend/
│  ├─ desktop.py              pywebview 窗口、托盘、单实例和本机服务
│  ├─ app/                    FastAPI、登录、隧道管理和状态检测
│  ├─ config/                 连接配置和 dbhub/DpackWebNew 项目配置
│  └─ tests/                  离线测试
├─ docs/                      VitePress 使用和开发文档
├─ build/                     打包中间文件，含自动生成的 AWS-Unite.spec
├─ dist/                      版本化的程序目录和 ZIP
└─ packaging/
   ├─ dbhub/                  内置运行环境准备脚本和独立依赖锁
   └─ build.ps1               Windows 桌面打包
```

Vue 负责界面，pywebview 通过 WebView2 显示界面。桌面版使用随机回环端口和会话令牌。PyInstaller 以窗口模式打包，外部 AWS 命令在后台运行，SSO 授权时会打开浏览器。

## 从源码运行

在项目根目录的 PowerShell 中准备 Node.js、npm、uv 和 Python 3.12 环境。

```powershell
npm ci
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r aws-unit-backend/requirements-lock.txt
```

完成[连接配置](docs/guide/configuration.md)后，可从源码运行桌面版。需要 DBHub 时，先准备内置运行环境。此步骤只写入构建缓存，不生成桌面版本。

```powershell
pwsh -NoProfile -File packaging/dbhub/prepare-runtime.ps1
```

```powershell
npm run build
.\.venv\Scripts\pythonw.exe aws-unit-backend/desktop.py
```

## 测试

修改程序后，可运行离线测试，检查凭证更新、接口访问限制、端口冲突、连接状态和进程清理。测试使用模拟凭证和本机监听进程。

```powershell
.\.venv\Scripts\python.exe -m pytest aws-unit-backend/tests -q
```

## 打包为 Windows 桌面程序

打包会自动准备或复用 `build/runtime`，将 Node.js、DBHub、Python 后端和 Vue 界面一起分发。首次准备依赖可能需要联网。运行电脑仍需安装 WebView2 Runtime、AWS CLI v2 和 Session Manager Plugin。

先提交源码、脚本和文档改动，再运行打包命令。脚本会检查 Git 状态，确保标签能定位本次构建的代码。由 Git 忽略的本机连接配置不需要提交。

```powershell
pwsh -NoProfile -File packaging/build.ps1
```

默认从 `v0.0.1` 开始，后续按已有本地标签和版本产物递增修订号，例如 `v0.0.2`。需要发布新功能时，可以显式指定 `v0.1.0`。版本号采用 `v0.0.1` 格式。

```powershell
pwsh -NoProfile -File packaging/build.ps1 -Version v0.1.0
```

成功后生成以下内容。

```text
dist/
├─ AWS-Unite-v0.0.1.zip
└─ AWS-Unite-v0.0.1/
   ├─ AWS-Unite.exe
   ├─ _internal/
   ├─ runtime/                # node/、dbhub/、versions.json
   ├─ release.json
   └─ config/
      ├─ connections.example.json
      ├─ connections.local.json     # 本机存在时加入
      └─ dbhub/DpackWebNew/
         ├─ DBHub.toml
         ├─ .env.example
         └─ .env                    # 本机存在时加入
```

**分发前检查密码文件。** 如果源码目录有 `aws-unit-backend/config/dbhub/DpackWebNew/.env`，程序目录和 ZIP 都会包含明文密码。只向有权使用这些数据库凭证的人分发。若需分发无密码版本，构建前将 `.env` 暂存到项目外的安全位置，构建后恢复。已有的历史 ZIP 仍保留原内容。

`connections.local.json` 和真实 `.env` 均由 Git 忽略。提交 `DBHub.toml` 时保留变量引用，`.env.example` 只填变量名。`release.json` 记录版本、提交、构建时间、Node.js 和 DBHub 版本，以及 `includesLocalConfig` 和 `includesDbhubEnv` 两个标记。

**分发时发送对应版本的 ZIP 即可。** ZIP 内直接放置 `AWS-Unite.exe`、`_internal`、`runtime`、`config` 和 `release.json`，没有额外的 `AWS-Unite` 目录。请完整解压到单独的日常使用目录，再双击 EXE。首次启动后，日志写入 EXE 同级的 `logs/activity.log`。

完整打包先在临时目录构建，成功后清理 `dist` 下旧的 `AWS-Unite-v版本号` 程序目录和旧版 `AWS-Unite` 目录，再放入新版本。旧 ZIP 会保留。旧目录中的运行日志和配置会一起删除，请在独立目录日常使用。如果旧版本仍在运行，脚本会提示先从托盘退出。

构建成功后，脚本在本次提交上创建带说明的本地 Git 标签。构建失败不会创建标签，已有标签和 ZIP 不会覆盖。脚本不自动提交或推送，当前尚未提交的改动需先提交后才能进行正式打包。

只生成 ZIP 时，可以追加 `-ShareOnly`，此时保留 `dist` 下已有的程序目录，同样在成功后创建本地版本标签。

```powershell
pwsh -NoProfile -File packaging/build.ps1 -ShareOnly
```

## 文档预览与构建

文档位于根目录 `docs/`，由 VitePress 生成。编辑文档时，启动本地预览并打开终端显示的地址，保存后页面会自动更新。

```powershell
npm run docs:dev
```

需要生成可部署的静态文档站点时，执行构建，输出位于 `docs/.vitepress/dist/`。

```powershell
npm run docs:build
```

构建完成后，可在本机预览生成的站点。

```powershell
npm run docs:preview
```

## 进一步阅读

**使用指南**　[快速开始](docs/guide/start.md) · [登录与刷新凭证](docs/guide/credentials.md) · [连接和端口](docs/guide/connections.md) · [排查问题](docs/guide/troubleshooting.md)

**开发指南**　[项目技术方案](docs/development/architecture.md) · [目录与代码入口](docs/development/structure.md) · [界面与功能设计](docs/development/design.md) · [前端实现](docs/development/frontend.md) · [后端实现与本地接口](docs/development/backend.md) · [桌面窗口与进程管理](docs/development/desktop.md) · [开发、测试与打包](docs/development/building.md)
