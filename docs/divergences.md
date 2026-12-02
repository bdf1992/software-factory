# Approving a divergence

`factory/divergences.json` lists every intended difference between legacy and modern output. It is empty today: the port agrees exactly with legacy on the full corpus.

An approval covers one exact change and nothing else:

```json
{"input_sha": "3f1c9a0d2b7e4c11", "field": "press", "legacy": "25.00", "modern": "25.01",
 "reason": "decimal press rate (ADR 0002)", "approved_by": "product owner", "date": "2027-01-15"}
```

- `input_sha` identifies the job by its exact input text (shown in every parity report), so the approval cannot drift to a different job when the corpus changes size.
- `legacy` and `modern` are the exact values reviewed. If a later change produces any other value for that job and field, parity fails again.
- `reason`, `approved_by` and `date` are required and validated. A malformed register stops the factory; it never counts as empty.

Reports list approved differences separately from exact agreement, so "PASS with N approved divergences" never reads as exact parity.
