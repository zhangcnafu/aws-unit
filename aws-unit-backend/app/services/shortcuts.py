"""Current-user Windows shortcuts. Destinations and commands are chosen locally."""
from pathlib import Path
import subprocess
import sys
import tempfile

from .credentials import Failure


FOLDERS = {
    "desktop": Path("Desktop"),
    "start-menu": Path("AppData/Roaming/Microsoft/Windows/Start Menu/Programs"),
}
DESCRIPTION = "AWS Unite · 数据库端口转发"


def launch_target():
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable)
        return exe, "", exe.parent, exe

    backend = Path(__file__).resolve().parents[2]
    entry = backend / "desktop.py"
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.is_file() or not entry.is_file():
        raise Failure("未找到 pythonw.exe 或 desktop.py，请检查桌面开发环境")
    icon = backend.parent / "build" / "unite.ico"
    return pythonw, subprocess.list2cmdline([str(entry)]), backend, icon if icon.is_file() else pythonw


def _save_link(path, target, arguments, working_dir, icon):
    import pythoncom
    from win32com.shell import shell

    def new_link():
        return pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER,
                                          shell.IID_IShellLink)

    exists = path.exists()
    if path.is_symlink() or path.is_dir():
        raise Failure("已存在同名链接或目录，请先检查 AWS Unite.lnk")
    if exists:
        previous = new_link()
        previous.QueryInterface(pythoncom.IID_IPersistFile).Load(str(path))
        if previous.GetDescription() != DESCRIPTION:
            raise Failure("已有同名快捷方式，请先重命名原来的 AWS Unite.lnk")
    link = new_link()
    link.SetPath(str(target))
    link.SetArguments(arguments)
    link.SetWorkingDirectory(str(working_dir))
    link.SetIconLocation(str(icon), 0)
    link.SetDescription(DESCRIPTION)
    # Write a fresh link so a previous version's arguments or flags cannot carry over.
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        staged = Path(folder) / path.name
        link.QueryInterface(pythoncom.IID_IPersistFile).Save(str(staged), True)
        if exists:
            staged.replace(path)
        else:
            staged.rename(path)
    return exists


def create_shortcut(location):
    if location not in FOLDERS:
        raise Failure("未知快捷方式位置")
    if sys.platform != "win32":
        raise Failure("快捷方式仅支持 Windows")
    import pythoncom

    try:
        path = Path.home() / FOLDERS[location] / "AWS Unite.lnk"
        target = launch_target()
        path.parent.mkdir(parents=True, exist_ok=True)
        # FastAPI runs sync handlers on worker threads without a COM apartment.
        pythoncom.CoInitialize()
        try:
            updated = _save_link(path, *target)
        finally:
            pythoncom.CoUninitialize()
    except (OSError, pythoncom.com_error) as exc:
        code = getattr(exc, "hresult", None) or getattr(exc, "winerror", None) or exc.errno
        raise Failure(f"快捷方式写入失败，请检查同名文件和目录权限（错误码 {code}）") from None
    place = "桌面" if location == "desktop" else "开始菜单"
    return f"已{'更新' if updated else '创建'}{place}快捷方式"
