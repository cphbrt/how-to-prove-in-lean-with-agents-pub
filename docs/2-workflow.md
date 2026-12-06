# 2. The workflow

The goal for a paper is every row of its results table `PROVED`. That takes many sessions. The method is the same
whether the paper is easy or hard: inventory everything, state everything, then work a queue of small provable
pieces until nothing is left, building whatever background theory is missing along the way.

## Nobody is waiting, and nobody will answer

Once their copy is set up, the mathematician is asked nothing, and the work never waits for them. One page is
theirs to read, `MAIN-STATEMENTS.md`: it is first written as soon as the statements are frozen (Stage 3), when
they are told once that it is there, and written again for the final statements (`docs/9-finishing.md`). If
they look in at any other time, they look at one place:

```bash
python3 tools/progress.py      # rewrites PROGRESS.md and progress.html
```

Run it at the start of every session and after every closed item, so the page is always current. The page
carries the time it was written: opened two hours later with no newer run, it tells the reader that the
session has stopped and that "continue" resumes it. It builds the project, so run it in the main
checkout when no other build is going there (sub-agents work in their own worktrees, `docs/4-proving.md`). It
shows, per paper, how many rows of the results table are proved, how many have their statements reviewed and
frozen, how many are written in Lean, how much of the foundations is proved, and what is still left before the
paper is done; and, from the handoff and its own record, the pace, the forecast, any stopping time, and the
hours at work each day with the results proved in them (`docs/6-pacing.md`). What is proved,
from which axioms, and whether a frozen statement or a definition under it has changed are computed by the gate
from what Lean reports. The list of the paper's results and the reviews are files you write, so the page is
only as complete as they are.

A statement is **reviewed and frozen** when a second agent has compared it, and every definition under it, with
the paper and found it faithful, and the gate has recorded its fingerprint (`docs/3-statements.md`). A result
counts on the progress page only when its frozen statement is proved and that review is still on file: if a
later row in `REVIEW.md` withdraws the verdict, the statement reads `UNREVIEWED` and stops counting. The same
happens to every statement of a paper while its `REVIEW.md` contains a table line the gate cannot read.

## Where the state of the work lives

Read these at the start of every session. Keep them current; a later session knows only what they say.

| File | What it holds |
|---|---|
| `PROGRESS.md`, `progress.html` | The progress page, written by `tools/progress.py`. Never edit by hand |
| `sources/<id>/RESULTS.md` | One row per numbered result of the paper: Lean name, status, notes. The only measure of progress |
| `sources/<id>/BLUEPRINT.md` | The layers of background theory the paper stands on, each item marked as in Mathlib, in an outside library, built here, or missing |
| `sources/<id>/claims.txt` | The Lean names of the paper's results (what the gate checks) |
| `sources/<id>/claims.lock.json` | Fingerprints of frozen statements and of the definitions under them (written only by the gate when it freezes) |
| `sources/<id>/NOTES.md` | Reading decisions, corrections to the paper (under a heading "Corrections", one sub-heading each), and a "Handoff" section that begins with the lines `Pace:`, `Now:`, `Forecast:` and, if asked for, `Stop at:` (`docs/6-pacing.md`), then what you were doing, what is stuck and why |
| `sources/<id>/REVIEW.md`, `FINAL-REVIEW*.md`, `COVERAGE*.md`, `CONFIRMATION*.md` | The independent reviews of each statement against the paper, and the reports of the finishing rounds (`docs/9-finishing.md`); the gate freezes a statement only if `REVIEW.md` has its row |
| `sources/<id>/reviews/` | Each reviewer's answer as it came, with its brief (`docs/3-statements.md`) |
| `sources/<id>/main.txt` | The Lean names of the main statements, the ones translated back for the mathematician (`docs/9-finishing.md`) |
| `sources/<id>/back-translation/` | `TEXT.md`, `LEAN.md`, `NAMES.md` (written only by `tools/check.py <id> --translate`, never edited); `OUTPUT.md`, the translator's answer as it came; `PAPER.md`, the paper's own sentence for each main statement, quoted by you. From these `tools/check.py --page` writes `MAIN-STATEMENTS.md` |
| `sources/<id>/SCOPE.md` | Only if the mathematician asked for a part of the paper: their words, with the date (`docs/6-pacing.md`) |
| `sources/<id>/second-opinion/` | The skeptical referees' reports, unedited (`docs/9-finishing.md`) |
| `sources/<id>/REFERENCES.md` | Which other papers and libraries were fetched and why |
| `issues/open/`, `issues/closed/` | Problems agents have reported, and how each was resolved (`docs/7-issues.md`) |
| `docs/LESSONS.md` | Rules this project has learned; every agent reads it |

