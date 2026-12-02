# Approving a divergence

`factory/divergences.json` lists every intended difference between legacy and modern output. It is empty today: the port is exact.

To approve a change in output (a bug fix, the move to `decimal`):

1. Make the change on a branch and run `python -m factory parity`. The report lists every affected job and field.
2. Add an entry for each affected field:
   ```json
   {"field": "press", "jobs": ["J00412", "J01877"], "reason": "decimal press rate (ADR 0002)",
    "approved_by": "product owner", "date": "2027-01-15"}
   ```
   Use `"jobs": "all"` only when every job is meant to change.
3. The parity gate passes only if every divergence matches an entry. Unlisted changes still fail.
