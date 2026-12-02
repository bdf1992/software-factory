# ADR 0002: Money stays double until a person approves the move to decimal

**Status:** accepted

## Context
The legacy kernel computes money in `double` and stores the press rate as a `float`. `decimal` is the right type for currency in .NET. Switching is not free: `(decimal)85.3f` is `85.3`, while the legacy kernel multiplies by `85.30000305...`. The `decimal-rate` mutant shows the effect: 5 of 5,203 corpus jobs change price by a cent.

## Decision
The port keeps `double` arithmetic and the `float` rate so parity is exact. The move to `decimal` is a planned, separate change:
1. Run the decimal variant through parity and list every job whose price changes.
2. A product owner reviews the list and approves it in `factory/divergences.json` with a reason and a date.
3. Release notes name the change.

## Consequences
Reviewers will see `double` used for money and may flag it. This ADR is the answer: the type is a decision with a migration path, not an oversight.