`<id>` is the arXiv identifier, for example `1509.05363` (an old-style identifier such as `math/0211159` becomes
the folder `math-0211159`). Use a short CamelCase name for the Lean folder, for example
`Papers/ErdosDiscrepancy/`.

Three commands tell you where things stand:

```bash
python3 tools/check.py <id>      # each of the paper's results: PROVED, OPEN, CHANGED, …
python3 tools/check.py --todo    # the work queue: every unproved declaration, READY ones first
python3 tools/check.py --status  # the final check: what is still missing before the work is finished
```

`--status` takes nothing on trust from earlier runs (it replays every file and follows every proof again), so
it is slower; use it when you believe a paper is done, not after every item. The progress page lists the same
missing things as far as the everyday checks can tell.

The first two print a line for every claim and every open declaration, which on a large paper is hundreds of
lines. After each item, when you only need to know what changed, add `--brief`: claims that are proved are
counted and not listed, every problem and every claim that is not proved is still shown, and the queue shows
its first 30 READY items with the counts. Everything you read is paid for (`docs/6-pacing.md`).

A claim that is a definition and not a theorem reads `DEFINED` where a theorem reads `PROVED`: the gate shows
that the reviewed, frozen definition compiles without `sorry`. Wherever these documents say every claim is
`PROVED`, `DEFINED` claims are included.

A declaration is READY when everything its statement mentions is already proved. Work on READY items.

## Stage 1. Get the paper and inventory it

```bash
tools/fetch_arxiv.sh https://arxiv.org/abs/1509.05363
```

This puts the PDF in `sources/<id>/paper.pdf` and the TeX source in `sources/<id>/source/`. Work from the TeX:
it has the exact statements, labels and line numbers. Some papers have no TeX on arXiv; the script says so, and
then you work from the PDF and cite page numbers where the docs say `file:line`. A paper not on arXiv is given
as a file path instead of a link: copy TeX files into `sources/<short-name>/source/` and a PDF to
`sources/<short-name>/paper.pdf`, and work from that.
The short name is made of the letters a to z and A to Z, digits, `.`, `_` and `-` (it goes on the page the
mathematician reads and into commands as it is; the gate refuses any other).

No paper file is committed to git, whether downloaded or the mathematician's own: `.gitignore` covers exactly
those two places, so put paper files nowhere else (`docs/0-privacy.md`).

Read the whole paper, every `.tex` file, appendix included. Write `sources/<id>/RESULTS.md` with one row for
every numbered statement (definitions, lemmas, propositions, theorems, corollaries, and remarks or examples that
make a mathematical claim), in the paper's order:

```markdown
| Result | Where (file:line) | Lean name | Status | Notes |
|---|---|---|---|---|
| Definition 2.1 | main.tex:140 | | not started | |
| Lemma 2.3 | main.tex:171 | | not started | proof cites [12, Thm 4.1] |
```

The `Result` cell is the name of the result as the paper has it. It later heads that result on the page the
mathematician reads, so write it as plain words ("Theorem 2.4", "Lemma 3 (compactness)"), without TeX: the gate
does not read a row whose name holds `$`, a backslash, HTML or a character that does not print, and says which.

Below it, a second table "Unnumbered assertions", with its own header line and the same columns: every sentence in which the authors
assert a mathematical fact in their own voice outside a numbered environment (the introduction's claims, the
sentence after a theorem, the last line of a lemma, remarks that extend a result). These are the items a first pass misses and a
final review finds; listing them now is cheaper.

Progress is rows of this table that the gate reports `PROVED`, never stubs, helper lemmas or lines.

