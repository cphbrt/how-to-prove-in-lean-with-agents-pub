# 4. Proving

## The loop

1. Take a READY item from `python3 tools/check.py --todo`.
2. If it is a result of the paper, read the paper's proof and follow its structure: the paper's proof is your
   plan.
3. Write the proof as a skeleton first: the main steps as separate lemmas or `have` statements, each closed with
   `sorry`. Compile. A skeleton that compiles shows the argument holds together before any step is filled in.
4. Fill in the steps one at a time, compiling after each (`lake env lean Papers/<Name>/<File>.lean`). Read the
   error, fix, repeat. Never write a long proof and compile it once at the end.
5. `lake build`, then the gate. Commit.

## When you prove a result differently from the paper

Sometimes a shorter or more elementary proof turns up than the paper's, often because the result needs less
than what the paper cites for it. Use it: it is what makes the result count. But the author will also want
their own argument checked. So record the difference as a reading decision in `NOTES.md` (what the paper uses,
what you used instead, and why that suffices), and file an issue to add a second theorem
`<name>_via_<what the paper cites>` with the same statement, proved along the paper's lines, as soon as the
ingredients the paper uses are themselves proved. List both proofs in the result's row of `RESULTS.md`.

## Hard-looking items: try first

Agents overestimate difficulty far more often than they underestimate it. "This needs a multi-session build",
"nothing in the library supports it", "a deep theorem" are impressions formed before trying, and they have a
poor record. So when an item looks like a big jump:

- **Start on it now, properly.** Give it a real attempt of an hour or more, by the strongest agent available,
  before anyone writes an estimate, parks it or plans around it.
- **Ask first whether it is needed in the form stated.** Often the consumer needs less: a constant uniform on
  a bounded set instead of a universal one, the simplest case instead of the general one, one value of a
  parameter instead of all. Prove what is actually used; the general statement can follow.
- **Look for the proof suited to this setting**, not the one in the cited source. A theorem with a long general
  proof may have a short one in low dimension, in the simplest case, or under compactness.
- **Estimates come after an attempt, with evidence**: what was tried, how far it got, what specifically remains.
  An estimate with no attempt behind it does not go into the handoff, an issue, or a decision about what to
  work on.
- If the attempt fails, that is fine (`docs/7-issues.md`): the record of where it stopped is what makes the
  next attempt shorter.
- This does not conflict with splitting a step that has resisted for ten minutes (below). Splitting is how a
  real attempt proceeds; what this section rules out is setting an item aside, or planning around it, without
  one.
- **Give every parked item one real attempt by a fresh agent** whose brief names the Mathlib lemmas likely to
  matter and says "grep the proof of the nearest theorem for the bound you need". "Set aside twice" is not
  "hard".
- **Before building what a classical proof moves along** (a flow, an averaging, a covering), ask which integral
  identity or maximum principle it encodes and whether that alone suffices. And before building an estimate
  from the literature, ask whether one of the paper's own theorems, already proved, is that uniform bound.

## Splitting: the main tool

Hard results are proved by turning them into easier ones. When a step is more than a few lines, will be used
twice, or has resisted for about ten minutes:

- Write the two to six smaller statements that a proof would use. These are the missing prerequisites: each
  should be provable in one sitting, and together they should make the parent a short argument.
- Add each as a stub (`theorem … := by sorry`) with a one-line docstring saying what it is for. Put it in the
  lowest file where it makes sense (`docs/5-foundations.md`), not next to its first use by reflex.
- Before adding a stub, check that it is true (test it), that it is not vacuous, and that it does not already
  exist in Mathlib or in this project (`exact?`, `grep`). A lemma you invented is more likely to be subtly false
  than one from the paper.
- State it in the general form it naturally has, not the single instance you need.
- Finish the parent using the new stubs, so the parent's own proof is complete and only its children remain.
  The gate reports the parent as `OPEN` until every child is proved; nothing is lost by working top-down.
- Children that resist are split again. Depth is fine. Most results that look out of reach fall this way.

Never split by weakening: the parent's statement stays exactly as it is.

