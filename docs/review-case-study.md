# Case study: an adversarial review of the factory, turned into regression tests

In December 2026 I commissioned an adversarial review of this repo at `11e58d8`, using a second AI model as the auditor. CI was green at that commit: 20,203 jobs with zero divergences, six of six seeded mistakes caught. The review's verdict was "keep the design, request changes on the boundaries": the evidence machinery was not yet strong enough to carry the claims placed on it. I reproduced every finding before changing code. Each one is now a named test or mutant that fails on the old code.

## 1. Candidate code ran with the runner's secrets and host access

**Found.** The agent gate was a list of regular expressions. `System . IO . File . Exists("probe")`, `Console.Error.WriteLine(...)` and `typeof(Job).GetMethods()` all passed it. Accepted code then ran as an ordinary subprocess in a job whose environment held the API key.

**Fix.** Three changes, each closing a different route:
- **Execution boundary.** Compilation happens outside, since a proposal can only replace a method body in project files the factory owns. Everything that *runs* candidate code goes through bubblewrap: cleared environment, no network, new PID and IPC namespaces, private `/tmp`, CPU limit, and a filesystem that contains only system directories, the toolchains and the build output (the checkout, home directories and runner files are not mounted). Without bubblewrap the factory refuses to run candidates.
- **Resolved-symbol audit.** The regex list is gone. A small tool reads the compiled kernel's IL with `System.Reflection.Metadata` and rejects any type or member not on a reviewed allowlist. Spacing, aliases and qualified names cannot hide a reference that exists in the binary.
- **Separated jobs.** The agent workflow is now two jobs. `propose` holds the key and only writes the proposal. `review` is never given the key and runs it in the sandbox.

**Evidence.** `R1_CandidateCodeRunsWithoutSecretsNetworkOrWrites`, `R1_NoSandboxMeansNoCandidateExecution`, and the `console-side-effect`, `file-probe-spaced` and `reflection-probe` mutants, each rejected by the audit.

## 2. An approval became permission for future, unreviewed changes

**Found.** Register entries matched on field and job id only. An approval for a one-cent press change on `J00412` also accepted a later change from `25.00` to `999999.00`. Job ids also named different inputs at different corpus sizes: `J02000` was an edge case in a 2,000-job corpus and an ordinary job in a 5,000-job one.

**Fix.** An approval now names the job by the hash of its exact input text, plus the exact legacy and modern values that were reviewed. Anything else fails again. Reason, approver and date are required and validated, and a malformed register stops the run. Edge cases use their own id prefixes, so a `J` id is the same job at every size.

**Evidence.** `R2_ApprovalCoversOnlyTheExactChange`, including the reviewer's `999999.00` counterexample.

## 3. The two parsers already disagreed

**Found.** Legacy read `qty=500oops` and `qty=500.9` as 500 and `stock=1,000` as 1. The port rejected the first two and read the third as 1000. The corpus never contained such tokens.

**Fix.** [ADR 0003](adr/0003-input-contract.md). This was a legacy defect, so it was fixed in the C++ first, as the repo's support rule requires, and the port followed. Both kernels now accept one grammar of plain signed decimals and refuse everything else. A lexical stratum in the corpus covers prefixes, separators, exponents, named values, overflow, whitespace and Unicode digits.

**Evidence.** The C# characterization tests for each lexical case, `R3_CorpusCoversTheInputContract`, and the `lenient-decimal-parse` mutant.

## 4. The API skipped the job rules the CLI enforced

**Found.** The line parser rejected zero quantity, zero speed and zero colors. The API called `Estimator.Calculate` directly, and that path had no such checks.

**Fix.** The rules moved into `Calculate`, the one entry point both adapters use. A new acceptance step runs the HTTP endpoint inside the sandbox over every corpus job JSON can express (5,239 of 5,268) and requires the same answer as the line protocol. On its first run that step found two more differences, both in the test client rather than the API. A leading-zero integer was sent as invalid JSON. A `-0.00` printed by the line protocol was compared as text against JSON's `0`, which is the same number. The client now sends canonical numbers and compares money numerically.

**Evidence.** The C# tests for `Calculate` validation, the `api` acceptance step, and the `validation-dropped` mutant, rejected by tests, parity and API parity independently.

## 5. The verifier could pass with no evidence

**Found.** Two processes that exited cleanly with no output produced "Gate: PASS: 1 jobs". An extra output field was silently dropped by `zip`.

**Fix.** Each kernel's output is validated on its own before any comparison. It must contain one row per job, in order, with the expected job id, the exact field count, well-formed numbers and a known error reason. Invalid evidence fails the gate even if both sides are equally wrong.

**Evidence.** `R5_EvidenceIsValidatedBeforeAgreement`.

## 6. The agent gate skipped required checks and overstated approved differences

**Found.** The agent path built the CLI and ran parity but not the characterization tests. Rounding `Math.Abs(v)` keeps every corpus price and still breaks `Money(-0.125) == -0.13`. The packet also said "exact parity" even when differences had only been approved.

**Fix.** One acceptance procedure (`factory/accept.py`) with five steps: build, audit, tests, parity, API parity. CI, the mutation check and agent review all call it. Reports distinguish "PASS (exact agreement)" from "PASS with N approved divergences" and list approved differences separately.

**Evidence.** `R6_AgentReviewRunsTheFullAcceptanceProcedure`, which runs a real review end to end and checks that the `Math.Abs` proposal is rejected at the tests step while a faithful proposal is ready with exact agreement.

## Follow-up pass

A second look at the fixed code found three more items, all now closed:
- **A failed kernel process could still pass.** Parity validated the rows but not the exit status, so a kernel that printed everything and then crashed was accepted. Both processes must now exit successfully (`R7_FailedKernelProcessIsNotEvidence`).
- **"No secrets" overstated the boundary.** The first sandbox cleared the environment but mounted the whole host filesystem read-only. It now mounts only system directories, the toolchains and the build output. The API check's script is copied into the work directory, so nothing from the checkout is mounted (`test_checkout_and_home_are_not_mounted`).
- **The ADRs read as real product history.** The modeled scenario is now labeled as such.

## What the guarantee is now

The repo claims agreement over the tested corpus, under a stated input contract, verified at both entry points. It does not claim universal behavioral equivalence. The corpus has realistic jobs, edge strata, lexical cases and rule violations. Mutation testing shows that each layer of the procedure catches the mistakes it is responsible for.