The progress page and the finish check take the paper's results from this file, row by row. A row counts as
done only when the Lean name in it (or each of them, for a result stated in parts) is listed in `claims.txt`
and the gate reports it `PROVED` or `DEFINED`; a row without a Lean name is not done. The only rows left out
are those whose Notes cell begins with `cited background:` (a sentence that only cites other work; say from
where) or `no claim:` (then say why), written just so, with the colon. Mark rows that way rather than deleting them. A row left out accounts for
no claim: a name listed in `claims.txt` belongs in a row that counts.

Two rows may state the same result: a sentence of the introduction that restates the main theorem, say. The
first row that names a claim is the result. A later row naming the same claim counts only if its Notes cell
begins with `same as` followed by the first row's label or Lean name (`same as Theorem 2.4`); otherwise the
gate asks for a claim of its own. The row that comes first in the file carries the claim, whichever of the two
the paper prints first, and one row cannot be `same as` two different results.

A third marker, `out of scope:`, exists for one case only: the mathematician has said that part of the paper
need not be proved (`docs/6-pacing.md`, "Limits the mathematician can set"). Then each result left out keeps
its row, with Notes beginning `out of scope:` and their reason, and `sources/<id>/SCOPE.md` records their words
and the date; the gate refuses the marker without that file. Such a paper is never reported as plainly
finished: the gate, the progress page and the pages you write all say PARTIAL SCOPE and list what was left
out. You never use this marker on your own judgement, and a result that an in-scope result needs is in scope.

Keep the file to these tables, headings and plain sentences, and write every table in exactly this form: a
header line, a line of dashes under it, then its rows; each of these lines starts at the very beginning of its
line and begins and ends with `|`; every row has as many cells as the header; and there is an empty line before
the header and after the last row. Every table must have the `Lean name` and `Notes` columns. Inside a table,
write a bar that is part of the text as `\|`, also between backticks (`` `\|x\| ≤ 1` ``): every other `|` divides
cells. Outside a table, write a bar as `\|` or put it between backticks. In a formula, write `\lvert x \rvert`,
`\mid` or `\Vert` instead of a bar. The `Lean name` cell holds Lean names and nothing else: each between backticks, spelled exactly as in
`claims.txt`, with commas between them; remarks go in `Notes`, and a cell that is empty or holds only a dash
names nothing. There is one `Lean name` column. The gate reads this one form and
guesses at nothing else: whatever it cannot read (a line with `|` outside a table, a row with too few or too
many cells, a table that is indented or sits in a list, HTML) it reports, naming the line, and until that line
is put right the paper is not finished. A table inside a fenced code block or an HTML comment is not a table.

`claims.txt` has one full Lean name per line (lines starting with `#` are comments). A name listed twice is an
error, and so is one declaration listed under two spellings (`P.x` and `P.«x»`); the spelling in `claims.txt`
is the one to use in `REVIEW.md` and `RESULTS.md`. Every claim must be named by some row of `RESULTS.md` that counts: a claim that no such row names keeps the paper
from being finished, so when a review adds a claim, add its row.

## Stage 2. Get what the paper stands on, and write the blueprint

For each result, list what its statement and proof use: definitions, standard theory, results cited from other
papers. Then find where each of those will come from, in this order:

1. **Mathlib.** Search it (`grep` under `.lake/packages/mathlib/Mathlib`, `exact?`). Use Mathlib's version.
2. **An outside Lean library** that already formalizes it. See `docs/5-foundations.md` for how to find one,
   check it, and copy the files you need into `vendor/`. This can save weeks.
3. **A cited paper.** If it is on arXiv, fetch it with `tools/fetch_arxiv.sh` into its own `sources/<id>/`; find
   the identifier in the bibliography, or by searching for that exact title. Follow citations of citations as
   far as a proof actually needs.
   - **Only cited papers.** Fetch a paper only if it is in the bibliography of the paper you are proving, or of
     a paper already fetched this way, and a proof needs it. Do not go looking for other papers that might be
     useful: that search has no end.
   - **Textbook material comes from your own knowledge.** Standard results (anything a graduate textbook in the
     field proves) are stated and proved here directly; do not fetch sources for them.
   - For a cited book or paywalled article, work from the statement as the citing paper quotes it and from your
     own knowledge of the result. If the exact statement cannot be pinned down that way, state the weakest
     version the paper's proof actually uses, and record that choice in `NOTES.md`.
