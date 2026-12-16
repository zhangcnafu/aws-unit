import logging
from logging.handlers import RotatingFileHandler
from contextlib import asynccontextmanager
from pathlib import Path
import secrets
import sys
import threading

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .catalog import Catalog
from .services.manager import Manager, Failure
from .services.shortcuts import create_shortcut, FOLDERS

FROZEN = getattr(sys, "frozen", False)
BASE = Path(sys.executable).parent if FROZEN else Path(__file__).parents[1]
FRONT = Path(sys._MEIPASS) / "front" if FROZEN else BASE.parent / "aws-unit-front" / "dist"
CONFIG = BASE / "config" / "connections.local.json"
LOGS = BASE / "logs"
activity = logging.getLogger("aws_unite.activity")


def configure_logging():
    if activity.handlers:
        return
    try:
        LOGS.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(LOGS / "activity.log", maxBytes=500_000,
                                      backupCount=3, encoding="utf-8")
    except OSError:
        raise RuntimeError(f"无法写入日志，请将程序放到有写入权限的文件夹。\n{LOGS}") from None
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    activity.addHandler(handler)
    activity.setLevel(logging.INFO)
    activity.propagate = False


def load_manager():
    configure_logging()
    try:
        catalog = Catalog.model_validate_json(CONFIG.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        # Avoid logging the validation exception, which can include profile values.
        activity.error("启动失败 | 无法读取连接配置 %s (%s)", CONFIG.name, type(exc).__name__)
        raise RuntimeError(f"无法读取连接配置，请检查文件及格式。\n{CONFIG}") from None
    return Manager(catalog)


class Selection(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=100)


def create_app(manager, token="", port=8765):
    @asynccontextmanager
    async def lifespan(app):
        threading.Thread(target=manager.watch, daemon=True).start()
        try:
            yield
        finally:
            manager.shutdown()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.first_request = threading.Event()

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        host = f"127.0.0.1:{port}"
        origin = request.headers.get("origin")
        allowed = {f"http://{host}"}
        if not token:
            allowed.add("http://127.0.0.1:5173")
        if request.headers.get("host") != host or (origin and origin not in allowed):
            return JSONResponse({"detail": "仅允许本机应用访问"}, 403)
        if request.url.path.startswith("/api/") and not secrets.compare_digest(
                request.headers.get("x-unite", ""), token or "development"):
            return JSONResponse({"detail": "应用会话已失效"}, 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(Failure)
    async def handle(request, exc):
        return JSONResponse({"detail": str(exc)}, 409)

    @app.get("/api/state")
    def state():
        app.state.first_request.set()
        return manager.state()

    def project_hub(project: str):
        if project != "dpackwebnew":
            raise HTTPException(404, "该项目尚未配置 DBHub MCP")
        return manager.dbhub

    @app.get("/api/dbhub/{project}")
    def dbhub(project: str):
        return project_hub(project).snapshot()

    @app.post("/api/dbhub/{project}/{action}")
    def dbhub_action(project: str, action: str):
        if action not in ("start", "stop"):
            raise HTTPException(404, "未知 DBHub 操作")
        return project_hub(project).snapshot(action)

    @app.post("/api/shortcuts/{location}")
    def shortcut(location: str):
        if location not in FOLDERS:
            raise HTTPException(404, "未知快捷方式位置")
        try:
            notice = create_shortcut(location)
        except Failure as exc:
            manager.log("快捷方式", f"{location} · {exc}", "error")
            raise
        manager.log("快捷方式", notice)
        return {**manager.state(), "notice": notice}

    @app.post("/api/auth/{env}/{action}")
    def auth(env: str, action: str):
        if action == "cancel":
            manager.cancel_login(env)
        elif action in ("check", "login"):
            manager.authenticate(env, action == "login")
        else:
            raise HTTPException(404)
        return manager.state()

    @app.post("/api/tunnels/{action}")
    def tunnels(action: str, selection: Selection):
        if any(key not in manager.routes for key in selection.ids):
            raise HTTPException(400, "未知连接")
        if action == "start":
            manager.connect(selection.ids)
        elif action == "stop":
            manager.disconnect(selection.ids)
        elif action == "check":
            manager.inspect()
            manager.log("状态检测", "已检查托管的隧道进程和本地监听")
        else:
            raise HTTPException(404)
        return manager.state()

    if FRONT.exists():
        app.mount("/", StaticFiles(directory=FRONT, html=True))
    return app


def development():
    return create_app(load_manager())
