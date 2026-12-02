"""The agent step: a model proposes a port of one unit; the factory decides whether a person sees it.

The model never writes into modern/. Its proposal is checked for forbidden APIs, compiled in a
scratch copy, and run through parity. The output is a review packet: the C++ unit, the proposed
C#, the diff against the current port, and the parity result. Merging is a human action.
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
from .__main__ import (CS_FILE, LEGACY_SRC, MODERN, WORK, build_legacy, build_modern, copy_modern, cpp_unit, cs_unit,
                       run_parity)

RULES = (Path(__file__).resolve().parent.parent / "docs" / "porting-rules.md")
FORBIDDEN = [r"\bSystem\.IO\b", r"\bFile\.", r"\bProcess\b", r"\bHttpClient\b", r"\bunsafe\b", r"\bReflection\b",
             r"\bEnvironment\.", r"\bDllImport\b", r"\bdecimal\b", r"\bThread\b", r"\bTask\b"]
MAX_CHARS = 4000


def context(unit: str, jobs: list[str], legacy_out: list[str]) -> dict:
    current = cs_unit((MODERN / CS_FILE).read_text(), unit)
    samples = [{"input": j, "legacy_output": o} for j, o in list(zip(jobs, legacy_out))[:12]]
    return {"unit": unit, "cpp": cpp_unit(unit), "current_cs": current, "rules": RULES.read_text(),
            "samples": samples}


def check_proposal(code: str) -> list[str]:
    problems = [f"forbidden construct: {p}" for p in FORBIDDEN if re.search(p, code)]
    if len(code) > MAX_CHARS:
        problems.append(f"proposal longer than {MAX_CHARS} characters")
    if "// unit:" in code:
        problems.append("proposal must not contain unit markers")
    return problems


def ask_model(ctx: dict) -> dict:
    key, model = os.environ["ANTHROPIC_API_KEY"], os.environ["FACTORY_MODEL"]
    system = ("You port one unit of a legacy C++ print estimator to C#. Preserve behavior exactly, including "
              "rounding, truncation, float storage and order of operations; the porting rules are binding. Return "
              'JSON only: {"code": "<C# members that replace the unit block>", "notes": "<risks a reviewer should check>"}.')
    body = json.dumps({"model": model, "max_tokens": 2000, "system": system,
                       "messages": [{"role": "user", "content": json.dumps(ctx)}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        out = json.loads(r.read())
    text = "".join(c.get("text", "") for c in out.get("content", []))
    d, _ = json.JSONDecoder().raw_decode(text, text.index("{"))
    if not isinstance(d.get("code"), str):
        raise ValueError("model reply has no code string")
    d["usage"] = out.get("usage", {})
    return d


def migrate(unit: str, live: bool, jobs: int, out_dir: Path, proposal_file: Path | None = None) -> int:
    out = out_dir / unit
    out.mkdir(parents=True, exist_ok=True)
    corpus_jobs = corpus.generate(jobs)
    legacy = [str(build_legacy(WORK / "bin"))]
    from . import parity
    legacy_out = parity.run(legacy, corpus_jobs)
    ctx = context(unit, corpus_jobs, legacy_out)
    if ctx["current_cs"] is None and not ctx["cpp"]:
        raise SystemExit(f"unknown unit: {unit}")
    (out / "context.json").write_text(json.dumps(ctx, indent=2))

    if proposal_file:
        proposal = {"code": proposal_file.read_text(), "notes": f"supplied from {proposal_file.name}"}
    elif live:
        proposal = ask_model(ctx)
    else:
        print(f"dry run: context packet written to {out / 'context.json'}; no model call made")
        return 0

    code = proposal["code"].strip("\n")
    (out / "proposal.cs").write_text(code + "\n")
    problems = check_proposal(code)
    verdict, summary = None, None
    if not problems:
        with tempfile.TemporaryDirectory() as tmp:
            src = copy_modern(Path(tmp))
            f = src / CS_FILE
            text = f.read_text()
            current = cs_unit(text, unit)
            f.write_text(text.replace(current, code, 1))
            try:
                modern = build_modern(src, Path(tmp) / "out")
                summary, _, open_, _ = run_parity(legacy, modern, corpus_jobs, src)
                if open_:
                    problems.append(f"parity: {len(open_)} unexplained divergences in {summary['jobs_affected']} jobs "
                                    f"({', '.join(sorted(summary['by_field']))})")
            except RuntimeError as e:
                problems.append("does not compile: " + str(e).splitlines()[-1][:300])
    verdict = "ready for human review" if not problems else "rejected before review"
    diff = "".join(difflib.unified_diff((ctx["current_cs"] or "").splitlines(True), (code + "\n").splitlines(True),
                                        "current", "proposed"))
    packet = [f"# Review packet: unit `{unit}`", "", f"**Verdict: {verdict}**", ""]
    packet += [f"- {p}" for p in problems] or ["- compiles, no forbidden constructs, exact parity on "
                                               f"{summary['jobs']} jobs"]
    packet += ["", "## Proposer notes", "", proposal.get("notes", "") or "(none)", "",
               "## Diff against the current port", "", "```diff", diff or "(identical)", "```", "",
               "## Legacy unit", "", "```cpp", ctx["cpp"].strip(), "```", ""]
    if proposal.get("usage"):
        packet += [f"Model usage: {proposal['usage']}", ""]
    (out / "REVIEW.md").write_text("\n".join(packet))
    print(f"{verdict}: {out / 'REVIEW.md'}")
    return 0 if not problems else 1
