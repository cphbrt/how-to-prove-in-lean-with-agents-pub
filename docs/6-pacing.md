# 6. Models and pace

## Which model

The lead agent runs on whatever model the mathematician's session uses; sub-agents run on the model the lead
chooses for them. These are the models this method was developed on, as of December 2026 (model names change):

| Work | Claude Code | Codex | Antigravity |
|---|---|---|---|
| Everything by default: inventory, stating, proving, building theory | **Opus, effort high** | **GPT-6.2 Astra, reasoning effort high** | **Gemini 4 Neon, effort high** |
| Reviewing statements against the paper (`docs/3-statements.md`) | **Fable**, as a targeted sub-agent that does only this | a fresh-context sub-agent or session on the same model, effort high | a fresh-context sub-agent on the strongest tier offered |

The full run this method comes from was on Claude Code. One provider is the normal case and is enough.

**Recommended when the plan includes Fable:** a Fable lead with Opus sub-agents. Fable decides what the real
blockers are and takes the deepest item. Give Fable sub-agents only the pieces that need judgment (reviews,
interface design, the one deepest item); well-briefed Opus sub-agents do the volume at a fraction of the cost.
A Fable lead costs more of the weekly allowance per session than an Opus lead. Where the plan does not allow a Fable
lead, keep Fable for the statement reviews and the skeptical referees (`docs/9-finishing.md`), where being wrong
is costliest and the reading is short.

In Claude Code the model is set with `/model` (and the effort level alongside it); in Codex with `/model`, or
`-m <model>` and the reasoning-effort setting when starting it; in Antigravity with `/model` and `/effort`. You cannot change the model of your own session:
if it is not the recommended one, carry on with what you have and say so once in the handoff (`NOTES.md`), so
that the mathematician can change it if they look. If the recommended model is not offered on the plan, the
strongest one that is, at high effort, is the right choice.

## What it costs

A subscription gives a fixed allowance that refills on a schedule: a short window (a few hours) and a weekly
limit. Proving a paper takes many sessions' worth.

For scale: the first full run of this method (a hard research paper of a few dozen pages) used a little over
one week's allowance of Claude's Ultra plan, the largest individual plan, about two thirds of it after the first
"every claim proved". A wave of 40 Opus sub-agents and three Fable reviews cost about 8% of a week in 80
minutes; ten Fable sub-agents cost about 5% in 20 minutes.

Sub-agents multiply the rate of spending. They shorten the calendar time, not the total cost. Sub-agents on the
strongest model are by far the largest cost: prefer one strong lead with cheaper sub-agents, and use the cheaper
model for routine leaves (one-step lemmas, ports of vendored files). Where your tool offers a cheaper tier of
the same family and lets you choose a sub-agent's model, use it for those leaves on any provider; statement
reviews, referees and the translation back always get the strongest.

What you read costs too, and you read the gate's output after every item. Use the short forms for that:
`python3 tools/check.py <id> --brief` and `python3 tools/check.py --todo --brief` (`docs/2-workflow.md`). Run
the full forms at the start of a session and when something is wrong.

## The pace is the mathematician's to set

The allowance is theirs, and they may need it for other work. You cannot see how much of it is left, and you do
not try to find out: do not read the agent tool's own files for usage figures and do not send requests whose
only purpose is to learn them. The mathematician sees their usage in their own account and sets the pace in
words.

- **By default**: two or three sub-agents at a time on independent READY items (`docs/4-proving.md`), the lead
  working alongside them where the tool lets it (in some, the lead waits until its sub-agents return).
- **"Go faster"**: as many sub-agents as there are independent READY items, up to about ten at a time.
- **"Go slower"**, or "leave me more of my subscription": prove alone, take the items that unblock the most, and
  avoid long explorations. Statement reviews still go to a fresh reviewer.

Write the pace they asked for as the first line of the Handoff section of `sources/<id>/NOTES.md` (`Pace: …`),
so that later sessions keep to it. It holds until they change it. Under it keep one line `Now: …` that says in
a few plain words what is being done at this moment (`Now: proving Lemma 3.2 and Lemma 3.4, two sub-agents`;
`Now: review round 1 of at most 3, the referees are reading`), rewritten before each wave of work and each
review, with `python3 tools/progress.py` run after: the progress page prints it at its top, and without it
the mathematician cannot tell what their allowance is being spent on. Never ask them for usage figures. The pace
governs every phase: under "go slower" the reviewers, referees and translators of `docs/9-finishing.md` run one
at a time as well.

## Limits the mathematician can set