**Splitting is not progress by itself.** The count that matters is open items going down and paper results
turning `PROVED`. A run that only turns each open item into two smaller open items is standing still. So:

- Work leaves before making more: when the queue has READY items that came from earlier splits, prove those
  before splitting anything else.
- Give a hard item a real attempt before splitting it again, and give sub-agents enough time to finish one:
  twenty to forty minutes for one analytic lemma, 45 to 80 for a larger target. A five-minute sub-agent can
  only split.
- Rank blockers by what truly needs them, not by raw dependency counts: a case split inside a general lemma
  makes unrelated results appear to wait on its hardest branch (`docs/8-field-notes.md`).
- When several items wait on the same missing fact (one compactness theorem, one estimate), that fact is the
  job. Put the strongest effort there, serially if need be, instead of spreading agents across its dependants.

## When something is still stuck

In order:

- **Go back to the paper.** The difficulty is often a detail the paper skips or a result it cites. Find what it
  is really using, and make that a stub.
- **The theory is missing.** If the step needs a body of mathematics that Mathlib does not have, that is a new
  layer in the blueprint, not a wall. Look for an outside library first, then build it
  (`docs/5-foundations.md`).
- **Suspect the statement.** Test it again. A step that cannot be proved is sometimes false; see "When the paper
  is wrong" in `docs/3-statements.md`.
- **Park it and move on.** After three separate attempts at the same item, file an issue (`docs/7-issues.md`)
  saying exactly where it stops and what was tried, and take another READY item. Come back when more of the layers beneath it exist.

Parking one item does not stop the work while other READY items remain. When none remain, the parked items
are the work: take the one the most waits on, split it differently from last time or build the layer it is
missing, and give it the strongest effort available. What is not allowed, ever: changing a frozen statement,
adding an axiom, or proving a special case under the result's name.

## Using more than one agent

If your tool can run sub-agents, use them: independent READY items can be proved at the same time, which is the
main way to shorten the calendar time of a campaign. How many to run is a pacing decision (`docs/6-pacing.md`).
You are then the lead: you choose targets, integrate results and keep the state files; the sub-agents prove.

- **One writer per file.** Only the lead edits files under `Library/`, `Papers/` and `sources/`; or, in a large
  wave, a few integrator sub-agents each in its own git worktree with a disjoint set of files, merged by the lead. Each sub-agent works in
  its own scratch file (`scratch/<target>.lean`, which imports the project) and hands back text.
- **Independent targets.** Give each sub-agent one READY item, or a small group in one file. Do not give two
  sub-agents items where one's statement mentions the other.
- **A complete brief.** A sub-agent knows only what you tell it: the target's full Lean name and file, that its
  statement may not change, the rules (no `sorry` in what it returns, no axioms, local search only, compile as it
  goes), which docs to read (`docs/4-proving.md`, `docs/LESSONS.md`), and a time budget.
- **Three acceptable outcomes, and say so in the brief.** A proof that compiles in its scratch file. Or the
  list of child statements it would need, each tested, with the parent proved from them. Or an issue report in
  the form of `docs/7-issues.md`: what stopped it, with evidence, including "I believe this statement is false,
  and here is why". Tell every sub-agent plainly that it is not required to find a proof at any cost and that
  an honest report is a success.
- **Integrate one at a time.** Paste a returned proof in, `lake build`, run the gate, commit, then the next. If
  it does not compile in place, fix it or send it back; never commit a broken build. A whole-file integration
  is handed over as a checked file or a patch, not as fragments to paste.
- **For a large construction, interface first.** The lead writes the mathematical plan and the one top-level
  stub. An "architect" sub-agent returns a compiled interface file: the stubs with docstrings (proof route,
  library lemmas, corner cases) and the assembly of the target from the stubs. Compile the interface to an olean
  that every prover imports; each prover proves one stub under a prefixed name and ends its file with
  `example : @stub = @proof := rfl`; an integrator concatenates. Budget ten to fifteen minutes for the
  architect and three to twenty-five for each prover. In the first run this turned items estimated at
  one to two sessions into about an hour of wall time, several times.
