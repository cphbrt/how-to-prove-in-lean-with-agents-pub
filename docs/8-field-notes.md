# 8. Field notes from a full run

General lessons from the first paper this method took from an empty folder to done: a hard research paper of a
few dozen pages, finished in a few days. Every numbered result was proved well before the end; the number of
claims then grew about five-fold while the reviews ran, each new claim a place where the Lean had said less than
the paper. The run used a little over one week's allowance of Claude's Ultra plan, with a Fable lead and Opus
sub-agents. It used an earlier version of this template, in which a script started the sessions one after
another; the lessons do not depend on that. They were written by the lead agents in that project's
`docs/LESSONS.md` and are kept here because they are not specific to that paper. Read them once at the start of
a campaign.

## Choosing what to work on

- **Question the blocker before proving it.** The largest gains came from showing a hard item was not needed in
  the form stated: a cited deep theorem used only in a weaker form (prove that form); a corollary that applies
  the theorem only in its simplest case; a corollary of two cited theorems with a direct proof needing neither;
  a counterexample demanded only by a vacuous corner case (a contradictory hypothesis needs no counterexample).
- **Dependency counts lie when lemmas contain case splits.** A `by_cases n = 2` inside a lemma for general `n`
  makes every `n = 2` consumer depend on the open `n ≠ 2` leaf. Thread the hard case through as a hypothesis, or
  separate a frozen general statement from its one actual use, before ranking blockers by how much waits on them.
- **Look for the proof special to the paper's setting** (a low dimension, compactness, a special case) before
  building a cited theorem "as in the literature".
- **An estimate of "one to two sessions" is often minutes** once the library has the basic pieces. Try.
- **Generalise after the special case compiles**, then make the special case a corollary.
- **Put the setting-free core in `Library/` with hypotheses in integral or abstract form**, and feed it from the
  paper's objects with a short bridge. Abstract leaves are easier to prove and to reuse.
- **Replace a nonlinear representation by a linear one plus product estimates** when a lemma about bounded
  linear maps would do.
- **For "all orders" statements use a class closed under the operations**, not explicit Leibniz expansions.

- **Look for the short form of a classical argument.** A step planned along the lines of a long classical
  proof (dozens of stubs, estimated at "one to two sessions") was proved in about an hour from one identity and
  one standard principle, with none of the classical machinery.
- **What looks like an estimate from the literature may be one of the paper's own theorems.** A statement set
  aside as needing outside estimates followed in minutes from a theorem of the paper that was already proved.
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

- **Five-minute provers only split. Give real targets 45 to 80 minutes.**
- **Well-briefed Opus sub-agents close leaves fast and cheaply; Fable sub-agents are for pieces that need
  judgment.** In the run, ten Fable sub-agents cost about 5% of a weekly allowance in twenty minutes; a session
  led by Fable with Opus sub-agents cost about a fifth of one with Fable throughout, and finished the paper.
- **Fix the interface before a wide wave.** Write the shared statements in one file, compile it, and have every
  piece import it, so that parallel proofs fit together.
- **Build before spawning, never during.** Run `lake build` once before sub-agents start. Two builds at once in
  one checkout lose compiled files. Sub-agents compile single files only.
- **Integrate in a separate git worktree while provers run**, and when several integrators work at once give
  each a disjoint set of files; check the merge is clean before merging.
- **Hand over whole-file integrations as a checked file or patch**, not as fragments to paste.
- **`scratch/` is not committed.** Anything proved there must be moved into the library before the session ends.
- **Let a sub-agent design the interface of a large construction**, have another attack it, then prove against
  it in parallel (`docs/4-proving.md`). Architect 10–15 minutes, provers 3–25 minutes each.
- **A second opinion is cheap to adjudicate when each finding goes to one agent with the three outcomes spelled
  out.** A dozen Opus agents settled some twenty findings in minutes each; then one Fable pass on all the new
  statements.
- **When the pace is "go slower", the lead can still close reviewer findings alone**: wrappers and
  recombinations written to the reviewer's exact Lean text need no sub-agent.
- **Re-read `issues/open/` after every wave.** A finding filed minutes into a session was read over an hour
  later.
- **A docstring fix in a low-level file costs a full rebuild**: do it in a side worktree while other work goes
  on, and finish it before the session ends.
- **Write the handoff at the start of a session and after each wave**, not only at the end. A session can be
  cut off without warning.

## Statements

- **Leaf lemmas need the nonemptiness and nondegeneracy the paper takes for granted.**
- **Quantities fixed only up to a null set (a conditional expectation, a density, anything picked by choice from
  an almost-everywhere class) are meaningful only almost everywhere.** Do not state pointwise facts about them.
- **Run the final independent review before calling a paper done, and expect it to find something.** In the
  run, with every claim proved, the review found a headline theorem stated more weakly than the paper and a
  family of results with no witness that their hypotheses can be satisfied.
- **The final review is a loop, not a step.** Four rounds each found places where the Lean said less than the
  paper, over a dozen in the first and a handful in the fourth; later a skeptical-referee round found some
  twenty more points and a fresh final review about ten. Each round was answered within the hour, because
  almost every missing part was a recombination of lemmas the proofs had already built. "A round found nothing"
  is where the work stops, not a proof that nothing is left.
- **Skeptical referees find what faithful-or-not reviewers pass.** Told to assume the statements were wrong,
  referees found mismatches of every kind listed in `docs/9-finishing.md` after several faithful-or-not rounds
  had passed the same statements. A referee from a different model family found the most; one model found
  nothing and marked nearly everything "stronger than the paper". Check every finding; trust none unchecked.
- **One word can hold two claims** ("well-posed" is existence, uniqueness and continuous dependence; "the limit
  exists" may also say what it equals), and one name can mean two objects (with or without an extra structure):
  state and prove each reading. State what the paper needs but never numbers.
- **State the headline theorem as one theorem early.** With every part proved, the first finding of a fresh
  reviewer was that the main theorem existed only as separate existence statements, one per part, which do not
  say that the parts hold for one and the same object.
- **Nothing pointwise about objects chosen almost everywhere, and nothing measurable about a choice made
  separately at each point.** Both produced false or unprovable interface statements more than once.

## Lean and Mathlib habits (check against your version)

- The `L^p` seminorm of a function that is not a.e. measurable is `∞`; `MemLp` may or may not carry a
  measurability conjunct. Read the definition before using either.
- Greek letters used as notation in opened scopes (`π`, `ω`, `η`, `λ`) are tokens: do not use them as variable
  names.
- Keep abstract inequality chains in natural powers: square both sides instead of taking roots.
- Write 100 to 200 lines, compile, repeat. The wall clock is slower than it feels.
- After editing a library file, build that module before compiling a scratch file that imports it.
- `lake check` may not terminate on a large project; do not wait on it. The gate is the check.
- `∫ y, f y + ∫ y, g y` parses as one integral with the second nested inside: bracket each integral.
- Name every `local instance`: anonymous ones get the same auto-name in every file of a namespace, and two such
  files cannot be imported together, which the gate does.
- `rfl` between two instances of one construction (the same structure built from two different pieces of data)
  can time out in the kernel: prove one-sided `rfl` lemmas and chain them.
- `lake env` resets `LEAN_PATH`: to compile against an extra olean directory, put that directory first, with
  symlinks to the existing oleans of the same module prefix.
