/-
The facts the gate works from, read straight out of the compiled files in ONE Lean process:

    lake env lean --run tools/Facts.lean <request file>

`tools/check.py` writes the request and reads the answer; nobody runs this by hand. The request has one item
per line: `IMPORT Some.Module` (every source file of the project), `CLAIM Some.name` (the claims of the papers),
`DECLS` (also list every theorem and definition of the project), `TODO` (also list the work queue), `SWEEP`
(also say, for every constant of the project, what it rests on beyond the standard axioms: 3 below) and
`FOLLOW-EVERY-PROOF` (see 1 below).

The declarations are read from the compiled files (the same ones `tools/Replay.lean` re-checks), every one of
them: a file that uses Lean's `module` system is loaded with its private part, so what it keeps to itself is
inspected like everything else. Answers 1 and 2 below are computed from the terms of the declarations and from
nothing a file of THIS project said about itself while it was compiled. Answer 3 reads, besides the
declarations, the attributes Lean stored for them (`implemented_by`, `extern`, `init`) and, for a `partial`
constant, the place in the source where Lean recorded that it was declared.

1. AXIOMS. For each claim, every axiom that it rests on, found by following every constant in its statement
   and proof, and in theirs, all the way down. The work is shared: each constant is visited once, however
   many claims use it. Inside this project every proof is followed here. For a declaration of Mathlib or of
   Lean's core, the list of axioms that Lean recorded in the compiled file when that library was built is
   taken instead (it is what `#print axioms` reads): following Mathlib's own proofs costs many seconds and
   says nothing new about this project. With `FOLLOW-EVERY-PROOF` in the request (the final check does this),
   and on any Lean version other than the one this file was written for, nothing recorded is used and every
   proof is followed, in Mathlib too.

2. FINGERPRINT MATERIAL. For each claim, a canonical text of its statement and of every constant of THIS
   project that the statement depends on. `tools/check.py` hashes these texts with SHA-256. Starting from the
   claim:
     - a theorem contributes its type only (its proof never matters), and the walk continues into the
       constants of its type;
     - a definition or opaque constant contributes its type and its value; an inductive type its type, its
       parameters and the names of its constructors; a constructor its type; a recursor its type and its
       rules; the walk continues into the constants those mention;
     - a structure is an inductive type with one constructor, and it contributes in addition the names of its
       fields, in order, and for each field (inherited ones too) the definition Lean made for its default
       value or for the tactic that fills it in, if it has one; the walk continues into those definitions.
       (The constructor's type has the fields' types but, binder names being left out, not their names; and
       a default value is in no type at all.);
     - the walk stops at constants that are not this project's (Lean's core, Std, Mathlib, any other
       package): they are written by name only.
   "This project's" means: defined in a module whose compiled file is inside the project's folder and not
   under `.lake/packages`.

   The canonical text of a term. Every sub-term gets a number in the order it is first met (children before
   parents, left to right), equal sub-terms share one number, and the text is the list of these records:
     B i            bound variable (de Bruijn index)
     S u            sort
     C @name u…     constant with its universe levels
     A f a          application            L t b    lambda (binder type, body)
     P t b          pi / for-all           Z t v b  let (type, value, body)
     N n            natural-number literal T "text  string literal
     J @name i e    projection: field i of structure `name`
   Decisions:
     - binder names are NOT part of the text (terms that differ only in the names of bound variables are the
       same mathematics, and names made up by Lean can change when an unrelated proof is edited);
     - binder info (explicit, implicit, instance-implicit) is NOT part of the text, nor is the "non-dependent"
       flag of a `let`: neither changes what is stated;
     - metadata annotations are transparent;
     - universe parameters are written by position (`p0`, `p1`, …), not by name; the number of parameters is
       part of the text; levels are written as built (`z`, `S(u)`, `M(u,v)`, `I(u,v)`), not normalised;
     - a free variable, a metavariable or a universe metavariable is an error (a compiled declaration has
       none), and the gate then reports that it could not inspect the claims;
     - names are written component by component (see `nm`), so two different names never give the same text.
   The text depends only on the declaration, so it is the same on every machine and operating system.

   Auxiliary declarations that Lean makes up (`match_1`, `_proof_3`, …) can be shared between declarations or
   renamed when an unrelated proof is edited. They are flagged `aux` here, and `tools/check.py` replaces each
   mention of one by the hash of its content, so that only what they say counts, not what they are called.

   An inductive type, the types defined together with it and their constructors mention one another. Each
   constant is reported with the name of its block (the first of those types; otherwise the constant itself),
   and `tools/check.py` hashes a block as one thing. Their recursors mention one another too, in their
   computation rules; a recursor is reported as depending on the types and constructors only, since Lean
   makes it from those and nothing else (its own text, rules included, is hashed like any other).

