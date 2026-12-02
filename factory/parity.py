"""Run both kernels over the same jobs and account for every difference.

Evidence is validated before it is compared: each kernel must return exactly one well-formed row
per submitted job, in order, with the right job id. Agreement between two empty or malformed
streams is not agreement.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

OUT_FIELDS = ["id", "up", "sheets", "paper", "press", "ink", "finishing", "subtotal", "total"]
ERROR_REASONS = {"malformed", "invalid_job", "does_not_fit"} | {f"missing_{k}" for k in
                 ["id", "qty", "fw", "fh", "sw", "sh", "stock", "cf", "cb", "bleed", "mr", "rate", "sph", "spoil",
                  "markup", "rush", "cuts"]}
INT = re.compile(r"-?[0-9]+")
MONEY = re.compile(r"-?[0-9]+\.[0-9]{2}")
# Which legacy unit owns each output field, so a divergence points at the code to read.
UNIT_FOR = {"up": "imposition", "sheets": "sheets", "paper": "paper", "press": "press", "ink": "ink",
            "finishing": "finishing", "subtotal": "money", "total": "total", "error": "parse"}
REGISTER_KEYS = {"input_sha", "field", "legacy", "modern", "reason", "approved_by", "date"}


def input_sha(job_line: str) -> str:
    """Stable job identity: the exact input text, independent of corpus size or position."""
    return hashlib.sha256(job_line.encode()).hexdigest()[:16]


def expected_id(job_line: str) -> str:
    kv = dict(p.split("=", 1) for p in job_line.split(";") if "=" in p)
    return kv.get("id", "?")


def split(row: str) -> dict:
    parts = row.split("|")
    if len(parts) == 3 and parts[1] == "ERROR":
        return {"id": parts[0], "error": parts[2]}
    return dict(zip(OUT_FIELDS, parts))


def row_problem(row: str, want_id: str) -> str | None:
    parts = row.split("|")
    if not parts or parts[0] != want_id:
        return f"expected job {want_id}, got {parts[0] if parts else 'nothing'}"
    if len(parts) == 3 and parts[1] == "ERROR":
        return None if parts[2] in ERROR_REASONS else f"unknown error reason {parts[2]!r}"
    if len(parts) != len(OUT_FIELDS):
        return f"{len(parts)} fields, expected {len(OUT_FIELDS)}"
    if not (INT.fullmatch(parts[1]) and INT.fullmatch(parts[2]) and all(MONEY.fullmatch(p) for p in parts[3:])):
        return "malformed field values"
    return None


def validate(name: str, jobs: list[str], rows: list[str]) -> list[str]:
    """Problems with one kernel's evidence, independent of the other kernel."""
    problems = []
    if len(rows) != len(jobs):
        problems.append(f"{name}: {len(rows)} rows for {len(jobs)} jobs")
    for job, row in zip(jobs, rows):
        p = row_problem(row, expected_id(job))
        if p:
            problems.append(f"{name}: {p}")
            if len(problems) >= 20:
                break
    return problems


def compare(jobs: list[str], legacy: list[str], modern: list[str]) -> list[dict]:
    """One record per (job, field) that differs, keyed by the job's input identity."""
    diffs = []
    for job, a, b in zip(jobs, legacy, modern):
        la, lb = split(a), split(b)
        for f in sorted(set(la) | set(lb)):
            if la.get(f) != lb.get(f):
                diffs.append({"id": la.get("id"), "input_sha": input_sha(job), "field": f, "legacy": la.get(f),
                              "modern": lb.get(f), "unit": UNIT_FOR.get(f, "?")})
    return diffs


def load_register(path: Path) -> list[dict]:
    """Approved divergences. A malformed register is an error, never an empty one."""
    if not path.exists():
        return []
    entries = json.loads(path.read_text())["approved"]
    for i, e in enumerate(entries):
        missing = REGISTER_KEYS - set(e)
        if missing:
            raise ValueError(f"register entry {i} is missing {sorted(missing)}")
        if not all(isinstance(e[k], str) and e[k].strip() for k in REGISTER_KEYS):
            raise ValueError(f"register entry {i} has an empty or non-text field")
        date.fromisoformat(e["date"])
    return entries


def unexplained(diffs: list[dict], register: list[dict]) -> list[dict]:
    """A divergence is explained only by an approval of that exact change: same input, field, old and new value."""
    approved = {(r["input_sha"], r["field"], r["legacy"], r["modern"]) for r in register}
    return [d for d in diffs if (d["input_sha"], d["field"], d["legacy"], d["modern"]) not in approved]


def summarize(diffs: list[dict], open_: list[dict], jobs: int, evidence: list[str]) -> dict:
    return {"jobs": jobs, "divergences": len(diffs), "approved": len(diffs) - len(open_), "unexplained": len(open_),
            "invalid_evidence": len(evidence), "jobs_affected": len({d["input_sha"] for d in diffs}),
            "by_field": dict(Counter(d["field"] for d in diffs)), "by_unit": dict(Counter(d["unit"] for d in diffs))}


def verdict(summary: dict) -> str:
    if summary["invalid_evidence"]:
        return "FAIL (invalid evidence)"
    if summary["unexplained"]:
        return f"FAIL ({summary['unexplained']} unexplained divergences)"
    if summary["approved"]:
        return f"PASS with {summary['approved']} approved divergences"
    return "PASS (exact agreement)"


def report_md(summary: dict, diffs: list[dict], open_: list[dict], evidence: list[str], provenance: dict) -> str:
    lines = ["# Parity report", "",
             f"legacy `{provenance['legacy_sha']}` · modern `{provenance['modern_sha']}` · corpus `{provenance['corpus_sha']}` "
             f"· commit `{provenance['commit']}`{' (dirty)' if provenance['dirty'] else ''} · "
             f"sandbox `{provenance['sandbox']}`", "",
             f"**Gate: {verdict(summary)}**: {summary['jobs']} jobs, {summary['divergences']} divergences "
             f"({summary['approved']} approved, {summary['unexplained']} unexplained), "
             f"{summary['invalid_evidence']} evidence problems.", ""]
    if evidence:
        lines += ["Evidence problems:", ""] + [f"- {e}" for e in evidence] + [""]
    if summary["by_field"]:
        lines += ["| field | divergences | owning unit |", "|---|---|---|"]
        lines += [f"| {f} | {n} | {UNIT_FOR.get(f, '?')} |" for f, n in sorted(summary["by_field"].items())]
        approved = [d for d in diffs if d not in open_]
        for title, rows in (("Unexplained", open_), ("Approved", approved)):
            if rows:
                lines += ["", f"{title} (first 15):", "", "| job | input | field | legacy | modern |", "|---|---|---|---|---|"]
                lines += [f"| {d['id']} | `{d['input_sha']}` | {d['field']} | {d['legacy']} | {d['modern']} |" for d in rows[:15]]
    return "\n".join(lines) + "\n"
