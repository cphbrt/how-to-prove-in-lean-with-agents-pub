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
of this project fill implicit and instance arguments, which Lean does not print.
A structure's projection functions, constructors, recursors and the auxiliary declarations Lean makes up are
not written out separately: they are shown where they are used, under a name derived from their parent's.

Lean leaves out of a printed term whatever its elaborator could fill in again. A reader is not an elaborator,
so before a term is printed, in both texts, it is marked wherever what is left out could not be worked out
from what is printed:
  instances    An instance argument is left out only where it is the one a reader assumes: the one instance
               resolution finds for the class the function asks for at that place, and the only candidate
               in scope. Every other one (the metric of an outer binder where an inner one is in scope,
               either of two metrics on one type, an instance that an `open scoped` supplied, an instance
               built from one of two candidates, the library's instance where a variable in scope provides
               one of its own: the usual distance of `ℝ` under `(m : MetricSpace ℝ)`, and the distance of
               `ℝ × ℝ` or of `Fin 2 → ℝ` built from it; an instance where a rule of lower priority would
               use a variable in scope) is printed in full, with `@`. Otherwise `dist x y = dist x y` can be
               a statement about two different metrics. What an instance is built from is read off the
               instance resolution finds, so it does not matter how the one in the term is written (through
               a `fun`, a field, a `def`). A variable counts as a candidate also where Lean does not use it
               as an instance but a reader cannot know that: `(m : MyMetric ℝ)` with
               `def MyMetric (X : Type) := MetricSpace X`. And a candidate counts whatever it gives where the
               class has an output: under `(h : HAdd ℕ ℕ T)`, `a + b` may be read as a number or as a `T`.
               And the instance found must be one the reader can look up: the
               library's, or made of declarations of this project that the term itself names (they are
               written out with the statement). Where an instance is defined by its fields
               (`instance : MetricSpace T := { dist := d, … }`), the instance found for a distance on `T` is
               that very one; so there the fields are printed, and likewise in each case of an instance
               that is defined by recursion, which names itself. And an instance that is written with a
               definition of this project is printed wherever the instance found is not made of that
               definition, though the two are the same by definition: the statement speaks of it. The class
               is the one asked for, not the
               one the instance says it is of: the order of `ℕᵒᵈ` fits where an order of `ℕ` is asked for,
               the two types being the same by definition, and `1 ≤ 0` with it is a true statement that
               must not be printed so.
  implicits    An implicit argument is left out only where a reader who matches the type a function asks of
               an argument with the type that argument is printed with gets it, and gets the term that is
               there, as written: equal after unfolding is not enough, since `Fin (id 3 + 1)` read as
               `Fin (3 + 1)` is another text. Likewise where an instance fixes it, as the type of `a * b`:
               the instance a reader assumes for the printed arguments must give that very term. That is
               tried on each application, because the form of a type promises nothing: `i : Fin 4` shows
               neither `a` nor `b` of `Fin (a + b)`; and if `Carrier C` is defined to be `ℝ` for every `C`,
               then `x : Carrier 2` is accepted where `Carrier 1` is asked for. One that cannot be read is
               shown: the term is
               printed with its type, `(Set.univ : Set ℕ)`, where the type holds it and is not known from
               where the term stands; otherwise the application is printed with all its arguments,
               `@Bounded (1 : ℝ) f`. Otherwise `Bounded f → Bounded f` can be a statement about two bounds.
               What is known from where a term stands is kept by place: in `Apply (0 : ℕ) fun x ↦ Set.univ`
               with `Apply {α β} (x : α) (f : α → Set β)` the first argument gives `α`, and that says
               nothing about `β`, whatever `β` is.
  universes    A constant with a universe parameter that is in the type of none of its arguments (instance
               arguments, which are not printed, do not count) is printed with its levels (`Small.{0}`;
               `Space.{0}`, where `Space.{u} : Type (u + 1)`); a placeholder
               likewise, also where it is used at two levels. A declaration that has universe parameters
               is written out with them after its name, in their order (`def Def1.{u, v}`).
  proofs       A proof inside a term is printed as `(⋯ : statement)`, and the statement is marked like any
               other term. Lean stores some proofs as auxiliary theorems (`foo._proof_1`), which it would
               print by that name: those are treated the same way.
  notation     Notation and pretty-printing rules that this project's files define are switched off, also
               where they are for a Mathlib function: they carry the paper's names for things.

In the ANON text a project constant is shown as a free variable carrying the placeholder as its name, so the
pretty-printer cannot fall back on the real name or on project notation. The name of a bound variable is
kept if it is at most two characters long (`n`, `x`, `ε`, `hx`) and replaced by `a1`, `a2`, … otherwise,
because a longer one can say what the thing is meant to be. Then the finished text is searched for every
real name as a whole word: one that Lean printed all the same (in the patterns of a `match`) is replaced
there. Last, the text is searched for the name of every declaration in the project's files, written out or
not; one that shows is reported as `LEAK name`, on which `tools/check.py` writes nothing. So is a definition
of this project that a term uses, shown or not, and that is not written out: `tools/Facts.lean` keeps off the
page what is named as Lean names its helpers (`_x`, `match_1`), and an instance named so would be used by
`a + b` with nothing said of it.

On standard output: `NAME <placeholder> <kind> <name as Facts.lean writes it> <name as Lean prints it>` for
every declaration that got a placeholder, `ITEM <placeholder>` for those written out (in order), `BREAK <name>`
for a declaration whose own name has a line break in it, or in whose text a variable, a field or a universe
has such a name, `LEAK <name>` as above, then `DONE`. (A declaration's own name is the last thing on its `NAME`
line, as Lean prints it, with `⏎` for a line break in it, here and on a `BREAK` or `LEAK` line.)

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
  /-- Every declaration in the project's own files. -/
  ours : Std.HashSet Name
  /-- What `expected` has answered so far. -/
  asked : IO.Ref (Std.HashMap (Expr × Expr × Array FVarId × Name) Bool)
  /-- The declaration that is being written out. -/
  current : Name := .anonymous
  /-- For each variable met so far, whether it is one a reader could take for an instance (`holdsClass`). -/
  classy : IO.Ref (Std.HashMap FVarId Bool)
  /-- The declarations in which a variable has a name with a line break in it. -/
  broken : IO.Ref (Array Name)
  /-- The definitions of this project that a term uses and that are not written out (`unwritten`). -/
  lost : IO.Ref (Array Name)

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
  let mut quoted := false                           -- (inside `«…»` every character is part of the name)
  for c in text.toList do
    if c == '«' then quoted := true
    if c == '»' then quoted := false
    if nameChar c || (quoted && c != '\n') then word := word.push c
    else
      quoted := false
      if !word.isEmpty then
        out := out.push word
        word := ""
  return if word.isEmpty then out else out.push word
