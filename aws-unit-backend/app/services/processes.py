import os
import socket
import subprocess
import threading
import psutil
from .credentials import aws_env, aws_failure, Failure, NO_WINDOW


def occupied(port, host="127.0.0.1"):
    with socket.socket() as sock:
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind((host, port))
            return False
        except OSError:
            return True


class ManagedProcess:
    """Own a hidden child and its Windows job, including any descendants."""

    def __init__(self, args, **kwargs):
        self.job = None
        if os.name == "nt":
            import win32job
            from uuid import uuid4
            self.job = win32job.CreateJobObject(None, "AWSUnite-" + uuid4().hex)
            info = win32job.QueryInformationJobObject(self.job, win32job.JobObjectExtendedLimitInformation)
            info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            win32job.SetInformationJobObject(self.job, win32job.JobObjectExtendedLimitInformation, info)
        self.proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stderr=subprocess.STDOUT,
                                     creationflags=NO_WINDOW, **kwargs)
        if self.job:
            try:
                import win32api
                handle = win32api.OpenProcess(0x0101, False, self.proc.pid)
                try:
                    win32job.AssignProcessToJobObject(self.job, handle)
                finally:
                    handle.Close()
            except Exception:
                self.proc.kill()
                self.job.Close()
                self.proc.wait()
                raise Failure("无法托管本机子进程") from None

    def stop(self):
        if self.job:
            self.job.Close()
            self.job = None
        elif self.proc.poll() is None:
            self.proc.terminate()
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()


class Tunnel(ManagedProcess):
    def __init__(self, route, identity, path):
        self.error = ""
        self.port = route.local
        args = ["aws", "ssm", "start-session", "--profile", identity.profile,
                "--region", identity.region, "--target", route.target,
                "--document-name", "AWS-StartPortForwardingSessionToRemoteHost",
                "--parameters", f"host={route.host},portNumber={route.remote},localPortNumber={route.local}"]
        super().__init__(args, env=aws_env(identity, path), stdout=subprocess.PIPE)
        threading.Thread(target=self._consume, daemon=True).start()

    def _consume(self):
        with self.proc.stdout as pipe:
            for line in pipe:
                if any(word in line.lower() for word in (b"error", b"failed", b"exception", b"denied", b"not found")):
                    self.error = aws_failure(line)

    def status(self, sockets):
        if self.proc.poll() is not None:
            raise Failure(self.error or "隧道进程已退出")
        try:
            parent = psutil.Process(self.proc.pid)
            owners = {parent.pid, *(p.pid for p in parent.children(recursive=True))}
        except psutil.Error:
            return "检测中", None
        found = [s for s in sockets if s.pid in owners and s.laddr and s.laddr.port == self.port]
        if not any(s.status == psutil.CONN_LISTEN for s in found):
            return "启动中", None
        return "已启动", sum(s.status == psutil.CONN_ESTABLISHED for s in found)
