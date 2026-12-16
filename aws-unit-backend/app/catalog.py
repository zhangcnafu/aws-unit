"""Read only declarative fields from local scripts. Never execute shell scripts."""
import json
import re
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field, model_validator, HttpUrl


class Identity(BaseModel):
    source: str = Field(pattern=r"^[\w.-]+$")
    profile: str = Field(pattern=r"^[\w.-]+$")
    account: str = Field(pattern=r"^\d{12}$")
    role: str = Field(pattern=r"^[\w+=,.@-]+$")
    region: str = Field(pattern=r"^[a-z0-9-]+$")
    url: HttpUrl


class Route(BaseModel):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    project: Literal["dpackwebnew", "mis-uac"] = "dpackwebnew"
    env: str = Field(pattern="^(UAT|PRD)$")
    mode: str = Field(pattern="^(human|agent)$")
    group: str
    name: str
    local: int = Field(ge=1024, le=65535)
    remote: int = Field(ge=1, le=65535)
    target: str = Field(pattern="^(i|mi)-[a-z0-9]+$")
    host: str = Field(pattern=r"^[A-Za-z0-9.-]+$")


class Catalog(BaseModel):
    identities: dict[str, Identity]
    routes: list[Route]

    @model_validator(mode="after")
    def check(self):
        for route in self.routes:
            if (route.project == "dpackwebnew" and route.mode == "human"
                    and route.env == "UAT" and route.group == "普通端点"):
                route.group = "只读端点"
        # Older distributions also mapped MD and YIMM to SD's production port.
        self.routes = [r for r in self.routes if not (
            r.project == "dpackwebnew" and r.mode == "human" and r.env == "PRD"
            and r.local == 15432 and r.group in {"旧端口 · MD", "旧端口 · YIMM"}
        )]
        if set(self.identities) != {"UAT", "PRD"} or len({x.profile for x in self.identities.values()}) != 2:
            raise ValueError("需要两个独立的环境配置")
        if len({x.id for x in self.routes}) != len(self.routes):
            raise ValueError("连接 ID 重复")
        if len({(r.project, r.mode, r.env, r.group, r.local) for r in self.routes}) != len(self.routes):
            raise ValueError("同一组中的本地端口不能重复")
        if any(x.url.scheme != "https" for x in self.identities.values()):
            raise ValueError("登录地址须使用 HTTPS")
        return self


def login_fields(file):
    text = file.read_text(encoding="utf-8-sig")
    def field(key):
        return re.search(rf'^{key}="([^"\r\n]+)"', text, re.M)[1]
    return Identity(source=field("SSO_PROFILE"), profile=field("PROFILE"),
                    account=field("SSO_ACCOUNT_ID"), role=field("SSO_ROLE_NAME"),
                    region=field("SSO_REGION"), url=field("SSO_START_URL").rstrip("#"))


def read_forward(file, identity):
    data = file.read_text(encoding="utf-8-sig", errors="replace")
    commands = re.findall(r"^[ \t]*(aws ssm start-session[^\r\n]*)", data, re.M)
    if len(commands) != 1:
        raise ValueError("需要一条转发命令 " + file.name)
    command = commands[0]
    profile = re.search(r"--profile\s+(\S+)", command) or re.search(
        r'^\s*set\s+"?AWS_PROFILE=([^"\s]+)', data, re.I | re.M)
    region = re.search(r"--region\s+(\S+)", command)
    if not profile or profile[1] != identity.profile or not region or region[1] != identity.region:
        raise ValueError("脚本与登录环境不一致 " + file.name)
    target = re.search(r"--target\s+(\S+)", command)
    params = re.search(r"host=([^,]+),portNumber=(\d+),localPortNumber=(\d+)", command)
    if not target or not params:
        raise ValueError("未能识别转发参数 " + file.name)
    return dict(target=target[1], host=params[1], remote=int(params[2])), int(params[3])


