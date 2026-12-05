/-
What Lean itself has for a statement, written out for a reader:  lake env lean --run tools/Text.lean <request file>

`tools/check.py --translate` writes the request and reads the answer; nobody runs this by hand. The request
names the declarations to write out, lowest first (`PRINT name`, in the spelling `tools/Facts.lean` uses for
names): the claims that are to be translated back into plain mathematics and every definition of this project
under them, the same set that a claim's fingerprint covers. It also names two files to write:

  ANON path   every declaration with each name this project chose replaced by a neutral placeholder
              (`Def3`, `Structure5`, `Structure5.field2`, `Thm9`): the text a translator gets, who must
              not be guided by the names.
  REAL path   the same text with the project's own names.

Everything is printed from the compiled declarations, not from the source files: what is shown is the term
the kernel checked, after Lean filled in implicit arguments, coercions, instances, `variable`s and
auto-bound names. Docstrings, comments and the notation this project defined are not part of a compiled
term and so cannot appear; what this project told Lean about printing is switched off (below). Notation of
Lean's core and Mathlib is used as usual.

How each kind of declaration is written:
  theorem      `theorem NAME : <its statement, as one formula>` (never its proof)
  definition   `def NAME : <type> :=` and its value (`instance` if it is registered as an instance); for a
               definition by recursion, the equation Lean proved for it in place of the compiled value
  structure    its parameters and its fields with their types, in order (`class` if it is a class)
  inductive    its type and each constructor with its type
  opaque       its type, and a line saying that Lean knows nothing else about it
Under a declaration, a line that begins with `--` says what the printed text cannot show: which declarations
of this project fill implicit and instance arguments, which Lean does not print, and at which universe level
a declaration is used when no argument shows it.
A structure's projection functions, constructors, recursors and the auxiliary declarations Lean makes up are
not written out separately: they are shown where they are used, under a name derived from their parent's.

Three things are done to a term before it is printed, in both texts:
  instances    Lean does not print instance arguments. That is only safe where the argument is the one a
               reader would assume: the one instance resolution finds at that place. Every other one (the
               metric of an outer binder where an inner one is in scope, an instance that an `open scoped`
               supplied) is printed in full, with `@`. Otherwise `dist x y = dist x y` can be a statement
               about two different metrics.
  proofs       A proof inside a term is printed as `(⋯ : statement)`. Lean stores some of them as auxiliary
               theorems (`foo._proof_1`), which it would print by that name: those are wrapped so that their
               statements are printed as well.
  notation     Notation and pretty-printing rules that this project's files define are switched off, also
               where they are for a Mathlib function: they carry the paper's names for things.

In the ANON text a project constant is shown as a free variable carrying the placeholder as its name, so the
pretty-printer cannot fall back on the real name or on project notation. The name of a bound variable is
kept if it is at most two characters long (`n`, `x`, `ε`, `hx`) and replaced by `a1`, `a2`, … otherwise,
because a longer one can say what the thing is meant to be. Then the finished text is searched for every
real name as a whole word: one that Lean printed all the same (in the patterns of a `match`) is replaced
there. Last, the text is searched for the name of every declaration in the project's files, written out or
not; one that shows is reported as `LEAK name`, on which `tools/check.py` writes nothing.

On standard output: `NAME <placeholder> <kind> <name as Facts.lean writes it> <name as Lean prints it>` for
every declaration that got a placeholder, `ITEM <placeholder>` for those written out (in order), `LEAK <name>`
as above, then `DONE`.

Tied to the Lean version in `lean-toolchain`.
-/
import Lean

open Lean Meta

namespace Text

/-- Undo `Facts.esc`. -/
def unesc (s : String) : String := Id.run do
  let mut out := ""
  let mut hex : Option String := none
  for c in s.toList do
    match hex with
    | some h =>
      if c == ';' then
        let n := h.foldl (fun n d => 16 * n + (if d.isDigit then d.toNat - '0'.toNat else d.toLower.toNat - 'a'.toNat + 10)) 0
        out := out.push (Char.ofNat n)
        hex := none
      else hex := some (h.push c)
    | none => if c == '\\' then hex := some "" else out := out.push c
  return out

