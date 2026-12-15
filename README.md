# AWS Unite

在一个 Windows 桌面窗口里管理 UAT 和 PRD 的 AWS SSO 临时凭证，以及数据库的 SSM 本地端口转发。人工连接供数据库客户端使用，Agent 连接供 DBHub 等客户端使用。两个模块都由人点击操作，共用各环境的 AWS 凭证，使用独立的本地端口。

## 打开与使用

1. 安装 WebView2 Runtime、AWS CLI v2 和 Session Manager Plugin。确保后两个程序已加入 PATH。
2. 保留完整的 `dist\AWS-Unite` 目录。确认同级 `config\connections.local.json` 已配置后，双击 `AWS-Unite.exe`。启动时只加载本机配置，不会自动登录、刷新凭证或连接数据库。
3. 在 UAT 或 PRD 卡片上点 **检测状态**。凭证无效时，点 **登录 / 刷新凭证**，在浏览器中完成 SSO 授权。
4. 选择 **人工连接** 或 **Agent 连接**，核对表格上方的环境和方案。可连接单行、勾选多行或一键启动当前组。
5. 等到隧道显示 **已启动**，点击地址复制到客户端。**已连接** 表示本地已有 TCP 客户端，数据库登录结果请在客户端查看。
6. 关闭窗口后应用留在托盘，隧道继续运行。右键托盘图标选择 **退出** 会停止本应用管理的隧道。

## 原脚本对应关系

| 模块 | 环境 | 本地端口 | 用法 |
| --- | --- | --- | --- |
| 人工 | UAT | 15435、15436、15437 | 普通端点和可编辑端点各一组，端口复用 |
| 人工 | PRD | 15432、15433、15434 | 默认依次对应 SD、MD、YIMM |
| 人工 | PRD | 15432 | 兼容 MD 或 YIMM 旧方案，使用前先释放该端口 |
| Agent | UAT | 25435 | SD、MD、YIMM 共用 |
| Agent | PRD | 25432、25433、25434 | 依次对应 SD、MD、YIMM |

原始配置共 15 条，包含复用端口的备选方案。切换模块、环境或方案会保留已启动的连接。**运行中的隧道** 可以跨组查看和断开连接。AWS Unite 不启动 DBHub MCP，不读取数据库密码，也不提供单独的 Agent 命令行。

## 凭证与本机配置

- UAT 和 PRD 分别对应 `aws-sso-login.sh` 和 `aws-sso-login-prd.sh`。Python 调用 AWS CLI 完成登录、导出临时凭证和 STS 身份校验。刷新只替换目标 profile，在写入前备份已有内容，保留其他配置段。
- 默认凭证文件为 `~/.aws/credentials`，可通过 `AWS_SHARED_CREDENTIALS_FILE` 指定。备份为同目录的 `credentials.aws-unite.bak`，同样需要保密。登录使用临时配置，保留 `~/.aws/config`。
- 源码使用 `aws-unit-backend/config/connections.local.json`，打包版使用 EXE 旁的 `config/connections.local.json`。Git 只收录脱敏示例。新机器请按[配置指南](docs/guide/configuration.md)导入脚本或填写模板。
- 本机打包会复制已有的本地配置。对外分发前请从分发副本移除 `connections.local.json`，并保留 `_internal` 和配置模板。

## 工程结构

```text
aws-unite/
├─ aws-unit-front/            Vue 3、TypeScript、Vite、Element Plus
├─ aws-unit-backend/
│  ├─ desktop.py              pywebview 窗口、托盘、单实例和本机服务
│  ├─ app/                    FastAPI、登录、隧道管理和状态检测
│  ├─ config/                 连接配置与脱敏模板
│  └─ tests/                  离线测试
├─ docs/                      VitePress 使用和开发文档
└─ packaging/build.ps1        Windows 桌面打包
```

Vue 负责界面，pywebview 通过 WebView2 显示界面。桌面版使用随机回环端口和会话令牌。PyInstaller 以窗口模式打包，外部 AWS 命令在后台运行，SSO 授权时会打开浏览器。

## 从源码运行

在项目根目录的 PowerShell 中准备 Node.js、npm、uv 和 Python 3.12 环境。

```powershell
npm.cmd ci
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r aws-unit-backend/requirements-lock.txt
```

完成[连接配置](docs/guide/configuration.md)后，可直接运行桌面版。

```powershell
npm.cmd run build
.\.venv\Scripts\pythonw.exe aws-unit-backend/desktop.py
```

测试、打包和文档构建可分别执行。

```powershell
.\.venv\Scripts\python.exe -m pytest aws-unit-backend/tests -q
pwsh -NoProfile -File packaging/build.ps1
npm.cmd run docs:dev
```

文档开发服务器运行期间可在另一个终端执行 `npm.cmd run docs:build` 生成静态站点。

## 进一步阅读

[快速开始](docs/guide/start.md) · [登录与刷新凭证](docs/guide/credentials.md) · [连接和端口](docs/guide/connections.md) · [排查问题](docs/guide/troubleshooting.md) · [架构与生命周期](docs/development/architecture.md) · [开发、测试与打包](docs/development/building.md)
