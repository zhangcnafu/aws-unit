"""Read only declarative fields from local scripts. Never execute shell scripts."""
import json
import re
from pathlib import Path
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
        if set(self.identities) != {"UAT", "PRD"} or len({x.profile for x in self.identities.values()}) != 2:
            raise ValueError("需要两个独立的环境配置")
        if len({x.id for x in self.routes}) != len(self.routes):
            raise ValueError("连接 ID 重复")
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


def import_routes(uat, prd, agent):
    identities = {"UAT": login_fields(uat / "aws-sso-login.sh"),
                  "PRD": login_fields(prd / "aws-sso-login-prd.sh")}
    routes = []
    for folder, glob, mode in [(uat, "*PSQL*.bat", "human"), (prd, "*PSQL*.bat", "human"),
                                (agent, "Start-DpackWebNew-*-DB-tunnel.cmd", "agent")]:
        for f in sorted(folder.glob(glob)):
            data = f.read_text(encoding="utf-8-sig", errors="replace")
            env = "PRD" if "PRD" in f.name else "UAT"
            ident = identities[env]
            command = next(line for line in data.splitlines() if line.strip().startswith("aws ssm start-session"))
            if ident.profile not in data or "--region " + ident.region not in command:
                raise ValueError("脚本与登录环境不一致 " + f.name)
            target = re.search(r"--target\s+(\S+)", command)[1]
            host, remote, local = re.search(r"host=([^,]+),portNumber=(\d+),localPortNumber=(\d+)", command).groups()
            group = "默认"
            if env == "UAT":
                name = "SD / MD / YIMM" if mode == "agent" else "UAT · " + local
                if mode == "human":
                    group = "可编辑端点" if "可编辑" in f.name else "普通端点"
            else:
                name = re.search(r"-(SD|MD|YIMM)(?:-DB-tunnel)?\.", f.name)[1]
                if local == "15432" and name != "SD":
                    group = "旧端口 · " + name
            routes.append(Route(id=f"{mode}-{env}-{local}-" + ("edit" if "可编辑" in group else name if env == "PRD" else "default"),
                                mode=mode, env=env, name=name, group=group, target=target, host=host, remote=remote, local=local))
    if len(routes) != 15:
        raise ValueError("需要原始的 15 条转发定义")
    return Catalog(identities=identities, routes=routes)


if __name__ == "__main__":
    import sys
    destination = Path(__file__).parents[1] / "config" / "connections.local.json"
    destination.parent.mkdir(exist_ok=True)
    catalog = import_routes(*(Path(x).expanduser() for x in sys.argv[1:]))
    with destination.open("x", encoding="utf-8") as out:
        out.write(catalog.model_dump_json(indent=2))
    print("Imported", len(catalog.routes), "routes and", len(catalog.identities), "SSO profiles.")
