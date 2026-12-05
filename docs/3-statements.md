# 3. Stating results

Lean checks that a proof proves its statement. Nothing checks that the statement is the one in the paper. That
gap is where formalization projects go wrong: vacuous theorems, definitions that silently mean something else,
special cases passed off as the general result. So statements get tested, reviewed by an independent agent, and
frozen before any proving. None of this waits for the mathematician.

## Writing a statement

- **Say exactly what the paper says**: same generality, same hypotheses, same constants, same conclusion, and
  all of the conclusion. A sentence like "the problem is well-posed" may assert existence, uniqueness and
  continuous dependence on the data; state every part. Do not specialize (dimension 1, finite sets, probability
  measures only), strengthen or weaken. If the paper's statement is ambiguous, pick the reading a careful reader
  would, and record the choice.
- **Use Mathlib's notions**, not home-made ones, wherever Mathlib has the concept. Search first, on this
  machine only: `exact?`, `apply?`, or `grep` under `.lake/packages/mathlib/Mathlib` (see `docs/0-privacy.md`).
- **One theorem per numbered result.** If a result has several parts, state them as one conjunction or as
  `theorem_4_1_i`, `theorem_4_1_ii`, and list each in `claims.txt`.
- **Put hypotheses the paper leaves implicit into the statement** (measurability, integrability, nonemptiness,
  compactness) and list each one in `NOTES.md`. These are remarks the author will want to see.
- **State the headline theorem as ONE theorem, early.** If the main theorem has parts (a)–(c), also state all
  of them together for one and the same object (`theorem_main_full`), in the strongest forms. Three separate
  existence statements do not say the three properties hold for the same object. Keep a general lemma under each
  part so the combined statement is a recombination.
