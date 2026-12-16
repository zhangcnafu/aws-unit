import json
import logging
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import psutil
import pytest
from fastapi.testclient import TestClient
from app.catalog import Catalog, mis_uac_routes
from app.main import create_app
from app.services import credentials, manager, processes, shortcuts
from app.services.diagnostics import stderr_summary


@pytest.fixture
def catalog():
    return Catalog.model_validate_json((Path(__file__).parents[1] / "config/connections.example.json").read_text("utf-8"))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Shell Link")
def test_user_shortcuts(catalog, tmp_path, monkeypatch):
    import pythoncom
    from win32com.shell import shell

    home = tmp_path / "测试用户 User"
    monkeypatch.setenv("USERPROFILE", str(home))
    assert Path.home() == home
    destinations = {
        "desktop": home / "Desktop" / "AWS Unite.lnk",
        "start-menu": home / "AppData/Roaming/Microsoft/Windows/Start Menu/Programs/AWS Unite.lnk",
    }
    service = manager.Manager(catalog, credentials.Credentials(tmp_path / "unused"))

    def check_link(path, target, args, cwd, icon):
        link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER,
                                           shell.IID_IShellLink)
        link.QueryInterface(pythoncom.IID_IPersistFile).Load(str(path))
        assert Path(link.GetPath(shell.SLGP_RAWPATH)[0]) == target
        assert link.GetArguments() == args
        assert Path(link.GetWorkingDirectory()) == cwd
        assert Path(link.GetIconLocation()[0]) == icon

    with TestClient(create_app(service, "testing"), base_url="http://127.0.0.1:8765") as client:
        assert client.post("/api/shortcuts/desktop").status_code == 403
        client.headers.update({"x-unite": "testing"})
        assert client.post("/api/shortcuts/startup").status_code == 404
        assert not home.exists()
        for location, path in destinations.items():
            result = client.post(f"/api/shortcuts/{location}")
            assert result.is_success, result.text
            assert "已创建" in result.json()["notice"]
            check_link(path, *shortcuts.launch_target())

        exe = tmp_path / "新版 AWS Unite" / "AWS-Unite.exe"
        exe.parent.mkdir()
        exe.touch()
        with monkeypatch.context() as patched:
            patched.setattr(sys, "frozen", True, raising=False)
            patched.setattr(sys, "executable", str(exe))
            assert shortcuts.launch_target() == (exe, "", exe.parent, exe)
        monkeypatch.setattr(shortcuts, "launch_target", lambda: (exe, "", exe.parent, exe))
        for location, path in destinations.items():
            result = client.post(f"/api/shortcuts/{location}")
            assert result.is_success, result.text
            assert "已更新" in result.json()["notice"]
            check_link(path, exe, "", exe.parent, exe)
        assert set(home.rglob("*.lnk")) == set(destinations.values())
        destinations["desktop"].write_bytes(b"existing unrelated file")
        assert client.post("/api/shortcuts/desktop").status_code == 409
        assert destinations["desktop"].read_bytes() == b"existing unrelated file"
        assert service.logs[0]["level"] == "error"
        assert not service.active and not service.logins


def test_sso_error_in_activity_and_file(catalog, tmp_path, monkeypatch):
    from app import main
    logger = logging.getLogger("aws_unite.activity")
    monkeypatch.setattr(main, "LOGS", tmp_path)
    monkeypatch.setattr(logger, "handlers", [])
    monkeypatch.setattr(logger, "level", logging.INFO)
    monkeypatch.setattr(logger, "propagate", False)
    main.configure_logging()
    service = manager.Manager(catalog, credentials.Credentials(tmp_path / "credentials"))

    class Denied:
        returncode = 254

        def __init__(self, args, **kwargs):
            assert args[:3] == ["aws", "sso", "login"]
            assert kwargs["stdout"] == subprocess.DEVNULL
            kwargs["stderr"].write(
                b"An error occurred (InvalidRequestException) when calling the CreateToken operation: "
                b"Request rejected for https://login.example.invalid/?code=hidden-link\n"
                b"User code: ABCD-EFGH\nSessionToken=hidden-session\n")

        def poll(self):
            return self.returncode

        def wait(self):
            return self.returncode

    monkeypatch.setattr(credentials.subprocess, "Popen", Denied)
    try:
        service._authenticate("UAT", threading.Event())
        state = service.state()
        card = state["auth"]["UAT"]
        assert card["status"] == "登录失败" and "InvalidRequestException" not in card["error"]
        last = state["logs"][0]
        assert last["level"] == "error" and last["name"] == "UAT"
        log = (tmp_path / "activity.log").read_text("utf-8")
        assert "ERROR UAT | " + last["message"] in log
        for part in ("登录失败", "aws sso login", "退出码 254", "InvalidRequestException", "CreateToken", "Request rejected"):
            assert part in last["message"]
        for part in ("login.example.invalid", "hidden-link", "ABCD-EFGH", "hidden-session"):
            assert part not in log and part not in str(state)
        assert not (tmp_path / "credentials").exists()
    finally:
        for handler in logger.handlers:
            handler.close()


