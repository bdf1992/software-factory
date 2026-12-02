"""Software factory for moving a legacy C++ kernel to .NET without changing a cent.

    python -m factory build          compile both kernels into .factory/bin
    python -m factory inventory      list migration units and their status
    python -m factory parity         run both kernels over the corpus; gate on unexplained divergences
    python -m factory mutants        prove the harness catches the classic migration mistakes
    python -m factory migrate UNIT   agent proposes a port of one unit; produces a review packet only
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import corpus, parity

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / ".factory"
LEGACY_SRC = ROOT / "legacy" / "estimate.cpp"
MODERN = ROOT / "modern"
CS_FILE = Path("Estimator.Core") / "Estimator.cs"
REGISTER = ROOT / "factory" / "divergences.json"
LEDGER = ROOT / "factory" / "units.json"


def sh(cmd, cwd=None) -> str:
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))} failed:\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}")
    return p.stdout


def sha(data: str | bytes) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()[:12]


def build_legacy(out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    exe = out / "legacy"
    sh(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", "-o", str(exe), str(LEGACY_SRC)])
    return exe


def build_modern(src: Path, out: Path) -> list[str]:
    sh(["dotnet", "build", str(src / "Estimator.Cli" / "Estimator.Cli.csproj"), "-c", "Release", "-o", str(out),
        "--nologo", "-v", "q"])
    return ["dotnet", str(out / "Estimator.Cli.dll")]


def modern_digest(src: Path) -> str:
    files = sorted(p for p in src.rglob("*.cs") if "/bin/" not in str(p) and "/obj/" not in str(p))
    return sha(b"".join(p.read_bytes() for p in files))


def git_state() -> tuple[str, bool]:
    try:
        commit = sh(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT).strip()
        dirty = bool(sh(["git", "status", "--porcelain", "--", "legacy", "modern", "factory"], cwd=ROOT).strip())
        return commit, dirty
    except RuntimeError:
        return "unknown", True


def run_parity(legacy_cmd, modern_cmd, jobs: list[str], modern_src: Path) -> tuple[dict, list[dict], list[dict], dict]:
    legacy_out = parity.run(legacy_cmd, jobs)
    modern_out = parity.run(modern_cmd, jobs)
    diffs = parity.compare(legacy_out, modern_out)
    open_ = parity.unexplained(diffs, parity.load_register(REGISTER))
    commit, dirty = git_state()
    prov = {"legacy_sha": sha(LEGACY_SRC.read_bytes()), "modern_sha": modern_digest(modern_src),
            "corpus_sha": sha("\n".join(jobs)), "commit": commit, "dirty": dirty}
    return parity.summarize(diffs, len(jobs)), diffs, open_, prov


# ---------------------------------------------------------------- commands

def cmd_build(a) -> int:
    build_legacy(WORK / "bin")
    build_modern(MODERN, WORK / "bin" / "modern")
    print("built legacy and modern kernels into .factory/bin")
    return 0


def units_in_cpp() -> list[str]:
    return re.findall(r"// unit:(\w+)", LEGACY_SRC.read_text())


def cs_unit(text: str, unit: str) -> str | None:
    m = re.search(rf"// unit:{unit} begin\n(.*?)\n\s*// unit:{unit} end", text, re.S)
    return m.group(1) if m else None


def cpp_unit(unit: str) -> str:
    text = LEGACY_SRC.read_text()
    m = re.search(rf"// unit:{unit}.*?\n(.*?\n}}\n)", text, re.S)
    return m.group(1) if m else ""


def cmd_inventory(a) -> int:
    ledger = json.loads(LEDGER.read_text())
    cs = (MODERN / CS_FILE).read_text()
    print(f"{'unit':<12} {'C++':<5} {'C#':<5} status")
    missing = 0
    for u in units_in_cpp():
        has_cs = cs_unit(cs, u) is not None
        missing += not has_cs
        print(f"{u:<12} {'yes':<5} {'yes' if has_cs else 'NO':<5} {ledger.get(u, {}).get('status', 'unrecorded')}")
    return 1 if missing else 0


def cmd_parity(a) -> int:
    jobs = corpus.generate(a.jobs)
    legacy = [str(build_legacy(WORK / "bin"))]
    modern = build_modern(MODERN, WORK / "bin" / "modern")
    summary, diffs, open_, prov = run_parity(legacy, modern, jobs, MODERN)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps({"provenance": prov, "summary": summary, "divergences": diffs}, indent=2))
    out.with_suffix(".md").write_text(parity.report_md(summary, diffs, open_, prov))
    print(json.dumps(summary, indent=2))
    print("GATE:", "PASS" if not open_ else f"FAIL {len(open_)} unexplained divergences")
    return 1 if open_ else 0


def apply_patch(src_root: Path, find: str, replace: str) -> None:
    f = src_root / CS_FILE
    text = f.read_text()
    if text.count(find) != 1:
        raise RuntimeError(f"patch target must occur exactly once: {find[:60]!r}")
    f.write_text(text.replace(find, replace))


def copy_modern(tmp: Path) -> Path:
    dst = tmp / "modern"
    shutil.copytree(MODERN, dst, ignore=shutil.ignore_patterns("bin", "obj"))
    return dst


def cmd_mutants(a) -> int:
    """Each mutant is a mistake a careful engineer could make while porting. All must be caught."""
    mutants = json.loads((ROOT / "factory" / "mutants.json").read_text())
    jobs = corpus.generate(a.jobs)
    legacy = [str(build_legacy(WORK / "bin"))]
    escaped = 0
    rows = []
    for m in mutants:
        with tempfile.TemporaryDirectory() as tmp:
            src = copy_modern(Path(tmp))
            apply_patch(src, m["find"], m["replace"])
            modern = build_modern(src, Path(tmp) / "out")
            summary, _, open_, _ = run_parity(legacy, modern, jobs, src)
        caught = len(open_) > 0
        escaped += not caught
        fields = ",".join(sorted(summary["by_field"])) or "-"
        rows.append((m["id"], caught, summary["jobs_affected"], fields, m["why"]))
        print(f"{'CAUGHT ' if caught else 'ESCAPED'} {m['id']:<22} jobs={summary['jobs_affected']:<5} fields={fields}")
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    md = ["# Mutation check", "", f"{len(mutants) - escaped} of {len(mutants)} seeded porting mistakes caught by parity.", "",
          "| mutant | caught | jobs affected | fields | the mistake |", "|---|---|---|---|---|"]
    md += [f"| {i} | {'yes' if c else '**no**'} | {n} | {f} | {w} |" for i, c, n, f, w in rows]
    out.with_suffix(".md").write_text("\n".join(md) + "\n")
    print("GATE:", "PASS" if not escaped else f"FAIL {escaped} mutants escaped")
    return 1 if escaped else 0


def cmd_migrate(a) -> int:
    from . import agent
    return agent.migrate(a.unit, live=a.live, jobs=a.jobs, out_dir=Path(a.out),
                         proposal_file=Path(a.proposal) if a.proposal else None)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="factory", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    sub.add_parser("inventory")
    for name in ("parity", "mutants"):
        s = sub.add_parser(name)
        s.add_argument("--jobs", type=int, default=5000)
        s.add_argument("--out", default=str(WORK / "reports" / name))
    m = sub.add_parser("migrate")
    m.add_argument("unit")
    m.add_argument("--live", action="store_true", help="call the model (needs ANTHROPIC_API_KEY and FACTORY_MODEL)")
    m.add_argument("--proposal", help="run a supplied proposal (human or another agent) through the same gate")
    m.add_argument("--jobs", type=int, default=2000)
    m.add_argument("--out", default=str(WORK / "review"))
    a = p.parse_args(argv)
    return {"build": cmd_build, "inventory": cmd_inventory, "parity": cmd_parity, "mutants": cmd_mutants,
            "migrate": cmd_migrate}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
