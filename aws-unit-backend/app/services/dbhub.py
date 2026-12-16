"""Run the current user's DBHub HTTP server without forwarding its secrets."""
from http.client import HTTPConnection, HTTPException
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
import tomllib

from .credentials import Failure
from .processes import ManagedProcess, occupied

HOST = "127.0.0.1"
PORT = 8090
CONFIG = "DBHub.toml"


def launcher():
    # Explorer may not have run the PowerShell profile that initializes fnm.
    roaming = Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming")
    search = os.pathsep.join([os.environ.get("PATH", ""), str(roaming / "npm"),
                              str(roaming / "fnm/aliases/default")])
    cli = shutil.which("dbhub", path=search)
    if not cli:
        raise Failure("未找到 dbhub，请安装 DBHub 并将它加入 PATH。")
    path = Path(cli)
    if path.suffix.lower() not in (".cmd", ".bat", ".ps1"):
        return [cli]
    # Reproduce the npm shim without running a shell or opening a console.
    entry = path.parent / "node_modules/@bytebase/dbhub/dist/index.js"
    node = path.parent / "node.exe"
    runtime = str(node) if node.is_file() else shutil.which("node.exe", path=search)
    if not runtime:
        raise Failure("未找到 Node.js，请检查 node.exe 的安装位置和 PATH。")
    if not entry.is_file():
        raise Failure("未找到 @bytebase/dbhub 的启动文件，请检查全局安装。")
    return [runtime, str(entry)]


def configuration(folder):
    config = folder / CONFIG
    env = folder / ".env"
    info = dict(directory=str(folder), config=CONFIG, env=env.is_file(), sources=[], tools=0,
                configError="", commandError="")
    try:
        data = tomllib.loads(config.read_text(encoding="utf-8-sig"))
        sources = data.get("sources")
        if not isinstance(sources, list) or not sources:
            raise ValueError
        for row in sources:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"].strip():
                raise ValueError
            port = row.get("port")
            local = row.get("host") in ("127.0.0.1", "localhost", "::1")
            # Project only the fields needed to match an Agent tunnel. Never return a DSN.
            info["sources"].append(dict(id=row["id"], dsn="dsn" in row,
                                        port=port if local and type(port) is int and 0 < port <= 65535 else None))
        if isinstance(data.get("tools"), list):
            info["tools"] = len(data["tools"])
    except FileNotFoundError:
        info["configError"] = "未找到 DBHub.toml，请检查运行目录。"
    except OSError:
        info["configError"] = "无法读取 DBHub.toml，请检查文件权限。"
    except (ValueError, RecursionError):
        info.update(sources=[], configError="请检查 DBHub.toml 格式及 [[sources]] 中的 id。")
    try:
        command = launcher()
    except Failure as exc:
        command = None
        info["commandError"] = str(exc)
    return info, command


def modified(folder):
    def mtime(path):
        try:
            return path.stat().st_mtime_ns
        except OSError:
            return None
    return mtime(folder / CONFIG), mtime(folder / ".env")


def healthy():
    connection = HTTPConnection(HOST, PORT, timeout=0.5)
    try:
        connection.request("GET", "/healthz")
        with connection.getresponse() as response:
            return response.status == 200 and response.read(16).strip() == b"OK"
    except (OSError, HTTPException):
        return False
    finally:
        connection.close()


class DBHub:
    def __init__(self, log):
        self.folder = Path.home() / ".config/dbhub"
        self.lock = threading.Lock()
        self.log = log
        self.child = None
        self.started = None
        self.status = "未启动"
        self.error = ""
        self.closing = False

    def _update(self, status, error=""):
        if (status, error) != (self.status, self.error):
            self.status, self.error = status, error
            self.log("DBHub MCP", f"{status} · {error}" if error else status, "error" if error else "info")

    def _stop(self, status, error=""):
        self.child.stop()
        self.child = self.started = None
        self._update(status, error)

    def inspect(self):
        with self.lock:
            if not self.child:
                return
            code = self.child.proc.poll()
            if code is not None:
                status = "启动失败" if self.status == "启动中" else "异常退出"
                self._stop(status, f"进程退出码 {code}，请检查 DBHub.toml、.env 和数据源连接。")
            elif healthy():
                self._update("已启动")
            elif self.status != "启动中":
                self._update("无响应", "HTTP 健康检查失败，服务进程仍在运行。")
            elif time.monotonic() >= self.deadline:
                self._stop("启动失败", "等待 HTTP 服务就绪超过 45 秒，已停止进程。请检查数据源连接。")

    def _start(self, command, info):
        issue = info["configError"] or info["commandError"]
        if issue:
            self._update("启动失败", issue)
            return
        args = [*command, "--transport", "http", "--host", HOST, "--port", str(PORT),
                "--config", r".\DBHub.toml"]
        try:
            # DBHub loads .env itself. Its console output can contain credentials.
            self.child = ManagedProcess(args, cwd=self.folder, stdout=subprocess.DEVNULL)
        except (OSError, Failure) as exc:
            self._update("启动失败", str(exc) if isinstance(exc, Failure) else "无法启动 DBHub，请检查安装及执行权限。")
            return
        self.started = time.time()
        self.loaded = modified(self.folder)
        self.deadline = time.monotonic() + 45
        self._update("启动中")

    def snapshot(self, action=None):
        with self.lock:
            if self.closing:
                raise Failure("应用正在退出")
            info, command = configuration(self.folder)
            if action == "stop" and self.child:
                self._stop("已停止")
            status, error = self.status, self.error
            if not self.child and occupied(PORT):
                if healthy():
                    status, error = "外部服务", ""
                else:
                    status, error = "端口冲突", f"本机 {PORT} 端口不可用，请检查占用程序。"
            elif action == "start" and not self.child:
                self._start(command, info)
                status, error = self.status, self.error
            return dict(info, status=status, error=error, managed=bool(self.child),
                        changed=bool(self.child) and self.loaded != modified(self.folder),
                        pid=self.child.proc.pid if self.child else None, started=self.started,
                        url=f"http://{HOST}:{PORT}/mcp")

    def shutdown(self):
        with self.lock:
            self.closing = True
            if self.child:
                self._stop("已停止")
