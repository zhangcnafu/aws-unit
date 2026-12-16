# 后端实现与本地接口

`app/main.py` 负责 HTTP 请求和应用生命周期，`app/services/manager.py` 协调认证与隧道任务。`credentials.py` 处理认证命令和凭证文件，`processes.py` 管理单条隧道的进程和端口。

## 启动与数据模型

`load_manager()` 初始化日志，读取 `config/connections.local.json`，通过 Pydantic 校验后创建 `Manager`。配置不合法时终止启动，日志记录文件名和异常类型，避免把校验异常中的原始字段值写入日志。

| 模型 | 关键字段 | 设计含义 |
| --- | --- | --- |
| `Identity` | `source`、`profile`、`account`、`role`、`region`、`url` | `source` 用于 SSO 登录，`profile` 指向转发命令使用的凭证段 |
| `Route` | `id`、`project`、`env`、`mode`、`group`、`name`、`local`、`target`、`host`、`remote` | `env` 关联环境身份，`target` 指定 SSM 节点，`host` 和 `remote` 指定远程端点 |
| `Catalog` | `identities`、`routes` | 要求 UAT、PRD 使用独立 profile，连接 ID 唯一，登录入口使用 HTTPS |

`catalog.py` 也提供一次性导入功能。原始脚本的 `SSO_PROFILE` 和 `PROFILE` 分别映射到 `source`、`profile`。导入器跳过人工 PRD 中复用 15432 的 MD 和 YIMM 脚本，为 DpackWebNew 生成 15 条定义。传入 MIS / UAC 脚本目录时，核对两个环境的身份、校验 PRD 主机不同，再生成 4 条人工和 4 条 Agent 定义。每对连接共用远程目标，Agent 本地端口在人工端口上加 10000。旧配置未填 `project` 时默认归入 `dpackwebnew`，日常加载手工配置时没有固定条数要求。字段填写和导入命令见[配置与脚本导入](../guide/configuration.md)。

## 本地接口

`create_app()` 注册路由、异常处理和本机访问检查。`lifespan` 启动后台巡检线程，服务关闭时调用 `Manager.shutdown()`。

| 方法与路径 | 后端入口 | 处理内容 |
| --- | --- | --- |
| `GET /api/state` | `state()` | 返回 `auth`、`routes`、`logs`、`deps`、托管服务状态 `dbhub`，检查已知到期时间 |
| `GET /api/dbhub/dpackwebnew` | `DBHub.snapshot()` | 返回服务、依赖和数据源摘要 |
| `POST /api/dbhub/dpackwebnew/{action}` | `DBHub.snapshot(action)` | 支持 `start`、`stop`、`restart`、`open-folder`，命令、目录和端口均由后端决定 |
| `POST /api/shortcuts/{location}` | `create_shortcut()` | 用 `desktop` 或 `start-menu` 创建或更新当前用户的快捷方式，返回状态快照和 `notice` |
| `POST /api/auth/{env}/check` | `authenticate()` | 核对实际使用的 profile |
| `POST /api/auth/{env}/login` | `authenticate(login=True)` | 提交 SSO 登录和凭证刷新任务 |
| `POST /api/auth/{env}/cancel` | `cancel_login()` | 仅可取消等待授权的任务 |
| `POST /api/tunnels/start` | `connect()` | 校验范围，预留端口，异步启动 |
| `POST /api/tunnels/stop` | `disconnect()` | 取消待启动任务或关闭已托管进程 |
| `POST /api/tunnels/check` | `inspect()` | 检查全部活动隧道，记录一次手工检测 |

`{env}` 为 `UAT` 或 `PRD`。隧道接口接收 `{"ids": ["连接 ID"]}`，数组长度为 1 至 100。启动请求只接受同一项目、模块、环境和方案中的 ID。成功响应返回当前快照，后台任务的最终结果在后续快照体现。

| HTTP 状态 | 常见触发条件 |
| --- | --- |
| 400 | 请求包含未知连接 ID |
| 403 | Host、来源或应用会话校验失败 |
| 404 | 请求的动作不存在 |
| 409 | 任务冲突、跨组启动、已进入刷新阶段仍请求取消登录 |
| 422 | 请求体缺少 `ids`、数组为空或超出长度限制 |

异步任务失败时，页面从对应环境或连接的 `status` 和 `error` 获取结果。例如一组中某个端口已占用时，该行显示 **端口冲突**，其他可用行仍能启动。

## DBHub MCP 服务

`app/paths.py` 将 `BASE` 定位到源码的后端目录或打包版 EXE 所在目录。`services/dbhub.py` 从 `BASE/config/dbhub/DpackWebNew/DBHub.toml` 提取数据源 ID、本地端口、是否使用 DSN 和工具数量。只检查 `.env` 是否存在及修改时间。DBHub 自己在工作目录中加载变量。接口和日志不返回原始 TOML、DSN、密码或进程输出。

后端仅开放 `dpackwebnew`。启动前检查 8090 端口，在服务锁内防止重复创建。从源码的 `build/runtime` 或 EXE 同级的 `runtime` 加载 `node/node.exe`，执行 `dbhub/node_modules/@bytebase/dbhub/dist/index.js`。参数固定为 `--transport http --host 127.0.0.1 --port 8090 --config .\DBHub.toml`。隧道和 DBHub 共用 `ManagedProcess` 的隐藏窗口与 Windows Job 回收逻辑。

`restart` 先检查 TOML 结构和内置环境，检查失败则保留旧进程。检查通过后停止托管进程，再按原参数启动。该检查无法验证数据库密码。`open-folder` 只打开当前项目的配置目录。MIS / UAC 暂未启用，预留端口 8091。

