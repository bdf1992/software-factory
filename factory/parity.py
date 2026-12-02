"""Run both kernels over the same jobs and account for every difference."""
from __future__ import annotations

import json
import subprocess
from collections import Counter
from pathlib import Path

OUT_FIELDS = ["id", "up", "sheets", "paper", "press", "ink", "finishing", "subtotal", "total"]
# Which legacy unit owns each output field, so a divergence points at the code to read.
UNIT_FOR = {"up": "imposition", "sheets": "sheets", "paper": "paper", "press": "press", "ink": "ink",
            "finishing": "finishing", "subtotal": "money", "total": "total", "error": "parse"}


def run(cmd: list[str], lines: list[str]) -> list[str]:
    p = subprocess.run(cmd, input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=600)
    if p.returncode != 0:
        raise RuntimeError(f"{cmd[0]} exited {p.returncode}: {p.stderr[-400:]}")
    return p.stdout.splitlines()


def split(row: str) -> dict:
    parts = row.split("|")
    if len(parts) == 3 and parts[1] == "ERROR":
        return {"id": parts[0], "error": parts[2]}
    return dict(zip(OUT_FIELDS, parts))


def compare(legacy: list[str], modern: list[str]) -> list[dict]:
    """One record per (job, field) that differs. Row-count drift is itself a divergence."""
    diffs = []
    if len(legacy) != len(modern):
        diffs.append({"id": "*", "field": "row_count", "legacy": len(legacy), "modern": len(modern), "unit": "io"})
    for a, b in zip(legacy, modern):
        la, lb = split(a), split(b)
        for f in sorted(set(la) | set(lb)):
            if la.get(f) != lb.get(f):
                diffs.append({"id": la.get("id"), "field": f, "legacy": la.get(f), "modern": lb.get(f),
                              "unit": UNIT_FOR.get(f, "?")})
    return diffs


def load_register(path: Path) -> list[dict]:
    return json.loads(path.read_text())["approved"] if path.exists() else []


def unexplained(diffs: list[dict], register: list[dict]) -> list[dict]:
    """A divergence is explained only by an approved register entry for that field (and jobs, if listed)."""
    def ok(d):
        return any(r["field"] == d["field"] and (r.get("jobs") in (None, "all") or d["id"] in r["jobs"])
                   for r in register)
    return [d for d in diffs if not ok(d)]


def summarize(diffs: list[dict], jobs: int) -> dict:
    return {"jobs": jobs, "divergences": len(diffs), "jobs_affected": len({d["id"] for d in diffs}),
            "by_field": dict(Counter(d["field"] for d in diffs)), "by_unit": dict(Counter(d["unit"] for d in diffs))}


def report_md(summary: dict, diffs: list[dict], open_: list[dict], provenance: dict) -> str:
    lines = ["# Parity report", "",
             f"legacy `{provenance['legacy_sha']}` · modern `{provenance['modern_sha']}` · corpus `{provenance['corpus_sha']}` "
             f"· commit `{provenance['commit']}`{' (dirty)' if provenance['dirty'] else ''}", "",
             f"**Gate: {'PASS' if not open_ else 'FAIL'}**: {summary['jobs']} jobs, {summary['divergences']} divergences, "
             f"{len(open_)} unexplained.", ""]
    if summary["by_field"]:
        lines += ["| field | divergences | owning unit |", "|---|---|---|"]
        lines += [f"| {f} | {n} | {UNIT_FOR.get(f, '?')} |" for f, n in sorted(summary["by_field"].items())]
        lines += ["", "First unexplained examples:", "", "| job | field | legacy | modern |", "|---|---|---|---|"]
        lines += [f"| {d['id']} | {d['field']} | {d['legacy']} | {d['modern']} |" for d in open_[:15]]
    return "\n".join(lines) + "\n"
