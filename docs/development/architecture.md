# 项目技术方案

AWS Unite 在一个 Windows 桌面窗口里管理 AWS 临时凭证、数据库端口转发和 DpackWebNew 的 DBHub MCP 服务。数据库名、密码和 SQL 操作由各客户端或 DBHub 管理。

## 从一次连接看整体架构

假设使用者在 **DpackWebNew → Agent 连接 → UAT** 中点了 **一键连接 UAT**。界面会提交 SD、MD、YIMM 三条转发定义，分别监听 `25435`、`25436`、`25437`。下图以 SD 为例。下面两条路径分别展示操作请求和数据库流量经过的位置。

```text
操作请求
  WebView2 中的 Vue 界面
    ↓ 本机 HTTP /api
  FastAPI → Manager → AWS CLI → STS 校验身份
                         └────→ SSM 启动转发会话
  Manager ← psutil 检查进程、监听端口和 TCP 连接
    ↓ 状态快照
  Vue 更新凭证卡片、连接表格和活动日志

数据库流量
  DBHub → 127.0.0.1:25435 → Session Manager Plugin
       → SSM 托管节点 → 配置指定的数据库端点
```

数据库流量不经过 FastAPI。界面看到的是本地 TCP 连接数量，数据库认证是否成功要看客户端。人工连接采用相同的转发方式，使用另一组端口。MIS 和 UAC 在两个模块中均可独立启停，UAT 共用远程端点，PRD 各有独立端点。DpackWebNew 的 DBHub MCP 使用当前用户已有的配置，按需从独立页面启动。客户端直接访问本机 8090 端口。

## 技术选型与分工

| 部分 | 技术 | 在本项目中的职责 |
| --- | --- | --- |
| 交互界面 | Vue 3、TypeScript、Vite | 渲染凭证和连接状态，用类型描述接口数据，构建静态资源 |
| 组件与图标 | Element Plus、Lucide、CSS | 抽屉、操作反馈、图标、表格和布局 |
| 本机服务 | Python、FastAPI、Uvicorn、Pydantic | 提供本机接口，校验配置和请求，协调登录与隧道任务 |
| 桌面窗口 | pywebview、WebView2 | Python 创建原生窗口，WebView2 加载 Vue 页面 |
| 系统集成 | pystray、Pillow、pywin32、psutil | 托盘图标、单实例、进程清理和 TCP 状态检测 |
| AWS 访问 | AWS CLI v2、Session Manager Plugin | 完成浏览器授权、凭证导出、身份验证和端口转发 |
| DBHub MCP | 内置 Node.js 24.22.2、DBHub 1.7.0 | 从项目配置目录启动 HTTP 服务，由客户端直接访问本机 8090 端口 |
| 文档与分发 | VitePress、PyInstaller | 构建文档站点，将桌面入口、前端资源和 Python 依赖打包 |

原登录脚本的环境参数和转发命令通过[脚本导入器](../guide/configuration.md)生成 JSON。日常运行由 Python 直接调用 AWS CLI，使用者无需再打开多个脚本窗口，也无需为刷新凭证单独安装 Git Bash、`jq` 或 `awk`。

## 开发与交付 {#runtime}

| 项目 | 前后端分开调试 | Windows 桌面版 |
| --- | --- | --- |
| 入口 | Vite 与 Uvicorn 分别启动 | 双击 `AWS-Unite.exe` |
| 界面 | 浏览器访问 `127.0.0.1:5173` | pywebview 创建 WebView2 窗口 |
| API | Vite 代理 `/api` 到 `127.0.0.1:8765` | Uvicorn 使用随机回环端口，同源提供界面和 API |
| 前端资源 | Vite 开发服务器 | PyInstaller 内置 Vue 构建产物 |
| DBHub 运行环境 | 根目录 `build/runtime/` | EXE 同级的 `runtime/` |
| 退出 | 分别停止两个开发服务 | 关闭窗口收起到托盘，选择「退出」结束应用 |

桌面版随包携带 Python 运行环境和已构建的界面。运行电脑仍需 WebView2、AWS CLI v2 和 Session Manager Plugin。桌面服务使用的随机端口与固定的数据库转发端口相互独立。

## 哪些数据归谁管理

| 数据 | 保存位置 | 生命周期 |
| --- | --- | --- |
| 环境与转发定义 | `config/connections.local.json` | 启动时读取，修改后重启。打包时若文件存在，会随 ZIP 分发 |
| DBHub 数据源与密码 | `config/dbhub/DpackWebNew/` | 修改后在项目页重启 DBHub。真实 `.env` 由 Git 忽略，打包时若存在会随 ZIP 分发 |
| 临时凭证 | 默认 `~/.aws/credentials` | 手动刷新指定 profile，所有项目共享同一环境的凭证 |
| 任务与客户端计数 | `Manager` 内存 | 当前进程持有，切换页面不会停止任务 |
| 活动记录 | 内存与 `logs/activity.log` | 界面保留最近 200 条，文件按大小轮转 |

## 按开发任务阅读

- 第一次接手项目，先看[目录与代码入口](./structure.md)和[界面与功能设计](./design.md)。
- 排查一次点击为何没有得到预期结果，从[前端请求](./frontend.md)跟到[后端接口及任务状态](./backend.md)。
- 处理窗口、托盘、终端闪现或退出清理，查看[桌面窗口与进程管理](./desktop.md)。
- 安装环境、运行测试或交付 ZIP，查看[开发、测试与打包](./building.md)。
