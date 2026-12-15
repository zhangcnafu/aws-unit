# 架构与生命周期

一个 Windows 桌面程序承载前端和后端。日常使用只需启动 EXE，开发时可以单独运行 Vue 和 FastAPI。

## 代码放在哪里

| 路径 | 职责 |
| --- | --- |
| `aws-unit-front/src/App.vue` | 凭证卡片、环境与方案选择、连接表格、活动日志 |
| `aws-unit-front/src/api.ts` | 本地接口请求、会话令牌和类型定义 |
| `aws-unit-backend/desktop.py` | pywebview、WebView2、单实例、托盘和服务生命周期 |
| `aws-unit-backend/app/main.py` | FastAPI、静态资源、本机访问校验和日志 |
| `aws-unit-backend/app/catalog.py` | 配置模型和现有脚本导入 |
| `aws-unit-backend/app/services/credentials.py` | SSO、STS、临时凭证导出和凭证文件更新 |
| `aws-unit-backend/app/services/manager.py` | 凭证任务、隧道队列、状态快照和批量操作 |
| `aws-unit-backend/app/services/processes.py` | SSM 进程、Windows Job Object 和 TCP 检测 |

## Vue 和 pywebview 如何配合

1. Python 入口通过 Windows 命名事件检查已有实例。再次启动会请求原实例恢复窗口。
2. 读取连接配置，在 `127.0.0.1` 分配随机端口，启动 Uvicorn。FastAPI 同时提供 Vue 构建产物和本机接口。
3. pywebview 创建 WebView2 窗口。Vue 在这个窗口里渲染，使用同源 HTTP 调用 Python。
4. 首次打开时，界面从 URL 片段获取本次会话令牌，写入 sessionStorage 后清除片段。后端校验 Host、Origin 和 API 请求的 `X-Unite` 请求头。
5. 点击关闭会隐藏窗口，托盘继续运行。通过托盘退出时关闭本地服务并停止托管隧道。

## 本地接口

| 方法与路径 | 作用 |
| --- | --- |
| `GET /api/state` | 读取凭证、隧道、最近活动和依赖状态 |
| `POST /api/auth/{env}/check` | 校验指定环境的现有身份 |
| `POST /api/auth/{env}/login` | 提交登录和凭证刷新任务 |
| `POST /api/auth/{env}/cancel` | 终止当前环境等待浏览器授权的登录进程，进入刷新阶段后返回 409 |
| `POST /api/tunnels/start` | 以 `ids` 数组指定同一模块、环境和方案内的连接 |
| `POST /api/tunnels/stop` | 取消或停止所选连接 |
| `POST /api/tunnels/check` | 校验传入的连接 ID，并立即检查所有活动隧道 |

登录和启动任务在后台执行，界面约每 1.8 秒获取一次状态。API 不返回临时访问密钥或会话令牌。Agent 连接通过同一套界面和服务运行，无需独立的 Agent API。

## 进程与状态

启动前检查端口并预留任务，验证目标 profile 后才调用 `aws ssm start-session`。通过 `AWS-StartPortForwardingSessionToRemoteHost` 指定远程地址、远程端口和本地端口。每条转发对应一个 Windows Job Object，关闭时清理该任务中的进程。

约每 1.5 秒检查活动进程和 TCP 状态，按进程树归属识别监听端口及已建立的连接。检测不向数据库发送 SQL。批量操作保留各行的结果，失败的行可以单独重试。

窗口使用 PyInstaller 的 `--windowed` 模式，AWS 子进程使用 `CREATE_NO_WINDOW`。SSO 授权使用系统浏览器。开发者手动启动的 PowerShell、Vite 和 Uvicorn 仍会在终端显示输出。
