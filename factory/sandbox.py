"""Run compiled candidate code with a cleared environment, no network, and a minimal read-only filesystem.

Compilation happens outside: the proposal can only replace a method body inside project files the
factory owns, and compiling C# does not execute it. Everything that *runs* candidate code goes
through run() here. With bubblewrap available the process gets a fresh mount, network, PID and IPC
namespace, a cleared environment, a private /tmp, and a CPU limit. The filesystem it sees is only:
system directories (/usr, /etc and the merged-/usr links), the .NET and Python installations, and
the directories the caller names (build output). Home directories, the repository checkout and the
CI runner's files are not mounted, so they do not exist inside. Without bubblewrap the factory refuses to run candidates unless FACTORY_ALLOW_UNSANDBOXED=1,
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


SYSTEM_DIRS = ["/usr", "/etc", "/lib", "/lib64", "/bin", "/sbin"]


def tool_root(name: str) -> str | None:
    """Installation root of a tool on PATH: the parent of its bin/ directory, or its own directory."""
    exe = shutil.which(name)
    if not exe:
        return None
    d = os.path.dirname(os.path.realpath(exe))
    return os.path.dirname(d) if os.path.basename(d) == "bin" else d


def mounts(ro_dirs: list[str]) -> list[str]:
    args = []
    for d in SYSTEM_DIRS:
        if os.path.islink(d):
            args += ["--symlink", os.readlink(d), d]
        elif os.path.isdir(d):
            args += ["--ro-bind", d, d]
    roots = [r for r in (tool_root("dotnet"), tool_root("python3")) if r and not r.startswith("/usr/")]
    for d in roots + list(ro_dirs):
        args += ["--ro-bind", d, d]
    return args


def command(cmd: list[str], ro_dirs: list[str]) -> tuple[list[str], dict]:
    """The argv and environment that run cmd inside the sandbox, with ro_dirs visible at the same paths."""
    exe = shutil.which(cmd[0]) or cmd[0]
    cmd = [os.path.realpath(exe)] + cmd[1:]  # absolute, so the cleared PATH inside cannot redirect it
    if available():
        argv = [shutil.which("bwrap"), "--tmpfs", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp"]
        argv += mounts(ro_dirs)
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
