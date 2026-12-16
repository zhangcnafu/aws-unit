# 前端实现

前端以 `aws-unit-front/src/main.ts` 为入口，使用 Vue 3 的组合式 API。`App.vue` 负责筛选和交互，`api.ts` 定义请求与响应类型。后端持有实际进程，界面根据最新响应渲染连接状态。

## 状态放在哪里

| 数据 | 来源 | 作用 |
| --- | --- | --- |
| `state.auth`、`state.routes` | 后端快照 | 卡片、角色、连接状态、客户端数量和错误 |
| `state.logs`、`state.deps` | 后端快照 | 活动记录和依赖检查结果 |
| `view`、`env`、`group` | Vue 的 `ref` | 当前项目入口、环境和方案，初始为 DpackWebNew 人工连接和 UAT |
| `selected`、`detailId`、`drawer` | Vue 的 `ref` | 已选 ID、正在查看的行和抽屉 |
| `offline`、`updating`、`clock` | 请求过程 | 离线提示、操作按钮禁用、凭证倒计时 |

`details` 通过 `detailId` 在最新的 `routes` 中查找记录。抽屉打开期间，如果连接从启动中变成已启动，抽屉也会更新。`ConnectionDetails.vue` 接收选中行、对应环境的凭证状态和离线标记。表格和详情使用 `routeDisplay.ts` 中的项目名称和状态规则。点击复制时，详情组件通知主界面复制本地地址。Element Plus 的 `ElDrawer` 承载详情、运行列表、配置、日志和帮助，`ElMessage` 显示短时反馈。

## 从筛选条件到连接范围

```text
state.routes
  ├─ 按 project、mode 和 env 过滤 → scope → 提取方案 → groups
  │                         └─ 按 group 过滤并按端口排序 → rows
  │                                                      └─ 活动行 → currentLive
  └─ 从全部记录提取活动行 → running
```

`view` 保存当前项目和模块。`matches()` 同时比较 `project` 和 `mode`，表格筛选和四个导航计数共用该判断。

`groups` 在 DpackWebNew 人工 UAT 中优先显示「可编辑端点」，仍可切换为「只读端点」。PRD 仅保留一组连接，隐藏方案选择框。切换范围后，若原方案已不适用，监听器会选取首个可用方案。另一个监听器清空 `selected`，避免把上个环境的 ID 带入下一次操作。

`running` 和 `currentLive` 都将启动中、已启动、检测中计入活动行。左侧计数可以大于当前表格的运行条数。用户从「运行中的隧道」选择某一行时，`focusRow()` 同步设置项目入口、环境和方案，必要时展开对应项目。

## 按钮如何调用后端 {#actions}

| 入口 | 请求 | 结果 |
| --- | --- | --- |
| 刷新状态、定时轮询 | `GET /api/state` | 读取当前快照，不触发 AWS 登录 |
| DpackWebNew → DBHub MCP | `GET /api/dbhub/dpackwebnew` | 独立页面每 2 秒刷新服务状态和本机配置，结合主快照的 Agent 端口展示隧道状态 |
| 启动、停止、重启、打开配置目录 | `POST /api/dbhub/dpackwebnew/{action}` | 使用 `start`、`stop`、`restart` 或 `open-folder`，仅托管进程允许停止和重启 |
| 凭证卡片的检测状态 | `POST /api/auth/{env}/check` | 用现有凭证调用 STS |
| 登录或重新登录 | `POST /api/auth/{env}/login` | 提交登录任务并等待浏览器授权 |
| 取消登录 | `POST /api/auth/{env}/cancel` | 请求结束当前环境的授权等待 |
| 行内连接、连接所选、一键连接 | `POST /api/tunnels/start` | 分别传一行、勾选行、当前组整表的 ID |
| 取消启动、断开、断开本组 | `POST /api/tunnels/stop` | 传对应行或 `currentLive` 中的 ID |
| 检测连接 | `POST /api/tunnels/check` | 传当前组 ID，后端校验后立即检查所有托管的活动隧道 |

以 **Agent 连接 → UAT → 一键连接 UAT** 为例，`operate('start', rows)` 提取当前行 ID。沿用原脚本导入规则时，请求体如下。手工配置的 ID 以当前快照为准。

```json
{ "ids": ["agent-UAT-25435-SD", "agent-UAT-25436-MD", "agent-UAT-25437-YIMM"] }
```

界面只提交 ID。目标主机、端口和 SSM 节点由后端查找。请求成功时可能仍显示 **启动中**，后续通过快照观察监听和客户端状态。对应处理见[后端启动流程](./backend.md#start)。

## 请求与轮询时序

1. `onMounted` 立即调用 `refresh()`，再设置 1.8 秒轮询。`onUnmounted` 清除定时器。
2. `api.ts` 为请求添加 `X-Unite` 和 15 秒 HTTP 超时。授权和转发由后端线程异步执行，因此 15 秒限制的是一次 HTTP 请求。
3. 发起操作时设置 `updating`，避免此时发起普通轮询。每次请求取得递增的 `seq`，只允许最新序号的响应替换快照。
4. 状态请求失败时保留上次数据，标记 **服务离线** 并禁用依赖服务的操作。后续轮询成功会解除离线状态。操作失败则读取响应的 `detail` 并显示提示。

`remaining()` 根据后端返回的 `expires` 和最近一次刷新时间计算剩余分钟数。只有上次检测时间时，界面显示 `checked`，不推测过期时间。

## 增加一个状态字段

例如要在界面显示某条隧道的启动时间，可沿着现有 `started` 字段追踪。`Manager` 在创建隧道进程时记录时间，`Route.started` 声明为 `number | null`，详情抽屉将秒时间戳乘以 1000 后交给 `Date`。断开后后端清空该值。新增字段时要同时考虑初始值、成功、失败和清理四种情况。
