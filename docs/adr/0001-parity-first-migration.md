# ADR 0001: Parity first, one unit at a time

**Status:** accepted

## Context
*The scenario this showcase models.* The kernel here was written for the demonstration, but it stands in for a real one: a legacy kernel that has priced customer jobs for years. Customers have quoted, invoiced and planned against its exact output, including its rounding and its order of operations. A rewrite that is "more correct" still changes prices, and a changed price is a support ticket, a dispute or a lost customer.

## Decision
- Port behavior exactly first. Improvements are separate changes, each approved and recorded in the divergence register.
- Migrate in units (the code between `// unit:` markers), one per change, so every diff stays reviewable.
- Accept a unit only on evidence: it compiles, it passes characterization tests, and the parity harness finds zero unexplained differences across the corpus.
- Prove the harness itself with seeded mistakes (mutants). A gate that has never caught anything is unproven.
- Agents may propose ports. They may not merge them; the factory turns a proposal into a review packet for a person.

## Consequences
- Legacy quirks survive the port on purpose, documented in code comments and the porting rules.
- The corpus becomes a long-lived asset: every production defect adds a job to it.
- The legacy and modern kernels run side by side until the last unit moves, so legacy support continues with the same tests.
