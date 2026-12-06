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

One thing is yours to do, and it is worth doing early. When the agent has written your definitions and theorems
in Lean and had them reviewed, and before it spends days proving them, it puts them in `MAIN-STATEMENTS.md`,
translated back into ordinary mathematics beside your own sentences, and tells you. Read that page against
your paper. If a statement is not what you meant, say so: that is the cheapest moment to find out. The work
does not wait for you, and the page is written again at the end for the statements as they finally stand.
Open the page in a program that typesets its formulas as they are written, such as the Markdown preview of VS
Code: its first lines let you check that yours does. The GitHub website does not (it drops the braces of sets
and the line breaks of matrices from formulas).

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
  time: choose the setting in your agent that allows that and no more. As of December 2026 those are:
  in Claude Code, the sandbox (`/sandbox`) with sandboxed commands approved automatically, and the "accept
  edits" mode; in Codex, `Auto` under `/permissions`, with network access for the workspace allowed; in
  Antigravity, the `Auto` permission preset with the terminal sandbox on. With a sandbox, expect to approve
  each download site once (GitHub, Lean's servers, arXiv). Do not choose the settings that switch every check
  off (`bypassPermissions`, `Full access`, `Turbo`). These names change; if yours differ, ask the agent "which
  setting lets you work inside this folder without asking, and nothing more?". The agent tells you at the start
  which setting it is running under. The runs this method was developed on were not sandboxed; if a sandbox
  stops something the work needs, the agent says what.
- **Cost.** Use a subscription with a fixed allowance. This work uses a great deal of it: a hard paper can take
  a week or more of the largest plan's allowance. If your agent is billed by use (an API key) instead, nothing
  limits what this can spend, so do not run it that way without a spending limit. The agent cannot see how much
  of your allowance is left; you can, on your plan's usage page. What you control, by saying it at the start or
  at any time:
  - *the first step only*: "stop when the statements are frozen". You get your main statements as the Lean has
    them, to read against your paper, for a small part of the whole cost, and decide then whether to go on;
  - *how long*: "work for three hours", "stop at six";
  - *how fast*: "go slower" (one agent at a time, the right choice on a smaller plan) or "go faster";
  - *how much of the paper*: "only Sections 1 to 3", "only Theorem 1.2 and what it needs". The result is then
    reported everywhere as partial, with what was left out named;
  - *how much review at the end*: three rounds by default; "one review round is enough", or "another round".

  The progress page shows the hours the agents have been at work each day, the results proved in them, and a
  forecast of what is left.
- **Your computer.** A Mac or Linux machine with about 11 GB of free disk for the work, and about 8 GB more for
  an hour at the very end, when everything is built once more in a fresh copy to check it. 16 GB of memory is
  comfortable; with 8 GB it compiles one file at a time, which is slower. You need not check any of this
  yourself: the set-up measures the free disk and the memory of your computer, stops before downloading if
  there is not room, and the agent tells you what it found.
- **Where your paper goes.** It is sent to the company whose agent you use, as the agent reads it. Look at one
  setting in your account: whether your conversations may be used to train future models (Claude: Settings →
  Privacy; ChatGPT: Settings → Data controls; Google: your account's privacy settings for Gemini).

## What it does on your computer

You never need to type a command; to change anything below, say so to the agent in plain words.

- **One folder.** Your copy is one new folder, named after your paper, in the place you choose, and all the
  work happens there.
- **Lean.** It installs Lean's toolchain manager (`elan`, in `~/.elan`; the installer adds one line to your
  shell's start-up file) and downloads the Mathlib library into the folder: about 10 GB in all and about ten
  minutes, once. The download also leaves about half a gigabyte of archives in `~/.cache/mathlib`. If a small
  program needs a Python package, it is installed inside the folder, not into your system.
- **Other people's Lean code.** If your paper builds on theory that an open-source Lean library already has,
  the agent may copy files from that library into the folder and compile them. Compiling Lean code can run
  code. The agent is told to read such files first and the gate scans them, but this is the one place where
  code from a third party runs on your computer.
- **Nothing in the background.** The work runs only inside the sessions you open. No program, timer, login item
  or service is left behind, and nothing starts by itself: when a session ends, everything stops.
- **Seeing what it is doing.** Open `progress.html` in the folder, or ask the agent. The page says when it
  was last updated; if that was more than two hours ago, it tells you that the session has stopped and that
  "continue" resumes it.
- **Stopping.** Say "stop", or interrupt or close the session. To remove everything, delete the folder (and
  `~/.elan` with that one line, and `~/.cache/mathlib`, if you do not want Lean).
- **No copy anywhere else.** Your copy stays on your computer. If you want a backup, say "back this up to a
  private GitHub repository".

## What to expect

An easy paper takes hours; a hard one takes days to weeks of sessions. About half of that comes after every
result is first proved: rounds of review find places where the Lean says less than your paper, and those are
stated and proved too. The method was developed on real research papers.

For scale: the first full run of this method took a hard research paper of a few dozen pages from an empty
folder to done in a few days, ending with about five times as many proved statements as the paper has numbered
results, and used a little over one week's allowance of Claude's Ultra plan. That run used an earlier version
of this template, in which a script started the sessions one after another; in this version you open them. In
its present form the template has been run from start to finish, with each of the three agents, only on a short
note that took one or two sessions. A paper that needs many sessions has not yet been done this way, so on a
long paper you are among the first: look at the progress page now and then, and say "continue" when it tells
you the session has stopped.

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
  for up to three rounds (more if you ask, fewer if you say "one review round is enough"); a round is repeated
  only when it found something wrong with a statement, and if the last one still did, the cover page says what.
- **What a finished run establishes.** That every proved Lean theorem follows from Lean's three standard
  axioms: the kernel has checked it. Whether the Lean definitions and statements say what your paper says is
  not something Lean can check. That rests on repeated adversarial review by agents, which catches a great deal
  and can still share blind spots. So there is `MAIN-STATEMENTS.md`: your main definitions and theorems
  as the Lean states them, translated back into plain mathematics by an agent that never saw your paper, beside
  your own sentences. Comparing the two is the one check that is yours to make. The names on that page are
  deliberately neutral (`Def3`, `Thm9`): whether `Def3` is your object is for you to judge from what its
  definition says, not from what the agent called it. When you describe the result to
  others, say that agents wrote the formalization, and link the repository so that the statements can be
  inspected. Before announcing a paper as formally verified, consider asking someone who reads Lean to look at
  the main definitions and statements; they are a small part of the code, and the page has them folded under
  each translation.
- **What your own check rests on.** The page is worth reading only if it is about the statements that were
  proved, so the gate, not the agent, writes it. The text given to the translator is written by the gate from
  what Lean compiled: every definition under your main statements is in it, spelled out in full, with the
  names the agent chose replaced by neutral ones so that a name cannot suggest what was meant. The
  translator's answer is kept as it came, and the gate puts the page together from it, word for word, with
  the Lean text under each item; the agent adds only the quotations from your paper. If a main statement, or
  any definition under it, changes afterwards, the page stops showing the old translation and says that a new
  one is being made, and the work is not called finished until it is there. The page tells you how many of
  your statements are on it and names the ones that are not, and says so if part of the paper was left out.
  What stays on trust: that the agent gave the translator that text and nothing else, and saved the answer
  without changing it. The agent's instructions require both, and the pieces are on file for anyone to compare
  (`sources/<id>/back-translation/`).
  What the page is built for: the ways an ordinary formalization changes a statement without anyone meaning
  it to, such as an instance other than the usual one, an argument Lean leaves out, a definition under a
  suggestive name. It is not built to withstand a formalizer that sets out to mislead it: Lean's printer is
  made for reading, and Lean written in some unusual way can still print as something other than it is. That
  is why the exact Lean text is folded under every entry, and why, before you announce the paper as formally
  verified, it is worth having someone who reads Lean look at the main statements once.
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
| `sources/<arXiv id>/` | The downloaded paper and what it relies on (not committed); the results table, blueprint, notes, reviews, and the main statements as given to the translator with its answer |
| `PROGRESS.md`, `progress.html` | Where things stand and what is left |
| `tools/check.py` | The gate: which results are proved, which are open, whether a statement or a definition under it was altered, what is left before the paper is done; the work queue; the text of the main statements for the translation back; and `MAIN-STATEMENTS.md`, put together from the translator's answer |
| `tools/progress.py` | Writes the progress page from what the gate finds |
| `tools/Facts.lean`, `tools/Replay.lean`, `tools/Text.lean` | What the gate asks Lean: the fingerprints and what each proof rests on, the kernel re-check of every compiled file, and the main statements written out as Lean holds them |
| `tools/test_check.py` | Tests of the gate: over 300 small projects that it must reject or accept |

## Licence

[0BSD](LICENSE): use, copy and change this template for any purpose, with no conditions and no attribution
needed. One file, `tools/Replay.lean`, is adapted from Lean itself and stays under the Apache License 2.0
(see `NOTICE` and `LICENSES/Apache-2.0.txt`). The licence covers the template only, not what you make with it: in the copy made
for you the licence file is moved to `docs/TEMPLATE-LICENSE`, so that it is not mistaken for a licence on your
paper or on the Lean written for it. Mathlib, and any library whose files are copied into `vendor/`, keep their
own licences.
