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
    if not kv.get("id") or any(k not in kv or not rx.fullmatch(kv[k]) for k, (_, rx) in FIELDS.items()):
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


def invalid_requests(url: str, sample: str) -> list[str]:
    fields = {k: json.dumps(v) for k, v in json.loads(sample).items()}
    cases = [(f"{field}={value}", {field: value})
             for field, value in (("id", "null"), ("id", '""'), ("id", None), ("qty", "2147483648"),
                                  ("pressRatePerHour", "1e39"), ("finishedWidth", "1e309"),
                                  ("stockPerThousand", "1e308"))]
    one_up = {"qty": "1", "finishedWidth": "10", "finishedHeight": "10", "sheetWidth": "10", "sheetHeight": "10",
              "bleed": "0", "colorsFront": "1", "colorsBack": "0", "spoilagePercent": "0", "makereadyMinutes": "0",
              "sheetsPerHour": "1", "stockPerThousand": "1", "pressRatePerHour": "1", "markupPercent": "0",
              "rush": "false", "cuts": "0"}
    cases += [
        ("sheet count overflow", one_up | {"qty": "2147483647"}),
        ("plate count overflow", one_up | {"colorsFront": "-2147483648", "colorsBack": "-2147483647"}),
        ("imposition conversion overflow", one_up | {"finishedHeight": "20", "sheetWidth": "21474836480"}),
        ("imposition product overflow", one_up | {"sheetWidth": "655370", "sheetHeight": "655370"}),
        ("makeready sheet overflow", one_up | {"colorsFront": "429496730"}),
        ("spoilage product overflow", one_up | {"qty": "100000", "spoilagePercent": "100000"}),
        ("press makeready overflow", one_up | {"colorsFront": "2", "makereadyMinutes": "2147483647"}),
        ("ink product overflow", one_up | {"qty": "1073741824", "colorsFront": "2"}),
    ]
    diffs = []
    for label, overrides in cases:
        parts = fields | overrides
        body = "{" + ",".join(f'"{key}":{token}' for key, token in parts.items() if token is not None) + "}"
        req = urllib.request.Request(url, data=body.encode(), headers={"content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                status = response.status
        except urllib.error.HTTPError as e:
            with e:
                status = e.code
        if status != 422:
            diffs.append(f"{label}: expected HTTP 422, got {status}")
    return diffs


def main(api_dll: str, jobs_path: str, cli_path: str, dotnet: str = "dotnet") -> int:
    with open(jobs_path, encoding="utf-8") as f:
        jobs = f.read().splitlines()
    cli = open(cli_path).read().splitlines()
    port = 5099
    url = f"http://127.0.0.1:{port}/estimate"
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
            req = urllib.request.Request(url, data=body.encode(),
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
        sample = next((body for job in jobs if (body := to_json(job)) is not None), None)
        if sample is not None:
            diffs.extend(invalid_requests(url, sample))
        print(json.dumps({"checked": checked, "differences": len(diffs), "examples": diffs[:10]}))
        return 0 if checked and not diffs else 1
    finally:
        api.terminate()


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:5]))
