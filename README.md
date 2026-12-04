# software-factory

**Move a legacy C++ estimating kernel to .NET without changing a single price, and prove it.**

[![ci](https://github.com/bdf1992/software-factory/actions/workflows/ci.yml/badge.svg)](https://github.com/bdf1992/software-factory/actions/workflows/ci.yml)

Agents are good at producing code that looks right. A migration needs code that *is* right, measured against the system customers already depend on. This repo is a working factory for that. The legacy kernel and its .NET port run side by side. Every output field is compared across 20,268 jobs at the line protocol and across the JSON-compatible subset at the HTTP endpoint. Any proposed change, from a person or a model, goes through one acceptance procedure before anyone reviews it, and candidate code only ever runs in a sandbox: cleared environment, no network, and a read-only view of only the system directories, toolchains and build output. The checkout, home directories and runner files are not mounted.

The kernel is a small print estimator written for this showcase: imposition, sheets with makeready and spoilage, paper, press time, ink, finishing, markup, minimum charge and rush. It's deliberately legacy, with `double` money, a `float` rate, integer truncation and an order of operations that matters.

## The rule

> No price changes unless a person approves the change.

## How it works

```mermaid
flowchart LR
    P[proposal<br/>agent or person] --> B[build]
    B --> A{IL audit<br/>allowlist}
    A --> T{characterization<br/>tests}
    T --> Y{parity<br/>legacy vs port}
    Y --> W{API parity<br/>HTTP vs line}
    W -->|all pass| R[review packet]
    R --> H[person merges]
    A & T & Y & W -->|any fail| X[rejected]
    D[divergence register<br/>exact approved changes] --> Y
    S[[sandbox: cleared env, no network,<br/>system dirs + build output only]] -.runs.-> T & Y & W
```

| Step | What it proves | Where |
|---|---|---|
| Build | Kernel, CLI, API and tests compile. Compiling runs no candidate code. | `factory/accept.py` |
| IL audit | Every type and member the compiled kernel references is on a reviewed allowlist: no console, files, network, processes, environment, threads or reflection | `modern/Estimator.Audit`, `factory/kernel-allowlist.txt` |
| Characterization tests | Each named legacy rule still holds, including cases the corpus can't reach (negative money) | `modern/Estimator.Tests` |
| Parity | Each kernel returns one well-formed row per job, in order. Then every differing field is accounted for, against approvals bound to the exact input and the exact values reviewed. | `factory/parity.py` |
| API parity | The ASP.NET Core endpoint returns what the line protocol returns, for every corpus job JSON can express | `scripts/api_parity.py` |

CI, the mutation check and the agent's review all run this same procedure.

## What CI proves on every push

| Check | Result |
|---|---|
| Factory tests: verifier, approvals, corpus, sandbox isolation, agent review end to end | pass |
| Every legacy unit has a port | 8 of 8 |
| Acceptance on 20,268 jobs: build, audit, characterization, parity, API parity | exact agreement |
| Seeded mistakes rejected, with every layer run on every mutant and 5,268 jobs for parity | 12 of 12 |

## The mistakes it catches

Each mutant is a change a careful engineer, or a model, could make. Every layer runs on every mutant, so the table shows each layer that independently rejects it ([full report](reports/mutants.md)).

| Mistake | Rejected by |
|---|---|
| `Math.Round` without a mode (half-to-even, where `std::round` is half away from zero) | tests, parity |
| Minimum charge applied after the rush surcharge | tests, parity |
| "Fixing" truncated spoilage sheets by rounding | tests, parity |
| Moving the `float` press rate to `decimal` | audit, parity (**5** jobs of 5,268) |
| Porting only the straight imposition layout | tests, parity |
| Integer division where legacy rounds the run up | parity |
| Rounding the absolute value (no corpus job has negative money) | tests |
| A correct price plus a console write | audit |
| Filesystem access spaced out to dodge a text filter | audit |
| Reflection over the kernel's own types | audit |
| Dropping the job rules from the shared entry point | tests, parity, API parity |
| Parsing decimals with .NET's lenient defaults | tests, parity |

The `decimal` case is why exhaustive comparison exists. A reviewer would approve it on sight, and it moves 5 prices out of 5,268 by a cent. [ADR 0002](docs/adr/0002-money-type.md) records how the move to `decimal` will still happen: as approved, listed divergences.

## The agent step

```bash
python -m factory propose total                          # model writes proposal.cs; nothing it returns is run
python -m factory review total --proposal proposal.cs    # the full acceptance procedure, in the sandbox; writes REVIEW.md
```

`propose` holds the API key and only writes text. `review` has no key, puts the proposal into a scratch copy, and runs the acceptance procedure with candidate code executing only inside bubblewrap (cleared environment, no network, minimal read-only mounts). The packet shows the verdict for each step, the parity report (exact agreement or approved differences, listed separately), the diff and the legacy source. A passing proposal still needs a person to merge it. In the [agent-migrate workflow](.github/workflows/agent-migrate.yml) these are separate jobs: the job that runs candidate code is never given the API key, and inside it the candidate sees no environment variables and none of the runner's files.

## Supporting the legacy app during the migration

The two kernels stay side by side until the last unit moves, so a production defect follows one path:

1. Reproduce it as a corpus job.
2. Fix it in the C++ kernel and ship the legacy fix.
3. Parity now fails on that job. The port gets the same fix, or the change is recorded as an approved divergence.
4. The job stays in the corpus permanently.

## Run it

Needs `g++` (C++17), .NET 8 SDK, Python 3.10+ and bubblewrap (`apt install bubblewrap`). No packages: the .NET build has no package sources ([`nuget.config`](modern/nuget.config)), and the factory uses only the Python standard library. Without bubblewrap the factory refuses to run candidate code; `FACTORY_ALLOW_UNSANDBOXED=1` overrides that for trusted local code only.

```bash
python -m unittest discover -s tests
python -m factory accept
python -m factory mutants
```

## Scope

What this proves is agreement over the tested corpus, under a stated [input contract](docs/adr/0003-input-contract.md), at both entry points. It does not prove universal behavioral equivalence. The kernel is small (about 160 lines of C++). A real estimating system also has UI, a database, reports and integrations. The method carries over to any deterministic boundary: capture inputs, run both implementations, validate the evidence, account for every difference. For UI and database layers the corpus comes from recorded production traffic. Building a representative corpus from real jobs is most of the work, and the most valuable part.

An adversarial review of the first version found six places where the evidence machinery was weaker than the claims. Each is now fixed and covered by a test; see the [case study](docs/review-case-study.md).

## Layout

```
legacy/estimate.cpp         the legacy kernel
modern/Estimator.Core       the .NET port, one marked block per legacy unit
modern/Estimator.Cli        same line protocol as legacy, for parity
modern/Estimator.Api        ASP.NET Core minimal API over the same kernel
modern/Estimator.Tests      dependency-free characterization tests
modern/Estimator.Audit      IL reference audit against the kernel allowlist
factory/                    acceptance procedure, sandbox, corpus, parity, mutants, agent step, register, allowlist
docs/                       porting rules, ADRs, divergence approval
reports/                    acceptance and mutation reports from a clean commit
scripts/api_parity.py       HTTP vs line-protocol comparison, run in the sandbox
```

MIT licensed. Built by Brandon Freeman.