/-- Undo `Facts.nm`. -/
def unnm (s : String) : Name :=
  if s == "#" then .anonymous else
    (s.splitOn ".").foldl (init := Name.anonymous) fun n part =>
      if part.startsWith "#" then .num n (part.drop 1).toNat! else .str n (unesc part)

def options : Options := ({} : Options)
  |>.setBool `pp.fullNames true
  |>.setBool `pp.coercions.types true
  |>.setBool `pp.numericTypes true
  |>.setBool `pp.funBinderTypes true
  |>.setBool `pp.letVarTypes true
  |>.setBool `pp.proofs.withType true
  |>.setBool `pp.fieldNotation.generalized false
  |>.setBool `pp.unicode.fun true
  |>.setBool `pp.deepTerms true
  |>.set `pp.maxSteps (10000000 : Nat)

structure Ctx where
  /-- The placeholder of each declaration of this project that is written out or named after one that is. -/
  names : Std.HashMap Name Name
  /-- Whether the placeholders are printed in place of the names (and the fields of structures likewise). -/
  anon : Bool
  /-- The first components of the names of the project's modules (`Papers`, `Library`, `vendor`). -/
  roots : Array Name

abbrev M := ReaderT Ctx MetaM

/-- Whether a bound variable keeps its name in the anonymous text: one or two letters, then digits, primes
or subscripts (`x`, `μ`, `hf`, `n'`, `a₁`). A longer name is the formalizer's description of the thing
(`h_smooth`, `sobolevNorm`) and would guide the translator. -/
def shortName (n : Name) : Bool :=
  -- (a name with macro scopes, `kids✝`, is printed without them: the name of a constructor's argument, say)
  match n.eraseMacroScopes with
  | .str .anonymous s =>
    let letters := s.toList.takeWhile fun c => c.isAlpha || (c.toNat > 127 && !(0x2080 ≤ c.toNat && c.toNat ≤ 0x209c))
    letters.length ≤ 2 && letters.length > 0 && (s.toList.drop letters.length).all fun c =>
      c.isDigit || c == '\'' || c == '_' || (0x2080 ≤ c.toNat && c.toNat ≤ 0x209c)
  | .anonymous => true
  | _ => false

/-- `e` without the wrappers that only say how an argument may be left out: `autoParam p tactic` is `p` and
`optParam α default` is `α`. They change nothing in what a statement says, and the tactic is a declaration of
this project that would be shown by name. -/
partial def plain (e : Expr) : Expr :=
  e.replace fun e =>
    if e.isAppOfArity ``autoParam 2 || e.isAppOfArity ``optParam 2 then some (plain e.appFn!.appArg!) else none

/-- `e` with every bound variable whose name is not a `shortName` renamed `a1`, `a2`, … in the order met. -/
def renameBinders (e : Expr) : CoreM Expr := do
  let fresh (n : Name) : StateT (Std.HashMap Name Name) CoreM Name := do
    if shortName n then return n
    if let some m := (← get)[n]? then return m
    let m := Name.mkSimple s!"a{(← get).size + 1}"
    modify (·.insert n m)
    return m
  -- (on the way down, so that the numbers come in the order in which the text is read)
  let (e, _) ← (Core.transform (m := StateT (Std.HashMap Name Name) CoreM) e (pre := fun e => do
    match e with
    | .lam n t b bi => return .continue (some (.lam (← fresh n) t b bi))
    | .forallE n t b bi => return .continue (some (.forallE (← fresh n) t b bi))
    | .letE n t v b nd => return .continue (some (.letE (← fresh n) t v b nd))
    | _ => return .continue)).run {}
  return e

/-- Whether `c` can be part of a name, so that a name next to it is part of a longer one. -/
def nameChar (c : Char) : Bool :=
  c.isAlphanum || c == '_' || c == '\'' || c == '.' || c == '«' || c == '»' || c == '!' || c == '?' || c == '✝' ||
    isLetterLike c || isSubScriptAlnum c

/-- `text` with every occurrence of `word` that stands by itself replaced by `by_`; and whether there was one. -/
def replaceWord' (text word by_ : String) : String × Bool := Id.run do
  if word.isEmpty then return (text, false)
  let parts := text.splitOn word
  let mut out := parts.head!
  let mut found := false
  for part in parts.tail! do
    let alone := (out.isEmpty || !nameChar out.back) && (part.isEmpty || !nameChar part.front)
    found := found || alone
    out := out ++ (if alone then by_ else word) ++ part
  return (out, found)

def replaceWord (text word by_ : String) : String := (replaceWord' text word by_).1

/-- The words of `text` that can be names: its longest runs of `nameChar`s. -/
def words (text : String) : Array String := Id.run do
  let mut out := #[]
  let mut word := ""
  for c in text.toList do
    if nameChar c then word := word.push c
    else if !word.isEmpty then
      out := out.push word
      word := ""
  return if word.isEmpty then out else out.push word
def hasWord (text word : String) : Bool := (replaceWord' text word word).2

/-- Whether `c` is a theorem Lean made up to hold a proof that stands inside a term (`foo._proof_1`): a
theorem of the project's own files, or one with an internal name, that is not written out by itself. -/
def auxProof (ctx : Ctx) (env : Environment) (c : Name) : Bool :=
  !ctx.names.contains c && (env.find? c).any (· matches .thmInfo _) &&
    (c.isInternalDetail || (env.getModuleIdxFor? c).any fun i => ctx.roots.contains env.header.moduleNames[i.toNat]!.getRoot)

/-- `e` with every such theorem `c` replaced by `@id (its statement) c`: the same proof, but no longer a bare
name, so that it is printed as `(⋯ : statement)` like any other proof. -/
def wrapProofs (ctx : Ctx) (env : Environment) (e : Expr) : Expr :=
  e.replace fun
    | .const c us =>
      if auxProof ctx env c then
        (env.find? c).map fun ci => mkApp2 (.const ``id [Level.zero]) (ci.type.instantiateLevelParams ci.levelParams us) (.const c us)
      else none
    | _ => none

def explicitly (e : Expr) : Expr := .mdata (KVMap.empty.insert `pp.explicit (.ofBool true)) e

/-- Whether the instance argument `a` is the one a reader assumes: the one instance resolution finds for its
type, here, with nothing opened. An instance of `Decidable` always passes: which one an `if` uses does not
change its value, and Lean's own choice (`Classical.propDecidable` under `open Classical`) says nothing. -/
def expected (a : Expr) : MetaM Bool := do
  try
    let type ← inferType a
    if ← forallTelescopeReducing type fun _ body => return body.getAppFn.isConstOf ``Decidable then return true
    let some found ← synthInstance? type | return false
    withNewMCtxDepth <| isDefEq found a
  catch _ => return false

mutual
/-- `e` with every application marked that has an instance argument other than the `expected` one: it is
printed with all its arguments, and the instance in full. The term is walked with its binders opened, so that
"the instance in scope" means what it meant when the term was elaborated. Proofs are not looked into (they
are not printed), and neither are the instance arguments that are as expected. -/
partial def markInstances (e : Expr) : MetaM Expr := do
  match e with
  | .forallE n t b bi =>
    let t ← markInstances t
    withLocalDecl n bi t fun x => return .forallE n t ((← markInstances (b.instantiate1 x)).abstract #[x]) bi
  | .lam n t b bi =>
    let t ← markInstances t
    withLocalDecl n bi t fun x => return .lam n t ((← markInstances (b.instantiate1 x)).abstract #[x]) bi
  | .letE n t v b nd =>
    let t ← markInstances t
    let v ← markInstances v
    withLetDecl n t v fun x => return .letE n t v ((← markInstances (b.instantiate1 x)).abstract #[x]) nd
  | .mdata d b => return .mdata d (← markInstances b)
  | .proj s i b => return .proj s i (← markInstances b)
  | .app .. =>
    if (← try isProof e catch _ => pure false) then return e
    let f := e.getAppFn
    let args := e.getAppArgs
    let infos ← try pure (← getFunInfoNArgs f args.size).paramInfo catch _ => pure #[]
    let mut odd := false
    let mut out := #[]
    for h : i in [0:args.size] do
      if infos[i]?.any (·.isInstImplicit) then
        if ← expected args[i] then out := out.push args[i]
        else
          odd := true
          out := out.push (← inFull args[i])
      else out := out.push (← markInstances args[i])
    let e := mkAppN (← markInstances f) out
    return if odd then explicitly e else e
  | _ => return e

/-- An instance that is to be printed in full: the applications along its instance arguments are marked to be
printed with all their arguments (`@PseudoMetricSpace.toDist X (@MetricSpace.toPseudoMetricSpace X m)`); its
other arguments are printed as usual. -/
partial def inFull (e : Expr) : MetaM Expr := do
  match e with
  | .mdata d b => return .mdata d (← inFull b)
  | .app .. =>
    let f := e.getAppFn
    let args := e.getAppArgs
    let infos ← try pure (← getFunInfoNArgs f args.size).paramInfo catch _ => pure #[]
    let mut out := #[]
    for h : i in [0:args.size] do
      out := out.push (← if infos[i]?.any (·.isInstImplicit) then inFull args[i] else markInstances args[i])
    return explicitly (mkAppN f out)
  | _ => markInstances e
end

/-- What is done to every term before it is printed, in both texts (see the head of this file). -/
def prepare (e : Expr) : M Expr := do
  let ctx ← read
  let e ← withLCtx {} {} <| markInstances e
  return wrapProofs ctx (← getEnv) (plain e)

/-- The declarations of this project that `e` mentions, each with the universe levels it is used at, added
to `init`. -/
def occurrences (e : Expr) (init : Array (Name × List Level) := #[]) : M (Array (Name × List Level)) := do
  let names := (← read).names
  let (_, found) ← (Core.transform (m := StateT (Array (Name × List Level)) CoreM) e (pre := fun e => do
    if let .const n us := e then
      if names.contains n && !(← get).contains (n, us) then modify (·.push (n, us))
    return .continue)).run init
  return found

/-- `occ` and everything of this project that the types of what is found mention, lowest first, each with its
type. (No declaration is mentioned in its own type, so this ends; `seen` guards it all the same.) -/
partial def closure (occ : Name × List Level) :
    StateT (Array (Name × List Level) × Array ((Name × List Level) × Expr)) M Unit := do
  if (← get).1.contains occ then return
  modify fun (seen, out) => (seen.push occ, out)
  let ctx ← read
  let ci ← getConstInfo occ.1
  let type := wrapProofs ctx (← getEnv) (plain (ci.type.instantiateLevelParams ci.levelParams occ.2))
  for o in ← occurrences type do closure o
  modify fun (seen, out) => (seen, out.push (occ, type))

/-- Run `k` with a way to turn each of the terms `es` into the one that is shown, and with the declarations
of this project that they mention. With placeholders, every such constant becomes a free variable named by
its placeholder, and long names of bound variables are replaced. The free variable's type is the constant's
with the same replacements made in it: Lean prints from it the statement of a proof (`(⋯ : statement)`) and
the type of a coercion, and nothing of the real names may come back that way. -/
def withPlaceholders {α} (es : Array Expr) (k : (Expr → M Expr) → Array (Name × List Level) → M α) : M α := do
  let ctx ← read
  let mut prepared : Std.HashMap Expr Expr := {}
  let mut direct := #[]
  for e in es do
    let p ← prepare e
    prepared := prepared.insert e p
    direct ← occurrences p direct
  let ready (e : Expr) : M Expr := do
    match prepared[e]? with
    | some p => pure p
    | none => prepare e
  unless ctx.anon do return ← k ready direct
  let mut state : Array (Name × List Level) × Array ((Name × List Level) × Expr) := (#[], #[])
  for occ in direct do
    state := (← (closure occ).run state).2
  let all := state.2
  let rec go (i : Nat) (map : Std.HashMap (Name × List Level) Expr) : M α := do
    let swap (e : Expr) : Expr := e.replace fun
      | .const n us => map[(n, us)]?
      | _ => none
    if h : i < all.size then
      let (occ, type) := all[i]
      withLocalDeclD ctx.names[occ.1]! (← renameBinders (swap type)) fun x => go (i + 1) (map.insert occ x)
    else
      k (fun e => do renameBinders (swap (← ready e))) direct
  go 0 {}

/-- What the printed `text` of the terms hides and a reader must know. Lean does not print implicit and
instance arguments, so a declaration of this project that the terms use only there is not in the text at all:
the instances of this project are named, and (where placeholders are printed, so that it can be told) every
other declaration of this project that is used and does not show. And a universe level that no argument
shows: that of a declaration whose type does not mention it (`def Small.{u} : Prop := …`). -/
def hidden (text : String) (occs : Array (Name × List Level)) : M String := do
  let env ← getEnv
  let ctx ← read
  let used := occs.foldl (fun out (n, _) => if out.contains n then out else out.push n) #[]
  let shownAs (n : Name) : String := toString (if ctx.anon then ctx.names.getD n n else privateToUserName n)
  let mut out := ""
  let insts := used.filter (Meta.isInstanceCore env)
  unless insts.isEmpty do
    out := out ++ s!"\n  -- instance arguments, which the text above does not show, use: {", ".intercalate (insts.map shownAs).toList}"
  if ctx.anon then
    let unseen := used.filter fun n => !Meta.isInstanceCore env n && !hasWord text (shownAs n)
    unless unseen.isEmpty do
      out := out ++ s!"\n  -- implicit arguments, which the text above does not show, use: {", ".intercalate (unseen.map shownAs).toList}"
  let mut levels : Array String := #[]
  for (n, us) in occs do
    let some ci := env.find? n | continue
    let inType := (collectLevelParams {} ci.type).params
    let unseen := (ci.levelParams.zip us).filter fun (p, _) => !inType.contains p
    unless unseen.isEmpty do
      levels := levels.push s!"{shownAs n} is used at universe level {", ".intercalate (unseen.map fun (_, u) => toString u)}"
  unless levels.isEmpty do
    out := out ++ s!"\n  -- universe levels, which the text above does not show: {"; ".intercalate levels.toList}"
  return out

def render (e : Expr) : M String := do
  return (← ppExpr e).pretty (width := 100)

def indent (s : String) (by_ : String := "  ") : String :=
  by_ ++ s.replace "\n" ("\n" ++ by_)

/-- `label` and then `text`: on the same line if `text` is one short line, otherwise under it, indented. -/
def under (label text : String) (by_ : String := "    ") : String :=
  if !text.contains '\n' && label.length + text.length < 96 then label ++ " " ++ text
  else label ++ "\n" ++ indent text by_

def shown (n : Name) : M Name := do
  let ctx ← read
  return if ctx.anon then ctx.names.getD n n else privateToUserName n

/-- One binder of a telescope, as it is written before a colon. -/
def binder (x : Expr) : M String := do
  let d ← x.fvarId!.getDecl
  let t ← render d.type
  let name := d.userName
  return match d.binderInfo with
    | .implicit => s!"\{{name} : {t}}"
    | .strictImplicit => s!"⦃{name} : {t}⦄"
    | .instImplicit => if name.hasMacroScopes || name.isInaccessibleUserName then s!"[{t}]" else s!"[{name} : {t}]"
    | .default => s!"({name} : {t})"

/-- A structure or class: its parameters, then its fields in order with their types. -/
def structure_ (n : Name) : M String := do
  let env ← getEnv
  let ctor := getStructureCtor env n
  let fields := getStructureFields env n
  let word := if isClass env n then "class" else "structure"
  withPlaceholders #[ctor.type] fun rename occs => do
    forallTelescope (← rename ctor.type) fun xs _ => do
      let params := xs.extract 0 ctor.numParams
      let fs := xs.extract ctor.numParams xs.size
      let mut lctx ← getLCtx
      let anon := (← read).anon
      -- (the constructor takes the structure's parameters as implicit ones; the type says how they are written)
      let mut type := (← getConstInfo n).type
      for p in params do
        if let .forallE _ _ b bi := type then
          lctx := lctx.setBinderInfo p.fvarId! bi
          type := b
      for h : i in [0:fs.size] do
        let name := if anon then Name.mkSimple s!"field{i + 1}" else fields.getD i (Name.mkSimple s!"field{i + 1}")
        lctx := lctx.setUserName fs[i].fvarId! name
      withLCtx lctx (← getLocalInstances) do
        let mut out := s!"{word} {← shown n}"
        for p in params do out := out ++ " " ++ (← binder p)
        out := out ++ s!" : {← render (← inferType (mkAppN (.const n (ctor.levelParams.map Level.param)) params) >>= fun t => pure t)} where"
        for f in fs do
          let d ← f.fvarId!.getDecl
          out := out ++ "\n" ++ under s!"  {d.userName} :" (← render d.type) "      "
        for f in fieldDefaults env n do
          out := out ++ s!"\n  -- the field {← fieldShown n fields f} may be left out when a value of this type is written down: it has a default"
        return out ++ (← hidden out occs)
where
  fieldDefaults (env : Environment) (n : Name) : Array Name := Id.run do
    let mut out := #[]
    for f in getStructureFieldsFlattened env n do
      if (getEffectiveDefaultFnForField? env n f).isSome || (getAutoParamFnForField? env n f).isSome then out := out.push f
    return out
  fieldShown (n : Name) (fields : Array Name) (f : Name) : M String := do
    let ctx ← read
    unless ctx.anon do return toString f
    if let some i := fields.idxOf? f then return s!"field{i + 1}"
    -- (a field of a structure this one extends: named after that structure, if it is written out)
    let env ← getEnv
    if let some parent := findField? env n f then
      if let (some p, some i) := (ctx.names[parent]?, (getStructureFields env parent).idxOf? f) then
        return s!"{p}.field{i + 1} (of a structure this one extends)"
    return "of a structure this one extends"

def inductive_ (n : Name) : M String := do
  let .inductInfo v ← getConstInfo n | throwError "{n} is not an inductive type"
  let ctors ← v.ctors.mapM getConstInfo
  withPlaceholders (#[v.type] ++ ctors.toArray.map (·.type)) fun rename occs => do
    let mut out := under s!"inductive {← shown n} :" (← render (← rename v.type))
    if v.numParams > 0 then
      out := out ++ s!"\n  -- its first {v.numParams} argument(s) are parameters, the same in every constructor"
    let others ← (v.all.filter (· != n)).mapM shown
    unless others.isEmpty do
      out := out ++ s!"\n  -- defined together with {", ".intercalate (others.map toString)}: they refer to one another"
    for c in ctors do
      out := out ++ "\n" ++ under s!"  | {← shown c.name} :" (← render (← rename c.type)) "      "
    return out ++ (← hidden out occs)

/-- A definition by recursion is compiled into a term nobody reads; Lean proves an equation that says what
the definition is, and that is shown instead. -/
def recursion? (n : Name) : M (Option (String × Array (Name × List Level))) := do
  unless (← isRecursiveDefinition n) do return none
  try
    let some eq ← getUnfoldEqnFor? n (nonRec := false) | return none
    let type := (← getConstInfo eq).type
    withPlaceholders #[type] fun rename occs => do
      let text := s!"  -- defined by recursion; this is the equation Lean proved for it:\n{indent (← render (← rename type)) "    "}"
      return some (text, occs)
  catch _ => return none

def definition (n : Name) (ci : ConstantInfo) (value : Expr) : M String := do
  let env ← getEnv
  let isOpaque := ci matches .opaqueInfo _
  let word := if Meta.isInstanceCore env n then "instance" else if isOpaque then "opaque" else "def"
  let body? ← recursion? n
  withPlaceholders (if isOpaque || body?.isSome then #[ci.type] else #[ci.type, value]) fun rename occs => do
    let head := under s!"{word} {← shown n} :" (← render (← rename ci.type))
    if isOpaque then
      return head ++ "\n  -- a constant of which Lean knows only this type: it has no definition that can be unfolded"
        ++ (← hidden head occs)
    match body? with
    | some (body, more) =>
      -- (the definition itself is in its own equation, and is not something it "uses")
      let all := more.foldl (fun out o => if out.contains o || o.1 == n then out else out.push o) occs
      return head ++ "\n" ++ body ++ (← hidden (head ++ body) all)
    | none =>
      let text := head ++ s!" :=\n{indent (← render (← rename value))}"
      return text ++ (← hidden text occs)

def item (n : Name) : M (Option String) := do
  let env ← getEnv
  let ci ← getConstInfo n
  match ci with
  | .thmInfo v => withPlaceholders #[v.type] fun rename occs => do
      let text := under s!"theorem {← shown n} :" (← render (← rename v.type))
      return some <| text ++ (← hidden text occs)
  | .axiomInfo v => withPlaceholders #[v.type] fun rename occs => do
      let text := under s!"axiom {← shown n} :" (← render (← rename v.type))
      return some <| text ++ (← hidden text occs)
  | .inductInfo _ => if isStructure env n then some <$> structure_ n else some <$> inductive_ n
  | .defnInfo v => some <$> definition n ci v.value
  | .opaqueInfo v => some <$> definition n ci v.value
  | _ => return none

/-- The declarations that are shown where they are used and not written out: the name each is shown under,
given the placeholder of its parent. `none` for a declaration that is written out by itself. -/
def derived? (env : Environment) (n : Name) : Option (Name × String) :=
  match env.find? n with
  | some (.ctorInfo v) => some (v.induct, if isStructure env v.induct then "mk" else s!"ctor{v.cidx + 1}")
  | some (.recInfo v) => some (v.all.headD v.name, "rec")
  | _ =>
    match env.getProjectionFnInfo? n with
    | some info => match env.find? info.ctorName with
      | some (.ctorInfo c) => some (c.induct, s!"field{info.i + 1}")
      | _ => none
    | none =>
      if isAuxRecursor env n || isNoConfusion env n then
        match n with
        | .str p s => some (p, s)
        | _ => none
      else none

end Text

open Text in
unsafe def main (args : List String) : IO UInt32 := do
  let [request] := args | throw <| IO.userError "usage: lake env lean --run tools/Text.lean <request file>"
  let lines ← IO.FS.lines request
  let asked (word : String) := lines.filterMap fun l => (l.dropPrefix? (word ++ " ")).map (·.toString)
  initSearchPath (← findSysroot)
  enableInitializersExecution
  let imported ← importModules ((asked "IMPORT").map fun m => { module := m.toName }) {} (trustLevel := 0) (loadExts := true)
  -- Every declaration in the project's own files; and the pretty-printing rules among them switched off
  -- (`notation "W₂(" μ ", " ν ")" => someMathlibFunction μ ν` makes Lean print the paper's notation).
  let projectRoots := ((asked "IMPORT").map (·.toName.getRoot)).push `vendor
  let mut ourConsts : Array Name := #[]
  for h : i in [0:imported.header.moduleNames.size] do
    if projectRoots.contains imported.header.moduleNames[i].getRoot then
      ourConsts := ourConsts ++ imported.header.moduleData[i]!.constNames
  let env := Lean.PrettyPrinter.Delaborator.appUnexpanderAttribute.ext.modifyState imported fun s =>
    { s with erased := ourConsts.foldl (·.insert ·) s.erased }
  let env := Lean.PrettyPrinter.Delaborator.delabAttribute.ext.modifyState env fun s =>
    { s with erased := ourConsts.foldl (·.insert ·) s.erased }
  let tokens := asked "PRINT"
  let wanted := tokens.map unnm
  for n in wanted do
    unless env.contains n do throw <| IO.userError s!"{n} is not a declaration of the project"
  -- Placeholders: first the declarations that stand for themselves, numbered in the order given; then those
  -- that are named after a parent.
  let mut names : Std.HashMap Name Name := {}
  let mut kinds : Std.HashMap Name String := {}
  let mut count := 0
  for n in wanted do
    if (derived? env n).isSome then continue
    let some ci := env.find? n | continue
    let word := match ci with
      | .thmInfo _ => "Thm"
      | .axiomInfo _ => "Axiom"
      | .inductInfo _ => if isClass env n then "Class" else if isStructure env n then "Structure" else "Inductive"
      | .opaqueInfo _ => "Const"
      | _ => if Meta.isInstanceCore env n then "Inst" else "Def"
    count := count + 1
    names := names.insert n (Name.mkSimple s!"{word}{count}")
    kinds := kinds.insert n word
  for n in wanted do
    if let some (parent, suffix) := derived? env n then
      let base := names.getD parent (Name.mkSimple "Other")
      names := names.insert n (.str base suffix)
      kinds := kinds.insert n "part"
  for n in wanted, token in tokens do
    IO.println s!"NAME {names[n]!} {kinds[n]!} {token} {privateToUserName n}"
  let ctxCore : Core.Context := { fileName := "<text>", fileMap := default, options := options, maxHeartbeats := 0 }
  let run (anon : Bool) : IO (Array (Name × String)) := do
    let act : M (Array (Name × String)) := do
      let mut out := #[]
      for n in wanted do
        if (derived? env n).isSome then continue
        if let some text ← item n then out := out.push (n, text)
      return out
    let (out, _, _) ← (act.run { names, anon, roots := projectRoots }).toIO ctxCore { env }
    return out
  let join (items : Array (Name × String)) (anon : Bool) : String := Id.run do
    let mut out := ""
    for (n, text) in items do
      out := out ++ s!"-- {if anon then names[n]! else n}\n{text}\n\n"
    return out
  let anon ← run true
  let real ← run false
  -- The second line of defence. A real name can still show in the anonymous text where Lean prints a term
  -- from something other than the term itself: the patterns of a `match` come from the type of an auxiliary
  -- declaration. Such a name is printed in full, so it is replaced as a whole word, longest names first; then
  -- no real name may be left.
  let spelled (n : Name) : String := (privateToUserName n).toString
  let byLength := (wanted.filter fun n => (spelled n).contains '.').qsort fun a b => (spelled a).length > (spelled b).length
  let mut anonText := join anon true
  for n in byLength do
    anonText := replaceWord anonText (spelled n) names[n]!.toString
  for p in asked "ANON" do IO.FS.writeFile p anonText
  for p in asked "REAL" do IO.FS.writeFile p (join real false)
  for (n, _) in anon do IO.println s!"ITEM {names[n]!}"
  -- Then no name of this project may be left: not of a declaration that was written out, and not of any other
  -- declaration in the project's files (a tactic block kept for a default value, a helper Lean made up). The
  -- text is cut into the words that can be names, and each word, and each beginning of it that ends before a
  -- dot, is looked up among the project's names. A name with no dot in it is looked for only if it was
  -- written out: `n` or `x` is otherwise a bound variable.
  let mut ours : Std.HashSet String := {}
  for n in wanted do ours := ours.insert (spelled n)
  for c in ourConsts do
    let w := spelled c
    if w.contains '.' && !c.hasMacroScopes then ours := ours.insert w
  let mut leaked : Std.HashSet String := {}
  for word in words anonText do
    let parts := word.splitOn "."
    for k in [1:parts.length + 1] do
      let start := ".".intercalate (parts.take k)
      if ours.contains start && !leaked.contains start then
        leaked := leaked.insert start
        IO.println s!"LEAK {start}"
  IO.println "DONE"
  return 0