- **Have a second agent attack the interface before the wave**: empty and degenerate cases, null sets,
  non-measurable choices, the wrong universe. In one interface more than a third of the stubs were false or
  unprovable.
- **Every brief says: "if the stub is false, prove the closest true statement that serves its use, under the
  name `_fixed`, and say what changes in the assembly."** Provers then return counterexamples and repairs in
  minutes instead of failing silently.
- **One new claim, one new file, delivered whole.** A statement in its own file that nothing imports rebuilds
  nothing: the agent returns the complete file compiled standalone and integration is a copy and one build.
- **Sub-agents never compile in the main checkout.** Give each wave its own git worktree, inside the project
  folder under `scratch/worktrees/` (which git ignores) so that nothing is written outside the folder (symlink
  `.lake/packages`, copy `.lake/build`), integrate in another, keep main buildable at every commit, and update
  the provers' worktree after each integration so later agents can import earlier agents' files. Never run two
  `lake build`s in one checkout at once. The paper is not in a worktree (`sources/<id>/source/` is not
  committed): put the passage a prover needs into its brief, or give it the path of the file in the main
  checkout to read.
- **Keep an open input as a named proposition with a conditional theorem**, not as a `sorry` in `Papers/`: the
  final claim is then a one-line corollary when the input is proved, and the library never contains a `sorry`.
- **Ask every agent to report "edits still to apply" if it has to stop early.**
- **Review is a good sub-agent job too**: statement review (`docs/3-statements.md`) needs a fresh context
  anyway.
- Keep the queue fed: while sub-agents prove, the lead states the next layer and splits parked items.

## Programs as tools

You may write Python, shell or Lean programs whenever they help, and you should: in earlier projects about a
third of all agent runs wrote at least one. Typical uses:

- **Testing a statement** numerically on small, random and degenerate cases before trying to prove it.
- **Searching for a counterexample**, or for a witness or certificate that a proof needs (a specific matrix, a
  point, a set of coefficients, a case split).
- **Generating Lean**: proofs that are long, repetitive, case-heavy or computed are often easier to emit from a
  script than to write by hand.
- **Simulating** an iteration or an algorithm from the paper to see what is true before stating it.

Two rules. A computation is evidence, never a proof: nothing counts until it is plain Lean that passes the gate,
so a number found by a script must be verified inside Lean (by `decide`, `norm_num`, or an explicit argument),
not by `native_decide`. And say so when a claim rests only on numerics: "no counterexample found up to size 6"
is a note, not a result. Keep scripts in `scratch/`, run them locally, and keep their resource use modest.
`python3` is already required. If a script needs a package such as `numpy`, install it inside the project
folder and nowhere else: `python3 -m venv scratch/.venv`, then `scratch/.venv/bin/pip install --no-cache-dir numpy`, and run
the script with `scratch/.venv/bin/python`. If `python3 -m venv` fails (some Linux systems ship Python without
it), use `python3 -m pip install --no-cache-dir --target scratch/pylib numpy` and run the script with
`PYTHONPATH=scratch/pylib python3`; if that fails too, do without the package. Never install into the system's
or the user's Python, and never ask for `sudo`.

## Tactics worth trying first

`simp`, `norm_num`, `linarith`, `nlinarith`, `positivity`, `ring`, `field_simp`, `gcongr`, `fun_prop`,
`measurability`, `omega`, `aesop`, `grind`; and for finding lemmas, `exact?`, `apply?`, `rw?`, which search
Mathlib on this machine. Do not use `#leansearch`, `#loogle`, `#moogle` or `hammer`: they send the goal to outside servers. These close
steps, not theorems: expect to supply the argument yourself.

## What counts as done

A result is done when the gate prints `PROVED` for it, which it does only under rules 1 to 3 of `AGENTS.md`
(the helper functions Lean writes for a `deriving` clause are not counted as `partial` or `unsafe`). The gate
does not judge whether the statement is the paper's: that is what the reviews are for.

A paper is done when every one of its results is done, with no cited result still assumed, and the finishing
phase of `docs/9-finishing.md` is complete.