3. WHAT THE KERNEL DOES NOT STAND BEHIND. For every constant of this project:
     - `FLAG name module what [line column endLine endColumn]`, if it is `unsafe`; if it is `partial` (Lean
       compiles `partial def f` to an opaque constant `f`, whose value in the kernel is an arbitrary
       inhabitant of the type, and keeps the body that was written only for the compiler, as
       `f._unsafe_rec`: so nothing the kernel checks is about that body); or if it carries `implemented_by`
       or `extern` (compiled code runs something other than the definition the kernel has). Lean also keeps
       an `_unsafe_rec` copy of every ordinary recursive definition for the compiler; that is not `partial`,
       the kernel has the real definition, and it is not flagged. A constant that `initialize` fills in when
       the program starts is not flagged either (that is how a project registers a simp set or an option),
       but see the last sentence below. For a `partial` constant the line also says where Lean recorded
       that it was declared, when it recorded that: a deriving handler declares its `partial` helpers at the
       name of the class in the `deriving` clause, and `tools/check.py` looks at the source there to tell
       those from a `partial def` someone wrote.
     - with `SWEEP` in the request, `REST name module axiom…`, if anything beyond the three standard axioms
       is under it (`sorryAx` included), found as in 1. This is how a `sorry` in a declaration that no claim
       uses is seen, and an axiom of another library under a theorem that is not a claim. It follows every
       proof of the project, which on a large project takes several seconds; the flags above cost nothing.
   A constant that Lean made up for another one (`foo._proof_1`, `foo.match_1`) is reported under the name of
   the declaration it belongs to. An `unsafe` or `partial` constant of this project, and one that
   `initialize` fills in (in the kernel it is an opaque constant with an arbitrary value, like a `partial`
   one), also counts, under the claims that rest on it, as the pseudo-axiom `(unsafe-or-partial-definition)`.

Tied to the Lean version in `lean-toolchain`.
-/
import Lean

open Lean

namespace Facts

/-- `s` as part of one token: no white space, and none of the characters the formats here give a meaning to. -/
def esc (s : String) : String :=
  s.foldl (init := "") fun acc c =>
    if c == '\\' || c == '.' || c == '#' || c == '@' || c.toNat < 33 || c.toNat == 127 then
      acc ++ "\\" ++ String.ofList (Nat.toDigits 16 c.toNat) ++ ";"
    else acc.push c

/-- A name as one token: components joined by `.`, numeric components written `#n`. -/
def nm : Name → String
  | .anonymous => "#"
  | .str .anonymous s => esc s
  | .str p s => nm p ++ "." ++ esc s
  | .num .anonymous n => s!"#{n}"
  | .num p n => nm p ++ s!".#{n}"

def lvl (ps : List Name) : Level → Except String String
  | .zero => pure "z"
  | .succ u => do pure s!"S({← lvl ps u})"
  | .max u v => do pure s!"M({← lvl ps u},{← lvl ps v})"
  | .imax u v => do pure s!"I({← lvl ps u},{← lvl ps v})"
  | .param n => match ps.findIdx? (· == n) with
    | some i => pure s!"p{i}"
    | none => throw s!"universe parameter {n} is not declared"
  | .mvar _ => throw "universe metavariable"

