import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timezone

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Failure(Exception):
    """Only curated messages may reach the UI."""


class LoginCancelled(Exception):
    """A pending authorization was cancelled locally."""


def login_sso(source, env, cancel, timeout=300):
    if cancel.is_set():
        raise LoginCancelled()
    with tempfile.TemporaryFile() as errors:
        try:
            proc = subprocess.Popen(
                ["aws", "sso", "login", "--profile", source], env=env,
                creationflags=NO_WINDOW, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=errors)
        except FileNotFoundError:
            raise Failure("未找到 AWS CLI") from None
        deadline = time.monotonic() + timeout
        try:
            while proc.poll() is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise Failure("等待浏览器授权超时，请重新登录")
                if cancel.wait(min(remaining, 0.15)):
                    raise LoginCancelled()
            if proc.returncode:
                errors.seek(0)
                raise Failure(aws_failure(errors.read()))
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()


def aws_env(ident, credentials, config=None):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("AWS_")
           or k in ("AWS_CA_BUNDLE", "AWS_USE_DUALSTACK_ENDPOINT")}
    env.update(AWS_CONFIG_FILE=str(config or os.devnull),
               AWS_SHARED_CREDENTIALS_FILE=str(credentials), AWS_PAGER="",
               AWS_EC2_METADATA_DISABLED="true", AWS_DEFAULT_REGION=ident.region,
               AWS_CLI_AUTO_PROMPT="off")
    return env


def aws_failure(data):
    raw = data.lower()
    for needle, message in [
        (b"expiredtoken", "凭证已过期"), (b"invalidclienttokenid", "凭证无效"),
        (b"could not be found", "找不到配置段或插件"), (b"accessdenied", "当前角色没有所需权限"),
        (b"targetnotconnected", "SSM 目标未连接"), (b"address already in use", "端口冲突"),
        (b"unable to locate credentials", "未找到凭证"), (b"could not connect", "无法访问 AWS 服务"),
        (b"ssl validation", "TLS 证书验证失败"), (b"timeout", "请求超时"),
        (b"sessionmanagerplugin", "未找到 Session Manager Plugin")]:
        if needle in raw:
            return message
    return "AWS 命令失败，请检查网络、授权和环境配置"


def invoke(args, env, timeout=25):
    try:
        result = subprocess.run(["aws", *args], env=env, timeout=timeout,
                                creationflags=NO_WINDOW, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError:
        raise Failure("未找到 AWS CLI") from None
    except subprocess.TimeoutExpired:
        raise Failure("操作超时") from None
    if result.returncode:
        raise Failure(aws_failure(result.stderr))
    return result.stdout


def verify(ident, credentials):
    result = json.loads(invoke(["sts", "get-caller-identity", "--profile", ident.profile,
                                "--output", "json"], aws_env(ident, credentials)))
    role = result["Arn"].split("/")[1:2]
    if result["Account"] != ident.account or not role or not (
            role[0] == ident.role or re.fullmatch("AWSReservedSSO_" + re.escape(ident.role) + "_[0-9a-fA-F]+", role[0])):
        raise Failure("账号或角色与环境不匹配")


def replace_section(content, profile, section):
    lines = []
    skip = False
    for line in content.splitlines(keepends=True):
        heading = re.match(r"^\s*\[([^\]]+)\]", line)
        if heading:
            skip = heading[1].strip() == profile
        if not skip:
            lines.append(line)
    body = "".join(lines)
    newline = "\r\n" if "\r\n" in content else "\n"
    if body and not body.endswith("\n"):
        body += newline
    return body + section.replace("\n", newline)


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    try:
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


class Credentials:
    def __init__(self, path=None):
        self.path = path or Path(os.environ.get("AWS_SHARED_CREDENTIALS_FILE") or Path.home()/".aws"/"credentials")
        self.lock = threading.Lock()

    def refresh(self, ident, progress, cancel=None):
        if not self.lock.acquire(blocking=False):
            raise Failure("另一环境正在刷新，请稍后重试")
        try:
            return self._refresh(ident, progress, cancel or threading.Event())
        finally:
            self.lock.release()

    def _refresh(self, ident, progress, cancel):
        self.path.parent.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=self.path.parent) as folder:
            config = Path(folder) / "config"
            temp = Path(folder) / "credentials"
            temp.touch()
            config.write_text(
                f"[profile {ident.source}]\nsso_start_url = {ident.url}\n"
                f"sso_region = {ident.region}\nsso_account_id = {ident.account}\n"
                f"sso_role_name = {ident.role}\nregion = {ident.region}\n", encoding="utf-8")
            env = aws_env(ident, temp, config)
            login_sso(ident.source, env, cancel)
            progress("刷新中")
            creds = json.loads(invoke(["configure", "export-credentials", "--profile",
                                       ident.source, "--format", "process"], env))
            expiry = datetime.fromisoformat(creds["Expiration"])
            if expiry <= datetime.now(timezone.utc):
                raise Failure("凭证已过期")
            section = f"[{ident.profile}]\n"
            for field, key in (("AccessKeyId", "aws_access_key_id"), ("SecretAccessKey", "aws_secret_access_key"),
                               ("SessionToken", "aws_session_token")):
                value = creds[field]
                if not value or any(c.isspace() for c in value):
                    raise Failure("临时凭证格式异常")
                section += f"{key} = {value}\n"
            temp.write_text(section, encoding="utf-8")
            verify(ident, temp)
            old = self.path.read_bytes() if self.path.exists() else b""
            updated = replace_section(old.decode("utf-8-sig"), ident.profile, section).encode("utf-8")
            if old:
                atomic_write(self.path.with_name(self.path.name + ".aws-unite.bak"), old)
            if (self.path.read_bytes() if self.path.exists() else b"") != old:
                raise Failure("凭证文件已被其他程序修改，请重试")
            atomic_write(self.path, updated)
            verify(ident, self.path)
            return expiry.isoformat()