def mis_uac_routes(folder, identities):
    for env, suffix in (("UAT", "stg"), ("PRD", "prd")):
        if login_fields(folder / f"aws-sso-login-{suffix}.sh") != identities[env]:
            raise ValueError(f"MIS / UAC {env} 登录配置与共用凭证不一致")

    def endpoint(pattern, env):
        files = list(folder.glob(pattern))
        if len(files) != 1:
            raise ValueError("需要唯一的转发脚本 " + pattern)
        return read_forward(files[0], identities[env])[0]

    stg = endpoint("*STG-DB-PSQL-*.bat", "UAT")
    prd = {name: endpoint(f"*PRD-DB-PSQL-*-{name}.bat", "PRD") for name in ("MIS", "UAC")}
    if prd["MIS"]["host"].lower() == prd["UAC"]["host"].lower():
        raise ValueError("MIS 和 UAC 的 PRD 必须使用不同 RDS")
    for name, uat_port, prd_port in (("MIS", 35435, 35433), ("UAC", 35436, 35434)):
        for env, port, dest in (("UAT", uat_port, stg), ("PRD", prd_port, prd[name])):
            # Preserve existing human IDs. Agent uses the same destination on a separate port.
            yield Route(id=f"mis-uac-{env}-{name}", project="mis-uac", mode="human",
                        env=env, name=name, group="默认", local=port, **dest)
            yield Route(id=f"mis-uac-agent-{env}-{name}", project="mis-uac", mode="agent",
                        env=env, name=name, group="默认", local=port + 10000, **dest)


def import_routes(uat, prd, agent, mis_uac=None):
    identities = {"UAT": login_fields(uat / "aws-sso-login.sh"),
                  "PRD": login_fields(prd / "aws-sso-login-prd.sh")}
    routes = []
    for folder, glob, mode in [(uat, "*PSQL*.bat", "human"), (prd, "*PSQL*.bat", "human"),
                                (agent, "Start-DpackWebNew-*-DB-tunnel.cmd", "agent")]:
        for f in sorted(folder.glob(glob)):
            env = "PRD" if "PRD" in f.name else "UAT"
            dest, local = read_forward(f, identities[env])
            if mode == "agent" and env == "UAT":
                # One shared STG endpoint, with independent local listeners for DBHub.
                for name, port in (("SD", 25435), ("MD", 25436), ("YIMM", 25437)):
                    routes.append(Route(id=f"agent-UAT-{port}-{name}", mode=mode, env=env,
                                        name=name, group="默认", local=port, **dest))
                continue
            group = "默认"
            if env == "UAT":
                name = f"UAT · {local}"
                group = "可编辑端点" if "可编辑" in f.name else "只读端点"
            else:
                name = re.search(r"-(SD|MD|YIMM)(?:-DB-tunnel)?\.", f.name)[1]
                if mode == "human" and local == 15432 and name in ("MD", "YIMM"):
                    continue
            routes.append(Route(id=f"{mode}-{env}-{local}-" + ("edit" if "可编辑" in group else name if env == "PRD" else "default"),
                                mode=mode, env=env, name=name, group=group, local=local, **dest))
    if len(routes) != 15:
        raise ValueError("DpackWebNew 应导入 9 条人工连接和 6 条 Agent 连接")
    if mis_uac is not None:
        routes.extend(mis_uac_routes(mis_uac, identities))
    return Catalog(identities=identities, routes=routes)


if __name__ == "__main__":
    import sys
    destination = Path(__file__).parents[1] / "config" / "connections.local.json"
    destination.parent.mkdir(exist_ok=True)
    catalog = import_routes(*(Path(x).expanduser() for x in sys.argv[1:]))
    with destination.open("x", encoding="utf-8") as out:
        out.write(catalog.model_dump_json(indent=2))
    print("Imported", len(catalog.routes), "routes and", len(catalog.identities), "SSO profiles.")