@pytest.mark.parametrize("step,expected", [
    ("export", "aws configure export-credentials"),
    ("before", "写入前身份校验"),
    ("after", "写入后身份校验"),
    ("check", "身份检测"),
])
def test_auth_step_errors(catalog, tmp_path, monkeypatch, step, expected):
    path = tmp_path / "credentials"
    service = manager.Manager(catalog, credentials.Credentials(path))
    monkeypatch.setattr(credentials, "login_sso", lambda *_: None)
    values = dict(AccessKeyId="example", SecretAccessKey="secret-sample", SessionToken="session-sample",
                  Expiration="2099-01-01T00:00:00Z")

    def run(args, **kwargs):
        if args[1] == "configure" and step != "export":
            return subprocess.CompletedProcess(args, 0, json.dumps(values).encode(), b"")
        if args[1] == "sts" and step == "after" and not path.exists():
            return subprocess.CompletedProcess(args, 0, b'{"Arn":"role/Example_PRD/user","Account":"000000000000"}', b"")
        return subprocess.CompletedProcess(args, 255, b"stdout-never-log",
            b"Unhandled request failure\naws_secret_access_key=secret-sample\nAuthorization: Bearer session-sample")

    monkeypatch.setattr(credentials.subprocess, "run", run)
    service._authenticate("PRD", None if step == "check" else threading.Event())
    message = service.state()["logs"][0]["message"]
    assert expected in message and "退出码 255" in message and "Unhandled request failure" in message
    assert not any(s in message for s in ("stdout-never-log", "secret-sample", "session-sample"))
    assert path.exists() == (step == "after")


def test_auth_timeouts_and_local_errors(catalog, tmp_path, monkeypatch):
    service = manager.Manager(catalog, credentials.Credentials(tmp_path / "credentials"))

    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("private-command", 25, output=b"private-output", stderr=b"network timeout")

    monkeypatch.setattr(credentials.subprocess, "run", timeout)
    service._authenticate("UAT", None)
    message = service.logs[0]["message"]
    assert "等待上限 25 秒" in message and "network timeout" in message and "private" not in message
    monkeypatch.setattr(credentials, "login_sso", lambda *_: None)
    monkeypatch.setattr(credentials, "invoke", lambda *_: b"invalid-private-json")
    service._authenticate("UAT", threading.Event())
    assert "JSON 无效" in service.logs[0]["message"] and "private" not in service.logs[0]["message"]

    def denied(*args):
        raise PermissionError(13, "private-message", "private-path")

    monkeypatch.setattr(credentials, "login_sso", denied)
    service._authenticate("UAT", threading.Event())
    message = service.logs[0]["message"]
    assert "浏览器授权" in message and "PermissionError" in message and "private" not in message


def test_stderr_summary():
    assert "未返回" in stderr_summary(b"")
    assert "无法解析" in stderr_summary("无法解析域名".encode("gb18030"))
    assert "已隐藏" in stderr_summary(b'{"AccessKeyId":"private","SecretAccessKey":"private"}')
    text = stderr_summary(b"\x1b[31mFailed\x1b[0m\r\n123456789012 example@example.invalid\n" + b"word " * 200)
    assert len(text) <= 501 and "Failed" in text
    assert not any(s in text for s in ("\n", "\r", "\x1b", "123456789012", "example@"))
    assert "private" not in stderr_summary(b"Proxy failed: https://user:private@proxy.invalid:123")
    filtered = stderr_summary(b"An error occurred (InvalidGrantException) when calling the CreateToken operation: "
                              b"authorization code=private")
    assert "InvalidGrantException" in filtered and "CreateToken" in filtered and "private" not in filtered