- **Cover the paper's hypothesis literally.** If the paper says "a continuous function" and your theorem takes
  a Lipschitz one, either prove the bridge (the paper's hypothesis implies yours) or state the theorem under
  the paper's hypothesis as well. The same for every structure you bundle: the reader must be able to feed in
  exactly what the paper assumes.
- **Unnumbered assertions are results too.** The sentence after a theorem, the last line of a lemma, claims in
  the introduction and in remarks, the words "well defined": list them in `RESULTS.md` under "Unnumbered
  assertions" in Stage 1 and state them like everything else, or mark them `cited background:` with the source.
- **Every reading decision goes in `NOTES.md`**: the phrase, the possible readings, your choice, and why.

## Traps in how Lean reads mathematics

Each of these has produced a wrong statement in real projects.

| Trap | What happens | Defence |
|---|---|---|
| `ContDiff ℝ ⊤ f` | In current Mathlib this means analytic, not smooth | Write `ContDiff ℝ ∞ f` (after `open scoped ContDiff`) for smooth |
| `∫ t, f t + c` and `∑ i, f i + c` | They read differently. `∫`, `∫⁻`, `⨆`, `⨅`, `⋃` take in everything up to the next relation sign: `∫ t, f t + c` is ∫ (f t + c). `∑`, `∏` and `∑'` bind more tightly than `+` (and less tightly than `*`): `∑ i, f i + c` is (∑ f i) + c | Parenthesize, both ways: `(∫ t, f t) + c`, `∑ i, (f i + c)` |
| Division by zero | `x / 0 = 0` in Lean | State that denominators are nonzero |
| Non-integrable integrals | `∫ f = 0` when `f` is not integrable | State integrability |
| `ℝ≥0∞` and `ℝ≥0` | Subtraction is truncated at 0; `(∞).toReal = 0` | Convert finite quantities to `ℝ` before subtracting |
| Non-measurable functions | Lean's Lᵖ norm of a non-measurable function is infinite, and many integral lemmas silently need measurability. A statement "for every function" then includes non-measurable ones and can be false | Quantify over measurable (or a.e. strongly measurable) objects, or over the space the paper means (Lᵖ, continuous functions) |
| Empty and unbounded sets | `sSup ∅ = 0` and the supremum of an unbounded set of reals is 0 | State nonemptiness and boundedness |
| Vacuous hypotheses | If nothing satisfies the hypotheses, any conclusion is provable | Exhibit an object satisfying them (below) |
| Local instances | In `∃ m : MetricSpace X, … dist x y …` every `dist` is the new one | Print with `set_option pp.explicit true` when a structure is quantified |
| "Increasing", "positive", "metric" | Strict or not? Zero allowed? Pseudo or extended? | Record the reading; flag it in `NOTES.md` when it matters |
| Natural-number subtraction | `2 - 3 = 0` in `ℕ` | Work in `ℤ` or `ℝ`, or state the inequality |
| Objects chosen up to null sets | A conditional expectation, a density, or anything else picked with `Classical.choose` from an almost-everywhere class has no determined value at a point, even for well-behaved input. A statement that is `∀ x` in such an object can be neither proved nor refuted | State it `∀ᵐ x`, or under an integral; where a pointwise-defined object exists (an honest derivative, a continuous representative), use it for pointwise constructions and switch a.e. |
| Structures tied to an arbitrary choice | A structure defined through the library's preferred choice at each point (a preferred chart, basis or representative) can be EMPTY for a legitimate presentation of the object, e.g. one whose pieces are disconnected. Every theorem assuming it is then vacuous there. A choice made separately at each point is also not measurable in the point | Define the notion intrinsically, so that it does not depend on the choice, or prove it is inhabited for every object the paper covers; state measurable things relative to one fixed finite choice |
| "≲", "is Lipschitz", "bounded" | One constant for all objects, or one for each bounded set? The paper's sentence may read globally while its use is local | State the reading the sentence has; if the proof gives the global form under a global hypothesis, state that too |
| Ends of a range | "p ≥ 1" may include ∞; `p : ℝ` silently excludes it, and a constant depending on `p` does not pass to the limit | Use `ℝ≥0∞` where the paper's range includes ∞ and state the corner cases, or record why they are excluded |
| "Metric space", "distance" | A distance defined as an infimum (over chains, paths, couplings) is +∞ where there is nothing to take the infimum over: the honest structure is an extended metric space | State the extended form, and separately where the distance is finite |
| Refuting through a junk value | "The printed statement is false" proved via "the Bochner integral of a non-integrable function is 0" is true in Lean and unconvincing | Also state the refutation convention-free (`∫⁻ … = ∞`) and cite that form |
| `{M : Type}` in a statement | Fixes the universe; the result does not apply to types in higher universes | Write `{M : Type*}` |
| `opaque`, and constants nothing is known about | A constant declared `opaque`, or taken from a structure field or an existential with no property attached, stands for nothing in particular: a theorem about it says only that some such thing exists. The gate does not flag it | Define the paper's objects by `def` with their real definition; where a statement is about "the" object of a construction, state the property that pins it down |
| An "iff" or existential over a possibly empty type | False or vacuous in the empty corner (empty set, empty interval, no such object in small dimension) | Test every bridge statement on the empty and degenerate cases before sending it to a prover |

## Test each statement

1. **It compiles.** `lake build`.
2. **It is not vacuous.** Write a Lean `example` exhibiting an object that satisfies all the hypotheses (in
   `Papers/<Name>/Sanity.lean`), including an instance of every structure or typeclass the statement assumes (an
   order, a metric, a group action): a theorem about objects that are never constructed may be about nothing.
   One concrete model for the whole paper (a finite set, an interval, ℝⁿ) usually serves every result. Check
   also that no junk value (division by zero, a non-integrable integral, `ℝ≥0∞` infinity, an empty set) makes
   it trivially true.
3. **Each definition means what it should.** For every definition the paper's statements rest on, write in the
   same `Sanity.lean` one `example` showing that a standard object satisfies it, and one showing that a
   well-known near-miss does not (`¬ …`): the object every textbook gives as the thing this notion excludes. A
   definition that accepts the near-miss, or rejects the standard example, is not the paper's notion, however
   natural it looks. This covers the definitions in `Library/` that the paper's statements use as well as the
   paper's own. Every `example` in `Sanity.lean` is proved, with no `sorry`. The work is not finished while a
   paper has no `Sanity.lean`, or one that imports none of the paper's files or contains no test
   (`docs/9-finishing.md`).
4. **It is not obviously false.** Test it numerically (a short Python script; see "Programs as tools" in
   `docs/4-proving.md`) on small, random and degenerate cases: size 0 and 1, zeros, equal points. If it fails,
   check your statement against the paper first. If the statement is faithful and still fails, you may have
   found an error in the paper: see below.
5. **It needs its hypotheses.** For each headline result, drop each main hypothesis in turn and ask what
   happens. Either the statement becomes false, and you can say why in a line, or it is still provable, and then
   the conclusion is probably weaker than the paper's or the hypothesis is doing nothing. Record the answer in
   `NOTES.md`.

## Independent review

The agent that wrote a statement is the worst judge of it. Before anything is frozen, a different agent checks
that each statement, and each definition under it, says what the paper means: not just the same symbols, but the
mathematical content the authors are communicating.

- **On Claude:** run the review as a sub-agent on **Fable**, with a fresh context, doing only this
  (`docs/6-pacing.md`). Keep it targeted: one section's statements and their definitions per reviewer.
- **On Codex:** run it as a fresh-context sub-agent, or as a separate fresh session, at high reasoning effort.
- **On Antigravity:** run it as a fresh-context sub-agent on the strongest model tier available, doing only
  this, one section per reviewer.
- If none of these is possible, do it yourself as a separate pass, starting from the Lean and not from your
  notes, record in `REVIEW.md` that the review was not independent, and say so on the cover page when the paper
  is done: the reader is promised a second agent.

Give the reviewer the paper's TeX and the Lean files, not your `NOTES.md`, with this brief:

> The Lean kernel checks proofs. It cannot check whether each Lean statement and definition faithfully says what
> the paper says. That is your job. You did not write this formalization; be skeptical. For each result in
> `claims.txt`: unfold every definition down to Mathlib-level notions, translate the Lean statement into plain
> mathematical English without looking at the paper, then compare with the paper's statement: generality,
> hypotheses, quantifier order, constants, strictness of inequalities, special cases. Check the traps listed in
> `docs/3-statements.md`, one by one, including measurability and integrability of every quantified function. Ask of each definition and statement: is this what the authors are communicating, or
> only something that looks like it? Would the authors accept it as their result? Does it assert every part of
> the paper's sentence? Is every assumed structure actually constructed somewhere, so the result is not vacuous? Give one verdict per result:
> **Faithful**, **Faithful to a documented correction**,
> **Differs** (say how), or **Cannot tell** (say what is unclear). Form your verdicts before reading any notes.

Ask the reviewer for the **exact Lean text** of every change it wants, so that there is no doubt what it
meant. Using that text does not make the result reviewed: every new or changed statement goes to a reviewer
again, in the form it finally has. A row records only the verdict that a review gave for the statement
with that fingerprint (the reviewer's, or in the last case above your own separate pass). Never record
`Faithful` for a statement that has not been reviewed in that form, even one copied word for word from the
reviewer, or one changed to answer a "Differs" or "Cannot tell". A new statement added beside an old one leaves
the old one's verdict as it was.

**Keep what the reviewer wrote.** Have each reviewer write its answer itself into a file you name in its brief,
under `sources/<id>/reviews/` (one file per review, named by date and section: `2026-12-04-section-2.md`; it
edits nothing else), beside the brief it was given, written out whole, and the fingerprints it was shown
(`2026-12-04-section-2-brief.md`), and name the review's file in the `Notes` cell of every row that rests on
it. Do not type a reviewer's answer out yourself from its message: a word can change on the way. If your tool
leaves no other way, say so in the file's first line. The gate reads
only the row; the file is what lets a later reviewer, the mathematician, or anyone who doubts a verdict see
that a review of that statement took place and what it said. A row with no review on file behind it is a row
you wrote yourself.

Write the verdicts to `sources/<id>/REVIEW.md` as a table with one row per result, each with the fingerprint of
the statement that was reviewed. `python3 tools/check.py <id> --fingerprint` prints the fingerprint of every
claim (or of the ones you name); it covers the statement and every definition of this project under it. The
gate reads the columns `Lean name`, `Verdict` and `Fingerprint`; other columns are yours:

```markdown
| Lean name | Verdict | Fingerprint | Notes |
|---|---|---|---|
| `Name.lemma_2_3` | Faithful | `<the 64 characters printed by --fingerprint>` | as in the paper |
```

Give each claim a row of its own (its name exactly as `claims.txt` lists it, between backticks, alone in the
`Lean name` cell) and the whole fingerprint. The file has rows for claims only: when a claim is renamed or taken
out of `claims.txt`, take its rows out too. Write the table in exactly the form `RESULTS.md` uses
(`docs/2-workflow.md`, Stage 1); the rest of the file is yours (headings, sentences, Lean in fenced code blocks
that start at the very beginning of a line). The gate guesses at nothing here either: a line it cannot read, a
`Lean name` cell with anything but one name between backticks, a row for a name `claims.txt` does not list, or a
table with some of the three columns but not all makes it refuse to rely on the file at all. It then freezes
nothing and shows every frozen statement of the paper as `UNREVIEWED` until the line it names is put right. A
table in a fenced code block or an HTML comment is not read.

A table of your own in this file (a summary of rounds, say) must not use the words `Lean name`, `Verdict` or
`Fingerprint` in its column names, and a review table uses each of them once: write `Earlier result`, not `Prior
verdict`. A verdict cell that is to count holds one of the two `Faithful` verdicts and nothing more: `Faithful*`
or `Faithful, but…` is not `Faithful`, and that row's statement is then not reviewed. Put reservations in `Notes`; if there is one
that matters, the verdict is not `Faithful`.

If a result is reviewed again,
add a new row: the last row for a name is the one
that counts, also after freezing. A later row that says "Differs" or "Cannot tell" for a frozen statement makes
the gate report it `UNREVIEWED`, and it stops counting until a new "Faithful" row is added for it. Fix every
"Differs" and resolve every "Cannot tell" (change the statement, or give the reviewer the TeX or Lean it
lacked), then have those statements reviewed again: only the verdict of that new review settles them.

## Review, then freeze

When a statement compiles, passes its tests and has a "Faithful" verdict from the reviewer, freeze it:

```bash
python3 tools/check.py <id> --freeze Name.lemma_2_3     # or --freeze-all
```

The gate freezes a statement only if `REVIEW.md` has a row for it with a verdict of "Faithful" or "Faithful to
a documented correction" and the fingerprint of the statement as it is now. So a statement, or a definition
under it, that changed after the review cannot be frozen until it has been reviewed again.

Until a statement is frozen the gate never reports it `PROVED`: a finished proof of an unfrozen statement shows
as `UNFROZEN` and does not count. From then on the gate reports any change to the statement, or to a definition
under it, as `CHANGED`, and names what changed. A frozen statement is never edited to make it easier to prove.
If a review finds that it does not say what the paper says, or a definition under it has to change, correct it,
put every statement affected through its tests and the review again, and freeze each again deliberately with
`--refreeze`, which the gate accepts only with a new review row; record why in `NOTES.md`. If it is the paper
that is wrong, the fix is a correction with its own name, as below.

Only the paper's own results are frozen. Background lemmas and intermediate steps are not.

## When the paper is wrong

Even careful published papers can contain errors: a misprinted constant, a missing hypothesis, a min that
should be a max, now and then a false proposition. Far more often the error is in your reading or your Lean, so
rule that out first. If a faithful statement fails a test, or every proof
attempt breaks at the same specific step:

1. Keep the result exactly as printed, as `<name>_as_printed`, and prove its negation with an explicit
   counterexample, small enough to check by hand.
2. Find the smallest change that makes it true (a constant, a hypothesis, a quantifier). State that as the
   result, test it, have it reviewed, freeze it, prove it. If no correct version can be found, the proved
   counterexample alone is the finished state for that result.
3. Record it in `NOTES.md` under "Corrections": the paper's words quoted with file and line, what is wrong, where
   the paper's proof breaks, how it should read (if a repair was found), and the Lean names of both versions.
   Mark the row in `RESULTS.md` "proved in corrected form", or "false as printed, no repair found".
4. Corrections are among the most useful things this work produces: keep that section of `NOTES.md` readable
   by a mathematician.

Never quietly prove a corrected version in place of the printed one, and never treat a weaker statement as the
paper's.
