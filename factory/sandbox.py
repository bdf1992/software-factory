"""Run compiled candidate code with no secrets, no network and a read-only filesystem.

Compilation happens outside: the proposal can only replace a method body inside project files the
factory owns, and compiling C# does not execute it. Everything that *runs* candidate code goes
through run() here. With bubblewrap available the process gets a fresh mount, network, PID and IPC
namespace, a cleared environment, a private /tmp, read-only binds of the built artifacts, and a CPU
limit. Without bubblewrap the factory refuses to run candidates unless FACTORY_ALLOW_UNSANDBOXED=1,
which is meant for local development on trusted code only.
"""
from __future__ import annotations

import os
import resource
import shutil
import subprocess

CPU_SECONDS = 120
CLEAN_ENV = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/tmp", "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
             "DOTNET_NOLOGO": "1", "LANG": "C.UTF-8"}


class SandboxUnavailable(RuntimeError):
    pass


def available() -> bool:
    if not shutil.which("bwrap"):
        return False
    p = subprocess.run(["bwrap", "--ro-bind", "/", "/", "--unshare-all", "true"], capture_output=True)
    return p.returncode == 0


def _limits():
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_SECONDS, CPU_SECONDS))


def command(cmd: list[str], ro_dirs: list[str]) -> tuple[list[str], dict]:
    """The argv and environment that run cmd inside the sandbox, with ro_dirs visible at the same paths."""
    exe = shutil.which(cmd[0]) or cmd[0]
    cmd = [os.path.realpath(exe)] + cmd[1:]  # absolute, so the cleared PATH inside cannot redirect it
    if available():
        argv = [shutil.which("bwrap"), "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp"]
        for d in ro_dirs:
            argv += ["--ro-bind", d, d]
        argv += ["--unshare-all", "--die-with-parent", "--new-session", "--clearenv"]
        for k, v in CLEAN_ENV.items():
            argv += ["--setenv", k, v]
        return argv + ["--chdir", "/tmp", "--"] + cmd, {}
    if os.environ.get("FACTORY_ALLOW_UNSANDBOXED") == "1":
        return cmd, dict(CLEAN_ENV)
    raise SandboxUnavailable("bubblewrap is not available; refusing to run candidate code "
                             "(set FACTORY_ALLOW_UNSANDBOXED=1 only for trusted local code)")


def run(cmd: list[str], ro_dirs: list[str], stdin: str = "", timeout: int = 600) -> subprocess.CompletedProcess:
    argv, env = command(cmd, ro_dirs)
    return subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=timeout,
                          env=env or {}, preexec_fn=_limits)
