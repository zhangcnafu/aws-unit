# 目录与代码入口

项目根目录为 `D:\dev\YMH-Ohter\aws-unite\`。下文路径均相对于项目根目录，换到其他电脑后只需替换根路径。前端与后端各自维护依赖，根目录的 npm 工作区提供统一命令。

## 项目目录

```text
aws-unite/
├─ aws-unit-front/
│  ├─ index.html                 页面入口
│  ├─ src/
│  │  ├─ main.ts                 创建 Vue 应用、加载样式
│  │  ├─ App.vue                 主界面、交互、筛选和轮询
│  │  ├─ ConnectionDetails.vue   连接详情抽屉内容与字段标签
│  │  ├─ DBHubPage.vue          DpackWebNew 的 DBHub MCP 服务与数据源页面
│  │  ├─ routeDisplay.ts         项目、连接类型与状态显示规则
│  │  ├─ api.ts                  请求封装和 TypeScript 类型
│  │  └─ style.css               布局、按钮、表格和状态配色
│  ├─ vite.config.ts             开发端口和 /api 代理
│  ├─ tsconfig.json              TypeScript 配置
│  └─ package.json               前端依赖及构建命令
├─ aws-unit-backend/
│  ├─ desktop.py                 桌面入口、窗口与托盘
│  ├─ app/
│  │  ├─ main.py                 应用工厂、路由、中间件、日志
│  │  ├─ paths.py                源码与桌面版的资源和运行环境路径
│  │  ├─ catalog.py              配置模型、校验与脚本导入
│  │  └─ services/
│  │     ├─ credentials.py       SSO、STS 和凭证写入
│  │     ├─ dbhub.py             DBHub 配置摘要、启停与 HTTP 健康检查
│  │     ├─ diagnostics.py       登录错误摘要与敏感字段过滤
│  │     ├─ manager.py           任务、批量操作和状态管理
│  │     ├─ processes.py         隧道进程、端口与 TCP 检查
│  │     └─ shortcuts.py         当前用户的桌面与开始菜单快捷方式
│  ├─ config/
│  │  ├─ dbhub/DpackWebNew/      DBHub.toml、.env.example 和本机 .env
│  │  ├─ connections.example.json  脱敏示例
│  │  └─ connections.local.json    本机文件，Git 忽略
│  ├─ tests/                     应用与 DBHub 本机测试
│  ├─ pyproject.toml             Python 依赖声明与测试设置
│  └─ requirements-lock.txt      锁定的依赖版本
├─ docs/
│  ├─ .vitepress/
│  │  ├─ config.mts              导航、侧边栏与搜索
│  │  └─ components/             文档中的交互示例
│  ├─ index.md                   文档首页
│  ├─ guide/                     使用指南
│  └─ development/               开发指南
├─ build/                        桌面打包中间文件，Git 忽略
│  ├─ AWS-Unite.spec             PyInstaller 自动生成的打包配置
│  ├─ unite.ico                  桌面程序图标
│  ├─ runtime/                   内置 Node.js、DBHub 与版本信息
│  └─ distribution/              打包暂存目录
├─ dist/                         版本化的程序目录和 ZIP
├─ packaging/
│  ├─ dbhub/                     prepare-runtime.ps1 和独立的 npm 依赖锁
│  └─ build.ps1                  编译、打包、版本和 Git 标签
├─ package.json                  npm 工作区及统一命令
├─ package-lock.json             前端和文档依赖锁文件
├─ README.md                     项目概览和启动说明
└─ .gitignore                    本机配置、日志和生成物排除规则
```

## 从需求定位文件

| 想修改的行为 | 从哪里开始 | 同时检查 |
| --- | --- | --- |
| 凭证按钮、表格列、日志抽屉 | `src/App.vue` | `api.ts` 中的响应类型和 `style.css` |
| 新增一项转发 | 本机 `connections.local.json` 的 `routes` | `catalog.py` 的规则、同端口方案和[端口表](../guide/connections.md) |
| 新增状态字段 | `Manager.state()` | `api.ts`、`App.vue` 和相应测试 |
| 登录超时、错误提示或凭证备份 | `credentials.py` | `Manager._authenticate()` 和登录取消测试 |
| 隧道重复启动、取消或进程退出 | `manager.py` 的 `connect()`、`disconnect()` | `processes.py` 的 `Tunnel` |
| 窗口关闭、托盘菜单或重复启动 | `desktop.py` | `Manager.shutdown()` 和[桌面验收清单](./desktop.md#acceptance) |
| ZIP 内容、版本号和目录清理 | `packaging/build.ps1` | `app/main.py` 的桌面资源路径和[交付说明](./building.md) |

## 设计分层与实际文件

页面布局、凭证卡片、连接表格和抽屉开关集中在 `App.vue`。连接详情由 `ConnectionDetails.vue` 展示。独立的 `DBHubPage.vue` 显示运行环境、项目配置和数据源。页面共用 `routeDisplay.ts` 中的状态规则，请求与类型集中在 `api.ts`。

后端的 API 路由在 `app/main.py`，`Identity`、`Route`、`Catalog` 三个模型在 `app/catalog.py`。隧道的批量调度由 `Manager` 负责，单个进程的启停由 `Tunnel` 负责。这两处是排查隧道行为的入口。

## `build/AWS-Unite.spec` 有什么用？

运行 `packaging/build.ps1` 时，脚本将 `aws-unit-backend/desktop.py` 和打包参数传给 PyInstaller。脚本通过 `--specpath` 将生成位置指定为 `build/`。PyInstaller 先生成 `build/AWS-Unite.spec`，再按其中的配置构建桌面程序。文件里记录了程序入口、前端静态资源、图标、需要额外收集的模块和无控制台窗口设置。

打包结束后可以删除这个文件，已打包的程序运行时不需要它，也无需随 ZIP 分发。`.gitignore` 已通过 `*.spec` 忽略它。下次打包会重新生成并覆盖同名文件，修改打包参数请编辑 `packaging/build.ps1` 中的 `$options`。

## 三个构建目录的区别

| 目录 | 生成方式 | 用途 |
| --- | --- | --- |
| `aws-unit-front/dist/` | `npm run build` | Vue 静态资源，供源码桌面模式和 PyInstaller 使用 |
| `docs/.vitepress/dist/` | `npm run docs:build` | 独立文档站点 |
| 根目录 `dist/` | `packaging/build.ps1` | 版本化的 Windows 程序目录和 ZIP |

`build/distribution/` 是桌面打包的临时工作目录。日常使用请将 ZIP 解压到独立目录。完整打包会清理旧版本程序目录，具体规则见[开发、测试与打包](./building.md)。
