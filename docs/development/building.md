# 开发、测试与打包

以下命令在项目根目录的 PowerShell 中执行。桌面开发需要 Windows、WebView2、Python 3.12、uv、Node.js 22.12+ 和 npm。打包脚本使用 PowerShell 7。

## 准备环境

```powershell
npm.cmd ci
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r aws-unit-backend/requirements-lock.txt
```

前端和 VitePress 使用根目录的 npm 工作区及锁文件。后端依赖声明在 `aws-unit-backend/pyproject.toml`，锁文件还包含测试和打包工具。启动服务前请先[生成本机配置](../guide/configuration.md)。

## 准备 DBHub 运行环境 {#dbhub-runtime}

开发 DBHub 功能时，在 Windows x64 上执行一次以下命令。正式打包会自动执行同一步骤。

```powershell
pwsh -NoProfile -File packaging/dbhub/prepare-runtime.ps1
```

1. 脚本优先复用 SHA-256 一致的本机或缓存文件。缺少匹配文件时下载 Node.js 24.22.2 的 Windows x64 可执行文件和许可证并校验。
2. 按 `packaging/dbhub/package-lock.json` 在 `build/runtime/dbhub` 单独安装 DBHub 1.7.0 及生产依赖。首次安装需要访问 npm 仓库。缓存有效且锁文件未变化时跳过安装。
3. `build/runtime/versions.json` 记录版本号及依赖锁文件摘要。升级 Node.js 时同时更新 `package.json` 的版本和脚本校验值。升级 DBHub 时更新独立依赖锁，并重新验证启动和重启。
4. 在 `aws-unit-backend/config/dbhub/DpackWebNew/` 准备本地 `.env`。可复制同目录的 `.env.example` 并填写实际值。源码和桌面版均不依赖全局 dbhub 命令。

该命令不会生成 EXE、ZIP 或版本标签。如果运行依赖损坏，请退出托管的服务，移走 `build/runtime` 并重新运行准备脚本。

## 前后端分开调试

终端一启动 FastAPI。

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:development --factory --app-dir aws-unit-backend --host 127.0.0.1 --port 8765
```

终端二启动 Vue。

```powershell
npm.cmd run dev
```

访问 `http://127.0.0.1:5173`。Vite 将 `/api` 请求代理到 `127.0.0.1:8765`。开发模式使用固定的调试令牌，只在本机使用。若加载真实配置，点击登录和连接仍会执行真实操作。调试完成后停止两个服务。

## 从源码打开桌面窗口

```powershell
npm.cmd run build
.\.venv\Scripts\pythonw.exe aws-unit-backend/desktop.py
```

此方式会自行启动本机服务。前端代码修改后需要重新构建，重启窗口前请先从托盘退出。

## 离线测试

```powershell
.\.venv\Scripts\python.exe -m pytest aws-unit-backend/tests -q
```

测试使用示例配置、临时凭证文件和本机 TCP 监听进程。覆盖身份不匹配、保留其他凭证段、接口访问限制、端口冲突、启动、客户端接入与进程清理。实际环境的 SSO 和 SSM 可用性需要在有权限的环境中单独验证。

