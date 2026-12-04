"""The one acceptance procedure. CI, the mutation check and the agent step all call accept().

Steps, in order, against the source actually under review:
  1. build      compile kernel, CLI, API and tests (outside the sandbox; compiling runs no candidate code)
  2. audit      every type and member the compiled kernel references is on the reviewed allowlist
  3. tests      characterization tests, run in the sandbox
  4. parity     legacy vs candidate over the corpus; evidence validated, then every difference accounted for
  5. api        the HTTP endpoint returns what the line protocol returns, run in the sandbox
A step that fails stops the procedure; later steps are reported as not run.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import corpus, parity, sandbox

ROOT = Path(__file__).resolve().parent.parent
LEGACY_SRC = ROOT / "legacy" / "estimate.cpp"
REGISTER = ROOT / "factory" / "divergences.json"
ALLOWLIST = ROOT / "factory" / "kernel-allowlist.txt"
TRUSTED_MODERN = ROOT / "modern"  # the audit tool always comes from the trusted tree, never the candidate


@dataclass
class Result:
    steps: list = field(default_factory=list)  # (name, ok, detail)
    summary: dict = field(default_factory=dict)
    diffs: list = field(default_factory=list)
    open_: list = field(default_factory=list)
    evidence: list = field(default_factory=list)
    provenance: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return all(ok for _, ok, _ in self.steps) and len(self.steps) == len(STEPS)

    def verdict(self) -> str:
        failed = [n for n, ok, _ in self.steps if not ok]
        if failed:
            return "rejected at " + ", ".join(failed)
        return parity.verdict(self.summary) if self.summary else "incomplete"


STEPS = ["build", "audit", "tests", "parity", "api"]


def dotnet_path() -> str:
    import os
    import shutil
    return os.path.realpath(shutil.which("dotnet") or "dotnet")


def sh(cmd, cwd=None) -> str:
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError((p.stdout[-1500:] + p.stderr[-1500:]).strip())
    return p.stdout


def sha(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()[:12]


def kernel_output(name: str, p: subprocess.CompletedProcess) -> list[str]:
    """A kernel's rows, only if the process succeeded. Output from a crashed or failing run is not evidence."""
    if p.returncode != 0:
        raise RuntimeError(f"{name} kernel exited {p.returncode}: {(p.stderr or '').strip()[-300:]}")
    return p.stdout.splitlines()


