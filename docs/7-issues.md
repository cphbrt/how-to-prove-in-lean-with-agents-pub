# 7. When something is wrong: issues, and how the system fixes itself

An agent that cannot proceed and says exactly why has done its job; what is never acceptable is to hide a
problem (`AGENTS.md`, rule 7). The mathematician is not watching, so the system looks after itself: every agent
has a place to report trouble, and the lead reads those reports after every wave of work, fixes the cause, and
sends new agents out on a better footing.

## Every agent: file an issue instead of pushing through

Write a file `issues/open/<YYYYMMDD-HHMM>-<short-slug>.md` (sub-agents: hand the same text back to the lead,
which files it) whenever:

- **The environment is broken**: a command fails, the build is stuck or very slow, a tool gives confusing
  output, a file you need is missing, you are not permitted to run something you need.
- **The instructions are unclear or wrong**: these docs contradict each other, or following them led somewhere
  bad.
- **You are stuck on the mathematics** after honest attempts and a split did not help. (Not before trying:
  "this looks too hard" is not an issue. Try first; `docs/4-proving.md`, "Hard-looking items".)
- **You think a statement is false, vacuous or not what the paper says**: a frozen claim, a background lemma,
  or a definition.
- **You think the paper itself has an error or a gap.**
- **Something else is making the work slower or worse than it should be.**

Use this form, and be concrete enough that an agent with no memory of your session can act on it:

```markdown
# <one line: what is wrong>
- Kind: environment | instructions | stuck | statement suspected false | statement not faithful | definition wrong | statement review | paper error | other
- Where: <file, Lean name, paper result, or command>
- Found by: <lead | sub-agent on <target>>, <date and time>

## What happened
<the exact command and its output, or the exact step of the argument that fails>

## Evidence
<for a suspected false statement: the counterexample or the numerical test, with numbers; for a stuck proof:
what was tried and where each attempt stops>

## Suggested fix
<what you would change, if you have an idea>
```

Then carry on with other work. Filing an issue is not giving up on the project; it is how the project learns.

## The lead: read the issues after every wave and fix the causes

At the start of every session and after each batch of sub-agents returns, read everything in `issues/open/`. For each issue decide and act:

| Kind | What the lead does |
|---|---|
| Environment | Fix it now (repair the build, clear a stuck process, correct a path, split a file that is too slow). It is blocking others. |
| Instructions | Fix the cause so the next agent does not hit it: add a rule to `docs/LESSONS.md` (below). |
| Stuck | Split the target differently, supply the missing layer, give it to a fresh agent with the notes, or park it. |
| Statement suspected false | Give an agent the job of settling it: prove the negation with an explicit counterexample, or find the flaw in the suspicion. Then follow "When the paper is wrong" in `docs/3-statements.md` if it is a claim, or simply correct it if it is a background lemma. |
| Statement not faithful | Send it back through the review (`docs/3-statements.md`); correct it and have it reviewed again. |
| Definition wrong | Correct the definition, then send every statement over it through its tests and the review again and freeze each again with `--refreeze` (`docs/3-statements.md`). The gate shows them `CHANGED` until that is done. |
| Statement review | The findings of a review or referee round, filed as one issue (`docs/9-finishing.md`). Adjudicate each finding and record the decision in the issue; it stays open, and the paper is not done, until every finding has one. |
| Paper error | Settle it in Lean as above; record it under "Corrections" in `NOTES.md` and in `RESULTS.md`. |
| `UNCHECKED` from the gate | A compiled file failed the kernel replay, so something in it was accepted without the kernel's check. Find what added that declaration (a metaprogram, an option, generated code), remove it, and prove the statement honestly. Nothing in the project counts as proved until the replay passes. One case is different: if the line says the replay "did not finish: the system stopped it", the computer ran out of memory and nothing is known about the file either way. Free memory (stop other builds, work one item at a time: `docs/6-pacing.md`, "Memory") and run the gate again. |
| `PACKAGE`, `UNSCANNED`, `AXIOM` or `UNSAFE` from the gate | The project depends on a package other than Mathlib, compiles code from outside `Library/`, `Papers/` and `vendor/`, declares an axiom (or, on the progress page and in the final check, rests on another library's non-standard one), or has a declaration that is `unsafe`, `partial` or implemented outside Lean. Remove it: outside code is copied into `vendor/` after review (`docs/5-foundations.md`), an axiom is replaced by a proof or by a stub with `sorry`, and a `partial` or `unsafe` definition is rewritten as an ordinary one. Nothing counts as proved while one of these is reported. |

When an issue is dealt with, add a `## Resolution` section saying what was done and move the file to
`issues/closed/`. Several issues with one cause get one fix. An issue you cannot fix stays open with a note on
what was tried; it is not deleted.

After fixing a cause, re-issue the work it was blocking: the targets that agents gave up on go back to agents,
with the fix described in their brief.

## Lessons: making the next agents better

`docs/LESSONS.md` is this project's own rule book, written by the lead as it learns: a pitfall of this paper's
mathematics, a Lean idiom that keeps failing here, a definition that must be used a certain way, a faster way to
build. One short rule per lesson, with the issue it came from. Every agent reads it at the start, and every
sub-agent brief points to it. Keep it short: delete rules that no longer apply.

## The gate's own files

The lead may repair a tool in `tools/` when it is broken, and only then: it crashes, or it refuses something
for a reason that is plainly a defect of the program (it cannot parse a file Lean accepts, it fails on this
operating system). A refusal you disagree with is not a defect. One limit is absolute: nothing may loosen what
the gate accepts. Never edit `tools/check.py` so that something counts as proved, reviewed, translated or
finished which did not before; never edit `tools/Text.lean` to change what a translator is shown.

Every repair is recorded in an issue that quotes the failure and the change, and is followed by the gate's
tests (`python3 tools/test_check.py`, about ten minutes), all of which must pass. The repair does not stay
private: `--status` and the progress page compare `tools/` and `lean-toolchain` with the template the folder
was copied from and name every file that differs, on the line beginning `NOTE`, for the mathematician and for
anyone who checks the work later. The cover page and `HOW-TO-VERIFY.md` then say what was changed and why, and
the final fresh-clone check is also run with the template's own tools (`docs/9-finishing.md`). So keep a repair
as small as the defect.
