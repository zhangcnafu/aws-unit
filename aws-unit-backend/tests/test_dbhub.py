from pathlib import Path
import json
import socket
import subprocess
import sys
import time
from unittest.mock import Mock

from fastapi.testclient import TestClient
import psutil
import pytest

from app.catalog import Catalog
from app.main import create_app
from app.services import dbhub, manager


@pytest.fixture
def service(tmp_path, monkeypatch):
    template = Path(__file__).parents[1] / "config/connections.example.json"
    owner = manager.Manager(Catalog.model_validate_json(template.read_text("utf-8")))
    owner.dbhub.folder = tmp_path
    (tmp_path / ".env").write_text("PASSWORD=hidden-env-value")
    (tmp_path / "DBHub.toml").write_text("""
[[sources]]
id = "local"
dsn = "postgres://user:private-dsn@localhost/db"
[[sources]]
id = "sd"
host = "127.0.0.1"
port = 25435
password = "private-password"
[[tools]]
name = "query"
""")
    monkeypatch.setattr(dbhub, "launcher", lambda: (["dbhub"], "24.22.2", "1.7.0"))
    monkeypatch.setattr(dbhub, "occupied", lambda *_: False)
    yield owner
    owner.shutdown()


def test_project_layout_and_portable_launcher(tmp_path, monkeypatch):
    base = tmp_path / "测试 程序"
    runtime = base / "runtime"
    monkeypatch.setattr(dbhub, "BASE", base)
    monkeypatch.setattr(dbhub, "RUNTIME", runtime)
    assert dbhub.DBHub(Mock()).folder == base / "config/dbhub/DpackWebNew"
    with pytest.raises(dbhub.Failure):
        dbhub.launcher()
    node = runtime / "node/node.exe"
    entry = runtime / "dbhub/node_modules/@bytebase/dbhub/dist/index.js"
    for file in [node, entry]:
        file.parent.mkdir(parents=True)
        file.touch()
    (runtime / "versions.json").write_text('{"node":"24.22.2","dbhub":"1.7.0"}')
    package = entry.parents[1] / "package.json"
    package.write_text('{"version":"1.7.0"}')
    assert dbhub.launcher() == ([str(node), str(entry)], "24.22.2", "1.7.0")
    package.write_text('{"version":"1.6.0"}')
    with pytest.raises(dbhub.Failure):
        dbhub.launcher()


def test_api_scope_and_redaction(service, monkeypatch):
    start = Mock()
    explore = Mock()
    monkeypatch.setattr(dbhub.os, "startfile", explore, raising=False)
    monkeypatch.setattr(dbhub, "ManagedProcess", start)
    url = "/api/dbhub/dpackwebnew"
    with TestClient(create_app(service, "test"), base_url="http://127.0.0.1:8765") as client:
        assert client.get(url).status_code == 403
        assert client.post(url + "/start").status_code == 403
        client.headers.update({"x-unite": "test"})
        assert client.post("/api/dbhub/mis-uac/start").status_code == 404
        assert client.post("/api/dbhub/mis-uac/open-folder").status_code == 404
        assert client.post(url + "/open-folder", json={"path":"C:/"}).is_success
        explore.assert_called_once_with(service.dbhub.folder, "explore")
        assert client.post(url + "/other").status_code == 404
        response = client.get(url)
        assert "private-" not in response.text and "hidden-env" not in response.text
        data = response.json()
        assert data["nodeVersion"] == "24.22.2" and data["dbhubVersion"] == "1.7.0"
        assert data["env"] and data["tools"] == 1 and data["status"] == "未启动"
        assert data["url"] == "http://127.0.0.1:8090/mcp"
        assert data["sources"] == [{"id":"local", "dsn":True, "port":None},
                                   {"id":"sd", "dsn":False, "port":25435}]
        config = service.dbhub.folder / "DBHub.toml"
        config.write_text("password=private-password")
        result = client.post(url + "/start")
        assert result.json()["status"] == "启动失败"
        assert "private-" not in result.text + client.get("/api/state").text
        config.unlink()
        assert "未找到" in client.post(url + "/start").json()["configError"]
        start.assert_not_called()


def test_external_port_never_managed(service, monkeypatch):
    start = Mock()
    monkeypatch.setattr(dbhub, "ManagedProcess", start)
    monkeypatch.setattr(dbhub, "occupied", lambda *_: True)
    for healthy, expected in [(False, "端口冲突"), (True, "外部服务")]:
        monkeypatch.setattr(dbhub, "healthy", lambda *_: healthy)
        for action in (None, "start", "stop"):
            result = service.dbhub.snapshot(action)
            assert result["status"] == expected and not result["managed"]
        with pytest.raises(dbhub.Failure):
            service.dbhub.snapshot("restart")
    start.assert_not_called()