def build_legacy(out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    exe = out / "legacy"
    sh(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", "-o", str(exe), str(LEGACY_SRC)])
    return exe


def dotnet_build(project: Path, out: Path) -> None:
    sh(["dotnet", "build", str(project), "-c", "Release", "-o", str(out), "--nologo", "-v", "q"])


def source_digest(src: Path) -> str:
    files = sorted(p for p in src.rglob("*.cs") if {"bin", "obj"}.isdisjoint(p.relative_to(src).parts))
    return sha(b"".join(p.read_bytes() for p in files))


def git_state() -> tuple[str, bool]:
    try:
        commit = sh(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT).strip()
        dirty = bool(sh(["git", "status", "--porcelain", "--", "legacy", "modern", "factory", "scripts"], cwd=ROOT).strip())
        return commit, dirty
    except RuntimeError:
        return "unknown", True


def accept(src: Path, jobs: int, work: Path | None = None, steps: list[str] | None = None,
           stop_on_fail: bool = True) -> Result:
    steps = steps or STEPS
    res = Result()
    tmp = tempfile.TemporaryDirectory() if work is None else None
    work = Path(tmp.name) if tmp else work
    try:
        _run(src, jobs, work, steps, res, stop_on_fail)
    finally:
        if tmp:
            tmp.cleanup()
    return res


def _run(src: Path, jobs_n: int, work: Path, steps: list[str], res: Result, stop_on_fail: bool) -> None:
    bins = work / "bin"
    commit, dirty = git_state()
    job_lines = corpus.generate(jobs_n)
    res.provenance = {"legacy_sha": sha(LEGACY_SRC.read_bytes()), "modern_sha": source_digest(src),
                      "corpus_sha": sha("\n".join(job_lines)), "commit": commit, "dirty": dirty,
                      "sandbox": "bubblewrap" if sandbox.available() else "none (FACTORY_ALLOW_UNSANDBOXED)"}

    def step(name, fn):
        if res.steps and not res.steps[0][1]:
            return  # nothing runs without a build
        if stop_on_fail and res.steps and not res.steps[-1][1]:
            return
        if name not in steps:
            res.steps.append((name, True, "skipped by caller"))
            return
        try:
            ok, detail = fn()
        except (RuntimeError, sandbox.SandboxUnavailable, subprocess.TimeoutExpired) as e:
            ok, detail = False, str(e).splitlines()[-1][:400] if str(e) else type(e).__name__
        res.steps.append((name, ok, detail))

    def do_build():
        for proj, out in (("Estimator.Cli", "cli"), ("Estimator.Api", "api"), ("Estimator.Tests", "tests")):
            dotnet_build(src / proj / f"{proj}.csproj", bins / out)
        dotnet_build(TRUSTED_MODERN / "Estimator.Audit" / "Estimator.Audit.csproj", bins / "audit")
        build_legacy(bins)
        return True, "kernel, CLI, API, tests and legacy built"

    def do_audit():
        p = subprocess.run(["dotnet", str(bins / "audit" / "Estimator.Audit.dll"), str(bins / "cli" / "Estimator.Core.dll"),
                            str(ALLOWLIST)], capture_output=True, text=True)
        return p.returncode == 0, p.stdout.strip().replace("\n", "; ")[-600:]

    def do_tests():
        p = sandbox.run(["dotnet", str(bins / "tests" / "Estimator.Tests.dll")], [str(bins)])
        fails = [l for l in p.stdout.splitlines() if l.startswith("FAIL")]
        return p.returncode == 0, (p.stdout.strip().splitlines() or ["no output"])[-1] if not fails else "; ".join(fails)[:600]

    def do_parity():
        stdin = "\n".join(job_lines) + "\n"
        legacy = kernel_output("legacy", subprocess.run([str(bins / "legacy")], input=stdin, capture_output=True,
                                                         text=True, timeout=600))
        modern = kernel_output("modern", sandbox.run(["dotnet", str(bins / "cli" / "Estimator.Cli.dll")], [str(bins)],
                                                      stdin=stdin))
        res.evidence = parity.validate("legacy", job_lines, legacy) + parity.validate("modern", job_lines, modern)
        res.diffs = parity.compare(job_lines, legacy, modern)  # computed for diagnosis; invalid evidence still fails
        res.open_ = parity.unexplained(res.diffs, parity.load_register(REGISTER))
        res.summary = parity.summarize(res.diffs, res.open_, len(job_lines), res.evidence)
        (work / "jobs.txt").write_text(stdin, encoding="utf-8")
        (work / "cli.txt").write_text("\n".join(modern) + "\n")
        return not res.evidence and not res.open_, parity.verdict(res.summary)

    def do_api():
        if not res.summary:
            return False, "API parity requires line-protocol evidence from the parity step in the same run"
        import shutil
        shutil.copy(ROOT / "scripts" / "api_parity.py", work / "api_parity.py")  # mount nothing from the checkout
        p = sandbox.run(["python3", str(work / "api_parity.py"), str(bins / "api" / "Estimator.Api.dll"),
                         str(work / "jobs.txt"), str(work / "cli.txt"), dotnet_path()], [str(bins), str(work)])
        out = (p.stdout.strip().splitlines() or [p.stderr.strip()[-300:] or "no output"])[-1]
        return p.returncode == 0, out

    for name, fn in (("build", do_build), ("audit", do_audit), ("tests", do_tests), ("parity", do_parity), ("api", do_api)):
        step(name, fn)


def report_md(res: Result) -> str:
    head = ["# Acceptance report", "", f"**Verdict: {res.verdict()}**", "", "| step | result | detail |", "|---|---|---|"]
    head += [f"| {n} | {'pass' if ok else '**fail**'} | {d.replace('|', '/')} |" for n, ok, d in res.steps]
    ran = {n for n, _, _ in res.steps}
    head += [f"| {n} | not run | |" for n in STEPS if n not in ran]
    body = parity.report_md(res.summary, res.diffs, res.open_, res.evidence, res.provenance) if res.summary else ""
    return "\n".join(head) + "\n\n" + body
