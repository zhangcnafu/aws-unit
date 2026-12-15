import ctypes
import secrets
import socket
import sys
import threading
import time

import pystray
from PIL import Image, ImageDraw
import uvicorn
import webview
import win32api
import win32event
from app.main import FRONT, LOGS, activity, configure_logging, create_app, load_manager

NAME = "AWS Unite"
SMOKE = "--smoke-test" in sys.argv


def logo():
    icon = Image.new("RGBA", (64, 64))
    draw = ImageDraw.Draw(icon)
    draw.rounded_rectangle((0, 0, 63, 63), 16, fill="#156858")
    draw.line([(15, 17), (15, 37), (23, 46), (38, 46), (48, 37), (48, 17)], fill="white", width=7)
    draw.ellipse((41, 10, 55, 24), fill="#c1f675")
    return icon


def main():
    # Smoke tests use an isolated window and never signal a user's live instance.
    name = r"Local\AWSUnite.SmokeTest" if SMOKE else r"Local\AWSUnite.ShowWindow"
    event = win32event.CreateEvent(None, False, False, name)
    if win32api.GetLastError() == 183:
        if SMOKE:
            sys.exit(3)
        win32event.SetEvent(event)
        return
    configure_logging()
    activity.info("应用启动 | %s", "启动检查" if SMOKE else "桌面程序")
    if not (FRONT / "index.html").exists():
        raise RuntimeError("未找到前端资源，请先在项目根目录运行 npm run build。")
    manager = load_manager()
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    token = secrets.token_urlsafe(32)
    app = create_app(manager, token, port)
    server = uvicorn.Server(uvicorn.Config(app, log_config=None,
                                           access_log=False, log_level="error", timeout_keep_alive=2))
    worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    worker.start()
    for _ in range(150):
        if server.started:
            break
        time.sleep(0.05)
    if not server.started:
        raise RuntimeError("本地服务启动失败")
    window = webview.create_window(NAME, f"http://127.0.0.1:{port}/#{token}",
                                   width=1220, height=825, min_size=(900, 650),
                                   background_color="#f5f7f8", text_select=True, hidden=SMOKE)
    exiting = threading.Event()

    def show():
        window.show()
        window.restore()

    def close():
        if not exiting.is_set():
            window.hide()
            return False

    def quit_app():
        exiting.set()
        window.destroy()

    tray = pystray.Icon("aws-unite", logo(), NAME, pystray.Menu(
        pystray.MenuItem("显示窗口", show, default=True),
        pystray.MenuItem("断开全部连接", lambda: manager.disconnect(list(manager.rows))),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("退出", quit_app)))
    window.events.closing += close

    def watch():
        if SMOKE:
            app.state.first_request.wait(18)
            quit_app()
            return
        threading.Thread(target=tray.run, daemon=True).start()
        while not exiting.is_set():
            if win32event.WaitForSingleObject(event, 1000) == 0:
                show()
            tray.title = f"{NAME} · {len(manager.active)} 条运行中的隧道"

    try:
        webview.start(watch, gui="edgechromium", private_mode=True)
    finally:
        exiting.set()
        if not SMOKE:
            tray.stop()
        server.should_exit = True
        worker.join(5)
        manager.shutdown()
    if SMOKE and not app.state.first_request.is_set():
        activity.error("启动检查 | 未收到界面状态请求")
        sys.exit(2)
    activity.info("应用退出 | %s", "启动检查通过" if SMOKE else "桌面程序已关闭")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        if activity.handlers:
            activity.error("启动异常 | %s", type(exc).__name__)
        if SMOKE:
            if activity.handlers:
                (LOGS / "startup-test.log").write_text(f"启动检查失败 ({type(exc).__name__})，请查看 activity.log。", encoding="utf-8")
            sys.exit(1)
        message = str(exc) if type(exc) is RuntimeError else "应用启动失败，请检查 WebView2 运行时和程序文件。"
        ctypes.windll.user32.MessageBoxW(0, message, NAME, 16)
        sys.exit(1)
