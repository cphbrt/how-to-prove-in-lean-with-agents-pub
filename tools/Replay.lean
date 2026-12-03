/-
Replay ONE compiled module through Lean's kernel:  lake env lean --run tools/Replay.lean Some.Module

Every declaration the module added is checked again by the kernel, starting from the environment of the
module's imports. This is what `leanchecker` does, for exactly the module named and nothing else:
`leanchecker Some.Module` also takes every module whose name starts with `Some.Module` and replays them all at
once, which on a large project needs tens of GB of memory.

Adapted from `replayFromImports` in Lean 4's `LeanChecker.lean` (Copyright (c) 2023 Kim Morrison; authors Kim
Morrison, Sebastian Ullrich; released under the Apache 2.0 license). This file stays under that license.
It is tied to the Lean version in `lean-toolchain`.

Upstream file: `src/LeanChecker.lean` in the Lean 4 repository (https://github.com/leanprover/lean4), as of the
tag `v4.35.0`.
Changes made here: only `replayFromImports` is kept, as `replayOne`, unchanged apart from its name and one
comment; `main` now takes module names and replays exactly those, one after another. Removed: taking every
module whose name starts with the given name, the parallel tasks, the `--fresh` and `--from-export` modes with
the functions they used (`replayFromFresh`, `checkExport`, `getCurrentModule`, `checkOlean`), and the imports
they needed.
-/
import Lean.CoreM
import Lean.Replay

open Lean

unsafe def replayOne (module : Name) : IO Unit := do
  let mFile ← findOLean module
  unless (← mFile.pathExists) do
    throw <| IO.userError s!"object file '{mFile}' of module {module} does not exist"
  -- Load all module data parts (exported, server, private)
  let mut fnames := #[mFile]
  let sFile := OLeanLevel.server.adjustFileName mFile
  if (← sFile.pathExists) then
    fnames := fnames.push sFile
    let pFile := OLeanLevel.private.adjustFileName mFile
    if (← pFile.pathExists) then
      fnames := fnames.push pFile
  let parts ← readModuleDataParts fnames
  if h : parts.size = 0 then throw <| IO.userError "failed to read module data" else
  let (mod, _) := parts[0]
  let (_, s) ← importModulesCore mod.imports |>.run
  let env ← finalizeImport s mod.imports {} 0 false false (isModule := true)
  let mut newConstants := {}
  -- Collect constants from the last ("most private") part, which subsumes all prior ones
  for name in parts[parts.size-1].1.constNames, ci in parts[parts.size-1].1.constants do
    newConstants := newConstants.insert name ci
  discard <| env.toKernelEnv.replay newConstants
  env.freeRegions

unsafe def main (args : List String) : IO UInt32 := do
  initSearchPath (← findSysroot)
  for a in args do
    try
      replayOne a.toName
    catch e =>
      IO.eprintln s!"the kernel replay found a problem in {a}: {e}"
      return 1
  return 0
