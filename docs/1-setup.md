# 1. Set-up (macOS and Linux)

Read `docs/0-privacy.md` first.

`bash tools/setup.sh` does all of this and is safe to run again. The steps are written out here for when
something fails. The whole thing takes about ten minutes and about 10 GB of
disk: about 7 GB of Mathlib's prebuilt files in the project folder, about 3 GB for Lean in `~/.elan`, and about
half a gigabyte of downloaded archives that `lake exe cache get` keeps in `~/.cache/mathlib`. Nothing else is
written outside the project folder. The script measures the free disk before it downloads anything and stops,
with the figures, if what is still missing does not fit; it also prints how much memory the computer has. For
memory, see `docs/6-pacing.md` ("Memory"): 16 GB is comfortable, and 8 GB is enough for one compilation at a
time.

**Windows.** Not covered here because it has not been tested. The same tools exist: follow
<https://lean-lang.org/install/> for Windows (or use WSL and these Linux steps), then continue from step 3.

## Step 1. Prerequisites

`git`, `curl` and `python3` (3.9 or later) must be on the PATH.

- macOS: `xcode-select --install` provides `git` and `python3`. `curl` is built in.
- Linux (Debian/Ubuntu): `sudo apt-get install -y git curl python3`. Use the distribution's equivalent elsewhere.

## Step 2. Lean's toolchain manager, elan

```bash
curl https://elan.lean-lang.org/elan-init.sh -sSf | sh -s -- -y --default-toolchain none
source "$HOME/.elan/env"
elan --version
```

`elan` reads the `lean-toolchain` file in this repository and downloads exactly that version of Lean the first time
it is needed. The installer adds one line to the shell's start-up file so that later sessions find `lake`; it
changes nothing else outside `~/.elan`. If `lake` is "not found" in a later session, run
`source "$HOME/.elan/env"`.

## Step 3. Mathlib, prebuilt

From the repository's root:

```bash
lake exe cache get      # downloads Mathlib's compiled files; a few minutes
lake build              # compiles this repository's own files; under a minute
```

Never let Mathlib compile from source: it takes hours. If `lake build` starts printing thousands of
`Building Mathlib.…` lines, stop it and run `lake exe cache get` again. If the cache command itself fails on a
fresh clone, run `lake update` once (this is the one case where it is allowed), then `lake exe cache get`.

## Step 4. Check the whole chain

```bash
python3 tools/check.py example
```

Expected output: `PROVED Example.lemma_1`, `OPEN Example.lemma_2`, and a summary line. That is the gate working on
the small example in `Papers/Example/`: it has built the project, replayed each compiled file through Lean's
kernel (`tools/Replay.lean`; the first gate run on a large project takes minutes, and later runs skip files
that have not changed), and asked Lean what each claim rests on.

The example is only a demonstration. Once the first paper has claims of its own, delete `Papers/Example/` and
`sources/example/` (`git rm -r`); nothing depends on them. The progress page leaves the example out as soon as
another paper has claims, and `tools/check.py --status` does not report the work finished until the example is
deleted.

## Version policy

This repository pins Lean `v4.35.0` and the matching Mathlib. Stay on it for the life of a paper. Upgrading
changes names and tactics and breaks existing proofs; do it only between papers, deliberately, and expect repairs.