def hasWord (text word : String) : Bool := (replaceWord' text word word).2

/-- Whether `c` is a theorem Lean made up to hold a proof that stands inside a term (`foo._proof_1`): a
theorem of the project's own files, or one with an internal name, that is not written out by itself. -/
def auxProof (ctx : Ctx) (env : Environment) (c : Name) : Bool :=
  !ctx.names.contains c && (env.find? c).any (· matches .thmInfo _) && (c.isInternalDetail || ctx.ours.contains c)

/-- Whether `c` is a declaration of this project that is not written out: a definition with a name of the kind
Lean gives its helpers (`_x`, `match_1`), which `tools/Facts.lean` keeps off the page. In a term it would be
shown by a name that nothing explains; as an instance that resolution finds, or in an argument that is not
printed, it would not be shown at all (`instance _add : Add T`, and `a + b` says nothing of it). Not so what
Lean makes for a `match`, which is printed as the `match` it is, and not a theorem: one that is not written
out stands in a term only as a proof (`foo._proof_1`), also inside an argument that is not printed. -/
def unwritten (ctx : Ctx) (env : Environment) (c : Name) : Bool :=
  ctx.ours.contains c && !ctx.names.contains c && !(env.find? c).any (· matches .thmInfo _) && !isMatcherCore env c

def marked (key : Name) (e : Expr) : Expr := .mdata (KVMap.empty.insert key (.ofBool true)) e
/-- Printed with all its arguments, `@f a b c`. -/
def explicitly (e : Expr) : Expr := marked `pp.explicit e
/-- Printed with its type, `(e : T)`. -/
def withItsType (e : Expr) : Expr := marked `pp.analysis.needsType e
/-- Printed with its universe levels, `c.{0, u}`. -/
def withLevels (e : Expr) : Expr := marked `pp.universes e

/-- Whether `ci` has a universe parameter that none of its arguments can show: one that is not in the type
of any of its binders (`def Small.{u} : Prop := …`, and `def Space.{u} : Type (u + 1)`, whose level is only in
the type of the whole: `Fits Space.{0}` and `Fits Space.{1}` are two statements). An instance argument is
not printed and shows nothing: a level that only the type of one holds counts as shown by none. -/
def phantomLevels (ci : ConstantInfo) : Bool :=
  let rec binders (t : Expr) (s : CollectLevelParams.State) : CollectLevelParams.State :=
    match t with
    | .forallE _ d b bi => binders b (if bi == .instImplicit then s else collectLevelParams s d)
    | .mdata _ b => binders b s
    | _ => s
  let shown := (binders ci.type {}).params
  ci.levelParams.any (!shown.contains ·)

/-- Whether `x` stands in `t` at a place where its value could be read off the value of `t`: by itself (`α` in
`Set α`), or applied to nothing but bound variables (`p` in `∃ x, p x`), not applied to anything else (`β` in
`β a`: many functions take `a` to the same thing). This looks at the form of `t` only and says where reading
is worth trying; whether it gives the right value in a given application is tried there (`Shape.confirmed`):
`Fin (a + b)` holds `a` and `b` in such places, and an argument of type `Fin 4` shows neither. -/
partial def readable (x : Expr) (t : Expr) : Bool :=
  match t with
  | .app .. =>
    if t.getAppFn == x then t.getAppArgs.all (·.isBVar) || t.getAppArgs.any (readable x)
    else readable x t.getAppFn || t.getAppArgs.any (readable x)
  | .forallE _ d b _ | .lam _ d b _ => readable x d || readable x b
  | .letE _ d v b _ => readable x d || readable x v || readable x b
  | .mdata _ b | .proj _ _ b => readable x b
  | _ => t == x

/-- What is needed of a function `f` applied to `n` arguments: for each argument how it is bound, which of
the earlier arguments can be read off its type, and whether it can be read off the type of the whole. For an
instance argument, `deps` is split: the earlier arguments that stand where the class has an output (`γ` in
`HMul α β γ`: the instance fixes it once `α` and `β` are known) and the others. -/
structure Shape where
  kinds : Array BinderInfo := #[]
  deps : Array (Array Nat) := #[]
  outs : Array (Array Nat) := #[]
  inResult : Array Bool := #[]

/-- The shape that the type of `f` has by its form. -/
def form (f : Expr) (n : Nat) : MetaM Shape := do
  let env ← getEnv
  forallBoundedTelescope (← inferType f) n fun xs body => do
    let mut s : Shape := {}
    for x in xs do
      let d ← x.fvarId!.getDecl
      let earlier := Array.range s.kinds.size
      let mut outs := #[]
      if d.binderInfo == .instImplicit then
        let cls ← forallTelescopeReducing d.type fun _ t => pure t
        if let .const c _ := cls.getAppFn then
          let places := (getOutParamPositions? env c).getD #[]
          let args := cls.getAppArgs
          outs := earlier.filter fun i => places.any fun p => args[p]?.any (readable xs[i]!)
      s := { kinds := s.kinds.push d.binderInfo,
             deps := s.deps.push (earlier.filter fun i => !outs.contains i && readable xs[i]! d.type),
             outs := s.outs.push outs,
             inResult := s.inResult.push (readable x body) }
    return s

def Shape.implicit (s : Shape) (i : Nat) : Bool :=
  s.kinds[i]? matches some .implicit | some .strictImplicit

/-- Whether two terms are the same to a reader: the same term written the same way, but for the proofs in
them, of which only the statements are printed, and the names of bound variables. Not "the same by
definition": `Fin 4` and `Fin (3 + 1)` are the same type and are read differently by whoever reads `a` and `b`
off `Fin (a + b)`. -/
partial def sameTerm (a b : Expr) : MetaM Bool := do
  let a := a.consumeMData
  let b := b.consumeMData
  if a == b then return true
  if (← try isProof a catch _ => pure false) && (← try isProof b catch _ => pure false) then
    return ← sameTerm (← instantiateMVars (← inferType a)) (← instantiateMVars (← inferType b))
  match a, b with
  | .app f x, .app g y => sameTerm f g <&&> sameTerm x y
  | .lam n d e bi, .lam _ d' e' _ | .forallE n d e bi, .forallE _ d' e' _ =>
    sameTerm d d' <&&> withLocalDecl n bi d fun x => sameTerm (e.instantiate1 x) (e'.instantiate1 x)
  | .letE n t v e _, .letE _ t' v' e' _ =>
    sameTerm t t' <&&> sameTerm v v' <&&> withLetDecl n t v fun x => sameTerm (e.instantiate1 x) (e'.instantiate1 x)
  | .proj s i x, .proj s' i' y => pure (s == s' && i == i') <&&> sameTerm x y
  | .const n us, .const m vs => return n == m && us.length == vs.length && (us.zip vs).all fun (u, v) => u.isEquiv v
  | .sort u, .sort v => return u.isEquiv v
  | _, _ => return false

/-- Reading arguments of `f args` off a type, tried: the type of argument `j` (of the whole, for `j` the
number of arguments), with unknowns in place of the arguments `open_` and the other arguments as they are, is
matched with `against`, as a reader matches `Fin ?n` with the `Fin 4` they see. Returned are those of `open_`
to which the match gives a value with nothing unknown left in it, and that value is the term they are, as it
would be written (`sameTerm`). So the form of a type promises nothing by itself. An argument of type `Fin 4`
shows nothing of `a` and `b` in `Fin (a + b)`; one of type `ℝ` nothing of `C` in `Carrier C`, though
`Carrier C` is `ℝ` by definition; and where the reader sees `x : Carrier 2` and reads `C = 2`, that counts only
if `C` is 2 there (with `Carrier C` being `ℝ` for every `C`, Lean accepts `x` for any other `C` as well).

The value read must be the argument as written, not merely equal to it by definition. What the reader reads
is then the term Lean has, part for part, so that the type they work out for any part of it is the type Lean
has for that part, in the same words: with `i : Fin 4`, `id i` is read as an element of `Fin 4`, and a
function that takes `Fin (a + b)` shows nothing of `a` and `b` on it, although Lean may hold
`@id (Fin (3 + 1)) i` there. -/
def readOff (f : Expr) (args : Array Expr) (j : Nat) (open_ : Array Nat) (against : MetaM Expr) : MetaM (Array Nat) := do
  if open_.isEmpty then return #[]
  try
    withNewMCtxDepth do
      let mut type ← inferType f
      let mut vals := #[]
      for k in [0:j] do
        let .forallE _ d b _ ← whnf type | return #[]
        let v ← if open_.contains k then mkFreshExprMVar d else pure args[k]!
        vals := vals.push v
        type := b.instantiate1 v
      if j < args.size then
        let .forallE _ d _ _ ← whnf type | return #[]
        type := d
      unless ← isDefEq type (← against) do return #[]
      open_.filterM fun k => do sameTerm (← instantiateMVars vals[k]!) args[k]!    -- (an unknown left in it is not the term)
  catch _ => return #[]

/-- The types `f` asks of `args`, each with the arguments before it filled in. What stands at a place is read
as what the function asks for there, not as what the term that was put there says of itself: where `LE ℕ` is
asked for, an instance of `LE (OrderDual ℕ)` is accepted, the two types being the same by definition, and
`1 ≤ 0` printed with it is read as the usual order of `ℕ`. -/
def askedTypes (f : Expr) (args : Array Expr) : MetaM (Array Expr) := do
  let mut type ← inferType f
  let mut out := #[]
  for a in args do
    unless type.isForall do type ← whnf type
    let .forallE _ d b _ := type | throwError "more arguments than the type has"
    out := out.push d
    type := b.instantiate1 a
  return out

/-- The type of the instance a reader assumes for the class `cls` (an application of a class to its
arguments): the type that the instance resolution finds has by itself. Resolution leaves the outputs of a
class open while it searches (`HAdd (Fin 4) (Fin 4) ?γ`) and only then compares, so for `HAdd (Fin 4) (Fin 4)
(Fin (1 + 3))` it finds the addition of `Fin 4`, whose type says `Fin 4`. -/
def assumedInstanceType (cls : Expr) : MetaM Expr := do
  let some inst ← synthInstance? cls | throwError "no instance"
  instantiateMVars (← inferType inst)

/-- `s`, the shape `f` has by its form, with every reading it promises tried on the arguments `args`: of an
implicit argument off the type of a later argument, as that type is where it is printed, and off the type of
the whole, as it is printed when the whole is printed with its type. An output of a class is read off the
type of the instance a reader assumes there, the one found when the output is not given: `HAdd (Fin 4) (Fin 4)
?γ` gives `Fin 4`, which shows nothing of `a` and `b` where `Fin (a + b)` is asked for. (What an instance
needs to be found is left as it is.) -/
def Shape.confirmed (s : Shape) (f : Expr) (args : Array Expr) : MetaM Shape := do
  let n := s.kinds.size
  if n > args.size then return s
  let mut deps := #[]
  let mut outs := #[]
  let asks ← try askedTypes f args catch _ => pure #[]
  for j in [0:n] do
    if s.kinds[j]! == .instImplicit then
      deps := deps.push s.deps[j]!
      let got ← readOff f args j (s.outs[j]!.filter s.implicit) (do assumedInstanceType (← instantiateMVars asks[j]!))
      outs := outs.push (s.outs[j]!.filter fun i => !s.implicit i || got.contains i)
    else
      let got ← readOff f args j (s.deps[j]!.filter s.implicit) (do instantiateMVars (← inferType args[j]!))
      deps := deps.push (s.deps[j]!.filter fun i => !s.implicit i || got.contains i)
      outs := outs.push s.outs[j]!
  let whole := (Array.range n).filter fun i => s.implicit i && s.inResult[i]!
  let got ← readOff f (args.extract 0 n) n whole (do instantiateMVars (← inferType (mkAppN f (args.extract 0 n))))
  return { s with deps, outs, inResult := (Array.range n).map got.contains }

/-- What is needed of `f` applied to `args`, for a reader of the text. -/
def shape (f : Expr) (args : Array Expr) : MetaM Shape := do
  (← form f args.size).confirmed f args

/-- Which implicit arguments a reader can work out. `out[i]` if it is so to begin with (`base`), if argument
`i` can be read off the type of a later argument that is printed and whose own type the reader can tell
(`shows`), or of a later implicit one that can be worked out itself, or if an instance fixes it as an output
once its other arguments are worked out. Argument `skip` is left out of account. -/
def Shape.determined (s : Shape) (shows base : Array Bool) (skip : Option Nat := none) : Array Bool := Id.run do
  let n := s.kinds.size
  let all := Array.range n
  let mut out := all.map fun i => s.implicit i && base.getD i false
  for _ in [0:n + 1] do
    for i in all do
      if s.implicit i && !out[i]! then
        let given := all.any fun j =>
          some j != skip && (
            (s.deps[j]!.contains i &&
              (if s.implicit j then out[j]! else s.kinds[j]! == .default && shows.getD j false)) ||
            (s.outs[j]!.contains i && s.deps[j]!.all fun k => !s.implicit k || out[k]!))
        if given then out := out.set! i true
  return out

/-- What a reader knows of the type of a term from where it stands. `all`: the type as Lean has it (the
term is itself a type or a statement, or is printed with its type). `upTo`: a type that the text gives, which
may have gaps: metavariables stand for what the reader does not know (`ℕ → Set ?β`, for the second argument
of `Apply (0 : ℕ) fun x ↦ Set.univ` where `Apply {α β} (x : α) (f : α → Set β)`: the first argument gives
`α`, nothing gives `β`). The gaps are kept by place, not by value: that `α` is `ℕ` does not say that `β` is.
And a type without gaps is still the type as the text gives it (the type a function asks of its argument, the
type written after a definition's name), which need not be the type Lean has for the term in the same
words. -/
inductive Known where
  | all
  | nothing
  | upTo (type : AbstractMVarsResult)

/-- A type that may hold metavariables for what is not known, as what is known. -/
def Known.of (type : Expr) : MetaM Known := do
  return .upTo (← abstractMVars (← instantiateMVars type))

/-- What is known of the type of the body of a function whose own type is known so far, `x` being the
variable it binds. -/
def Known.under (known : Known) (x : Expr) : MetaM Known := do
  match known with
  | .upTo r =>
    try
      let (_, _, type) ← openAbstractMVarsResult r
      let .forallE _ _ b _ ← whnf type | return .nothing
      Known.of (b.instantiate1 x)
    catch _ => return .nothing
  | k => return k

/-- What a reader knows of the type of argument `i` of `f args`, when of the implicit arguments before it
those in `fixed` are worked out and the others are not: the type `f` asks of it, with gaps for the others. -/
def Shape.argType (s : Shape) (f : Expr) (args : Array Expr) (fixed : Array Bool) (i : Nat) : MetaM Known := do
  try
    let mut type ← inferType f
    for j in [0:i] do
      let .forallE _ d b _ ← whnf type | return .nothing
      type := b.instantiate1 (← if s.implicit j && !fixed.getD j false then mkFreshExprMVar d else pure args[j]!)
    let .forallE _ d _ _ ← whnf type | return .nothing
    Known.of d
  catch _ => return .nothing

/-- Which implicit arguments of `f args` a reader can read off what they know of the type of the whole. -/
def Shape.fromType (s : Shape) (known : Known) (f : Expr) (args : Array Expr) : MetaM (Array Bool) := do
  let n := s.kinds.size
  match known with
  | .all => return s.inResult
  | .nothing => return s.inResult.map fun _ => false
  | .upTo r =>
    let whole := (Array.range n).filter fun i => s.implicit i && s.inResult[i]!
    let got ← readOff f (args.extract 0 n) n whole (do return (← openAbstractMVarsResult r).2.2)
    return (Array.range n).map got.contains

/-- The functions whose application Lean prints with its type already (a numeral `(2 : ℝ)`, a coercion
`(↑n : ℝ)`). -/
def printedWithType (f : Expr) : MetaM Bool := do
  let .const c _ := f | return false
  return c == ``OfNat.ofNat || (← getCoeFnInfo? c).isSome

/-- Whether the reader knows, from where a term stands, which structure its type is: `Fin ?n` says so, a gap
`?α` does not, and neither does a name for whatever stands there (`Id ?α` is `?α`). -/
def Known.head (known : Known) : MetaM Bool := do
  match known with
  | .all => return true
  | .nothing => return false
  | .upTo r =>
    try
      let (_, _, type) ← openAbstractMVarsResult r
      let .const c _ := (← whnf (← instantiateMVars type)).getAppFn | return false
      return isStructure (← getEnv) c
    catch _ => return false

/-- Whether `f` applied to `n` arguments is a structure made from its fields, which Lean prints without the
name of its constructor: `⟨a, b⟩`, or `{ x := a, y := b }`. Which structure it is, the text then says only
where the place the term stands in says it: `⟨3, ⋯⟩` may be a `Fin 4` or an element of a subtype, and two
structures may have fields of the same names. Not so where the library has a notation for that very
constructor (`(a, b)`); what this project defines of that kind is switched off. -/
def headless (env : Environment) (f : Expr) (n : Nat) : Bool :=
  match f with
  | .const c _ => match env.find? c with
    | some (.ctorInfo v) =>
      isStructure env v.induct && n == v.numParams + v.numFields &&
        (PrettyPrinter.Delaborator.appUnexpanderAttribute.getValues env c).isEmpty
    | _ => false
  | _ => false

/-- The argument of `f` that is printed with nothing to say what `f` is, if `f` is the projection of a
structure: `x.a` names the field and not the structure. (Of a class that argument is an instance argument, and
the field is printed by its name.) -/
def receiver? (f : Expr) : MetaM (Option Nat) := do
  let .const c _ := f | return none
  return ((← getEnv).getProjectionFnInfo? c).map (·.numParams)

/-- Whether `f` is printed as a coercion, `↑x`: without its name. -/
def isCoercion (f : Expr) : MetaM Bool := do
  let .const c _ := f | return false
  return (← getCoeFnInfo? c).isSome

/-- Whether a reader of the printed text can tell the type of `e` from `e` itself, given what they know of
it from where `e` stands (`known`): a variable (its binder is printed with its type), a proof (printed as its
statement), a function with printed binder types; and an application all of whose implicit arguments can be
worked out from the arguments that are printed. `∅` and `Set.univ` cannot, by themselves: of which type is
not in the text; nor can a structure made from its fields (`headless`). -/
partial def evident (known : Known) (e : Expr) : MetaM Bool := do
  match e with
  | .mdata _ b => evident known b
  | .proj _ _ b => evident .nothing b
  | .lam n t b bi => withLocalDecl n bi t fun x => evident .nothing (b.instantiate1 x)
  | .letE n t v b _ => withLetDecl n t v fun x => evident known (b.instantiate1 x)
  | .app .. =>
    if ← (try isProof e catch _ => pure false) then return true
    let f := e.getAppFn
    let args := e.getAppArgs
    if ← printedWithType f then return true
    if headless (← getEnv) f args.size && !(← known.head) then return false
    unless ← evident .nothing f do return false
    let some s ← (try some <$> shape f args catch _ => pure none) | return true
    let mut shows := #[]
    for h : i in [0:args.size] do
      shows := shows.push (← if s.kinds[i]? == some .default then evident .nothing args[i] else pure false)
    let det := s.determined shows (← s.fromType known f args)
    return (Array.range s.kinds.size).all fun i => !s.implicit i || det[i]! || !s.inResult[i]!
  | _ => return true

/-- The declarations that are shown where they are used and not written out: the name each is shown under,
given the placeholder of its parent. `none` for a declaration that is written out by itself. -/
def derived? (env : Environment) (n : Name) : Option (Name × String) :=
  match env.find? n with
  | some (.ctorInfo v) => some (v.induct, if isStructure env v.induct then "mk" else s!"ctor{v.cidx + 1}")
  -- (each type of a `mutual` block has its own, `A.rec` and `B.rec`: each is named after its type)
  | some (.recInfo v) => match n with
    | .str p s => some (p, s)
    | _ => some (v.all.headD v.name, "rec")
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
      else match n with
        -- (what Lean defines such a recursor from, `T.brecOn.go`: the recursor's own definition names it, and
        -- it names the type. Any other declaration under the recursor's name, `T.casesOn.mine`, is written out
        -- like any other: one declared after the type is not in the recursor, and one declared before it, which
        -- a constructor may name and so the recursor, does not name the type.)
        | .str (.str p s) t =>
          let names (ci : ConstantInfo) (c : Name) : Bool :=
            (ci.type.find? fun e => e.isConstOf c).isSome || (ci.value?.any fun v => (v.find? fun e => e.isConstOf c).isSome)
          let made := isAuxRecursor env (.str p s) && match env.find? (.str p s), env.find? n with
            | some (.defnInfo v), some (.defnInfo w) => (v.value.find? fun e => e.isConstOf n).isSome && names (.defnInfo w) p
            | _, _ => false
          if made then some (p, s ++ "." ++ t) else none
        | _ => none

/-- The class `type` with an unknown in place of each output it has (`γ` in `HAdd α β γ`). Resolution searches
with the outputs open and only then compares; so a candidate that gives another output is a candidate all the
same, to it and to a reader: under `(h : HAdd ℕ ℕ T)` the sum of two numbers may be a number or a `T`. As
resolution does it: under the binders of a family of instances (`[∀ i, Out i ℕ β]`), behind a reducible name for
the class or the family, and with each unknown of the type that the earlier ones leave it (`(β : outParam Type)
(b : outParam β)`). -/
def outsOpen (type : Expr) : MetaM Expr := do
  let type ← instantiateMVars type
  forallTelescopeReducing type fun xs body => do
    let body ← whnfR body
    let f := body.getAppFn
    let .const c _ := f | return type
    let some places := getOutParamPositions? (← getEnv) c | return type
    if places.isEmpty then return type
    let mut fType ← inferType f
    let mut args := #[]
    for a in body.getAppArgs do
      let .forallE _ d b _ ← whnf fType | return type
      let a ← if places.contains args.size then mkFreshExprMVar d else pure a
      args := args.push a
      fType := b.instantiate1 a
    mkForallFVars xs (mkAppN f args)

/-- Whether the variable `x` is one a reader could take for an instance though Lean does not: its type is a
class, or a family of them, under a name that is defined to be one (`def MyMetric (X : Type) := MetricSpace X`
and `(m : MyMetric ℝ)`: Lean looks through such a name only when it is an `abbrev`, and a reader cannot know
which it is; nor whether it is marked `@[irreducible]`, which is not in the text they are given, so every name
is looked through here). A proof is not looked at: which proof it is changes nothing. -/
def holdsClass (x : Expr) : MetaM Bool := do
  try
    let type ← instantiateMVars (← inferType x)
    if ← isProp type then return false
    withNewMCtxDepth <| withTransparency .all do
      let (_, _, body) ← forallMetaTelescopeReducing type
      let .const c _ := (← whnf body).getAppFn | return false
      return isClass (← getEnv) c
  catch _ => return false

/-- Whether `ok` holds of the instance `a`, asked for as a `type`, and of every instance it is built from, each
with its class: the class itself, with a reducible name for it unfolded (`abbrev`).
A family of instances (`[∀ i, Dist (X i)]`, filled by `fun i ↦ …`) is looked at under its binder. This is for
an instance as resolution builds it, which is rules and variables applied to each other; a term written by
hand can keep its parts out of sight (behind a `fun`, a field `s.1`, a `def`). -/
partial def allParts (a type : Expr) (ok : Expr → Expr → MetaM Bool) : MetaM Bool := do
  let type ← whnfR (← instantiateMVars type)
  if let .forallE n d b bi := type then
    return ← withLocalDecl n bi d fun x => allParts (a.beta #[x]) (b.instantiate1 x) ok
  unless ← ok a type do return false
  let args := a.getAppArgs
  if args.isEmpty then return true
  let some infos ← (try pure (some (← getFunInfoNArgs a.getAppFn args.size).paramInfo) catch _ => pure none) | return true
  for h : i in [0:args.size] do
    if infos[i]?.any (·.isInstImplicit) then
      -- (what resolution put here is of the class asked for here, up to names it sees through)
      unless ← allParts args[i] (← inferType args[i]) ok do return false
  return true

/-- Whether the instance argument `a`, which stands where a `type` is asked for, is the one a reader assumes.
That is the case if it is the one instance resolution finds for that type, here, with nothing opened, and if
no second candidate is in scope: where it comes from a variable (`[MetricSpace X]`, or a metric bound by a
quantifier), taking that variable away must leave nothing that could stand in its place, neither another
variable nor an instance of the library; and no variable in scope (`vars`: those Lean takes for instances and
those a reader could, `holdsClass`) may provide another in place of an instance of the library that it uses,
or of a rule by which it is built. A candidate counts whatever output it gives (`outsOpen`). And a reader must
be able to look up what they assume: whatever of this project (`ours`) the instance found is made of must be
named in `a` itself, and it must not be made of the declaration that is being written out or of one defined
together with it (`self`: a definition by recursion, which names itself in its own text); nor may `a` be written with a definition of this
project that the instance found is not made of. An instance of `Decidable` always passes: which one an `if`
uses does not change its value, and Lean's own choice (`Classical.propDecidable` under `open Classical`) says
nothing. -/
def expectedOf (ours self : Name → Bool) (vars : Array Expr) (a type : Expr) : MetaM Bool := do
  try
    if ← forallTelescopeReducing type fun _ body => return body.getAppFn.isConstOf ``Decidable then return true
    let some found ← synthInstance? type | return false
    unless ← withNewMCtxDepth <| isDefEq found a do return false
    -- The instance found may be another term than `a`, equal to it by definition, and made of declarations of
    -- this project that `a` does not name. Those are not written out with the statement (only what a
    -- statement uses is), so the reader would be referred to something that is not on the page; and where
    -- an instance is defined by its fields (`instance : MetricSpace T := { dist := d, … }`), the instance
    -- found for a distance on `T` is that very one, and "the distance of `T`" would stand in the only place
    -- where that distance is given. Then `a` is printed, which is what is there.
    -- (A field or a constructor is written out with its structure.) In a definition by recursion the instance
    -- found can be the one being defined, at the very argument where it is being defined (the distance of
    -- `Fin (n + 1) → ℕ` inside the case `n + 1` of that distance), and the text names it, in its call of
    -- itself at `n`: there too `a` is printed, since no text can say what it defines by referring to it.
    let env ← getEnv
    let home (c : Name) : Name := ((derived? env c).map (·.1)).getD c
    let named := a.getUsedConstants.map home
    if found.getUsedConstants.any (fun c => self c || (ours c && !named.contains (home c))) then return false
    -- And the other way round. `a` may be written with a definition of this project that the instance found
    -- is not made of: a structure the paper sets up itself, put where the library's is the same by definition
    -- (`@Add.add ℕ mySemigroup.toAdd a b`). What a reader would miss there is not "the usual instance" but
    -- that the statement speaks of that definition: `a` is printed. (A type of this project is not counted,
    -- nor a name it gives to a type: under another name for its type the instance is the same instance. A
    -- relation or a property the project defines is counted: `@LE.le ℕ ⟨myLE⟩ a b` speaks of `myLE`. Nor
    -- is a theorem: which proof stands in an instance changes nothing, and Lean puts the proofs inside a
    -- definition into theorems of its own making.)
    let made := found.getUsedConstants.map home
    let value (c : Name) : MetaM Bool := do
      match env.find? (home c) with
      | some ci@(.defnInfo _) | some ci@(.opaqueInfo _) | some ci@(.axiomInfo _) =>
        return !(← forallTelescopeReducing ci.type fun _ body => return body.isSort && !body.isProp)
      | _ => return false
    if ← a.getUsedConstants.anyM (fun c => pure (ours c && !made.contains (home c)) <&&> value c) then return false
    -- From here on the question is what a reader could take the instance to be, and the instance they do
    -- not see is `found`: what it is built from is read off `found`, not off `a`, which is the same thing
    -- but may be written so that its parts do not show (`(fun _ ↦ …) ()`, `s.1`, a `def` in between).
    let local_ ← getLocalInstances
    let used := (collectFVars {} found).fvarIds.filter fun id => local_.any (·.fvar.fvarId! == id)
    -- Without all the variables it is built from, and without each of them by itself (an instance built from
    -- `[A X]` and the later of two `[B X]`: without that one, the same construction takes the other).
    let without := (if used.size > 1 then #[used] else #[]) ++ used.map (#[·])
    for gone in without do
      let others := local_.filter fun li => !gone.contains li.fvar.fvarId!
      let same ← withNewMCtxDepth do
        match ← withReader (fun c => { c with localInstances := others }) <| synthInstance? (← outsOpen type) with
        | some other => isDefEq other a                                  -- (the same thing under another name, a `have`, passes)
        | none => pure true
      unless same do return false
    if vars.isEmpty then return true
    -- An instance of the library, or of this project, that resolution prefers to what a variable in scope
    -- provides (`dist x y` on `ℝ` under `(m : MetricSpace ℝ)` is the usual distance, not that of `m`). A
    -- reader who sees the variable takes it to be the one used. First the plain case, for the instance and
    -- for every instance inside it (the distance of `ℝ × ℝ` is built from that of `ℝ`, that of `Fin 2 → ℝ`
    -- from a family of them): a variable whose structure holds what is asked for, as a metric space holds a
    -- distance. A variable that is a family (`h : ∀ i, MetricSpace (X i)`) holds it at each index. The class
    -- of a variable is looked for behind any name for it, also one that Lean itself does not look through
    -- (`whnf` with every name opened, not `whnfR`: see `holdsClass`).
    let agrees (part asked : Expr) : MetaM Bool := do
      let .const target _ := asked.getAppFn | return true
      for v in vars do
        let same ← withNewMCtxDepth do
          let (at_, _, body) ← withTransparency .all <| forallMetaTelescopeReducing (← instantiateMVars (← inferType v))
          let .const cls _ := (← withTransparency .all <| whnf body).getAppFn | return true
          let some path := (if cls == target then some [] else getPathToBaseStructure? env target cls) | return true
          let step (e : Expr) (proj : Name) : MetaM Expr := do     -- (`S.toP`, of the parameters of `S` and then `e : S …`)
            let t ← whnf (← instantiateMVars (← inferType e))
            let e' := mkAppN (.const proj t.getAppFn.constLevels!) (t.getAppArgs.push e)
            check e'
            return e'
          let some (held, holds) ← (try withTransparency .all do
              let held ← path.foldlM step (mkAppN v at_)
              pure (some (held, ← whnf (← inferType held)))
            catch _ => pure none) | return true
          if ← isDefEq holds (← outsOpen asked) then isDefEq held part else return true
        unless same do return false
      return true
    unless ← allParts found type agrees do return false
    -- Then whatever else a variable could do: by a rule of lower priority than the one resolution took, or
    -- in place of an instance of the library. Each instance and each rule that `found` is made of is taken
    -- away in turn, and what resolution finds without it must be the same thing again; that is followed a
    -- few steps, taking away as well what was found in its place (not the rest of `found`, which what was
    -- found still uses: without that, nothing would be found at all).
    let rules (e : Expr) : Array Name := e.getUsedConstants.filter (Meta.isInstanceCore env)
    let mine := rules found
    for first in mine do
      let mut gone := #[first]
      for _ in [0:3] do
        let other? ← withoutModifyingEnv do
          modifyEnv fun env => Meta.instanceExtension.modifyState env fun s => gone.foldl (·.eraseCore ·) s
          resetSynthInstanceCache
          try
            withNewMCtxDepth do
              match ← synthInstance? (← outsOpen type) with
              | some other => pure (some (← instantiateMVars other, ← isDefEq other a))
              | none => pure none
          finally resetSynthInstanceCache
        let some (other, same) := other? | break
        unless same do return false
        let more := (rules other).filter fun r => !gone.contains r && !mine.contains r
        if more.isEmpty then break
        gone := gone ++ more
    return true
  catch _ => return false

/-- The variables in scope that hold an instance, to Lean or to a reader (`holdsClass`). -/
def candidates : M (Array Expr) := do
  let ctx ← read
  let insts ← getLocalInstances
  let mut out := #[]
  for d in ← getLCtx do
    if d.isImplementationDetail then continue
    let yes ← if insts.any (·.fvar.fvarId! == d.fvarId) then pure true else
      match (← ctx.classy.get)[d.fvarId]? with
      | some known => pure known
      | none => do
        let found ← holdsClass d.toExpr
        ctx.classy.modify (·.insert d.fvarId found)
        pure found
    if yes then out := out.push d.toExpr
  return out

/-- `expectedOf`, asked once for each instance, type, set of variables in scope and declaration written out. -/
def expected (a type : Expr) : M Bool := do
  let ctx ← read
  let vars ← candidates
  let key := (a, type, vars.map (·.fvarId!), ctx.current)
  if let some known := (← ctx.asked.get)[key]? then return known
  -- (with it, the definitions of its `mutual` block: each names the others in its own text)
  let block := match (← getEnv).find? ctx.current with
    | some (.defnInfo v) => v.all
    | some (.opaqueInfo v) => v.all
    | some (.thmInfo v) => v.all
    | _ => []
  let answer ← expectedOf ctx.ours.contains (fun c => c == ctx.current || block.contains c) vars a type
  ctx.asked.modify (·.insert key answer)
  return answer

mutual
/-- `e` with marks on what Lean would otherwise not print and a reader could not work out (see the head of
this file): instance arguments other than the `expected` one, implicit arguments that no printed argument
determines, universe levels that no argument shows, and every proof wrapped so that its statement is printed
from a marked term too. The term is walked with its binders opened, so that "the instance in scope" means
what it meant when the term was elaborated. `known` is what the reader knows about the type of `e` from where
it stands; `told`, that they know at least what that type is made with: so it is for every argument of an
application that is printed with all of them, whose own text says what stands where (and for what a function
that stands there gives), and for the class of an instance argument. -/
partial def mark (known : Known) (e : Expr) (told : Bool := false) : M Expr := do
  unless e.isFVar || e.isConst || e.isSort || e.isLit || e.isBVar || e.isMVar do
    if ← (try isProof e catch _ => pure false) then
      return mkApp2 (.const ``id [Level.zero]) (← mark .all (← instantiateMVars (← inferType e))) e
  match e with
  | .const c us =>
    let env ← getEnv
    let some ci := env.find? c | return e
    if auxProof (← read) env c then
      return mkApp2 (.const ``id [Level.zero]) (← mark .all (ci.type.instantiateLevelParams ci.levelParams us)) e
    return if phantomLevels ci then withLevels e else e
  | .forallE n t b bi =>
    let t ← mark .all t
    withLocalDecl n bi t fun x => return .forallE n t ((← mark .all (b.instantiate1 x)).abstract #[x]) bi
  | .lam n t b bi =>
    let t ← mark .all t
    withLocalDecl n bi t fun x => return .lam n t ((← mark (← known.under x) (b.instantiate1 x) told).abstract #[x]) bi
  | .letE n t v b nd =>
    let v ← mark (← Known.of t) v
    let t ← mark .all t
    withLetDecl n t v fun x => return .letE n t v ((← mark known (b.instantiate1 x)).abstract #[x]) nd
  | .mdata d b => return .mdata d (← mark known b)
  | .proj s i b => return .proj s i (← mark .nothing b)
  | .app .. =>
    let f := e.getAppFn
    let args := e.getAppArgs
    let s ← (try shape f args catch _ => pure {})
    -- (a coercion is printed as `↑x`, without its name: what it asks of `x` is then not in the text; and so
    -- it is for the structure in `x.a`)
    let coercion ← isCoercion f
    let receiver ← receiver? f
    let n := s.kinds.size
    let explicit (i : Nat) : Bool := s.kinds[i]? == some .default
    -- What the reader knows of the implicit arguments to begin with: those in the type of the whole, where
    -- that is known. Then which arguments show their own type: first each by itself, then each given what the
    -- others have fixed (`∫⁻ t, h t`: the function fixes the space, so the measure, `volume`, is known too).
    let base ← s.fromType known f args
    let mut alone := #[]
    for h : i in [0:args.size] do
      alone := alone.push (← if explicit i then evident .nothing args[i] else pure false)
    let mut shows := #[]
    for h : i in [0:args.size] do
      if explicit i && !alone[i]! then
        let rest := s.determined alone base (skip := some i)
        shows := shows.push (← evident (← s.argType f args rest i) args[i])
      else shows := shows.push alone[i]!
    -- Every argument that is printed ends up showing its type: by itself, from the others, or because it is
    -- printed with its type (below). So an implicit argument is worked out if it can be read off the type of
    -- any printed argument. One that is not shows in the type of the whole, which is then printed, or else the
    -- application is printed with all its arguments; so it is for an instance other than the expected.
    let det := s.determined ((Array.range n).map explicit) base
    let asks ← try askedTypes f args catch _ => pure #[]
    let mut odd := false
    let mut ascribe := false
    let mut usual := #[]
    for h : i in [0:args.size] do
      let ok ← if s.kinds[i]? == some .instImplicit then expected args[i] (asks[i]?.getD (← inferType args[i])) else pure true
      usual := usual.push ok
      if !ok || (s.implicit i && !det[i]! && !s.inResult[i]!) then odd := true
      if s.implicit i && !det[i]! && s.inResult[i]! then ascribe := true
    -- An instance argument that is the one a reader assumes is not printed, and is left as it is; but it is
    -- printed all the same where the application is printed with all its arguments (`odd`), and of a
    -- constructor Lean may print it field by field in braces (`{ add := …, add_assoc := … }`: the part for a
    -- class that is extended is an instance argument of `mk`). What is printed is marked.
    let env ← getEnv
    let built := f.constName?.any fun c => (env.find? c).any (· matches .ctorInfo _)
    let mut out := #[]
    for h : i in [0:args.size] do
      match s.kinds[i]? with
      | some .instImplicit =>
        out := out.push (← if !usual[i]! then inFull args[i] else if odd || built then mark .nothing args[i] true else pure args[i])
      | some .implicit | some .strictImplicit =>
        -- (printed only with all the arguments; left as it is otherwise, for the notation that expects it so)
        out := out.push (← if odd then mark .nothing args[i] true else pure args[i])
      | some .default =>
        let rest := s.determined shows base (skip := some i)
        out := out.push (← mark (← if coercion || receiver == some i then pure .nothing else s.argType f args rest i) args[i] odd)
      | none => out := out.push (← mark .nothing args[i])
    let e := mkAppN (← mark .nothing f) out
    if odd then return explicitly e
    -- A structure made from its fields is printed without the name of its constructor: it is printed with its
    -- type where the place it stands in does not say which structure it is.
    let bare := headless env f args.size && !told && !(← known.head)
    return if (ascribe || bare) && !(← printedWithType f) then withItsType e else e
  | _ => return e

/-- An instance that is to be printed in full: the applications along its instance arguments are marked to be
printed with all their arguments (`@PseudoMetricSpace.toDist X (@MetricSpace.toPseudoMetricSpace X m)`); its
other arguments are printed as usual. -/
partial def inFull (e : Expr) : M Expr := do
  match e with
  | .mdata d b => return .mdata d (← inFull b)
  | .app .. =>
    let f := e.getAppFn
    let args := e.getAppArgs
    let infos ← try pure (← getFunInfoNArgs f args.size).paramInfo catch _ => pure #[]
    let mut out := #[]
    for h : i in [0:args.size] do
      out := out.push (← if infos[i]?.any (·.isInstImplicit) then inFull args[i] else mark .nothing args[i] true)
    return explicitly (mkAppN (← mark .nothing f) out)
  | .lam n t b bi =>
    let t ← mark .all t
    withLocalDecl n bi t fun x => return .lam n t ((← inFull (b.instantiate1 x)).abstract #[x]) bi
  | .proj s i b => return .proj s i (← inFull b)
  | _ => mark .nothing e
end

/-- Whether a name has a line break in it. A name is written on one line; Lean takes a line break in a name
between `«` and `»` and prints it as one, and a name could then put any line it likes into the text. -/
def lineBreak : Name → Bool
  | .str p s => s.any (fun c => c == '\n' || c == '\r') || lineBreak p
  | .num p _ => lineBreak p
  | .anonymous => false

/-- The constants that `e`, a term as it is marked, names outside its proofs. A proof that is printed stands in
it as `id statement proof` (`mark`), and its statement is printed; a proof inside an argument that is not
printed is not marked, and is known by its type. -/
partial def outside (e : Expr) : StateRefT (Array Name) MetaM Unit := do
  if e.isAppOfArity ``id 2 && e.getAppFn.constLevels! == [Level.zero] then return ← outside e.appFn!.appArg!
  if ← (try isProof e catch _ => pure false) then return
  match e with
  | .const c _ => modify fun seen => if seen.contains c then seen else seen.push c
  | .mdata _ b | .proj _ _ b => outside b
  | .forallE n t b bi | .lam n t b bi =>
    outside t
    withLocalDecl n bi t fun x => outside (b.instantiate1 x)
  | .letE n t v b _ =>
    outside t
    outside v
    withLetDecl n t v fun x => outside (b.instantiate1 x)
  | .app .. =>
    outside e.getAppFn
    e.getAppArgs.forM outside
  | _ => pure ()

/-- What is done to every term before it is printed, in both texts (see the head of this file). Each is a
type, or a value under its printed type. A variable in it whose name has a line break is reported: in the term
as it is marked, where the statement of every proof stands, also of one that Lean keeps as a declaration apart
(`d._proof_1`) and that is in no term before; and a declaration named so that the term names (what Lean made
for a `match` and shows by name where it is not applied). So is a definition of this project that the term uses
outside its proofs and that is not written out (`unwritten`): in the whole term, printed or not. -/
def prepare (e : Expr) (type? : Option Expr := none) : M Expr := do
  let marked ← withLCtx {} {} do
    mark (← match type? with | some type => Known.of type | none => pure .all) e
  let ctx ← read
  let odd := marked.find? fun
    | .lam n .. | .forallE n .. | .letE n .. | .const n .. => lineBreak n
    | _ => false
  if odd.isSome then
    ctx.broken.modify fun known => if known.contains ctx.current then known else known.push ctx.current
  let env ← getEnv
  let shown := plain marked
  -- (first in the whole term, which costs nothing; only if that finds one, with the proofs told apart)
  if shown.getUsedConstants.any (unwritten ctx env) then
    let (_, named) ← withLCtx {} {} do (outside shown).run #[]
    let lost := named.filter (unwritten ctx env)
    ctx.lost.modify fun known => lost.foldl (fun known c => if known.contains c then known else known.push c) known
  return shown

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
  let ci ← getConstInfo occ.1
  let type ← (prepare (ci.type.instantiateLevelParams ci.levelParams occ.2) : M Expr)
  for o in ← occurrences type do closure o
  modify fun (seen, out) => (seen, out.push (occ, type))

/-- Run `k` with a way to turn each of the terms `es` into the one that is shown, and with the declarations
of this project that they mention. With placeholders, every such constant becomes a free variable named by
its placeholder, and long names of bound variables are replaced. The free variable's type is the constant's
with the same replacements made in it: Lean prints from it the statement of a proof (`(⋯ : statement)`) and
the type of a coercion, and nothing of the real names may come back that way. `typeOf` gives, for a term
that is a value, the type it is printed under. -/
def withPlaceholders {α} (es : Array Expr) (k : (Expr → M Expr) → Array (Name × List Level) → M α)
    (typeOf : Expr → Option Expr := fun _ => none) : M α := do
  let ctx ← read
  let mut prepared : Std.HashMap Expr Expr := {}
  let mut direct := #[]
  for e in es do
    let p ← prepare e (typeOf e)
    prepared := prepared.insert e p
    direct ← occurrences p direct
  let ready (e : Expr) : M Expr := do
    match prepared[e]? with
    | some p => pure p
    | none => prepare e (typeOf e)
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
      -- A placeholder used at a universe level that nothing shows, or at two levels, carries the level in
      -- its name (`Def1.{0}`): the two uses are then two names, and say which is which.
      let levelled := (← getConstInfo occ.1).levelParams.length > 0 &&
        (phantomLevels (← getConstInfo occ.1) || (all.filter (·.1.1 == occ.1)).size > 1)
      let name := if levelled then Name.mkSimple s!"{ctx.names[occ.1]!}.\{{", ".intercalate (occ.2.map toString)}}" else ctx.names[occ.1]!
      withLocalDeclD name (← renameBinders (swap type)) fun x => go (i + 1) (map.insert occ x)
    else
      k (fun e => do renameBinders (swap (← ready e))) direct
  go 0 {}

/-- What the printed `text` of the terms hides and a reader must know. Lean does not print implicit and
instance arguments, so a declaration of this project that the terms use only there is not in the text at all:
the instances of this project are named, and (where placeholders are printed, so that it can be told) every
other declaration of this project that is used and does not show. -/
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
    let unseen := used.filter fun n =>
      !Meta.isInstanceCore env n && !hasWord text (shownAs n) && (text.splitOn (shownAs n ++ ".{")).length == 1
    unless unseen.isEmpty do
      out := out ++ s!"\n  -- implicit arguments, which the text above does not show, use: {", ".intercalate (unseen.map shownAs).toList}"
  return out

/-- `text` with the guillemets taken off the placeholders that carry a universe level: Lean prints the
variable named `Def1.{0}` as `«Def1.{0}»`. -/
def bare (text : String) : String := Id.run do
  let parts := text.splitOn "«"
  let mut out := parts.head!
  for part in parts.tail! do
    match part.splitOn "»" with
    | name :: rest@(_ :: _) =>
      let own := (name.splitOn ".{").length == 2 && name.endsWith "}" && (name.splitOn ".{").head!.all nameChar
      out := out ++ (if own then name else "«" ++ name ++ "»") ++ "»".intercalate rest
    | _ => out := out ++ "«" ++ part
  return out

def render (e : Expr) : M String := do
  let text := (← ppExpr e).pretty (width := 100)
  return if (← read).anon then bare text else text

def indent (s : String) (by_ : String := "  ") : String :=
  by_ ++ s.replace "\n" ("\n" ++ by_)

/-- `label` and then `text`: on the same line if `text` is one short line, otherwise under it, indented. -/
def under (label text : String) (by_ : String := "    ") : String :=
  if !text.contains '\n' && label.length + text.length < 96 then label ++ " " ++ text
  else label ++ "\n" ++ indent text by_

def shown (n : Name) : M Name := do
  let ctx ← read
  return if ctx.anon then ctx.names.getD n n else privateToUserName n

/-- The name a declaration is written out under, with its universe parameters (`def Def1.{u, v} : Prop`), so
that `Def1.{0, 1}` where it is used can be read: which level is which is their order here. (A theorem is not
used at levels: only a parameter that nothing in its statement shows is named.) -/
def heading (n : Name) : M String := do
  let ci ← getConstInfo n
  let levels := if phantomLevels ci || (!ci.levelParams.isEmpty && !(ci matches .thmInfo _)) then ".{" ++ ", ".intercalate (ci.levelParams.map toString) ++ "}" else ""
  return s!"{← shown n}{levels}"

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
        let mut out := s!"{word} {← heading n}"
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
    let mut out := under s!"inductive {← heading n} :" (← render (← rename v.type))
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
      -- (definitions of a `mutual` block: the others come with it, above or below, and the reader is told)
      let others ← match ← getConstInfo n with
        | .defnInfo v => (v.all.filter (· != n)).mapM shown
        | _ => pure []
      let together := if others.isEmpty then "" else
        s!"  -- defined together with {", ".intercalate (others.map toString)}: they refer to one another\n"
      let text := s!"{together}  -- defined by recursion; this is the equation Lean proved for it:\n{indent (← render (← rename type)) "    "}"
      return some (text, occs)
  catch _ => return none

def definition (n : Name) (ci : ConstantInfo) (value : Expr) : M String := do
  let env ← getEnv
  let isOpaque := ci matches .opaqueInfo _
  let word := if Meta.isInstanceCore env n then "instance" else if isOpaque then "opaque" else "def"
  let body? ← recursion? n
  -- (the value stands under the type that is printed after the name: that is what a reader knows of its type)
  withPlaceholders (typeOf := fun e => if e == value then some ci.type else none)
      (if isOpaque || body?.isSome then #[ci.type] else #[ci.type, value]) fun rename occs => do
    let head := under s!"{word} {← heading n} :" (← render (← rename ci.type))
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
      let text := under s!"theorem {← heading n} :" (← render (← rename v.type))
      return some <| text ++ (← hidden text occs)
  | .axiomInfo v => withPlaceholders #[v.type] fun rename occs => do
      let text := under s!"axiom {← heading n} :" (← render (← rename v.type))
      return some <| text ++ (← hidden text occs)
  | .inductInfo _ => if isStructure env n then some <$> structure_ n else some <$> inductive_ n
  | .defnInfo v => some <$> definition n ci v.value
  | .opaqueInfo v => some <$> definition n ci v.value
  | _ => return none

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
  -- (This project's modules are found as tools/Facts.lean finds them: the compiled file Lean loads is inside
  -- this folder and is not a downloaded package. A vendored library is among them, whatever its name.)
  let root := (← IO.FS.realPath ".").toString ++ System.FilePath.pathSeparator.toString
  let packages := root ++ (".lake" / "packages" : System.FilePath).toString ++ System.FilePath.pathSeparator.toString
  let mut ourConsts : Array Name := #[]
  for h : i in [0:imported.header.moduleNames.size] do
    let file := (← IO.FS.realPath (← findOLean imported.header.moduleNames[i])).toString
    if file.startsWith root && !file.startsWith packages then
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
      names := names.insert n ((suffix.splitOn ".").foldl .str base)
      kinds := kinds.insert n "part"
  -- (A name with a line break in it is reported below, `BREAK`; here and there it is shown on one line.)
  let shown (n : Name) : String := (((privateToUserName n).toString.replace "\r\n" "⏎").replace "\n" "⏎").replace "\r" "⏎"
  for n in wanted, token in tokens do
    IO.println s!"NAME {names[n]!} {kinds[n]!} {token} {shown n}"
  let ctxCore : Core.Context := { fileName := "<text>", fileMap := default, options := options, maxHeartbeats := 0 }
  let broken ← IO.mkRef (#[] : Array Name)
  let lost ← IO.mkRef (#[] : Array Name)
  let run (anon : Bool) : IO (Array (Name × String)) := do
    let act : M (Array (Name × String)) := do
      let mut out := #[]
      for n in wanted do
        if (derived? env n).isSome then continue
        -- (the names that are printed with a declaration and are in no term and no declaration by
        -- themselves: its universe parameters. A constructor is a declaration; a field is a variable of one.)
        let own := ((env.find? n).map (·.levelParams)).getD []
        if own.any lineBreak then broken.modify fun known => if known.contains n then known else known.push n
        if let some text ← withReader (fun c => { c with current := n }) (item n) then out := out.push (n, text)
      return out
    let (out, _, _) ← (act.run { names, anon, ours := ourConsts.foldl (·.insert ·) {}, asked := ← IO.mkRef {},
                                 classy := ← IO.mkRef {}, broken, lost }).toIO ctxCore { env }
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
  -- (first the declarations that are named so themselves, then those with such a name in them)
  for n in wanted.filter lineBreak ++ (← broken.get).filter (fun n => wanted.contains n && !lineBreak n) do
    IO.println s!"BREAK {shown n}"
  -- Then no declaration of this project may be used that is not written out: not in a term, shown or not
  -- (`unwritten`), and not by a name in the text, of a declaration that was written out or of any other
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
  for c in ← lost.get do
    leaked := leaked.insert (spelled c)
    IO.println s!"LEAK {shown c}"
  for word in words anonText do
    let parts := word.splitOn "."
    for k in [1:parts.length + 1] do
      let start := ".".intercalate (parts.take k)
      if ours.contains start && !leaked.contains start then
        leaked := leaked.insert start
        IO.println s!"LEAK {start}"
  IO.println "DONE"
  return 0