def test_restart_checks_config_before_stopping(service, monkeypatch):
    hub = service.dbhub
    old = Mock()
    new = Mock()
    new.proc.pid = 323
    monkeypatch.setattr(dbhub, "ManagedProcess", Mock(side_effect=[old, new]))
    hub.snapshot("start")
    config = hub.folder / "DBHub.toml"
    original = config.read_bytes()
    config.write_text("not toml")
    with pytest.raises(dbhub.Failure):
        hub.snapshot("restart")
    old.stop.assert_not_called()
    config.write_bytes(original)
    result = hub.snapshot("restart")
    old.stop.assert_called_once()
    assert result["pid"] == 323 and not result["changed"]


def test_lifecycle(service, monkeypatch):
    hub = service.dbhub
    start = Mock()
    child = start.return_value
    child.proc.pid = 123
    child.proc.poll.return_value = None
    monkeypatch.setattr(dbhub, "ManagedProcess", start)
    monkeypatch.setattr(dbhub, "healthy", lambda *_: True)
    assert hub.snapshot("start")["status"] == "启动中"
    assert hub.snapshot("start")["pid"] == 123
    start.assert_called_once_with(["dbhub", "--transport", "http", "--host", "127.0.0.1",
                                   "--port", "8090", "--config", r".\DBHub.toml"],
                                  cwd=hub.folder, stdout=subprocess.DEVNULL)
    hub.inspect()
    assert hub.snapshot()["status"] == "已启动"
    (hub.folder / ".env").unlink()
    assert hub.snapshot()["changed"]
    monkeypatch.setattr(dbhub, "healthy", lambda *_: False)
    hub.inspect()
    assert hub.snapshot()["status"] == "无响应"
    assert hub.snapshot("stop")["status"] == "已停止"
    child.stop.assert_called_once()
    hub.snapshot("start")
    hub.deadline = 0
    hub.inspect()
    assert hub.status == "启动失败" and not hub.child
    hub.snapshot("start")
    child.proc.poll.return_value = 7
    hub.inspect()
    assert "退出码 7" in hub.error and not hub.child
    assert "private-" not in str(service.state())


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.2", "0.0.0.0"])
def test_local_health_and_shutdown(service, monkeypatch, host):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        monkeypatch.setattr(dbhub, "PORT", sock.getsockname()[1])
    server = """
from http.server import BaseHTTPRequestHandler, HTTPServer
import sys
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == '/healthz' else 404)
        self.end_headers()
        self.wfile.write(b'OK')
HTTPServer((sys.argv[sys.argv.index('--host')+1], int(sys.argv[sys.argv.index('--port')+1])), Handler).serve_forever()
"""
    monkeypatch.setattr(dbhub, "launcher", lambda: ([sys.executable, "-c", server], "test", "test"))
    hub = service.dbhub
    (hub.folder / "http.local.json").write_text(json.dumps({"listen_host": host}))
    pid = hub.snapshot("start")["pid"]
    assert pid
    for _ in range(60):
        hub.inspect()
        if hub.status != "启动中":
            break
        time.sleep(0.05)
    assert hub.status == "已启动", hub.error
    service.shutdown()
    assert not psutil.pid_exists(pid)
    assert not hub.child


@pytest.mark.parametrize("host", ["127.0.0.1", "10.191.19.245", "0.0.0.0"])
def test_http_listen_configuration_and_reload(service, monkeypatch, host):
    hub = service.dbhub
    http = hub.folder / "http.local.json"
    http.write_text(json.dumps({"listen_host": host}))
    start = Mock()
    start.return_value.proc.poll.return_value = None
    monkeypatch.setattr(dbhub, "ManagedProcess", start)
    result = hub.snapshot("start")
    client_host = "127.0.0.1" if host == "0.0.0.0" else host
    assert result["url"] == f"http://{client_host}:8090/mcp"
    args = start.call_args.args[0]
    assert args[args.index("--host") + 1] == host
    other = "127.0.0.1" if host == "10.191.19.245" else "10.191.19.245"
    http.write_text(json.dumps({"listen_host": other}))
    assert hub.snapshot()["changed"]
    # Until restarted, the displayed endpoint and health probe retain the running address.
    assert hub.snapshot()["url"] == f"http://{client_host}:8090/mcp"
    health = Mock(return_value=True)
    monkeypatch.setattr(dbhub, "healthy", health)
    hub.inspect()
    health.assert_called_once_with(host)
    result = hub.snapshot("restart")
    assert result["url"] == f"http://{other}:8090/mcp"
    assert not result["changed"]
    args = start.call_args.args[0]
    assert args[args.index("--host") + 1] == other


@pytest.mark.parametrize("content", ['{"listen_host":"224.0.0.1"}', '{"listen_host":"8.8.8.8"}',
                                     '{"listen_host":[]}', '[]', 'not json'])
def test_invalid_http_config_preserves_running_service(service, monkeypatch, content):
    hub = service.dbhub
    start = Mock()
    monkeypatch.setattr(dbhub, "ManagedProcess", start)
    hub.snapshot("start")
    (hub.folder / "http.local.json").write_text(content)
    with pytest.raises(dbhub.Failure, match="http.local.json"):
        hub.snapshot("restart")
    start.return_value.stop.assert_not_called()
    assert hub.snapshot()["changed"]
    hub.snapshot("stop")
    assert hub.snapshot("start")["status"] == "启动失败"
    assert start.call_count == 1
