from collections import deque
from datetime import datetime
import logging
import shutil
import threading
import time
import psutil
from .credentials import Credentials, Failure, LoginCancelled, verify
from .diagnostics import exception_summary
from .dbhub import DBHub
from .processes import Tunnel, occupied

AUTH_BUSY = ("登录中", "取消中", "刷新中", "检测中")


def error_text(exc):
    return str(exc) if isinstance(exc, Failure) else "操作失败，请检查本机配置和依赖"


class Manager:
    def __init__(self, catalog, credentials=None):
        self.catalog = catalog
        self.credentials = credentials or Credentials()
        self.auth = {k: dict(status="未检测", error="", expires=None, checked=None, role=v.role)
                     for k, v in catalog.identities.items()}
        self.rows = {r.id: dict(**r.model_dump(exclude={"target"}), status="待连接", clients=None,
                                error="", started=None) for r in catalog.routes}
        self.routes = {r.id: r for r in catalog.routes}
        self.active = {}
        self.pending = {}
        self.logins = {}
        self.logs = deque(maxlen=200)
        self.lock = threading.RLock()
        self.closing = threading.Event()
        self.dbhub = DBHub(self.log)
        self.deps = {x: bool(shutil.which(x)) for x in ("aws", "session-manager-plugin")}
        self.log("应用就绪", f"已载入 {len(self.rows)} 条转发配置")

    def log(self, name, message, level="info"):
        with self.lock:
            self.logs.appendleft(dict(time=datetime.now().strftime("%H:%M:%S"), name=name, message=message, level=level))
            logger = logging.getLogger("aws_unite.activity")
            logger.log(logging.ERROR if level == "error" else logging.INFO, "%s | %s", name, message)

    def state(self):
        with self.lock:
            for item in self.auth.values():
                if (item["status"] == "有效" and item["expires"]
                        and datetime.fromisoformat(item["expires"]).timestamp() <= time.time()):
                    item.update(status="已过期", expires=None, error="请重新登录或检测凭证")
            return dict(auth={k: v.copy() for k, v in self.auth.items()}, dbhub=self.dbhub.status,
                        routes=[v.copy() for v in self.rows.values()], logs=list(self.logs), deps=self.deps)

    def authenticate(self, env, login=False):
        with self.lock:
            if env not in self.auth:
                raise Failure("环境不存在")
            item = self.auth[env]
            if item["status"] in AUTH_BUSY:
                raise Failure("该环境正在处理")
            if login and self.logins:
                raise Failure("请先完成或取消另一环境的登录")
            cancel = threading.Event() if login else None
            worker = threading.Thread(target=self._authenticate, args=(env, cancel), daemon=True)
            if login:
                self.logins[env] = (cancel, worker)
            item.update(status="登录中" if login else "检测中", error="", expires=None)
            self.log(env, "等待浏览器授权" if login else "正在检测凭证")
            worker.start()

    def cancel_login(self, env):
        with self.lock:
            if env not in self.logins or self.auth[env]["status"] != "登录中":
                raise Failure("当前没有等待授权的登录，请查看最新状态")
            self.logins[env][0].set()
            self.auth[env]["status"] = "取消中"

    def _authenticate(self, env, cancel):
        ident = self.catalog.identities[env]
        item = self.auth[env]

        def progress(stage):
            # Serialize the transition to credential export with cancel_login.
            with self.lock:
                if cancel.is_set():
                    raise LoginCancelled()
                item.update(status=stage)

        error = None
        try:
            if cancel is not None:
                expires = self.credentials.refresh(ident, progress, cancel)
            else:
                verify(ident, self.credentials.path)
                expires = item["expires"]
        except Exception as exc:
            error = exc
        with self.lock:
            if cancel is not None:
                self.logins.pop(env, None)
                if cancel.is_set() or isinstance(error, LoginCancelled):
                    item.update(status="已取消", error="", expires=None, checked=None)
                    self.log(env, "已取消登录，保留原有凭证")
                    return
            if error is not None:
                self.fail_auth(env, error, login=cancel is not None)
                return
            item.update(status="有效", expires=expires, checked=time.time())
            self.log(env, "凭证已刷新并验证" if cancel is not None else "凭证有效")

    def fail_auth(self, env, exc, login=False):
        with self.lock:
            error = error_text(exc)
            status = "登录失败" if login else "检测失败"
            self.auth[env].update(status="已过期" if error == "凭证已过期" else status,
                                  error=error, checked=time.time(), expires=None)
            stage = "凭证刷新" if login else "身份检测（aws sts get-caller-identity）"
            if isinstance(exc, Failure):
                stage = exc.stage or stage
                detail = exc.diagnostic
            else:
                detail = exception_summary(exc)
            message = " · ".join(part for part in (status, stage, error, detail) if part)
            self.log(env, message, "error")

    def set_row(self, key, status, clients=None, error=""):
        row = self.rows[key]
        if (row["status"], row["error"], row["clients"]) != (status, error, clients):
            self.log(f'{row["env"]} · {row["local"]}', error or status + (f" · {clients} 个客户端" if clients else ""),
                     "error" if error else "info")
        row.update(status=status, clients=clients, error=error)

    def connect(self, ids):
        with self.lock:
            routes = [self.routes[key] for key in dict.fromkeys(ids)]
            if not routes or len({(r.project, r.env, r.mode, r.group) for r in routes}) != 1:
                raise Failure("请选择同一项目、环境、模块和方案的连接")
            env = routes[0].env
            if self.auth[env]["status"] in AUTH_BUSY:
                raise Failure("请等待凭证操作完成")
            batch = {}
            for r in routes:
                if r.id in self.active or r.id in self.pending:
                    continue
                if any(self.routes[k].local == r.local for k in [*self.active, *self.pending]) or occupied(r.local):
                    self.set_row(r.id, "端口冲突", error=f"端口 {r.local} 已占用，请先断开冲突连接")
                    continue
                self.pending[r.id] = batch[r.id] = object()
                self.set_row(r.id, "启动中")
            if batch:
                threading.Thread(target=self._start, args=(env, batch), daemon=True).start()

    def _start(self, env, batch):
        ident = self.catalog.identities[env]
        try:
            verify(ident, self.credentials.path)
            with self.lock:
                if self.auth[env]["status"] not in AUTH_BUSY:
                    self.auth[env].update(status="有效", error="", checked=time.time())
        except Exception as exc:
            with self.lock:
                if self.auth[env]["status"] not in AUTH_BUSY:
                    self.fail_auth(env, exc)
                for key, ticket in batch.items():
                    if self.pending.get(key) is ticket:
                        del self.pending[key]
                        self.set_row(key, "启动失败", error=error_text(exc))
            return
        for key, ticket in batch.items():
            with self.lock:
                if self.pending.get(key) is not ticket or self.closing.is_set():
                    continue
                del self.pending[key]
                try:
                    route = self.routes[key]
                    if occupied(route.local):
                        raise Failure("端口冲突")
                    self.active[key] = Tunnel(route, ident, self.credentials.path)
                    self.rows[key]["started"] = time.time()
                except Exception as exc:
                    self.set_row(key, "启动失败", error=error_text(exc))

    def disconnect(self, keys):
        with self.lock:
            for key in list(keys):
                self.pending.pop(key, None)
                tunnel = self.active.pop(key, None)
                if tunnel:
                    tunnel.stop()
                self.rows[key]["started"] = None
                self.set_row(key, "已断开")

    def inspect(self):
        with self.lock:
            if not self.active:
                return
            current = self.active.copy()
        try:
            sockets = psutil.net_connections(kind="tcp")
        except (OSError, psutil.Error):
            sockets = None
        with self.lock:
            for key, tunnel in current.items():
                if self.active.get(key) is not tunnel:
                    continue
                try:
                    if sockets is None and tunnel.proc.poll() is None:
                        self.set_row(key, "检测中", error="无法读取本机 TCP 状态")
                        continue
                    status, clients = tunnel.status(sockets)
                    if status != "已启动" and time.time() - self.rows[key]["started"] > 45:
                        raise Failure(tunnel.error or "本地监听未就绪或已中断")
                    self.set_row(key, status, clients)
                except Exception as exc:
                    self.active.pop(key).stop()
                    self.rows[key]["started"] = None
                    self.set_row(key, "启动失败", error=error_text(exc))

    def watch(self):
        while not self.closing.wait(1.5):
            self.dbhub.inspect()
            self.inspect()

    def shutdown(self):
        self.closing.set()
        self.dbhub.shutdown()
        with self.lock:
            waiting = []
            for env, (cancel, worker) in self.logins.items():
                if self.auth[env]["status"] in ("登录中", "取消中"):
                    cancel.set()
                    waiting.append(worker)
            self.disconnect([*self.active, *self.pending])
        for worker in waiting:
            worker.join(timeout=2)
