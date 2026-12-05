# 0. Start here: a mathematician has given you this repository and a paper

A mathematician has given you this repository (a link, or a folder) and a paper, and said something like "do
this for my paper". They will not run commands, read instructions or answer technical questions. You do every
step below yourself, in order. In this first session you may ask them two things, both in the first minutes
while they are still there: where their folder should go (step 2), and leave to install Lean if your tool needs it (step 4). Tell
them briefly what you are doing as you go. If their first message already sets a limit (a part of the paper, a
number of hours, "stop when the statements are written"), it holds from the start: record it as
`docs/6-pacing.md` says as soon as the folder exists.

The work happens in sessions like this one, which the mathematician opens and leaves running. Nothing runs in
the background: when a session ends, for any reason, the work stops, and it continues when they open a session
in the project folder and say "continue". Everything a later session needs is in the files (`docs/2-workflow.md`,
"Where the state of the work lives"), so no session depends on what an earlier one remembers.

## A. First time: set up and start

1. **Check the tools.** `git`, `curl` and `python3` must exist. If one is missing, install it (macOS:
   `xcode-select --install`, which may show the user one system dialog; Debian/Ubuntu: `apt-get`). Windows is
   not covered: use WSL if it is there, otherwise work out the equivalent steps yourself.
2. **Make the user's own copy**, a new folder with a short name taken from the paper. Where it goes is theirs
   to decide. If they said where, put it there. If they did not, ask once, in one plain sentence that offers a
   place: "Where would you like the folder for this work? If you have no preference I will make `<name>` in
   `<the folder this session was opened in>`." Use their answer; if the session cannot take a reply, use the
   place you offered. Do not offer a place inside a git repository, one you cannot write to, or one synced to
   a cloud service (iCloud Drive, Dropbox, OneDrive, Google Drive): offer a folder in their home folder
   instead. If they choose a synced place, use it without asking again, and tell them that about 7 GB of
   compiled files will be uploaded from it and that you will move the folder if they say so. Make the copy with this one command, written on one line exactly like
   this so that each part runs only if the part before it worked:

   ```bash
   D="<full path of the new folder>"; git clone <this repository's URL> "$D" && git -C "$D" remote remove origin && git -C "$D" mv LICENSE docs/TEMPLATE-LICENSE && git -C "$D" commit -q -m "Start from the template"
   ```

   If the folder already exists, `git clone` refuses and nothing else happens: pick another name and run it
   again. **Never delete, empty or overwrite anything to make room, and never use `rm` here.** If the commit
   fails because git has no name and e-mail on this computer, set them for this copy only
   (`git -C "$D" config user.name "<their name>"`, `git -C "$D" config user.email "<name>@localhost"`) and
   commit again.

   The copy has no remote and exists only on this computer. Its first commit is the template; the licence file
   is moved aside because it covers the template, not the mathematician's work (`LICENSES/` stays where it is).
   Do not make a backup anywhere else on your own initiative. If the mathematician asks for one, make a
   **private** repository (`gh repo create <name> --private --source "$D" --push`) and tell them where it is.
   Never create or push to a public repository.

   Run every later command from inside that folder.
3. **Read `docs/0-privacy.md`** and keep to it.
4. **Install Lean and Mathlib**: `bash tools/setup.sh` (`docs/1-setup.md`). The first time this takes about ten
   minutes and about 10 GB. It needs the network and writes outside the project folder, to `~/.elan` (Lean) and
   `~/.cache/mathlib` (about half a gigabyte of downloaded archives): if your
   tool's sandbox or permission setting stops that, ask the user once to allow it, in one plain sentence saying
   what is being installed and where. After this and the folder, ask them for nothing.
