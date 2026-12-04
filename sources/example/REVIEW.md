# Review of the example's statements

**These two rows are not reviews.** The example has no paper behind it and nobody reviewed it: the rows were
written by hand so that the gate has something to demonstrate on, and they show the format only. Do not take
them as a pattern for how a row comes to be.

In a real paper there is one row per claim, written only after an independent reviewer has compared that
statement with the paper, and the reviewer's answer is kept as it came under `sources/<id>/reviews/` and named
in the row's Notes (`docs/3-statements.md`). The gate freezes a statement only if its row says `Faithful` or
`Faithful to a documented correction` and carries the statement's current fingerprint, as printed by
`python3 tools/check.py <id> --fingerprint`.

| Lean name | Verdict | Fingerprint | Notes |
|---|---|---|---|
| `Example.lemma_1` | Faithful | `fae68900d24ef037b8e3aa777c823bcb58ed10c3764490dd55b8a644ecdc312d` | format example, not a review: sorted matching costs no more than crossed matching, for the quadratic cost |
| `Example.lemma_2` | Faithful | `6c41c396068b8c19f309d66a6b83dcba79c6308f593b46f3bd0b4b79dfb8a778` | format example, not a review: the cost is symmetric |