def test_projects_and_port_layout(catalog):
    assert len(catalog.routes) == 23
    assert len({r.local for r in catalog.routes}) == 20
    human = [r for r in catalog.routes if r.project == "dpackwebnew" and r.mode == "human"]
    assert sorted((r.name, r.local) for r in human if r.env == "PRD") == [
        ("MD", 15433), ("SD", 15432), ("YIMM", 15434)]
    assert {r.group for r in human if r.env == "UAT"} == {"可编辑端点", "只读端点"}
    agent = [r for r in catalog.routes if r.project == "dpackwebnew" and r.mode == "agent" and r.env == "UAT"]
    assert {r.name: r.local for r in agent} == {"SD": 25435, "MD": 25436, "YIMM": 25437}
    assert len({r.host for r in agent}) == 1
    legacy = catalog.routes[0].model_dump(exclude={"project"})
    assert type(catalog.routes[0]).model_validate(legacy).project == "dpackwebnew"


def test_legacy_uat_group_keeps_destination(catalog):
    old = catalog.model_dump()
    for route in old["routes"]:
        if route["group"] == "只读端点":
            route["group"] = "普通端点"
    assert Catalog.model_validate(old).routes == catalog.routes


def test_old_prd_aliases_are_ignored(catalog):
    old = catalog.model_dump()
    sd = next(r for r in old["routes"] if r["id"] == "human-PRD-15432-SD")
    for name in ("MD", "YIMM"):
        old["routes"].append(dict(sd, id=f"human-PRD-15432-{name}", name=name, group=f"旧端口 · {name}"))
    assert Catalog.model_validate(old).routes == catalog.routes


def test_project_batch_isolation(catalog, monkeypatch, tmp_path):
    service = manager.Manager(catalog, credentials.Credentials(tmp_path / "unused"))
    monkeypatch.setattr(manager, "occupied", lambda _: False)
    started = threading.Event()
    monkeypatch.setattr(service, "_start", lambda *_: started.set())
    ids = ["mis-uac-PRD-MIS", "mis-uac-PRD-UAC"]
    with pytest.raises(credentials.Failure, match="同一项目"):
        service.connect([ids[0], "human-PRD-15432-SD"])
    assert not service.pending
    service.connect(ids)
    assert started.wait(2)
    assert set(service.pending) == set(ids)
    service.disconnect(ids[:1])
    assert list(service.pending) == ids[1:]
    service.shutdown()


def test_mis_agent_batch_isolation(catalog, monkeypatch, tmp_path):
    service = manager.Manager(catalog, credentials.Credentials(tmp_path / "unused"))
    monkeypatch.setattr(manager, "occupied", lambda _: False)
    monkeypatch.setattr(service, "_start", lambda *_: None)
    human = ["mis-uac-UAT-MIS", "mis-uac-UAT-UAC"]
    agent = ["mis-uac-agent-UAT-MIS", "mis-uac-agent-UAT-UAC"]
    for other in (human[0], "mis-uac-agent-PRD-UAC", "agent-UAT-25435-SD"):
        with pytest.raises(credentials.Failure, match="同一项目"):
            service.connect([agent[0], other])
    assert not service.pending
    service.connect(human)
    service.connect(agent)
    assert set(service.pending) == set(human + agent)
    service.disconnect(agent)
    assert set(service.pending) == set(human)
    service.shutdown()


