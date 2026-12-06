# 9. Finishing: reviews, second opinions, and the pages the mathematician reads

"Every claim `PROVED`" is the middle of the work, not the end. In the first full run of this method the gate
showed every claim proved well before the end; by the time the paper was done there were about five times as
many claims. Everything in between came from reviewers finding that a Lean statement said less than the paper's
sentence, and from stating and proving the difference. Most of those additions took minutes, because the
proofs had already built the lemmas they needed. Plan for this phase; do not treat it as an afterthought.

## The finishing loop

**Say that it starts.** When the last result is proved, tell the mathematician in three sentences: that every
result is proved; that the reviews which now begin check whether the Lean statements say what the paper says,
and that in earlier runs they took as long again as everything before them (on a paper of a few pages, most of
the total); and that they can shorten them in words ("one review round is enough", "stop before the review
rounds"). Do not wait for an answer.

One round:

1. **Final review** by a fresh-context reviewer on the strongest model (`docs/3-statements.md`, "Independent
   review"), over the headline theorems and every definition under them, then over everything else. Ask it for
   the **exact Lean text** of every change it wants. Its report goes in `sources/<id>/FINAL-REVIEW.md` (later
   rounds: `FINAL-REVIEW-2.md`, …) and its findings into an issue (below). `REVIEW.md` is the file the gate reads
   before it freezes anything: the verdict on every new or changed statement goes there as a row, for claims
   only (a finding about a definition is settled through the claims that rest on it).
2. **Sentence-by-sentence coverage pass.** A reviewer walks the TeX from the first line of the introduction to
   the last line before the bibliography and lists every assertion the authors make in their own voice: numbered
   results, but also the sentence after a theorem ("this also implies …"), the last line of a lemma ("the
   analogous estimates hold for …"), remarks, examples, claims in the introduction, and "well-defined" asides.
   Each is matched to a claim, marked `cited background:` (say from where), or reported as missing. Its report
   goes in `sources/<id>/COVERAGE.md` (later rounds: `COVERAGE-2.md`, …).
3. **Skeptical referees** (next section). In the first round only, unless a main definition has changed since
   they ran or the mathematician asks for them again.
4. **Adjudicate every finding** (below), prove what is owed, and have ONE reviewer pass judge every new or
   changed statement before freezing it.
5. **Second proofs along the paper's lines** for results proved by another route (`docs/4-proving.md`): write
   the ones whose ingredients now exist, and list the rest in `DIFFERENT-PROOFS.md`.
6. **The main statements, translated back** (below): again, if the gate says the statements have changed, with
   the headline theorem as one statement among them.
7. **The pages the mathematician reads** (below): written in the first round, kept true after it.
8. **Confirmation round.** A fresh reviewer re-checks this round's findings and how each was decided, findings
   judged wrong included, and re-reads the headline statements. The first time it also reads every page
   written for the author, each against the TeX, the Lean and the record it reports on; later it reads the
   pages that have changed since (name them). Ask it for two separate lists. **Statements**: a Lean statement
   or definition that says less than the paper or something else, an assertion of the paper that no claim
   states, a correction to the paper that is itself wrong. **Pages**: a slip in a page or a record (a wrong
   count, name or time, a sentence that says more than was done). Tell it that a matter of taste belongs on
   neither list. Its report goes in `sources/<id>/CONFIRMATION.md` (later rounds: `CONFIRMATION-2.md`, …); the
   gate does not report the work as finished without one.

**What the confirmation round decides.**

- **Its list of statements is empty: the loop is over.** Put the slips of its second list right, check each
  correction yourself against what it reports on (a count against the tool that prints it, a time against the
  commit), and go to "Closing" below. A slip in a page never starts a new round, and the corrected pages are
  not sent to another reviewer.
- **It lists a statement: act on it (step 4), then go round again.** A later round is steps 1, 2, 4, 6 and 8;
  the pages are brought up to date in the same commit as the change they describe.

**Three rounds at most, unless the mathematician says otherwise.** Each round costs about as much as a wave of
proving. If the third confirmation round still lists a statement, act on it, then stop the loop and say so
plainly on the cover page and in the handoff: what the last round found, what was done about it, and that no
round has yet come back without a finding about a statement. `--status` does not count rounds; keeping to this
is yours. The mathematician can ask for more ("another review round") or for fewer ("one review round is
enough"); write what they said under the pace line (`docs/6-pacing.md`).

**The pace governs this phase too.** Under "go slower", run the referees and reviewers one after another, and
use four referee slices (the foundational definitions, the headline theorem, the corrections, coverage) in
place of one per section. Under the default pace, two or three at a time.

**Say where you are.** Keep the line `Now:` of the handoff current through this phase (`docs/6-pacing.md`):
`Now: review round 2 of at most 3, coverage pass running`. The progress page prints it, and it is the only way
the mathematician can tell an hour of reviews from a session that has stopped.

**Every report is a file its author wrote.** A reviewer, referee or translator writes its answer into the file
you name in its brief, and you copy that file to its place with a command (`cp`). An answer that reaches you
only as a message would have to be typed out again by you, thousands of words in which a word can change
unnoticed; if your tool gives you no other way, say so at the top of the saved file ("typed out by the lead
from the reviewer's message"; in the translator's `OUTPUT.md`, whose first line is the `Text version` line, in
the line under that one).

A confirmation round with no finding about a statement is where the loop stops. It is not a proof that nothing
is left: in the first run, after four rounds of final review, the skeptical referees still found more.
Reviewers of one model family share blind spots, and all of them read the Lean beside the paper. That is why
the reviews have opposite briefs (faithful-or-not first, then referees told to assume a mismatch), the main
statements are translated back without sight of the paper, and the last check is one the mathematician makes
personally.

## Skeptical referees

A reviewer told "check this is faithful" tends to confirm. A referee told "assume it is wrong and show me" finds
more. Run this once, in the first round, at step 3: every claim is proved, the first final review and the
coverage pass are on file, and their findings are not yet acted on (that is step 4, which takes the referees'
findings with them).

- Split the paper into slices of one section each, plus four cross-cutting slices: the foundational
  definitions on their own; the headline theorem alone, as deeply as possible; the places where the
  formalization says the paper is wrong; and coverage of the whole paper. For a paper of under about ten
  pages the four cross-cutting slices are enough.
- One fresh-context referee per slice, on the strongest model available, read-only (they must not build, and
  must not edit anything but the file their report goes in: other agents are working in the checkout). As many at a time as the pace allows (above): one under
  "go slower", two or three otherwise.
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

- Keep their reports, unedited, under `sources/<id>/second-opinion/`, each with the brief that was used
  beside it in a file whose name ends in `-brief.md` (`section-2.md`, `section-2-brief.md`): the progress page
  counts the files there as referee reports and leaves out those named so. A brief stands alone: write it out
  whole each time, not as "the same as before, except".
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

The Lean must be at least as strong as the paper everywhere: a documented "reading" that is weaker than the
paper's words is not a resolution.

Most (a) outcomes are recombinations of lemmas the proofs already contain. Sort the findings into
"recombination" and "construction" first; the lead can write and prove the recombinations alone, and they go
into the next review pass like any other new statement. A reviewer's "no claim needed" is a recommendation;
when in doubt, prove it.

## The main statements, translated back

The mathematician does not read Lean, and every reviewer so far has read the Lean beside the paper. So the
author gets one page that lets them check the statements personally: the main statements, translated from Lean
back into plain mathematics by an agent that has not seen the paper, beside the paper's own sentences. Their
whole judgement of the work rests on that page, so the gate ties it to what was actually proved
(`tools/check.py`, "THE MAIN STATEMENTS"), and you do not prepare the text for the translator by hand.

**When.** Twice. First as soon as the paper's statements are frozen, before the long proving phase
(`docs/2-workflow.md`, Stage 3): a wrong main definition found then costs an hour, found at the end it costs
the whole run. Then again at the end, for the statements as they finally stand. Any change to a main statement
or to a definition under it in between makes the gate ask for it again.

1. **Name the main statements** in `sources/<id>/main.txt`, one Lean name per line as in `claims.txt`: the
   headline theorem (as one statement, once it exists), each main result, and each main definition that is a
   claim. These are the ones the author will compare with the paper: choose what the abstract and the
   introduction announce, not the easy ones. A paper with five numbered results lists them all. The page
   itself tells the author how many of the paper's statements are on it and names the ones that are not, so a
   thin list is seen by the person it matters to.
2. **Have the gate write the text**: `python3 tools/check.py <id> --translate`. It writes three files into
   `sources/<id>/back-translation/`, each headed by the same `Text version`:
   - `TEXT.md`, for the translator: the main statements and every definition of this project under them, down
     to Mathlib, printed by Lean from the compiled project. Nothing depends on the source file's `variable`
     and `open` lines or on this project's notation; coercions are written out; an instance argument that is
     not the one a reader would assume is written out (two metrics on one space do not print alike); a proof
     inside a term is shown with the statement it proves; every name this project chose is replaced by a
     placeholder (`Def3`, `Structure5.field2`, `Thm9`), and docstrings and comments are absent. A name like
     `IsComplete` tells a translator what to expect, and what it expects is what it will find. A legend at the
     top says how to read what Lean does not print.
   - `LEAN.md`, the same text under the real names, and `NAMES.md`, the table of placeholders. These are for
     you and for the page, never for the translator.

   Never edit these files; `--status` writes them again and compares. If the command is refused, it says which
   statement is not yet reviewed and frozen.
3. **Give `TEXT.md` to a fresh-context translator** on the strongest model, as a file: copy it into a new,
   otherwise empty folder under `scratch/` (`mkdir scratch/translator-1 && cp
   sources/<id>/back-translation/TEXT.md scratch/translator-1/`; a new folder each time, so that no earlier
   answer lies beside it), and tell the translator to read that file whole, legend included. It gets nothing
   else of this project and is told to open nothing of it: not the repository's own
   files, not the paper, not `NOTES.md`, the reviews, the results pages or the git history. It may read
   Mathlib's source under `.lake/packages/mathlib/` to look up what a Mathlib name means exactly, and nothing
   else: guessing at a Mathlib definition (which smoothness class `ContDiff ℝ ⊤` is, what a junk value is) is
   the mistake this allows it to avoid. If your tool can start an agent whose file access is limited to those
   two folders (`scratch/translator-1/` and `.lake/packages/mathlib/`), do that. Its brief, with the two file
   names filled in:

> Read the file `scratch/translator-1/TEXT.md` whole.
> Translate each of the Lean declarations in it into plain mathematics, as a careful textbook would state it. You
> have not seen the paper they formalize and must not guess what was intended: say what is written. State
> exactly what is assumed and what is concluded, including every hypothesis carried by a structure or a
> typeclass, every quantifier in its order, and every convention that changes the meaning (values given to
> undefined expressions, almost-everywhere versus everywhere, infinite values, natural-number subtraction and
> division). Where a definition is unusual, where a hypothesis looks stronger or weaker than one would expect,
> or where a statement looks trivially true or empty, say so. The names `Def1`, `Thm2`, `a1` and the like are
> placeholders: take nothing from them, and keep them in your answer as they are. Read the legend above the
> declarations first: it says what Lean does not print and how to read the text all the same. A line beginning
> `--` under a declaration is a note from the program that printed it. For the exact meaning of a Mathlib name
> you may read Mathlib's source under `.lake/packages/mathlib/`; open no other file. Answer with one section
> for each declaration, in the order given, every one of them, each under a heading line that is `## ` followed
> by its placeholder and nothing else (`## Def1`); use no other heading that begins with a placeholder. Write
> mathematics between `$` signs and use no HTML. A displayed formula is one line with an empty line above it
> and below it: the line begins with `$$` and ends with `$$` and holds no other `$` and no backtick
> (`$$ a = b $$`; a long formula stays on its one line). In formulas use only the usual commands of LaTeX
> mathematics: define no commands (`\newcommand`, `\def`), set no colours, space nothing by a length
> (`\hspace`, `\kern`), and put no bracket after the `\\` that ends a row (`\\[2pt]`). Put a space after
> every `<`, in formulas and in code too (`$a < b$`, never `$a<b$`): the program that takes your answer
> refuses a `<` with a letter straight after it, because it could be the start of HTML. If you quote Lean, use
> a block that begins and ends with a line of three backticks at the very start of the line. Write your answer
> into the file `scratch/translator-1/OUTPUT.md`, the sections and nothing else, and reply only that it is
> written.

4. **Save the answer as it came**, by a command, under the first line of the text it answers
   (`Text version: …`):

   ```bash
   { head -n 1 scratch/translator-1/TEXT.md; echo; cat scratch/translator-1/OUTPUT.md; } > sources/<id>/back-translation/OUTPUT.md
   ```

   Do not correct it, shorten it or put names back in it, and do not type it out again. The
   gate looks for the section of every declaration; if one is missing, the headings have another form, or the
   answer holds something that could hide part of the page (a `<` with a letter straight after it, a code
   block that is not closed, a code fence in a list or after spaces, a displayed formula that is not one line
   between two empty lines, a TeX command the gate does not know), ask the translator again for the whole answer in the form the gate names. Never write, complete or repair a section yourself. If the
   translator misread something, that is a finding about how readable the statement is: say so in `PAPER.md`
   (next step), under that statement, and have a second fresh translator answer the whole text if it matters.
5. **Quote the paper** in `sources/<id>/back-translation/PAPER.md`: for each main statement a heading line
   `## <its Lean name>`, and under it the paper's own sentence, word for word, with where it stands (the label
   and the TeX line). Quote the TeX as it is, as plain lines (the page marks them as a quotation), with these
   changes so that the formulas show and nothing is taken for HTML: a displayed formula on one line that
   begins and ends with `$$`, with an empty line above it and below it (in place of `\[ … \]` or an
   `equation` environment, however many lines it has in the paper), with no other `$` and no backtick in it;
   no `\label{…}`, no bracket after a `\\`, and the paper's own commands written out
   (`\mathbb{R}` where the paper has `\R`: the gate lets through the usual commands of LaTeX mathematics
   and nothing that defines a command, sets a colour or moves what it prints); and a space after every `<`
   (`$a < b$` where the TeX has `$a<b$`; TeX reads the two alike). A remark of yours may follow the quotation, marked as yours and
   kept to a sentence or two: the author is to read the translation, not your account of it. This file is the
   only text on the page that you write; the headings of its entries are the names `RESULTS.md` gives the
   results, so write those names as the paper has them ("Theorem 2.4"; for a sentence without a number, where
   it stands, not a paraphrase of it).
6. **Have the gate write the page**: `python3 tools/check.py --page`. `MAIN-STATEMENTS.md` then holds, for each
   main statement, whether it is proved yet, the quotation from `PAPER.md`, the translator's section word for
   word, which declarations it rests on, and the Lean text folded under it; then every declaration they rest
   on, the same way. It keeps the placeholders: the author judges whether `Def3` is their object by what its
   definition says, as the translator had to, and is not helped by a name (the real name is folded away with
   the Lean text). It says how many of the paper's statements are on it and names the others, names what was
   left out if the paper was narrowed (`out of scope:`), and names every item of the paper that `RESULTS.md`
   records as `no claim:` or `cited background:`, so that the author sees what was not put into Lean at all.
   Because both files go on the page as they are, the gate refuses in `OUTPUT.md` and `PAPER.md` whatever
   could keep a reader from seeing part of the page. HTML would (a comment or a `<details>` hides what
   follows), and since programs that show Markdown do not agree on where HTML begins, the gate does not try to
   tell: it refuses every `<` that has a letter, `/`, `!` or `?` straight after it, in formulas and code as
   well. It also refuses a code block left open, a code fence that is not at the very start of its line, a
   displayed formula in any form but the one above (one line, alone between two empty lines: the one form
   that the programs tried, among them VS Code's preview and the GitHub website, all take for the same
   formula), a line of the form `[name]: …` (shown by no program: it is taken for the target of a link), and
   characters that do not print. Whatever else goes on the page is held to plain forms where it is read: the
   names of the results in `RESULTS.md` (plain words, no `$`, no backslash), the names of the claims and of
   every declaration under a main statement (no backtick, no character that does not print), the name of the
   paper's folder (letters, digits, `.`, `_`, `-`), and the text Lean printed (no character that does not
   print, and no name with a line break in it, of a declaration or of a variable: Lean takes one between
   `«` and `»`, and the gate refuses it). Never edit the page: the gate
   compares it with what it would write, and `tools/progress.py` rewrites it whenever the paper's list of
   results changes. If a statement changes, the page says, until the new translation is on file, that there is
   nothing to read at present, so the author is never shown a translation of statements that are no longer the
   ones being proved.

   Do not reconcile the translation with the paper. Where they differ, that is a finding: adjudicate it like
   any other.
7. **Tell the mathematician when the gate says to.** `--page` ends by saying whether this is the first page,
   a page whose statements have changed, or the same statements as before. The first time, tell them in two
   sentences: that `MAIN-STATEMENTS.md` now holds their main statements as the Lean has them, that reading it
   against the paper now is the cheapest moment to catch a wrong statement, and that the work goes on
   meanwhile; and that the page is to be opened in a program that typesets its formulas correctly (the
   Markdown preview of VS Code does; the GitHub website drops braces and row breaks from formulas), which the
   two lines of formulas at the top of the page let them check. When the statements on it have changed, tell them in one sentence that the page is new and which
   entries changed or were added: they may have read the old one. Do not wait for an answer. If they report a
   difference, it is a statement-review finding of the highest priority.

When a main statement or a definition under it changes, the text version changes with it, and the progress page
and `--status` say that the translation is no longer about the present statements. Run `--translate` again, give
the new `TEXT.md` to a translator that has not seen the previous answer, replace `OUTPUT.md`, and run `--page`.
Do this soon after a main statement was corrected; several changes made together share one new translation,
and a translation costs one short agent run. The second half of the text version is a hash of the text itself,
so an answer on file always answers exactly the text Lean prints now: if `--status` finds that the text would
come out differently (a renamed bound variable is enough), it asks for `--translate` and a new answer.

What the gate cannot check: that the translator saw only `TEXT.md`, and that `OUTPUT.md` is its answer
unchanged. Those two rest on you; a file copied by a command is how you keep the second.

What the text is made for: to show what an ordinary formalization hides without anyone meaning it to. It is no
defence against Lean written to print as something it is not. Do not state anything in an unusual way to make
its text plainer; if a statement had to be written unusually, say so in the handover.

## The pages the mathematician reads

When the paper is done the repository is handed to a mathematician who does not read Lean. In the first round,
before its confirmation round, write these at the top level, in plain mathematical language (math in `$…$`;
GitHub renders it), and from then on keep them true in the same commit as any change they describe. What is
not known yet (how the reviews ended, the timings of the fresh-copy check) is left out until "Closing" below:
left out, not written as a placeholder and not written in the past tense about something still to be done.

| Page | Content |
|---|---|
| `README.md` | A cover page for this paper (move the template's README to `docs/TEMPLATE-README.md`): what was proved; what "proved" means here and what it does not mean (Lean's kernel checked every proof; that the Lean statements say what the paper says was judged by reviewing agents, not by Lean and not by a person); that agents wrote the formalization, and which models; a "start here" table pointing at the pages below, `MAIN-STATEMENTS.md` first; the layout |
| `MAIN-STATEMENTS.md` | Written by the gate, not by you (`python3 tools/check.py --page`, above): the main definitions and theorems as the Lean states them, translated back into plain mathematics by an agent that had not seen the paper, each with the paper's own sentence and with the Lean folded under it. It opens by telling the author that comparing the two is the one check that is theirs to make |
| `CORRECTIONS.md` | Everything found in the paper, most important first: the printed sentence quoted with TeX line, what is wrong, the counterexample, how it should read, the Lean names of both versions. Say exactly which reading is refuted. Then misprints and small points. It opens by saying that these are findings by agents for the author to check, not verdicts |
| `DIFFERENT-PROOFS.md` | A table: each result proved by a different route from the paper's, what the paper does, what was done instead, and whether a second proof along the paper's lines exists |
| `HOW-TO-READ.md` | How to read the definitions and the headline theorem without knowing Lean: a table from the paper's notation to the Lean names and files; the headline theorem as ONE Lean statement, explained clause by clause; the reading decisions that matter |
| `HOW-TO-VERIFY.md` | The exact commands to check everything on their own computer, tested from a fresh clone, with the timings you measured; how to see the axioms a theorem depends on; how to replay the compiled files through Lean's kernel (the gate does this, file by file, with `tools/Replay.lean`). And the check for a reader who does not want to trust this folder's own copy of the gate: the public template and the commit this folder was copied from (`--status` prints it), and the commands that put that commit's `tools/` in place of the folder's and run `--status` with them |
| `RESOURCES.md` | Every paper, library, tool and model the work drew on, with links and licences; which cited results were proved here and from what statement; what was consulted but not used. Say plainly what was NOT used |
| `HOW-IT-WAS-MADE.md` | The process in a page, where the record is (`git log`, `NOTES.md`, `issues/`, the reviews), and how to continue the work or start another paper |

Rules for these pages:

- They are checked like everything else: the first confirmation reviewer reads every one of them, each
  against the TeX, the Lean and the record it reports on (step 8).
- Numbers come from the tools (`tools/progress.py`, a line count, measured timings), not from memory.
- `HOW-TO-VERIFY.md` is true only if you did it: clone this repository into a new folder under `scratch/`
  (`git clone . scratch/fresh` works; no remote is needed, and `scratch/` is not committed), fetch the Mathlib
  cache there, `lake build`, run `python3 tools/check.py --status` there. Then delete that folder, and only
  that folder. It holds a second copy of Mathlib's compiled files, about 8 GB, for as long as it exists: look
  at the free space first (`df -h .`), and if there is not that much, do not start it; say on the cover page
  and in the handoff that this one check is still to be done and how much room it needs.
- If `--status` prints `NOTE: the gate's own files differ from the template`, the cover page and
  `HOW-TO-VERIFY.md` say which files were changed and why (`docs/7-issues.md`, "The gate's own files"), and
  the fresh-clone check is run a second time with the template's own `tools/` and `lean-toolchain` restored
  from the commit named there (`git checkout <commit> -- tools lean-toolchain` in the fresh clone). If the
  template's gate does not say finished, the paper is not finished.
- Cite a correction by its convention-free Lean statement. If "the printed statement is false" is proved through a
  junk value (an integral of a non-integrable function being 0), also prove and cite the form that says the
  quantity is infinite.
- Nothing about this machine goes into these pages or anywhere else in the repository (`AGENTS.md`, rule 12):
  ask sub-agents for repository-relative paths in their reports. Do not commit `__pycache__` or other build
  products: compiled files embed local paths.
- Commit `PROGRESS.md` once the paper is done (remove it from `.gitignore`), so the counts travel with the
  repository.

## Closing

When the last confirmation round has listed no statement (or the round limit is reached), in this order:

1. Put right what it listed about the pages, and write on the cover page how the reviews ended: the rounds
   that were run, what the last one found, what was done about it.
2. `python3 tools/check.py --status` until it lists nothing. Commit.
3. The fresh-copy check of `HOW-TO-VERIFY.md` (above), on that commit. Then write its timings into
   `HOW-TO-VERIFY.md`, with the sentence that they were measured on a fresh copy of the commit before the one
   that added them, and commit. That last commit changes one page and nothing Lean reads; the check is not
   run again for it.
4. Go through the list under "Done". Then tell the mathematician (`docs/0-start.md`, C).

## Done

A paper is done when all of these hold. `python3 tools/check.py --status` checks the ones a program can check
and lists what it still finds missing. When it says "Finished", that part is done and no more: the rest are
yours to check, and the work is finished when you have:

- every row of `RESULTS.md` done (each claim it names `PROVED` or `DEFINED`), and every claim in `claims.txt`
  named by a row; no `sorry` or `admit` in the text of `Library/` or `Papers/`, and no compiled declaration,
  vendored code included, that rests on `sorry`; nothing in the queue; the template's example
  (`Papers/Example/`, `sources/example/`) deleted;
- every frozen statement has its row in `REVIEW.md`, and the paper's `Sanity.lean` shows that the hypotheses of
  the results can be satisfied and tests each definition on a standard example and on a near-miss
  (`docs/3-statements.md`);
- a final review, a coverage pass, a skeptical-referee round and a confirmation round have each been run and
  their reports are on file, every finding has a recorded decision, and the last confirmation round listed no
  finding about a statement (or the round limit was reached, and the cover page says what the last round
  found);
- `MAIN-STATEMENTS.md` is the page the gate writes from the translator's answer to the text the gate wrote, for
  the statements as they are now, and every difference from the paper's sentences that it showed has been
  settled;
- if results were left out at the mathematician's request, `SCOPE.md` holds their words and the cover page and
  `MAIN-STATEMENTS.md` say what was left out;
- no issue about a statement, a definition or the paper is open;
- the pages above exist, are complete (nothing left to fill in) and are current;
- a fresh clone builds and passes the gate;
- what was deliberately left unproved (optional strengthenings, sentences that are citations of other work) is
  listed, with the reason, in `NOTES.md` and on the cover page.