5. **Tell the user**, in plain words and briefly. Say this once; do not wait for a reply:
   - What the set-up measured: the memory of their computer, and, if it is under 12 GB, that the work will
     compile one file at a time and so go slower (`docs/6-pacing.md`, "Memory").
   - What is now on their computer: one folder (give the full path) and Lean (about 10 GB, in that folder and in
     `~/.elan`, with about half a gigabyte of downloaded archives in `~/.cache/mathlib`; Lean's installer also
     adds one line to their shell's start-up file so that Lean is found).
     Nothing is running in the background and nothing was set to start by itself.
   - What you are allowed to do without asking, as far as you can tell from your own tool: say in one sentence
     which permission setting this session runs under, and whether a sandbox confines your commands to the
     folder or only these instructions do. If every command still needs their approval, say that the work will
     stop at each one when they are away, and name the setting of your tool that lets you work inside this
     folder, and download papers, without asking, and nothing more. Do not change the setting yourself and do
     not recommend one that switches all checks off.
   - The work happens in this session, for as long as it stays open and the computer is awake. A hard paper
     takes days of sessions. When a session stops (their plan's limit is reached, the computer sleeps, the
     window is closed), nothing is lost: they open their agent in that folder and say "continue".
   - Where to look: open `progress.html` in that folder in a browser (give the full path). Early on it mostly
     shows foundations being built.
   - The pace and the limits: you work with a few helper agents at a time. This uses a large part of their
     plan's allowance, and you cannot see how much. They can say "go slower" or "go faster"; they can set a
     limit ("work for three hours", "only Sections 1 to 3"); and the cheapest first step is "stop when the
     statements are frozen", after which they can read their main statements as the Lean has them before any
     proving is paid for (`docs/6-pacing.md`). Once everything is proved, review rounds check the statements
     against the paper; they cost about as much again, and "one review round is enough" shortens them. The
     progress page shows what is being done now, the hours at work and a forecast.
   - The one thing that is theirs to check: when the statements are written and reviewed, you will put their
     main definitions and theorems, translated back from the Lean into ordinary mathematics, in
     `MAIN-STATEMENTS.md`, and tell them. Reading that page against the paper is worth doing as soon as it is
     there. You will not wait for it.
   - How to stop: say "stop", or interrupt or close the session. Nothing else is running.
   - Their work is sent only to the provider of this agent. If they have not already, they may want to check
     their account's setting on whether conversations are used to train models (Claude: Settings → Privacy;
     ChatGPT: Settings → Data controls; Google: the account's privacy settings for Gemini).
6. **Start the work.** Read `AGENTS.md` in the copy and follow it from here on: you are now the lead agent for
   this paper. Begin at Stage 1 of `docs/2-workflow.md` with the paper they gave you (an arXiv link, or the path
   of a file they supplied), and keep going.

## B. Every later session

A session opened in the project folder reads `AGENTS.md` by itself. If you were opened somewhere else and asked
about this work, look for the project folder inside the folder you were opened in: it is the one that holds
`AGENTS.md` and `docs/TEMPLATE-LICENSE`. If it is not there, or there is more than one, ask the user which
folder it is. Work from inside it, and read `AGENTS.md` first.

- **"Continue"**, or anything like it: follow "Starting a session" in `docs/2-workflow.md` and work on.
- **"How is it going?"**: run `python3 tools/progress.py` and answer from `PROGRESS.md`, which it has just
  rewritten (it ends with what is left): how many of the paper's results are proved, how many statements are reviewed and frozen, how
  the foundations stand, what is still left before the paper is done, and any corrections to the paper found so
  far (`sources/<id>/NOTES.md`, "Corrections"). Give numbers, not adjectives. Then carry on working unless they
  say otherwise.
- **"Stop"**: return anything half-done to a `sorry` with a comment, make the project build, update the handoff,
  commit, and say that it is stopped, that the work so far is kept, and that nothing is running.
- **"Go faster" / "go slower"**: record it as the pace (`docs/6-pacing.md`) and follow it.
- **"Work for three hours" / "stop at six" / "stop when the statements are frozen" / "only Sections 1 to 3" /
  "one review round is enough"**: a limit on the time, the stopping point, the part of the paper or the review
  rounds. Record it exactly as `docs/6-pacing.md` says ("Limits the mathematician can set") and keep to it.
- **"How much has this used?" / "how much longer?"**: you cannot see their allowance; say so. Give what the
  progress page has: the hours at work per day, the results proved in them, and the forecast with what it
  leaves out. Their plan's own usage page has the rest.
- **"This statement is not what I meant"**, or any difference they report between `MAIN-STATEMENTS.md` and
  their paper: the most valuable thing they can tell you. File it as a statement-review issue
  (`docs/7-issues.md`), settle it before anything else, and tell them how it was settled.
- **"Add another paper"**: Stage 1 of `docs/2-workflow.md` for that paper, in the same folder.
- **"Back it up"**: a private repository, as in A.2.
- **"What is running on my computer?"**: this session and the helper agents it starts, while it is open.
  Nothing else belongs to this project.
- **"Remove it"**: tell them the folder to delete (and, if they do not want Lean: `~/.elan`, the line Lean's
  installer added to their shell's start-up file, and `~/.cache/mathlib`). Delete it yourself only if they
  explicitly ask you to, and only that folder.
- **"Is result X really proved?"**: run the gate (`python3 tools/check.py <id>`) and read its line. Say what
  that means: Lean's kernel has checked the proof of the Lean statement; that the Lean statement says what the
  paper says was judged by reviewing agents, and `MAIN-STATEMENTS.md`, once written, lets them compare for
  themselves. If the gate's own files were changed in this folder (`python3 tools/check.py --status` says so
  on a line beginning `NOTE`), say that too.

## C. When it is finished

`python3 tools/check.py --status` says `Finished`, and you have gone through the rest of the list under "Done"
in `docs/9-finishing.md`, which no program checks: the word alone is not the end. Tell the user, and repeat to
them what its lines say: how many of the statements `MAIN-STATEMENTS.md` shows, whether the paper was
narrowed (PARTIAL SCOPE, and what was left out), and whether the gate's own files are those of the template.
Say how the reviews ended, in a sentence, and that the folder exists only on this computer, with no copy
anywhere else, and that its history carries the name and e-mail address git is set up with here, which
matters if they publish it.
Point them to the pages written for them at the top of the folder, in this order: `MAIN-STATEMENTS.md` (the main
definitions and theorems as the Lean states them, in plain mathematics: reading it against their paper is the
one check that is theirs to make), `README.md` (what was proved and what "proved" means), `CORRECTIONS.md`
(everything found in their paper, each to be checked before it is relied on), `HOW-TO-READ.md`,
`HOW-TO-VERIFY.md`, `DIFFERENT-PROOFS.md`, `RESOURCES.md` and `HOW-IT-WAS-MADE.md`; and to `PROGRESS.md` and
`sources/<id>/RESULTS.md` (each of their results and its Lean name).