4. **Nowhere yet.** Then you will build it here.

Record fetches in `REFERENCES.md`. Write `sources/<id>/BLUEPRINT.md`: the background theory as layers, lowest
first, each layer depending only on those below it, ending with the paper's own sections:

```markdown
## L3. Integration on product spaces

| Item | Kind | Status | Needed by | Size |
|---|---|---|---|---|
| Integral of a function against a kernel | definition | missing | Def 2.4, Thm 1.2 | medium |
| Change of variables for Lipschitz maps | theorem | outside library X | Lemma 3.5 | – |
```

Status is one of: in Mathlib, in outside library (name it), built here, partial, missing. The blueprint is the
plan for the whole campaign: it shows how much is missing and in what order to build it.

A cited result that is neither in Mathlib nor in a library becomes a result of its own: state it in
`Papers/<Name>/Cited.lean` with its citation and a `sorry`, and it joins the queue like everything else. The gate
keeps reporting what depends on it as `OPEN` until it is proved, which is the honest status. Prove cited results
too; a paper is not finished while it rests on unproved citations. Leave the deepest ones for last and say
clearly in `RESULTS.md` which results still rest on which citations.

## Stage 3. State everything: the skeleton

Read `docs/3-statements.md`. Then write the whole paper as a skeleton that compiles, every proof a `sorry`:

- `Library/…`: the missing background layers from the blueprint, as definitions and stubbed lemmas.
- `Papers/<Name>/Defs.lean`: the paper's own definitions.
- `Papers/<Name>/Statements.lean` (split by section when it grows): one theorem per numbered result, named after
  the paper's numbering (`lemma_2_3`, `theorem_4_1`), each with a docstring quoting the paper.
- `sources/<id>/claims.txt`: the full Lean names of those theorems.

Statements come before proofs, for the whole paper. Writing the last theorem's statement is what reveals which
definitions and layers are really needed. Fill in the Lean names in `RESULTS.md`.

Then test and review every statement as `docs/3-statements.md` describes, and freeze the ones that pass. The
gate freezes a statement only if `REVIEW.md` records a "Faithful" verdict for exactly that statement and its
definitions:

```bash
python3 tools/check.py <id> --freeze-all
```

**Then, before the proving starts, the mathematician's first look.** Everything after this point is spent on
proving these statements, so this is when a wrong one is cheapest to find. Follow "The main statements,
translated back" in `docs/9-finishing.md` now: name the main statements in `sources/<id>/main.txt`, run
`python3 tools/check.py <id> --translate`, give the text it writes to a fresh translator, save the answer, quote
the paper's sentences, and have the gate write the first `MAIN-STATEMENTS.md` (`python3 tools/check.py --page`).
Tell the mathematician once that it is there and that reading it against the paper is the one check that is
theirs; then go on to Stage 4 without waiting. If they asked to stop when the statements are frozen (`Stop at:`
in the handoff), stop here. From now on, whenever a main statement or a definition under it changes, the
progress run replaces the translation on that page by a line saying that a new one is being made, and the
work is not finished until the page holds the final statements.

## Stage 4. Prove: work the queue

Read `docs/4-proving.md`. Repeat until the queue is empty:

1. `python3 tools/check.py --todo --brief`. Take a READY item: prefer the lowest layer, and items that unblock
   the most.
2. Prove it. If it resists for about ten minutes, split it into two to six smaller stubs and take those, or take
   another READY item. Never weaken it.
3. `lake build`, then `python3 tools/check.py <id> --brief`. Update `RESULTS.md` when a paper result turns
   `PROVED`.
   (`UNFROZEN` means the proof is complete but the statement was never reviewed and frozen: it does not count
   until it is. `UNREVIEWED` means it was frozen but its latest review row is no longer a "Faithful" verdict
   for it. `UNCHECKED` means a compiled file failed the kernel replay: see `docs/7-issues.md`.) The gate builds
   every file under `Library/` and `Papers/` itself, so it never reports from stale compiled files.
4. Commit.

Background lemmas, intermediate steps and children of split results are all just stubs in the queue. Only the
paper's own results (the names in `claims.txt`) are frozen; everything else you may restate, generalize or delete
as the proof requires.

## Stage 5. Build reusable pieces as you go

