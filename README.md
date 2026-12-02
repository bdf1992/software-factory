# software-factory

**Move a legacy C++ estimating kernel to .NET without changing a single price, and prove it.**

[![ci](https://github.com/bdf1992/software-factory/actions/workflows/ci.yml/badge.svg)](https://github.com/bdf1992/software-factory/actions/workflows/ci.yml)

Agents are good at producing code that looks right. A migration needs code that *is* right, measured against the system customers already depend on. This repo is a working factory for that. The legacy kernel and its .NET port run side by side. Every output field of every job in a 20,000-job corpus is compared. Any proposed change, from a person or a model, is gated on that comparison before anyone reviews it.

The kernel is a small print estimator written for this showcase: imposition, sheets with makeready and spoilage, paper, press time, ink, finishing, markup, minimum charge and rush. It's deliberately legacy, with `double` money, a `float` rate, integer truncation and an order of operations that matters.

## The rule

> No price changes unless a person approves the change.

## How it works

```mermaid
flowchart LR
    L[legacy C++ kernel] --> I[inventory<br/>units + status]
    L --> C[corpus<br/>realistic + edge jobs]
    P[proposal<br/>agent or person] --> G{gate}
    C --> G
    G -->|forbidden API| X[rejected]
    G -->|does not compile| X
    G -->|unexplained divergence| X
    G -->|exact parity| R[review packet]
    R --> H[person merges]
    D[divergence register<br/>approved changes only] --> G
```

| Stage | What it does | Command |
|---|---|---|
| Inventory | Lists every legacy unit, whether it has a port, and its status in the ledger | `python -m factory inventory` |
| Corpus | Deterministic jobs: realistic mixes plus strata for minimum charge, rush, fit failures, spoilage truncation and malformed input | built into `parity` |
| Parity | Runs both kernels over the corpus and accounts for every differing field, mapped to the unit that owns it | `python -m factory parity` |
| Mutation check | Seeds six classic porting mistakes into a scratch copy and requires the harness to catch each one | `python -m factory mutants` |
| Agent step | A model proposes one unit; the factory checks forbidden constructs, compiles, runs parity, and writes a review packet. It never writes to `modern/`. | `python -m factory migrate <unit>` |

## What CI proves on every push

| Check | Result |
|---|---|
| Factory unit tests (diff accounting, register, corpus, agent gate) | pass |
| C# characterization tests, one per legacy rule | pass |
| Every legacy unit has a port | 8 of 8 |
| Parity, legacy C++ vs .NET, 20,000+ jobs | 0 divergences |
| Seeded porting mistakes caught | 6 of 6 |
| ASP.NET Core API returns the legacy price | pass |

## The mistakes it catches

Each is a change a careful engineer could make while porting. Numbers are from the 5,203-job default corpus ([mutation report](reports/mutants.md)).

| Mistake | Jobs whose output changed |
|---|---|
| `Math.Round` without a mode (half-to-even, where `std::round` is half away from zero) | 685 |
| Minimum charge applied after the rush surcharge instead of before | 30 |
| "Fixing" truncated spoilage sheets by rounding | 1,821 |
| Moving the `float` press rate to `decimal` | **5** |
| Porting only the straight imposition layout | 2,163 |
| Integer division where legacy rounds the run up | 3,793 |

The `decimal` case is why the harness exists. It's the change a reviewer would approve on sight, and it moves 5 prices out of 5,203 by a cent. Sampled review won't find that. Exhaustive comparison does, and [ADR 0002](docs/adr/0002-money-type.md) records how the move to `decimal` will happen anyway: as an approved, listed divergence.

## The agent step

```bash
python -m factory migrate total                      # dry run: writes the context packet the model would get
python -m factory migrate total --proposal my.cs     # any proposal, from a person or another tool, through the same gate
python -m factory migrate total --live               # Claude proposes (ANTHROPIC_API_KEY, FACTORY_MODEL)
```

The model receives the legacy unit, the current port, the [porting rules](docs/porting-rules.md) and characterization samples. Its proposal goes through four gates: forbidden constructs (I/O, threads, reflection, interop, `decimal`), size, compilation in a scratch copy, and exact parity. The result is `REVIEW.md`, containing the verdict, the problems, the diff against the current port, and the legacy source. A proposal that fails any gate never reaches a person. A passing one still needs a person to merge it. The manual [agent-migrate workflow](.github/workflows/agent-migrate.yml) runs this against the real API.

## Supporting the legacy app during the migration

The two kernels stay side by side until the last unit moves, so a production defect follows one path:

1. Reproduce it as a corpus job.
2. Fix it in the C++ kernel and ship the legacy fix.
3. Parity now fails on that job. The port gets the same fix, or the change is recorded as an approved divergence.
4. The job stays in the corpus permanently.

## Run it

Needs `g++` (C++17), .NET 8 SDK and Python 3.10+. No packages: the .NET build has no package sources ([`nuget.config`](modern/nuget.config)), and the factory uses only the Python standard library.

```bash
python -m unittest discover -s tests
dotnet run --project modern/Estimator.Tests -c Release
python -m factory parity
python -m factory mutants
./scripts/api-smoke.sh
```

## Scope

This is a method shown on a small kernel (about 150 lines of C++). A real estimating system also has UI, a database, reports and integrations. The same approach applies at any deterministic boundary: capture inputs, run both implementations, account for every difference. For UI and database layers, the corpus comes from recorded production traffic instead of a generator. What does not transfer automatically is the corpus itself. Building a representative one from real jobs is most of the work, and the most valuable part.

## Layout

```
legacy/estimate.cpp         the legacy kernel
modern/Estimator.Core       the .NET port, one marked block per legacy unit
modern/Estimator.Cli        same line protocol as legacy, for parity
modern/Estimator.Api        ASP.NET Core minimal API over the same kernel
modern/Estimator.Tests      dependency-free characterization tests
factory/                    inventory, corpus, parity, mutants, agent step, register, ledger
docs/                       porting rules, ADRs, divergence approval
reports/                    parity and mutation reports from a clean commit
```

MIT licensed. Built by Brandon Freeman.