后台巡检进程及 `GET /healthz`。进程存活且返回 200 和 `OK` 才显示已启动。未托管的端口只检测、不接管。离开页面时后台继续巡检，退出应用时只清理自身启动的进程。

## 凭证刷新与取消

```text
登录中 → 浏览器完成 SSO 授权 → 刷新中 → 临时凭证校验
  │                                     ↓
  └→ 取消中 → 已取消                备份并替换目标段
                                         ↓
                                  再次验证 → 有效
```

1. `authenticate()` 在锁内检查环境和任务状态，登记取消事件与工作线程。UAT 和 PRD 共用刷新互斥锁，同一时刻只允许一个环境刷新。
2. `Credentials._refresh()` 创建临时配置和空凭证文件。`aws_env()` 为子进程指定文件与区域，减少已有环境变量对身份选择的影响。
3. `login_sso()` 运行 `aws sso login`，等待浏览器回调。提前关闭网页后，用户可点取消。`cancel_login()` 设置取消事件，登录进程退出并被回收。开始导出凭证前，工作线程在同一把管理锁内再次检查取消事件，处理取消与授权同时完成的情况。
4. 进入 **刷新中** 后停止接受取消。`aws configure export-credentials` 导出临时凭证。程序检查有效期和字段格式，再用临时文件调用 `aws sts get-caller-identity`，核对账号以及角色名或对应的 SSO 保留角色名。
5. `replace_section()` 仅重建目标 profile。原文件非空时先保存 `.aws-unite.bak` 备份，再检查原文是否变化。`atomic_write()` 在同目录写临时文件并用 `os.replace` 替换正式文件。最后再用正式文件校验一次身份。

写入前身份校验失败时，原有凭证保持不变。写入后的第二次校验若失败，界面会报告错误，程序不会自动回滚。备份位置和恢复注意事项见[登录与刷新凭证](../guide/credentials.md)。

手动检测和隧道启动前的 `verify()` 直接检查目标 profile。检测过程中不刷新凭证。登录刷新成功后可显示到期时间，单独执行 STS 检测只返回身份信息。应用没有自动续期任务。

## 批量启动与取消 {#start}

`Manager` 使用 `RLock` 保护共享任务和状态。AWS 身份校验在后台线程执行，等待过程中仍可取消单条任务。

| 内存对象 | 用途 |
| --- | --- |
| `routes` | 按 ID 索引完整的连接定义 |
| `rows` | 界面数据，省略 SSM 节点 `target`，增加状态、客户端计数、错误和启动时间 |
| `pending` | 等待身份校验的任务。每次启动分配独立标记 |
| `active` | 已创建的 `Tunnel` 对象，进程可能仍在等待本地监听 |

以同时启动三个端口为例，`connect()` 先去重并跳过已运行和已排队的 ID。它检查同端口的托管任务和本地绑定情况，为可用行登记 `pending`。`_start()` 对整个批次校验一次身份，再逐条核对任务标记、再次检查端口并创建进程。

如果在身份校验期间先取消再重试，第一次任务的标记已失效。旧线程返回时会跳过这一行，避免重复启动。对已创建的进程，`disconnect()` 调用 `Tunnel.stop()` 并清空启动时间。

## 隧道与客户端检测 {#inspection}

`watch()` 约每 1.5 秒调用一次 `inspect()`。后端复制活动任务列表，读取一次本机 TCP 快照，再逐条核对对象是否仍属于当前任务。`Tunnel.status()` 先确认进程存活，再按父子进程 PID 和本地端口筛选套接字。

- 找到 `LISTEN` 后显示 **已启动**。同一端口上的 `ESTABLISHED` 数量用于客户端列，零表示仍在等待客户端。
- 进程尚在运行但未发现监听时显示 **启动中**。从启动起超过 45 秒仍无监听，或超过该时限后监听消失，会清理该任务并报告失败。
- 进程退出时记录失败。暂时无法读取 TCP 快照时显示 **检测中**，客户端数量保持未知。

每个端口只对其托管进程树计数。其他程序占用的相同端口不能证明当前隧道已启动。判断过程不连接数据库，也不执行 SQL。

## 超时与日志

| 等待项 | 当前值 | 所在位置 |
| --- | --- | --- |
| 浏览器登录授权 | 300 秒 | `credentials.py` 的 `login_sso()` |
| 凭证导出、STS 检测 | 每次默认 25 秒 | `credentials.py` 的 `invoke()` |
| 隧道监听就绪 | 45 秒 | `manager.py` 的 `inspect()` |
| 浏览器请求本机 API | 15 秒 | `src/api.ts` 的 `request()` |

这些时间由代码定义，当前 UAT、PRD 共用相同的默认值。`aws_failure()` 将常见的凭证失效、网络不可达、权限和插件错误转换为界面提示。`Manager.log()` 保存最近 200 条活动，同时写入 `logs/activity.log`，文件约 500 KB 时轮转，保留 3 份备份。界面与日志记录操作结果，凭证值不会写入状态快照。

`auth_step()` 记录凭证刷新失败的具体步骤，区分写入前和写入后的 STS 校验。`Manager.fail_auth()` 将简短提示保留在凭证卡片，另将步骤、退出码或超时上限、错误摘要写入活动日志和本机文件。取消登录仍按取消处理。

`services/diagnostics.py` 从 AWS CLI 的标准错误中提取单行摘要，过滤链接、常见凭证字段及授权码并限制长度。程序不记录导出凭证的标准输出、完整命令参数或原始异常堆栈。本机文件错误记录异常类型和可用的系统错误码。详见[登录失败排查](../guide/troubleshooting.md#login-diagnostics)。
