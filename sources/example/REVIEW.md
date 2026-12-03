# Review of the example's statements

One row per claim, written after an independent review of that statement against the paper
(`docs/3-statements.md`). The gate freezes a statement only if its row here says `Faithful` or
`Faithful to a documented correction` and carries the statement's current fingerprint, as printed by
`python3 tools/check.py example --fingerprint`. The example has no paper behind it; these two rows show the format.

| Lean name | Verdict | Fingerprint | Notes |
|---|---|---|---|
| `Example.lemma_1` | Faithful | `fae68900d24ef037b8e3aa777c823bcb58ed10c3764490dd55b8a644ecdc312d` | sorted matching costs no more than crossed matching, for the quadratic cost |
| `Example.lemma_2` | Faithful | `6c41c396068b8c19f309d66a6b83dcba79c6308f593b46f3bd0b4b79dfb8a778` | the cost is symmetric |
