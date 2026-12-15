# 配置与脚本导入

应用从本机 JSON 读取环境和连接定义。已有配置的机器无需再次导入。修改配置后，从托盘退出并重新打开应用。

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
.\.venv\Scripts\python.exe aws-unit-backend/app/catalog.py $uat $prd $agent
```

导入器读取以下文件的文本，不执行原脚本。

| 目录 | 文件 | 提取内容 |
| --- | --- | --- |
| UAT | `aws-sso-login.sh`、`*PSQL*.bat` | UAT 登录配置和人工端口 |
| PRD | `aws-sso-login-prd.sh`、`*PSQL*.bat` | PRD 登录配置和人工端口 |
| DBHub | `Start-DpackWebNew-*-DB-tunnel.cmd` | Agent 本地端口和目标 |

生成器针对现有 DpackWebNew 的命名、命令格式和 15 条转发定义编写。脚本中需要保留单行 `aws ssm start-session` 命令。导入成功会在源码配置目录生成本机文件。已有同名文件时会停止，请先备份并移出原文件。脚本有较大改动时可直接使用模板。

## 手动填写

把同目录的 `connections.example.json` 复制为 `connections.local.json`。模板里只有四条示例，账号和主机都是占位值。请使用经授权的配置替换。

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

每行的 `id` 必须唯一。`env` 填 `UAT` 或 `PRD`，`mode` 填 `human` 或 `agent`。`group` 决定批量操作范围，`name` 是表格显示名称。

`target` 是 SSM 托管节点 ID，`host` 和 `remote` 指定远程数据库主机与端口。`local` 是本地端口，范围为 1024 到 65535。同一时间每个本地端口只能对应一条转发。

本机配置包含内部地址和账号信息，已被 Git 忽略。不要在此文件填写 AWS 密钥、数据库密码或 DBHub 的 `.env` 内容。打包时会将源码目录中已有的 `connections.local.json` 复制到程序目录和 ZIP。解压后核对配置是否适用于目标环境。源码目录没有本机配置时，分发包只提供模板。版本标签只记录代码，本机配置不包含在 Git 标签中。详见[交付说明](../development/building.md)。