def test_mis_uac_script_mapping(catalog, tmp_path):
    for env, suffix in (("UAT", "stg"), ("PRD", "prd")):
        ident = catalog.identities[env]
        fields = dict(SSO_PROFILE=ident.source, PROFILE=ident.profile, SSO_REGION=ident.region,
                      SSO_START_URL=ident.url, SSO_ACCOUNT_ID=ident.account, SSO_ROLE_NAME=ident.role)
        (tmp_path / f"aws-sso-login-{suffix}.sh").write_text(
            "".join(f'{k}="{v}"\n' for k, v in fields.items()), encoding="utf-8")

    def script(name, env, host, port):
        ident = catalog.identities[env]
        (tmp_path / name).write_text(
            f"set AWS_PROFILE={ident.profile}\naws ssm start-session --target i-abcdef "
            f"--region {ident.region} --parameters host={host},portNumber=5432,localPortNumber={port}\n",
            encoding="utf-8")

    script("1.STG-DB-PSQL-15432.bat", "UAT", "shared.invalid", 15432)
    script("1.PRD-DB-PSQL-25432-MIS.bat", "PRD", "mis.invalid", 25432)
    script("1.PRD-DB-PSQL-35432-UAC.bat", "PRD", "uac.invalid", 35432)
    rows = list(mis_uac_routes(tmp_path, catalog.identities))
    assert len(rows) == 8
    assert {(r.mode, r.env, r.name): (r.host, r.local) for r in rows} == {
        ("human", "UAT", "MIS"): ("shared.invalid", 35435), ("human", "UAT", "UAC"): ("shared.invalid", 35436),
        ("human", "PRD", "MIS"): ("mis.invalid", 35433), ("human", "PRD", "UAC"): ("uac.invalid", 35434),
        ("agent", "UAT", "MIS"): ("shared.invalid", 45435), ("agent", "UAT", "UAC"): ("shared.invalid", 45436),
        ("agent", "PRD", "MIS"): ("mis.invalid", 45433), ("agent", "PRD", "UAC"): ("uac.invalid", 45434),
    }
    assert {r.id: r.local for r in rows} == {r.id: r.local for r in catalog.routes if r.project == "mis-uac"}
    script("1.PRD-DB-PSQL-35432-UAC.bat", "PRD", "mis.invalid", 35432)
    with pytest.raises(ValueError, match="不同 RDS"):
        list(mis_uac_routes(tmp_path, catalog.identities))
    with pytest.raises(ValueError, match="登录配置"):
        list(mis_uac_routes(tmp_path, {**catalog.identities, "UAT": catalog.identities["PRD"]}))


def test_refresh_isolated_and_role_checked(catalog, tmp_path, monkeypatch):
    file = tmp_path / "credentials"
    original = b"# note\r\n[Example_PRD]\r\nregion = keep\r\n[Example_UAT]\r\nold = stale\r\n"
    file.write_bytes(original)
    ident = catalog.identities["UAT"]
    store = credentials.Credentials(file)
    calls = []
    role = "Example_PRD"
    def fake(args, env, timeout=25):
        calls.append(args[:2])
        if args[0] == "configure":
            return json.dumps(dict(AccessKeyId="fakeid", SecretAccessKey="example",
                                   SessionToken="testtoken", Expiration="2099-01-01T00:00:00Z"))
        assert "testtoken" in Path(env["AWS_SHARED_CREDENTIALS_FILE"]).read_text()
        return json.dumps(dict(Account=ident.account, Arn=f"arn:aws:sts::{ident.account}:assumed-role/AWSReservedSSO_{role}_abcd/user"))
    def fake_login(source, env, cancel):
        assert Path(env["AWS_SHARED_CREDENTIALS_FILE"]).read_bytes() == b""
        assert not cancel.is_set()
    monkeypatch.setattr(credentials, "login_sso", fake_login)
    monkeypatch.setattr(credentials, "invoke", fake)
    with pytest.raises(credentials.Failure):
        store.refresh(ident, lambda _: None)
    assert file.read_bytes() == original
    role = ident.role
    store.refresh(ident, lambda _: None)
    assert file.read_bytes().startswith(original.split(b"[Example_UAT]")[0])
    assert "stale" not in file.read_text()
    assert file.with_name("credentials.aws-unite.bak").read_bytes() == original
    assert calls[-2:] == [["sts", "get-caller-identity"]]*2


def test_api_boundaries(catalog, tmp_path, monkeypatch):
    service = manager.Manager(catalog, credentials.Credentials(tmp_path/"unused"))
    monkeypatch.setattr(manager, "verify", lambda *_: None)
    with TestClient(create_app(service, "example"), base_url="http://127.0.0.1:8765") as client:
        assert client.get("/api/state").status_code == 403
        client.headers.update({"x-unite":"example"})
        assert client.get("/api/state", headers={"origin":"http://untrusted.invalid"}).status_code == 403
        assert client.post("/api/tunnels/start", json={"ids":["human-UAT-15435-default","agent-PRD-25432-SD"]}).status_code == 409
        assert client.post("/api/auth/UAT/check").is_success
        assert client.get("/api/state").json()["auth"]["UAT"]["status"] == "有效"
        assert client.post("/api/tunnels/start", json={"ids":["invalid"]}).status_code == 400