/-- The canonical text of `roots` (see the top of this file). No recursion: terms can be very deep. -/
def termText (ps : List Name) (roots : Array Expr) : Except String String := do
  let mut ids : Std.HashMap Expr Nat := {}      -- a term → its number (`==` on terms ignores binder names and info)
  let mut recs : Std.HashMap String Nat := {}   -- a record → its number
  let mut out := ""
  let mut stack : Array (Expr × Bool) := roots.reverse.map (·, false)
  while !stack.isEmpty do
    let (e, ready) := stack.back!
    stack := stack.pop
    if ids.contains e then continue
    let kids := match e with
      | .app f a => #[f, a]
      | .lam _ t b _ | .forallE _ t b _ => #[t, b]
      | .letE _ t v b _ => #[t, v, b]
      | .mdata _ b | .proj _ _ b => #[b]
      | _ => #[]
    if !ready && kids.any (!ids.contains ·) then
      stack := stack.push (e, true)
      for k in kids.reverse do stack := stack.push (k, false)
      continue
    if let .mdata _ b := e then
      ids := ids.insert e ids[b]!
      continue
    let r ← match e with
      | .bvar i => pure s!"B {i}"
      | .sort u => do pure s!"S {← lvl ps u}"
      | .const n us => do pure <| (← us.mapM (lvl ps)).foldl (· ++ " " ++ ·) s!"C @{nm n}"
      | .app f a => pure s!"A {ids[f]!} {ids[a]!}"
      | .lam _ t b _ => pure s!"L {ids[t]!} {ids[b]!}"
      | .forallE _ t b _ => pure s!"P {ids[t]!} {ids[b]!}"
      | .letE _ t v b _ => pure s!"Z {ids[t]!} {ids[v]!} {ids[b]!}"
      | .lit (.natVal n) => pure s!"N {n}"
      | .lit (.strVal v) => pure s!"T \"{esc v}"
      | .proj n i b => pure s!"J @{nm n} {i} {ids[b]!}"
      | _ => throw "a free variable or a metavariable in a compiled declaration"
    match recs[r]? with
    | some i => ids := ids.insert e i
    | none =>
      let i := recs.size
      recs := recs.insert r i
      out := out ++ r ++ " ; "
      ids := ids.insert e i
  return roots.foldl (fun s e => s ++ s!" {ids[e]!}") (out ++ "R")

def names (ns : List Name) : String := ns.foldl (fun s n => s ++ " @" ++ nm n) ""

/-- For a structure: the definitions Lean made for its fields' default values and for the tactics that fill
fields in (`S.f._default`, `S.f._inherited_default`, `S.f._autoParam`), each with the field it is for. Inherited
fields are included: a structure can give a new default to a field of a parent. Empty for anything else. -/
def fieldFns (env : Environment) (structName : Name) : Array (Name × Name) := Id.run do
  if !isStructure env structName then return #[]
  let mut out := #[]
  for f in getStructureFieldsFlattened env structName do
    for fn in [getEffectiveDefaultFnForField? env structName f, getAutoParamFnForField? env structName f] do
      if let some fn := fn then out := out.push (f, fn)
  return out

/-- What makes a structure more than its constructor: the names of its fields, in order, and the definitions
of `fieldFns`. Empty for anything else. -/
def structText (env : Environment) (structName : Name) : String :=
  if !isStructure env structName then "" else
    (fieldFns env structName).foldl (fun s (f, fn) => s ++ s!" @{nm f} @{nm fn}")
      (s!" fields{names (getStructureFields env structName).toList} filled")

