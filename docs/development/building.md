# 开发、测试与打包

以下命令在项目根目录的 PowerShell 中执行。桌面开发需要 Windows、WebView2、Python 3.12、uv、Node.js 22.12+ 和 npm。打包脚本使用 PowerShell 7。

## 准备环境

```powershell
npm.cmd ci
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r aws-unit-backend/requirements-lock.txt
```

前端和 VitePress 使用根目录的 npm 工作区及锁文件。后端依赖声明在 `aws-unit-backend/pyproject.toml`，锁文件还包含测试和打包工具。启动服务前请先[生成本机配置](../guide/configuration.md)。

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

## 打包与交付

先关闭已有桌面实例，再运行构建。脚本会重新生成 `dist\AWS-Unite`。如其中的本地配置与源码配置不同，构建会停止，请先备份并核对两个文件。

```powershell
pwsh -NoProfile -File packaging/build.ps1
```

输出目录中有 `AWS-Unite.exe`、`_internal` 和 `config`。本机有连接配置时会一并复制。请保留完整目录，向其他人分发前在副本中移除 `config\connections.local.json`，由使用者按授权自行配置。

可以在已有本机配置、应用已退出的条件下做隐藏窗口启动检查。

```powershell
$process = Start-Process -FilePath '.\dist\AWS-Unite\AWS-Unite.exe' -ArgumentList '--smoke-test' -WindowStyle Hidden -Wait -PassThru
$process.ExitCode
```

返回 0 表示 WebView2 中的前端已向本机服务发出通过验证的状态请求。1 表示启动异常，可查看日志目录中的 `startup-test.log`。2 表示未收到状态请求。3 表示已有实例。检查过程不会登录 AWS 或建立隧道。

## 维护 VitePress

文档位于根目录 `docs/`，首页由 `docs/index.md` 配置。导航和侧边栏在 `docs/.vitepress/config.mts` 中维护。

| 命令 | 用途 |
| --- | --- |
| `npm.cmd run docs:dev` | 本地预览与热更新 |
| `npm.cmd run docs:build` | 生成静态站点到 `docs/.vitepress/dist` |
| `npm.cmd run docs:preview` | 预览已构建的站点 |