"Go slower" changes the rate; these change the total. Each is said in plain words, at the start or at any time,
and each is recorded where a later session will find it. Offer none of them unasked beyond the one sentence in
`docs/0-start.md`; follow all of them exactly.

- **A stopping time.** "Work for three hours", "stop at six", "one session tonight and no more". Work out the
  absolute local date and time now (`date`) and write it under the pace line: `Stop at: 2026-12-05 18:00`.
  Look at the clock before each wave of work and before any item you expect to take long, and start nothing
  that would run past it: a sub-agent gets, as its own time limit, the time that is left less ten minutes, and
  none is started in the last twenty minutes. This holds in every phase, the reviews and the set-up included.
  When the time is reached, stop as for "stop" (`docs/0-start.md`, B) and say what was done. The limit was for
  that sitting: when the mathematician next says "continue", tell them in one sentence that the stopping time
  has passed and that you are going on, remove the line, and carry on. (The progress page marks a time that
  has passed.)
- **A stopping point.** "Stop when the statements are frozen", "stop when everything is proved", "stop before
  the review rounds". Write `Stop at: statements frozen` (or the point named). At that point stop, with the
  progress page current, and say what the next phase would be and, if there is a rate to go by, roughly how
  long it takes (before anything is proved there is none: say so, and give the number of results to prove).
  The first of these is the cheapest way to see whether the formalization is right before paying for
  the proofs: it ends with the first `MAIN-STATEMENTS.md` (`docs/9-finishing.md`). A point that has been
  reached is not a standing order: when they say "continue" after it, remove the line and go on.
- **A part of the paper.** "Only Sections 1 to 3", "only Theorem 1.2 and what it needs". This narrows what
  "finished" means, so it is recorded twice: the mathematician's words, with the date, in
  `sources/<id>/SCOPE.md`; and each result left out as a row of `RESULTS.md` whose Notes begin `out of scope:`
  (`docs/2-workflow.md`, Stage 1). Inventory the whole paper all the same: the rows left out are listed, not
  forgotten, and the gate does not call a paper with a `SCOPE.md` finished unless such rows are there. Whatever an in-scope result needs is in scope, whether or not it was named. Everything that
  reports on the paper then says PARTIAL SCOPE and names what was left out. This marker is the mathematician's
  alone: never use it for a result that turned out to be hard, and never propose narrowing the paper to get
  finished.
- **Fewer or more review rounds.** `docs/9-finishing.md` stops the finishing loop after three rounds unless
  they say otherwise. Record what they said under the pace line (`Review rounds: 1`).

You still cannot see their allowance. What you can give them is on the progress page: what is being done now,
the hours this project has been at work each day and the results proved in them, and which review reports are
on file, which they can set beside their plan's usage page.

## Never lose work to a limit

A limit, a sleeping computer or a closed window can cut a session off without warning. So commit after every
closed item, keep the handoff current (`docs/2-workflow.md`), never leave the project not building for longer
than the item in hand takes, and give every sub-agent a small, self-contained target, so that being cut off
costs little.

## Where the estimate goes

The mathematician may not be there when a session ends. Put the forecast where they will look when they look:
under the pace line in the handoff, one current line beginning `Forecast:`, which the progress page prints at
its top. Rewrite it after every wave once a few results are proved. Make it from the page's own figures, not
from a feeling: results still unproved, results proved per hour at work so far, hence roughly how many more
hours at this pace; and say what the figure leaves out (the foundations still to be built, and the finishing
phase, which in the first run took about as long again as the proving). Before anything is proved, say that
there is no rate yet. An honest "between ten and thirty more hours at work, then the reviews" is worth more
than a number.

## Memory

Each Lean process that imports Mathlib maps several gigabytes of Mathlib's compiled files, which the operating
system shares between processes and can drop at will, and needs memory of its own on top: about half a
gigabyte to compile a small file, more for a long proof, and about 2 GB for `--translate`. A computer with
16 GB runs the default pace comfortably. What this computer has is measured, not assumed: `tools/setup.sh`
prints it, and under 12 GB it says to compile one file at a time. Then: no sub-agents compiling in parallel,
whatever the pace, and `lake build` itself held to one file at a time, since by default it compiles as many
files side by side as the computer has cores: write `LEAN_NUM_THREADS=1 lake build`, every time, and say so in
the handoff so the next session does the same. (The gate measures the memory too and does this for its own
builds and its kernel replay.) If builds are killed, or the gate reports that the kernel replay "did not
finish: the system stopped it", memory ran out: close other programs, work one item at a time, and run the
command again (`docs/7-issues.md`). It says nothing about the proofs.
