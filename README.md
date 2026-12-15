# AWS Unite

在一个 Windows 桌面窗口里管理 UAT 和 PRD 的 AWS SSO 临时凭证，以及数据库的 SSM 本地端口转发。人工连接供数据库客户端使用，Agent 连接供 DBHub 等客户端使用。两个模块都由人点击操作，共用各环境的 AWS 凭证，使用独立的本地端口。

## 打开与使用

1. 安装 WebView2 Runtime、AWS CLI v2 和 Session Manager Plugin。确保后两个程序已加入 PATH。
2. 保留完整的 `dist\AWS-Unite` 目录。确认同级 `config\connections.local.json` 已配置后，双击 `AWS-Unite.exe`。启动时只加载本机配置，不会自动登录、刷新凭证或连接数据库。
3. 在 UAT 或 PRD 卡片上点 **检测状态**。凭证无效时，点 **登录 / 刷新凭证**，在浏览器中完成 SSO 授权。若提前关闭了授权页，点 **取消登录**，再点 **重新登录**。已显示 **登录失败** 时可直接重试。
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
- 本机配置和日志由 Git 忽略。给其他人使用时，请发送构建生成的 `dist\AWS-Unite-share.zip`，里面只包含程序和配置模板。

## 查看本地日志

双击 EXE 后，程序会在 EXE 所在目录创建 `logs\activity.log`。例如，在本机运行打包版时，查看 `dist\AWS-Unite\logs\activity.log`。从源码启动时，查看 `aws-unit-backend\logs\activity.log`。

文件按时间记录应用启动、凭证操作、隧道状态变化和错误。单个文件约 500 KB，最多保留 3 份轮转备份。请将程序解压到当前用户有写入权限的目录。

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
npm ci
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r aws-unit-backend/requirements-lock.txt
```

完成[连接配置](docs/guide/configuration.md)后，可直接运行桌面版。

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

打包会把 Python 后端、Python 运行环境和构建后的 Vue 界面整合为可分发的桌面程序。使用者双击 EXE 即可打开界面，无需安装 Python、Node.js，也无需手动启动前后端服务。运行电脑仍需安装 WebView2 Runtime、AWS CLI v2 和 Session Manager Plugin。

完成上面的开发环境准备和连接配置后，先从托盘退出已运行的应用，再执行打包命令。脚本会自动构建前端并生成桌面程序。

```powershell
pwsh -NoProfile -File packaging/build.ps1
```

打包产物位于以下目录。

```text
dist/
├─ AWS-Unite-share.zip       可直接分发的压缩包
└─ AWS-Unite/
   ├─ AWS-Unite.exe          双击启动，使用图形窗口模式
   ├─ _internal/             运行所需的依赖与前端资源
   └─ config/
      └─ connections.example.json
```

**分发时发送 `dist\AWS-Unite-share.zip` 即可。** 脚本会将完整的 `AWS-Unite` 程序文件夹和配置模板打包，排除本机配置、日志和快捷方式。收件人解压后，先按[配置指南](docs/guide/configuration.md)准备 `config\connections.local.json`，再双击 `AWS-Unite.exe`。

请完整保留文件夹中的 `_internal`、`config` 等内容。单独发送 `AWS-Unite.exe` 无法运行。对方电脑仍需安装 WebView2 Runtime、AWS CLI v2 和 Session Manager Plugin，并使用自己的 AWS 账号完成 SSO 授权。

每次完整打包都会重建 `dist\AWS-Unite`，清除该目录中的旧日志和本机配置。请将 ZIP 解压到单独的日常使用目录，在那里配置和运行程序。只生成 ZIP 时，可运行 `pwsh -NoProfile -File packaging/build.ps1 -ShareOnly`。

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

[快速开始](docs/guide/start.md) · [登录与刷新凭证](docs/guide/credentials.md) · [连接和端口](docs/guide/connections.md) · [排查问题](docs/guide/troubleshooting.md) · [架构与生命周期](docs/development/architecture.md) · [开发、测试与打包](docs/development/building.md)
