# 9. Finishing: reviews, second opinions, and the pages the mathematician reads

"Every claim `PROVED`" is the middle of the work, not the end. In the first full run of this method the gate
showed every claim proved well before the end; by the time the paper was done there were about five times as
many claims. Everything in between came from reviewers finding that a Lean statement said less than the paper's
sentence, and from stating and proving the difference. Most of those additions took minutes, because the proofs had already built the lemmas they
needed. Plan for this phase; do not treat it as an afterthought.

## The finishing loop

Repeat until a round finds nothing:

1. **Final review** by a fresh-context reviewer on the strongest model (`docs/3-statements.md`, "Independent
   review"), over the headline theorems and every definition under them, then over everything else. Ask it for
   the **exact Lean text** of every change it wants. Verdicts go in `sources/<id>/FINAL-REVIEW.md` (later rounds:
   `FINAL-REVIEW-2.md`, …).
2. **Sentence-by-sentence coverage pass.** A reviewer walks the TeX from the first line of the introduction to
   the last line before the bibliography and lists every assertion the authors make in their own voice: numbered
   results, but also the sentence after a theorem ("this also implies …"), the last line of a lemma ("the
   analogous estimates hold for …"), remarks, examples, claims in the introduction, and "well-defined" asides.
   Each is matched to a claim, marked `cited background:` (say from where), or reported as missing.
3. **Skeptical referees** (next section).
4. **Adjudicate every finding** (below), prove what is owed, and have ONE reviewer pass confirm the new
   statements before freezing them.
5. **The main statements, translated back** (below), once the headline theorem exists as one statement.
6. **Confirmation round.** A fresh reviewer re-checks the previous findings and re-reads the headline statements
   and the corrections page. If it lists anything, go round again.

Budget two or three rounds. Each round in the first run was answered within the hour.

A round that finds nothing is where the loop stops. It is not a proof that nothing is left: in the first run,
after four rounds of final review, the skeptical referees still found more. Reviewers of one model family share
blind spots, and all of them read the Lean beside the paper, where it is easy to see what one expects. Most
mathematicians have one provider, so the defences here are built for one: reviewers with fresh contexts and
opposite briefs (faithful-or-not first, then referees told to assume a mismatch), the strongest model the plan
offers for every review, the tests of each definition, a translation of the main statements made without sight
of the paper, and a last check that the mathematician makes personally.

## Skeptical referees

A reviewer told "check this is faithful" tends to confirm. A referee told "assume it is wrong and show me" finds
more. Run this once every claim is proved and the first final review has been acted on.

- Split the paper into slices of one section each, plus four cross-cutting slices: the foundational
  definitions on their own; the headline theorem alone, as deeply as possible; the places where the
  formalization says the paper is wrong; and coverage of the whole paper.
- One fresh-context referee per slice, in parallel, on the strongest model available, read-only (they must not
  build or edit: other agents are working in the checkout).
- Forbid them the earlier reviews, `NOTES.md`, the issues and the results pages. They form their own view from
  the TeX and the Lean alone.
- Give each this brief, followed by its slice:

> You are an independent, skeptical referee. This repository claims to contain a complete Lean 4 formalization of
> the paper. The proofs compile; that is not in question and you need not check proofs. Your only question: do
> the Lean definitions and statements say what the paper says? Start from the assumption that they do not, and
> try to demonstrate a mismatch. A formal statement is acceptable only if it is at least as strong as the paper's.
> For every statement you judge, unfold every non-Mathlib definition it mentions, down to Mathlib, and read it.
> Hunt for: extra hypotheses; weaker conclusions; quantifier order; constants allowed to depend on more than the
> paper allows; narrower ranges of indices, exponents (including ∞), dimension or the underlying space;
> definitions with junk values that make a statement vacuous or trivially true; structures or hypotheses that
> may be uninhabited for objects the paper covers; existentials satisfied by a trivial witness; an object named
> like the paper's but different; smoothness classes; "metric" versus extended metric; which topology and which
> norm; pointwise versus almost-everywhere meaning. For each headline result, also drop each main hypothesis in
> turn: if the conclusion would still follow, the Lean conclusion is probably weaker than the paper's. Do not be
> guided by the names and docstrings the formalizer chose; read what the definitions say. For each suspected mismatch give a concrete mathematical
> example or argument, and say whether (i) the Lean is weaker than a true statement of the paper, (ii) the paper's
> sentence is false or imprecise as printed and the Lean is the right repair, or (iii) the difference is harmless
> (say why). If you cannot decide, say UNSURE and what would decide it. Output: "Findings worth acting on", most
> serious first, with exact TeX lines and Lean file:line; then a table, one row per paper item: MATCH / STRONGER /
> WEAKER / DIFFERENT / MISSING / UNSURE and the reason; then what you did not check.

- Keep their reports, unedited, under `sources/<id>/second-opinion/`, with the brief that was used.
- **An extra, when it is offered: a different model family**, which misses different things. If, and only if,
  the mathematician has another provider's coding agent installed on this machine AND has told you it may be
  used for this work, run the same slices through it, read-only. Never do this on your own initiative, and never
  suggest it as something they ought to buy: it sends their unpublished work to another company
  (`docs/0-privacy.md`), and the procedure is complete without it.
- A referee's judgement is a second opinion, not a verdict. In the first run one outside model produced fifteen
  findings, most of which led to a new claim or a correction; another marked nearly everything "stronger than the paper" and
  found nothing. Every finding is checked before it is acted on.

## Adjudicating findings

File the findings as one issue of kind "statement review" (while it is open, `tools/check.py --status` does not
report the work as finished).
Give each finding to one agent with the three outcomes spelled out, and record the outcome in the issue under
"Decisions":

- **(a) Real gap.** State the missing or stronger statement, have it reviewed, freeze it, prove it.
- **(b) The paper is imprecise or wrong.** Record a correction (`docs/3-statements.md`, "When the paper is
  wrong"), with a Lean statement of the counterexample where feasible.
- **(c) The finding is wrong.** Say why in a sentence or two, with file and line.

Most (a) outcomes are recombinations of lemmas the proofs already contain. Sort the findings into
"recombination" and "construction" first; the lead can close the recombinations alone. A reviewer's "no claim
needed" is a recommendation; when in doubt, prove it.

The kinds of thing referees find, as a guide to what to expect, in the formalization far more often than in
the paper: a structure that is empty for some legitimate presentations of the object; a notion that is weaker
than the one its name promises; a constant allowed to depend on more than the paper's sentence allows; a corner
of a parameter range left out; hypotheses stronger than the paper's with no bridge theorem; assertions in the
introduction and in remarks with no Lean counterpart; and a refutation that leans on a junk value.

## The main statements, translated back

The mathematician does not read Lean, and every reviewer so far has read the Lean beside the paper. So, once
the headline theorem exists as one statement and the reviews have been acted on, produce the one page that lets
the author check the statements personally:

- Prepare one self-contained piece of Lean text: the headline theorem, each main result, and every definition
  of this project they mention, down to Mathlib's notions, together with the `variable`, `open` and instance
  declarations in force where each is stated. Remove every docstring and comment. Replace each name this
  project chose (definitions, structures, fields, theorems) by a neutral one (`Def1`, `Structure2`, `field3`,
  `Thm4`), consistently, and keep the table of replacements to yourself: a name like `IsComplete` tells the
  translator what to expect.
- Give that text, pasted into the brief, to a fresh-context agent on the strongest model. It gets nothing else
  and is told to open nothing: not the repository, not the paper, not `NOTES.md`, the reviews or the results
  pages, not the git history. If your tool can start an agent without file access, do that.
- Its brief:

> Translate each of these Lean definitions and statements into plain mathematics, as a careful textbook would
> state it. You have not seen the paper they formalize and must not guess what was intended: say what is
> written. State exactly what is assumed and what is concluded, including every hypothesis carried by a
> structure or a typeclass, every quantifier in its order, and every convention that changes the meaning (values
> given to undefined expressions, almost-everywhere versus everywhere, infinite values). Where a definition is
> unusual, or a hypothesis looks stronger or weaker than one would expect, say so. The names are placeholders:
> take nothing from them. Work only from the text below; do not open any file.

- Put its output in `MAIN-STATEMENTS.md`, unedited apart from formatting and from putting the real names back,
  each item followed by the paper's own sentence, quoted with its TeX line. Do not reconcile the two. Where they differ, that is a finding: adjudicate
  it like any other, and let the page show both until it is settled.
- If a definition or a headline statement changes afterwards, the translation of it is made again, by an agent
  that has not seen the previous one.

## The pages the mathematician reads

When the paper is done the repository is handed to a mathematician who does not read Lean. Before the work is
finished, write these at the top level, in plain mathematical language (math in `$…$`; GitHub renders it), and
from then on keep them true in the same commit as any change they describe:

| Page | Content |
|---|---|
| `README.md` | A cover page for this paper (move the template's README to `docs/TEMPLATE-README.md`): what was proved; what "proved" means here and what it does not mean (Lean's kernel checked every proof; that the Lean statements say what the paper says was judged by reviewing agents, not by Lean and not by a person); that agents wrote the formalization, and which models; a "start here" table pointing at the pages below, `MAIN-STATEMENTS.md` first; the layout |
| `MAIN-STATEMENTS.md` | The main definitions and theorems as the Lean states them, translated back into plain mathematics by an agent that had not seen the paper, each beside the paper's own sentence (above). It opens by telling the author that comparing the two is the one check that is theirs to make |
| `CORRECTIONS.md` | Everything found in the paper, most important first: the printed sentence quoted with TeX line, what is wrong, the counterexample, how it should read, the Lean names of both versions. Say exactly which reading is refuted. Then misprints and small points. It opens by saying that these are findings by agents for the author to check, not verdicts |
| `DIFFERENT-PROOFS.md` | A table: each result proved by a different route from the paper's, what the paper does, what was done instead, and whether a second proof along the paper's lines exists |
| `HOW-TO-READ.md` | How to read the definitions and the headline theorem without knowing Lean: a table from the paper's notation to the Lean names and files; the headline theorem as ONE Lean statement, explained clause by clause; the reading decisions that matter |
| `HOW-TO-VERIFY.md` | The exact commands to check everything on their own computer, tested from a fresh clone, with the timings you measured; how to see the axioms a theorem depends on; how to replay the compiled files through Lean's kernel (the gate does this, file by file, with `tools/Replay.lean`) |
| `RESOURCES.md` | Every paper, library, tool and model the work drew on, with links and licences; which cited results were proved here and from what statement; what was consulted but not used. Say plainly what was NOT used |
| `HOW-IT-WAS-MADE.md` | The process in a page, where the record is (`git log`, `NOTES.md`, `issues/`, the reviews), and how to continue the work or start another paper |

Rules for these pages:

- They are checked like everything else. The final confirmation reviewer reads `CORRECTIONS.md` and
  `HOW-TO-READ.md` against the TeX and the Lean.
- Numbers come from the tools (`tools/progress.py`, a line count, measured timings), not from memory.
- `HOW-TO-VERIFY.md` is true only if you did it: clone this repository into a new folder (`git clone` of the
  project folder itself works; no remote is needed), fetch the Mathlib cache, `lake build`, run the gate there.
- Cite a correction by its convention-free Lean statement. If "the printed statement is false" is proved through a
  junk value (an integral of a non-integrable function being 0), also prove and cite the form that says the
  quantity is infinite.
- No absolute paths of this machine, no usernames, hostnames, e-mail addresses or anything about the
  mathematician's computer or accounts, here or anywhere else in the repository (reports from sub-agents
  included; ask them for repository-relative paths). Do not commit `__pycache__` or other build products: compiled
  files embed local paths.
- Commit `PROGRESS.md` once the paper is done (remove it from `.gitignore`), so the counts travel with the
  repository.

## Done

A paper is done when all of these hold. `python3 tools/check.py --status` checks the ones a program can check
and lists what it still finds missing; the rest are yours to check:

- every row of `RESULTS.md` done (each claim it names `PROVED` or `DEFINED`), and every claim in `claims.txt`
  named by a row; no `sorry` or `admit` in the text of `Library/` or `Papers/`, and no compiled declaration,
  vendored code included, that rests on `sorry`; nothing in the queue; the template's example
  (`Papers/Example/`, `sources/example/`) deleted;
- every frozen statement has its row in `REVIEW.md`, and the paper's `Sanity.lean` shows that the hypotheses of
  the results can be satisfied and tests each definition on a standard example and on a near-miss
  (`docs/3-statements.md`);
- a final review, a coverage pass and a skeptical-referee round have each been run, every finding has a recorded
  decision, and the last confirmation round found no statement that says less than the paper under its own name;
- `MAIN-STATEMENTS.md` was written from the Lean alone and every difference from the paper's sentences that it
  showed has been settled;
- no issue about a statement, a definition or the paper is open;
- the pages above exist and are current;
- a fresh clone builds and passes the gate;
- what was deliberately left unproved (optional strengthenings, sentences that are citations of other work) is
  listed, with the reason, in `NOTES.md` and on the cover page.
