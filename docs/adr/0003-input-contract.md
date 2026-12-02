# ADR 0003: One input grammar for both kernels

**Status:** accepted (December 2026, from external review finding 3)

## Context
The legacy kernel parsed numbers with `std::stoi` / `std::stod` / `std::stof` and never checked how much of the token was consumed. `qty=500oops` and `qty=500.9` priced as 500. `stock=1,000` priced as 1. The .NET port used `int.Parse` / `double.Parse`, which reject the first two and read the third as 1000. The same text produced different prices, and the generated corpus never contained such tokens, so parity could not see it.

## Decision
Legacy leniency is a defect, so the fix follows the repo's legacy-support rule: fix the C++ first, then the port.
- Integers: `[+-]?[0-9]{1,9}`. Always fits in 32 bits.
- Decimals: `[+-]?[0-9]{1,12}(\.[0-9]{1,6})?`. No exponents, separators, whitespace, hex or named values, so no overflow, underflow or non-finite input is possible.
- Anything else is `malformed`, in both kernels.
- The press rate is parsed as a double and then stored as a float, in both kernels and in the HTTP wire format, so the rounding path is identical.
- The corpus has a lexical stratum (`L` ids) covering prefixes, separators, exponents, named values, overflow, whitespace and Unicode digits.

## Consequences
Inputs the old kernel silently mispriced are now refused. In the modeled product that is a deliberate behavior change and would ship with release notes. Here, the defect itself was real: the review reproduced it against this repo's code.
