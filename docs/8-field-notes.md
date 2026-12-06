# 8. Field notes from a full run

General lessons from the first paper this method took from an empty folder to done, written by the lead agents
of that project and kept here because they are not specific to that paper. Rules that every paper needs are in
the other guides; these are the ones that are only sometimes useful. Read them once at the start of a campaign.

## Choosing what to work on

- **Question the blocker before proving it.** The largest gains came from showing a hard item was not needed in
  the form stated: a cited deep theorem used only in a weaker form (prove that form); a corollary that applies
  the theorem only in its simplest case; a corollary of two cited theorems with a direct proof needing neither;
  a counterexample demanded only by a vacuous corner case (a contradictory hypothesis needs no counterexample).
- **Dependency counts lie when lemmas contain case splits.** A `by_cases n = 2` inside a lemma for general `n`
  makes every `n = 2` consumer depend on the open `n ≠ 2` leaf. Thread the hard case through as a hypothesis, or
  separate a frozen general statement from its one actual use, before ranking blockers by how much waits on them.
- **Generalise after the special case compiles**, then make the special case a corollary.
- **Put the setting-free core in `Library/` with hypotheses in integral or abstract form**, and feed it from the
  paper's objects with a short bridge. Abstract leaves are easier to prove and to reuse.
- **Replace a nonlinear representation by a linear one plus product estimates** when a lemma about bounded
  linear maps would do.
- **For "all orders" statements use a class closed under the operations**, not explicit Leibniz expansions.
- **A norm equivalence whose hard half is a lower bound is a compactness argument, not an estimate**: assume
  not, normalise, extract a weak limit, show it is zero.
- **A uniform tail estimate in a lower-semicontinuity proof is usually monotone convergence in disguise**:
  truncate, pass to the limit for each truncation, take the supremum last.
- **"Worst sequence ⇒ uniform" as one lemma**: a property that holds eventually along every sequence from a set
  holds eventually uniformly on it. Uniformity in a parameter then costs nothing.
- **Redesign a computation until nothing has to be computed**: choose the example so the function is exactly a
  simple one on open sets; pair a vector with a test vector so the awkward term drops out.
- **Use the symmetry to make the hard input smooth**: by invariance and density, reduce a statement about rough
  objects to one where everything is smooth.
- **Prefer data that exists everywhere at once** to local coordinates patched together: a construction from
  global data needs no compatibility proofs.

## Running many agents

- **Build before spawning, never during.** Run `lake build` once before sub-agents start; sub-agents compile
  single files only.
- **`scratch/` is not committed.** Anything proved there must be moved into the library before the session ends.
- **A docstring fix in a low-level file costs a full rebuild**: do it in a side worktree while other work goes
  on, and finish it before the session ends.

## Statements

- **Leaf lemmas need the nonemptiness and nondegeneracy the paper takes for granted.**
- **One name can mean two objects** (with or without an extra structure): state and prove each reading. State
  what the paper needs but never numbers.

## Lean and Mathlib habits (check against your version)

- `MemLp` may or may not carry a measurability conjunct. Read the definition before using it.
- Greek letters used as notation in opened scopes (`π`, `ω`, `η`, `λ`) are tokens: do not use them as variable
  names.
- Keep abstract inequality chains in natural powers: square both sides instead of taking roots.
- Write 100 to 200 lines, compile, repeat. The wall clock is slower than it feels.
- After editing a library file, build that module before compiling a scratch file that imports it.
- `lake check` may not terminate on a large project; do not wait on it. The gate is the check.
- Name every `local instance`: anonymous ones get the same auto-name in every file of a namespace, and two such
  files cannot be imported together, which the gate does.
- Do not begin the name of a definition or an instance with `_`, and do not name one `match_1`, `proof_1` or
  `eq_1`: Lean names its own helpers so, such a declaration is kept off the mathematician's page, and a main
  statement that uses one is refused when that page is written (`--translate`). Put the paper's declarations in
  a namespace, for the same page.
- `rfl` between two instances of one construction (the same structure built from two different pieces of data)
  can time out in the kernel: prove one-sided `rfl` lemmas and chain them.
- `lake env` resets `LEAN_PATH`: to compile against an extra olean directory, put that directory first, with
  symlinks to the existing oleans of the same module prefix.
