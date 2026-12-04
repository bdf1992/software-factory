"""The agent step, split in two so the model and the candidate code never share a process or a secret.

propose: calls the model with the API key and writes proposal.cs. It runs nothing it receives.
review:  has no key. It puts the proposal into a scratch copy and runs the same acceptance procedure
         CI uses (build, IL audit, characterization tests, parity, API parity), with candidate code
         executing only inside the sandbox. It writes REVIEW.md. Merging stays a human action.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import tempfile
import urllib.request
from pathlib import Path

from . import corpus
from .__main__ import CS_FILE, MODERN, copy_modern, cpp_unit, cs_unit, replace_unit
from .accept import ROOT, accept, report_md

RULES = ROOT / "docs" / "porting-rules.md"
MAX_CHARS = 4000


def context(unit: str) -> dict:
    jobs = corpus.generate(0)[:12]
    return {"unit": unit, "cpp": cpp_unit(unit), "current_cs": cs_unit((MODERN / CS_FILE).read_text(), unit),
            "rules": RULES.read_text(), "sample_inputs": jobs}


def proposal_json(text: str) -> dict:
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text):
        try:
            value, _ = decoder.raw_decode(text, match.start())
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and isinstance(value.get("code"), str):
            return value
    raise SystemExit("model reply has no code string")


def fenced(text: str, language: str = "") -> str:
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    text = text.rstrip("\n")
    return f"{fence}{language}\n{text}\n{fence}"


def propose(unit: str, out_dir: Path) -> int:
    ctx = context(unit)
    if ctx["current_cs"] is None:
        raise SystemExit(f"unknown unit: {unit}")
    out = out_dir / unit
    out.mkdir(parents=True, exist_ok=True)
    (out / "context.json").write_text(json.dumps(ctx, indent=2))
    key, model = os.environ.get("ANTHROPIC_API_KEY"), os.environ.get("FACTORY_MODEL")
    if not (key and model):
        print(f"dry run: context written to {out / 'context.json'}; set ANTHROPIC_API_KEY and FACTORY_MODEL to call a model")
        return 0
    system = ("You port one unit of a legacy C++ print estimator to C#. Preserve behavior exactly, including "
              "rounding, truncation, float storage and order of operations; the porting rules are binding. Return "
              'JSON only: {"code": "<C# members that replace the unit block>", "notes": "<risks a reviewer should check>"}.')
    body = json.dumps({"model": model, "max_tokens": 2000, "system": system,
                       "messages": [{"role": "user", "content": json.dumps(ctx)}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        resp = json.loads(r.read())
    text = "".join(c.get("text", "") for c in resp.get("content", []))
    d = proposal_json(text)
    (out / "proposal.cs").write_text(d["code"].strip("\n") + "\n")
    (out / "notes.md").write_text((d.get("notes") or "(none)") + f"\n\nModel: {model}. Usage: {resp.get('usage', {})}\n")
    print(f"proposal written to {out / 'proposal.cs'} (not executed)")
    return 0


def review(unit: str, proposal: Path, jobs: int, out_dir: Path) -> int:
    code = proposal.read_text()
    out = out_dir / unit
    out.mkdir(parents=True, exist_ok=True)
    current = cs_unit((MODERN / CS_FILE).read_text(), unit)
    if current is None:
        raise SystemExit(f"unknown unit: {unit}")
    problems = []
    if len(code) > MAX_CHARS:
        problems.append(f"proposal longer than {MAX_CHARS} characters")
    if "// unit:" in code:
        problems.append("proposal must not contain unit markers")
    res = None
    if not problems:
        with tempfile.TemporaryDirectory() as tmp:
            src = copy_modern(Path(tmp))
            replace_unit(src, unit, code)
            res = accept(src, jobs, work=Path(tmp) / "work")
    verdict = "ready for human review" if res is not None and res.ok and not problems else "rejected before review"
    notes = proposal.with_name("notes.md")
    diff = "".join(difflib.unified_diff(current.splitlines(True), (code.strip("\n") + "\n").splitlines(True),
                                        "current", "proposed"))
    packet = [f"# Review packet: unit `{unit}`", "", f"**Verdict: {verdict}**", ""]
    packet += [f"- {p}" for p in problems]
    if res is not None:
        packet += [report_md(res)]
    packet += ["## Proposer notes", "", fenced(notes.read_text()) if notes.exists() else "(none)", "",
               "## Diff against the current port", "", fenced(diff or "(identical)", "diff"), "",
               "## Legacy unit", "", fenced(cpp_unit(unit).strip(), "cpp"), ""]
    (out / "REVIEW.md").write_text("\n".join(packet))
    print(f"{verdict}: {out / 'REVIEW.md'}")
    return 0 if verdict.startswith("ready") else 1
