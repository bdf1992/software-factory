# Porting rules

These rules bind people and agents equally. The parity harness enforces the result; these say how to get there.

1. **Behavior first, style second.** A port reproduces legacy output exactly, including its mistakes. Corrections are separate, approved changes recorded in `factory/divergences.json`.
2. **Money stays `double` until the divergence is approved.** Moving to `decimal` changes prices (see the `decimal-rate` mutant). The plan to move is in ADR 0002.
3. **Rounding is explicit.** Use `MidpointRounding.AwayFromZero` to match `std::round`. Never call `Math.Round` without a mode.
4. **Integer math stays integer.** Where legacy truncates (`run * spoil / 100`), the port truncates and says so in a comment.
5. **Order of operations is part of the contract.** Markup, then minimum charge, then rush.
6. **Stored types are part of the contract.** The press rate is a `float` because legacy stores it as one.
7. **No I/O, threads, reflection, interop or environment access in the kernel.** The agent gate rejects these outright.
8. **One unit per change.** A unit is the code between its `// unit:` markers. Small diffs are reviewable diffs.
