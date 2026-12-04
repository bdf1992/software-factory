"""Software factory for moving a legacy C++ kernel to .NET without changing a cent.

    python -m factory inventory      list migration units and their status
    python -m factory accept         the full acceptance procedure on the current port (what CI runs)
    python -m factory mutants        prove the procedure rejects the classic migration mistakes
    python -m factory propose UNIT   ask a model for a port of one unit (needs the API key; runs nothing)
    python -m factory review UNIT --proposal FILE
                                     run a proposal through the same acceptance procedure; write REVIEW.md
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

from . import corpus
from .accept import ROOT, STEPS, accept, report_md

MODERN = ROOT / "modern"
CS_FILE = Path("Estimator.Core") / "Estimator.cs"
LEGACY_SRC = ROOT / "legacy" / "estimate.cpp"
LEDGER = ROOT / "factory" / "units.json"
WORK = ROOT / ".factory"


def units_in_cpp() -> list[str]:
    return re.findall(r"// unit:(\w+)", LEGACY_SRC.read_text())


def cs_unit_match(text: str, unit: str) -> re.Match[str] | None:
    name = re.escape(unit)
    return re.search(rf"^[ \t]*// unit:{name} begin\n(.*?)\n[ \t]*// unit:{name} end$", text, re.M | re.S)


def cs_unit(text: str, unit: str) -> str | None:
    m = cs_unit_match(text, unit)
    return m.group(1) if m else None


def cpp_unit(unit: str) -> str:
    # The showcase's top-level functions close on their signature line or with a brace at column zero.
    m = re.search(rf"^// unit:{re.escape(unit)}(?=[ \t\n])[^\n]*\n([^\n]*}}\n|(?:(?!^// unit:).)*?^}}\n)",
                  LEGACY_SRC.read_text(), re.M | re.S)
    return m.group(1) if m else ""


def copy_modern(tmp: Path) -> Path:
    dst = tmp / "modern"
    shutil.copytree(MODERN, dst, ignore=shutil.ignore_patterns("bin", "obj"))
    return dst


def replace_unit(src: Path, unit: str, code: str) -> None:
    f = src / CS_FILE
    text = f.read_text()
    m = cs_unit_match(text, unit)
    if m is None:
        raise SystemExit(f"unknown unit: {unit}")
    f.write_text(text[:m.start(1)] + code.strip("\n") + text[m.end(1):])


def write_report(res, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".md").write_text(report_md(res))
    out.with_suffix(".json").write_text(json.dumps({"verdict": res.verdict(), "steps": res.steps, "summary": res.summary,
                                                    "provenance": res.provenance, "evidence": res.evidence,
                                                    "divergences": res.diffs}, indent=2))


def cmd_inventory(a) -> int:
    ledger = json.loads(LEDGER.read_text())
    cs = (MODERN / CS_FILE).read_text()
    print(f"{'unit':<12} {'C++':<5} {'C#':<5} status")
    missing = 0
    for u in units_in_cpp():
        has = cs_unit(cs, u) is not None
        missing += not has
        print(f"{u:<12} {'yes':<5} {'yes' if has else 'NO':<5} {ledger.get(u, {}).get('status', 'unrecorded')}")
    return 1 if missing else 0


def cmd_accept(a) -> int:
    res = accept(MODERN, a.jobs)
    write_report(res, Path(a.out))
    for n, ok, d in res.steps:
        print(f"{'ok  ' if ok else 'FAIL'} {n:<7} {d}")
    print("VERDICT:", res.verdict())
    return 0 if res.ok else 1


def cmd_mutants(a) -> int:
    """Each mutant is a mistake a careful engineer could make while porting. All must be rejected."""
    mutants = json.loads((ROOT / "factory" / "mutants.json").read_text())
    escaped, rows = 0, []
    for m in mutants:
        with tempfile.TemporaryDirectory() as tmp:
            src = copy_modern(Path(tmp))
            f = src / m.get("file", str(CS_FILE))
            text = f.read_text()
            if text.count(m["find"]) != 1:
                raise SystemExit(f"mutant {m['id']}: patch target must occur exactly once")
            f.write_text(text.replace(m["find"], m["replace"]))
            res = accept(src, a.jobs, work=Path(tmp) / "work", steps=m.get("steps", STEPS), stop_on_fail=False)
        caught = not res.ok
        failed_at = ",".join(n for n, ok, _ in res.steps if not ok) or "-"
        escaped += not caught
        jobs = "-"
        if res.summary:
            jobs = str(res.summary["jobs_affected"]) + (" + invalid evidence" if res.summary["invalid_evidence"] else "")
        rows.append((m["id"], caught, failed_at, jobs, m["why"]))
        print(f"{'CAUGHT ' if caught else 'ESCAPED'} {m['id']:<24} by={failed_at:<22} jobs={jobs}")
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    md = ["# Mutation check", "", f"{len(mutants) - escaped} of {len(mutants)} seeded mistakes rejected by the acceptance procedure.",
          f"Each mutant uses {len(corpus.generate(a.jobs)):,} jobs for parity.",
          "", "Every step runs for every mutant, so the table shows each layer that independently rejects it.", "",
          "| mutant | rejected | rejected by | parity: jobs affected | the mistake |", "|---|---|---|---|---|"]
    md += [f"| {i} | {'yes' if c else '**no**'} | {s} | {n} | {w} |" for i, c, s, n, w in rows]
    out.with_suffix(".md").write_text("\n".join(md) + "\n")
    print("GATE:", "PASS" if not escaped else f"FAIL {escaped} mutants escaped")
    return 1 if escaped else 0


def cmd_propose(a) -> int:
    from . import agent
    return agent.propose(a.unit, Path(a.out))


def cmd_review(a) -> int:
    from . import agent
    return agent.review(a.unit, Path(a.proposal), a.jobs, Path(a.out))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="factory", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("inventory")
    for name in ("accept", "mutants"):
        s = sub.add_parser(name)
        s.add_argument("--jobs", type=int, default=20000 if name == "accept" else 5000)
        s.add_argument("--out", default=str(WORK / "reports" / name))
    pr = sub.add_parser("propose")
    pr.add_argument("unit")
    pr.add_argument("--out", default=str(WORK / "proposals"))
    rv = sub.add_parser("review")
    rv.add_argument("unit")
    rv.add_argument("--proposal", required=True)
    rv.add_argument("--jobs", type=int, default=5000)
    rv.add_argument("--out", default=str(WORK / "review"))
    a = p.parse_args(argv)
    return {"inventory": cmd_inventory, "accept": cmd_accept, "mutants": cmd_mutants, "propose": cmd_propose,
            "review": cmd_review}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