Read `docs/5-foundations.md`. A lemma lands once, in the lowest layer where it makes sense, and is imported from
there. Never copy a helper into a second file.

## Starting a session

1. Read `docs/LESSONS.md`, `NOTES.md` (the Handoff section first, with the pace on its first line and any
   `Stop at:` under it: `docs/6-pacing.md`), `RESULTS.md`, `BLUEPRINT.md` and, if there is one, `SCOPE.md`.
   Read and deal with everything in `issues/open/` (`docs/7-issues.md`). If the mathematician's message sets a
   limit ("for two hours", "only Section 3"), record it before anything else.
2. `git status` and `git worktree list`. If the last session was cut off, it may have left edits that were
   never committed, or worktrees of sub-agents that no longer exist. Build; commit what builds and belongs,
   return anything half-done to a `sorry` with a comment, and remove the stale worktrees. Work that a cut-off
   sub-agent never handed back is simply still in the queue.
3. `lake build`, `python3 tools/check.py <id>`, `python3 tools/check.py --todo`, then
   `python3 tools/progress.py`, so that the page shows a session is at work.
4. Write the first lines of this session's handoff now (what you intend to do), and update it after every wave
   of work: a session can be cut off without warning.
5. Continue from the handoff, or take READY items. Read `issues/open/` again after every wave of work, not only
   now: file what the sub-agents reported, and deal with it.

## Keeping a session going, and ending it

Nobody is there to start the next session, so do not end this one while there is work you can do. Stop when the
paper is done, when the mathematician says stop, or when a stopping time or point they set is reached
(`docs/6-pacing.md`); not when a result is hard, and not because a batch of sub-agents has just come back.
After each wave, look at the clock if a `Stop at:` time is set, rewrite the `Forecast:` line, take the next
READY items and go on.

Do not end your turn to wait for something that is still running (a build, the set-up, a sub-agent):
in some tools that ends the session and stops it. Wait for it, or do other work and come back to it.

A long session loses track of its own beginning. Whenever you notice you are unsure what was decided, or your
earlier context has been summarised away, read the handoff, `docs/LESSONS.md`, `AGENTS.md` and this document
again before going on.

When you do stop:

1. Make the project build. Anything half-done goes back to a `sorry` with a comment on what was tried.
2. Run the gate. Update `RESULTS.md` and `BLUEPRINT.md`.
3. Rewrite the Handoff section of `NOTES.md`: what was done, what is in progress, what is stuck and why, what to
   take next. Its line `Now:` says that nothing is running and why (`Now: nothing; stopped at 18:00 as asked`).
4. Commit (and push, if the mathematician asked for a private backup and the privacy check passes).
5. `python3 tools/progress.py`. The progress page is the report; if the mathematician is there, tell them in two
   lines where things stand and that "continue" in this folder picks the work up again.

## Auditing yourself

Every few sessions, and before calling a paper done:

- **Coverage.** Re-read the paper against `RESULTS.md`. Is every numbered statement a row? Does every row have a
  Lean name in `claims.txt`? Results that were never stated do not show up as failures anywhere.
- **Review.** Is every frozen statement covered by `REVIEW.md`, with no "Differs" or "Cannot tell" left?
- **Whole-paper check.** `lake build`, then the gate: no problem line (`SHORTCUT`, `UNSAFE`, `UNCHECKED`,
  `PACKAGE`, `UNSCANNED`, `AXIOM`), every claim `PROVED` or `DEFINED`, and no assumed citations.

## Finishing a paper

When the gate shows every claim `PROVED`, the paper is not yet done, and what remains is a real phase of the
work: in the first full run of this method the number of claims grew about five-fold between "all proved" and
"done". Read `docs/9-finishing.md` and follow it: review rounds until one finds nothing wrong with a statement
(three at most, unless the mathematician says otherwise), a coverage pass over every sentence of the paper, skeptical referees, every
finding adjudicated, second proofs along the paper's lines, the headline theorem as one statement, the main
statements translated back again as they finally stand, and the pages the mathematician reads.

A paper is done when the list under "Done" in `docs/9-finishing.md` holds. `python3 tools/check.py --status`
checks the parts of it that a program can check and lists which are still missing. Keep working until it reports
nothing missing; it cannot check the rest of the list, which is yours.
