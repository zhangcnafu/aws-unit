# 配置与脚本导入

应用从本机 JSON 读取环境和连接定义。旧版配置仍可读取，缺少 `project` 的连接归入 DpackWebNew。加载旧配置时会跳过 DpackWebNew 人工 PRD 中复用 15432 的 MD 和 YIMM 旧方案，保留 SD。程序不会自动改写旧文件。需要新端口时，请使用新版分发配置或按下文重新导入，保留原来的自定义项。修改后从托盘退出并重新打开应用。

| 运行方式 | 配置文件 |
| --- | --- |
| 从源码运行 | `aws-unit-backend/config/connections.local.json` |
| 从 EXE 运行 | EXE 同级的 `config/connections.local.json` |

## 从现有脚本生成

先完成[开发环境准备](../development/building.md)，在项目根目录打开 PowerShell。把示例中的 AWS 根目录替换为本机位置。

```powershell
$awsRoot = 'D:\示例路径\AWS'
$uat = Join-Path $awsRoot '新系统uat测试环境相关'
$prd = Join-Path $awsRoot '新系统正式环境相关\PROD脚本'
$agent = Join-Path $HOME '.config\dbhub'
$misUac = Join-Path $awsRoot '新系统UAC与MI相关'
.\.venv\Scripts\python.exe aws-unit-backend/app/catalog.py $uat $prd $agent $misUac
```

这里的 `$agent` 指向旧的转发脚本目录，仅在导入时使用。运行 DBHub 时读取的是[项目配置目录](./dbhub.md)。导入器读取以下文件的文本，不执行原脚本。

| 目录 | 文件 | 提取内容 |
| --- | --- | --- |
| UAT | `aws-sso-login.sh`、`*PSQL*.bat` | UAT 登录配置和人工端口 |
| PRD | `aws-sso-login-prd.sh`、`*PSQL*.bat` | PRD 登录配置和人工端口 |
| DBHub | `Start-DpackWebNew-*-DB-tunnel.cmd` | PRD 三个端口，UAT 从一条共用脚本生成三条转发 |
| MIS / UAC | `aws-sso-login-stg.sh`、`aws-sso-login-prd.sh` | 核对两个环境的身份与 DpackWebNew 一致 |
| MIS / UAC | STG 的一份 PSQL 脚本和 PRD 的 MIS、UAC 两份 PSQL 脚本 | 提取 SSM 节点、RDS 和远端端口，按系统为人工和 Agent 分配独立端口 |

四个目录一起导入会生成 23 条定义。仅使用 DpackWebNew 时可省略最后一个参数，生成 15 条。脚本需保留单行 `aws ssm start-session` 命令。若两套项目登录配置不一致，或 MIS 与 UAC 的 PRD 主机相同，导入会停止。端口分配见[对照表](./connections.md)。

导入器只新建文件。请先将旧的 `connections.local.json` 备份为 `connections.previous.local.json`，移出原文件后再导入。原始脚本和 DBHub 的 TOML 均不会被修改。

## 手动填写

把同目录的 `connections.example.json` 复制为 `connections.local.json`。模板提供完整的 23 条端口定义，账号、角色、SSM 节点和主机等均为占位值。请使用经授权的配置替换。

### 环境 identities

`UAT` 和 `PRD` 各有一份配置。

| 字段 | 原脚本变量 | 含义 |
| --- | --- | --- |
| source | SSO_PROFILE | 登录时使用的临时配置名 |
| profile | PROFILE | 要更新的凭证段名，两个环境必须不同 |
| account | SSO_ACCOUNT_ID | 12 位 AWS 账号，使用字符串保留前导零 |
| role | SSO_ROLE_NAME | 用于登录和身份校验的角色 |
| region | SSO_REGION | 登录和 SSM 命令使用的区域 |
| url | SSO_START_URL | 经确认的 HTTPS 登录入口 |

### 连接 routes

每行的 `id` 必须唯一。`project` 填 `dpackwebnew` 或 `mis-uac`，两者的 `mode` 都支持 `human` 与 `agent`。`env` 填 `UAT` 或 `PRD`，STG 对应 UAT。同一项目、模块、环境和 `group` 构成一组，`name` 是表格显示名称。

`target` 是 SSM 托管节点 ID，`host` 和 `remote` 指定远程数据库主机与端口。`local` 是本地端口，范围为 1024 到 65535。同一时间每个本地端口只能对应一条转发。

`connections.local.json` 包含内部地址和账号信息，已被 Git 忽略。不要在此文件填写 AWS 密钥、数据库密码或 DBHub 的 `.env` 内容。打包时会将源码目录中已有的 `connections.local.json` 复制到程序目录和 ZIP。缺少此文件时请根据连接模板准备配置。DBHub 的真实 `.env` 单独判断，存在时也会随包分发。两份本机文件均不包含在 Git 标签中。详见[交付说明](../development/building.md)。
