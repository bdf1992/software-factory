"""Deterministic job corpus: realistic jobs plus edge strata aimed at known legacy risks."""
from __future__ import annotations

import random

SIZES = [(3.5, 2), (6, 4), (5, 7), (8.5, 11), (11, 17), (4, 9), (2, 2), (12, 18)]
SHEETS = [(19, 13), (20, 26), (12, 18), (23, 35), (13, 19), (28, 40)]
MARKUPS = [0, 15, 25, 33.3, 40, 50, 60, 100]
# Rates with decimals that a float cannot hold exactly; the legacy kernel stores rate as float.
RATES = [65.5, 72.35, 85.3, 95.15, 110.7, 125.45, 140.1, 180.35]
FIELDS = ["id", "qty", "fw", "fh", "sw", "sh", "stock", "cf", "cb", "bleed", "mr", "rate", "sph", "spoil",
          "markup", "rush", "cuts"]


def fmt(v) -> str:
    return repr(v) if isinstance(v, float) else str(v)


def line(job: dict) -> str:
    return ";".join(f"{k}={fmt(job[k])}" for k in FIELDS if k in job)


def realistic(rng: random.Random, i: int) -> dict:
    fw, fh = rng.choice(SIZES)
    sw, sh = rng.choice(SHEETS)
    return {
        "id": f"J{i:05d}", "qty": rng.choice([rng.randint(1, 250), rng.randint(250, 5000), rng.randint(5000, 100000)]),
        "fw": float(fw), "fh": float(fh), "sw": float(sw), "sh": float(sh),
        # stock per 1,000 sheets; multiples of 12.5 make exact half-cent values reachable
        "stock": rng.choice([round(rng.uniform(8, 180), 2), 12.5 * rng.randint(1, 14)]),
        "cf": rng.randint(1, 4), "cb": rng.choice([0, 0, 1, 4]), "bleed": rng.choice([0.0, 0.125, 0.25]),
        "mr": rng.randint(5, 30), "rate": rng.choice(RATES), "sph": rng.choice([2000, 4000, 6000, 8000, 12000]),
        "spoil": rng.randint(0, 8), "markup": rng.choice(MARKUPS), "rush": int(rng.random() < 0.2),
        "cuts": rng.randint(0, 8),
    }


def edge_cases(rng: random.Random, start: int) -> list[str]:
    """Strata a reviewer would ask about: minimum charge, rush, fit failures, malformed input."""
    out, i = [], start
    for _ in range(150):  # small jobs land near the minimum charge, with and without rush
        j = realistic(rng, i); j.update(qty=rng.randint(1, 60), cuts=0, markup=rng.choice([0, 15]), rush=rng.randint(0, 1))
        out.append(line(j)); i += 1
    for _ in range(25):  # finished piece larger than the sheet
        j = realistic(rng, i); j.update(fw=30.0, fh=30.0); out.append(line(j)); i += 1
    for _ in range(25):  # spoilage percentages where truncation and rounding disagree
        j = realistic(rng, i); j.update(spoil=rng.choice([3, 7]), qty=rng.randint(10, 400)); out.append(line(j)); i += 1
    bad = [f"id=J{i:05d};qty=10", f"id=J{i + 1:05d};qty=abc;fw=1;fh=1;sw=1;sh=1;stock=1;cf=1;cb=0;bleed=0;mr=1;"
           "rate=1;sph=1;spoil=0;markup=0;rush=0;cuts=0", f"id=J{i + 2:05d};qty=0;fw=1;fh=1;sw=2;sh=2;stock=1;cf=1;"
           "cb=0;bleed=0;mr=1;rate=1;sph=1;spoil=0;markup=0;rush=0;cuts=0"]
    return out + bad


def generate(n: int, seed: int = 20261202) -> list[str]:
    rng = random.Random(seed)
    jobs = [line(realistic(rng, i)) for i in range(n)]
    return jobs + edge_cases(rng, n)