涉及桌面窗口、托盘或子进程的改动，请结合[桌面验收清单](./desktop.md#acceptance)检查。启动检查只验证界面与本机服务之间的请求，无法验证浏览器授权或隧道启动时是否出现终端窗口。

## 打包与交付

正式构建要求源码、脚本和文档均已提交。`connections.local.json`、日志和构建目录由 Git 忽略，不需要提交。构建期间请避免修改代码或切换提交。脚本不会自动执行 commit 或 push。

```powershell
pwsh -NoProfile -File packaging/build.ps1
```

打包中间文件放在 `build/`，其中 [AWS-Unite.spec](./structure.md) 由 PyInstaller 自动生成。分发时只需使用 `dist/` 下对应版本的 ZIP 或完整程序目录。

### 版本和 Git 标签

使用 `v0.0.1`、`v0.0.2` 这样的版本名。没有版本标签时默认从 `v0.0.1` 开始，每次递增已有本地正式版本的修订号。已经生成的版本目录和 ZIP 也会参与版本选择，避免覆盖。

按语义化版本的惯例，修复递增修订号，兼容的新功能可递增次版本号，不兼容的变更可递增主版本号。功能发布时可显式指定版本。

```powershell
pwsh -NoProfile -File packaging/build.ps1 -Version v0.1.0
```

标签在产物生成成功后创建，使用 annotated tag，指向构建前确认的当前提交。脚本再次检查构建期间的 Git 状态。版本已存在时停止，不覆盖旧标签或旧 ZIP。

标签仅保存在本地。要在其他电脑构建，应先自行同步所需标签。工作目录包含未提交改动时，提交后重新运行打包命令。

### 目录和 ZIP 内容

程序目录为 `dist/AWS-Unite-v0.0.1/`，压缩包为 `dist/AWS-Unite-v0.0.1.zip`。ZIP 内直接包含 EXE、`_internal`、`runtime`、`config` 和 `release.json`，没有额外的外层文件夹。解压时请选择单独的使用目录。

| 内容 | 构建行为 |
| --- | --- |
| `runtime/` | 携带 Node.js、许可证、DBHub 依赖目录和版本文件 |
| `config/connections.local.json` | 源码目录存在时复制，始终提供 `connections.example.json` |
| `config/dbhub/DpackWebNew/` | 从后端同名目录复制 `DBHub.toml`、`.env.example` 和存在的 `.env`，跳过备份文件 |
| `release.json` | 记录版本、提交、构建时间、`nodeVersion`、`dbhubVersion`、`includesLocalConfig` 和 `includesDbhubEnv` |

::: warning 密码文件
Git 跟踪了 `.env` 或项目密码文件未命中忽略规则时，脚本会停止。Git 标签不包含本地密码，但程序目录和 ZIP 可包含明文 `.env`，仅限向获授权人员分发。如需无密码版本，打包前把该文件暂存到仓库外的安全位置，确认 `includesDbhubEnv` 为 `false` 后再恢复。旧 ZIP 内容不会随新构建变化。
:::

构建成功后，完整打包会删除 `dist` 下旧的版本程序目录，包括 `AWS-Unite-v0.0.1`，并兼容清理旧式 `AWS-Unite-v.0.0.1` 和 `AWS-Unite` 目录。旧 ZIP 保留。请在独立的目录日常使用，避免下次打包清理运行日志和配置。

旧目录被占用时，脚本会提示退出对应实例，不会自动结束其他路径的应用。如果出现 DLL 拒绝访问，请确认该目录中的应用和 WebView2 已退出。

只需要生成 ZIP 时，可使用以下命令，保留 `dist` 中已有的程序目录。该模式也会创建本地标签。

```powershell
pwsh -NoProfile -File packaging/build.ps1 -ShareOnly
```

### 手动启动检查

配置好本机文件后，可以在独立的隐藏窗口检查启动流程。

```powershell
$process = Start-Process -FilePath '.\dist\AWS-Unite-v0.0.1\AWS-Unite.exe' -ArgumentList '--smoke-test' -WindowStyle Hidden -Wait -PassThru
$process.ExitCode
```

将路径中的版本替换为本次版本。返回 0 表示前端已向本机服务发出通过验证的状态请求。1 表示启动异常，可查看 EXE 同级的 `logs/activity.log` 和 `logs/startup-test.log`。2 表示未收到状态请求，3 表示另一个启动检查正在运行。启动检查不会登录 AWS 或建立隧道。

## 维护 VitePress

文档位于根目录 `docs/`，首页由 `docs/index.md` 配置。导航和侧边栏在 `docs/.vitepress/config.mts` 中维护。

| 命令 | 用途 |
| --- | --- |
| `npm.cmd run docs:dev` | 本地预览与热更新 |
| `npm.cmd run docs:build` | 生成静态站点到 `docs/.vitepress/dist` |
| `npm.cmd run docs:preview` | 预览已构建的站点 |
