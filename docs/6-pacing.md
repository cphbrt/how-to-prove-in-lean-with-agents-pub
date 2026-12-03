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
blockers are and takes the deepest item, Opus does the volume. This costs more of the weekly allowance per
session than an Opus lead.

In Claude Code the model is set with `/model` (and the effort level alongside it); in Codex with `/model`, or
`-m <model>` and the reasoning-effort setting when starting it; in Antigravity with `/model` and `/effort`. You cannot change the model of your own session:
if it is not the recommended one, carry on with what you have and say so once in the handoff (`NOTES.md`), so
that the mathematician can change it if they look. If the recommended model is not offered on the plan, the
strongest one that is, at high effort, is the right choice.

Fable is the most capable and the most expensive Claude model. Where the plan does not allow a Fable lead, keep
it for the statement reviews and the skeptical referees (`docs/9-finishing.md`), where being wrong is costliest
and the reading is short. With a Fable lead, give Fable sub-agents only the pieces that need judgment (reviews,
interface design, the one deepest item); well-briefed Opus sub-agents do the rest at a fraction of the cost.

## What it costs

A subscription gives a fixed allowance that refills on a schedule: a short window (a few hours) and a weekly
limit. Proving a paper takes many sessions' worth.

For scale: the first full run of this method (a hard research paper of a few dozen pages) used a little over
one week's allowance of Claude's Ultra plan, the largest individual plan, about two thirds of it after the first
"every claim proved". A wave of 40 Opus sub-agents and three Fable reviews cost about 8% of a week in 80
minutes; ten Fable sub-agents cost about 5% in 20 minutes.

Sub-agents multiply the rate of spending. They shorten the calendar time, not the total cost. Sub-agents on the
strongest model are by far the largest cost: prefer one strong lead with cheaper sub-agents, and use the cheaper
model for routine leaves (one-step lemmas, ports of vendored files).

## The pace is the mathematician's to set

The allowance is theirs, and they may need it for other work. You cannot see how much of it is left, and you do
not try to find out: do not read the agent tool's own files for usage figures and do not send requests whose
only purpose is to learn them. The mathematician sees their usage in their own account and sets the pace in
words.

- **By default**: two or three sub-agents at a time on independent READY items (`docs/4-proving.md`), the lead
  working alongside them.
- **"Go faster"**: as many sub-agents as there are independent READY items, up to about ten at a time.
- **"Go slower"**, or "leave me more of my subscription": work alone, take the items that unblock the most, and
  avoid long explorations.

Write the pace they asked for as the first line of the Handoff section of `sources/<id>/NOTES.md` (`Pace: …`),
so that later sessions keep to it. It holds until they change it. Never ask them for usage figures.

## Never lose work to a limit

A limit, a sleeping computer or a closed window can cut a session off without warning. So:

- Commit after every closed item, never only at the end.
- Keep the Handoff section of `NOTES.md` true as you go, not just at the end: after each item, one line on what
  is in progress now.
- Never leave the project not building for longer than the item in hand takes.
- Give every sub-agent a small, self-contained target, so that being cut off costs little. If a sub-agent is
  cut off, its target is simply still in the queue.

## Where the estimate goes

The mathematician may not be there when a session ends. Put the forecast where they will look when they look:
under the pace line in the handoff, one current line saying how many more sessions the remaining queue needs at
the rate so far.