def test_cancel_wait_and_retry(catalog, tmp_path, monkeypatch):
    path = tmp_path / "credentials"
    path.write_bytes(b"[Example_UAT]\nold=keep\n")
    service = manager.Manager(catalog, credentials.Credentials(path))
    original = subprocess.Popen
    launches = []
    started = threading.Event()

    def waiting(args, **kwargs):
        assert args[:3] == ["aws", "sso", "login"]
        proc = original([sys.executable, "-c", "import time; time.sleep(60)"], **kwargs)
        launches.append(proc)
        started.set()
        return proc

    monkeypatch.setattr(credentials.subprocess, "Popen", waiting)
    with TestClient(create_app(service), base_url="http://127.0.0.1:8765",
                    headers={"x-unite": "development"}) as client:
        for env in ("UAT", "UAT", "PRD"):
            started.clear()
            assert client.post(f"/api/auth/{env}/login").is_success
            assert started.wait(3)
            assert client.post("/api/auth/other/cancel").status_code == 409
            assert client.post(f"/api/auth/{env}/cancel").is_success
            for _ in range(100):
                status = client.get("/api/state").json()["auth"][env]["status"]
                if status != "取消中":
                    break
                time.sleep(.02)
            assert status == "已取消"
            assert launches[-1].poll() is not None
            assert path.read_bytes() == b"[Example_UAT]\nold=keep\n"
            assert not path.with_name("credentials.aws-unite.bak").exists()
        started.clear()
        assert client.post("/api/auth/UAT/login").is_success
        assert started.wait(3)
    assert launches[-1].poll() is not None


def test_login_timeout_and_late_callback(catalog, tmp_path, monkeypatch):
    service = manager.Manager(catalog, credentials.Credentials(tmp_path / "credentials"))
    entered, release = threading.Event(), threading.Event()
    def simulate(source, env, cancel):
        entered.set()
        assert release.wait(3)
    monkeypatch.setattr(credentials, "login_sso", simulate)
    monkeypatch.setattr(credentials, "invoke", lambda *_: pytest.fail("unexpected credential export"))
    service.authenticate("UAT", True)
    assert entered.wait(3)
    worker = service.logins["UAT"][1]
    service.cancel_login("UAT")
    release.set()
    worker.join(3)
    assert service.auth["UAT"]["status"] == "已取消"
    assert not service.credentials.path.exists()
    def timeout(*_):
        raise credentials.Failure("等待浏览器授权超时，请重新登录")
    monkeypatch.setattr(credentials, "login_sso", timeout)
    with service.lock:
        service.authenticate("UAT", True)
        worker = service.logins["UAT"][1]
    worker.join(3)
    assert service.auth["UAT"]["status"] == "登录失败"
    assert not service.logins


def test_real_local_socket_and_process_cleanup(catalog, tmp_path, monkeypatch):
    monkeypatch.setattr(manager, "error_text", lambda exc: repr(exc))
    route = catalog.routes[0]
    with socket.socket() as held:
        held.bind(("127.0.0.1",0))
        route.local = held.getsockname()[1]
        service = manager.Manager(catalog, credentials.Credentials(tmp_path/"unused"))
        held.listen()
        service.connect([route.id])
        assert service.rows[route.id]["status"] == "端口冲突"
        assert not service.active
    # Stand in for the CLI with an isolated loopback-only TCP listener.
    real_popen = subprocess.Popen
    def start(args, **kw):
        assert args[:3] == ["aws","ssm","start-session"]
        assert "localPortNumber="+str(route.local) in args[-1]
        code = f"import socket,time;s=socket.socket();s.bind(('127.0.0.1',{route.local}));s.listen();c,_=s.accept();time.sleep(30)"
        return real_popen([sys.executable, "-c",code], **kw)
    monkeypatch.setattr(processes.subprocess, "Popen", start)
    monkeypatch.setattr(manager, "verify", lambda *_: None)
    def wait_for(test):
        for _ in range(100):
            service.inspect()
            if test():
                return
            time.sleep(.05)
        pytest.fail(str(service.rows[route.id]))
    try:
        service.connect([route.id])
        wait_for(lambda: service.rows[route.id]["status"]=="已启动")
        pid = service.active[route.id].proc.pid
        service.connect([route.id])
        assert service.active[route.id].proc.pid == pid
        with socket.create_connection(("127.0.0.1",route.local),timeout=2):
            wait_for(lambda: service.rows[route.id]["clients"]==1)
    finally:
        service.shutdown()
    assert not psutil.pid_exists(pid)
    assert not service.active
