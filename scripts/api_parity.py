"""API parity: the ASP.NET Core endpoint must return what the line protocol returns, for every job
that can be expressed as JSON. Runs inside the sandbox (loopback only).

    python3 api_parity.py <api.dll> <jobs.txt> <cli_rows.txt> [dotnet]
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from decimal import Decimal

INT = re.compile(r"[+-]?[0-9]{1,9}")
DEC = re.compile(r"[+-]?[0-9]{1,12}(\.[0-9]{1,6})?")
FIELDS = {"qty": ("qty", INT), "fw": ("finishedWidth", DEC), "fh": ("finishedHeight", DEC), "sw": ("sheetWidth", DEC),
          "sh": ("sheetHeight", DEC), "stock": ("stockPerThousand", DEC), "cf": ("colorsFront", INT),
          "cb": ("colorsBack", INT), "bleed": ("bleed", DEC), "mr": ("makereadyMinutes", INT),
          "rate": ("pressRatePerHour", DEC), "sph": ("sheetsPerHour", INT), "spoil": ("spoilagePercent", INT),
          "markup": ("markupPercent", DEC), "rush": ("rush", INT), "cuts": ("cuts", INT)}


def to_json(line: str) -> str | None:
    """JSON body for a job that satisfies the input contract; None for lexical cases JSON cannot carry."""
    kv = dict(p.split("=", 1) for p in line.split(";") if "=" in p)
    if "id" not in kv or any(k not in kv or not rx.fullmatch(kv[k]) for k, (_, rx) in FIELDS.items()):
        return None
    parts = [f'"id":{json.dumps(kv["id"])}']
    for k, (name, rx) in FIELDS.items():
        if k == "rush":
            parts.append(f'"rush":{"true" if int(kv[k]) != 0 else "false"}')
        else:  # canonical JSON number for the same decimal value: no plus sign, no leading zeros
            v = str(int(kv[k])) if rx is INT else format(Decimal(kv[k]), "f")
            parts.append(f'"{name}":{v}')
    return "{" + ",".join(parts) + "}"


def same(line_row: str, api_row: str) -> bool:
    """Ids, errors and counts compare as text; money compares as numbers, since JSON carries numbers
    (the line protocol prints -0.00 where JSON writes 0; they are the same value)."""
    a, b = line_row.split("|"), api_row.split("|")
    if len(a) != len(b) or a[:3] != b[:3]:
        return False
    return all(float(x) == float(y) for x, y in zip(a[3:], b[3:]))


def main(api_dll: str, jobs_path: str, cli_path: str, dotnet: str = "dotnet") -> int:
    jobs = open(jobs_path).read().splitlines()
    cli = open(cli_path).read().splitlines()
    port = 5099
    env = dict(os.environ, ASPNETCORE_URLS=f"http://127.0.0.1:{port}")
    api = subprocess.Popen([dotnet, api_dll], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1); break
            except OSError:
                time.sleep(0.2)
        checked, diffs = 0, []
        for job, want in zip(jobs, cli):
            body = to_json(job)
            if body is None:
                continue
            req = urllib.request.Request(f"http://127.0.0.1:{port}/estimate", data=body.encode(),
                                         headers={"content-type": "application/json"})
            try:
                d = json.loads(urllib.request.urlopen(req, timeout=10).read())
                got = "|".join([d["id"], str(d["up"]), str(d["sheets"])] +
                               [f"{d[k]:.2f}" for k in ("paper", "press", "ink", "finishing", "subtotal", "total")])
            except urllib.error.HTTPError as e:
                d = json.loads(e.read() or b"{}")
                got = f"{d.get('id')}|ERROR|{d.get('error')}" if e.code == 422 else f"HTTP {e.code}"
            checked += 1
            if not (got == want or ("ERROR" not in got and "ERROR" not in want and not got.startswith("HTTP")
                                    and same(want, got))):
                diffs.append(f"{job.split(';')[0]}: line {want} api {got}")
        print(json.dumps({"checked": checked, "differences": len(diffs), "examples": diffs[:10]}))
        return 0 if checked and not diffs else 1
    finally:
        api.terminate()


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))
