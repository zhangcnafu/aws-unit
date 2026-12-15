import json
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import psutil
import pytest
from fastapi.testclient import TestClient
from app.catalog import Catalog
from app.main import create_app
from app.services import credentials, manager, processes


@pytest.fixture
def catalog():
    return Catalog.model_validate_json((Path(__file__).parents[1] / "config/connections.example.json").read_text("utf-8"))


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
        assert client.post("/api/tunnels/start", json={"ids":["human-UAT","agent-PRD"]}).status_code == 409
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