/-- The canonical text of a declaration: its kind, what the kernel records about it, and its terms. A theorem's
proof is left out on purpose. -/
def declText (env : Environment) (ci : ConstantInfo) : Except String String := do
  let (head, roots) := match ci with
    | .thmInfo v => ("thm", #[v.type])
    | .defnInfo v => (s!"def {if v.safety matches DefinitionSafety.safe then "safe" else "unsafe-or-partial"}", #[v.type, v.value])
    | .opaqueInfo v => (s!"opaque {v.isUnsafe}", #[v.type, v.value])
    | .axiomInfo v => ("axiom", #[v.type])
    | .quotInfo v => ("quot", #[v.type])
    | .inductInfo v =>
      (s!"induct {v.numParams} {v.numIndices} all{names v.all} ctors{names v.ctors}{structText env v.name}", #[v.type])
    | .ctorInfo v => (s!"ctor @{nm v.induct} {v.cidx} {v.numParams} {v.numFields}", #[v.type])
    | .recInfo v =>
      (s!"rec {v.numParams} {v.numIndices} {v.numMotives} {v.numMinors} {v.k} all{names v.all} rules"
        ++ v.rules.foldl (fun s (r : RecursorRule) => s ++ s!" @{nm r.ctor} {r.nfields}") "",
        v.rules.foldl (fun a (r : RecursorRule) => a.push r.rhs) #[v.type])
  return s!"{head} {ci.levelParams.length} ; {← termText ci.levelParams roots}"

def kind : ConstantInfo → String
  | .thmInfo _ => "thm" | .defnInfo _ => "def" | .opaqueInfo _ => "opaque" | .axiomInfo _ => "axiom"
  | .quotInfo _ => "quot" | .inductInfo _ => "induct" | .ctorInfo _ => "ctor" | .recInfo _ => "rec"

/-- Every constant `e` mentions. `Expr.getUsedConstants` leaves out the structure named by a projection. -/
def consts (e : Expr) : Array Name := Id.run do
  let mut out := e.getUsedConstants
  if (e.find? (·.isProj)).isNone then return out
  let mut seen : Std.HashSet Expr := {}
  let mut stack := #[e]
  while !stack.isEmpty do
    let e := stack.back!
    stack := stack.pop
    if seen.contains e then continue
    seen := seen.insert e
    match e with
    | .app f a => stack := (stack.push f).push a
    | .lam _ t b _ | .forallE _ t b _ => stack := (stack.push t).push b
    | .letE _ t v b _ => stack := ((stack.push t).push v).push b
    | .mdata _ b => stack := stack.push b
    | .proj n _ b => out := out.push n; stack := stack.push b
    | _ => pure ()
  return out

/-- The declarations defined together with `n`, itself included: the types of a `mutual` block of inductive
types, the definitions of a `mutual` block of definitions. (Lean records the list with each of them; it is
taken only where every one of them records the same. Definitions marked `unsafe` are left apart: they can name
one another in their terms, which `tools/check.py` reports.) -/
def together (env : Environment) (n : Name) : List Name :=
  let same (all : List Name) (m : Name) : Bool := match env.find? m with
    | some (.defnInfo w) => w.all == all && (w.safety matches DefinitionSafety.safe)
    | _ => false
  match env.find? n with
  | some (.inductInfo v) => v.all
  | some (.defnInfo v) => if v.all.contains n && v.all.all (same v.all) then v.all else [n]
  | _ => [n]

/-- What a declaration mentions. With `proofs := false` a theorem's proof is not followed. A definition of a
`mutual` block mentions the others of the block (see `block`). -/
def mentions (env : Environment) (ci : ConstantInfo) (proofs : Bool) : Array Name :=
  match ci with
  | .thmInfo v => if proofs then consts v.type ++ consts v.value else consts v.type
  | .defnInfo v => consts v.type ++ consts v.value ++ (together env v.name).toArray
  | .opaqueInfo v => consts v.type ++ consts v.value
  | .inductInfo v => consts v.type ++ v.all.toArray ++ v.ctors.toArray ++ (fieldFns env v.name).map (·.2)
  | .ctorInfo v => (consts v.type).push v.induct
  | .recInfo v => v.rules.foldl (fun a (r : RecursorRule) => a ++ consts r.rhs) (consts v.type ++ v.all.toArray)
  | _ => consts ci.type

/-! ### Axioms -/

/-- The axioms under each constant already visited, as a set of bits over `axioms`. -/
structure Axioms where
  bits : Std.HashMap Name Nat := {}
  axioms : Array Name := #[]
  /-- For each module that is not this project's: the axiom lists Lean recorded in its compiled file. -/
  recorded : Std.HashMap Nat (Array (Name × Array Name)) := {}
  /-- Which modules those are (none: every proof is followed, in Mathlib too). -/
  outside : Array Bool := #[]
  /-- Which modules are this project's. -/
  mine : Array Bool := #[]
  /-- How many declarations had their own terms followed here. -/
  followed : Nat := 0

/-- The Lean version whose compiled files `recordedAxioms` knows how to read. -/
def knownLean : String := "4.35.0"

/-- When Lean compiles a module it records, for each declaration the module exports, the axioms under it (this
is what `#print axioms` reads; `Lean/Util/CollectAxioms.lean`, `exportedAxiomsExt`). The lists of module `i`,
sorted by name; empty if there are none. The data is read as that file writes it in Lean `knownLean`. -/
unsafe def recordedAxiomsImpl (env : Environment) (i : Nat) : Array (Name × Array Name) :=
  match env.header.moduleData[i]!.entries.find? fun (ext, _) => ext.getString! == "exportedAxiomsExt" with
  | some (_, entries) => unsafeCast entries
  | none => #[]

@[implemented_by recordedAxiomsImpl]
opaque recordedAxioms (env : Environment) (i : Nat) : Array (Name × Array Name)

/-- A pseudo-axiom: the constant is `unsafe`, `partial` or filled in by `initialize`, so the kernel has not
checked that it means anything, or holds only an arbitrary value for it. -/
def unsafeMark : Name := `«(unsafe-or-partial-definition)»

/-- Whether `ci` is what `partial def` leaves in the kernel: an opaque constant beside which the written body is
kept, for the compiler only, as `…._unsafe_rec`. -/
def isPartialDef (env : Environment) (ci : ConstantInfo) : Bool :=
  match ci with
  | .opaqueInfo v => !v.isUnsafe && env.contains (Compiler.mkUnsafeRecName v.name)
  | _ => false

/-- Why the kernel does not stand behind the constant `ci` of this project, if it does not (see 3 at the top). -/
def flags (env : Environment) (ci : ConstantInfo) : List String :=
  let n := ci.name
  -- The copy of a recursive definition that Lean keeps for the compiler is not a `partial def`, unless the
  -- constant it is a copy of is missing or is the opaque constant of a `partial def` (flagged itself).
  let copy := match Compiler.isUnsafeRecName? n with
    | some base => env.contains base
    | none => false
  (if ci.isUnsafe then ["unsafe"] else [])
  ++ (if isPartialDef env ci || (ci.isPartial && !copy) then ["partial"] else [])
  ++ (if (Compiler.getImplementedBy? env n).isSome then ["implemented_by"] else [])
  ++ (if isExtern env n then ["extern"] else [])

def Axioms.bit (s : Axioms) (ax : Name) : Axioms × Nat :=
  match s.axioms.idxOf? ax with
  | some i => (s, 1 <<< i)
  | none => ({ s with axioms := s.axioms.push ax }, 1 <<< s.axioms.size)

def Axioms.list (s : Axioms) (b : Nat) : String := Id.run do
  let mut out := ""
  for h : i in [0:s.axioms.size] do
    if b.testBit i then out := out ++ " " ++ nm s.axioms[i]
  return out

/-- An inductive type, the types defined together with it and all their constructors mention one another, so
they are visited as one block, under the name of the first type. So are the definitions of a `mutual` block:
Lean compiles each into a term that does not name the others (it is built from helpers of Lean's making), but
the text each is written out in does (`| .succ b => sizeB b + 1`), and a reader needs them all. Everything else
stands for itself. -/
def block (env : Environment) (n : Name) : Name :=
  match env.find? n with
  | some (.ctorInfo v) => (together env v.induct).headD v.induct
  | _ => (together env n).headD n

/-- The members of the block named `b`, and everything they mention. -/
def blockMentions (env : Environment) (b : Name) : Array ConstantInfo × Array Name :=
  let members := match env.find? b with
    | some (.inductInfo v) => v.all.foldl (init := #[]) fun acc t => match env.find? t with
      | some (ti@(.inductInfo tv)) => tv.ctors.foldl (fun acc c => acc ++ (env.find? c).toArray) (acc.push ti)
      | _ => acc
    | some _ => (together env b).foldl (fun acc m => acc ++ (env.find? m).toArray) #[]
    | none => #[]
  (members, members.foldl (fun out m => out ++ mentions env m (proofs := true)) #[])

/-- The axioms under `root`, visiting each constant once across all calls. No recursion: chains of
dependencies in Mathlib are thousands of constants long. The work per mention is one look-up. -/
def Axioms.under (env : Environment) (s : Axioms) (root : Name) : Axioms × Nat := Id.run do
  if let some bits := s.bits[root]? then return (s, bits)
  -- Take `s` apart, so that its tables are updated in place and not copied.
  let { bits := done, axioms, recorded, outside, mine, followed } := s
  let mut done := done                      -- finished constants (every member of a finished block)
  let mut axioms := axioms
  let mut recorded := recorded
  let mut followed := followed
  let mut active : Std.HashSet Name := {}   -- blocks being walked
  let mut stack : Array (Array Name × Array Name × Nat × Nat) := #[]     -- of the blocks above the current one
  -- The current block: its members' names, what it mentions, which of those comes next, the bits so far.
  let mut names : Array Name := #[]
  let mut kids : Array Name := #[]
  let mut i := 0
  let mut bits := 0
  let mut next := some (block env root)
  while true do
    if let some b := next then
      -- Start on block `b`: its own bits (if it is an axiom, or unsafe), then everything it mentions.
      next := none
      active := active.insert b
      followed := followed + 1
      let (members, mentioned) := blockMentions env b
      names := members.map (·.name)
      kids := mentioned
      i := 0
      bits := 0
      for m in members do
        let own := ((env.getModuleIdxFor? m.name).map (mine.getD ·.toNat false)).getD false
        let mark := match m with
          | .axiomInfo _ => some m.name
          | _ => if m.isUnsafe || m.isPartial || (own && (isPartialDef env m || hasInitAttr env m.name))
                 then some unsafeMark else none
        if let some ax := mark then
          let j ← match axioms.idxOf? ax with
            | some j => pure j
            | none => axioms := axioms.push ax; pure (axioms.size - 1)
          bits := bits ||| (1 <<< j)
    else if h : i < kids.size then
      let k := kids[i]
      i := i + 1
      if let some under := done[k]? then bits := bits ||| under
      else
        -- A declaration of Mathlib or of Lean's core: take the list Lean recorded for it, if there is one.
        if let some m := (env.getModuleIdxFor? k).map (·.toNat) then
          if outside.getD m false then
            if !recorded.contains m then recorded := recorded.insert m (recordedAxioms env m)
            if let some (_, list) := recorded[m]!.binSearch (k, #[]) (fun a b => Name.quickLt a.1 b.1) then
              let mut under := 0
              for ax in list do
                let j ← match axioms.idxOf? ax with
                  | some j => pure j
                  | none => axioms := axioms.push ax; pure (axioms.size - 1)
                under := under ||| (1 <<< j)
              done := done.insert k under
              bits := bits ||| under
              continue
        let b := block env k
        -- Already being walked: itself, or a cycle, which only unsafe or partial definitions have (marked above).
        unless active.contains b do
          stack := stack.push (names, kids, i, bits)
          next := some b
    else
      for n in names do done := done.insert n bits
      if stack.isEmpty then return ({ bits := done, axioms, recorded, outside, mine, followed }, bits)
      let (names', kids', i', bits') := stack.back!
      stack := stack.pop
      names := names'; kids := kids'; i := i'; bits := bits' ||| bits
  return ({ bits := done, axioms, recorded, outside, mine, followed }, 0)

end Facts

open Facts in
def main (args : List String) : IO UInt32 := do
  let [request] := args | throw <| IO.userError "usage: lake env lean --run tools/Facts.lean <request file>"
  let lines ← IO.FS.lines request
  let asked (word : String) := lines.filterMap fun l => (l.dropPrefix? (word ++ " ")).map (·.toString)
  initSearchPath (← findSysroot)
  let env ← importModules ((asked "IMPORT").map fun m => { module := m.toName }) {} (trustLevel := 0)
  let mods := env.header.moduleNames
  -- This project's modules: those whose compiled file, the one Lean really loads, is inside this folder and
  -- is not a downloaded package. Each is reported with that file and with what it imports.
  let root := (← IO.FS.realPath ".").toString ++ System.FilePath.pathSeparator.toString
  let packages := root ++ (".lake" / "packages" : System.FilePath).toString ++ System.FilePath.pathSeparator.toString
  let mut ours : Array Bool := #[]
  for h : i in [0:mods.size] do
    let file := (← IO.FS.realPath (← findOLean mods[i])).toString
    let mine := file.startsWith root && !file.startsWith packages
    ours := ours.push mine
    if mine then
      IO.println <| env.header.moduleData[i]!.imports.foldl (fun s m => s ++ " " ++ nm m.module) s!"MODULE {nm mods[i]}"
      IO.println s!"OLEAN {nm mods[i]} {file.drop root.length}"
  let moduleOf (n : Name) : Option Nat := (env.getModuleIdxFor? n).map (·.toNat)
  let isOurs (n : Name) : Bool := (moduleOf n).any (ours[·]!)
  let moduleName (n : Name) : String := match moduleOf n with | some i => nm mods[i]! | none => "#"
  let mut ownNames : Array (Name × Nat) := #[]
  for h : i in [0:mods.size] do
    if ours[i]! then
      for n in env.header.moduleData[i]!.constNames do ownNames := ownNames.push (n, i)

  -- The claims. A name is looked up as written; one that needs «» is found by how Lean prints it; and a
  -- declaration that is private to its file (`private`, or not `public` in a `module` file) by the name it
  -- was given there, provided only one declaration of the project has that name.
  let mut claims : Array (Option Name) := #[]
  for c in asked "CLAIM" do
    if env.contains c.toName then claims := claims.push c.toName
    else if let some (n, _) := ownNames.find? fun (n, _) => n.toString == c then claims := claims.push n
    else
      let found := ownNames.filter fun (n, _) =>
        isPrivateName n && ((privateToUserName n).toString == c || privateToUserName n == c.toName)
      claims := claims.push <| if found.size == 1 then some found[0]!.1 else none

  -- Fingerprint material: each constant of this project that a claim's statement depends on, once.
  let mut todo := claims.filterMap id
  let mut seen : NameSet := {}
  while !todo.isEmpty do
    let n := todo.back!
    todo := todo.pop
    if seen.contains n then continue
    seen := seen.insert n
    let some ci := env.find? n | throw <| IO.userError s!"{n} is mentioned but not declared"
    let mut deps : Array Name := #[]
    -- (The recursors of types that are defined together, or through one another as in `List Tree`, mention
    -- each other in their computation rules, in a circle. Lean makes each of them from the types alone, so a
    -- recursor is followed to those types and not to the other recursors.)
    let isRec (d : Name) : Bool := (env.find? d).any (· matches .recInfo _)
    for d in mentions env ci (proofs := false) do
      if d != n && isOurs d && !deps.contains d && !(ci matches .recInfo _ && isRec d) then deps := deps.push d
    let aux := (ci matches .thmInfo _ | .defnInfo _) && (privateToUserName n).isInternalDetail
    match declText env ci with
    | .ok text =>
      IO.println <| deps.foldl (fun s d => s ++ " " ++ nm d)
        s!"CONST {nm n} {kind ci} {if aux then 1 else 0} {nm (block env n)} {deps.size}" ++ " " ++ text
    | .error e => throw <| IO.userError s!"cannot write down {n}: {e}"
    todo := todo ++ deps

  -- Axioms.
  let recordedOK := !lines.contains "FOLLOW-EVERY-PROOF" && Lean.versionString == knownLean
  let mut ax : Axioms := { outside := if recordedOK then ours.map (!·) else #[], mine := ours }
  for h : i in [0:claims.size] do
    match claims[i] with
    | none => IO.println s!"CLAIM {i} MISSING"
    | some n =>
      let (ax', bits) := ax.under env n
      ax := ax'
      IO.println s!"CLAIM {i} {nm n} {(env.find? n).elim "?" kind} {moduleName n}{ax.list bits}"
  let listed (n : Name) : Bool := !(privateToUserName n).isInternalDetail
  if lines.contains "DECLS" then
    for (n, i) in ownNames do
      let some ci := env.find? n | continue
      if listed n && (ci matches .thmInfo _ | .defnInfo _ | .opaqueInfo _) then
        let (ax', bits) := ax.under env n
        ax := ax'
        IO.println s!"DECL {nm n} {nm mods[i]!} {kind ci}{ax.list bits}"
  if lines.contains "TODO" then
    -- Every declaration with a `sorry` of its own. A `sorry` in an auxiliary declaration (a proof nested in a
    -- definition, say) counts for the declaration it belongs to.
    let mut owners : NameSet := {}
    for (n, _) in ownNames do
      let some ci := env.find? n | continue
      if (mentions env ci (proofs := true)).contains ``sorryAx then
        let mut o := n
        while !listed o && !o.isAnonymous do o := o.getPrefix
        if isOurs o then owners := owners.insert o
    let (ax', sorryBit) := ax.bit ``sorryAx
    ax := ax'
    for n in owners do
      let some ci := env.find? n | continue
      -- WAITING: its statement mentions something of this project that is not proved yet.
      let mut waiting := ""
      for c in consts ci.type do
        if c != n && isOurs c then
          let (ax', bits) := ax.under env c
          ax := ax'
          if bits &&& sorryBit != 0 then waiting := waiting ++ " " ++ nm c
      IO.println s!"TODO {nm n} {moduleName n}{waiting}"
  -- An axiom declared in this project is never one of Lean's standard axioms, whatever it is called.
  for (n, i) in ownNames do
    if let some (.axiomInfo _) := env.find? n then IO.println s!"OWNAXIOM {nm n} {nm mods[i]!}"
  -- What the kernel does not stand behind (3 at the top), for every constant of this project, each line once.
  -- A constant of Lean's making is reported under the declaration it belongs to.
  let owner (n : Name) : Name := Id.run do
    let mut o := n
    while !listed o && !o.isAnonymous do o := o.getPrefix
    return if isOurs o then o else n
  let standard : Array Name := #[``propext, ``Classical.choice, ``Quot.sound]
  let sweep := lines.contains "SWEEP"
  let mut said : Std.HashSet String := {}
  for (n, _) in ownNames do
    let some ci := env.find? n | continue
    -- (The copy of a recursive definition that Lean keeps for the compiler says nothing the definition does not.)
    if let some base := Compiler.isUnsafeRecName? n then
      if env.contains base && (flags env ci).isEmpty then continue
    let o := owner n
    for what in flags env ci do
      -- For a `partial` constant, also where Lean recorded that it was declared (line, column, end line, end
      -- column; lines from 1, columns from 0, in characters). `tools/check.py` reads the source there.
      let place := match (if what == "partial" then declRangeExt.find? (level := .server) env n else none) with
        | some r => s!" {r.range.pos.line} {r.range.pos.column} {r.range.endPos.line} {r.range.endPos.column}"
        | none => ""
      let line := s!"FLAG {nm o} {moduleName o} {what}{place}"
      if !said.contains line then
        said := said.insert line
        IO.println line
    if !sweep then continue
    let (ax', bits) := ax.under env n
    ax := ax'
    let mut beyond := 0
    for h : j in [0:ax.axioms.size] do
      if bits.testBit j && !standard.contains ax.axioms[j] then beyond := beyond ||| (1 <<< j)
    if beyond != 0 then
      let line := s!"REST {nm o} {moduleName o}{ax.list beyond}"
      if !said.contains line then
        said := said.insert line
        IO.println line
  IO.println s!"FOLLOWED {ax.followed}"
  IO.println "DONE"
  return 0
