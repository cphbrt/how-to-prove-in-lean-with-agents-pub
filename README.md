# Prove your papers in Lean with an agent

**For the mathematician.** You need one subscription, to Claude, ChatGPT or Google AI, and its coding agent
([Claude Code](https://claude.com/claude-code), [Codex](https://developers.openai.com/codex) or
[Antigravity](https://antigravity.google)) on a Mac or Linux computer. Open the agent and tell it, in your own
words:

> Use https://github.com/cphbrt/how-to-prove-in-lean-with-agents-pub to prove my paper https://arxiv.org/abs/XXXX.XXXXX

If your paper is not on arXiv, give the path of its PDF or TeX folder on your computer instead of the link.

The agent asks where you want the folder for this work (or say where in your first message), makes your own
copy there, installs Lean, and starts working, in that session. Leave the session open and
the computer awake: the work goes on for as long as the session runs, and a hard paper takes days of sessions.
Whenever a session has stopped (your plan's limit was reached, the computer slept, you closed the window), open
the agent in the folder it told you about and say "continue". Every finished piece is saved as it is finished,
and the state of the work is in the files, not in the conversation, so a new session takes up where the last
one stopped. You are not asked mathematical or technical questions. Ask "how is it
going?" whenever you like.

**For the agent.** If a user gave you this repository and a paper, read `docs/0-start.md` now and do what it
says. Do not ask the user to run anything.

## Before you start

- **What you are letting it do.** For hours at a time, without you watching, the agent runs commands and edits
  files on your computer: it installs Lean with Lean's own installer, downloads your paper and the papers it
  cites from arXiv, and writes and compiles Lean code. It is told to work only inside its own folder. That is an
  instruction it follows, not a barrier, unless your agent's own sandbox enforces it. If that is more than you
  want on this computer, use a separate user account or a spare machine.
- **Permissions.** Your agent asks before it runs commands unless you have told it not to. Setting up needs the
  network and puts Lean in `~/.elan`, so expect to approve that once. After that the work needs only its own
  folder and downloads of papers, and it only gets anywhere unattended if it may do those without asking each
  time: choose the setting in your agent that allows that and no more.
- **Cost.** Use a subscription with a fixed allowance. This work uses a great deal of it: a hard paper can take
  a week or more of the largest plan's allowance, and on a smaller plan you should say "go slower" at the start.
  If your agent is billed by use (an API key) instead, nothing limits what this can spend, so do not run it that
  way without a spending limit. Say "go faster" if you need your allowance for nothing else.
- **Where your paper goes.** It is sent to the company whose agent you use, as the agent reads it. Look at one
  setting in your account: whether your conversations may be used to train future models (Claude: Settings →
  Privacy; ChatGPT: Settings → Data controls; Google: your account's privacy settings for Gemini).

## What it does on your computer

You never need to type a command; to change anything below, say so to the agent in plain words.

- **One folder.** Your copy is one new folder, named after your paper, in the place you choose, and all the
  work happens there.
- **Lean.** It installs Lean's toolchain manager (`elan`, in `~/.elan`; the installer adds one line to your
  shell's start-up file) and downloads the Mathlib library into the folder: about 10 GB in all and about ten
  minutes, once.
- **Nothing in the background.** The work runs only inside the sessions you open. No program, timer, login item
  or service is left behind, and nothing starts by itself: when a session ends, everything stops.
- **Seeing what it is doing.** Open `progress.html` in the folder, or ask the agent.
- **Stopping.** Say "stop", or interrupt or close the session. To remove everything, delete the folder (and
  `~/.elan`, with that one line, if you do not want Lean).
- **No copy anywhere else.** Your copy stays on your computer. If you want a backup, say "back this up to a
  private GitHub repository".

## What to expect

An easy paper takes hours; a hard one takes days to weeks of sessions. About half of that comes after every
result is first proved: rounds of review find places where the Lean says less than your paper, and those are
stated and proved too. The method was developed on real research papers.

For scale: the first full run of this method took a hard research paper of a few dozen pages from an empty
folder to done in a few days, ending with about five times as many proved statements as the paper has numbered
results, and used a little over one week's allowance of Claude's Ultra plan. That run used an earlier version
of this template, in which a script started the sessions one after another; in this version you open them.

- **Kernel checking.** A result counts as proved only when Lean's kernel has checked its proof down to Lean's
  three standard axioms. The gate (`tools/check.py`) does not take the compiling session's word for that: it
  has the kernel check every compiled file of the project again in a separate process, scans the source for
  shortcuts, and stops counting a result if its statement, or any definition under it, changes after review.
  Lean itself and Mathlib are trusted as they are shipped. The gate catches mistakes and shortcuts
  (`tools/test_check.py` shows what it rejects); it is a program in the same folder as the agent, and is not a
  defence against an agent that set out to defeat it.
- **Faithfulness.** Before anything is proved, each Lean statement and definition is compared with what your
  paper means by a second agent that did not write it, on the strongest model your plan offers, and each
  definition is tested on a standard example and on a near-miss. Only statements that pass are frozen, and only frozen
  statements count. At the end, fresh reviewers and deliberately skeptical referees go through everything again,
  until a round finds nothing.
- **What a finished run establishes.** That every proved Lean theorem follows from Lean's three standard
  axioms: the kernel has checked it. Whether the Lean definitions and statements say what your paper says is
  not something Lean can check. That rests on repeated adversarial review by agents, which catches a great deal
  and can still share blind spots. So the run ends with `MAIN-STATEMENTS.md`: your main definitions and theorems
  as the Lean states them, translated back into plain mathematics by an agent that never saw your paper, beside
  your own sentences. Comparing the two is the one check that is yours to make. When you describe the result to
  others, say that agents wrote the formalization, and link the repository so that the statements can be
  inspected. Before announcing a paper as formally verified, consider asking someone who reads Lean to look at
  the main definitions and statements; they are a small part of the code.
- **Pages for you.** When it is done, the top level of the repository has plain-language pages: the main
  statements translated back, what was found in your paper, how to read the Lean statements without knowing
  Lean, how to check everything on your own computer, which results were proved by a different route, and
  everything the work drew on.
- **Corrections.** It will often flag apparent ambiguities or possible errors in your paper, sometimes with a
  small counterexample you can check by hand. Treat these as leads, not verdicts: agents can misread a paper or
  a convention. They are collected under "Corrections" in `sources/<id>/NOTES.md`, and at the end in
  `CORRECTIONS.md`. Hypotheses your paper leaves implicit, and how each ambiguous phrase was read, are listed
  separately in `HOW-TO-READ.md`; they are not corrections.
- **It looks after itself.** Agents that hit a problem (a broken command, a proof that will not come, a
  statement that looks false) write it down instead of forcing a result; the lead agent reads those reports
  regularly, fixes the cause and sends the work out again. The open ones are listed on the progress page.
- **Privacy.** The agents are instructed to send your work nowhere except to the company whose agent you use
  (and to your own private repository, if you ask for a backup), to use no outside search or proving services,
  and never to publish. These are instructions, not a technical barrier. Your paper's files are kept out of
  git; the Lean files quote your statements in their comments.
- **Models.** On Claude Code: a Fable lead with Opus sub-agents where the plan includes Fable, otherwise Opus at
  high effort throughout. On Codex: GPT-6.2 Astra at high reasoning effort. On Antigravity: the strongest
  Gemini 4 model on your plan, such as Gemini 4 Neon, at high effort. You choose the model of your session;
  where the tool allows it, the agent chooses its helpers' models. One provider is enough: nothing here needs a
  second.

## What is in this repository

| Where | What |
|---|---|
| `docs/0-start.md` | What the agent does first, and how it answers "continue", "how is it going?", "stop" |
| `AGENTS.md` | Instructions for the agents that do the proving, pointing at `docs/` |
| `docs/` | Privacy, set-up, the workflow, how to state results, how to prove them, how to build background theory, models and pace, how a paper is finished and handed over |
| `Papers/<Name>/` | The Lean for one paper: definitions, the paper's results, intermediate lemmas |
| `Library/` | Definitions and lemmas shared between papers |
| `sources/<arXiv id>/` | The downloaded paper and what it relies on (not committed); the results table, blueprint, notes and reviews |
| `PROGRESS.md`, `progress.html` | Where things stand and what is left |
| `tools/check.py` | The gate: which results are proved, which are open, whether a statement or a definition under it was altered, what is left before the paper is done; and the work queue |
| `tools/progress.py` | Writes the progress page from what the gate finds |
| `tools/Facts.lean`, `tools/Replay.lean` | What the gate asks Lean: the fingerprints and what each proof rests on, and the kernel re-check of every compiled file |
| `tools/test_check.py` | Tests of the gate: over 250 small projects that it must reject or accept |

## Licence

[0BSD](LICENSE): use, copy and change this template for any purpose, with no conditions and no attribution
needed. One file, `tools/Replay.lean`, is adapted from Lean itself and stays under the Apache License 2.0
(see `NOTICE` and `LICENSES/Apache-2.0.txt`). The licence covers the template only, not what you make with it: in the copy made
for you the licence file is moved to `docs/TEMPLATE-LICENSE`, so that it is not mistaken for a licence on your
paper or on the Lean written for it. Mathlib, and any library whose files are copied into `vendor/`, keep their
own licences.
