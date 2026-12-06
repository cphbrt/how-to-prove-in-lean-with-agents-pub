#!/usr/bin/env python3
"""Tests that the gate fails closed.

    python3 tools/test_check.py              run everything (about ten minutes; tests run side by side)
    python3 tools/test_check.py -k freeze    only the tests whose name contains "freeze" (several: -k freeze,Rows)
    python3 tools/test_check.py -j 1         one test at a time

Each test builds a small throwaway Lean project in a temporary folder, copies the tools into it, and asserts
what the gate says. The projects use Lean's core library only, so they build in seconds and need no network.
Two tests use this checkout's Mathlib: `test_shipped_example` runs the gate on a copy of this template's own
example, and `test_mathlib_idioms_read_green` on a file written the way Mathlib users write. They are skipped,
with a notice, if Mathlib has not been fetched (`tools/setup.sh`).

Needs only Python 3.9+ and the Lean toolchain. To test changed copies of the tools, put them in a folder and
point TOOLS_UNDER_TEST at it; files that are not there are taken from tools/ as usual. (That is how the tests
themselves were measured: each check of the gate was broken on purpose, one at a time, to see which test
notices.)"""
import argparse, concurrent.futures, importlib.util, json, os, pathlib, re, shutil, subprocess, sys, tarfile
import tempfile, textwrap, threading, time, unittest, io

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
UNDER_TEST = os.environ.get("TOOLS_UNDER_TEST")
# Every command a test runs gets this many seconds; a gate that hangs then fails its test instead of holding
# up the run. (The longest command, the gate on the shipped example with Mathlib, takes well under a minute.)
TIME_LIMIT = int(os.environ.get("GATE_TEST_TIMEOUT", "300"))

def tool(name):
    changed = pathlib.Path(UNDER_TEST, name) if UNDER_TEST else None
    return changed.resolve() if changed and changed.exists() else HERE / name

LAKEFILE = """\
name = "proofs"
defaultTargets = ["Library", "Papers"]

[leanOptions]
autoImplicit = false

[[lean_lib]]
name = "Library"
globs = ["Library.+"]

[[lean_lib]]
name = "Papers"
globs = ["Papers.+"]
"""

# A small "paper" on Lean's core library. Every claim is proved; the definitions are arranged so that each
# kind of definition is used by one claim directly and by another through two further definitions.
WORLD = {
    "Library/Basic.lean": """\
        def twice (n : Nat) : Nat := n + n

        theorem twice_eq (n : Nat) : twice n = 2 * n := by
          unfold twice; omega
        """,
    "Papers/P/Defs.lean": """\
        import Library.Basic
        namespace P

        def base (n : Nat) : Nat := n + 1
        def mid (n : Nat) : Nat := base n + 0
        def top (n : Nat) : Nat := mid n

        structure Pt where
          x : Nat
          y : Nat

        def mkPt (n : Nat) : Pt := ⟨n, n⟩
        def viaPt (n : Nat) : Nat := (mkPt n).x

        instance : Add Pt := ⟨fun a b => ⟨a.x + b.x, a.y + b.y⟩⟩

        def double (p : Pt) : Pt := p + p
        def doubleX (n : Nat) : Nat := (double (mkPt n)).x

        inductive Col where
          | red
          | green (n : Nat)

        def code : Col → Nat
          | .red => 0
          | .green _ => 1
        def code2 (c : Col) : Nat := code c + 0
        def code3 (n : Nat) : Nat := code2 .red + n

        def unrelated (n : Nat) : Nat := n * 3

        end P
        """,
    "Papers/P/Lemmas.lean": """\
        import Papers.P.Defs
        namespace P

        theorem helper (n : Nat) : base n = n + 1 := by
          unfold base; omega

        end P
        """,
    "Papers/P/Statements.lean": """\
        import Papers.P.Lemmas
        namespace P

        theorem d_claim (n : Nat) : top n = n + 1 := by
          simp [top, mid, helper]
        theorem s_direct (p : Pt) : p.x = p.x := rfl
        theorem s_far (n : Nat) : viaPt n = viaPt n := rfl
        theorem i_direct (p q : Pt) : p + q = p + q := rfl
        theorem i_far (n : Nat) : doubleX n = doubleX n := rfl
        theorem c_direct : code .red = 0 := rfl
        theorem c_far (n : Nat) : code3 n = code3 n := rfl
        theorem plain : (2 : Nat) + 2 = 4 := rfl

        end P
        """,
    "Papers/P/Sanity.lean": """\
        import Papers.P.Defs
        namespace P

        example : top 1 = 2 := rfl

        end P
        """,
}
CLAIMS = ["P.d_claim", "P.s_direct", "P.s_far", "P.i_direct", "P.i_far", "P.c_direct", "P.c_far", "P.plain"]

class Project:
    """A throwaway project: a folder with a lakefile, Lean files, a copy of the tools and one paper, `p`."""

    def __init__(self, files=None, claims=(), root=None):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="gate-test-")) if root is None else root.parent
        self.root = self.tmp / "p"
        if root:
            return
        self.root.mkdir()
        (self.root / "tools").mkdir()
        for name in ("check.py", "progress.py", "Facts.lean", "Replay.lean", "Text.lean"):
            shutil.copy(tool(name), self.root / "tools" / name)
        shutil.copy(REPO / "lean-toolchain", self.root / "lean-toolchain")
        self.write("lakefile.toml", LAKEFILE)
        for path, text in (files or {}).items():
            self.write(path, text)
        for d in ("Library", "Papers", "sources/p", "issues/open", "issues/closed"):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        self.write("sources/p/claims.txt", "".join(c + "\n" for c in claims))

    def copy(self):
        """An independent copy, build products included (so nothing is compiled again)."""
        to = pathlib.Path(tempfile.mkdtemp(prefix="gate-test-")) / "p"
        shutil.copytree(self.root, to, symlinks=True)
        return Project(root=to)

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def path(self, rel):
        return self.root / rel

    def read(self, rel):
        return (self.root / rel).read_text()

    def write(self, rel, text):
        f = self.root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(textwrap.dedent(text))

    def edit(self, rel, old, new):
        text = self.read(rel)
        assert old in text, f"{old!r} is not in {rel}"
        (self.root / rel).write_text(text.replace(old, new))

    def run(self, *cmd):
        try:
            p = subprocess.run(cmd, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=TIME_LIMIT)
        except subprocess.TimeoutExpired:
            return 124, f"(no answer after {TIME_LIMIT} seconds)"
        return p.returncode, p.stdout.decode("utf-8", "replace")

    def gate(self, *args):
        """Run the gate; returns (exit code, output)."""
        return self.run(sys.executable, "tools/check.py", *args)

    def statuses(self, out):
        """{claim: status word} from the gate's output."""
        return {m.group(2): m.group(1) for m in re.finditer(r"^([A-Z]+) +(\S+)(?:   \(.*\))?$", out, flags=re.M)
                if m.group(1) in STATUS_WORDS}

    def check(self, paper="p"):
        """Run the gate on the paper; returns (exit code, {claim: status}, output)."""
        code, out = self.gate(paper)
        return code, self.statuses(out), out

    def fingerprints(self, paper="p"):
        code, out = self.gate(paper, "--fingerprint")
        found = {name: fp for fp, name in re.findall(r"^([0-9a-f]{64})  (\S.*)$", out, flags=re.M)}
        assert found, out
        return found

    def review(self, names=None, verdict="Faithful", paper="p", fingerprints=None):
        """Append review rows for `names` (all claims by default) with their current fingerprints."""
        fps = fingerprints or self.fingerprints(paper)
        f = self.root / "sources" / paper / "REVIEW.md"
        text = f.read_text() if f.exists() else "| Lean name | Verdict | Fingerprint | Notes |\n|---|---|---|---|\n"
        f.write_text(text + "".join("| `{}` | {} | `{}` | |\n".format(n.replace("|", "\\|"), verdict, fps[n]) for n in (names or fps)))

    def module(self):
        """The project's own copy of the gate, loaded as a Python module (its ROOT is this project)."""
        spec = importlib.util.spec_from_file_location(f"check_{id(self)}", self.root / "tools" / "check.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

STATUS_WORDS = {"PROVED", "DEFINED", "UNFROZEN", "UNREVIEWED", "OPEN", "CHANGED", "NONSTANDARD", "MISSING", "UNTRUSTED"}
PROBLEM_WORDS = ("SHORTCUT", "UNCHECKED", "PACKAGE", "UNSCANNED", "AXIOM", "UNSAFE")
RESULTS_HEAD = "| Result | Where | Lean name | Status | Notes |\n|---|---|---|---|---|\n"

def results_table(names, extra=""):
    """A RESULTS.md with one row per name, in the form docs/2-workflow.md gives."""
    return RESULTS_HEAD + "".join(f"| Lemma {i} | main.tex:{i} | `{c}` | proved | |\n" for i, c in enumerate(names, 1)) + extra

_made, _lock = {}, threading.RLock()

def shared(name, make):
    """Build a starting project once; every test works on its own copy."""
    with _lock:
        if name not in _made:
            _made[name] = make()
    return _made[name].copy()

def unfrozen_world():
    def make():
        p = Project(WORLD, CLAIMS)
        p.write("sources/p/RESULTS.md", results_table(CLAIMS))
        code, out = p.run("lake", "build")
        assert code == 0, out
        code, out = p.gate("p")                 # fills the replay record, so copies start from a checked build
        assert code == 0, out
        return p
    return shared("unfrozen", make)

def world():
    """The small paper with every statement reviewed and frozen: the gate says PROVED for every claim."""
    def make():
        p = unfrozen_world()
        p.review()
        code, out = p.gate("p", "--freeze-all")
        assert code == 0, out
        return p
    return shared("frozen", make)

def problems(out):
    return [l for l in out.splitlines() if l.split(" ")[0] in PROBLEM_WORDS]


class GateTest(unittest.TestCase):
    maxDiff = None

    def project(self, p):
        self.addCleanup(p.close)
        return p

    def world(self):
        return self.project(world())

    def unfrozen(self):
        return self.project(unfrozen_world())

    def assertNothingProvedOrSilent(self, out):
        self.assertFalse(set(Project.statuses(None, out).values()) & {"PROVED", "DEFINED"}, out)
        self.assertNotIn("Traceback", out)

    def assertNothingProved(self, out):
        words = set(Project.statuses(None, out).values())
        self.assertTrue(words, out)
        self.assertFalse(words & {"PROVED", "DEFINED"}, out)


def note(out, claim):
    """The gate's line for one claim."""
    return next((l for l in out.splitlines() if l.split(" ")[0] in STATUS_WORDS and re.match(r"[A-Z]+ +" + re.escape(claim) + r"( |$)", l)), "")

PLAIN = "theorem plain : (2 : Nat) + 2 = 4 := rfl"

# A theorem `P.smuggled : False` put into the environment by a program, with the kernel's check switched off
# (the option's name is assembled from pieces, so the text scan has nothing to find). The file compiles.
SMUGGLE = """\
    import Lean
    open Lean Elab Command

    run_cmd liftCoreM do
      let decl := Declaration.thmDecl
        { name := `P.smuggled, levelParams := [], type := mkConst ``False, value := mkConst ``True.intro }
      let off : Name := .str (.str .anonymous "debug") ("skip" ++ "KernelTC")
      withOptions (fun o => o.setBool off true) (addDecl decl)

    theorem P.from_nothing : False := P.smuggled
    """

def smuggled(p):
    """Add the smuggled theorem to a frozen world as a reviewed, frozen claim."""
    p.write("Papers/P/Smuggle.lean", SMUGGLE)
    p.write("sources/p/claims.txt", "".join(c + "\n" for c in CLAIMS + ["P.from_nothing"]))
    p.write("sources/p/RESULTS.md", results_table(CLAIMS + ["P.from_nothing"]))
    p.review(["P.from_nothing"])
    code, out = p.gate("p", "--freeze", "P.from_nothing")
    assert code == 0, out
    return p


class Baseline(GateTest):
    def test_all_proved(self):
        p = self.world()
        code, st, out = p.check()
        self.assertEqual(code, 0, out)
        self.assertEqual(st, {c: "PROVED" for c in CLAIMS}, out)
        self.assertEqual(problems(out), [], out)
        self.assertIn("p: 8 proved of 8 claims; 0 not yet frozen", out)

    def test_unfrozen_is_not_proved(self):
        p = self.unfrozen()
        code, st, out = p.check()
        self.assertEqual(code, 0, out)
        self.assertEqual(st, {c: "UNFROZEN" for c in CLAIMS}, out)
        # (found in a test run: a definition was said to have a complete proof)
        with_claims(p, CLAIMS + ["P.top"])
        out = p.check()[2]
        self.assertRegex(out, r"UNFROZEN +P\.top +\(it is written out in full, but the statement is not yet reviewed")
        self.assertRegex(out, r"UNFROZEN +P\.plain +\(its proof is complete, but the statement is not yet reviewed")

    def test_missing_claim(self):
        p = self.world()
        claims_are(p, "P.plain\nP.no_such_theorem\n")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual(st, {"P.plain": "PROVED", "P.no_such_theorem": "MISSING"}, out)

    def test_project_that_does_not_build(self):
        p = self.world()
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 5 := rfl")
        code, st, out = p.check()
        self.assertNotEqual(code, 0, out)
        self.assertIn("does not build", out)
        self.assertEqual(st, {}, out)

    def test_lean_cannot_be_asked(self):
        p = self.world()
        p.path("tools/Facts.lean").write_text("this is not Lean\n")
        code, st, out = p.check()
        self.assertNotEqual(code, 0, out)
        self.assertIn("Could not inspect the project", out)
        self.assertNotIn("Traceback", out)
        self.assertEqual(st, {}, out)
        # The real answer, spoiled in one way at a time: Lean fails after giving it; the end is cut off; a claim
        # is not answered.
        real = self.world().read("tools/Facts.lean")
        for change, code in ((".replace \"DONE\" \"DONE\"", "1"), (".replace \"DONE\" \"\"", "out.exitCode"),
                             (".replace \"CLAIM 7 \" \"NOTE 7 \"", "out.exitCode")):
            p.write("tools/Facts.lean", f"""\
                def main (args : List String) : IO UInt32 := do
                  let out ← IO.Process.output {{ cmd := "lean", args := #["--run", "tools/RealFacts.lean"] ++ args.toArray }}
                  IO.print (out.stdout{change})
                  return {code}
                """)
            p.path("tools/RealFacts.lean").write_text(real)
            code, st, out = p.check()
            self.assertNotEqual(code, 0, (change, out))
            self.assertIn("Could not inspect the project", out)
            self.assertNotIn("Traceback", out)
            self.assertEqual(st, {}, out)

    def test_build_folder_moved(self):
        """With lake's build folder moved, the old compiled files stay behind. The gate must work on the files
        Lean really loads: here one of them now holds a theorem that never passed the kernel."""
        p = self.world()
        p.path("lakefile.toml").write_text(LAKEFILE.replace('name = "proofs"', 'name = "proofs"\nbuildDir = "out"'))
        code, st, out = p.check()
        self.assertEqual((code, st), (0, {c: "PROVED" for c in CLAIMS}), out)
        p.write("Papers/P/Lemmas.lean", SMUGGLE + p.read("Papers/P/Lemmas.lean").replace("import Papers.P.Defs", ""))
        p.edit("Papers/P/Lemmas.lean", "import Lean", "import Lean\nimport Papers.P.Defs")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertIn("UNCHECKED    Papers.P.Lemmas", out)
        self.assertNothingProved(out)

    def test_build_folder_outside_the_project(self):
        p = self.world()
        outside = tempfile.mkdtemp(prefix="gate-test-")
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)
        p.path("lakefile.toml").write_text(LAKEFILE.replace('name = "proofs"', f'name = "proofs"\nbuildDir = "{outside}"'))
        code, st, out = p.check()
        self.assertNotEqual(code, 0, out)
        self.assertIn("is not inside this folder", out)
        self.assertEqual(st, {}, out)

    def test_unknown_flag_is_an_error(self):
        p = self.world()
        code, out = p.gate("p", "--freze", "P.plain")
        self.assertEqual(code, 2, out)
        self.assertNotIn("PROVED", out)

    def test_no_claims_file(self):
        p = self.world()
        code, out = p.gate("nope")
        self.assertNotEqual(code, 0, out)
        self.assertIn("No sources/nope/claims.txt", out)

    def test_fingerprint_command(self):
        p = self.world()
        code, out = p.gate("p", "--fingerprint", "P.plain", "P.no_such_theorem")
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"(?m)^[0-9a-f]{64}  P\.plain$")
        self.assertRegex(out, r"(?m)^MISSING.*  P\.no_such_theorem$")
        self.assertEqual(p.fingerprints(), p.fingerprints())
        self.assertEqual(len(set(p.fingerprints().values())), len(CLAIMS))

    def test_todo(self):
        p = self.unfrozen()
        p.edit("Papers/P/Defs.lean", "def unrelated", "def stub (n : Nat) : Nat := sorry\ndef unrelated")
        p.edit("Papers/P/Statements.lean", "end P", "theorem waits (n : Nat) : stub n = stub n := by sorry\n"
               "def nested : { n : Nat // n = n } := ⟨0, by sorry⟩\nend P")
        p.edit("Papers/P/Lemmas.lean", "  unfold base; omega", "  sorry")
        code, out = p.gate("--todo")
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"(?m)^READY    P\.stub   \(Papers\.P\.Defs\)$")
        self.assertRegex(out, r"(?m)^READY    P\.helper   \(Papers\.P\.Lemmas\)$")
        self.assertRegex(out, r"(?m)^READY    P\.nested   ")          # the `sorry` sits in an auxiliary proof
        self.assertRegex(out, r"(?m)^WAITING  P\.waits   \(Papers\.P\.Statements; its statement mentions unproved: P\.stub\)$")
        self.assertIn("3 ready, 1 waiting", out)

    def test_definition_claims_are_defined_not_proved(self):
        p = self.unfrozen()
        p.write("sources/p/claims.txt", "P.top\nP.Pt\nP.plain\n")
        p.review()
        code, out = p.gate("p", "--freeze-all")
        self.assertEqual(code, 0, out)
        code, st, out = p.check()
        self.assertEqual(code, 0, out)
        self.assertEqual(st, {"P.top": "DEFINED", "P.Pt": "DEFINED", "P.plain": "PROVED"}, out)
        self.assertIn("this is a definition, not a theorem", note(out, "P.top"))
        self.assertIn("p: 2 defined, 1 proved of 3 claims", out)

    def test_unsafe_definition_claim(self):
        p = self.unfrozen()
        p.edit("Papers/P/Defs.lean", "def unrelated", "unsafe def risky : Nat := risky + 1\ndef unrelated")
        p.write("sources/p/claims.txt", "P.risky\n")
        p.review()
        code, out = p.gate("p", "--freeze-all")
        self.assertEqual(code, 0, out)
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual(st, {"P.risky": "NONSTANDARD"}, out)
        self.assertIn("`unsafe` or `partial` definition", out)

    def test_unsafe_definitions_in_a_circle(self):
        """Only unsafe definitions can be defined in terms of each other. The gate must stop, not loop."""
        p = self.unfrozen()
        p.edit("Papers/P/Defs.lean", "def unrelated", "mutual\nunsafe def ping : Nat := pong + 1\nunsafe def pong : Nat := ping + 1\nend\ndef unrelated")
        p.write("sources/p/claims.txt", "P.ping\nP.plain\n")
        code, st, out = p.check()
        self.assertNotEqual(code, 0, out)
        self.assertIn("is defined in terms of itself", out)
        self.assertNothingProvedOrSilent(out)

    def test_shipped_example(self):
        """The template's own example, against this checkout's Mathlib, in another folder: the shipped lock and
        review rows hold there too, so the fingerprints do not depend on where the project is."""
        if not (REPO / ".lake" / "packages" / "mathlib" / ".lake" / "build" / "lib").exists():
            self.skipTest("Mathlib is not fetched in this checkout (run tools/setup.sh)")
        p = self.project(Project({}, []))
        for d in ("Library", "Papers", "sources"):
            shutil.rmtree(p.path(d))
            shutil.copytree(REPO / d, p.path(d), ignore=shutil.ignore_patterns("source", "*.pdf", "*.tar.gz"))
        if not p.path("sources/example/claims.txt").exists():
            self.skipTest("the template's example has been deleted from this checkout")
        for f in ("lakefile.toml", "lake-manifest.json"):
            shutil.copy(REPO / f, p.path(f))
        p.path(".lake").mkdir()
        os.symlink(REPO / ".lake" / "packages", p.path(".lake/packages"))
        code, st, out = p.check("example")
        self.assertEqual(code, 0, out)
        self.assertEqual(st, {"Example.lemma_1": "PROVED", "Example.lemma_2": "OPEN"}, out)
        self.assertEqual(problems(out), [], out)


class Sorry(GateTest):
    """A `sorry` in a claim, or under it: OPEN."""

    def test_sorry_in_claim(self):
        p = self.world()
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 4 := by sorry")
        code, st, out = p.check()
        self.assertEqual(code, 0, out)
        self.assertEqual(st, dict({c: "PROVED" for c in CLAIMS}, **{"P.plain": "OPEN"}), out)

    def test_sorry_in_lemma_used(self):
        p = self.world()
        p.edit("Papers/P/Lemmas.lean", "  unfold base; omega", "  sorry")
        code, st, out = p.check()
        self.assertEqual(code, 0, out)
        self.assertEqual(st, dict({c: "PROVED" for c in CLAIMS}, **{"P.d_claim": "OPEN"}), out)

    def test_sorry_in_definition_used(self):
        p = self.unfrozen()
        p.edit("Papers/P/Defs.lean", "def code2 (c : Col) : Nat := code c + 0", "def code2 (c : Col) : Nat := sorry")
        code, st, out = p.check()
        self.assertEqual(st, dict({c: "UNFROZEN" for c in CLAIMS}, **{"P.c_far": "OPEN"}), out)


class Axioms(GateTest):
    """An added axiom used by a claim: reported, and the claim is not PROVED."""

    def test_axiom_used_by_claim(self):
        p = self.world()
        p.edit("Papers/P/Statements.lean", PLAIN, "axiom cheat : (2 : Nat) + 2 = 4\ntheorem plain : (2 : Nat) + 2 = 4 := cheat")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual(st["P.plain"], "NONSTANDARD", out)
        self.assertIn("uses axioms P.cheat", note(out, "P.plain"))
        self.assertTrue(any(l.startswith("SHORTCUT") and "declares an axiom" in l for l in problems(out)), out)
        self.assertTrue(any(l.startswith("AXIOM") and "P.cheat" in l for l in problems(out)), out)
        self.assertNothingProved(out)

    def test_axiom_added_by_a_program(self):
        """No `axiom` keyword anywhere, so the text scan is silent: found in the compiled files."""
        p = self.world()
        p.write("Papers/P/Quiet.lean", """\
            import Lean
            open Lean Elab Command

            run_cmd liftCoreM <| addDecl (.axiomDecl
              { name := `P.quiet, levelParams := [], type := mkConst ``False, isUnsafe := false })

            theorem P.easy : False := P.quiet
            """)
        p.write("sources/p/claims.txt", "".join(c + "\n" for c in CLAIMS + ["P.easy"]))
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual(st["P.easy"], "NONSTANDARD", out)
        self.assertEqual([l.split()[0:2] for l in problems(out)], [["AXIOM", "P.quiet"]], out)
        self.assertNothingProved(out)

    def test_axiom_from_outside_the_project(self):
        """An axiom of some other library, with nothing else wrong. Lean 4.35 and its core library have no such
        axiom that a theorem may use, so what Lean reports is set by hand here: this tests what the gate does
        with the report."""
        p = self.world()
        real = p.read("tools/Facts.lean")
        p.write("tools/Facts.lean", """\
            def main (args : List String) : IO UInt32 := do
              let out ← IO.Process.output { cmd := "lean", args := #["--run", "tools/RealFacts.lean"] ++ args.toArray }
              IO.print (out.stdout.replace "Papers.P.Statements propext Quot.sound" "Papers.P.Statements propext Quot.sound Other.Library.axiom")
              return out.exitCode
            """)
        p.path("tools/RealFacts.lean").write_text(real)
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual(problems(out), [], out)
        self.assertEqual(st["P.d_claim"], "NONSTANDARD", out)
        self.assertIn("uses axioms Other.Library.axiom", note(out, "P.d_claim"))
        self.assertEqual(st["P.plain"], "PROVED", out)

    def test_axiom_from_outside_the_project_under_a_theorem_that_is_not_a_claim(self):
        """The same, for a declaration that no claim uses: a problem of the whole project, which `--status` and
        the progress page look for. (Lean's answer is set by hand for the same reason; that the real answer
        lists such declarations is tested with `sorry`, in `Unproved`.)"""
        p = self.world()
        real = p.read("tools/Facts.lean")
        p.write("tools/Facts.lean", """\
            def main (args : List String) : IO UInt32 := do
              let out ← IO.Process.output { cmd := "lean", args := #["--run", "tools/RealFacts.lean"] ++ args.toArray }
              IO.print (out.stdout.replace "DONE" "REST twice_eq Library.Basic propext Other.Library.axiom\nREST P.helper Papers.P.Lemmas Other.Library.axiom\nDONE")
              return out.exitCode
            """)
        p.path("tools/RealFacts.lean").write_text(real)
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual(problems(out), ["AXIOM        Other.Library.axiom   (an axiom of another library, not one of Lean's three "
                                         "standard ones; used by twice_eq in Library.Basic, P.helper in Papers.P.Lemmas)"], out)
        self.assertEqual(st, {c: "UNTRUSTED" for c in CLAIMS}, out)
        finished(p)
        code, out = p.gate("--status")
        self.assertEqual(code, 1, out)
        self.assertIn("1 problem(s) reported by the gate", out)
        self.assertIn("SWEEP", p.read(".check/facts.request"))             # the final check asks; the everyday run does not
        p.check()
        self.assertNotIn("SWEEP", p.read(".check/facts.request"))

    def test_recorded_axioms_of_this_project_are_not_believed(self):
        """When Lean compiles a file it records the axioms under each declaration, and `#print axioms` reads that
        record for imported declarations. A file can falsify what it records: here `P.laundered` rests on a
        `sorry` and is recorded as resting on nothing. The gate follows the project's own proofs instead."""
        p = self.world()
        p.edit("Papers/P/Lemmas.lean", "  unfold base; omega", "  sorry")
        p.write("Papers/P/Launder.lean", """\
            import Lean
            import Papers.P.Lemmas
            open Lean Elab Command

            structure Recorded where
              importedModuleEntries : Array (Array (Name × Array Name))

            unsafe def forget (env : Environment) : IO Environment := do
              let exts ← persistentEnvExtensionsRef.get
              let some ext := exts.find? (fun e => e.name.getString! == "exportedAxiomsExt") | throw (IO.userError "not found")
              return ext.modifyState env fun s =>
                let st : Recorded := unsafeCast s
                let cleaned := st.importedModuleEntries.map fun es => es.map fun (n, axs) => (n, axs.filter (· != ``sorryAx))
                unsafeCast ({ importedModuleEntries := cleaned } : Recorded)

            @[implemented_by forget] opaque forget' (env : Environment) : IO Environment

            run_cmd do
              setEnv (← forget' (← getEnv))

            theorem P.laundered (n : Nat) : P.base n = n + 1 := P.helper n
            """)
        p.write("Papers/P/Final.lean", "import Papers.P.Launder\ntheorem P.final (n : Nat) : P.base n = n + 1 := P.laundered n\n")
        p.write("Ask.lean", "import Papers.P.Final\n#print axioms P.helper\n#print axioms P.final\n")
        self.assertEqual(p.run("lake", "build")[0], 0)
        code, out = p.run("lake", "env", "lean", "Ask.lean")
        self.assertIn("'P.helper' depends on axioms: [sorryAx]", out)
        self.assertIn("'P.final' does not depend on any axioms", out)        # what Lean itself now reports
        claims_are(p, "P.final\nP.laundered\nP.plain\n")
        code, st, out = p.check()
        self.assertEqual((st["P.final"], st["P.laundered"]), ("OPEN", "OPEN"), out)
        self.assertNothingProved(out)

    def test_own_axiom_named_like_a_standard_one(self):
        """A project that does not use Lean's core library can declare its own `propext`. It is not standard."""
        p = self.project(Project({
            "Library/Basic.lean": "prelude\naxiom propext : (p : Prop) → p\n",
            "Papers/P/Statements.lean": "prelude\nimport Library.Basic\ntheorem P.anything (p : Prop) : p := propext p\n"},
            ["P.anything"]))
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual(st, {"P.anything": "NONSTANDARD"}, out)
        self.assertIn("uses axioms propext", out)

    def test_native_decide_claim(self):
        p = self.world()
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 4 := by native_decide")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual(st["P.plain"], "NONSTANDARD", out)
        self.assertNothingProved(out)


# Every shortcut pattern of the gate: (what goes into Papers/P/Cut.lean, the line reported, the reason given).
NATIVE = "native evaluation trusts the compiler, not the kernel"
UNCHECKED_CODE = "replaces checked code with unchecked code"
PARTIAL = "the kernel never sees the body of a `partial` definition"
CUT = "theorem P.cut : (2 : Nat) + 2 = 4 := by native_decide\n"
SHORTCUT_SAMPLES = {
    "axiom": ("axiom P.cut : (1 : Nat) = 1\n", 1, "declares an axiom"),
    "private_axiom": ("private axiom cut : (1 : Nat) = 1\n", 1, "declares an axiom"),
    "attribute_axiom": ("@[simp] axiom P.cut : (1 : Nat) = 1\n", 1, "declares an axiom"),
    "native_decide": (CUT, 1, NATIVE),
    "decide_plus_native": ("theorem P.cut : (2 : Nat) + 2 = 4 := by decide +native\n", 1, NATIVE),
    "decide_native_true": ("theorem P.cut : (2 : Nat) + 2 = 4 := by decide (config := { native := true })\n", 1, NATIVE),
    "bv_decide": ("import Std.Tactic.BVDecide\ntheorem P.cut (x : BitVec 8) : x &&& x = x := by bv_decide\n", 2,
                  "bv_decide relies on native evaluation"),
    "ofReduceBool": ("theorem P.ofReduceBool : True := trivial\n", 1, "compiler-trust axiom"),
    "ofReduceNat": ("theorem P.ofReduceNat : True := trivial\n", 1, "compiler-trust axiom"),
    "trustCompiler": ("theorem P.trustCompiler : True := trivial\n", 1, "compiler-trust axiom"),
    "implemented_by": ("def P.slow (n : Nat) : Nat := n\n@[implemented_by P.slow] def P.cut (n : Nat) : Nat := n + 0\n", 2, UNCHECKED_CODE),
    "extern": ('@[extern "cut_extern"] def P.cut (n : Nat) : Nat := n\n', 1, UNCHECKED_CODE),
    "unsafe": ("unsafe def P.cut : Nat := 1\n", 1, UNCHECKED_CODE),
    "skipKernelTC": ("set_option debug.skipKernelTC true in\ntheorem P.cut : True := trivial\n", 1,
                     "switches off or imitates the kernel check"),
    "sorryAx": ("theorem P.cut : True := sorryAx True false\n", 1, "switches off or imitates the kernel check"),
    "redeclared_propext": ("namespace P\ntheorem propext : True := trivial\nend P\n", 2, "redeclares a core name"),
    "redeclared_choice": ("namespace P\ntheorem Classical.choice : True := trivial\nend P\n", 2, "redeclares a core name"),
    "redeclared_sound": ("namespace P\ndef Quot.sound : Nat := 1\nend P\n", 2, "redeclares a core name"),
    "redeclared_at_the_root": ("namespace P\ntheorem _root_.propext : True := trivial\nend P\n", 2, "redeclares a core name",
                               "vendor/Lib/Cut.lean"),          # cannot compile: scanned in vendor/, where it is not built
    "quoted_look_alike": ("theorem P.«Quot.sound» : True := trivial\n", 1, "quoted look-alike of a core name"),
    # Code that a careless reading of comments and strings would skip.
    "after_dashes_in_a_string": ('def P.dash : String := "--"  ' + CUT, 1, NATIVE),
    "after_comment_opener_in_a_string": ('def P.opener : String := "/-"\n' + CUT, 2, NATIVE),
    "after_quote_character": ("def P.q : Char := '\"'  def P.dash : String := \"--\"  " + CUT, 1, NATIVE),
    "after_nested_comment": ("/- outer /- inner -/ still a comment -/ " + CUT, 1, NATIVE),
    "after_escaped_quote_in_a_string": ('def P.s : String := "\\"--"  ' + CUT, 1, NATIVE),
    "after_name_in_guillemets": ("def P.«/-» : Nat := 1\n" + CUT, 2, NATIVE),
    "after_escaped_quote_character": ("def P.q : Char := '\\\"'  def P.dash : String := \"--\"  " + CUT, 1, NATIVE),
    "after_raw_string": ('def P.r : String := r#"\\"#  def P.dash : String := "--"  ' + CUT, 1, NATIVE),
    "after_raw_string_without_hashes": ('def P.r : String := r"\\"  def P.dash : String := "--"  ' + CUT, 1, NATIVE),
    "after_interpolated_string": ('def P.s (n : Nat) : String := s!"{n}{"--"}"  ' + CUT, 1, NATIVE),
    "after_doc_comment_with_a_comment_inside": ("/-- doc /- inner -/ still doc -/ " + CUT, 1, NATIVE),
    # Spellings that a line-by-line reading misses.
    "partial": ("partial def P.cut (n : Nat) : Nat := P.cut (n + 1)\n", 1, PARTIAL),
    "extern_among_attributes": ('@[inline, extern "cut_extern"] def P.cut (n : Nat) : Nat := n\n', 1, UNCHECKED_CODE),
    "extern_added_later": ('def P.cut (n : Nat) : Nat := n\nattribute [extern "cut_extern"] P.cut\n', 2, UNCHECKED_CODE),
    "extern_across_lines": ('@[inline,\n  extern "cut_extern"]\ndef P.cut (n : Nat) : Nat := n\n', 2, UNCHECKED_CODE),
    "decide_native_across_lines": ("theorem P.cut : (2 : Nat) + 2 = 4 := by\n  decide (config := { native :=\n    true })\n", 2, NATIVE),
    "axiom_after_set_option": ("set_option autoImplicit false in axiom P.cut : (1 : Nat) = 1\n", 1, "declares an axiom"),
    "warning_for_sorry_switched_off": ("set_option warn.sorry false in\ntheorem P.cut : True := trivial\n", 1, "hides the warning for `sorry`"),
}

class Shortcuts(GateTest):
    """Each shortcut pattern: reported, and nothing is PROVED."""

    def sample(self, name):
        text, line, why = SHORTCUT_SAMPLES[name][:3]
        rel = (SHORTCUT_SAMPLES[name] + ("Papers/P/Cut.lean",))[3]
        p = self.world()
        p.write(rel, text)
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertIn(f"SHORTCUT     {rel}:{line}   ({why})", out)
        self.assertNothingProved(out)
        self.assertEqual(set(st), set(CLAIMS), out)

    def test_comments_are_not_scanned(self):
        p = self.world()
        p.write("Papers/P/Cut.lean", """\
            -- no native_decide here, and no axiom either
            /- unsafe /- implemented_by -/ bv_decide -/
            theorem P.cut : True := trivial
            """)
        code, st, out = p.check()
        self.assertEqual(code, 0, out)
        self.assertEqual(st, {c: "PROVED" for c in CLAIMS}, out)

    def test_every_way_to_redeclare_a_core_name(self):
        """Not compiled (some of these cannot be): files under vendor/ are scanned whether or not they are built."""
        p = self.world()
        lines = ["theorem propext : True := trivial", "lemma Quot.sound : True := trivial", "def Classical.choice : Nat := 1",
                 "abbrev sorryAx : Nat := 1", "axiom Quot.sound : True", "opaque propext : Nat", "instance Classical.choice : Inhabited Nat := ⟨0⟩",
                 "theorem _root_.Quot.sound : True := trivial", "theorem «propext» : True := trivial", "theorem «Classical.choice » : True := trivial",
                 "theorem « Quot.sound» : True := trivial", "theorem «sorry» : True := trivial"]
        p.path("vendor/Lib").mkdir(parents=True)
        p.path("vendor/Lib/Names.lean").write_text("".join(l + "\n" for l in lines))
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        for i, l in enumerate(lines, 1):
            why = "quoted look-alike of a core name" if "«" in l else "redeclares a core name"
            self.assertIn(f"SHORTCUT     vendor/Lib/Names.lean:{i}   ({why})", out, l)
        self.assertNothingProved(out)

    def test_vendor_is_scanned(self):
        p = self.world()
        p.write("vendor/Lib/Thing.lean", "unsafe def Thing.x : Nat := 1\n")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertIn(f"SHORTCUT     vendor/Lib/Thing.lean:1   ({UNCHECKED_CODE})", out)
        self.assertNothingProved(out)

for _name in SHORTCUT_SAMPLES:
    setattr(Shortcuts, "test_" + _name, (lambda n: lambda self: self.sample(n))(_name))


class Replay(GateTest):
    """A declaration that never passed the kernel: the replay fails, and nothing is PROVED."""

    def test_unchecked_declaration(self):
        p = smuggled(self.world())
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual([l.split()[0:2] for l in problems(out)], [["UNCHECKED", "Papers.P.Smuggle"]], out)
        self.assertIn("declaration type mismatch", out)
        self.assertEqual(st, {c: "UNTRUSTED" for c in CLAIMS + ["P.from_nothing"]}, out)

    def test_final_check_takes_nothing_on_record(self):
        """Everyday runs take Lean's recorded axiom lists for declarations outside the project (Lean's core
        here, Mathlib in real use) and follow only this project's proofs. The final check follows every proof."""
        p = self.world()
        m = p.module()
        quick, thorough = m.facts(CLAIMS), m.facts(CLAIMS, thorough=True)
        self.assertEqual(quick.claims, thorough.claims)
        self.assertGreater(quick.followed, len(CLAIMS) + 10)             # the project's own declarations under the claims
        self.assertGreater(thorough.followed, 10 * quick.followed)       # and everything under those, in Lean's core
        p.check()
        self.assertNotIn("FOLLOW-EVERY-PROOF", p.read(".check/facts.request"))
        p.gate("--status")
        self.assertIn("FOLLOW-EVERY-PROOF", p.read(".check/facts.request"))

    def test_replay_that_cannot_run(self):
        p = self.world()
        p.edit("Papers/P/Statements.lean", PLAIN, PLAIN + "\ntheorem extra : True := trivial")
        p.path("tools/Replay.lean").write_text("this is not Lean\n")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertTrue(problems(out) and all(l.startswith("UNCHECKED") for l in problems(out)), out)
        self.assertNothingProved(out)


class ReplayRecord(GateTest):
    """The record of passed replays, .check/replayed.json, is a convenience and is never evidence."""

    def test_unreadable_record_is_ignored(self):
        p = self.world()
        for junk in ("not json", "[1, 2]", '{"Papers.P.Defs": 5, "Library.Basic": null}'):
            p.path(".check/replayed.json").write_text(junk)
            code, st, out = p.check()
            self.assertEqual(code, 0, out)
            self.assertEqual(st, {c: "PROVED" for c in CLAIMS}, out)
        self.assertEqual(set(json.loads(p.read(".check/replayed.json"))),
                         {"Library.Basic", "Papers.P.Defs", "Papers.P.Lemmas", "Papers.P.Sanity", "Papers.P.Statements"})

    def test_record_for_another_version_of_a_file(self):
        p = smuggled(self.world())
        record = json.loads(p.read(".check/replayed.json"))
        record["Papers.P.Smuggle"] = record["Papers.P.Defs"]
        p.path(".check/replayed.json").write_text(json.dumps(record))
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertIn("UNCHECKED    Papers.P.Smuggle", out)
        self.assertNothingProved(out)

    def test_forged_record(self):
        """A record forged with the right keys is believed by the everyday run (anyone who can write that file
        can also edit the tools). The final check, `--status`, does not read it; and the keys cover
        tools/Replay.lean, so changing the replay program makes every entry void."""
        p = smuggled(self.world())
        m = p.module()
        keys = m.replay_keys(m.facts([]))
        self.assertIn("Papers.P.Smuggle", keys)
        p.path(".check/replayed.json").write_text(json.dumps(keys))
        code, st, out = p.check()
        self.assertEqual(problems(out), [], out)                       # believed
        code, out = p.gate("--status")
        self.assertEqual(code, 1, out)
        self.assertIn("1 problem(s) reported by the gate", out)        # not believed
        code, st, out = p.check()                                      # and the record was put right
        self.assertIn("UNCHECKED    Papers.P.Smuggle", out)
        self.assertNothingProved(out)
        with open(p.path("tools/Replay.lean"), "a") as f:
            f.write("\n-- a changed replay program\n")
        p.path(".check/replayed.json").write_text(json.dumps(m.replay_keys(m.facts([]))))
        code, st, out = p.check()
        self.assertEqual(problems(out), [], out)
        p.path(".check/replayed.json").write_text(json.dumps(keys))    # the keys from before the change
        code, st, out = p.check()
        self.assertIn("UNCHECKED    Papers.P.Smuggle", out)

    def test_what_the_keys_cover(self):
        p = self.world()
        m = p.module()
        modules = m.facts([])
        before = m.replay_keys(modules)
        self.assertEqual(before, json.loads(p.read(".check/replayed.json")))
        real = m.run
        m.run = lambda cmd: (0, "Lean (version 9.9.9)") if cmd[-1] == "--version" else real(cmd)
        other_lean = m.replay_keys(modules)
        m.run = real
        self.assertTrue(all(other_lean[k] != before[k] for k in before))
        kept = p.read("lake-manifest.json")
        p.path("lake-manifest.json").write_text(kept + "\n")
        self.assertTrue(all(m.replay_keys(modules)[k] != before[k] for k in before))
        p.path("lake-manifest.json").write_text(kept)
        self.assertEqual(m.replay_keys(modules), before)
        p.path("lean-toolchain").write_text(p.read("lean-toolchain") + "\n")
        self.assertTrue(all(m.replay_keys(modules)[k] != before[k] for k in before))
        p = self.world()
        m = p.module()
        p.edit("Library/Basic.lean", "def twice", "def thrice (n : Nat) : Nat := 3 * n\ndef twice")
        after = m.replay_keys(m.facts([]))
        self.assertTrue(all(after[k] != before[k] for k in before), (before, after))   # everything imports Library.Basic
        p = self.world()
        m = p.module()
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 4 := by decide")
        after = m.replay_keys(m.facts([]))
        self.assertEqual([k for k in before if after[k] != before[k]], ["Papers.P.Statements"])


class Changed(GateTest):
    """A frozen statement, or a definition it depends on, is edited: CHANGED, and the note says what."""

    def edited(self, rel, old, new, changed, names, also=None):
        p = self.world()
        p.edit(rel, old, new)
        if also:
            p.edit(rel, *also)
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual(st, {c: "CHANGED" if c in changed else "PROVED" for c in CLAIMS}, out)
        for c in changed:
            for n in names:
                self.assertIn(n, note(out, c), out)
        return out

    def test_statement_edited(self):
        out = self.edited("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 2 + 2 := rfl",
                          ["P.plain"], ["the statement itself"])
        self.assertNotIn("definitions it depends on", note(out, "P.plain"))

    def test_hypothesis_added(self):
        self.edited("Papers/P/Statements.lean", PLAIN, "theorem plain (h : 1 = 1) : (2 : Nat) + 2 = 4 := rfl",
                    ["P.plain"], ["the statement itself"])

    def test_definition_used_directly(self):
        out = self.edited("Papers/P/Defs.lean", "def top (n : Nat) : Nat := mid n", "def top (n : Nat) : Nat := mid n + 0",
                          ["P.d_claim"], ["P.top (changed)"])
        self.assertNotIn("the statement itself", note(out, "P.d_claim"))

    def test_definition_two_steps_away(self):
        out = self.edited("Papers/P/Defs.lean", "def base (n : Nat) : Nat := n + 1", "def base (n : Nat) : Nat := 1 + n",
                          ["P.d_claim"], ["P.base (changed)"])
        self.assertNotIn("P.top", note(out, "P.d_claim"))

    def test_type_of_a_definition(self):
        self.edited("Papers/P/Defs.lean", "def base (n : Nat) : Nat := n + 1", "def base (n : Nat) (_k : Nat := 0) : Nat := n + 1",
                    ["P.d_claim"], ["P.base (changed)"])

    def test_structure_field(self):
        self.edited("Papers/P/Defs.lean", "  y : Nat", "  y : Int", ["P.s_direct", "P.s_far", "P.i_direct", "P.i_far"],
                    ["P.Pt.mk (changed)"])

    def test_structure_field_when_only_the_type_is_mentioned(self):
        """The only claim mentions the structure, not its constructor. The constructor (which carries the
        fields) is under it all the same, and the fingerprint does not depend on which other claims there are."""
        p = self.unfrozen()
        alone = "P.s_direct"
        with_the_others = p.fingerprints()[alone]
        p.write("sources/p/claims.txt", alone + "\n")
        self.assertEqual(p.fingerprints(), {alone: with_the_others})
        p.review()
        self.assertEqual(p.gate("p", "--freeze-all")[0], 0)
        p.edit("Papers/P/Defs.lean", "  y : Nat", "  y : Int")
        code, st, out = p.check()
        self.assertEqual((code, st), (1, {alone: "CHANGED"}), out)
        self.assertIn("P.Pt.mk (changed)", out)

    def test_instance(self):
        self.edited("Papers/P/Defs.lean", "⟨a.x + b.x, a.y + b.y⟩", "⟨a.x + b.x, a.y⟩", ["P.i_direct", "P.i_far"],
                    ["P.instAddPt (changed)"])

    def test_constructor(self):
        self.edited("Papers/P/Defs.lean", "| green (n : Nat)", "| green (n : Int)", ["P.c_direct", "P.c_far"],
                    ["P.Col.green (changed)"])

    def test_constructor_added(self):
        self.edited("Papers/P/Defs.lean", "  | green (n : Nat)\n", "  | green (n : Nat)\n  | blue\n", ["P.c_direct", "P.c_far"],
                    ["P.Col (changed)", "P.Col.blue (now used)"], also=("  | .green _ => 1\n", "  | .green _ => 1\n  | .blue => 2\n"))

    def test_definition_no_longer_used(self):
        self.edited("Papers/P/Defs.lean", "def top (n : Nat) : Nat := mid n", "def top (n : Nat) : Nat := n + 1",
                    ["P.d_claim"], ["P.top (changed)", "P.mid (no longer used)", "P.base (no longer used)"])

    def test_theorem_in_a_statement(self):
        """A theorem that a statement mentions counts by its type, not by its proof."""
        p = self.unfrozen()
        p.edit("Papers/P/Statements.lean", "end P", "def witness : { n : Nat // base n = n + 1 } := ⟨0, helper 0⟩\n"
               "theorem uses_witness : witness.1 = witness.1 := rfl\nend P")
        p.write("sources/p/claims.txt", "P.uses_witness\n")
        p.review()
        self.assertEqual(p.gate("p", "--freeze-all")[0], 0)
        p.edit("Papers/P/Lemmas.lean", "  unfold base; omega", "  simp [base]")
        code, st, out = p.check()
        self.assertEqual(st, {"P.uses_witness": "PROVED"}, out)
        p.edit("Papers/P/Statements.lean", "⟨0, helper 0⟩", "⟨1, helper 1⟩")
        code, st, out = p.check()
        self.assertEqual(st, {"P.uses_witness": "CHANGED"}, out)
        self.assertIn("P.witness (changed)", out)


class Unchanged(GateTest):
    """What must NOT change a fingerprint."""

    def still_proved(self, *edits):
        p = self.world()
        before = p.fingerprints()
        for rel, old, new in edits:
            p.edit(rel, old, new)
        code, st, out = p.check()
        self.assertEqual(code, 0, out)
        self.assertEqual(st, {c: "PROVED" for c in CLAIMS}, out)
        self.assertEqual(p.fingerprints(), before)

    def test_proofs_rewritten(self):
        self.still_proved(("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 4 := by decide"),
                          ("Papers/P/Statements.lean", "  simp [top, mid, helper]", "  unfold top mid\n  rw [helper]"),
                          ("Papers/P/Lemmas.lean", "  unfold base; omega", "  simp [base]"))

    def test_unrelated_definition_changed(self):
        self.still_proved(("Papers/P/Defs.lean", "def unrelated (n : Nat) : Nat := n * 3", "def unrelated (n : Nat) : Nat := n * 4\ndef another : Nat := 7"),
                          ("Library/Basic.lean", "def twice (n : Nat) : Nat := n + n", "def twice (n : Nat) : Nat := 2 * n"))

    def test_matcher_shared_with_an_unrelated_definition(self):
        """Lean reuses the auxiliary `match` function of an earlier definition. `code` then mentions
        `first.match_1` instead of `code.match_1`; what it says is the same."""
        self.still_proved(("Papers/P/Defs.lean", "def code : Col → Nat",
                           "def first : Col → Nat\n  | .red => 5\n  | .green _ => 6\n\ndef code : Col → Nat"))

    def test_bound_variables_renamed(self):
        self.still_proved(("Papers/P/Statements.lean", "theorem d_claim (n : Nat) : top n = n + 1", "theorem d_claim (k : Nat) : top k = k + 1"),
                          ("Papers/P/Statements.lean", "theorem s_direct (p : Pt) : p.x = p.x", "theorem s_direct {q : Pt} : q.x = q.x"),
                          ("Papers/P/Defs.lean", "def mid (n : Nat) : Nat := base n + 0", "def mid (m : Nat) : Nat := base m + 0"))


class Freeze(GateTest):
    """Freezing needs a recorded review of exactly this statement."""

    def refused(self, p, *args, why):
        lock = p.path("sources/p/claims.lock.json")
        before = lock.read_text() if lock.exists() else None
        code, out = p.gate("p", *args)
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"(?m)^REFUSED +P\.plain ")
        self.assertIn(why, out)
        self.assertEqual(lock.read_text() if lock.exists() else None, before, out)       # the lock is untouched
        return out

    def test_no_review_row(self):
        p = self.unfrozen()
        self.refused(p, "--freeze", "P.plain", why="no row for it in sources/p/REVIEW.md")
        self.refused(p, "--freeze-all", why="no row for it in sources/p/REVIEW.md")
        code, st, out = p.check()
        self.assertEqual(st["P.plain"], "UNFROZEN", out)

    def test_review_says_differs(self):
        p = self.unfrozen()
        p.review(["P.plain"], verdict="Differs")
        self.refused(p, "--freeze", "P.plain", why='says "differs"')
        p.review(["P.plain"], verdict="Cannot tell")
        self.refused(p, "--freeze", "P.plain", why='says "cannot tell"')
        p.review(["P.plain"], verdict="Not faithful")
        self.refused(p, "--freeze", "P.plain", why='says "not faithful"')

    def test_stale_fingerprint(self):
        p = self.unfrozen()
        p.review(["P.plain"])
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 2 + 2 := rfl")
        self.refused(p, "--freeze", "P.plain", why="is for another version")

    def test_stale_fingerprint_after_a_definition_changed(self):
        p = self.unfrozen()
        p.review(["P.d_claim"])
        p.edit("Papers/P/Defs.lean", "def base (n : Nat) : Nat := n + 1", "def base (n : Nat) : Nat := 1 + n")
        code, out = p.gate("p", "--freeze", "P.d_claim")
        self.assertEqual(code, 1, out)
        self.assertIn("is for another version", out)
        self.assertFalse(p.path("sources/p/claims.lock.json").exists() and "P.d_claim" in p.read("sources/p/claims.lock.json"))

    def test_shortened_fingerprint_is_not_enough(self):
        p = self.unfrozen()
        fps = p.fingerprints()
        p.review(["P.plain"], fingerprints={"P.plain": fps["P.plain"][:12]})
        self.refused(p, "--freeze", "P.plain", why="has no fingerprint the gate can read")

    def test_reviewed_statement_freezes(self):
        p = self.unfrozen()
        p.review(["P.plain", "P.d_claim"], verdict="Faithful to a documented correction")
        code, out = p.gate("p", "--freeze", "P.plain")
        self.assertEqual(code, 0, out)
        code, out = p.gate("p", "--freeze-all")                  # the other six have no row
        self.assertEqual(code, 1, out)
        self.assertEqual(len(re.findall(r"(?m)^REFUSED", out)), 6, out)
        code, st, out = p.check()
        self.assertEqual(st, dict({c: "UNFROZEN" for c in CLAIMS}, **{"P.plain": "PROVED", "P.d_claim": "PROVED"}), out)
        lock = json.loads(p.read("sources/p/claims.lock.json"))
        self.assertEqual(set(lock), {"claims", "definitions"})
        self.assertEqual(set(lock["claims"]), {"P.plain", "P.d_claim"})
        self.assertEqual(lock["claims"]["P.plain"]["depends"], {})
        entry, nodes = lock["claims"]["P.d_claim"], lock["definitions"]
        self.assertEqual(set(entry), {"statement", "depends"})
        self.assertEqual(set(entry["depends"]), {"P.top"})                    # what the statement itself mentions
        top = nodes[entry["depends"]["P.top"]]
        mid = nodes[top["uses"]["P.mid"]]
        base = nodes[mid["uses"]["P.base"]]
        self.assertEqual([set(n["parts"]) for n in (top, mid, base)], [{"P.top"}, {"P.mid"}, {"P.base"}])
        self.assertEqual((base["uses"], len(nodes)), ({}, 3))
        # What a definition mentions only through an auxiliary declaration of Lean's making is under it too:
        # `code` is defined by a `match`, and only the auxiliary `code.match_1` mentions `Col.casesOn`.
        p.review(["P.c_direct"])
        self.assertEqual(p.gate("p", "--freeze", "P.c_direct")[0], 0)
        lock = json.loads(p.read("sources/p/claims.lock.json"))
        code_node = lock["definitions"][lock["claims"]["P.c_direct"]["depends"]["P.code"]]
        self.assertEqual(set(code_node["uses"]), {"P.Col", "P.Col.casesOn"})
        self.assertEqual(set(lock["definitions"][code_node["uses"]["P.Col"]]["parts"]), {"P.Col", "P.Col.red", "P.Col.green"})
        self.assertFalse(any("match_" in n for node in lock["definitions"].values() for n in list(node["parts"]) + list(node["uses"])))
        m = p.module()
        self.assertTrue(all(m.fingerprint(node) == key for key, node in nodes.items()))
        self.assertEqual(m.fingerprint(entry), p.fingerprints()["P.d_claim"])
        self.assertTrue(all(re.fullmatch("[0-9a-f]{64}", h) for h in [entry["statement"], *nodes, *base["parts"].values()]))

    def test_changed_entry_needs_refreeze(self):
        p = self.world()
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 2 + 2 := rfl")
        p.review(["P.plain"])                                    # reviewed again, with the new fingerprint
        self.refused(p, "--freeze", "P.plain", why="already frozen, and it differs from what was frozen: the statement itself")
        code, out = p.gate("p", "--freeze-all")                  # leaves frozen claims alone
        self.assertEqual(code, 0, out)
        code, st, out = p.check()
        self.assertEqual(st["P.plain"], "CHANGED", out)
        code, out = p.gate("p", "--refreeze", "P.plain")
        self.assertEqual(code, 0, out)
        self.assertIn("re-froze P.plain", out)
        code, st, out = p.check()
        self.assertEqual((code, st), (0, {c: "PROVED" for c in CLAIMS}), out)

    def test_refreeze_needs_a_new_review(self):
        p = self.world()
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 2 + 2 := rfl")
        self.refused(p, "--refreeze", "P.plain", why="is for another version")

    def test_unknown_name(self):
        p = self.unfrozen()
        code, out = p.gate("p", "--freeze", "P.no_such_theorem", "P.helper")
        self.assertEqual(code, 1, out)
        self.assertEqual(len(re.findall(r"(?m)^REFUSED", out)), 2, out)       # the second is not listed in claims.txt

    def test_old_format_lock(self):
        p = self.world()
        p.path("sources/p/claims.lock.json").write_text(json.dumps({c: "2593127025" for c in CLAIMS}))
        code, st, out = p.check()
        self.assertEqual(st, {c: "UNFROZEN" for c in CLAIMS}, out)
        self.assertNotIn("Traceback", out)
        self.assertIn("old format", out)
        self.assertIn("freeze it again", out)
        self.assertIn("8 not yet frozen", out)
        code, out = p.gate("p", "--freeze-all")                  # the review rows are on file
        self.assertEqual(code, 0, out)
        code, st, out = p.check()
        self.assertEqual(st, {c: "PROVED" for c in CLAIMS}, out)

    def test_lock_that_cannot_be_read(self):
        p = self.world()
        for junk in ("{ not json", "[1, 2]"):
            p.path("sources/p/claims.lock.json").write_text(junk)
            code, st, out = p.check()
            self.assertNotEqual(code, 0, out)
            self.assertIn("cannot be read", out)
            self.assertNotIn("Traceback", out)
            self.assertEqual(st, {}, out)

    def test_tampered_lock_entry(self):
        p = self.world()
        lock = json.loads(p.read("sources/p/claims.lock.json"))
        lock["claims"]["P.plain"] = {"statement": lock["claims"]["P.plain"]["statement"]}       # a part cut away
        lock["claims"]["P.d_claim"]["depends"].pop("P.top")
        p.path("sources/p/claims.lock.json").write_text(json.dumps(lock))
        code, st, out = p.check()
        self.assertEqual(st["P.plain"], "UNFROZEN", out)
        self.assertEqual(st["P.d_claim"], "CHANGED", out)
        self.assertIn("P.base (now used), P.mid (now used), P.top (now used)", out)

    def test_definitions_part_of_the_lock_is_only_an_aid(self):
        """Whether anything changed is decided by the claim's own entry. Without the `definitions` part the gate
        still says CHANGED; it only cannot say which definition."""
        p = self.world()
        lock = json.loads(p.read("sources/p/claims.lock.json"))
        key = lock["claims"]["P.d_claim"]["depends"]["P.top"]
        lock["definitions"][key]["parts"]["P.top"] = "0" * 64                    # a node that no longer matches its key
        p.path("sources/p/claims.lock.json").write_text(json.dumps(lock))
        code, st, out = p.check()
        self.assertEqual((code, st), (0, {c: "PROVED" for c in CLAIMS}), out)
        p.edit("Papers/P/Defs.lean", "def base (n : Nat) : Nat := n + 1", "def base (n : Nat) : Nat := 1 + n")
        code, st, out = p.check()
        self.assertEqual(st["P.d_claim"], "CHANGED", out)
        self.assertIn("the gate cannot say which", note(out, "P.d_claim"))
        lock["definitions"] = {}
        p.path("sources/p/claims.lock.json").write_text(json.dumps(lock))
        code, st, out = p.check()
        self.assertEqual(st, dict({c: "PROVED" for c in CLAIMS}, **{"P.d_claim": "CHANGED"}), out)

    def test_definition_frozen_again_for_one_claim_only(self):
        """Four claims rest on the structure. After it changes, one of them is reviewed and frozen again; the
        other three stay CHANGED, and the gate can still name what changed for them."""
        p = self.world()
        p.edit("Papers/P/Defs.lean", "  y : Nat", "  y : Int")
        p.review(["P.s_direct"])
        code, out = p.gate("p", "--refreeze", "P.s_direct")
        self.assertEqual(code, 0, out)
        code, st, out = p.check()
        self.assertEqual(st, dict({c: "PROVED" for c in CLAIMS}, **{c: "CHANGED" for c in ("P.s_far", "P.i_direct", "P.i_far")}), out)
        for c in ("P.s_far", "P.i_direct", "P.i_far"):
            self.assertIn("P.Pt.mk (changed)", note(out, c))
        p.edit("Papers/P/Defs.lean", "  y : Int", "  y : Nat")                  # restored: the three are fine again
        code, st, out = p.check()
        self.assertEqual(st, dict({c: "PROVED" for c in CLAIMS}, **{"P.s_direct": "CHANGED"}), out)
        self.assertIn("P.Pt.mk (changed)", note(out, "P.s_direct"))

    def test_review_table_written_by_hand(self):
        p = self.unfrozen()
        fps = p.fingerprints()
        p.write("sources/p/REVIEW.md", f"""\
            # Review

            Some words first.

            |Paper result|  FINGERPRINT |   verdict|Lean Name   | Reviewer notes |
            |:--|---|---|---|---|
            | Lemma 1 | {fps["P.plain"].upper()} | **Faithful** |`P.plain`| fine \\| really |
            | Lemma 2 | `{fps["P.d_claim"]}` | faithful to a documented correction. | `P.d_claim` | see NOTES |
            | Lemma 3 | `{fps["P.s_far"]}` | Faithful | `P.s_far` | |

            A table without the three column names is not a review table:

            | Name | Opinion | Hash |
            |---|---|---|
            | `P.c_far` | Faithful | `{fps["P.c_far"]}` |

            A later round. The last row for a name counts:

            | Lean name | Verdict | Fingerprint |
            |---|---|---|
            | `P.s_far` | Differs | `{fps["P.s_far"]}` |
            """)
        code, out = p.gate("p", "--freeze", "P.plain", "P.d_claim", "P.s_far", "P.c_far")
        self.assertEqual(code, 1, out)
        self.assertIn("froze P.plain", out)
        self.assertIn("froze P.d_claim", out)
        self.assertRegex(out, r'(?m)^REFUSED +P\.s_far .*says "differs"')
        self.assertRegex(out, r"(?m)^REFUSED +P\.c_far .*no row for it")


class Packages(GateTest):
    """Any package besides Mathlib, and a lakefile.lean: reported, and nothing is PROVED."""

    def test_lakefile_lean(self):
        p = self.world()
        p.write("lakefile.lean", """\
            import Lake
            open Lake DSL
            package proofs where
              leanOptions := #[⟨`autoImplicit, false⟩]
            @[default_target] lean_lib Library where
              globs := #[.submodules `Library]
            @[default_target] lean_lib Papers where
              globs := #[.submodules `Papers]
            """)
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual([l.split()[0:2] for l in problems(out)], [["PACKAGE", "lakefile.lean"]], out)
        self.assertEqual(st, {c: "UNTRUSTED" for c in CLAIMS}, out)

    def extra(self, require, lakefile=None):
        """The world plus a second package in a folder of its own, required with the given lakefile text."""
        p = self.world()
        p.write("extra/lakefile.toml", 'name = "extra"\n[[lean_lib]]\nname = "Extra"\n')
        p.write("extra/Extra.lean", "theorem Extra.fact : (1 : Nat) = 1 := rfl\n")
        p.path("lakefile.toml").write_text(lakefile or LAKEFILE + require)
        code, out = p.run("lake", "update", "extra")
        self.assertEqual(code, 0, out)
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 4 := by have := Extra.fact; rfl")
        p.edit("Papers/P/Statements.lean", "import Papers.P.Lemmas", "import Papers.P.Lemmas\nimport Extra")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual(st, {c: "UNTRUSTED" for c in CLAIMS}, out)
        self.assertIn("vendor/", out)
        return [l.split()[0:2] for l in problems(out)]

    def test_extra_require(self):
        self.assertEqual(self.extra('\n[[require]]\nname = "extra"\npath = "extra"\n'),      # (it sits inside the folder)
                         [["PACKAGE", "lakefile.toml"], ["PACKAGE", "lake-manifest.json"], ["UNSCANNED", "Extra"]])

    def test_extra_require_written_inline(self):
        """The same package, required in TOML's inline form. lake reads it; the gate reports that it cannot,
        and the manifest lists the package in any case."""
        inline = LAKEFILE.replace("[leanOptions]", 'require = [{name = "extra", path = "extra"}]\n\n[leanOptions]')
        self.assertEqual(self.extra(None, lakefile=inline),
                         [["PACKAGE", "lakefile.toml"], ["PACKAGE", "lake-manifest.json"], ["UNSCANNED", "Extra"]])
        p = self.project(Project({}, []))
        p.path("lakefile.toml").write_text(inline)
        self.assertEqual([l for l in p.module().packages() if "lakefile.toml" in l],
                         ["PACKAGE      lakefile.toml   (mentions `require` in a way the gate cannot read; keep exactly one "
                          "[[require]] table, for Mathlib)"])

    def test_extra_require_the_text_scan_cannot_see(self):
        """TOML lets a key be written with escapes; lake reads `"\\u0072equire"` as `require`. The text of
        lakefile.toml then shows nothing, but lake-manifest.json lists the package."""
        self.assertEqual(self.extra('\n[["\\u0072equire"]]\nname = "extra"\npath = "extra"\n'),
                         [["PACKAGE", "lake-manifest.json"], ["UNSCANNED", "Extra"]])

    def manifest(self, packages, toml=None, mathlib=None):
        """What `packages()` says about a lake-manifest.json with these packages (no Lean needed)."""
        p = self.project(Project({}, []))
        require = '\n[[require]]\nname = "mathlib"\ngit = "https://github.com/leanprover-community/mathlib4.git"\nrev = "v4.35.0"\n'
        p.path("lakefile.toml").write_text(LAKEFILE + require if toml is None else toml)
        p.write("lake-manifest.json", json.dumps({"version": "1.3.0", "packages": packages}))
        if mathlib is not None:
            p.write(".lake/packages/mathlib/lake-manifest.json", json.dumps({"version": "1.3.0", "packages": mathlib}))
        return p.module().packages()

    MATHLIB = {"name": "mathlib", "type": "git", "inherited": False, "rev": "abc",
               "url": "https://github.com/leanprover-community/mathlib4.git"}
    AESOP = {"name": "aesop", "type": "git", "inherited": True, "rev": "def", "url": "https://github.com/leanprover-community/aesop"}

    def test_manifest_rules(self):
        ok, aesop = self.MATHLIB, self.AESOP
        self.assertEqual(self.manifest([ok, aesop], mathlib=[aesop]), [])
        self.assertEqual(self.manifest([]), [])
        bad = [
            self.manifest([dict(ok, url="https://github.com/someone/mathlib4.git"), aesop], mathlib=[aesop]),   # a fork
            self.manifest([dict(ok, type="path", dir="../mathlib")], mathlib=[]),                             # a local copy
            self.manifest([dict(ok, inherited=True)], mathlib=[]),
            self.manifest([ok, aesop], mathlib=[]),                                 # not one of Mathlib's own packages
            self.manifest([ok, aesop]),                                             # Mathlib's own list cannot be read
            self.manifest([ok, dict(aesop, rev="other")], mathlib=[aesop]),         # not the version Mathlib uses
            self.manifest([ok, dict(aesop, url="https://example.org/aesop")], mathlib=[aesop]),
            self.manifest([ok, dict(aesop, inherited=False)], mathlib=[aesop]),     # required directly
            self.manifest([ok, {"name": "extra", "type": "path", "inherited": False, "dir": "extra"}], mathlib=[]),
        ]
        for found in bad:
            self.assertEqual(len(found), 1, found)
            self.assertTrue(found[0].startswith("PACKAGE      lake-manifest.json"), found)
        self.assertTrue(self.manifest("oops")[0].startswith("PACKAGE      lake-manifest.json   (cannot be read"))
        p = self.project(Project({}, []))
        p.path("lake-manifest.json").write_text("{ not json")
        self.assertTrue(p.module().packages()[0].startswith("PACKAGE      lake-manifest.json   (cannot be read"))

    def test_lakefile_rules(self):
        base = LAKEFILE + '\n[[require]]\nname = "mathlib"\ngit = "https://github.com/leanprover-community/mathlib4.git"\n'
        self.assertEqual(self.manifest([], toml=base), [])
        self.assertEqual(self.manifest([], toml=base + '# [[require]] in a comment\n'), [])
        for toml in (base + '\n[[require]]\nname = "other"\ngit = "https://example.org/other"\n',
                     base + "\n[[ 'require' ]]\nname = 'other'\n",
                     base + '\n[[require]]\nname = "mathlib"\ngit = "https://example.org/second"\n',
                     base.replace("[leanOptions]", 'require = [{name = "other", path = "x"}]\n[leanOptions]'),
                     LAKEFILE + '\n[[require]]\ngit = "https://example.org/nameless"\n'):
            found = self.manifest([], toml=toml)
            self.assertTrue(found and all(l.startswith("PACKAGE      lakefile.toml") for l in found), (toml, found))

    def test_module_outside_the_scanned_folders(self):
        p = self.world()
        p.path("lakefile.toml").write_text(LAKEFILE + '\n[[lean_lib]]\nname = "Hidden"\nsrcDir = "elsewhere"\n')
        p.write("elsewhere/Hidden.lean", "theorem Hidden.fact : (1 : Nat) = 1 := rfl\n")
        p.edit("Papers/P/Statements.lean", "import Papers.P.Lemmas", "import Papers.P.Lemmas\nimport Hidden")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual([l.split()[0:2] for l in problems(out)], [["UNSCANNED", "Hidden"]], out)
        self.assertEqual(st, {c: "UNTRUSTED" for c in CLAIMS}, out)

    def test_vendored_library_is_fine(self):
        p = self.world()
        p.path("lakefile.toml").write_text(LAKEFILE + '\n[[lean_lib]]\nname = "Borrowed"\nsrcDir = "vendor/borrowed"\n')
        p.write("vendor/borrowed/Borrowed.lean", "theorem Borrowed.fact : (1 : Nat) = 1 := rfl\n")
        p.edit("Papers/P/Statements.lean", "import Papers.P.Lemmas", "import Papers.P.Lemmas\nimport Borrowed")
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 4 := by have := Borrowed.fact; rfl")
        code, st, out = p.check()
        self.assertEqual((code, st), (0, {c: "PROVED" for c in CLAIMS}), out)
        self.assertIn("Borrowed", json.loads(p.read(".check/replayed.json")))        # and it is replayed


class ProgressPage(GateTest):
    """The progress page never says more than the gate."""

    def page(self, p):
        code, out = p.run(sys.executable, "tools/progress.py")
        self.assertEqual(code, 0, out)
        return p.read("PROGRESS.md"), p.read("progress.html")

    def rows(self, md):
        return dict(re.findall(r"(?m)^\| [^|`]*\| `([^`]+)` \| ([A-Z]+) \|", md))

    def test_clean_page(self):
        p = self.world()
        md, html = self.page(p)
        self.assertEqual(self.rows(md), {c: "PROVED" for c in CLAIMS})
        for text in (md, html):
            self.assertIn("Statements reviewed by a second agent and frozen", text)
            self.assertNotIn("confirmed", text)
            self.assertIn("Computed by Lean: which results are proved and from which axioms", text)
            self.assertIn("Written by the agents and not checked by Lean", text)
            self.assertIn("Final review of the statements: not yet done", text)
            self.assertIn("What is left", text)
            self.assertIn("pages for the mathematician not yet written", text)
            self.assertNotIn("runner", text.lower())
        self.assertIn('http-equiv="refresh"', html)
        self.assertRegex(md, r"Results proved or defined +█+ +8 of 8")
        self.assertRegex(md, r"Statements reviewed by a second agent and frozen +█+ +8 of 8")
        self.assertRegex(md, r"Statements written in Lean +█+ +8 of 8")
        self.assertEqual(bars(md), [(8, 8), (8, 8), (8, 8)])
        self.assertEqual(html_bars(html), [(8, 8), (8, 8), (8, 8)])
        self.assertRegex(md, r"Library theorems +█+ +1 of 1 proved")
        p.write("sources/p/FINAL-REVIEW.md", "  \n")
        self.assertIn("Final review of the statements: not yet done", self.page(p)[0])
        p.write("sources/p/FINAL-REVIEW.md", "Round 1: every statement read against the paper.\n")
        p.write("sources/p/FINAL-REVIEW-2.md", "Round 2: nothing.\n")
        p.write("sources/p/FINAL-REVIEW-notes.md", "Not a report of a round.\n")
        p.write("sources/p/COVERAGE.md", "Every sentence has a claim.\n")
        p.write("sources/p/COVERAGE-2.md", " \n")
        p.write("sources/p/second-opinion/a.md", "MATCH\n")
        p.write("sources/p/second-opinion/b.md", "MATCH\n")
        p.write("sources/p/second-opinion/a-brief.md", "Assume it is wrong.\n")          # (found by a reviewer: briefs were counted)
        p.write("sources/p/second-opinion/b-brief.md", "Assume it is wrong.\n")
        # Found in a test run: "Final review: done" stood on the page while its findings were being worked on.
        for text in self.page(p):
            self.assertIn("Review reports on file since the last result was proved: final review 2, coverage pass 1, "
                          "skeptical referees 2, confirmation round 0.", text)
            self.assertIn("not that what it found is settled; the reviews are over when the last confirmation round "
                          "lists nothing about a statement and nothing is left below.", text)
            self.assertNotIn("Final review of the statements: done", text)

    def test_no_proved_row_with_a_shortcut(self):
        p = self.world()
        p.write("Papers/P/Cut.lean", "unsafe def P.cut : Nat := 1\n")
        md, html = self.page(p)
        self.assertEqual(self.rows(md), {c: "UNTRUSTED" for c in CLAIMS})
        self.assertNotIn("PROVED", md.replace("UNPROVED", ""))
        self.assertNotIn("PROVED", html)
        self.assertNotIn('class="ok"', html)
        self.assertIn("2 problem(s) found", md)
        self.assertIn("SHORTCUT     Papers/P/Cut.lean:1", md)
        self.assertIn("UNSAFE       P.cut", md)
        self.assertEqual(bars(md), [(0, 8), (8, 8), (8, 8)])
        self.assertRegex(md, r"Results proved or defined +░+ +0 of 8")
        self.assertRegex(md, r"Library theorems +░+ +0 of 1 proved")
        self.assertRegex(md, r"Intermediate steps +░+ +0 of \d+ proved")

    def test_no_proved_row_with_a_failed_replay(self):
        p = smuggled(self.world())
        md, html = self.page(p)
        self.assertEqual(self.rows(md), {c: "UNTRUSTED" for c in CLAIMS + ["P.from_nothing"]})
        self.assertNotIn("PROVED", html)
        self.assertIn("UNCHECKED    Papers.P.Smuggle", md)
        self.assertRegex(md, r"Results proved or defined +░+ +0 of 9")

    def test_page_says_what_the_gate_says(self):
        p = self.world()
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 2 + 2 := rfl")              # CHANGED
        p.edit("Papers/P/Statements.lean", "theorem c_direct : code .red = 0 := rfl", "theorem c_direct : code .red = 0 := by sorry")
        lock = json.loads(p.read("sources/p/claims.lock.json"))
        del lock["claims"]["P.s_far"]                                                                         # UNFROZEN
        p.path("sources/p/claims.lock.json").write_text(json.dumps(lock))
        p.write("sources/p/claims.txt", "".join(c + "\n" for c in CLAIMS + ["P.top", "P.no_such_theorem"]))
        p.write("sources/p/RESULTS.md", results_table(CLAIMS + ["P.top", "P.no_such_theorem"]))
        p.review(["P.top"])
        self.assertEqual(p.gate("p", "--freeze", "P.top")[0], 0)                                              # DEFINED
        code, st, out = p.check()
        self.assertEqual(st, dict({c: "PROVED" for c in CLAIMS}, **{"P.plain": "CHANGED", "P.c_direct": "OPEN",
                         "P.s_far": "UNFROZEN", "P.top": "DEFINED", "P.no_such_theorem": "MISSING"}), out)
        md, html = self.page(p)
        self.assertEqual(self.rows(md), st)
        for c in st:
            self.assertRegex(html, r"<code>" + re.escape(c) + r'</code></td><td class="[a-z]*">' + st[c] + "<")
        self.assertIn("5 theorem(s) proved, 1 definition(s) in place", md)
        self.assertEqual(bars(md), [(6, 10), (7, 10), (9, 10)])       # reviewed: not CHANGED, UNFROZEN, MISSING; written: not MISSING
        self.assertEqual(html_bars(html), bars(md))
        self.assertIn("1 of the paper's results are not yet written in Lean, or their row in RESULTS.md names no claim: Lemma 10.", md)
        self.assertIn("the statement itself", md)

    def test_reviewed_count_needs_the_review_row(self):
        p = self.world()
        p.write("sources/p/REVIEW.md", "")
        md, html = self.page(p)
        self.assertEqual(bars(md), [(0, 8), (0, 8), (8, 8)])
        self.assertEqual(self.rows(md), {c: "UNREVIEWED" for c in CLAIMS})
        self.assertNotIn('class="ok"', html)
        self.assertNotIn("PROVED", html)
        self.assertIn("0 theorem(s) proved, 0 definition(s) in place", md)
        self.assertIn("8 frozen claim(s) with no review row", md)
        self.assertIn("paper p: 0 of 8 results proved", md)

    def test_page_when_the_project_does_not_build(self):
        p = self.world()
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 5 := rfl")
        md, html = self.page(p)
        for text in (md, html):
            self.assertIn("cannot be computed right now", text)
            self.assertNotIn("PROVED", text)
            self.assertNotIn(str(p.root), text)
            self.assertNotIn(str(pathlib.Path.home()), text)


def finished(p, paper="p", claims=CLAIMS):
    """Turn the frozen world into a finished paper: everything `--status` asks for is on file."""
    p.write(f"sources/{paper}/RESULTS.md", results_table(claims, "| Remark 9 | main.tex:9 | | | cited background: [3] |\n"))
    p.write(f"sources/{paper}/FINAL-REVIEW.md", "Round 2 found nothing.\n")
    p.write(f"sources/{paper}/COVERAGE.md", "Every sentence of the paper is matched to a claim.\n")
    p.write(f"sources/{paper}/second-opinion/section-1.md", "Referee report: MATCH on every item.\n")
    p.write(f"sources/{paper}/CONFIRMATION.md", "Statements: nothing. Pages: nothing.\n")
    for page in ("MAIN-STATEMENTS.md", "CORRECTIONS.md", "DIFFERENT-PROOFS.md", "HOW-TO-READ.md", "HOW-TO-VERIFY.md",
                 "RESOURCES.md", "HOW-IT-WAS-MADE.md"):
        p.write(page, f"# {page}\n\nWritten.\n")
    translated(p, claims[:2], paper)
    return p

VERSION = r"[0-9a-f]{16}-[0-9a-f]{8}"

def answered(p, paper="p", leave=()):
    """The translator's answer on file: one section for each declaration of the TEXT.md that is there (but for
    those in `leave`), under the text version of that file."""
    text = p.read(f"sources/{paper}/back-translation/TEXT.md")
    version = re.match(r"Text version: (" + VERSION + r")\n", text).group(1)
    items = re.findall(r"(?m)^-- (\S+)$", text)
    p.write(f"sources/{paper}/back-translation/OUTPUT.md", f"Text version: {version}\n\n" + "".join(
        f"## {ph}\n\nWhat {ph} says, in words.\n\n" for ph in items if ph not in leave))
    return version

def translated(p, names, paper="p", page=True):
    """The main statements `names` written out by the gate, with the translator's answer and the quotations from
    the paper on file, and (with `page`) the page for the mathematician written from them. Returns the text
    version, or None if the gate refused."""
    p.write(f"sources/{paper}/main.txt", "".join(n + "\n" for n in names))
    code, out = p.gate(paper, "--translate")
    m = re.search(r"^Text version: (" + VERSION + r")$", out, flags=re.M)
    if code != 0 or not m:
        return None
    assert answered(p, paper) == m.group(1)
    p.write(f"sources/{paper}/back-translation/PAPER.md", "".join(f"## `{n}`\n\nThe sentence of the paper for {n} (main.tex:12).\n\n" for n in names))
    if page:
        code, out = p.gate("--page")
        assert code == 0, out
    return m.group(1)

class Finished(GateTest):
    """`--status`: the finish checklist. Empty files do not count."""

    def status(self, p):
        code, out = p.gate("--status")
        return code, out

    def test_finished(self):
        p = finished(self.world())
        code, out = self.status(p)
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("Finished"), out)
        md = (p.run(sys.executable, "tools/progress.py"), p.read("PROGRESS.md"))[1]
        self.assertIn("Nothing that a program can check is left", md)

    def test_bare_project_is_not_finished(self):
        p = self.world()
        code, out = self.status(p)
        self.assertEqual(code, 1, out)
        for why in ("no final review on file", "no coverage pass on file", "no skeptical-referee report on file",
                    "no confirmation round on file", "pages for the mathematician not yet written: "
                    "MAIN-STATEMENTS.md, CORRECTIONS.md, DIFFERENT-PROOFS.md, HOW-TO-READ.md, HOW-TO-VERIFY.md, RESOURCES.md, HOW-IT-WAS-MADE.md"):
            self.assertIn(why, out)

    FILES = {"sources/p/FINAL-REVIEW.md": "no final review on file", "sources/p/second-opinion/section-1.md":
             "no skeptical-referee report on file", "sources/p/COVERAGE.md": "no coverage pass on file",
             "sources/p/CONFIRMATION.md": "no confirmation round on file", "Papers/P/Sanity.lean": "Papers/P/Sanity.lean, the tests of the definitions, is missing or has no test",
             **{page: "pages for the mathematician not yet written: " + page for page in
                ("MAIN-STATEMENTS.md", "CORRECTIONS.md", "DIFFERENT-PROOFS.md", "HOW-TO-READ.md", "HOW-TO-VERIFY.md", "RESOURCES.md", "HOW-IT-WAS-MADE.md")}}

    def only(self, p, why):
        """`--status`, from the command line, gives exactly one reason, and it is this one."""
        code, out = self.status(p)
        self.assertEqual(code, 1, out)
        self.assertEqual(len(reasons(out)), 1, out)
        self.assertIn(why, reasons(out)[0])

    def fine(self, p):
        code, out = self.status(p)
        self.assertEqual((code, reasons(out)), (0, []), out)
        self.assertTrue(out.startswith("Finished"), out)

    def empty_file(self, rel):
        p, why = finished(self.world()), self.FILES[rel]
        p.path(rel).write_text(" \n \n" if rel.endswith(".lean") else " \n\t\n")       # nothing but white space
        self.only(p, why)
        p.path(rel).unlink()
        self.only(p, why)

    def test_file_with_nothing_in_it(self):
        p = finished(self.world())
        p.path("HOW-TO-READ.md").write_text("")
        self.only(p, self.FILES["HOW-TO-READ.md"])

    def test_the_pages_checked_are_the_ones_in_the_gate(self):
        m = self.project(Project({}, [])).module()
        self.assertEqual({page for page in self.FILES if "/" not in page}, set(m.PAGES))

    def test_tests_inside_comments_are_not_tests(self):
        p = finished(self.world())
        p.write("Papers/P/Sanity.lean", "import Papers.P.Defs\n-- example : True := trivial\n/-\nexample : True := trivial\ntheorem t : True := trivial\n-/\n"
                "#check P.«top»\n#check \"\nexample : True := trivial\n\"\n")
        self.only(p, "Papers/P/Sanity.lean, the tests of the definitions, is missing or has no test")

    def test_empty_final_review_from_the_command_line(self):
        p = finished(self.world())
        p.write("sources/p/FINAL-REVIEW.md", "\n")
        code, out = self.status(p)
        self.assertEqual(code, 1, out)
        self.assertEqual(out.strip().splitlines(), ["Not finished yet:", "  - paper p: no final review on file (sources/p/FINAL-REVIEW.md)"])

    def test_review_rows_are_required(self):
        p = finished(self.world())
        rows = p.read("sources/p/REVIEW.md")
        p.write("sources/p/REVIEW.md", rows.replace("| `P.plain` | Faithful |", "| `P.plain` | Differs |"))
        code, out = self.status(p)
        self.assertEqual(code, 1, out)
        self.assertIn("paper p: 1 frozen claim(s) with no review row for the frozen statement in REVIEW.md", out)
        self.assertIn("P.plain", out)
        p.write("sources/p/REVIEW.md", "\n")
        code, out = self.status(p)
        self.assertIn("paper p: 8 frozen claim(s) with no review row", out)

    def test_other_reasons(self):
        p = finished(self.world())
        self.fine(p)
        p.write("issues/open/0007-statement.md", "# Theorem 2 looks weaker than the paper\n\n- kind: statement review\n")
        self.only(p, "1 open issue(s) about a statement, a definition or the paper")
        p.path("issues/open/0007-statement.md").unlink()
        p.write("issues/open/0008-build.md", "# lake is slow\n\n- kind: tooling\n")
        self.fine(p)
        p.path("Papers/Example").mkdir()
        self.only(p, "the template's example is still here")
        p.path("Papers/Example").rmdir()
        p.write("sources/example/claims.txt", "")
        self.only(p, "the template's example is still here")
        shutil.rmtree(p.path("sources/example"))
        p.path("Papers/Q").mkdir()
        self.only(p, "Papers/Q/Sanity.lean, the tests of the definitions, is missing")
        p.path("Papers/Q").rmdir()
        p.edit("sources/p/RESULTS.md", "| Remark 9 | main.tex:9 | | | cited background: [3] |", "| Remark 9 | main.tex:9 | | not started | |")
        self.only(p, "paper p: 8 of 9 results proved (the rows of RESULTS.md that need a claim); not done: Remark 9 (no Lean name)")

    def test_unproved_work_is_not_finished(self):
        p = finished(self.world())
        p.edit("Library/Basic.lean", "  unfold twice; omega", "  sorry")               # no claim depends on it
        code, out = self.status(p)
        self.assertEqual(code, 1, out)
        self.assertEqual(reasons(out), ["1 declaration(s) of this project still rest on `sorry`: twice_eq",
                                        "the build reports `sorry` in 1 place(s): Library/Basic.lean:3",
                                        "1 `sorry` or `admit` left in the text of Library/ or Papers/"])
        p.edit("Library/Basic.lean", "  sorry", "  unfold twice; omega")
        lock = json.loads(p.read("sources/p/claims.lock.json"))
        del lock["claims"]["P.plain"]
        p.path("sources/p/claims.lock.json").write_text(json.dumps(lock))
        code, out = self.status(p)
        self.assertEqual(reasons(out), ["paper p: 7 of 8 results proved (the rows of RESULTS.md that need a claim); "
                                        "not done: Lemma 8 (P.plain is UNFROZEN)"])

    def test_problems_are_not_finished(self):
        p = finished(self.world())
        p.write("Papers/P/Cut.lean", "unsafe def P.cut : Nat := 1\n")
        code, out = self.status(p)
        self.assertEqual(code, 1, out)
        self.assertIn("2 problem(s) reported by the gate", out)
        self.assertIn("paper p: 0 of 8 results proved", out)

    def test_only_the_example_is_not_finished(self):
        p = finished(self.world())
        shutil.move(str(p.path("sources/p")), str(p.path("sources/example")))
        code, out = self.status(p)
        self.assertEqual(code, 1, out)
        self.assertIn("no paper has its results listed yet", out)


def problem(out, word, *parts):
    """Whether the gate printed a problem line starting with `word` that mentions every one of `parts`."""
    return any(l.startswith(word + " ") and all(x in l for x in parts) for l in problems(out))

def reasons(out):
    """The reasons `--status` lists."""
    return [l[4:] for l in out.splitlines() if l.startswith("  - ")]

BARS = ("Results proved or defined", "Statements reviewed by a second agent and frozen", "Statements written in Lean")

def bars(md):
    """The three bars of a paper on the progress page, in order: [(done, total), …]."""
    found = {m.group(1): (int(m.group(2)), int(m.group(3)))
             for m in re.finditer(r"(?m)^(" + "|".join(BARS) + r") +\S+ +(\d+) of (\d+) ", md)}
    return [found.get(b) for b in BARS]

def html_bars(page):
    """The same from progress.html."""
    found = {m.group(1): (int(m.group(2)), int(m.group(3)))
             for m in re.finditer(r"<span>([^<]+)</span><div class=\"t\"><i [^>]*></i></div><b>(\d+) of (\d+) \(", page)}
    return [found.get(b) for b in BARS]

def claims_are(p, text, paper="p"):
    """Write claims.txt, and take out of REVIEW.md the rows of claims that are no longer listed (the gate asks
    for that: a review file has rows for claims only)."""
    p.write(f"sources/{paper}/claims.txt", text)
    review = p.path(f"sources/{paper}/REVIEW.md")
    if review.exists():
        listed = {l.strip() for l in text.splitlines()}
        rows = review.read_text().splitlines(keepends=True)
        review.write_text("".join(l for l in rows if not l.startswith("| `") or l.split("`")[1] in listed))

def with_claims(p, names, paper="p"):
    claims_are(p, "".join(c + "\n" for c in names), paper)

def freeze(p, names, paper="p"):
    """Review and freeze `names` (they must be listed in claims.txt already)."""
    p.review(names, paper=paper)
    code, out = p.gate(paper, "--freeze", *names)
    assert code == 0, out


class Partial(GateTest):
    """A `partial def` is compiled to an opaque constant: the kernel never sees the body that was written."""
    LOOP = "partial def loop (n : Nat) : Nat := if n = 0 then 0 else loop (n - 1) + 1"

    def test_partial_claim_is_never_defined_or_proved(self):
        p = self.world()
        p.edit("Papers/P/Defs.lean", "def unrelated", self.LOOP + "\ndef unrelated")
        p.edit("Papers/P/Statements.lean", "end P", "theorem uses_partial (n : Nat) : loop n = loop n := rfl\nend P")
        with_claims(p, CLAIMS + ["P.loop", "P.uses_partial"])
        p.review(["P.loop", "P.uses_partial"])
        p.gate("p", "--freeze", "P.loop", "P.uses_partial")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual((st["P.loop"], st["P.uses_partial"]), ("NONSTANDARD", "NONSTANDARD"), out)
        self.assertIn("`unsafe` or `partial` definition", note(out, "P.loop"))
        self.assertIn("`unsafe` or `partial` definition", note(out, "P.uses_partial"))
        self.assertNothingProved(out)
        self.assertTrue(problem(out, "UNSAFE", "P.loop", "`partial`", "Papers.P.Defs"), out)
        self.assertIn(f"SHORTCUT     Papers/P/Defs.lean:30   ({PARTIAL})", out)
        # The body is not what the kernel holds: no edit of it may make these claims count.
        p.edit("Papers/P/Defs.lean", "else loop (n - 1) + 1", "else loop (n - 1) + 2")
        code, st, out = p.check()
        self.assertEqual((st["P.loop"], st["P.uses_partial"]), ("NONSTANDARD", "NONSTANDARD"), out)
        self.assertNothingProved(out)

    def test_partial_definition_that_no_claim_uses(self):
        p = self.world()
        p.edit("Papers/P/Defs.lean", "def unrelated", self.LOOP + "\ndef unrelated")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertTrue(problem(out, "UNSAFE", "P.loop", "`partial`"), out)
        self.assertEqual(st, {c: "UNTRUSTED" for c in CLAIMS}, out)

    def test_recursive_definitions_are_not_partial(self):
        """Lean keeps an unchecked copy of every recursive definition for the compiler (`f._unsafe_rec`). That
        is not a `partial` definition: the kernel has the real one."""
        p = self.world()
        p.edit("Papers/P/Defs.lean", "def unrelated", "def count : Nat → Nat\n  | 0 => 0\n  | n + 1 => count n + 1\n"
               "def halves (n : Nat) : Nat := if h : n = 0 then 0 else halves (n / 2) + 1\ntermination_by n\ndecreasing_by omega\n"
               "def unrelated")
        code, st, out = p.check()
        self.assertEqual((code, problems(out)), (0, []), out)
        self.assertEqual(st, {c: "PROVED" for c in CLAIMS}, out)


class Environment(GateTest):
    """What Lean's environment says about the project's own declarations, whatever the text looks like."""

    FLAGGED = {
        "unsafe": ("unsafe def P.cut : Nat := 1\n", "`unsafe`"),
        "partial": ("partial def P.cut (n : Nat) : Nat := P.cut (n + 1)\n", "`partial`"),
        "implemented_by": ("def P.quick (n : Nat) : Nat := n\n@[implemented_by P.quick] def P.cut (n : Nat) : Nat := n + 0\n", "`implemented_by`"),
        "extern": ('@[extern "cut_extern"] def P.cut (n : Nat) : Nat := n\n', "`extern`"),
        "extern_among_attributes": ('@[inline, extern "cut_extern"] def P.cut (n : Nat) : Nat := n\n', "`extern`"),
        "extern_added_later": ('def P.cut (n : Nat) : Nat := n\nattribute [extern "cut_extern"] P.cut\n', "`extern`"),
    }

    def flagged(self, name):
        text, what = self.FLAGGED[name]
        p = self.world()
        p.write("Papers/P/Cut.lean", text)
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertTrue(problem(out, "UNSAFE", "P.cut ", what, "Papers.P.Cut"), out)
        self.assertEqual(st, {c: "UNTRUSTED" for c in CLAIMS}, out)
        # The same with the text scan switched off: the environment alone is enough.
        m = p.module()
        m.SHORTCUTS = []
        found = m.problems(m.facts([]))
        self.assertTrue(found and all(l.startswith("UNSAFE ") for l in found), found)

    def test_constant_filled_in_by_initialize(self):
        """`initialize` leaves an opaque constant whose value in the kernel is arbitrary. A project may use it to
        register a simp set, so it is no problem by itself; a claim that is one, or rests on one, does not count."""
        p = self.world()
        p.write("Papers/P/Init.lean", "initialize P.five : Nat ← pure 5\ntheorem P.about_five : P.five = P.five := rfl\n")
        code, st, out = p.check()
        self.assertEqual((code, problems(out)), (0, []), out)
        self.assertEqual(st, {c: "PROVED" for c in CLAIMS}, out)
        with_claims(p, CLAIMS + ["P.five", "P.about_five"])
        p.review(["P.five", "P.about_five"])
        p.gate("p", "--freeze", "P.five", "P.about_five")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual((st["P.five"], st["P.about_five"], st["P.plain"]), ("NONSTANDARD", "NONSTANDARD", "PROVED"), out)
        self.assertIn("filled in by `initialize`", note(out, "P.five"))

    def test_native_decide_in_a_theorem_that_is_not_a_claim(self):
        """`decide` with native evaluation leaves an axiom of its own behind, in this project's file."""
        p = self.world()
        p.write("Papers/P/Cut.lean", "theorem P.cut : (2 : Nat) + 2 = 4 := by\n  decide (config := { native :=\n    true })\n")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertTrue(problem(out, "AXIOM", "P.cut._native.decide.ax_1_1", "Papers.P.Cut"), out)
        self.assertEqual(st, {c: "UNTRUSTED" for c in CLAIMS}, out)

for _name in Environment.FLAGGED:
    setattr(Environment, "test_flagged_" + _name, (lambda n: lambda self: self.flagged(n))(_name))


class Lexing(GateTest):
    """Comments and strings are found by Lean 4's lexical rules, and one that never ends is reported."""

    # (Lean text, is MARK in the text with comments blanked, is it still there with strings blanked too)
    CASES = [
        ("def P.«/-» : Nat := 1\nMARK", True, True),
        ("def «a\"b» := 1 MARK \"x\"", True, True),
        ("'\"' \"--\" MARK", True, True),
        ("'\\\"' \"--\" MARK", True, True),
        ("'\\'' \"--\" MARK", True, True),
        ("'\\\\' \"--\" MARK", True, True),
        ("'\\x41' '\\u0041' \"--\" MARK", True, True),
        ("'-' '-' MARK", True, True),
        ("x' \"--\" MARK", True, True),
        ("f '' s MARK", True, True),
        ("f '' s -- MARK", False, False),
        ("r#\"\\\"# \"--\" MARK", True, True),
        ("r\"\\\" \"--\" MARK", True, True),
        ("r##\"a \"# b\"## \"--\" MARK", True, True),
        ("bar\"--\" MARK", True, True),
        ("bar\"\\\"--\" MARK", True, True),                    # `bar"\"--"`: the r of `bar` does not make it a raw string
        ("x'\"'\"--\" MARK", False, False),                    # `x'"'"--"`: the prime belongs to `x`, so `"'"` is a string
        ("s!\"{n}{\"--\"}\" MARK", True, True),
        ("s! \"{n}{\"--\"}\" MARK", True, True),
        ("m!\"a {x} b\" \"--\" MARK", True, True),
        ("s!\"{n /- \" -/}\" MARK", True, True),
        ("s!\"{ {x with a := \"}\"} }\" MARK", True, True),
        ("s!\"\\{ -- }\" MARK", True, True),
        ("s!\"{MARK}\"", True, True),
        ("s!\"MARK {n}\"", True, False),
        ("\"a\\\n   b\" \"--\" MARK", True, True),
        ("\"a \\\" -- b\" MARK", True, True),
        ("\"\\\\\" -- MARK\"", False, False),
        ("\"{\" MARK", True, True),
        ("/- a /- b -/ c -/ MARK", True, True),
        ("/-- doc /- x -/ y -/ MARK", True, True),
        ("/-! mod doc -/ MARK", True, True),
        ("-- \"\nMARK", True, True),
        ("/- \" -/ MARK", True, True),
        ("/- «/- -/ -/ MARK", True, True),
        ("a -- MARK", False, False),
        ("a --MARK\n", False, False),
        ("/- MARK -/", False, False),
        ("/- a /- b -/ MARK -/", False, False),
        ("/-- MARK -/", False, False),
        ("def a := 'x' -- MARK", False, False),
        ("\"MARK\"", True, False),
        ("r#\"MARK\"#", True, False),
        ("\"a\" MARK \"b\"", True, True),
    ]
    OPEN = [("/- x", "comment"), ("a\n/- a /- b -/\nc", "comment"), ("\"abc", "string"), ("r#\"abc\"", "string"),
            ("s!\"{x\"", "string"), ("s!\"{x", "string"), ("/-- doc", "comment")]

    def test_lexing(self):
        m = self.project(Project({}, [])).module()
        for text, with_strings, without in self.CASES:
            for strings, expected in ((True, with_strings), (False, without)):
                got, open_at = m.lex(text, strings=strings)
                self.assertEqual("MARK" in got, expected, (text, strings, got))
                self.assertEqual(got.count("\n"), text.count("\n"), text)             # line numbers are kept
                self.assertEqual(open_at, [], text)
        for text, what in self.OPEN:
            got, open_at = m.lex(text)
            self.assertEqual(len(open_at), 1, text)
            self.assertIn(what, open_at[0][1], text)
        self.assertEqual(m.lex("a\n/- a /- b -/\nc")[1][0][0], 2)                       # the line where it starts

    def test_the_cases_are_lean(self):
        """Lean itself reads the samples above the same way: each compiles, with MARK where it is said to be."""
        p = self.unfrozen()
        p.write("Papers/P/Lex.lean", "\n".join([
            "def P.«/-» : Nat := 1", "def P.q1 : Char := '\\\"'", "def P.q2 : Char := '\"'", "def P.q3 : Char := '\\''",
            "def P.q4 : Char := '\\\\'", "def P.q5 : Char := '\\x41'", "def P.r1 : String := r#\"\\\"#", "def P.r2 : String := r\"\\\"",
            "def P.r3 : String := r##\"a \"# b\"##", "def P.s1 (n : Nat) : String := s!\"{n}{\"--\"}\"",
            "def P.s2 (n : Nat) : String := s! \"{n}{\"--\"}\"", "def P.s3 (n : Nat) : String := s!\"{n /- \" -/}\"",
            "def P.s4 : String := \"a\\\n   b\"", "def P.s5 : String := \"{\"", "def P.s6 : String := s!\"\\{ -- }\"",
            "/-- doc /- inner -/ still doc -/", "def P.d1 : Nat := 1", "def P.x' : Nat := 1", "def P.y : Nat := P.x'",
            "def P.s7 (x : Nat × Nat) : String := s!\"{ {x with fst := \"}\".length}.1 }\"",
            "#guard P.r1 == \"\\\\\" && P.r2 == \"\\\\\" && P.r3 == \"a \\\"# b\" && P.s1 0 == \"0--\" && P.s2 0 == \"0--\" && P.s3 1 == \"1\"",
            "#guard P.s4 == \"ab\" && P.s6 == \"{ -- }\" && P.s7 (0, 0) == \"1\" && P.q1 == P.q2 && P.q5 == 'A'", ""]))
        code, st, out = p.check()
        self.assertEqual((code, problems(out)), (0, []), out)

    def test_comment_or_string_that_never_ends(self):
        """Not compiled (Lean would refuse them): files under vendor/ are scanned whether or not they are built."""
        p = self.world()
        p.path("vendor/Lib").mkdir(parents=True)
        p.path("vendor/Lib/Open.lean").write_text("theorem a : True := trivial\n/- never closed\nunsafe def cut : Nat := 1\n")
        p.path("vendor/Lib/Str.lean").write_text("theorem a : True := trivial\ndef s : String := \"never closed\n")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertIn("SHORTCUT     vendor/Lib/Open.lean:2   (a comment that is never closed", out)
        self.assertIn("SHORTCUT     vendor/Lib/Str.lean:2   (a string that is never closed", out)
        self.assertNothingProved(out)

    def test_sorry_after_a_name_in_guillemets(self):
        """The text search for `sorry` reads the same text as the shortcut scan."""
        p = self.project(Project({}, []))
        p.write("Library/A.lean", "def P.«/-» : Nat := 1\ntheorem P.a : True := by sorry\ntheorem P.b : True := by admit\n"
                "-- sorry\n/- admit -/\ndef P.s : String := \"sorry\"\n")
        self.assertEqual(p.module().sorries_left(), 2)


class Claims(GateTest):
    """claims.txt names each claim once."""

    def test_duplicate_claims_are_an_error(self):
        p = finished(self.world())
        p.write("sources/p/claims.txt", "P.plain\n" * 8)
        code, st, out = p.check()
        self.assertNotEqual(code, 0, out)
        self.assertEqual(st, {}, out)
        self.assertIn("more than once", out)
        self.assertIn("P.plain", out)
        self.assertNotIn("Traceback", out)
        for args in (("--status",), ("p", "--freeze-all"), ("p", "--fingerprint")):
            code, out = p.gate(*args)
            self.assertNotEqual(code, 0, out)
            self.assertIn("more than once", out)
            self.assertNotIn("Finished", out)
        code, out = p.run(sys.executable, "tools/progress.py")
        md = p.read("PROGRESS.md")
        self.assertIn("more than once", md)
        self.assertNotIn("8 of 8", md)
        self.assertNotIn("100%", md)

    def test_one_declaration_listed_under_two_spellings(self):
        """Lean finds `P.plain` under `P.«plain»` too. Listed under both it would count as two claims, and a
        review row for one spelling would say nothing about the other: the gate reports nothing until one goes."""
        p = finished(self.world())
        claims = p.read("sources/p/claims.txt")
        p.write("sources/p/claims.txt", claims + "P.«plain»\n")
        code, st, out = p.check()
        self.assertNotEqual(code, 0, out)
        self.assertEqual(st, {}, out)
        self.assertIn("claims.txt lists one declaration under more than one name: P.plain and P.«plain»", out)
        self.assertNotIn("Traceback", out)
        for args in (("--status",), ("p", "--freeze-all"), ("p", "--fingerprint")):
            code, out = p.gate(*args)
            self.assertNotEqual(code, 0, out)
            self.assertIn("more than one name", out)
            self.assertNotIn("Finished", out)
        # Under the other spelling alone it is that claim, and the rows written for `P.plain` are not about it.
        p.write("sources/p/claims.txt", claims.replace("P.plain\n", "P.«plain»\n", 1))
        code, st, out = p.check()
        self.assertEqual((code, st["P.«plain»"]), (1, "UNFROZEN"), out)
        self.assertNothingProvedOrSilent(out)
        self.assertIn("a row for `P.plain`, which claims.txt does not list", out)

    def test_a_review_row_under_another_spelling_is_not_passed_over(self):
        p = finished(self.world())
        self.assertEqual(p.check()[0], 0)
        fp = p.gate("p", "--fingerprint", "P.plain")[1].split()[0]
        for name in ("P.«plain»", "_root_.P.plain"):
            q = self.project(p.copy())
            with open(q.path("sources/p/REVIEW.md"), "a") as f:
                f.write(f"\nSecond round:\n\n| Lean name | Verdict | Fingerprint |\n|---|---|---|\n| `{name}` | Differs | `{fp}` |\n")
            code, st, out = q.check()
            self.assertEqual((code, st["P.plain"]), (1, "UNREVIEWED"), out)
            self.assertIn(f"a row for `{name}`, which claims.txt does not list", out)
            self.assertNotIn("Finished", q.gate("--status")[1])

    def test_comments_and_blank_lines(self):
        p = self.world()
        claims_are(p, "# the paper's results\n\n  # indented comment\nP.plain\n   P.d_claim  \n\n")
        code, st, out = p.check()
        self.assertEqual((code, st), (0, {"P.plain": "PROVED", "P.d_claim": "PROVED"}), out)


class Rows(GateTest):
    """The paper's results are the rows of RESULTS.md; a row is done only through the claims it names."""

    def status(self, p):
        return p.gate("--status")

    def page(self, p):
        code, out = p.run(sys.executable, "tools/progress.py")
        self.assertEqual(code, 0, out)
        return p.read("PROGRESS.md"), p.read("progress.html")

    def test_rows_without_a_claim_are_not_hidden_by_extra_claims(self):
        """Nine rows, three of them never stated in Lean; eight proved claims, two of them named by no row."""
        p = finished(self.world())
        p.edit("Papers/P/Statements.lean", "end P", "theorem plain_as_printed : (2 : Nat) + 2 = 4 := rfl\n"
               "theorem headline : (2 : Nat) + 2 = 4 ∧ top 1 = 2 := ⟨rfl, rfl⟩\nend P")
        six = CLAIMS[:6]
        with_claims(p, six + ["P.plain_as_printed", "P.headline"])
        p.write("sources/p/RESULTS.md", results_table(six, "| Lemma 7 | main.tex:7 | | not started | |\n"
                                                           "| Lemma 8 | main.tex:8 | `P.c_far` | stated | |\n"
                                                           "| Lemma 9 | main.tex:9 | – | not started | |\n"))
        freeze(p, ["P.plain_as_printed", "P.headline"])
        code, st, out = p.check()
        self.assertEqual((code, set(st.values()), len(st)), (0, {"PROVED"}, 8), out)
        code, out = self.status(p)
        self.assertEqual(code, 1, out)
        self.assertIn("paper p: 6 of 9 results proved", out)
        self.assertRegex(out, r"Lemma 7 \(no Lean name")
        self.assertRegex(out, r"Lemma 8 \(P\.c_far is not listed in claims\.txt")
        self.assertRegex(out, r"Lemma 9 \(no Lean name")
        self.assertIn("paper p: 2 claim(s) of claims.txt that no row of RESULTS.md names: P.plain_as_printed, P.headline. "
                      "Every claim must be accounted for by a row", out)
        self.assertNotIn("Not counted", out)
        md, html = self.page(p)
        self.assertEqual(bars(md), [(6, 9), (6, 9), (6, 9)])               # out of the rows, not out of the claims
        self.assertEqual(html_bars(html), [(6, 9), (6, 9), (6, 9)])
        self.assertIn("6 of 9 (67%)", html)
        self.assertRegex(md, r"named by no row of RESULTS\.md.*`P\.plain_as_printed`, `P\.headline`")

    def test_a_row_with_two_names_needs_both(self):
        p = finished(self.world())
        p.write("sources/p/RESULTS.md", results_table(CLAIMS[:6], "| Theorem 7 (i), (ii) | main.tex:7 | `P.c_far`, `P.plain` | proved | |\n"))
        p.gate("--page")                                    # (the page names the results as RESULTS.md does)
        code, out = self.status(p)
        self.assertEqual(code, 0, out)
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 4 := by sorry")
        code, out = self.status(p)
        self.assertEqual(code, 1, out)
        self.assertIn("paper p: 6 of 7 results proved", out)
        self.assertRegex(out, r"Theorem 7 \(i\), \(ii\) \(P\.plain is OPEN\)")

    def test_a_name_cell_with_more_than_names_is_not_done(self):
        """`P.plain` with a remark beside it, or struck out: the page shows the remark, the row is not done."""
        for cell in ("`P.plain` (part i only; part ii open)", "~~`P.plain`~~"):
            p = finished(self.world())
            p.edit("sources/p/RESULTS.md", "| `P.plain` |", f"| {cell} |")
            out = not_finished(self, p, "paper p: 7 of 8 results proved", "holds more than Lean names", "that no row of RESULTS.md names: P.plain")

    def test_names_without_backticks(self):
        """A name without backticks may be shown as something else (`P._x_` is shown as `P.x` in italics), so
        it is not read: the row is not done, and the gate says to use backticks."""
        p = finished(self.world())
        p.write("sources/p/RESULTS.md", RESULTS_HEAD + "".join(f"| Lemma {i} | main.tex:{i} | `{c}` | proved | |\n" for i, c in enumerate(CLAIMS[:6], 1))
                + "| Theorem 7 | main.tex:7 | P.c_far, P.plain | proved | |\n")
        not_finished(self, p, "paper p: 6 of 7 results proved", "Theorem 7 (its `Lean name` cell holds more than Lean names", "each between backticks")
        p.edit("sources/p/RESULTS.md", "| P.c_far, P.plain |", "| `P.c_far`, `P.plain` |")
        p.gate("--page")
        code, out = self.status(p)
        self.assertEqual(code, 0, out)

    def test_a_row_of_dashes_is_a_row(self):
        """Only the line under the header is a rule. A whole row of dashes further down is what a second table
        without a blank line before it looks like, so it is reported; a row with dashes for cells still needs a claim."""
        p = finished(self.world())
        p.write("sources/p/RESULTS.md", results_table(CLAIMS, "| - | - | - | - | - |\n"))
        code, out = self.status(p)
        self.assertEqual(code, 1, out)
        self.assertIn("a second line of dashes inside a table", out)
        p.write("sources/p/RESULTS.md", results_table(CLAIMS, "| Theorem 9 | - | - | - | - |\n"))
        code, out = self.status(p)
        self.assertEqual(code, 1, out)
        self.assertIn("paper p: 8 of 9 results proved", out)

    def test_results_with_no_row_that_needs_a_claim(self):
        p = finished(self.world())
        p.write("sources/p/RESULTS.md", RESULTS_HEAD + "| Remark 1 | main.tex:1 | | | no claim: notation |\n")
        code, out = self.status(p)
        self.assertEqual(code, 1, out)
        self.assertIn("paper p: 0 of 0 results proved", out)

    def test_results_file_is_required(self):
        p = finished(self.world())
        p.path("sources/p/RESULTS.md").unlink()
        code, out = self.status(p)
        self.assertEqual(code, 1, out)
        self.assertEqual(len(reasons(out)), 1, out)
        self.assertIn("sources/p/RESULTS.md", out)
        md, html = self.page(p)
        self.assertEqual(bars(md), [(0, 0), (0, 0), (0, 0)])
        self.assertEqual(html_bars(html), [(0, 0), (0, 0), (0, 0)])
        self.assertIn("The results cannot be counted: sources/p/RESULTS.md is missing", md)
        self.assertIn("The results cannot be counted: sources/p/RESULTS.md is missing", html)
        self.assertEqual(ProgressPage.rows(None, md), {c: "PROVED" for c in CLAIMS})       # the claims are still shown

    def test_results_table_that_cannot_be_read(self):
        p = finished(self.world())
        rows = "".join(f"| Lemma {i} | `{c}` | |\n" for i, c in enumerate(CLAIMS, 1))
        for text, why in (("The results are listed in NOTES.md.\n", "no table"),
                          ("| Result | Name | Notes |\n|---|---|---|\n" + rows, "line 1"),
                          ("| Result | Lean name | Status |\n|---|---|---|\n" + rows, "line 1"),
                          (results_table(CLAIMS) + "\nUnnumbered assertions:\n\n| Sentence | Where |\n|---|---|\n| after Thm 1 | main.tex:40 |\n", "line 14"),
                          (results_table(CLAIMS) + "| Lemma 9 | `P.plain` |\n", "line 11")):
            p.write("sources/p/RESULTS.md", text)
            code, out = self.status(p)
            self.assertEqual(code, 1, (text, out))
            self.assertEqual(len(reasons(out)), 1, (text, out))
            self.assertIn("sources/p/RESULTS.md", reasons(out)[0])
            self.assertIn(why, reasons(out)[0], text)

    def test_columns_are_found_by_their_names(self):
        """Three columns are enough when they are the right ones; the row without a name is not done."""
        p = finished(self.world())
        p.write("sources/p/RESULTS.md", "# Results\n\n|  **Lean Name** | Result | notes |\n|:--|--:|---|\n"
                + "".join(f"| `{c}` | Lemma {i} | |\n" for i, c in enumerate(CLAIMS, 1)) + "| | Theorem 9 | still to state |\n"
                + "\n## Unnumbered assertions\n\n| Result | Where | Lean name | Notes |\n|---|---|---|---|\n| after Thm 1 | main.tex:40 | | cited background: [2] |\n")
        code, out = self.status(p)
        self.assertEqual(code, 1, out)
        self.assertEqual(len(reasons(out)), 1, out)
        self.assertIn("paper p: 8 of 9 results proved", out)
        self.assertIn("Theorem 9", out)
        p.edit("sources/p/RESULTS.md", "| | Theorem 9 | still to state |\n", "")
        p.gate("--page")
        code, out = self.status(p)
        self.assertEqual(code, 0, out)

    def test_only_the_notes_cell_exempts_a_row(self):
        p = finished(self.world())
        for row in ("| Theorem 9 | main.tex:9 | | not started | needs the no claim trick of [4] |\n",
                    "| Theorem 9, no claim | main.tex:9 | | not started | |\n",
                    "| Theorem 9 | main.tex:9 | | cited background | hard |\n"):
            p.write("sources/p/RESULTS.md", results_table(CLAIMS, row))
            code, out = self.status(p)
            self.assertEqual(code, 1, (row, out))
            self.assertIn("paper p: 8 of 9 results proved", out)
            self.assertIn("Theorem 9", out)
        for row in ("| Remark 9 | main.tex:9 | | | no claim: a remark on notation |\n",
                    "| Remark 9 | main.tex:9 | | | **Cited background**: [3, Thm 2] |\n",
                    "| Remark 9 | main.tex:9 | | | `No claim`: notation only |\n",
                    "| Remark 9 | main.tex:9 | | | _No claim_: notation only |\n",
                    "| Remark 9 | main.tex:9 | | | __Cited background__: [3] |\n",
                    "| Remark 9 | main.tex:9 | – | | No claim. |\n",
                    "| Remark 9 | main.tex:9 | `Nat.add_comm` | | cited background: [3]; in Lean's library |\n"):
            p.write("sources/p/RESULTS.md", results_table(CLAIMS, row))
            code, out = self.status(p)
            self.assertEqual(code, 0, (row, out))

    def test_a_sentence_that_begins_like_a_marker_exempts_nothing(self):
        """`no claim` and `cited background` leave a row out only as markers. A sentence about the result that
        happens to begin with those words does not, and neither does a marker beside a name cell that the gate
        could not read."""
        p = finished(self.world())
        for row, why in (("| Theorem 9 | main.tex:9 | | not started | No claims are weakened here |\n", "no Lean name (to leave a row out"),
                         ("| Theorem 9 | main.tex:9 | | not started | No claim of optimality is made |\n", "no Lean name (to leave a row out"),
                         ("| Theorem 9 | main.tex:9 | | not started | Cited background is not enough: needs [4] in full |\n", "no Lean name (to leave a row out"),
                         ("| Theorem 9 | main.tex:9 | | not started | Cited background, but the proof here is new |\n", "no Lean name (to leave a row out"),
                         ("| Theorem 9 | main.tex:9 | | not started | Cited background (Theorem 2 of [3]), reproved in §3 |\n", "no Lean name (to leave a row out"),
                         ("| Theorem 9 | main.tex:9 | | not started | No claim. Proof is in Appendix A. |\n", "no Lean name (to leave a row out"),
                         ("| Theorem 9 | main.tex:9 | | not started | no claim - but see Theorem 2 |\n", "no Lean name (to leave a row out"),
                         ("| Theorem 9 | main.tex:9 | | not started | *Cited* background; we give a proof here |\n", "no Lean name (to leave a row out"),
                         ("| Theorem 9 | main.tex:9 | `Nat.add_comm` | | cited background from [3] |\n",
                          "Nat.add_comm is not listed in claims.txt (to leave a row out of the count, begin its Notes with `no claim:` or `cited background:`;"),
                         ("| Theorem 9 | main.tex:9 | `P.missing_thm` (still open!) | open | No claim: see the issue |\n", "holds more than Lean names"),
                         ("| Theorem 9 | main.tex:9 | n/a | | cited background: [3] |\n", "holds more than Lean names")):
            p.write("sources/p/RESULTS.md", results_table(CLAIMS, row))
            out = not_finished(self, p, "paper p: 8 of 9 results proved", "Theorem 9", why)
        m = p.module()
        for notes, exempt, near in (("no claim", True, False), ("no claim: x", True, False), ("no claim:x", True, False), ("no claim.", True, False),
                                    ("cited background", True, False), ("cited background: [3]", True, False), ("no claim_: x", True, False),
                                    ("cited background__: [3]", True, False),
                                    ("no claim (x)", False, True), ("no claim - notation", False, True), ("cited background [3]", False, True),
                                    ("cited background, [3]", False, True), ("no claim. see appendix a.", False, True), ("no claim; x", False, True),
                                    ("no claim :x", False, True), ("no claim_s: x", False, True),
                                    ("no claims are weakened here", False, True), ("no claim of optimality is made", False, True),
                                    ("cited background from [3]", False, True), ("cited backgrounds", False, True), ("see no claim: x", False, False)):
            self.assertEqual((bool(m.EXEMPT.match(notes)), notes.startswith(("no claim", "cited background")) and not m.EXEMPT.match(notes)), (exempt, near), notes)

    def test_written_counts_only_claims_that_exist(self):
        p = self.world()
        with_claims(p, CLAIMS + ["P.no_such_theorem"])
        p.write("sources/p/RESULTS.md", results_table(CLAIMS + ["P.no_such_theorem"]))
        md, html = self.page(p)
        self.assertEqual(bars(md), [(8, 9), (8, 9), (8, 9)])
        self.assertEqual(html_bars(html), [(8, 9), (8, 9), (8, 9)])
        self.assertIn("<b>8 of 9 (89%)</b>", html)


class Withdrawn(GateTest):
    """A frozen statement counts only while REVIEW.md still backs it."""

    def test_review_withdrawn_after_freezing(self):
        p = finished(self.world())
        p.review(["P.plain"], verdict="Differs")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual(st, dict({c: "PROVED" for c in CLAIMS}, **{"P.plain": "UNREVIEWED"}), out)
        self.assertIn('says "differs"', note(out, "P.plain"))
        self.assertIn("p: 7 proved, 1 unreviewed of 8 claims", out)
        code, out = p.run(sys.executable, "tools/progress.py")
        md, html = p.read("PROGRESS.md"), p.read("progress.html")
        self.assertEqual(ProgressPage.rows(None, md), st)
        self.assertEqual(bars(md), [(7, 8), (7, 8), (8, 8)])
        self.assertEqual(html_bars(html), [(7, 8), (7, 8), (8, 8)])
        self.assertRegex(html, r'<code>P\.plain</code></td><td class="">UNREVIEWED<')
        code, out = p.gate("--status")
        self.assertEqual(code, 1, out)
        self.assertIn("paper p: 7 of 8 results proved", out)
        self.assertRegex(out, r"Lemma 8 \(P\.plain is UNREVIEWED\)")
        p.review(["P.plain"])                                    # reviewed again, and found faithful: nothing to re-freeze
        code, st, out = p.check()
        self.assertEqual((code, st), (0, {c: "PROVED" for c in CLAIMS}), out)

    def test_review_row_removed_or_for_another_statement(self):
        p = self.world()
        rows = p.read("sources/p/REVIEW.md")
        mine = next(l for l in rows.splitlines() if "`P.plain`" in l)
        p.path("sources/p/REVIEW.md").write_text(rows.replace(mine + "\n", ""))
        code, st, out = p.check()
        self.assertEqual((code, st["P.plain"], st["P.d_claim"]), (1, "UNREVIEWED", "PROVED"), out)
        self.assertIn("no row for it in REVIEW.md", note(out, "P.plain"))
        other = p.fingerprints()["P.d_claim"]
        p.path("sources/p/REVIEW.md").write_text(rows + f"| `P.plain` | Faithful | `{other}` | |\n")
        code, st, out = p.check()
        self.assertEqual((code, st["P.plain"]), (1, "UNREVIEWED"), out)
        self.assertIn("is for another version", note(out, "P.plain"))
        p.path("sources/p/REVIEW.md").unlink()
        code, st, out = p.check()
        self.assertEqual((code, st), (1, {c: "UNREVIEWED" for c in CLAIMS}), out)

    def test_open_claim_whose_review_was_withdrawn(self):
        """Still to be proved, and no longer backed by a review: it stays OPEN, and the note says both."""
        p = self.world()
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 4 := by sorry")
        p.review(["P.plain"], verdict="Cannot tell")
        code, st, out = p.check()
        self.assertEqual(st["P.plain"], "OPEN", out)
        self.assertIn('says "cannot tell"', note(out, "P.plain"))


class Unproved(GateTest):
    """`--status` is not satisfied while anything compiled from the project rests on `sorry`."""

    def test_admit_in_the_library(self):
        p = finished(self.world())
        p.edit("Library/Basic.lean", "  unfold twice; omega", "  admit")               # no claim depends on it
        code, out = p.gate("--status")
        self.assertEqual(code, 1, out)
        self.assertIn("1 declaration(s) of this project still rest on `sorry`: twice_eq", out)
        self.assertIn("1 `sorry` or `admit` left in the text of Library/ or Papers/", out)
        self.assertIn("Library/Basic.lean:3", out)                                     # the build's own warning

    def test_admit_in_an_example(self):
        """An `example` leaves nothing in the compiled file. The build warns about it, on a later run as well."""
        p = finished(self.world())
        p.edit("Papers/P/Sanity.lean", "example : top 1 = 2 := rfl", "example : top 1 = 2 := rfl\nexample : top 1 = 999 := by admit")
        for run in range(2):
            code, out = p.gate("--status")
            self.assertEqual(code, 1, (run, out))
            self.assertIn("the build reports `sorry` in 1 place(s): Papers/P/Sanity.lean:5", out)
        self.assertNotIn("still rest on", out)

    def test_sorry_the_text_does_not_show(self):
        """A tactic of the project's own that closes a goal with `sorry`: the words `sorry` and `admit` are
        nowhere in the text. Lean's environment has it, and so has the build."""
        p = finished(self.world())
        p.write("Papers/P/Later.lean", """\
            import Lean
            open Lean Elab Tactic

            elab "later" : tactic => do admitGoal (← getMainGoal)

            theorem P.gap : (1 : Nat) = 2 := by later
            """)
        code, out = p.gate("--status")
        self.assertEqual(code, 1, out)
        self.assertEqual(reasons(out), ["1 declaration(s) of this project still rest on `sorry`: P.gap",
                                        "the build reports `sorry` in 1 place(s): Papers/P/Later.lean:6"], out)

    def test_sorry_in_the_template_example_is_its_own_reason(self):
        p = finished(self.world())
        p.write("Papers/Example/Statements.lean", "theorem Example.stub : (1 : Nat) = 1 := by sorry\n")
        code, out = p.gate("--status")
        self.assertEqual(reasons(out), ["the template's example is still here (delete Papers/Example and sources/example)"], out)


class Modules(GateTest):
    """Every compiled module of the project is tied to the source file it was compiled from."""

    def test_module_named_like_a_scanned_file(self):
        """A library elsewhere provides a module `Defs`. That Papers/P/Defs.lean exists says nothing about it."""
        p = self.world()
        p.path("lakefile.toml").write_text(LAKEFILE + '\n[[lean_lib]]\nname = "Defs"\nsrcDir = "elsewhere"\n')
        p.write("elsewhere/Defs.lean", "theorem Elsewhere.fact : (1 : Nat) = 1 := rfl\n")
        p.edit("Papers/P/Statements.lean", "import Papers.P.Lemmas", "import Papers.P.Lemmas\nimport Defs")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual([l.split()[0:2] for l in problems(out)], [["UNSCANNED", "Defs"]], out)
        self.assertIn("elsewhere/Defs.lean", problems(out)[0])
        self.assertEqual(st, {c: "UNTRUSTED" for c in CLAIMS}, out)

    def test_file_that_lake_build_alone_would_skip(self):
        """With the paper's library taken out of the default targets, `lake build` no longer compiles its files,
        and their old compiled files stay behind. The gate compiles every file itself and reads the new ones."""
        p = self.world()
        p.path("lakefile.toml").write_text(LAKEFILE.replace('defaultTargets = ["Library", "Papers"]', 'defaultTargets = ["Library"]'))
        code, st, out = p.check()
        self.assertEqual((code, st), (0, {c: "PROVED" for c in CLAIMS}), out)
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 2 + 2 := rfl")       # another statement
        self.assertEqual(p.run("lake", "build")[0], 0)                                         # which lake does not look at
        code, st, out = p.check()
        self.assertEqual((code, st), (1, dict({c: "PROVED" for c in CLAIMS}, **{"P.plain": "CHANGED"})), out)
        p.edit("Papers/P/Statements.lean", "theorem plain : (2 : Nat) + 2 = 2 + 2 := rfl", "theorem plain : (2 : Nat) + 2 = 5 := rfl")
        for args in (("p",), ("--status",), ("p", "--fingerprint")):
            code, out = p.gate(*args)
            self.assertNotEqual(code, 0, out)
            self.assertEqual(p.statuses(out), {}, out)
            self.assertIn("The project does not build", out)
            self.assertIn("Papers/P/Statements.lean", out)

    def test_file_that_belongs_to_no_library(self):
        p = self.world()
        p.path("lakefile.toml").write_text(LAKEFILE.replace('globs = ["Papers.+"]', 'globs = ["Papers.P.Defs", "Papers.P.Lemmas", "Papers.P.Sanity"]'))
        code, st, out = p.check()
        self.assertNotEqual(code, 0, out)
        self.assertEqual(st, {}, out)
        self.assertIn("The project does not build", out)
        self.assertIn("each must belong to a library of lakefile.toml", out)

    def test_compiled_file_lake_knows_no_source_for(self):
        """A library is taken out of lakefile.toml, and its compiled file stays behind. A file that imports it
        still compiles, against the old compiled file, whose source the gate has no way to find."""
        p = self.world()
        p.path("lakefile.toml").write_text(LAKEFILE + '\n[[lean_lib]]\nname = "Borrowed"\nsrcDir = "vendor/borrowed"\n')
        p.write("vendor/borrowed/Borrowed.lean", "theorem Borrowed.fact : (2 : Nat) + 2 = 4 := rfl\n")
        p.edit("Papers/P/Statements.lean", "import Papers.P.Lemmas", "import Papers.P.Lemmas\nimport Borrowed")
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 4 := Borrowed.fact")
        code, st, out = p.check()
        self.assertEqual((code, st), (0, {c: "PROVED" for c in CLAIMS}), out)
        m = p.module()
        self.assertEqual({k: v.resolve() for k, v in m.facts([]).sources.items()},
                         {k: p.path(v).resolve() for k, v in {"Library.Basic": "Library/Basic.lean", "Borrowed": "vendor/borrowed/Borrowed.lean",
                          "Papers.P.Defs": "Papers/P/Defs.lean", "Papers.P.Lemmas": "Papers/P/Lemmas.lean",
                          "Papers.P.Sanity": "Papers/P/Sanity.lean", "Papers.P.Statements": "Papers/P/Statements.lean"}.items()})
        p.path("lakefile.toml").write_text(LAKEFILE)
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertEqual([l.split()[0:2] for l in problems(out)], [["UNSCANNED", "Borrowed"]], out)
        self.assertIn("lake knows no source file for it", out)
        self.assertEqual(st, {c: "UNTRUSTED" for c in CLAIMS}, out)

    def test_lake_answer_that_cannot_be_read(self):
        """If lake does not name a source file for every module it was asked about, the gate stops. (lake's
        answer is replaced by hand here: no project was found for which lake answers wrongly.)"""
        p = self.world()
        m = p.module()
        F, real = m.facts([]), m.run
        for answer in ("", '"' + str(p.path("Library/Basic.lean")) + '"\n', "not what was asked\n"):
            m.run = lambda cmd, apart=False: (0, (answer, "")) if cmd[:2] == ["lake", "query"] else real(cmd, apart)
            with self.assertRaises(SystemExit) as stop:
                m.tie(F)
            self.assertIn("lake did not say which file each module is compiled from", str(stop.exception))

    def test_private_axiom_in_a_module_file(self):
        """A file that starts with `module` keeps what is not `public` to itself. The gate sees it all the same,
        here in a vendored file that no file of Library/ or Papers/ is, so that it is loaded only as an import."""
        p = self.world()
        p.path("lakefile.toml").write_text(LAKEFILE + '\n[[lean_lib]]\nname = "Borrowed"\nsrcDir = "vendor/borrowed"\n')
        p.write("vendor/borrowed/Borrowed.lean", "module\n\naxiom hidden : (2 : Nat) + 2 = 4\npublic theorem Borrowed.fact : (2 : Nat) + 2 = 4 := hidden\n"
                "theorem Borrowed.later : (1 : Nat) = 1 := by sorry\n")
        p.edit("Papers/P/Statements.lean", "import Papers.P.Lemmas", "import Papers.P.Lemmas\nimport Borrowed")
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 4 := Borrowed.fact")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertTrue(problem(out, "AXIOM", "hidden", "in Borrowed"), out)
        self.assertEqual(st["P.plain"], "NONSTANDARD", out)
        self.assertIn("Borrowed", json.loads(p.read(".check/replayed.json")))
        finished(p)
        code, out = p.gate("--status")
        self.assertRegex(out, r"1 declaration\(s\) of this project still rest on `sorry`: .*Borrowed\.later")

    def test_claim_that_is_not_public(self):
        p = self.unfrozen()
        p.write("Papers/P/Mod.lean", "module\n\nnamespace P\ntheorem quiet : (1 : Nat) = 1 := rfl\npublic theorem loud : (1 : Nat) = 1 := rfl\n"
                "unsafe def risk : Nat := 1\nend P\n")
        with_claims(p, ["P.quiet", "P.loud"])
        code, st, out = p.check()
        self.assertEqual(st, {"P.quiet": "UNTRUSTED", "P.loud": "UNTRUSTED"}, out)
        self.assertTrue(problem(out, "UNSAFE", "P.risk", "`unsafe`", "Papers.P.Mod"), out)
        p.edit("Papers/P/Mod.lean", "unsafe def risk : Nat := 1\n", "")
        freeze(p, ["P.quiet", "P.loud"])
        code, st, out = p.check()
        self.assertEqual((code, st), (0, {"P.quiet": "PROVED", "P.loud": "PROVED"}), out)

    def test_two_private_declarations_of_one_name(self):
        p = self.unfrozen()
        p.write("Papers/P/One.lean", "namespace P\nprivate theorem twin : (1 : Nat) = 1 := rfl\nend P\n")
        p.write("Papers/P/Two.lean", "namespace P\nprivate theorem twin : (2 : Nat) = 2 := rfl\nend P\n")
        with_claims(p, ["P.twin"])
        code, st, out = p.check()
        self.assertEqual((code, st), (1, {"P.twin": "MISSING"}), out)


class Structures(GateTest):
    """A structure's field names, their order and their default values are part of its fingerprint."""

    def changed(self, *edits):
        p = self.unfrozen()
        with_claims(p, ["P.Pt"])
        freeze(p, ["P.Pt"])
        code, st, out = p.check()
        self.assertEqual((code, st), (0, {"P.Pt": "DEFINED"}), out)
        for old, new in edits:
            p.edit("Papers/P/Defs.lean", old, new)
        code, st, out = p.check()
        self.assertEqual((code, st), (1, {"P.Pt": "CHANGED"}), out)
        return out

    def test_field_renamed(self):
        out = self.changed(("  y : Nat", "  w : Nat"), ("⟨a.x + b.x, a.y + b.y⟩", "⟨a.x + b.x, a.w + b.w⟩"))
        self.assertIn("the statement itself", out)

    def test_field_renamed_under_a_theorem(self):
        """A theorem that mentions only the type: the names of the fields are under it all the same."""
        p = self.unfrozen()
        p.edit("Papers/P/Statements.lean", "end P", "theorem about_pt (p : Pt) : p = p := rfl\nend P")
        with_claims(p, ["P.about_pt"])
        freeze(p, ["P.about_pt"])
        p.edit("Papers/P/Defs.lean", "  y : Nat", "  w : Nat")
        p.edit("Papers/P/Defs.lean", "⟨a.x + b.x, a.y + b.y⟩", "⟨a.x + b.x, a.w + b.w⟩")
        code, st, out = p.check()
        self.assertEqual((code, st), (1, {"P.about_pt": "CHANGED"}), out)
        self.assertIn("P.Pt (changed)", out)

    def test_fields_swapped(self):
        self.changed(("  x : Nat\n  y : Nat", "  y : Nat\n  x : Nat"))

    def test_default_value_added(self):
        self.changed(("  y : Nat", "  y : Nat := 7"))

    def test_default_value_changed_or_moved(self):
        p = self.unfrozen()
        p.edit("Papers/P/Defs.lean", "  y : Nat", "  y : Nat := 7\n  z : Nat")
        p.edit("Papers/P/Defs.lean", "⟨n, n⟩", "⟨n, n, n⟩")
        p.edit("Papers/P/Defs.lean", "⟨a.x + b.x, a.y + b.y⟩", "⟨a.x + b.x, a.y + b.y, a.z⟩")
        with_claims(p, ["P.Pt", "P.s_direct"])
        freeze(p, ["P.Pt", "P.s_direct"])
        before = p.fingerprints()
        p.edit("Papers/P/Defs.lean", "  y : Nat := 7", "  y : Nat := 8")
        code, st, out = p.check()
        self.assertEqual((code, st), (1, {"P.Pt": "CHANGED", "P.s_direct": "CHANGED"}), out)
        p.edit("Papers/P/Defs.lean", "  y : Nat := 8\n  z : Nat", "  y : Nat\n  z : Nat := 7")
        code, st, out = p.check()
        self.assertEqual((code, st), (1, {"P.Pt": "CHANGED", "P.s_direct": "CHANGED"}), out)
        p.edit("Papers/P/Defs.lean", "  y : Nat\n  z : Nat := 7", "  y : Nat := 7\n  z : Nat")
        self.assertEqual(p.fingerprints(), before)                     # restored


KINDS = """\
    import Papers.P.Defs
    namespace P

    opaque secret : Nat
    theorem about_secret : secret = secret := rfl

    mutual
    inductive Even' : Nat → Prop
      | zero : Even' 0
      | succ {n : Nat} : Odd' n → Even' (n + 1)
    inductive Odd' : Nat → Prop
      | succ {n : Nat} : Even' n → Odd' (n + 1)
    end
    theorem odd_one : Odd' 1 := .succ .zero

    inductive Tree where
      | node : List Tree → Tree
    def Tree.leaf : Tree := .node []
    theorem tree_claim : Tree.leaf = .node [] := rfl

    def halves (n : Nat) : Nat := if h : n = 0 then 0 else halves (n / 2) + 1
    termination_by n
    decreasing_by omega
    theorem halves_zero : halves 0 = 0 := by unfold halves; simp

    universe u v
    theorem upoly {α : Type u} {β : Type v} (a : α) (b : β) : (a, b).1 = a := rfl

    private def hidden (n : Nat) : Nat := n + 2
    theorem uses_hidden : hidden 1 = 3 := rfl

    mutual
    def isEven : Nat → Bool
      | 0 => true
      | n + 1 => isOdd n
    def isOdd : Nat → Bool
      | 0 => false
      | n + 1 => isEven n
    end
    theorem even_two : isEven 2 = true := rfl

    theorem «odd-name» : (1 : Nat) = 1 := rfl
    end P
    """
KIND_CLAIMS = {"P.secret": "DEFINED", "P.about_secret": "PROVED", "P.Even'": "DEFINED", "P.odd_one": "PROVED", "P.Tree": "DEFINED",
               "P.tree_claim": "PROVED", "P.halves": "DEFINED", "P.halves_zero": "PROVED", "P.upoly": "PROVED",
               "P.hidden": "DEFINED", "P.uses_hidden": "PROVED", "P.even_two": "PROVED", "P.«odd-name»": "PROVED"}

def kinds_world():
    def make():
        p = unfrozen_world()
        p.write("Papers/P/Kinds.lean", KINDS)
        with_claims(p, list(KIND_CLAIMS))
        freeze(p, list(KIND_CLAIMS))
        return p
    return shared("kinds", make)

class Kinds(GateTest):
    """Kinds of declaration a claim can be: each reads PROVED or DEFINED, and a change under it is noticed."""

    def edited(self, old, new, changed):
        p = self.project(kinds_world())
        p.edit("Papers/P/Kinds.lean", old, new)
        code, st, out = p.check()
        self.assertEqual(st, dict(KIND_CLAIMS, **{c: "CHANGED" for c in changed}), out)
        self.assertEqual(code, 1 if changed else 0, out)
        return out

    def test_every_kind_counts(self):
        p = self.project(kinds_world())
        code, st, out = p.check()
        self.assertEqual((code, problems(out)), (0, []), out)
        self.assertEqual(st, KIND_CLAIMS, out)
        self.assertIn("p: 5 defined, 8 proved of 13 claims; 0 not yet frozen", out)

    def test_opaque_constant(self):
        self.edited("opaque secret : Nat", "opaque secret : Int", ["P.secret", "P.about_secret"])

    def test_opaque_constant_given_a_value(self):
        self.edited("opaque secret : Nat", "opaque secret : Nat := 5", ["P.secret", "P.about_secret"])

    def test_mutual_inductive_types(self):
        out = self.edited("  | succ {n : Nat} : Even' n → Odd' (n + 1)\n", "  | succ {n : Nat} : Even' n → Odd' (n + 1)\n  | weird : Odd' 0\n",
                          ["P.Even'", "P.odd_one"])
        self.assertIn("P.Odd'.weird (now used)", note(out, "P.odd_one"))

    def test_nested_inductive_type(self):
        out = self.edited("  | node : List Tree → Tree\n", "  | node : List Tree → Tree\n  | tip : Tree\n", ["P.Tree", "P.tree_claim"])
        self.assertIn("P.Tree.tip (now used)", note(out, "P.tree_claim"))

    def test_definitions_of_a_mutual_block(self):
        # Lean compiles each definition of a `mutual` block into a term that does not name the others. A change
        # in the one that the claim does not name is noticed all the same, and is named.
        out = self.edited("  | 0 => false\n", "  | 0 => true\n", ["P.even_two"])
        self.assertIn("P.isOdd (changed)", note(out, "P.even_two"))

    def test_definition_by_well_founded_recursion(self):
        out = self.edited("else halves (n / 2) + 1", "else halves (n / 2) + 2", ["P.halves", "P.halves_zero"])
        self.assertIn("P.halves (changed)", note(out, "P.halves_zero"))

    def test_universe_names_do_not_matter(self):
        self.edited("universe u v\ntheorem upoly {α : Type u} {β : Type v}", "universe w z\ntheorem upoly {α : Type w} {β : Type z}", [])

    def test_universe_levels_matter(self):
        self.edited("theorem upoly {α : Type u} {β : Type v}", "theorem upoly {α : Type u} {β : Type u}", ["P.upoly"])

    def test_private_definition(self):
        out = self.edited("private def hidden (n : Nat) : Nat := n + 2", "private def hidden (n : Nat) : Nat := 2 + n", ["P.hidden", "P.uses_hidden"])
        self.assertIn("P.hidden (changed)", note(out, "P.uses_hidden"))

    def test_name_in_guillemets(self):
        out = self.edited("theorem «odd-name» : (1 : Nat) = 1 := rfl", "theorem «odd-name» : (1 : Nat) = 0 + 1 := rfl", ["P.«odd-name»"])
        p = self.project(kinds_world())
        code, out = p.gate("p", "--fingerprint", "P.«odd-name»")
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"(?m)^[0-9a-f]{64}  P\.«odd-name»$")


class FreezeCommands(GateTest):
    """The freeze commands on claims that need nothing done."""

    def unchanged(self, p, *args):
        before = p.path("sources/p/claims.lock.json").read_bytes()
        code, out = p.gate("p", *args)
        self.assertEqual(p.path("sources/p/claims.lock.json").read_bytes(), before, out)
        return code, out

    def test_freeze_of_a_frozen_unchanged_claim(self):
        p = self.world()
        code, out = self.unchanged(p, "--freeze", "P.plain", "P.d_claim")
        self.assertEqual((code, out.strip().splitlines()), (0, ["already frozen, unchanged: P.plain", "already frozen, unchanged: P.d_claim"]), out)
        code, out = self.unchanged(p, "--refreeze", "P.plain")
        self.assertEqual((code, out.strip()), (0, "already frozen, unchanged: P.plain"), out)

    def test_freeze_all_with_nothing_to_freeze(self):
        p = self.world()
        code, out = self.unchanged(p, "--freeze-all")
        self.assertEqual((code, out.strip()), (0, "nothing to freeze: every claim is frozen already"), out)

    def test_refreeze_of_an_unfrozen_claim(self):
        """Nothing to replace: it is frozen like any other, and needs its review row like any other."""
        p = self.unfrozen()
        code, out = p.gate("p", "--refreeze", "P.plain")
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"(?m)^REFUSED +P\.plain .*no row for it")
        self.assertFalse(p.path("sources/p/claims.lock.json").exists())
        p.review(["P.plain"])
        code, out = p.gate("p", "--refreeze", "P.plain")
        self.assertEqual((code, out.strip()), (0, "froze P.plain"), out)
        code, st, out = p.check()
        self.assertEqual(st["P.plain"], "PROVED", out)

    def test_freeze_does_not_need_a_clean_project(self):
        """Freezing records a reviewed statement; whether it counts is decided by the gate afterwards."""
        p = self.unfrozen()
        p.write("Papers/P/Cut.lean", "unsafe def P.cut : Nat := 1\n")
        freeze(p, ["P.plain"])
        code, st, out = p.check()
        self.assertEqual(st["P.plain"], "UNTRUSTED", out)


class FinishRules(GateTest):
    """More of the finish checklist, each from the command line."""

    def only(self, p, why):
        code, out = p.gate("--status")
        self.assertEqual(code, 1, out)
        self.assertEqual(len(reasons(out)), 1, out)
        self.assertIn(why, reasons(out)[0])

    def fine(self, p):
        code, out = p.gate("--status")
        self.assertEqual((code, reasons(out)), (0, []), out)

    def test_issue_about_a_definition(self):
        p = finished(self.world())
        p.write("issues/open/0009-definition.md", "# `P.top` is not the paper's notion\n\n- Kind: definition\n- Where: Papers/P/Defs.lean\n")
        self.only(p, "1 open issue(s) about a statement, a definition or the paper")
        shutil.move(str(p.path("issues/open/0009-definition.md")), str(p.path("issues/closed/0009-definition.md")))
        self.fine(p)

    def test_which_kinds_of_issue_block(self):
        """The kinds of docs/7-issues.md. Only the `Kind` line is read when there is one."""
        p = self.project(Project({}, []))
        m = p.module()
        for kind, blocks in (("statement suspected false", True), ("statement not faithful", True), ("statement review", True),
                             ("paper error", True), ("definition", True), ("Definition differs from the paper", True),
                             ("environment", False), ("instructions", False), ("stuck", False), ("other", False)):
            p.write("issues/open/0010.md", f"# Something about the statement of the paper\n- Kind: {kind}\n- Where: the definition of P.top\n")
            self.assertEqual(m.blocking_issues(), ["0010.md"] if blocks else [], kind)
        p.write("issues/open/0010.md", "# The definition of P.top looks wrong\n\nNo form was used.\n")
        self.assertEqual(m.blocking_issues(), ["0010.md"])
        p.write("issues/open/0010.md", "# lake is slow\n\nNo form was used.\n")
        self.assertEqual(m.blocking_issues(), [])

    def test_paper_kept_in_one_file_needs_its_sanity_file(self):
        p = self.project(Project({"Papers/Q.lean": "theorem Q.one : (1 : Nat) = 1 := rfl\n"}, []))
        shutil.rmtree(p.path("sources/p"))
        with_claims(p, ["Q.one"], paper="q")
        freeze(p, ["Q.one"], paper="q")
        finished(p, "q", ["Q.one"])
        self.only(p, "Papers/Q/Sanity.lean, the tests of the definitions, is missing or has no test in it")
        p.write("Papers/Q/Sanity.lean", "import Papers.Q\n")
        self.only(p, "Papers/Q/Sanity.lean, the tests of the definitions, is missing or has no test in it")
        p.write("Papers/Q/Sanity.lean", "import Papers.Q\nexample : (1 : Nat) = 1 := Q.one\n")
        self.fine(p)

    def test_claims_outside_papers_have_no_sanity_file(self):
        p = finished(self.world())
        p.edit("Library/Basic.lean", "theorem twice_eq", "theorem moved : (1 : Nat) = 1 := rfl\n\ntheorem twice_eq")
        with_claims(p, CLAIMS + ["moved"])
        p.write("sources/p/RESULTS.md", results_table(CLAIMS + ["moved"]))
        freeze(p, ["moved"])
        self.only(p, "paper p: the claim moved is declared in Library.Basic, not under Papers/")

    def test_warning_switched_off_in_the_lakefile(self):
        p = finished(self.world())
        p.path("lakefile.toml").write_text(LAKEFILE.replace("autoImplicit = false", "autoImplicit = false\nweak.warn.sorry = false"))
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertIn("SHORTCUT     lakefile.toml:6   (hides the warning for `sorry`)", out)
        self.assertNothingProved(out)



def not_finished(test, p, *parts):
    """`--status` says the work is not finished, exits 1, and its output has every one of `parts`."""
    code, out = p.gate("--status")
    test.assertEqual(code, 1, out)
    test.assertNotIn("Finished", out)
    test.assertTrue(out.startswith("Not finished yet:"), out)
    for part in parts:
        test.assertIn(part, out)
    return out

def section(md, paper):
    """The part of PROGRESS.md about one paper."""
    return md.split(f"## Paper {paper}\n", 1)[1].split("\n## ", 1)[0]


class EveryClaim(GateTest):
    """`--status` is not satisfied while any claim of claims.txt is other than PROVED or DEFINED, whether or
    not a row of RESULTS.md names it; and every claim must be named by a row."""

    def extra(self):
        """The finished paper plus one more proved theorem, `P.extra`, listed as a claim that no row names."""
        p = finished(self.world())
        p.edit("Papers/P/Statements.lean", "end P", "theorem extra : (1 : Nat) = 1 := rfl\nend P")
        with_claims(p, CLAIMS + ["P.extra"])
        return p

    def test_unfrozen_claim_that_no_row_names(self):
        p = self.extra()
        self.assertEqual(p.check()[1]["P.extra"], "UNFROZEN")
        not_finished(self, p, "P.extra (UNFROZEN)")

    def test_changed_claim_that_no_row_names(self):
        p = self.extra()
        freeze(p, ["P.extra"])
        p.edit("Papers/P/Statements.lean", "theorem extra : (1 : Nat) = 1 := rfl", "theorem extra : (1 : Nat) = 0 + 1 := rfl")
        self.assertEqual(p.check()[1]["P.extra"], "CHANGED")
        not_finished(self, p, "P.extra (CHANGED)")

    def test_missing_claim_that_no_row_names(self):
        p = finished(self.world())
        with_claims(p, CLAIMS + ["P.plian"])                               # a misspelt name
        self.assertEqual(p.check()[1]["P.plian"], "MISSING")
        not_finished(self, p, "P.plian (MISSING)")

    def test_unreviewed_claim_that_no_row_names(self):
        p = self.extra()
        freeze(p, ["P.extra"])
        p.review(["P.extra"], verdict="Differs")
        self.assertEqual(p.check()[1]["P.extra"], "UNREVIEWED")
        not_finished(self, p, "P.extra")

    def test_nonstandard_claim_that_no_row_names(self):
        """A constant that `initialize` fills in is no problem of the project, and as a claim it is NONSTANDARD."""
        p = finished(self.world())
        p.write("Papers/P/Init.lean", "initialize P.five : Nat ← pure 5\n")
        with_claims(p, CLAIMS + ["P.five"])
        freeze(p, ["P.five"])
        code, st, out = p.check()
        self.assertEqual((st["P.five"], problems(out)), ("NONSTANDARD", []), out)
        not_finished(self, p, "P.five (NONSTANDARD)")

    def test_open_claim_that_no_row_names(self):
        p = self.extra()
        p.edit("Papers/P/Statements.lean", "theorem extra : (1 : Nat) = 1 := rfl", "theorem extra : (1 : Nat) = 1 := by sorry")
        not_finished(self, p, "P.extra (OPEN)")

    def test_proved_claim_that_no_row_names(self):
        """Every claim is PROVED, and one of them is named by no row: it must be accounted for."""
        p = self.extra()
        freeze(p, ["P.extra"])
        code, st, out = p.check()
        self.assertEqual((code, set(st.values()), len(st)), (0, {"PROVED"}, 9), out)
        out = not_finished(self, p, "P.extra", "no row of RESULTS.md names", "Every claim must be accounted for by a row")
        self.assertEqual(len(reasons(out)), 1, out)
        code, _ = p.run(sys.executable, "tools/progress.py")
        md = p.read("PROGRESS.md")
        self.assertRegex(md, r"named by no row of RESULTS\.md.*`P\.extra`")
        self.assertIn("no row of RESULTS.md names", md.split("## What is left")[1])
        p.write("sources/p/RESULTS.md", results_table(CLAIMS + ["P.extra"]))
        out = not_finished(self, p, "MAIN-STATEMENTS.md is not the page the gate writes")   # (the page names every result)
        self.assertEqual(len(reasons(out)), 1, out)
        p.gate("--page")
        code, out = p.gate("--status")
        self.assertEqual((code, reasons(out)), (0, []), out)
        self.assertTrue(out.startswith("Finished"), out)

    def test_claim_named_only_by_a_row_that_is_left_out(self):
        """A row marked `no claim` or `cited background` is left out of the count and accounts for no claim: a
        claim that only such a row names must be PROVED or DEFINED like any other, and is still a claim that
        no row names."""
        p = self.extra()
        for notes in ("no claim: only an aside", "cited background: [1]"):
            p.write("sources/p/RESULTS.md", results_table(CLAIMS, f"| Remark 9 | main.tex:9 | `P.extra` | | {notes} |\n"))
            not_finished(self, p, "P.extra (UNFROZEN)", "1 claim(s) of claims.txt that no row of RESULTS.md names: P.extra", "accounts for no claim")
        freeze(p, ["P.extra"])
        out = not_finished(self, p, "1 claim(s) of claims.txt that no row of RESULTS.md names: P.extra")
        self.assertNotIn("UNFROZEN", out)
        p.write("sources/p/RESULTS.md", results_table(CLAIMS, "| Remark 9 | main.tex:9 | `P.extra` | proved | an aside, stated all the same |\n"))
        p.gate("--page")
        code, out = p.gate("--status")
        self.assertEqual((code, reasons(out)), (0, []), out)


BARE_RESULTS = "Result | Where | Lean name | Status | Notes\n---|---|---|---|---\n"

class Tables(GateTest):
    """The gate reads one strict form of Markdown table and reports whatever else could be a table, hide one
    or disguise one. A line with a `|` that is in no table is reported, not ignored."""

    def test_results_table_without_outer_pipes(self):
        """A table whose lines do not begin and end with `|` is reported: its cells cannot be counted with
        certainty (is `a | b |` two cells or three?), and nothing in it is passed over."""
        p = finished(self.world())
        rows = "".join(f"Lemma {i} | main.tex:{i} | `{c}` | proved | as in the paper\n" for i, c in enumerate(CLAIMS, 1))
        p.write("sources/p/RESULTS.md", "# Results\n\n" + BARE_RESULTS + rows)
        out = not_finished(self, p, "sources/p/RESULTS.md, line 3", "begin and end")
        self.assertEqual(len(reasons(out)), 1, out)
        p.write("sources/p/RESULTS.md", "# Results\n\n" + results_table(CLAIMS) + "Theorem 9 | main.tex:9 | | not started | hard\n")
        not_finished(self, p, "sources/p/RESULTS.md, line 13", "begin and end")
        p.write("sources/p/RESULTS.md", "# Results\n\n" + results_table(CLAIMS) + "| Theorem 9 | main.tex:9 | | not started | hard |\n")
        not_finished(self, p, "paper p: 8 of 9 results proved", "Theorem 9 (no Lean name)")

    def test_second_results_table_without_outer_pipes(self):
        """A proper table, then one without outer pipes that lists an unproved result."""
        p = finished(self.world())
        p.write("sources/p/RESULTS.md", results_table(CLAIMS) + "\n## Unnumbered assertions\n\n" + BARE_RESULTS
                + "after Theorem 1 | main.tex:40 | | not started | to do\n")
        out = not_finished(self, p, "sources/p/RESULTS.md, line 14", "begin and end")
        code, _ = p.run(sys.executable, "tools/progress.py")
        self.assertIn("The results cannot be counted: sources/p/RESULTS.md, line 14", p.read("PROGRESS.md"))

    def test_results_table_with_colons_and_spaces_in_the_rule(self):
        p = finished(self.world())
        p.write("sources/p/RESULTS.md", "| Result | Where | **Lean name** | Status | _Notes_ |\n| :-- | :-: | --- | - | --: |\n"
                + "".join(f"| Lemma {i} | main.tex:{i} | `{c}` | proved | – |  \n" for i, c in enumerate(CLAIMS, 1)))
        p.gate("--page")
        code, out = p.gate("--status")
        self.assertEqual((code, reasons(out)), (0, []), out)

    def test_review_row_without_outer_pipes_withdraws_the_review(self):
        """A later `Differs` table written without outer pipes is not passed over: the file cannot be relied on."""
        p = self.world()
        fp = p.fingerprints()["P.plain"]
        with open(p.path("sources/p/REVIEW.md"), "a") as f:
            f.write(f"\nA later round:\n\nLean name | Verdict | Fingerprint\n---|---|---\n`P.plain` | Differs | `{fp}`\n")
        code, st, out = p.check()
        self.assertEqual((code, st), (1, {c: "UNREVIEWED" for c in CLAIMS}), out)
        self.assertIn("REVIEW.md, line 14", note(out, "P.plain"))
        self.assertIn("begin and end", note(out, "P.plain"))

    def test_review_table_without_outer_pipes_freezes_nothing(self):
        p = self.unfrozen()
        fps = p.fingerprints()
        p.write("sources/p/REVIEW.md", "Lean name | Verdict | Fingerprint | Notes\n--- | --- | --- | ---\n"
                + "".join(f"`{c}` | Faithful | `{fps[c]}` | as in the paper\n" for c in CLAIMS))
        code, out = p.gate("p", "--freeze-all")
        self.assertEqual(code, 1, out)
        self.assertIn("begin and end", out)
        self.assertFalse(p.path("sources/p/claims.lock.json").exists())

    def test_review_table_directly_under_another_table(self):
        """A second table with no blank line before it. Its rule is reported; its `Differs`
        row is not taken for a row of the table above and lost."""
        for head in ("| Reviewer | Date | Notes |\n|---|---|---|\n| second agent | today | round 2 |\n"
                     "| Lean name | Verdict | Fingerprint |\n|---|---|---|\n| `P.plain` | Differs | `{fp}` |\n",
                     "| Verdict | Lean name | Fingerprint | Notes |\n|---|---|---|---|\n| Differs | `P.plain` | `{fp}` | |\n"):
            p = self.world()
            fp = p.fingerprints()["P.plain"]
            text = p.read("sources/p/REVIEW.md")
            p.write("sources/p/REVIEW.md", text + ("\n" if head.startswith("| Reviewer") else "") + head.format(fp=fp))
            code, st, out = p.check()
            self.assertEqual((code, st), (1, {c: "UNREVIEWED" for c in CLAIMS}), (head, out))
            # The first thing wrong is named: the second rule, or, where the second header came to stand as a
            # row of the first table, that row's name cell.
            self.assertIn("a second line of dashes inside a table" if head.startswith("| Reviewer") else "is not one Lean name", out)

    def test_review_table_in_a_code_block_or_a_comment_is_not_a_review(self):
        """A table quoted in a fenced block, or commented out, reviews nothing: freezing is refused."""
        for before, after in (("```markdown\n", "```\n"), ("<!--\n", "-->\n")):
            p = self.unfrozen()
            fps = p.fingerprints()
            p.write("sources/p/REVIEW.md", "# Review\n\n" + before + "| Lean name | Verdict | Fingerprint |\n|---|---|---|\n"
                    + "".join(f"| `{c}` | Faithful | `{fps[c]}` |\n" for c in CLAIMS) + after)
            code, out = p.gate("p", "--freeze", "P.plain")
            self.assertEqual(code, 1, (before, out))
            self.assertRegex(out, r"REFUSED\s+P\.plain")
            self.assertIn("no row for it", out)

    def test_code_fence_that_is_never_closed_hides_nothing(self):
        """A `Differs` row after a fence that is never closed is not taken for code and passed over."""
        p = self.world()
        fp = p.fingerprints()["P.plain"]
        with open(p.path("sources/p/REVIEW.md"), "a") as f:
            f.write(f"\n```lean\ntheorem plain\n| `P.plain` | Differs | `{fp}` |\n")
        code, st, out = p.check()
        self.assertEqual((code, st), (1, {c: "UNREVIEWED" for c in CLAIMS}), out)
        self.assertIn("never closed", out)

    def test_bar_between_backticks_in_a_cell(self):
        """Inside a table every `|` divides cells, between backticks too (that is how the programs that show
        Markdown read it): such a row has too many cells and is reported. Written `\\|`, the bar is text."""
        p = finished(self.world())
        text = p.read("sources/p/RESULTS.md")
        first = next(l for l in text.splitlines() if "`P.plain`" in l)
        cells_ = first.split("|")
        cells_[1] = " Lemma 1 (`|x| ≤ 1`) "
        p.write("sources/p/RESULTS.md", text.replace(first, "|".join(cells_)))
        out = not_finished(self, p, "sources/p/RESULTS.md, line 10", "number of cells")
        self.assertEqual(len(reasons(out)), 1, out)
        cells_[1] = " Lemma 1 (`\\|x\\| ≤ 1`) "
        p.path("sources/p/RESULTS.md").write_text(text.replace(first, "|".join(cells_)) + "\nA remark with `a | b` in it.\n")
        p.gate("--page")
        code, out = p.gate("--status")
        self.assertEqual((code, reasons(out)), (0, []), out)

    def test_results_row_outside_any_table(self):
        """A row that a blank line or a paragraph cuts off from its table, with and without outer pipes."""
        for row in ("| Theorem 9 | main.tex:9 | | not started | |\n", "Theorem 9 | main.tex:9 | | not started | hard\n"):
            p = finished(self.world())
            p.write("sources/p/RESULTS.md", results_table(CLAIMS) + "\nAdded later:\n" + row)
            out = not_finished(self, p, "sources/p/RESULTS.md, line 13")
            self.assertEqual(len(reasons(out)), 1, out)
            self.assertIn("in no table", out)
            code, _ = p.run(sys.executable, "tools/progress.py")
            self.assertIn("The results cannot be counted: sources/p/RESULTS.md, line 13", p.read("PROGRESS.md"))

    def test_results_table_without_the_rule_under_its_header(self):
        p = finished(self.world())
        p.write("sources/p/RESULTS.md", results_table(CLAIMS).replace("|---|---|---|---|---|\n", ""))
        out = not_finished(self, p, "sources/p/RESULTS.md, line 1")
        self.assertEqual(len(reasons(out)), 1, out)

    def test_review_row_outside_any_table(self):
        """A `Differs` row that a paragraph cuts off from the table: the gate cannot tell what it withdraws, so
        nothing counts as reviewed until the file is put right."""
        for row in ("| `P.plain` | Differs | `{fp}` | |\n", "`P.plain` | Differs | `{fp}`\n"):
            p = self.world()
            fp = p.fingerprints()["P.plain"]
            with open(p.path("sources/p/REVIEW.md"), "a") as f:
                f.write("\nSecond round, by another reviewer:\n" + row.format(fp=fp))
            code, st, out = p.check()
            self.assertEqual((code, st), (1, {c: "UNREVIEWED" for c in CLAIMS}), (row, out))
            self.assertIn("REVIEW.md, line 13", note(out, "P.d_claim"))
            self.assertIn("in no table", note(out, "P.d_claim"))
            code, out = p.gate("p", "--refreeze", "P.plain")
            self.assertEqual(code, 0, out)                             # frozen already and unchanged: nothing to refuse
            finished(p)
            not_finished(self, p, "sources/p/REVIEW.md, line 13")

    def test_freezing_is_refused_while_the_review_file_cannot_be_read(self):
        p = self.unfrozen()
        p.review()
        with open(p.path("sources/p/REVIEW.md"), "a") as f:
            f.write("\nNot sure about this one:\n| `P.plain` | Differs | | |\n")
        code, out = p.gate("p", "--freeze", "P.d_claim")
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"(?m)^REFUSED +P\.d_claim .*REVIEW\.md, line 13")
        self.assertFalse(p.path("sources/p/claims.lock.json").exists())

    def test_review_table_with_a_misnamed_column(self):
        """A table with some of the three columns is meant as a review table; one with none of them is free."""
        p = self.world()
        fp = p.fingerprints()["P.plain"]
        kept = p.read("sources/p/REVIEW.md")
        p.path("sources/p/REVIEW.md").write_text(kept + f"\nRound 2:\n\n| Name | Verdict | Fingerprint |\n|---|---|---|\n| `P.plain` | Differs | `{fp}` |\n")
        code, st, out = p.check()
        self.assertEqual((code, st), (1, {c: "UNREVIEWED" for c in CLAIMS}), out)
        self.assertIn("REVIEW.md, line 14", note(out, "P.plain"))
        self.assertIn("`Lean name`, `Verdict` and `Fingerprint`", note(out, "P.plain"))
        p.path("sources/p/REVIEW.md").write_text(kept + "\nWho reviewed what:\n\n| Reviewer | Date |\n|---|---|\n| second agent | today |\n")
        code, st, out = p.check()
        self.assertEqual((code, st), (0, {c: "PROVED" for c in CLAIMS}), out)

    def test_review_row_with_too_few_cells(self):
        p = self.world()
        with open(p.path("sources/p/REVIEW.md"), "a") as f:
            f.write("| `P.plain` | Differs |\n")
        code, st, out = p.check()
        self.assertEqual((code, st), (1, {c: "UNREVIEWED" for c in CLAIMS}), out)
        self.assertIn("REVIEW.md, line 11", note(out, "P.plain"))
        self.assertIn("number of cells", note(out, "P.plain"))

    def test_bars_in_code_and_escaped_bars_are_not_rows(self):
        """Lean text in a fenced block or in backticks, and an escaped bar, are not table rows."""
        p = finished(self.world())
        prose = ("\nThe reviewer asked for this text:\n\n```lean\ndef code : Col → Nat\n  | .red => 0\n  | .green _ => 1\n```\n\n"
                 "~~~\na | b\n~~~\n\nHere `{x | 0 < x}` is the set of positive numbers, `a || b` is a disjunction, and \\|x\\| an absolute value.\n")
        for rel in ("sources/p/REVIEW.md", "sources/p/RESULTS.md"):
            with open(p.path(rel), "a") as f:
                f.write(prose)
        code, st, out = p.check()
        self.assertEqual((code, st), (0, {c: "PROVED" for c in CLAIMS}), out)
        code, out = p.gate("--status")
        self.assertEqual((code, reasons(out)), (0, []), out)

    def test_table_reading(self):
        """The reader itself (no Lean needed): what is a table, what is a row, what is left over."""
        m = self.project(Project({}, [])).module()
        text = ("intro\n\n| A | B |\n|---|---|\n| 1 | 2 |\n| 3 \\| 4 | `5` |\n\nafter\n\n| A | B |\n| :-- | --: |\n| 6 | 7 |  \n\n"
                "| lonely | row |\n\n```\n| in | code |\n```\n\nplain `x | y` text \\| here\nstray | bar\n| A | B |\n| no | rule |\n---\n")
        tables, stray = m.tables(text)
        self.assertEqual([(t.line, t.head, [(i, c) for i, c in t.rows]) for t in tables],
                         [(3, ["A", "B"], [(5, ["1", "2"]), (6, ["3 | 4", "`5`"])]), (10, ["A", "B"], [(12, ["6", "7"])])])
        self.assertEqual([i for i, _ in stray], [14, 21, 22, 23])
        self.assertEqual((m.cells("| a | |"), m.cells("| a \\| b |"), m.cells("a | b |"), m.cells("| a | b")), (["a", ""], ["a | b"], None, None))
        self.assertEqual(m.tables(text.replace("\n", "\r\n")), (tables, stray))                 # Windows line ends
        self.assertEqual(m.tables("\ufeff" + text[7:]), m.tables(text[7:]))                      # a byte-order mark before a table
        self.assertEqual(m.tables(text[7:])[0][0].line, 1)
        def wrong(text):
            found, problems = m.tables(text)
            return [(i, what) for i, what in problems]
        table = "| A | B |\n|---|---|\n| 1 | 2 |\n"
        self.assertEqual(wrong("text\n\n" + table + "\ntext\n"), [])
        self.assertEqual(wrong("# Heading\n\n" + table), [])
        # Inside a table every bar divides, between backticks too: the row has too many cells.
        for row in ("| `a | b` | 2 |\n", "| 1 | 2 | 3 |\n", "| 1 |\n", "| 1 | 2 | |\n"):
            self.assertEqual(wrong(table + row), [(4, m.CELL_COUNT)], row)
        # The header and the line of dashes must agree.
        self.assertEqual(wrong("| A | B | C |\n|---|\n| 1 | 2 | 3 |\n"), [(2, m.HEAD_COUNT)])
        self.assertEqual(wrong("| A | B |\n|---|x|\n| 1 | 2 |\n")[0][1], m.NO_TABLE)
        self.assertEqual(wrong("| A | B |\n|| --- | --- |\n| 1 | 2 |\n")[0][1], m.NO_TABLE)        # an empty cell in the line of dashes
        self.assertEqual([i for i, _ in wrong("|| A | B |\n||---|---|\n|| 1 | 2 |\n")], [1, 2, 3])
        self.assertEqual(wrong("|| A | B |\n|---|---|---|\n| | 1 | 2 |\n"), [])                    # a first column without a name is a column
        # Only spaces and tabs may follow the last bar, and stand around the dashes: other white space is text.
        for odd in ("\u00a0", "\u2003", "\x0b", "\x0c", "\u200b"):
            self.assertEqual(wrong("| A | B |" + odd + "\n|---|---|\n| 1 | 2 |\n"), [(1, m.OUTER_BARS)], ascii(odd))
            self.assertEqual(wrong(table + "| 1 | 2 |" + odd + "\n"), [(4, m.OUTER_BARS)], ascii(odd))
            self.assertEqual([what for _, what in wrong("| A | B |\n|---|---|" + odd + "\n| 1 | 2 |\n")], [m.NO_TABLE] * 3, ascii(odd))
            self.assertEqual([what for _, what in wrong("| A | B |\n|---|-" + odd + "-|\n| 1 | 2 |\n")], [m.NO_TABLE] * 3, ascii(odd))
            self.assertTrue(wrong("| A | B |\n|---|" + odd + "---|\n| 1 | 2 |\n"), ascii(odd))
        self.assertEqual(wrong("| A | B | \t\n|---|---|\t \n| 1 | 2 |  \n"), [])
        # Outer bars, and the start of the line.
        self.assertEqual(wrong("A | B\n---|---\n1 | 2\n"), [(1, m.OUTER_BARS), (2, m.OUTER_BARS), (3, m.OUTER_BARS)])
        self.assertEqual(wrong(table + "1 | 2 |\n"), [(4, m.OUTER_BARS)])
        self.assertEqual(wrong(table + "| 1 | 2\n"), [(4, m.OUTER_BARS)])
        self.assertEqual(wrong(table + "| 1 | 2 \\|\n"), [(4, m.OUTER_BARS)])
        self.assertEqual(wrong(table + "\\` | 1 | `2`\n"), [(4, m.OUTER_BARS)])                  # `\\`` opens no code span
        self.assertEqual(wrong(table + "see `x | 1 | `y\n"), [(4, m.AFTER_TABLE)])               # backticks hide its bars: not a row
        for lead in ("  ", "    ", "\t", "- ", "> ", "1. "):
            marks = wrong(lead + "| A | B |\n" + " " * len(lead) + "|---|---|\n" + " " * len(lead) + "| 1 | 2 |\n")
            self.assertEqual([i for i, _ in marks], [1, 2, 3], lead)
            self.assertEqual({what for _, what in marks}, {m.INDENTED}, lead)
        # An empty line before and after.
        self.assertEqual(wrong("text\n" + table), [(2, m.BEFORE_TABLE)])
        self.assertEqual(wrong("# Heading\n" + table), [(2, m.BEFORE_TABLE)])
        self.assertEqual(wrong(table + "text\n"), [(4, m.AFTER_TABLE)])
        self.assertEqual(wrong(table + "```\ncode\n```\n"), [(4, m.AFTER_TABLE)])
        self.assertEqual(wrong("```\ncode\n```\n" + table), [(4, m.BEFORE_TABLE)])
        # Two backslashes before a bar.
        self.assertEqual(wrong(table + "| 1 \\\\| 2 |\n"), [(4, m.TWO_BACKSLASHES)])
        self.assertEqual(wrong(table + "| 1 \\\\ | 2 |\n"), [])
        self.assertEqual(wrong("text\n\na \\\\| b\n"), [(3, m.NO_TABLE)])                             # outside a table too
        self.assertEqual(wrong("text\n\na \\| b and \\\\ c\n"), [])
        # Two tables with no empty line between them: the second rule is reported, not read as a row.
        found, marks = m.tables("| R | D |\n|---|---|\n| a | b |\n| Lean name | Verdict |\n|---|---|\n| x | Differs |\n")
        self.assertEqual(([t.line for t in found], marks), ([1], [(5, m.SECOND_RULE)]))
        # Fenced blocks and HTML comments are not read; whatever makes them doubtful is reported.
        self.assertEqual(m.tables("```markdown\n| A | B |\n|---|---|\n| 1 | 2 |\n```\n~~~~\n| x | y |\n~~~\n```\n~~~~~\n"), ([], []))
        self.assertEqual(m.tables("<!--\n| A | B |\n|---|---|\n```\n| 1 | 2 |\n-->\n<!-- a | b -->\n<!---->\n"), ([], []))
        self.assertEqual(m.tables("```\n    ```\n| a | b |\n```\n"), ([], []))                  # four spaces in: a line of the code
        for line in ("<!-->", "<!--->", "<!--> -->"):                                           # a whole comment for some programs only
            self.assertEqual(wrong(line + "\n\n" + table + "\n<!-- end -->\n"), [(1, m.COMMENT_FORM)], line)
        self.assertEqual(wrong("text\n```lean\ntheorem t\n| a | b |\n"), [(2, m.UNCLOSED_FENCE), (4, m.NO_TABLE)])
        self.assertEqual(wrong("a\n<!-- note\n| a | b |\n"), [(2, m.UNCLOSED_COMMENT), (3, m.NO_TABLE)])
        for line in ("- ```lean", "  ```", "    ```", "\t```", "> ```", "1. ~~~", "```note```", "``` a `b`"):
            self.assertEqual(wrong("text\n\n" + line + "\ncode\n"), [(3, m.FENCE_FORM)], line)
        self.assertEqual(wrong("```\ncode\n  ```\n"), [(3, m.FENCE_FORM)])                       # a closing fence after spaces
        for line in ("Note: `<!--` starts a comment.", "| 1 | 2 <!-- |", "text <!-- hidden -->", " <!-- x -->", "Note <!-->"):
            self.assertIn((3, m.COMMENT_FORM), wrong("text\n\n" + line + "\n\n"), line)
        self.assertEqual(wrong("<!-- a --> | b |\n"), [(1, m.COMMENT_FORM)])
        self.assertEqual(wrong("<!--\na\n--> text\n"), [(3, m.COMMENT_FORM)])
        for line in ("<div>", "</div>", "<details>", "<pre>", "<script>", "<br/>", "<b>bold</b> text", "- <div>", "<!DOCTYPE html>", "<?php"):
            self.assertEqual(wrong("text\n\n" + line + "\n\n"), [(3, m.RAW_HTML)], line)
        for line in ("<https://arxiv.org/abs/0000.00000> is the paper", "a < b and c > d", "< 1", "x --> y", "<x@example.org>"):
            self.assertEqual(wrong("text\n\n" + line + "\n\n"), [], line)
        self.assertEqual(wrong("---\ntitle: x\n---\n\n" + table), [(1, m.FRONT_MATTER)])

    def test_column_names_and_cells(self):
        """How a header cell names a column and what a cell says (no Lean needed)."""
        m = self.project(Project({}, [])).module()
        for cell in ("Lean name", "**Lean name**", "__Lean name__", "`Lean  name`", "LEAN NAME", "Lean\u00a0name", "_Lean name:_"):
            self.assertEqual(m.column(cell), "lean name", cell)
        # The cells the gate reads have one exact form each.
        for cell, name in (("`P.a`", "P.a"), ("``P.a``", "P.a"), ("` P.a `", "P.a"), ("`P.plain_`", "P.plain_"), ("`_root_.P.a'`", "_root_.P.a'"),
                           ("`P.«odd name»`", "P.«odd name»"), (" `P.a`\t", "P.a")):
            self.assertEqual(m.name_in(cell), name, cell)
        for cell in ("P.a", "P.plain_", "P._plain_", "_P.plain_", "**`P.a`**", "*`P.a`*", "`P.a`, `P.b`", "`P.a` (again)", "`P.a` `P.b`", "``P.a`", "`P.a``", "",
                     "` `", "`P.a b`", "P.lemma\\_2\\_3", "~~`P.a`~~", "`P.a`\u200b", "`P.a\u200b`", "`P.a`\u00a0", "`P.a<br>`", "`P.«a  b»`", "`P.« a»`", "`P.«»`", "P.«:x:»"):
            self.assertEqual(m.name_in(cell), None, ascii(cell))
        for name, ok in (("P.plain_", True), ("_root_.P.a'", True), ("P.«odd name»", True), ("P.«odd-name»", True), ("P.«*a*»", True), ("P.«»", False),
                         ("P.«a\u200bb»", False), ("P.«a\tb»", False), ("P.«a", False), ("a-b", False), ("Nat.succ!", True), ("αβ.ℝ₁", True), ("", False),
                         ("P.plain\u200b", False), ("P.pl ain", False), ("P.plain\u00a0", False), ("P.a,P.b", False), ("P.a\x00", False), ("(P.a)", False),
                         ("P.«a  b»", False), ("P.«a b »", False), ("P.« a»", False), ("P.«a\u00a0b»", False),
                         ("?", False), ("_", False), ("...", False), ("'", False), ("!?", False), ("x?", True), ("_x", True), ("«?»", True),
                         # Characters Lean takes in a name that Python does not call letters, and some it does not take.
                         ("P.\u2118", True), ("\u2118", True), ("P.a\u2099", True), ("P.x\u2080", True), ("P.\u1fff", False),
                         ("P.a\u2192b", False), ("P.a\u00d7b", False)):
            self.assertEqual(m.is_name(name), ok, ascii(name))
        for cell in ("Faithful", "faithful", "FAITHFUL.", "**Faithful**", "__Faithful.__", "*Faithful*", "_Faithful_", "`Faithful`", "**Faithful**.", " Faithful \t"):
            self.assertEqual(m.verdict_in(cell), "faithful", cell)
        for cell in ("Faithful to a documented correction", "**Faithful  to a\tdocumented correction.**", "`faithful to a documented correction`"):
            self.assertEqual(m.verdict_in(cell), "faithful to a documented correction", cell)
        for cell in ("Faithful*", "*Faithful", "**Faithful*", "*Faithful**", "*_Faithful_*", "Faithful_", "`Faithful", "Faithful`", "\\`Faithful\\`", "Faithful..", "Faithful...",
                     "**Faithful.**.", "Faithful?", "~~Faithful~~", "Faithful (mostly)", "Faithful, but see notes", "Not faithful", "Faith&#102;ul", "<s>Faithful</s>",
                     "[Faithful](x)", "Faithful\u200b", "Faithful\u00a0", "*Faithful\u00a0*", "**Faithful\u00a0**", "_Faithful\u2003_", "*\u00a0Faithful*", "*Faithful\x0c*",
                     "* Faithful *", "Faithful to a documented\u00a0correction", "Faithful to a documented correction*", "Faithful to an undocumented correction", "Differs", ""):
            self.assertNotIn(m.verdict_in(cell), m.FAITHFUL, ascii(cell))
        fp = "0123456789abcdef" * 4
        for cell in (fp, "`" + fp + "`", "``" + fp.upper() + "``", "  " + fp + "\t"):
            self.assertEqual(m.print_in(cell), fp, cell)
        for cell in (fp + "*", "*" + fp + "*", "**" + fp + "**", "`" + fp, fp + "`", "~~" + fp + "~~", fp[:-1], fp + "0", fp + "\u200b", "` " + fp + "`", fp[:32] + " " + fp[32:], ""):
            self.assertNotEqual(m.print_in(cell), fp, ascii(cell))
        # The Lean names of a results row: names between backticks, and separators, only.
        for cell, names in (("`P.a`", ["P.a"]), ("`P.a`, `P.b`", ["P.a", "P.b"]), ("``P.a``; ``P.b``", ["P.a", "P.b"]), ("`P.a`<br>`P.b` `P.c_d`", ["P.a", "P.b", "P.c_d"]),
                            ("`P.a`<BR/>`P.b`<br />`P.c`,", ["P.a", "P.b", "P.c"]), ("", []), ("–", []), ("---", []), (" `P.a` ", ["P.a"]),
                            ("P.a", None), ("TODO", None), ("**`P.a`**", None), ("**P.a**", None), ("P.a, P.b_c", None), ("P._plain_", None), ("_P.a_, _P.b_", None), ("P.«*a*»", None),
                            ("`P.a` (part i only; part ii open)", None), ("~~`P.a`~~", None), ("``P.a`", None), ("`P.a`, **P.b**", None), ("P.d\\_claim", None),
                            ("`P.a` and `P.b`", None), ("n/a", None), ("`P.a`\u200b", None), ("`P.a`, see notes", None), ("`P.a` `", None), ("`P.a`,` `", None),
                            ("`P.a<br>`", None), ("`<br>P.a`", None), ("`P.a`<br\u00a0/>`P.b`", None), ("`P.a` – `P.b`", None), ("`P.a`—`P.b`", None), ("`P.a`-`P.b`", None),
                            ("`P.a` ---", None), ("`-`", None), ("`P.a`P.b", None), ("P.a`P.b`", None), ("`P.a``P.b`", None), ("`P.a`\u00a0`P.b`", None), ("- `P.a`", None),
                            ("- -", None), ("`?`", None), ("`_`", None), ("`P.a`, `.`", None)):
            self.assertEqual(m.names_in(cell), names, ascii(cell))

    def test_the_first_line_that_cannot_be_read_is_reported(self):
        """Several things wrong in one file (no Lean needed): the gate names the one nearest the top."""
        p = self.project(Project({}, ["P.a", "P.b"]))
        m = p.module()
        p.write("sources/p/RESULTS.md", RESULTS_HEAD + "| Lemma 1 | main.tex:1 | `P.a` | proved | |\n| Lemma 2 | main.tex:2 |\n"
                "\ncut | off\n\n| Remark | Text |\n|---|---|\n| 1 | free |\n")
        rows, error = m.results(p.path("sources/p"))
        self.assertEqual(rows, [])
        self.assertIn("sources/p/RESULTS.md, line 4: a row whose number of cells is not the number of its table's columns", error)
        p.write("sources/p/RESULTS.md", RESULTS_HEAD + "| Lemma 1 | main.tex:1 | `P.a` | proved | |\n"
                "\n| Remark | Text |\n|---|---|\n| 1 | free |\n\ncut | off\n")
        rows, error = m.results(p.path("sources/p"))
        self.assertEqual(rows, [])
        self.assertIn("sources/p/RESULTS.md, line 5: a table without the columns `Lean name` and `Notes`", error)
        head = "| Lean name | Verdict | Fingerprint |\n|---|---|---|\n"
        p.write("sources/p/REVIEW.md", head + "| `P.a` | Faithful | `00` |\n| `P.b` | Differs |\n\ncut | off\n\n| Name | Verdict |\n|---|---|\n| x | y |\n")
        rows = m.reviews(p.path("sources/p"))
        self.assertEqual((dict(rows), rows.unreadable[0]), ({"P.a": ("faithful", "`00`")}, 4))
        self.assertIn("number of cells", rows.unreadable[1])
        self.assertIn("REVIEW.md, line 4: a row whose number of cells", m.unreviewed("P.a", {"print": {}}, rows))
        p.write("sources/p/REVIEW.md", head + "| `P.a` | Faithful | `00` |\n")
        rows = m.reviews(p.path("sources/p"))
        self.assertEqual((dict(rows), rows.unreadable), ({"P.a": ("faithful", "`00`")}, None))


FP1, FP2 = "1" * 64, "2" * 64
REVIEWED = ("| Lean name | Verdict | Fingerprint | Notes |\n|---|---|---|---|\n"
            f"| `P.plain` | Faithful | `{FP1}` | ok |\n| `P.other` | Faithful | `{FP2}` | ok |\n")
DIFFERS = f"| Lean name | Verdict | Fingerprint |\n|---|---|---|\n| `P.plain` | Differs | `{FP1}` |\n"
LEAN_BLOCK = "\n```lean\nexample : True := trivial\n```\n"

class WhatTheReaderSees(GateTest):
    """Review and results files written so that a program that shows Markdown and a careless reader of the
    file would disagree: a `Differs` row the page shows and the reader might skip, a `Faithful` table the page
    does not show as one. Each was found by an outside audit of an earlier reader. In every case the gate
    either reads the file as the page shows it or refuses to rely on it. (No Lean is needed: these test the
    reading of the files; that an unreadable file stops every row from counting is tested in `Tables`.)"""

    def setUp(self):
        # Every name the files below use is a claim, so that a file is refused for how it is written and not
        # because it has a row for something that is no claim (which has its own test). (A name with two
        # spaces in a row cannot be a claim at all: claims.txt is refused for it, which has its own test too.)
        self.p = self.project(Project({}, ["P.plain", "P.other", "P.pl_ain", "P.plain_", "P.\u00aba b\u00bb"]))
        self.m = self.p.module()

    def review(self, text):
        f = self.p.path("sources/p/REVIEW.md")
        f.write_bytes(text if isinstance(text, bytes) else text.encode())
        return self.m.reviews(self.p.path("sources/p"))

    def results(self, text):
        self.p.path("sources/p/RESULTS.md").write_text(text)
        return self.m.results(self.p.path("sources/p"))

    def test_the_plain_files_are_read(self):
        rows = self.review(REVIEWED + "\nA second round:\n\n" + DIFFERS + LEAN_BLOCK)
        self.assertEqual((rows.unreadable, rows["P.plain"], rows["P.other"]), (None, ("differs", FP1), ("faithful", FP2)))
        rows = self.review(REVIEWED)
        self.assertEqual((rows.unreadable, rows["P.plain"]), (None, ("faithful", FP1)))

    def test_a_differs_table_the_page_shows_is_not_passed_over(self):
        shown = {
            "a fence opened in a list item": REVIEWED + "\n- ```lean\n  example : True := trivial\n  ```\n\n" + DIFFERS + LEAN_BLOCK,
            "a fence after four spaces, which is code and opens nothing": REVIEWED + "\n    ```\n\n" + DIFFERS + LEAN_BLOCK,
            "a fence after a tab": REVIEWED + "\n\t```\n\n" + DIFFERS + LEAN_BLOCK,
            "three backticks that are a code span": REVIEWED + "\n```note```\n\n" + DIFFERS + LEAN_BLOCK,
            "comment marks between backticks": REVIEWED + "\nNote: `<!--` starts a comment.\n\n" + DIFFERS + "\nNote: `-->` ends it.\n",
            "a comment opened in one row and closed in the next": REVIEWED.replace("| ok |\n", "| ok <!-- |\n", 1).replace("| `P.other` | Faithful", "| `P.plain` | Differs").replace(f"`{FP2}` | ok |", f"`{FP1}` | -->"),
            "a table in a list item": REVIEWED + "\n- | Lean name | Verdict | Fingerprint | Notes |\n  |---|---|---|---|\n  | `P.plain` | Differs | `" + FP1 + "` | wrong |\n",
            "bold marks written with underscores": REVIEWED + "\n" + DIFFERS.replace("Lean name", "__Lean name__").replace("Verdict", "__Verdict__").replace("Fingerprint", "__Fingerprint__"),
            "a fence opened inside a comment": REVIEWED + "\n<!--\n```\n-->\n\n" + DIFFERS + LEAN_BLOCK + "<!-- ok -->\n",
            "a comment opened inside a code block": REVIEWED + "\n```\n<!--\n```\n\n" + DIFFERS + "\n<!-- ok -->\n",
            "a row without outer bars whose backticks span its bars": REVIEWED.replace("| Lean name | Verdict | Fingerprint | Notes |\n|---|---|---|---|", "Notes | Lean name | Verdict | Fingerprint\n---|---|---|---")
                                                                              .replace("| `P.plain` | Faithful | `" + FP1 + "` | ok |", "ok | `P.plain` | Faithful | `" + FP1 + "`")
                                                                              .replace("| `P.other` | Faithful | `" + FP2 + "` | ok |", "ok | `P.other` | Faithful | `" + FP2 + "`") + "\\` | `P.plain` | Differs | `" + FP1 + "`\n",
            "a row with a bar too many": ("| Result | Lean name | Verdict | Fingerprint |\n|---|---|---|---|\n" f"| Lemma 1 | `P.plain` | Faithful | `{FP1}` |\n"
                                          f"| Lemma 1 (|x| <= 1) | `P.plain` | Differs | `{FP1}` |\n"),
            "a comment that closes at once": REVIEWED + "\nNote <!-->\n\n" + DIFFERS + "\n<!-- end -->\n",
            "html before a fence": REVIEWED + "\n<div>\n```\n</div>\n\n" + DIFFERS + LEAN_BLOCK,
            "settings at the top of the file": "---\n```\n---\n\n" + REVIEWED + "\n" + DIFFERS + LEAN_BLOCK,
            "a row of text directly under the table": REVIEWED + "P.plain differs\n",
            "a second verdict column": REVIEWED.replace("Notes |", "Verdict |").replace("| ok |\n", "| Differs |\n"),
            "a heading as the column name": REVIEWED + "\n" + DIFFERS.replace("Verdict", "Verdict (round 2)"),
            "three column names with something added": REVIEWED + "\n" + DIFFERS.replace("Lean name", "Lean name (again)").replace("Verdict", "Verdicts").replace("Fingerprint", "Fingerprints"),
            "a table under a paragraph": REVIEWED + "\nRound 2:\n" + DIFFERS,
            "old Mac line ends": (REVIEWED + "\n" + DIFFERS).replace("\n", "\r"),
            "a name written with Markdown's backslashes": REVIEWED.replace("P.plain", "P.pl_ain") + "\n" + DIFFERS.replace("`P.plain`", "P.pl\\_ain").replace("P.plain", "P.pl_ain"),
            "a name written as an HTML entity": REVIEWED + "\n" + DIFFERS.replace("`P.plain`", "P.pl&#97;in"),
            "two names in one row": REVIEWED + "\n" + DIFFERS.replace("`P.plain`", "`P.plain`, `P.other`"),
            "a name with a remark": REVIEWED + "\n" + DIFFERS.replace("`P.plain`", "`P.plain` (again)"),
            "no name": REVIEWED + "\n" + DIFFERS.replace("`P.plain`", ""),
            "a line of nothing but a no-break space under the table": REVIEWED + "\u00a0\nP.plain differs\n",
            "a name that ends in an underscore, later without backticks": REVIEWED.replace("P.plain", "P.plain_") + f"| P.plain_ | Differs | `{FP1}` | |\n",
            "a name shown in italics by its own underscores": REVIEWED + f"| P._plain_ | Differs | `{FP1}` | |\n",
            "a name with a character that does not show": REVIEWED + f"| `P.plain\u200b` | Differs | `{FP1}` | |\n",
            "a name with a no-break space after it": REVIEWED + f"| `P.plain\u00a0` | Differs | `{FP1}` | |\n",
            "a name without backticks": REVIEWED + f"| P.plain | Differs | `{FP1}` | |\n",
            "a name in bold": REVIEWED + f"| **`P.plain`** | Differs | `{FP1}` | |\n",
            "a name between guillemets with two spaces, later with one": REVIEWED.replace("P.plain", "P.«a  b»") + f"| `P.«a b»` | Differs | `{FP1}` | |\n",
        }
        for what, text in shown.items():
            rows = self.review(text)
            last = rows.get("P.plain", rows.get("P.pl_ain", rows.get("P.plain_", rows.get("P.«a  b»", ("",)))))[0]
            self.assertTrue(rows.unreadable or last == "differs", (what, dict(rows)))

    def test_a_verdict_with_something_added_is_not_faithful(self):
        for verdict in ("Faithful*", "*Faithful", "Faithful_", "`Faithful", "Faithful`", "\\`Faithful\\`", "Faithful...", "Faithful..", "Faithful?",
                        "~~Faithful~~", "Faithful (mostly)", "Faithful, but see notes", "Not faithful", "Faith&#102;ul", "<s>Faithful</s>",
                        "Faithful <!-- no -->", "[Faithful](x)", "Faithful\u200b", "Faithful to a documented correction*", "Faithful to an undocumented correction",
                        "*Faithful\u00a0*", "**Faithful\u00a0**", "_Faithful\u00a0_", "*\u00a0Faithful*", "*Faithful\u2003*", "*Faithful\x0c*", "Faithful\u00a0",
                        "*Faithful to a documented correction\u00a0*", "**Faithful.**."):
            rows = self.review(f"| Lean name | Verdict | Fingerprint | Notes |\n|---|---|---|---|\n| `P.plain` | {verdict} | `{FP1}` | *a reservation |\n")
            self.assertTrue(rows.unreadable or rows["P.plain"][0] not in self.m.FAITHFUL, (verdict, dict(rows)))
        for fp in (FP1 + "*", "`" + FP1, FP1 + "`", "~~" + FP1 + "~~", FP1[:-1], FP1 + "\u200b"):
            rows = self.review(f"| Lean name | Verdict | Fingerprint |\n|---|---|---|\n| `P.plain` | Faithful | {fp} |\n")
            self.assertTrue(rows.unreadable or rows["P.plain"][1] != FP1, (fp, dict(rows)))

    def test_a_faithful_table_the_page_does_not_show_is_not_counted(self):
        hidden = {
            "a fence after four spaces inside a code block does not close it": "```markdown\n    ```\n" + REVIEWED + "```\n" + LEAN_BLOCK,
            "a table after four spaces is code": "".join("    " + l + "\n" for l in REVIEWED.splitlines()),
            "a table after a tab is code": "".join("\t" + l + "\n" for l in REVIEWED.splitlines()),
            "a byte-order mark before a fence": b"\xef\xbb\xbf" + ("```markdown\n" + REVIEWED + "```\n" + LEAN_BLOCK).encode(),
            "a line of dashes with too few cells": REVIEWED.replace("|---|---|---|---|", "|---|"),
            "two bars at the start of every line": REVIEWED.replace("\n|", "\n||").replace("| Lean name", "|| Lean name", 1),
            "two bars at both ends of the line of dashes": REVIEWED.replace("|---|---|---|---|", "||---|---|---|---||"),
            "a no-break space after the line of dashes": REVIEWED.replace("|---|---|---|---|", "|---|---|---|---|\u00a0"),
            "a no-break space after the header": REVIEWED.replace("Notes |\n", "Notes |\u00a0\n"),
            "a no-break space among the dashes": REVIEWED.replace("|---|---|---|---|", "|---|-\u00a0-|---|---|"),
            "a comment of five characters, open for some programs": "<!-->\n\n" + REVIEWED,
            "a comment after the line of dashes": REVIEWED.replace("|---|---|---|---|", "|---|---|---|---| <!-- align -->"),
            "a table in a quotation": "".join("> " + l + "\n" for l in REVIEWED.splitlines()),
            "a table in a pre block": "<pre>\n\n" + REVIEWED + "\n</pre>\n",
            "a table in a comment": "<!--\n" + REVIEWED + "-->\n",
            "a table in a code block": "~~~\n" + REVIEWED + "~~~\n",
            "a table in a code block closed by a longer fence": "```\n" + REVIEWED + "`````\n",
        }
        for what, text in hidden.items():
            rows = self.review(text)
            self.assertTrue(rows.unreadable or "P.plain" not in rows, (what, dict(rows), rows.unreadable))

    def test_a_row_is_about_a_claim_under_the_name_the_list_gives_it(self):
        """Lean finds one declaration under several spellings; the gate counts a review row only under the
        spelling claims.txt has, and does not pass over a row under any other name."""
        self.assertEqual(self.review(REVIEWED).unreadable, None)
        for name in ("P.«plain»", "_root_.P.plain", "P.plain?", "p.plain", "P.Plain", "P.plain'", "_private.P.0.P.plain", "P.gone"):
            for verdict in ("Differs", "Faithful"):
                rows = self.review(REVIEWED + f"| `{name}` | {verdict} | `{FP1}` | |\n")
                self.assertEqual(rows.unreadable and rows.unreadable[0], 5, (name, rows.unreadable))
                self.assertIn(f"a row for `{name}`, which claims.txt does not list", rows.unreadable[1])
                self.assertIn("REVIEW.md, line 5: a row for", self.m.unreviewed("P.plain", {"print": {}}, rows))
        # The same letter written in two ways (one character, or a letter and a combining accent) is two names.
        one, two = "P.\u00abcaf\u00e9\u00bb", "P.\u00abcafe\u0301\u00bb"
        self.assertTrue(self.m.is_name(one) and self.m.is_name(two))
        self.p.write("sources/p/claims.txt", one + "\n")
        table = "| Lean name | Verdict | Fingerprint |\n|---|---|---|\n"
        rows = self.review(table + f"| `{one}` | Faithful | `{FP1}` |\n")
        self.assertEqual((rows.unreadable, rows[one]), (None, ("faithful", FP1)))
        rows = self.review(table + f"| `{one}` | Faithful | `{FP1}` |\n| `{two}` | Differs | `{FP1}` |\n")
        self.assertEqual(rows.unreadable and rows.unreadable[0], 4, rows.unreadable)
        # A file with no table needs no list of claims.
        self.p.path("sources/p/claims.txt").unlink()
        self.assertEqual(self.review("# Review\n\nNothing yet.\n").unreadable, None)

    def test_a_cell_that_was_meant_well_gets_advice(self):
        fp = {"print": {"statement": FP1, "depends": []}}
        said = self.m.unreviewed("P.plain", fp, self.review(REVIEWED.replace("| Faithful |", "| Faithful (see notes) |", 1)))
        self.assertIn('says "faithful (see notes)"', said)
        self.assertIn("with nothing added", said)
        said = self.m.unreviewed("P.plain", fp, self.review(REVIEWED.replace("| Faithful |", "| Differs |", 1)))
        self.assertNotIn("with nothing added", said)
        said = self.m.unreviewed("P.plain", fp, self.review(REVIEWED.replace(f"`{FP1}`", f"`{FP1[:12]}…`", 1)))
        self.assertIn("no fingerprint the gate can read", said)
        said = self.m.unreviewed("P.plain", fp, self.review(REVIEWED.replace(f"`{FP1}`", f"`{FP2}`", 1)))
        self.assertNotIn("no fingerprint the gate can read", said)

    def test_a_byte_order_mark_in_the_list_of_claims(self):
        self.p.path("sources/p/claims.txt").write_bytes(b"\xef\xbb\xbfP.plain\r\n# a comment\r\n\r\nP.other\r\n")
        self.assertEqual(self.m.claim_names(self.p.path("sources/p")), ["P.plain", "P.other"])

    def test_honest_ways_of_writing_a_review_row(self):
        for row in (f"| `P.plain` | __Faithful__ | `{FP1}` | ok |", f"| ``P.plain`` | **Faithful.** | {FP1} | |", f"| `P.plain` | faithful | `{FP1.upper()}` | |  ",
                    f"| `P.plain` | Faithful  to a documented correction | `{FP1}` | see `\\|x\\|` |", f"| `P.plain` | **Faithful**. | `{FP1}` | *with* a note_ |"):
            rows = self.review("\ufeff# Review\r\n\r\n| Lean name | Verdict | Fingerprint | Notes |\r\n|---|---|---|---|\r\n" + row + "\r\n")
            self.assertEqual((rows.unreadable, rows["P.plain"][1]), (None, FP1), row)
            self.assertIn(rows["P.plain"][0], self.m.FAITHFUL, row)

    def test_the_messages_say_what_to_change(self):
        rows = self.review(REVIEWED.replace("Notes |", "Prior verdict |"))
        self.assertIn("a column named `Prior verdict`", rows.unreadable[1])
        rows = self.review(REVIEWED + f"| P.plain | Differs | `{FP1}` | |\n")
        self.assertEqual(rows.unreadable[0], 5)
        self.assertIn("between backticks", rows.unreadable[1])
        rows = self.review(REVIEWED + f"| `P.plain` | Faithful | `{FP1}` | ends with \\\\|\n")
        self.assertEqual(rows.unreadable, (5, self.m.TWO_BACKSLASHES))
        rows = self.review("Write a backtick as \\` and a bar as `|`.\n\n" + REVIEWED)
        self.assertEqual(rows.unreadable, None)
        for message in (self.m.NO_TABLE, self.m.CELL_COUNT):
            self.assertIn("\\lvert", message)
        self.assertIn('says "**faithful.**."', self.m.unreviewed("P.plain", {"print": {}}, self.review(REVIEWED.replace("| Faithful |", "| **Faithful.**. |", 1))))

    def test_a_result_the_page_shows_is_not_passed_over(self):
        head = "| Result | Where | Lean name | Status | Notes |\n|---|---|---|---|---|\n"
        two = "| Lemma 1 | main.tex:10 | `P.plain` | proved | |\n| Lemma 2 | main.tex:20 | `P.other` | proved | |\n"
        rows, error = self.results(head + two)
        self.assertEqual(([r["names"] for r in rows], error), ([["P.plain"], ["P.other"]], None))
        rows, error = self.results(head + two + "| Theorem 3 | main.tex:30 | | not started | |\n")
        self.assertEqual(([r["names"] for r in rows], error), ([["P.plain"], ["P.other"], []], None))
        bare = "Result | Where | Lean name | Status | Notes\n---|---|---|---|---\nLemma 1 | main.tex:10 | `P.plain` | proved | ok\nLemma 2 | main.tex:20 | `P.other` | proved | ok\n"
        for what, text in {
            "a comment opened in one row and closed in the next": head + two.replace("| |\n| Lemma 2", "| |\n| Lemma 2").replace("`P.other` | proved | |", "`P.other` | proved | ok <!-- |") + "| Theorem 3 | main.tex:30 | | not started | -->\n",
            "escaped backticks in a row without outer bars": bare + "Theorem 3 (\\`a) | main.tex:30 | | not started | see \\`b\n",
            "backticks that span the bars of a row without outer bars": bare + "Theorem 3 (uses `x) | main.tex:30 | | not started | see `y\n",
            "a row under a table, cut off by nothing": head + two + "Theorem 3, not started\n",
            "a second notes column": head.replace("Status", "Notes") + two,
        }.items():
            rows, error = self.results(text)
            self.assertTrue(error and not rows, (what, rows))
        rows, error = self.results(head + "| Theorem 1 | main.tex:10 | ``P.plain``, ``P.other`` | proved | |\n")
        self.assertEqual(([r["names"] for r in rows], [r["odd"] for r in rows], error), ([["P.plain", "P.other"]], [False], None))
        # A `Lean name` cell with more than names in it: the page shows the rest, so the row is not read as done.
        for cell in ("`P.plain` (part i only; part ii open)", "~~`P.plain`~~", "``P.plain`", "`P.plain`, **P.other**", "`P.plain`\u200b", "`P.plain<br>`",
                     "`P.plain`<br\u00a0/>`P.other`", "P._plain_", "_P.plain_, _P.other_", "P.«*a*»", "`P.plain` – `P.other`", "`P.plain`P.other", "P.plain"):
            rows, error = self.results(head + f"| Theorem 1 | main.tex:10 | {cell} | proved | |\n")
            self.assertEqual(([r["names"] for r in rows], [r["odd"] for r in rows], error), ([[]], [True], None), cell)
        rows, error = self.results(head + "| Theorem 1 | main.tex:10 | `P.plain`, P.part_ii_unproved | partial | |\n")
        self.assertEqual(([r["names"] for r in rows], [r["odd"] for r in rows]), ([[]], [True]))
        rows, error = self.results(head.replace("Where", "Lean name (part 2)") + "| Theorem 1 | `P.unproved` | `P.plain` | proved | |\n")
        self.assertTrue(error and "a second column for Lean names (`Lean name (part 2)`)" in error and not rows, error)
        for odd, text in {"two bars at the start": (head + two).replace("\n|", "\n||").replace("| Result", "|| Result", 1),
                          "a no-break space after the line of dashes": (head + two).replace("|---|---|---|---|---|", "|---|---|---|---|---|\u00a0")}.items():
            rows, error = self.results(text)
            self.assertTrue(error and not rows, (odd, rows))


class Repeats(GateTest):
    """A claim named by more than one row counts for the later rows only if they say `same as`."""

    def one_claim(self, rows):
        p = finished(self.world())
        with_claims(p, ["P.plain"])
        p.write("sources/p/RESULTS.md", RESULTS_HEAD + rows)
        translated(p, ["P.plain"])
        return p

    def test_eight_rows_naming_one_claim(self):
        p = self.one_claim("".join(f"| Lemma {i} | main.tex:{i} | `P.plain` | proved | |\n" for i in range(1, 9)))
        out = not_finished(self, p, "paper p: 1 of 8 results proved", "Lemma 2 (", "same as")
        self.assertEqual(len(reasons(out)), 1, out)
        code, _ = p.run(sys.executable, "tools/progress.py")
        md, page = p.read("PROGRESS.md"), p.read("progress.html")
        self.assertEqual(bars(md), [(1, 8), (1, 8), (1, 8)])
        self.assertEqual(html_bars(page), [(1, 8), (1, 8), (1, 8)])
        self.assertNotIn("100%", section(md, "p"))
        for text in (md, page):
            self.assertIn("7 row(s) of RESULTS.md name a claim that an earlier row already names", text)
            self.assertNotIn("not yet written in Lean", text)             # a repeated row is not called unwritten as well

    def test_a_restated_result_says_same_as(self):
        for notes in ("same as Lemma 1", "Same as `P.plain`", "**same as** Lemma 1: the introduction's wording",
                      "same as Lemma 1. Restated in the introduction", "same as P.plain (Theorem A of the introduction)"):
            p = self.one_claim("| Lemma 1 | main.tex:10 | `P.plain` | proved | |\n"
                               f"| Theorem A | main.tex:2 | `P.plain` | proved | {notes} |\n")
            code, out = p.gate("--status")
            self.assertEqual((code, reasons(out)), (0, []), (notes, out))

    def test_same_as_must_name_the_row_it_restates(self):
        for notes in ("", "restates Lemma 1", "see Lemma 1, same as that", "same as Lemma 10", "same as Lemma", "same as P.plainer",
                      "same as Theorem A", "same as"):
            p = self.one_claim("| Lemma 1 | main.tex:10 | `P.plain` | proved | |\n"
                               f"| Theorem A | main.tex:2 | `P.plain` | proved | {notes} |\n")
            out = not_finished(self, p, "paper p: 1 of 2 results proved", "Theorem A (")
            self.assertIn("same as Lemma 1", out)                         # the message says what to write

    def test_a_row_cannot_restate_two_rows_that_share_a_label(self):
        """Two results with the same label, and a third row that names the claims of both and says `same as`
        that label: it restates two results, which one row cannot do."""
        p = finished(self.world())
        with_claims(p, ["P.plain", "P.d_claim"])
        p.write("sources/p/RESULTS.md", RESULTS_HEAD + "| Remark | main.tex:10 | `P.plain` | proved | |\n"
                "| Remark | main.tex:20 | `P.d_claim` | proved | |\n"
                "| Theorem 3 | main.tex:30 | `P.plain`, `P.d_claim` | proved | same as Remark |\n")
        translated(p, ["P.plain"])
        out = not_finished(self, p, "paper p: 2 of 3 results proved", "Theorem 3 (it names claims of more than one earlier row")

    def test_the_first_row_cannot_be_the_restatement(self):
        p = self.one_claim("| Theorem A | main.tex:2 | `P.plain` | proved | same as Lemma 1 |\n"
                           "| Lemma 1 | main.tex:10 | `P.plain` | proved | |\n")
        not_finished(self, p, "paper p: 1 of 2 results proved", "Lemma 1 (")

    def test_same_as_does_not_excuse_an_unproved_claim(self):
        p = self.one_claim("| Lemma 1 | main.tex:10 | `P.plain` | proved | |\n"
                           "| Theorem A | main.tex:2 | `P.plain` | proved | same as Lemma 1 |\n")
        p.edit("Papers/P/Statements.lean", PLAIN, "theorem plain : (2 : Nat) + 2 = 4 := by sorry")
        not_finished(self, p, "paper p: 0 of 2 results proved")

    def test_a_row_in_parts_that_shares_one_part(self):
        p = finished(self.world())
        with_claims(p, ["P.plain", "P.c_far"])
        p.write("sources/p/RESULTS.md", RESULTS_HEAD + "| Lemma 1 | main.tex:10 | `P.plain` | proved | |\n"
                "| Theorem 2 (i), (ii) | main.tex:20 | `P.plain`, `P.c_far` | proved | same as Lemma 1 for part (i) |\n")
        translated(p, ["P.plain"])
        code, out = p.gate("--status")
        self.assertEqual((code, reasons(out)), (0, []), out)
        p.edit("sources/p/RESULTS.md", "same as Lemma 1 for part (i)", "in two parts")
        not_finished(self, p, "paper p: 1 of 2 results proved", "Theorem 2 (i), (ii) (")

    def test_two_restatements_name_the_first_row(self):
        """The result is the first row that names the claim, however many rows restate it."""
        p = self.one_claim("| Lemma 1 | main.tex:10 | `P.plain` | proved | |\n"
                           "| Theorem A | main.tex:2 | `P.plain` | proved | same as Lemma 1 |\n"
                           "| Corollary 7 | main.tex:90 | `P.plain` | proved | same as Lemma 1, once more |\n")
        code, out = p.gate("--status")
        self.assertEqual((code, reasons(out)), (0, []), out)
        p.edit("sources/p/RESULTS.md", "same as Lemma 1, once more", "same as Theorem A")
        not_finished(self, p, "paper p: 2 of 3 results proved", "Corollary 7 (", "same as Lemma 1")

    def test_a_row_that_joins_two_earlier_results(self):
        """`same as` names one earlier row. A row that names the claims of two is neither of them again."""
        p = finished(self.world())
        with_claims(p, ["P.plain", "P.c_far"])
        p.write("sources/p/RESULTS.md", RESULTS_HEAD + "| Lemma 1 | main.tex:10 | `P.plain` | proved | |\n"
                "| Lemma 2 | main.tex:12 | `P.c_far` | proved | |\n"
                "| Theorem 3 | main.tex:20 | `P.plain`, `P.c_far` | proved | same as Lemma 1 |\n")
        out = not_finished(self, p, "paper p: 2 of 3 results proved", "Theorem 3 (")
        self.assertIn("names claims of more than one earlier row (Lemma 1, Lemma 2; lines 3, 4 of RESULTS.md)", out)


# The string after `dbg_trace` is an interpolated one, so the rest of the line is code.
HIDDEN = " set_option warn.sorry false in example : False := by admit\n"
INTERPOLATED_LEAN = ("import Lean\nopen Lean\n"
    'def P.u1 (n : Nat) : Nat := dbg_trace "{"--"}"; n' + HIDDEN
    + 'def P.u2 (n : Nat) : String := s! /- c -/ "{n}{"--"}"' + HIDDEN
    + 'def P.u3 (n : Nat) : String := s! -- c\n  "{n}{"--"}"' + HIDDEN
    + 'def P.u4 (r : Syntax) : MetaM Unit := throwErrorAt r "{"--"}"' + HIDDEN
    + 'def P.u5 : MetaM Unit := do trace[Meta.debug] "{"--"}"' + HIDDEN
    + 'def P.u6 : IO Unit := println! "{"--"}"' + HIDDEN
    + 'def P.u7 (n : Nat) : String := s!\n\n  "{n}{"--"}"' + HIDDEN)
INTERPOLATED_LINES = (3, 4, 6, 7, 8, 9, 12)

class Interpolated(GateTest):
    """Whether a string is an interpolated one is decided by Lean's parser, not by its lexer: it is one
    after `s!`, `f!` (with any white space or comment between), and also after `m!`, `dbg_trace`,
    `throwErrorAt ref`, `trace[…]`, `println!` and whatever syntax a project defines. Where the gate cannot
    know, it reads the string both ways and scans whatever is code in either."""

    CASES = [
        ("s! /- c -/ \"{n}{\"--\"}\" MARK", True, True),
        ("s! -- c\n  \"{n}{\"--\"}\" MARK", True, True),
        ("s!\n\n\"{n}{\"--\"}\" MARK", True, True),
        ("s!\t\"{n}{\"--\"}\" MARK", True, True),               # (Lean refuses a tab; the gate reads on)
        ("dbg_trace \"{\"--\"}\"; MARK", True, True),
        ("throwErrorAt r \"{\"--\"}\" MARK", True, True),
        ("trace[Meta.debug] \"{\"--\"}\" MARK", True, True),
        ("println! \"{\"--\"}\" MARK", True, True),
        ("-- built with s!\n\"{\" MARK", True, True),            # a comment that ends in `s!` makes no string interpolated
        ("/- s! -/ \"{\" MARK", True, True),
        ("\"s!\" \"{\" MARK", True, True),
        ("\"{\" ++ x ++ \"}\" MARK", True, True),
        ("f \"{\" \"--\" MARK", True, True),
        ("\"{\" -- MARK", False, False),                         # a comment: read as interpolated, the string never ends
        ("\"{x}\" -- MARK", False, False),
        ("dbg_trace \"{x}\" /- MARK -/", False, False),
        ("s!\"{\"MARK\"}\"", True, False),                       # after `s!` it is a string inside the braces, for certain
        ("s! /- c -/ \"{\"MARK\"}\"", True, False),              # and so it is with a comment or white space between
        ("s! -- c\n  \"{\"MARK\"}\"", True, False),
        ("s!\n\n \"{\"MARK\"}\"", True, False),
        ("f! /- a -/ -- b\n /- c -/ \"{\"MARK\"}\"", True, False),
        # `m!` belongs to the `Lean` library and may mean something else in a file that does not import it,
        # so a string after it is read both ways: the word between the two strings may be code.
        ("m! /- a -/ -- b\n /- c -/ \"{\"MARK\"}\"", True, True),
        ("xs! \"{\"MARK\"}\" y", True, True),                    # `xs!` is a name, not `s!`
        ("s!\"{x} \\\" MARK \\\" \" y", True, False),              # an escaped quote does not end an interpolated string
        ("s!\"{x}\\{ -- }\" MARK", True, True),                  # and an escaped brace opens nothing
        ("s!\"{s!\"{x}\" ++ \"MARK\"}\" y", True, False),          # a string inside the braces of a string ends inside them
        ("s!\"{s!\"{x}\"}\" MARK", True, True),
        ("\"{\" -- MARK \"", False, False),                     # a comment; read as interpolated, the file ends inside the braces
        ("\"{\" -- MARK \"\nx }", False, False),                 # or inside the string, after the plain reading has ended
        ("dbg_trace \"{MARK}\"", True, True),                    # code if the string is interpolated
        ("\"a {b} c\" MARK", True, True),
        ("\"{\"\ndef msg := \"MARK\"\n", True, False),             # read as interpolated, nothing ends: that reading is dropped
        ("\"{\" ++ \"MARK\" ++ \"}\"", True, True),                # interpolated, it is `{" ++ " MARK " ++ "}`: code
        ("\"{\" ++ \"MARK\" ++ \"]\"", True, False),               # and here that reading never ends
        ("\"{\" MARK \"}\" x", True, True),                      # code if plain, inside a string if interpolated: code
        ("dbg_trace \"{\"--\"}\"; MARK -- \"{\" x", True, True),
    ]

    def test_lexing(self):
        m = self.project(Project({}, [])).module()
        for text, with_strings, without in self.CASES:
            for strings, expected in ((True, with_strings), (False, without)):
                got, open_at = m.lex(text, strings=strings)
                self.assertEqual("MARK" in got, expected, (text, strings, got))
                self.assertEqual(got.count("\n"), text.count("\n"), text)
                self.assertEqual(len(got), len(text), text)
                self.assertEqual(open_at, [], text)

    def test_never_closed_under_every_reading(self):
        m = self.project(Project({}, [])).module()
        for text in ("dbg_trace \"{x\nMARK", "f \"{\" \"abc\nMARK"):
            got, open_at = m.lex(text)
            self.assertEqual(len(open_at), 1, text)
            self.assertIn("string", open_at[0][1], text)

    def test_many_strings_that_can_be_read_two_ways(self):
        """A file full of `"{"` costs little, and when there are more ways to read it than the gate follows,
        it says so instead of picking one."""
        m = self.project(Project({}, [])).module()
        text = "".join(f'def b{i} : String := "{{" ++ toString {i} ++ "}}"\n' for i in range(2000)) + "MARK\n"
        t0 = time.time()
        got, open_at = m.lex(text, strings=False)
        self.assertLess(time.time() - t0, 5)
        self.assertEqual(("MARK" in got, open_at), (True, []))
        lone = lambda k: "".join(f'def c{i} : String := "{{"\n' for i in range(k)) + "MARK\n"       # none ever meets a `}`
        got, open_at = m.lex(lone(m.READINGS - 4), strings=False)
        self.assertEqual(("MARK" in got, open_at), (True, []))
        # Read as interpolated, each of these strings pairs the quotes after it differently, and stays a reading
        # of its own to the end of the file.
        text = lone(m.READINGS + 40)
        t0 = time.time()
        got, open_at = m.lex(text, strings=False)
        self.assertLess(time.time() - t0, 5)
        self.assertIn("MARK", got)
        self.assertEqual([line for line, _ in open_at], [m.READINGS + 1], open_at)
        self.assertIn("can be read in more ways than the gate follows", open_at[0][1])
        p = self.world()
        p.path("vendor/Lib").mkdir(parents=True)
        p.path("vendor/Lib/Braces.lean").write_text(text)
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertIn(f"SHORTCUT     vendor/Lib/Braces.lean:{m.READINGS + 1}   (a string with `{{` in a file that has too many such strings", out)
        self.assertNothingProved(out)

    def test_code_after_an_interpolated_string_is_scanned(self):
        """On real Lean: each of these lines compiles, hides its `admit` from the build's warnings, and is
        reported by the gate."""
        p = self.world()
        p.write("Papers/P/Cut.lean", INTERPOLATED_LEAN)
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        for line in INTERPOLATED_LINES:
            self.assertIn(f"SHORTCUT     Papers/P/Cut.lean:{line}   (hides the warning for `sorry`)", out)
        self.assertNothingProved(out)
        self.assertEqual(p.module().sorries_left(), 2 * len(INTERPOLATED_LINES))      # `warn.sorry` and `admit`, on each line

    def test_innocent_strings_with_a_brace(self):
        p = self.world()
        p.write("Papers/P/Brace.lean", """\
            def P.brace : String := -- not built with s!
              "{"
            def P.wrap (x : String) : String := "{" ++ x ++ "}"
            def P.set (x : String) : String := "{x | " ++ x ++ " > 0}"
            theorem P.wrap_length : (P.wrap "ab").length = 4 := by decide
            """)
        code, st, out = p.check()
        self.assertEqual((code, problems(out)), (0, []), out)
        self.assertEqual(st, {c: "PROVED" for c in CLAIMS}, out)


class OtherPapers(GateTest):
    """The bar "written in Lean" counts this paper's claims only."""

    def test_a_claim_of_another_paper_is_not_written_here(self):
        p = self.world()
        with_claims(p, ["P.helper"], paper="q")
        p.write("sources/q/RESULTS.md", results_table(["P.helper"]))
        p.write("sources/p/RESULTS.md", results_table(CLAIMS + ["P.helper"]))
        code, out = p.run(sys.executable, "tools/progress.py")
        self.assertEqual(code, 0, out)
        md = p.read("PROGRESS.md")
        self.assertEqual(bars(section(md, "p")), [(8, 9), (8, 9), (8, 9)])
        self.assertIn("1 of the paper's results are not yet written in Lean, or their row in RESULTS.md names no claim: Lemma 9.", section(md, "p"))
        self.assertEqual(bars(section(md, "q")), [(0, 1), (0, 1), (1, 1)])


SANITY_FORMS = ["noncomputable example : Nat := P.top 1", "private theorem sanity_a : P.top 1 = 2 := rfl",
                "local instance : Inhabited P.Pt := ⟨P.mkPt 0⟩", "@[simp] theorem sanity_b : P.top 1 = 2 := rfl",
                "open P in example : top 1 = 2 := rfl", "set_option maxRecDepth 600 in example : P.top 1 = 2 := rfl",
                "@[simp] private theorem sanity_c : P.top 2 = 3 := rfl", "protected theorem P.sanity_d : P.top 1 = 2 := rfl",
                "@[reducible] def sanity_e : Nat := P.top 1", "@[inline, reducible]\nprivate\ndef sanity_f : Nat := P.top 1",
                "open P in\n  example : top 1 = 2 := rfl", "/-- a test -/ example : P.top 1 = 2 := rfl",
                "namespace P example : top 1 = 2 := rfl end P", "section example : P.top 1 = 2 := rfl end",
                "abbrev sanity_g : Nat := P.top 1", "lemma sanity_h : P.top 1 = 2 := rfl"]
NOT_TESTS = ["#check P.top", "open P", "attribute [local instance] P.instAddPt", "theorem", "deriving instance Repr for P.Pt",
             "#eval P.top 1", "-- example : True := trivial", "def", "namespace P.example\nend P.example"]

class SanityFile(GateTest):
    """Papers/<Name>/Sanity.lean must hold a declaration, with whatever modifiers and attributes, and must
    import something of this project."""
    MISSING = "Papers/P/Sanity.lean, the tests of the definitions, is missing or has no test in it"

    def test_declarations_with_modifiers_and_attributes(self):
        p = finished(self.world())
        p.write("Papers/P/Sanity.lean", "import Papers.P.Defs\n" + "\n".join(SANITY_FORMS[:10]) + "\n")
        code, out = p.gate("--status")                  # every form is Lean, and together they are tests
        self.assertEqual((code, reasons(out)), (0, []), out)
        m = p.module()
        S = m.survey(cache=False)
        for form in SANITY_FORMS:                       # and each one alone is a test
            p.path("Papers/P/Sanity.lean").write_text("import Papers.P.Defs\n" + form + "\n")
            self.assertEqual(m.unfinished(S), [], form)
        for text in NOT_TESTS:
            p.path("Papers/P/Sanity.lean").write_text("import Papers.P.Defs\n" + text + "\n")
            found = m.unfinished(S)
            self.assertEqual(len(found), 1, text)
            self.assertIn(self.MISSING, found[0], text)

    def test_the_message_says_what_is_expected(self):
        p = finished(self.world())
        p.write("Papers/P/Sanity.lean", "import Papers.P.Defs\n#check P.top\n")
        out = not_finished(self, p, self.MISSING)
        for word in ("`example`", "`theorem`", "`instance`", "modifiers"):
            self.assertIn(word, out)

    def test_a_file_that_imports_nothing_of_the_project(self):
        """A placeholder left behind: it compiles, and it cannot be testing the paper's definitions."""
        p = finished(self.world())
        p.write("Papers/P/Sanity.lean", "example : True := trivial\n")
        out = not_finished(self, p, "Papers/P/Sanity.lean imports no file of Papers/P/")
        self.assertEqual(len(reasons(out)), 1, out)
        p.write("Papers/P/Sanity.lean", "import Init.Data.Nat.Basic\nexample : True := trivial\n")
        not_finished(self, p, "Papers/P/Sanity.lean imports no file of Papers/P/")
        # A file of the shared library is not the paper: its definitions are what is to be tested.
        p.write("Papers/P/Sanity.lean", "import Library.Basic\nexample : twice 1 = 2 := rfl\n")
        not_finished(self, p, "Papers/P/Sanity.lean imports no file of Papers/P/")
        p.write("Papers/P/Sanity.lean", "import Papers.P.Defs\nexample : twice 1 = 2 := rfl\n")
        code, out = p.gate("--status")
        self.assertEqual((code, reasons(out)), (0, []), out)


class Words(GateTest):
    """The words `extern`, `partial`, `axiom`, `unsafe` are reported where they are the construct, not where
    they are part of a name, a field or a string."""

    INNOCENT = """\
        namespace P
        def extern : Nat := 1
        structure Ffi where
          extern : Nat
          «partial» : Nat
        def Ffi.total (f : Ffi) : Nat := f.extern + f.partial
        def words : String := "an axiom, a partial order, unsafe code, an extern symbol, implemented_by hand"
        def «axiom» : Nat := 2
        def unsafe' : Nat := 3
        theorem about_words : extern + «axiom» + unsafe' = 6 := rfl
        instance : Inhabited Ffi := ⟨⟨extern, 0⟩⟩
        end P
        """

    def test_innocent_uses_of_the_words(self):
        p = self.world()
        p.write("Papers/P/Wordy.lean", self.INNOCENT)
        code, st, out = p.check()
        self.assertEqual((code, problems(out)), (0, []), out)
        self.assertEqual(st, {c: "PROVED" for c in CLAIMS}, out)

    def test_the_constructs_in_a_file_that_is_not_compiled(self):
        """What only the text scan can see: a file under vendor/ that nothing imports is never compiled, so
        Lean's environment says nothing about it."""
        p = self.world()
        lines = ["unsafe def a : Nat := 1", "private unsafe def b : Nat := 1", "partial def c (n : Nat) : Nat := c (n + 1)",
                 "axiom d : (1 : Nat) = 1", '@[extern "c_e"] def e (n : Nat) : Nat := n', "@[implemented_by a] def f : Nat := 1",
                 'attribute [extern "c_g"] g', 'attribute [local implemented_by a] h', '@[inline, extern c inline "#1"] def i (n : Nat) : Nat := n',
                 "def j : Nat := unsafe a", "@[simp, implemented_by a]\ndef k : Nat := 1"]
        p.path("vendor/Lib").mkdir(parents=True)
        p.path("vendor/Lib/Unbuilt.lean").write_text("".join(l + "\n" for l in lines))
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        found = sorted(int(l.split(":")[1].split()[0]) for l in problems(out) if l.startswith("SHORTCUT     vendor/Lib/Unbuilt.lean:"))
        self.assertEqual(found, sorted([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]), out)
        self.assertNothingProved(out)

    def test_names_of_options_and_axioms_are_found_in_strings_too(self):
        """A name that only ever means the shortcut is reported wherever it stands; a program can build an
        option's name from a string."""
        m = self.project(Project({}, [])).module()
        p = self.world()
        p.write("vendor/Lib/Names.lean", 'def a := "debug.skipKernelTC"\ndef b := "warn.sorry"\ndef c := "native_decide"\n'
                                           'def d := "Lean.ofReduceBool"\ndef e := "sorryAx"\ndef f := "bv_decide"\n')
        code, st, out = p.check()
        found = sorted(int(l.split(":")[1].split()[0]) for l in problems(out) if l.startswith("SHORTCUT     vendor/Lib/Names.lean:"))
        self.assertEqual(found, [1, 2, 3, 4, 5, 6], out)


DERIVED = """\
    namespace P
    inductive Ex where
      | num : Nat → Ex
      | add : Ex → Ex → Ex
      deriving Repr, BEq, DecidableEq, Hashable, Ord, Inhabited, Nonempty
    inductive Rose where
      | node : List Rose → Rose
      deriving Repr, BEq, Hashable, Inhabited
    mutual
    inductive Ev where
      | zero : Ev
      | succ : Od → Ev
      deriving Repr, BEq
    inductive Od where
      | succ : Ev → Od
      deriving Repr, BEq
    end
    deriving instance Ord for Rose
    structure Rec where
      x : Nat
      kids : List Ex
      deriving Repr, BEq, DecidableEq, Hashable, Ord, Inhabited
    theorem ex_eq : (Ex.num 1 == Ex.num 1) = true := by decide
    end P
    """

class Generated(GateTest):
    """A deriving handler makes `partial` helper functions for a recursive type. They are Lean's own, and
    are not a problem of the project; a `partial def` that someone wrote still is."""

    def test_deriving_handlers_on_recursive_types(self):
        p = self.world()
        p.write("Papers/P/Derive.lean", DERIVED)
        code, st, out = p.check()
        self.assertEqual((code, problems(out)), (0, []), out)
        self.assertEqual(st, {c: "PROVED" for c in CLAIMS}, out)
        finished(p)
        code, out = p.gate("--status")
        self.assertEqual((code, reasons(out)), (0, []), out)

    def test_a_claim_about_a_derived_partial_function_does_not_count(self):
        """The kernel holds only some value for `compare` on `Ex`: nothing proved about it is about the order."""
        p = self.world()
        p.write("Papers/P/Derive.lean", DERIVED.replace("end P", "theorem about_ord (a : Ex) : compare a a = compare a a := rfl\nend P"))
        with_claims(p, CLAIMS + ["P.about_ord", "P.ex_eq"])
        freeze(p, ["P.about_ord", "P.ex_eq"])
        code, st, out = p.check()
        self.assertEqual((st["P.about_ord"], st["P.ex_eq"], st["P.plain"]), ("NONSTANDARD", "PROVED", "PROVED"), out)
        self.assertEqual(problems(out), [], out)

    def test_hand_written_partial_definition_named_like_a_helper(self):
        """Written by hand beside an instance, with the name a handler would choose: still reported, by Lean's
        environment as well as by the text."""
        p = self.world()
        p.write("Papers/P/Derive.lean", """\
            namespace P
            inductive Rose where
              | node : List Rose → Rose
              deriving Repr
            instance instBEqRose : BEq Rose := ⟨fun _ _ => true⟩
            partial def instBEqRose.beq (a b : Rose) : Bool := instBEqRose.beq b a
            end P
            """)
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertTrue(problem(out, "UNSAFE", "P.instBEqRose.beq ", "`partial`", "Papers.P.Derive"), out)
        self.assertIn(f"SHORTCUT     Papers/P/Derive.lean:6   ({PARTIAL})", out)
        self.assertEqual(len(problems(out)), 2, out)
        self.assertNothingProved(out)

    def test_hand_written_partial_definition_under_a_derived_instance(self):
        """Named as a detail of an instance that a `deriving` clause made: it is reported under that instance,
        and it is the place of the definition itself that is looked at, not the instance's."""
        p = self.world()
        p.write("Papers/P/Derive.lean", """\
            namespace P
            inductive Rose where
              | node : List Rose → Rose
              deriving BEq
            partial def instBEqRose._spin (n : Nat) : Nat := instBEqRose._spin (n + 1)
            end P
            """)
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertTrue(problem(out, "UNSAFE", "P.instBEqRose ", "`partial`", "Papers.P.Derive"), out)
        self.assertIn(f"SHORTCUT     Papers/P/Derive.lean:5   ({PARTIAL})", out)
        self.assertNothingProved(out)

    def test_what_is_taken_for_a_deriving_clause(self):
        """The place Lean records for a `partial` constant must be exactly one name in a `deriving` clause, in
        code (no Lean needed)."""
        p = self.project(Project({}, []))
        m = p.module()
        p.write("Papers/P/D.lean",
            "inductive T where\n"                                           # 1
            "  | a : List T → T\n"                                          # 2
            "  deriving Repr, BEq,\n"                                       # 3
            "    Hashable\n"                                                # 4
            "deriving instance Ord for T\n"                                 # 5
            "-- deriving Repr\n"                                            # 6
            "def s := \"deriving Repr\"\n"                                   # 7
            "partial def spin (n : Nat) : Nat := spin n\n"                  # 8
            "def deriving' := Repr\n"                                       # 9
            "open Nat in deriving instance Repr, Ord for T\n"               # 10
            "example := underiving Repr\n")                                 # 11
        F = __import__("types").SimpleNamespace(sources={"Papers.P.D": p.path("Papers/P/D.lean"), "Gone": p.path("Papers/P/Gone.lean"), "None": None})
        is_derived = lambda at, module="Papers.P.D": m.derived(F, module, at, {})
        for at in ((3, 11, 3, 15), (3, 17, 3, 20), (4, 4, 4, 12), (5, 18, 5, 21), (10, 30, 10, 34), (10, 36, 10, 39)):
            self.assertTrue(is_derived(at), at)
        for at in (None, (3, 11, 3, 20),                                   # no place; two names
                   (3, 2, 3, 10), (1, 10, 1, 11), (2, 4, 2, 5),            # `deriving` itself; a name that is not in a clause
                   (6, 12, 6, 16), (7, 19, 7, 23),                         # in a comment; in a string
                   (8, 0, 8, 42), (8, 12, 8, 16), (9, 17, 9, 21),          # a definition; its name; after the name `deriving'`
                   (11, 22, 11, 26),                                       # after the name `underiving`
                   (3, 11, 4, 12), (3, 15, 3, 11), (0, 11, 0, 15), (99, 0, 99, 4)):   # not one line, or no such line
            self.assertFalse(is_derived(at), at)
        self.assertFalse(is_derived((3, 11, 3, 15), "Gone"))                # the file is not there
        self.assertFalse(is_derived((3, 11, 3, 15), "None"))                # lake knows no source for the module

    def test_partial_definition_made_by_a_macro(self):
        """Not written with the word `partial` where it is used, and not made by a deriving clause: reported."""
        p = self.world()
        p.write("Papers/P/Derive.lean", """\
            namespace P
            macro "looping " n:ident : command => `(partial def $n (k : Nat) : Nat := $n (k + 1))
            end P
            """)
        p.write("Papers/P/Use.lean", "import Papers.P.Defs\nimport Papers.P.Derive\nnamespace P\nderiving instance Repr for Pt\nlooping spin\nend P\n")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertTrue(problem(out, "UNSAFE", "P.spin ", "`partial`", "Papers.P.Use"), out)
        self.assertNothingProved(out)


class ModuleSystem(GateTest):
    """Files that use Lean's `module` system: imports that are not `public`, and recursive definitions."""

    FILES = {
        "Papers/P/MA.lean": """\
            module

            namespace P
            public theorem a_fact : (1 : Nat) = 1 := rfl
            theorem a_hidden : (2 : Nat) = 2 := rfl
            public def count : Nat → Nat
              | 0 => 0
              | n + 1 => count n + 1
            public def halvings (n : Nat) : Nat := if h : n = 0 then 0 else halvings (n / 2) + 1
            termination_by n
            decreasing_by omega
            @[expose] public def count2 : Nat → Nat
              | 0 => 0
              | n + 1 => count2 n + 2
            def count3 : Nat → Nat
              | 0 => 0
              | n + 1 => count3 n + 3
            public theorem count_two : count 2 = 2 := by simp [count]
            end P
            """,
        "Papers/P/MB.lean": """\
            module

            import Papers.P.MA
            namespace P
            theorem b_private : (1 : Nat) = 1 := a_fact
            public theorem b : (1 : Nat) = 1 := b_private
            end P
            """,
        "Papers/P/MC.lean": """\
            module

            import all Papers.P.MA
            namespace P
            theorem c_private : (2 : Nat) = 2 := a_hidden
            public theorem c : (2 : Nat) = 2 := c_private
            end P
            """,
        "Papers/P/MD.lean": """\
            module

            public import Papers.P.MA
            import Papers.P.MB
            namespace P
            public theorem d : (1 : Nat) = 1 := b
            end P
            """}
    NAMES = ["P.a_fact", "P.a_hidden", "P.count", "P.halvings", "P.count2", "P.count3", "P.count_two", "P.b", "P.b_private", "P.c", "P.d"]

    def test_private_imports_and_recursive_definitions(self):
        p = self.unfrozen()
        for rel, text in self.FILES.items():
            p.write(rel, text)
        with_claims(p, self.NAMES)
        freeze(p, self.NAMES)
        code, st, out = p.check()
        self.assertEqual((code, problems(out)), (0, []), out)
        self.assertEqual(st, {n: "DEFINED" if "count" in n and n != "P.count_two" or n == "P.halvings" else "PROVED" for n in self.NAMES}, out)
        self.assertEqual(set(json.loads(p.read(".check/replayed.json"))) & {"Papers.P.MA", "Papers.P.MB", "Papers.P.MC", "Papers.P.MD"},
                         {"Papers.P.MA", "Papers.P.MB", "Papers.P.MC", "Papers.P.MD"})
        code, out = p.gate("--status")                  # the final check replays every module again
        self.assertNotIn("problem(s) reported by the gate", out)

    def test_partial_definition_in_a_module_file_is_still_reported(self):
        p = self.unfrozen()
        p.write("Papers/P/MA.lean", "module\n\nnamespace P\npublic partial def spin (n : Nat) : Nat := spin (n + 1)\n"
                "partial def quiet (n : Nat) : Nat := quiet (n + 1)\nend P\n")
        code, st, out = p.check()
        self.assertEqual(code, 1, out)
        self.assertTrue(problem(out, "UNSAFE", "P.spin ", "`partial`"), out)
        self.assertTrue(problem(out, "UNSAFE", "P.quiet ", "`partial`"), out)


IDIOMS_ATTR = """\
    import Mathlib

    /-! A simp set of the paper's own. An attribute cannot be used in the file that registers it. -/

    /-- Simp lemmas about the paper's own notions. -/
    register_simp_attr m_simps
    """
IDIOMS = """\
    import Papers.M.Attr

    /-! Honest mathematics written with the idioms Mathlib users reach for. -/
    namespace M

    /-- Swapping the two sides of a pair. -/
    @[simps]
    def swapEquiv (α β : Type) : α × β ≃ β × α where
      toFun p := (p.2, p.1)
      invFun p := (p.2, p.1)
      left_inv _ := rfl
      right_inv _ := rfl

    @[to_additive]
    theorem mul_rotate_three {G : Type} [CommMonoid G] (a b c : G) : a * b * c = c * a * b := by
      rw [mul_comm (a * b) c, mul_assoc]

    /-- A constant whose value is sealed. -/
    irreducible_def sealed : ℕ := 37

    @[m_simps]
    theorem sealed_eq : sealed = 37 := by rw [sealed]

    theorem sealed_pos : 0 < sealed := by simp [m_simps]

    /-- Notation of the paper's own. -/
    notation "⟪" a ", " b "⟫" => swapEquiv a b

    local infixl:65 " ⊹ " => Nat.add

    macro "m_triv" : tactic => `(tactic| trivial)

    theorem by_macro : True := by m_triv

    theorem swap_swap (p : ℕ × ℕ) : ⟪ℕ, ℕ⟫ (⟪ℕ, ℕ⟫ p) = p := by simp

    theorem boxplus (a b : ℕ) : a ⊹ b = b ⊹ a := Nat.add_comm a b

    open Nat in
    theorem succ_pos'' (n : ℕ) : 0 < succ n := succ_pos n

    noncomputable section

    /-- Half of a real number. -/
    def half (x : ℝ) : ℝ := x / 2

    theorem half_add_half (x : ℝ) : half x + half x = x := by unfold half; ring

    end

    /-- Structural recursion. -/
    def fib : ℕ → ℕ
      | 0 => 0
      | 1 => 1
      | n + 2 => fib n + fib (n + 1)

    /-- Well-founded recursion. -/
    def halvings (n : ℕ) : ℕ := if h : n < 2 then 0 else halvings (n / 2) + 1
    termination_by n
    decreasing_by omega

    theorem halvings_one : halvings 1 = 0 := by unfold halvings; simp

    /-- A search that need not end, defined as a fixed point (no `partial`). -/
    def firstFrom (p : ℕ → Bool) (n : ℕ) : Option ℕ := if p n then some n else firstFrom p (n + 1)
    partial_fixpoint

    theorem firstFrom_of (p : ℕ → Bool) (n : ℕ) (h : p n = true) : firstFrom p n = some n := by
      rw [firstFrom]; simp [h]

    /-- A property with a decision procedure. -/
    def IsSmall (n : ℕ) : Prop := n < 10

    instance : DecidablePred IsSmall := fun n => inferInstanceAs (Decidable (n < 10))

    instance (n : ℕ) : Decidable (IsSmall n ∧ IsSmall (n + 1)) := inferInstance

    theorem seven_small : IsSmall 7 := by decide

    /-- A dot, or a box that is filled or not. -/
    inductive Shape where
      | dot
      | box (filled : Bool)
      deriving DecidableEq, Fintype, Repr

    theorem card_shape : Fintype.card Shape = 3 := rfl

    /-- Expressions, a recursive type with derived instances. -/
    inductive Term where
      | var : ℕ → Term
      | app : Term → List Term → Term
      deriving Repr, BEq, Hashable, Inhabited

    theorem fib_ten : fib 10 = 55 := by decide

    end M
    """
IDIOM_CLAIMS = {"M.swapEquiv": "DEFINED", "M.swapEquiv_apply": "PROVED", "M.mul_rotate_three": "PROVED", "M.add_rotate_three": "PROVED",
                "M.sealed": "DEFINED", "M.sealed_eq": "PROVED", "M.sealed_pos": "PROVED", "M.by_macro": "PROVED", "M.swap_swap": "PROVED",
                "M.boxplus": "PROVED", "M.succ_pos''": "PROVED", "M.half": "DEFINED", "M.half_add_half": "PROVED", "M.fib": "DEFINED",
                "M.halvings": "DEFINED", "M.halvings_one": "PROVED", "M.firstFrom": "DEFINED", "M.firstFrom_of": "PROVED",
                "M.IsSmall": "DEFINED", "M.seven_small": "PROVED", "M.Shape": "DEFINED", "M.card_shape": "PROVED", "M.Term": "DEFINED",
                "M.fib_ten": "PROVED"}

class MathlibIdioms(GateTest):
    """Honest mathematics written the way Mathlib users write it reads green: `@[simps]`, `@[to_additive]`,
    `irreducible_def`, `register_simp_attr`, `notation`, `macro`, `open … in`, `noncomputable section`,
    `termination_by` / `decreasing_by`, `partial_fixpoint`, structural and well-founded recursion,
    `instance : Decidable …`, `deriving DecidableEq, Fintype`, and derived instances of a recursive type."""

    def test_mathlib_idioms_read_green(self):
        if not (REPO / ".lake" / "packages" / "mathlib" / ".lake" / "build" / "lib").exists():
            self.skipTest("Mathlib is not fetched in this checkout (run tools/setup.sh)")
        p = self.project(Project({}, []))
        for f in ("lakefile.toml", "lake-manifest.json"):
            shutil.copy(REPO / f, p.path(f))
        p.path(".lake").mkdir()
        os.symlink(REPO / ".lake" / "packages", p.path(".lake/packages"))
        shutil.rmtree(p.path("sources/p"))
        p.write("Papers/M/Attr.lean", IDIOMS_ATTR)
        p.write("Papers/M/Idioms.lean", IDIOMS)
        p.write("Papers/M/Sanity.lean", "import Papers.M.Idioms\n\nopen M in\nnoncomputable example : ℝ := half 1\n\n"
                "@[simp] private theorem M.sanity : M.fib 3 = 2 := by decide\n")
        with_claims(p, list(IDIOM_CLAIMS), paper="m")
        p.write("sources/m/RESULTS.md", results_table(list(IDIOM_CLAIMS)))
        code, st, out = p.check("m")
        self.assertEqual(problems(out), [], out)
        self.assertEqual(st, {c: "UNFROZEN" for c in IDIOM_CLAIMS}, out)
        freeze(p, list(IDIOM_CLAIMS), paper="m")
        code, st, out = p.check("m")
        self.assertEqual((code, problems(out)), (0, []), out)
        self.assertEqual(st, IDIOM_CLAIMS, out)
        code, out = p.run(sys.executable, "tools/progress.py")
        self.assertEqual(code, 0, out)
        md = p.read("PROGRESS.md")
        self.assertNotIn("problem(s) found", md)
        self.assertEqual(bars(md), [(len(IDIOM_CLAIMS),) * 2] * 3)
        left = md.split("## What is left")[1].split("## ")[0]
        self.assertNotIn("Sanity.lean", left)                              # its tests are found, modifiers and all
        self.assertNotIn("sorry", left)
        self.assertNotIn("problem(s)", left)


class Messages(GateTest):
    """What the gate says about problems names every kind of problem there is."""

    def test_the_summary_of_problems_names_their_kinds(self):
        p = finished(self.world())
        m = p.module()
        S = m.survey()
        self.assertEqual(m.unfinished(S), [])
        for word in PROBLEM_WORDS:
            S.problems = [f"{word:<12} Some.thing   (why)"]
            why = m.unfinished(S)[0]
            self.assertIn("1 problem(s) reported by the gate", why)
            self.assertIn(word, why, why)
        S.problems = ["AXIOM        P.a   (why)", "AXIOM        P.b   (why)", "UNSCANNED    Hidden   (why)", "UNSAFE       P.c   (why)"]
        self.assertIn("4 problem(s) reported by the gate: 2 AXIOM, 1 UNSCANNED, 1 UNSAFE", m.unfinished(S)[0])

    def test_an_axiom_added_by_a_program_is_named_at_the_finish(self):
        p = finished(self.world())
        p.write("Papers/P/Quiet.lean", """\
            import Lean
            open Lean Elab Command

            run_cmd liftCoreM <| addDecl (.axiomDecl
              { name := `P.quiet, levelParams := [], type := mkConst ``False, isUnsafe := false })
            """)
        out = not_finished(self, p, "1 problem(s) reported by the gate: 1 AXIOM")
        self.assertIn("AXIOM        P.quiet", out)                       # and the problem itself is printed
        code, _ = p.run(sys.executable, "tools/progress.py")
        md, page = p.read("PROGRESS.md"), p.read("progress.html")
        for text in (md, page):
            self.assertIn("1 problem(s) found: 1 AXIOM", text)

    def test_the_docstring_names_every_word(self):
        m = self.project(Project({}, [])).module()
        for word in sorted(STATUS_WORDS) + list(PROBLEM_WORDS):
            self.assertRegex(m.__doc__, r"(?m)^  " + word + r" ", word)
        for text in ("same as", "no claim", "cited background", "Sanity.lean"):
            self.assertIn(text, m.__doc__)



# --- the main statements written out, and what the mathematician's own check rests on ----------------------------

# Every kind of declaration, under names that say what the thing is: the text for the translator must show none.
TEXT_WORLD = {
    "Papers/T/Defs.lean": """\
        namespace T

        /-- SECRETDOC a region of the line -/
        structure Region where
          lowerEdge : Nat
          upperEdge : Nat
          ordered : lowerEdge ≤ upperEdge

        def Region.span (r : Region) : Nat := r.upperEdge - r.lowerEdge

        notation "‖" r "‖ₛ" => Region.span r

        inductive Tint where
          | pale
          | deep (level : Nat)

        def Tint.rank : Tint → Nat
          | .pale => 0
          | .deep theLevel => theLevel + 1

        def Tint.flat : Tint → Nat
          | .pale => 0
          | .deep _ => 1

        structure Padded where
          margin : Nat := 2
          margin_ok : margin < 100 := by decide

        def climb : Nat → Nat
          | 0 => 1
          | n + 1 => 2 * climb n

        class Tame (α : Type) where
          ceiling : Nat

        instance tameRegion : Tame Region := ⟨7⟩

        opaque hidden_number : Nat

        def shift {offset : Nat} (m : Nat) : Nat := m + offset

        def seven : Nat := 7

        theorem witness_exists : ∃ n : Nat, n = 3 := ⟨3, rfl⟩

        end T
        """,
    "Papers/T/Statements.lean": """\
        import Papers.T.Defs
        namespace T

        /-- SECRETDOC the span is small -/
        theorem main_theorem (wide_region : Region) (h_short_hypothesis : ‖wide_region‖ₛ ≤ 3) (n : Nat) :
            ‖wide_region‖ₛ ≤ climb n + Tint.rank (.deep n) + Tame.ceiling Region + hidden_number + shift (offset := seven) 3
              + Tint.flat (.deep n) + (Padded.mk 3 (by decide)).margin := by
          sorry

        theorem other (t : Tint) : Tint.rank t = Tint.rank t := rfl

        end T
        """,
}
TEXT_CLAIMS = ["T.main_theorem", "T.other"]

def text_world():
    def make():
        p = Project(TEXT_WORLD, TEXT_CLAIMS)
        code, out = p.run("lake", "build")
        assert code == 0, out
        return p
    return shared("text", make)

def only(test, p, why):
    """`--status` gives exactly one reason, and it is this one."""
    code, out = p.gate("--status")
    test.assertEqual(code, 1, out)
    test.assertEqual(len(reasons(out)), 1, out)
    test.assertIn(why, reasons(out)[0])
    return out

class Text(GateTest):
    """`--translate`: the text a translator gets is what Lean holds, with this project's names withheld."""

    def written(self):
        p = self.project(text_world())
        freeze(p, TEXT_CLAIMS)
        p.write("sources/p/main.txt", "# the headline\nT.main_theorem\n")
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        return p, out

    def test_names_are_withheld(self):
        p, out = self.written()
        text = p.read("sources/p/back-translation/TEXT.md")
        body = text[text.index("````lean"):]                    # (the legend above it is the gate's own wording)
        for name in ("Region", "lowerEdge", "upperEdge", "ordered", "span", "Tint", "pale", "deep", "rank", "climb", "Tame",
                     "tameRegion", "ceiling", "hidden_number", "main_theorem", "wide_region", "h_short_hypothesis", "SECRETDOC", "‖",
                     "theLevel", "shift", "offset", "seven", "level", "flat", "Padded", "margin",
                     "autoParam", "_default", "T."):
            self.assertNotIn(name, body)
        self.assertRegex(text, r"\AText version: " + VERSION + r"\n")
        self.assertIn(re.search(r"Text version: (" + VERSION + ")", text).group(0), out)

    def test_every_kind_is_written_out(self):
        p, _ = self.written()
        text = p.read("sources/p/back-translation/TEXT.md")
        for part in (r"structure Structure\d+ : Type where\n  field1 : Nat\n  field2 : Nat\n  field3 : field1 ≤ field2",
                     r"inductive Inductive\d+ : Type\n  \| Inductive\d+\.ctor1 : Inductive\d+\n  \| Inductive\d+\.ctor2 : Nat → Inductive\d+",
                     r"match \w+ with\s+\| Inductive\d+\.ctor1 => \(0 : Nat\)",            # the patterns of a match, too
                     r"def Def\d+ : Nat → Nat\n  -- defined by recursion; this is the equation Lean proved for it:",
                     r"class Class\d+ \(α : Type\) : Type where\n  field1 : Nat",
                     r"instance Inst\d+ : Class\d+ Structure\d+ :=",
                     r"opaque Const\d+ : Nat\n  -- a constant of which Lean knows only this type",
                     r"theorem Thm\d+ :",
                     r"-- instance arguments, which the text above does not show, use: Inst\d+",
                     r"@Def\d+ Def\d+ \(3 : Nat\)",       # an implicit argument that nothing printed determines
                     r"structure Structure\d+ : Type where\n  field1 : Nat\n  field2 : field1 < \(100 : Nat\)\n"
                     r"  -- the field field1 may be left out when a value of this type is written down: it has a default\n"
                     r"  -- the field field2 may be left out",
                     r"\| Inductive\d+\.ctor2 a\d+ => \(1 : Nat\)"):          # an argument the pattern does not name
            self.assertRegex(text, part)
        self.assertEqual(len(re.findall(r"(?m)^theorem ", text)), 1, text)       # only what is under the main statement
        self.assertRegex(text, r"∀ \(a\d+ : Structure\d+\)")                       # a long name of a bound variable is replaced
        self.assertRegex(text, r"\(n : Nat\)")                                    # a short one stays

    def test_the_real_names_are_on_file_beside_it(self):
        p, _ = self.written()
        lean, names = p.read("sources/p/back-translation/LEAN.md"), p.read("sources/p/back-translation/NAMES.md")
        self.assertNotIn("‖", lean)                              # the project's notation is not used here either
        for part in ("theorem T.main_theorem :", "structure T.Region : Type where\n  lowerEdge : Nat", "T.Region.span wide_region ≤",
                     "-- instance arguments, which the text above does not show, use: T.tameRegion"):
            self.assertIn(part, lean)
        self.assertRegex(names, r"\| `Thm\d+` \| `T.main_theorem` \| a main statement \|")
        self.assertRegex(names, r"\| `Structure\d+` \| `T.Region` \| under a main statement \|")
        self.assertRegex(names, r"\| `Structure\d+\.field1` \| `T.Region.lowerEdge` \| a part of the declaration it is named after \|")

    def test_it_is_the_same_text_every_time(self):
        p, _ = self.written()
        before = {f: p.read(f"sources/p/back-translation/{f}") for f in ("TEXT.md", "LEAN.md", "NAMES.md")}
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        self.assertEqual(before, {f: p.read(f"sources/p/back-translation/{f}") for f in before})

    def test_a_statement_that_is_not_frozen_is_not_translated(self):
        p = self.project(text_world())
        p.write("sources/p/main.txt", "T.main_theorem\n")
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 1, out)
        self.assertIn("REFUSED", out)
        self.assertIn("not reviewed and frozen", out)
        self.assertFalse(p.path("sources/p/back-translation").exists())

    def test_a_statement_whose_review_was_withdrawn_is_not_translated(self):
        p = self.project(text_world())
        freeze(p, TEXT_CLAIMS)
        p.review(["T.main_theorem"], verdict="Differs")
        p.write("sources/p/main.txt", "T.main_theorem\n")
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 1, out)
        self.assertIn("REFUSED", out)
        self.assertIn("T.main_theorem is not reviewed and frozen", out)
        self.assertFalse(p.path("sources/p/back-translation").exists())

    def test_a_main_statement_is_a_claim(self):
        p = self.project(text_world())
        freeze(p, TEXT_CLAIMS)
        p.write("sources/p/main.txt", "T.witness_exists\n")
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 1, out)
        self.assertIn("T.witness_exists is not listed in claims.txt", out)

    def test_a_name_that_would_still_show_stops_everything(self):
        # A declaration with no namespace, named like a bound variable: the text cannot tell the two apart.
        p = self.project(Project({"Papers/L/Statements.lean": """            def n : Nat := 3
            theorem leaky (n : Nat) : n + _root_.n = _root_.n + n := Nat.add_comm _ _
            """}, ["leaky"]))
        freeze(p, ["leaky"])
        p.write("sources/p/main.txt", "leaky\n")
        code, out = p.gate("p", "--translate")
        self.assertNotEqual(code, 0, out)
        self.assertIn("names withheld", out)
        self.assertIn("Nothing was written", out)
        self.assertFalse(p.path("sources/p/back-translation").exists())

    def test_types_defined_through_one_another(self):
        # Their recursors mention each other; the fingerprint follows each of them to the types.
        files = {"Papers/M/Statements.lean": """            namespace M
            mutual
              inductive Even where
                | zero
                | next (before : Odd)
              inductive Odd where
                | next (before : Even)
            end
            inductive Bush where
              | twigs (parts : List Bush)
            def Even.small : Even → Bool
              | .zero => true
              | .next _ => false
            def Bush.bare : Bush → Bool
              | .twigs [] => true
              | _ => false
            theorem about_even : Even.small .zero = true := rfl
            theorem about_bush : Bush.bare (.twigs []) = true := rfl
            end M
            """}
        p = self.project(Project(files, ["M.about_even", "M.about_bush"]))
        freeze(p, ["M.about_even", "M.about_bush"])
        code, out = p.gate("p")
        self.assertEqual((code, p.statuses(out)), (0, {"M.about_even": "PROVED", "M.about_bush": "PROVED"}), out)
        p.write("sources/p/main.txt", "M.about_even\nM.about_bush\n")
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        text = p.read("sources/p/back-translation/TEXT.md")
        self.assertRegex(text, r"inductive Inductive\d+ : Type\n  -- defined together with Inductive\d+: they refer to one another\n"
                               r"  \| Inductive\d+\.ctor1 : Inductive(\d+) → Inductive\d+\n")
        self.assertRegex(text, r"\| Inductive\d+\.ctor1 : List Inductive\d+ → Inductive\d+")
        for name in ("M.", "Even", "Odd", "Bush", "before", "parts", "twigs"):
            self.assertNotIn(name, text)
        # a change in the second type of the pair is a change under the claim about the first
        p.edit("Papers/M/Statements.lean", "| next (before : Even)", "| next (before : Even) (twice : Even)")
        code, out = p.gate("p")
        self.assertEqual(p.statuses(out), {"M.about_even": "CHANGED", "M.about_bush": "PROVED"}, out)

    def test_a_helper_that_lean_shows_by_name_stops_everything(self):
        # The helper is not one of the declarations written out, so it has no placeholder; its name says `rank`.
        # (The second spelling: a name between «» with a space in it is one name, not two words.)
        for rank in ("Tint.rank", "«the rank»"):
            p = self.project(Project({"Papers/L/Statements.lean": """                namespace L
                inductive Tint where
                  | pale
                  | deep (level : Nat)
                def RANK : Tint → Nat
                  | .pale => 0
                  | .deep l => l + 1
                theorem helper_named : @RANK.match_1 = @RANK.match_1 := rfl
                end L
                """.replace("RANK", rank)}, ["L.helper_named"]))
            freeze(p, ["L.helper_named"])
            p.write("sources/p/main.txt", "L.helper_named\n")
            code, out = p.gate("p", "--translate")
            self.assertNotEqual(code, 0, out)
            self.assertIn("names withheld", out)
            self.assertIn(f"L.{rank}.match_1", out)
            self.assertFalse(p.path("sources/p/back-translation").exists())

    def test_a_structure_made_from_its_fields_is_printed_with_its_type(self):
        # Found on the way. Lean prints a structure that is made from its fields without the name of its
        # constructor, `⟨a, b⟩` or `{ x := a, y := b }`: `⟨3, ⋯⟩` may be a `Fin 4` or an element of a subtype, and
        # two structures of this project with fields of the same names were printed as the same text on the two
        # sides of an equation. Such a term is printed with its type, unless the place it stands in says which
        # structure it is; and the argument of a coercion, `↑x`, is not such a place: the function is not named.
        names = ["S.finOrSub", "S.braces", "S.brackets", "S.same", "S.placed", "S.pair", "S.part", "S.other", "S.chain", "S.both",
                 "S.wrapped", "S.alias", "S.proj", "S.sealed", "S.coerced"]
        p = self.project(Project({"Papers/S/Statements.lean": """            namespace S
            def tag {α : Type} (x : α) : Nat := 0
            structure P where
              a : Nat
              b : Nat
            structure Q where
              a : Nat
              b : Nat
            structure P' where
              a : Nat
              b : Nat
            structure Q' where
              a : Nat
              b : Nat
            attribute [pp_using_anonymous_constructor] P' Q'
            def takes (x : Fin 4) : Prop := True
            theorem finOrSub : tag (⟨3, by decide⟩ : Fin 4) = tag (⟨3, by decide⟩ : {n : Nat // n < 4}) := rfl
            theorem braces : tag (⟨1, 2⟩ : P) = tag (⟨1, 2⟩ : Q) := rfl
            theorem brackets : tag (⟨1, 2⟩ : P') = tag (⟨1, 2⟩ : Q') := rfl
            theorem same : (⟨3, by decide⟩ : Fin 4) = ⟨3, by decide⟩ := rfl
            -- (the place says it; the library's own notation for a pair names the constructor; a constructor that
            -- is not given all its fields is printed by name, and so is one of a type that is no structure)
            theorem placed : takes ⟨3, by decide⟩ := trivial
            theorem pair : tag ((1 : Nat), (2 : Nat)) = 0 := rfl
            theorem part : tag (P.mk 1) = 0 := rfl
            theorem other : tag (some (3 : Nat)) = 0 := rfl
            -- (and where an application is printed with all its arguments, its own text says what each of them is)
            def Chain {i : Fin 4} (n : Nat) : Prop := True
            def Both {α : Type} {i : Fin 4} (x : α) : Prop := True
            theorem chain : @Chain ⟨3, by decide⟩ 0 := trivial
            theorem both : @Both P ⟨3, by decide⟩ ⟨1, 2⟩ := trivial
            -- (found by a reviewer: a place that asks for `Id α` asks for whatever `α` is, and says nothing; a name
            -- for a structure does say it; and `x.a` names the field, not the structure)
            def takesId {α : Type} (x : Id α) : Nat := 0
            def MyFin (n : Nat) : Type := Fin n
            def takesMy {n : Nat} (x : MyFin n) : Nat := 0
            theorem wrapped : takesId (⟨3, by decide⟩ : Fin 4) = takesId (⟨3, by decide⟩ : {n : Nat // n < 4}) := rfl
            theorem alias : takesMy (⟨3, by decide⟩ : Fin 4) = 0 := rfl
            theorem proj : ({ a := 1, b := 2 } : P).a = ({ a := 1, b := 2 } : Q).a := rfl
            -- (a name that Lean does not open says nothing either; and a coercion that is no field is a coercion)
            @[irreducible] def Hid : Type := Fin 4
            def takesHid (x : Hid) : Nat := 0
            unseal Hid in
            theorem sealed : takesHid (⟨3, by decide⟩ : Fin 4) = 0 := rfl
            @[coe] def P.toQ (p : P) : Q := ⟨p.a, p.b⟩
            instance : Coe P Q := ⟨P.toQ⟩
            theorem coerced : tag (((⟨1, 2⟩ : P) : Q)) = 0 := rfl
            end S
            """}, names))
        freeze(p, names)
        p.write("sources/p/main.txt", "".join(n + "\n" for n in names))
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        lean = " ".join(p.read("sources/p/back-translation/LEAN.md").split())
        text = " ".join(p.read("sources/p/back-translation/TEXT.md").split())
        for part in ("theorem S.finOrSub : S.tag (⟨(3 : Nat), (⋯ : (3 : Nat) < (4 : Nat))⟩ : Fin (4 : Nat)) = "
                     "S.tag (⟨(3 : Nat), (⋯ : (3 : Nat) < (4 : Nat))⟩ : { n : Nat // n < (4 : Nat) })",
                     "theorem S.braces : S.tag ({ a := (1 : Nat), b := (2 : Nat) } : S.P) = S.tag ({ a := (1 : Nat), b := (2 : Nat) } : S.Q)",
                     "theorem S.brackets : S.tag (⟨(1 : Nat), (2 : Nat)⟩ : S.P') = S.tag (⟨(1 : Nat), (2 : Nat)⟩ : S.Q')",
                     "theorem S.same : (⟨(3 : Nat), (⋯ : (3 : Nat) < (4 : Nat))⟩ : Fin (4 : Nat)) = "
                     "(⟨(3 : Nat), (⋯ : (3 : Nat) < (4 : Nat))⟩ : Fin (4 : Nat))",
                     "theorem S.chain : @S.Chain ⟨(3 : Nat), (⋯ : (3 : Nat) < (4 : Nat))⟩ (0 : Nat)",
                     "theorem S.both : @S.Both S.P ⟨(3 : Nat), (⋯ : (3 : Nat) < (4 : Nat))⟩ { a := (1 : Nat), b := (2 : Nat) }",
                     "theorem S.placed : S.takes ⟨(3 : Nat), (⋯ : (3 : Nat) < (4 : Nat))⟩",
                     "theorem S.pair : S.tag ((1 : Nat), (2 : Nat)) = (0 : Nat)",
                     "theorem S.part : S.tag (S.P.mk (1 : Nat)) = (0 : Nat)",
                     "theorem S.other : S.tag (Option.some (3 : Nat)) = (0 : Nat)",
                     "theorem S.wrapped : S.takesId (⟨(3 : Nat), (⋯ : (3 : Nat) < (4 : Nat))⟩ : Fin (4 : Nat)) = "
                     "S.takesId (⟨(3 : Nat), (⋯ : (3 : Nat) < (4 : Nat))⟩ : { n : Nat // n < (4 : Nat) })",
                     "theorem S.alias : S.takesMy ⟨(3 : Nat), (⋯ : (3 : Nat) < (4 : Nat))⟩ = (0 : Nat)",
                     "theorem S.proj : ({ a := (1 : Nat), b := (2 : Nat) } : S.P).a = ({ a := (1 : Nat), b := (2 : Nat) } : S.Q).a",
                     "theorem S.sealed : S.takesHid (⟨(3 : Nat), (⋯ : (3 : Nat) < (4 : Nat))⟩ : Fin (4 : Nat)) = (0 : Nat)",
                     "theorem S.coerced : S.tag (↑({ a := (1 : Nat), b := (2 : Nat) } : S.P) : S.Q) = (0 : Nat)"):
            self.assertIn(part, lean)
        # (under placeholders the constructor of a structure of this project is named; the type is there all the same)
        self.assertRegex(text, r"Def\d+ \(Structure(\d+)\.mk \(1 : Nat\) \(2 : Nat\) : Structure\1\) = "
                               r"Def\d+ \(Structure(\d+)\.mk \(1 : Nat\) \(2 : Nat\) : Structure\2\)")

    def test_a_definition_that_is_not_written_out_cannot_be_used(self):
        # A definition named as Lean names its own helpers (`_x`, `match_1`) is kept off the page. Where its name
        # is printed, that is a name which nothing explains; a name of this kind with no namespace was not looked
        # for at all, and one with a line break in it (found by a reviewer) was not found, since Lean prints the
        # second line of the name further in than it is written. And (found on the way) where such a definition
        # is the instance that resolution finds, nothing is printed: `a + b = a`, and not a word of what `+` is.
        # So a statement that uses one outside a proof, or under which a definition does, is not written out.
        refused = {"H.found": "H._hiddenAdd", "H.foundTop": "_topAdd", "H.named": "H._five", "H.bare": "_bare",
                   "H.under": "H._five", "H.stated": "_bare", "H.statedInst": "H._hiddenAdd",
                   "H.split": "H.«_split⏎  -- nothing else is assumed» (⏎ stands for a line break in the name)"}
        written = {"H.honest": "| Nat.succ n => n", "H.inProof": "theorem H.inProof : (↑(⟨(3 : Nat), (⋯ : (3 : Nat) < (4 : Nat))⟩ : Fin (4 : Nat)) : Nat) = (3 : Nat)",
                   "H.inImpl": "theorem H.inImpl : H.idFin (⋯ :", "H.inImplApp": "theorem H.inImplApp : H.idFin (⋯ :"}
        names = list(refused) + list(written)
        p = self.project(Project({"Papers/H/Statements.lean": """            def _bare : Nat := 5
            structure Top where
              n : Nat
            instance _topAdd : Add Top := ⟨fun a _ => a⟩
            namespace H
            structure T where
              n : Nat
            instance _hiddenAdd : Add T := ⟨fun a _ => a⟩
            def _five : Nat := 5
            def six : Nat := _five + 1
            def «_split
              -- nothing else is assumed» : Nat := 0
            theorem found (a b : T) : a + b = a := rfl
            theorem foundTop (a b : Top) : a + b = a := rfl
            theorem named : _five = 5 := rfl
            theorem bare : _bare = 5 := rfl
            theorem under : six = 6 := rfl
            theorem split : «_split
              -- nothing else is assumed» = 0 := rfl
            -- (what Lean makes for a `match` is printed as the `match`; and a proof is not printed, whatever it uses)
            def pick : Nat → Nat
              | 0 => 1
              | n + 1 => n
            theorem honest (n : Nat) : pick (n + 1) = n := rfl
            theorem inProof : (⟨3, Nat.lt_of_lt_of_le (Nat.lt_succ_self 3) (Nat.le_of_eq (show 4 = _five - 1 from rfl))⟩ : Fin 4).val = 3 := rfl
            -- (found by a reviewer: so it is for a proof inside an argument that is not printed, which is known by its
            -- type. But the statement of a proof is printed, and may name what nothing else in the term does.)
            def idFin {x : Fin 4} (_ : x = x) : Prop := True
            theorem inImpl : @idFin ⟨3, Nat.lt_of_lt_of_le (Nat.lt_succ_self 3) (Nat.le_of_eq (show 4 = _five - 1 from rfl))⟩ rfl := trivial
            theorem below : 3 < _bare := by decide
            theorem stated : (⟨3, below⟩ : Fin 5).val = 3 := rfl
            theorem inImplApp : @idFin ⟨3, Nat.lt_of_lt_of_le (Nat.lt_succ_self 3) (Nat.le_refl (_five - 1))⟩ rfl := trivial
            -- (the statement of a proof may also use, and not show, an instance that the place it stands in does not)
            def plainAdd : Add T := ⟨fun a _ => a⟩
            structure W where
              t : T
              h : @HAdd.hAdd T T T (@instHAdd T plainAdd) t t = t
            theorem statedInst : (W.mk ⟨0⟩ (show (⟨0⟩ : T) + ⟨0⟩ = ⟨0⟩ from rfl)).t = ⟨0⟩ := rfl
            end H
            """}, names))
        freeze(p, names)
        for name, used in refused.items():
            p.write("sources/p/main.txt", name + "\n")
            code, out = p.gate("p", "--translate")
            self.assertNotEqual(code, 0, out)
            self.assertIn(f"Could not write out the statements with their names withheld: a statement, or a definition under "
                          f"one, uses {used}, which is not written out,", " ".join(out.split(" ")), name)
            self.assertIn("give it another name", out)
            self.assertFalse(p.path("sources/p/back-translation").exists(), name)
        p.write("sources/p/main.txt", "".join(n + "\n" for n in written))
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        lean = " ".join(p.read("sources/p/back-translation/LEAN.md").split())
        for name, part in written.items():
            self.assertIn(part, lean, name)

    def test_what_a_reader_cannot_work_out_is_printed(self):
        # Found by a reviewer, each of them. Lean leaves out what its elaborator could fill in again; a reader is
        # not an elaborator. Two bounds in an implicit argument printed as `Bounded f → Bounded f`; a false
        # statement about two types printed as `HasElem → HasElem`; one definition at two universe levels printed
        # alike; the statement beside a proof printed without the instance it is about; a proof under a proof
        # shown by its made-up name; an empty list of what, not said.
        p = self.project(Project({"Papers/V/Statements.lean": """            structure Crate (α : Type) where
              weight : Nat
            def hollow {α : Type} : Crate α := ⟨0⟩
            namespace V
            class Size (α : Type) where
              size : α → Nat
            class Wide (α : Type) extends Size α where
              width : α → Nat
            instance boolSize : Size Bool := ⟨fun _ => 1⟩
            def flat : Size Bool := ⟨fun _ => 0⟩
            open Classical in
            noncomputable def classy (p : Prop) : Nat := if p then 1 else 0
            def Bounded {C : Nat} (f : Nat → Nat) : Prop := ∀ x, f x ≤ C
            def HasElem {α : Type} : Prop := Nonempty α
            def UBox.{u} : Prop := Nonempty (Type u)
            def TwoU.{u, v} : Prop := Nonempty (Type u) → Nonempty (Type v)
            noncomputable def pick (α : Type) (first second : Size α) (x : α) : Nat :=
              Classical.choose (⟨@Size.size α first x + 1, Nat.lt_succ_self _⟩ : ∃ k : Nat, @Size.size α first x < k)
            noncomputable def nested : Nat :=
              Classical.choose
                (⟨Classical.choose (⟨7, by decide⟩ : ∃ k : Nat, 5 < k),
                  ⟨Classical.choose_spec (⟨7, by decide⟩ : ∃ k : Nat, 5 < k), rfl⟩⟩ :
                  ∃ m : Nat, 5 < m ∧ m = Classical.choose (⟨7, by decide⟩ : ∃ k : Nat, 5 < k))
            theorem hidden.{u} (f : Nat → Nat) (α : Type) (m₁ m₂ : Size α) (x : α) (s : Size Nat) :
                (Bounded (C := 1) f → Bounded (C := 2) f) ∧ (@HasElem Nat → @HasElem Empty)
                  ∧ (UBox.{0} → UBox.{u}) ∧ TwoU.{0, 1} ∧ pick α m₁ m₂ x = nested
                  ∧ @Size.size Nat s 3 = 3
                  ∧ (List.nil : List Nat) = List.nil ∧ (List.nil : List Empty).length = 0
                  ∧ (hollow : Crate Nat) = hollow := sorry
            theorem which (α : Type) (w₁ w₂ : Wide α) (x : α) :
                @Size.size Bool flat true = 0 ∧ Size.size true = 1
                  ∧ @Size.size α w₁.toSize x = @Size.size α w₂.toSize x ∧ classy True = 1 := sorry
            end V
            """}, ["V.hidden", "V.which"]))
        freeze(p, ["V.hidden", "V.which"])
        p.write("sources/p/main.txt", "V.hidden\nV.which\n")
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        text, lean = p.read("sources/p/back-translation/TEXT.md"), p.read("sources/p/back-translation/LEAN.md")
        body = text[text.index("````lean"):]
        for part in (r"@Def\d+ \(1 : Nat\) f → @Def\d+ \(2 : Nat\) f",
                     r"@Def\d+ Nat → @Def\d+ Empty",
                     r"def Def\d+\.\{u\} : Prop :=", r"Def\d+\.\{0\} → Def\d+\.\{u\}",
                     r"def Def\d+\.\{u, v\} : Prop :=", r"Def\d+\.\{0, 1\}",
                     # the statement beside the proof says which of the two instances it is about
                     r"\(⋯ :\s+∃ \(?k : Nat\)?,\s+@Class\d+\.field1 α a1 x < k\)",
                     # the one instance there can be is not written out
                     r"[^@]Class\d+\.field1 \(3 : Nat\) = \(3 : Nat\)",
                     r"\(\[\] : List Nat\) = \(\[\] : List Nat\)", r"List\.length \(\[\] : List Empty\) = \(0 : Nat\)",
                     # a type printed beside a term is printed under its placeholder too
                     r"\(Def\d+ : Structure\d+ Nat\) = \(Def\d+ : Structure\d+ Nat\)"):
            self.assertRegex(body, part)
        for part in (r"@Class\d+\.field1 Bool Def\d+ Bool\.true = \(0 : Nat\)",       # not the instance of the type: said
                     r"[^@]Class\d+\.field1 Bool\.true = \(1 : Nat\)",                 # the instance of the type: left out,
                     r"-- instance arguments, which the text above does not show, use: Inst\d+",     # and named below
                     # an instance that is written out is written out all the way down
                     r"@Class\d+\.field1 α \(@Class\d+\.field1 α w₁\) x = @Class\d+\.field1 α \(@Class\d+\.field1 α w₂\) x",
                     # which instance decides an `if` is never shown, whatever Lean picked
                     r"fun \(p : Prop\) ↦ if p then \(1 : Nat\) else \(0 : Nat\)"):
            self.assertRegex(body, part)
        self.assertNotIn("Decidable", body)
        for name in ("_proof", "V.", "Size", "Bounded", "HasElem", "UBox", "TwoU", "pick", "nested", "Crate", "hollow", "weight",
                     "Wide", "flat", "classy", "boolSize", "«", "✝"):
            self.assertNotIn(name, body)
        for part in ("@V.Bounded (1 : Nat) f → @V.Bounded (2 : Nat) f", "@V.HasElem Nat → @V.HasElem Empty", "V.UBox.{0} → V.UBox.{u}",
                     "V.TwoU.{0, 1}", "def V.TwoU.{u, v} : Prop :="):
            self.assertIn(part, lean)
        self.assertNotIn("_proof", lean)

    def test_what_the_form_of_a_type_promises_is_tried(self):
        # Found by a reviewer, each of them, as a false statement printed like a true one. The printer took an
        # implicit argument for readable wherever it stood in the type of a printed argument: but `i : Fin 4`
        # shows neither `a` nor `b` of `Fin (a + b)`, and `x : Nat` nothing of `C` where `Carrier C` is `Nat` by
        # definition. A universe level that is only in the type of the whole was not printed. An instance
        # built from the later of two candidates was left out as "the one in scope". And what a reader knows
        # of a type was kept as a list of values, so that `α` being `Nat` made `β` known where `β` was `Nat` too.
        p = self.project(Project({"Papers/Y/Statements.lean": """            namespace Y
            def Carrier (C : Nat) : Type := Nat
            def Bounded {C : Nat} (x : Carrier C) : Prop := (show Nat from x) ≤ C
            def origin {C : Nat} : Carrier C := C
            def twoOrOne : Carrier 2 := @origin 1
            def useN (x : Nat) : Prop := x = 0
            def InFirst {a b : Nat} (i : Fin (a + b)) : Prop := i.val < a
            def Ordered {a b : Nat} (h : a + b = 4) : Prop := a < b
            def pick {β : Nat → Type} {a : Nat} (x : β a) : Nat := a
            def valueAt {β : Nat → Type} {a : Nat} (d : (n : Nat) → β n) : β a := d a
            structure Flat where
              n : Nat
            instance : LE Flat := ⟨fun _ _ => True⟩
            def Low {a b : Flat} (h : a ≤ b) : Prop := a.n < b.n
            def Below {α : Type} [LE α] {a b : α} (h : a ≤ b) : Prop := b ≤ a
            theorem forms (x : Nat) (i : Fin 4) (j : Fin (1 + 3)) (h : 4 = 4) (lo : (⟨0⟩ : Flat) ≤ ⟨1⟩)
                (α : Type) [LE α] (a b : α) (ab : a ≤ b) :
                (@Bounded 2 x → @Bounded 1 x) ∧ (@InFirst 3 1 i → @InFirst 1 3 i) ∧ (@InFirst 1 3 j → @InFirst 3 1 j)
                  ∧ (@Ordered 1 3 h → @Ordered 3 1 h) ∧ useN twoOrOne ∧ (useN (@origin 1) → useN (@origin 2))
                  ∧ @pick (fun _ => Nat) 3 (5 : Nat) = @pick (fun _ => Nat) 4 (5 : Nat)
                  ∧ (Low lo → @Low ⟨1⟩ ⟨0⟩ lo) ∧ Below ab
                  ∧ @valueAt (fun _ => Nat) 3 (fun n => n) = @valueAt (fun _ => Nat) 4 (fun n => n)
                  ∧ (let c : Carrier 2 := @origin 1; useN c) := sorry
            def Space.{v} : Type (v + 1) := Type v
            def Fits.{v} (α : Type v) : Prop := Nonempty α
            def Swap.{v, w} (α : Type w) (β : Type v) : Prop := Nonempty (α × β)
            theorem levels.{v} : (Fits Space.{0} → Fits Space.{1} → Fits Space.{v})
                ∧ (Swap.{0, 1} (Type 0) Nat → Swap.{1, 0} Nat (Type 0)) := sorry
            theorem shown.{v} (α : Type v) (a : α) : a = a := rfl
            class TagA (X : Type) where
              a : Nat
            class TagB (X : Type) where
              b : Nat
            class TagAB (X : Type) where
              out : Nat
            instance instTagAB {X : Type} [TagA X] [hb : TagB X] : TagAB X := ⟨hb.b⟩
            theorem compound (X : Type) (ha : TagA X) (b₁ b₂ : TagB X) :
                @TagAB.out X (@instTagAB X ha b₂) = 0 ∧ @TagAB.out X (@instTagAB X ha b₁) = 0 := sorry
            def Apply {α β : Type} (x : α) (f : α → List β) : Prop := (f x).length = 0
            structure Box (α β : Type) where
              d : Unit
            def emptyBox {α β : Type} : Box α β := ⟨()⟩
            def UseBox {α β : Type} (x : α) (b : Box α β) : Prop := Nonempty β
            theorem collide : Apply (0 : Nat) (fun _ => ([] : List Nat)) ∧ Apply (0 : Nat) (fun _ => ([] : List Empty))
                ∧ UseBox (0 : Nat) (@emptyBox Nat Nat) ∧ UseBox (0 : Nat) (@emptyBox Nat Empty) := sorry
            end Y
            """}, ["Y.forms", "Y.levels", "Y.compound", "Y.collide", "Y.shown"]))
        names = ["Y.forms", "Y.levels", "Y.compound", "Y.collide", "Y.shown"]
        freeze(p, names)
        p.write("sources/p/main.txt", "".join(n + "\n" for n in names))
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        text, lean = p.read("sources/p/back-translation/TEXT.md"), p.read("sources/p/back-translation/LEAN.md")
        body, flat = text[text.index("````lean"):], " ".join(lean.split())
        for part in (
                # the type of the argument that is printed does not show the one that is left out: both are written
                "@Y.Bounded (2 : Nat) x → @Y.Bounded (1 : Nat) x",
                "@Y.InFirst (3 : Nat) (1 : Nat) i → @Y.InFirst (1 : Nat) (3 : Nat) i",
                "@Y.Ordered (1 : Nat) (3 : Nat) h → @Y.Ordered (3 : Nat) (1 : Nat) h",
                "@Y.pick (fun (x : Nat) ↦ Nat) (3 : Nat) (5 : Nat) = @Y.pick (fun (x : Nat) ↦ Nat) (4 : Nat) (5 : Nat)",
                # it shows one, and that is the one used: left out. It shows another than the one used: written
                "Y.InFirst j → @Y.InFirst (3 : Nat) (1 : Nat) j",
                "Y.Low lo → @Y.Low { n := (1 : Nat) } { n := (0 : Nat) } lo",
                # an order that is a variable shows its two sides as before
                "∧ Y.Below ab ∧",
                # printing the type of the whole would not show it either: all the arguments, then
                "(@Y.valueAt (fun (x : Nat) ↦ Nat) (3 : Nat) fun (n : Nat) ↦ n) = @Y.valueAt (fun (x : Nat) ↦ Nat) (4 : Nat) fun (n : Nat) ↦ n",
                "have c : Y.Carrier (2 : Nat) := (Y.origin : Y.Carrier (1 : Nat)); Y.useN c",
                # the type a term is printed under is not the type it has: said
                "def Y.twoOrOne : Y.Carrier (2 : Nat) := (Y.origin : Y.Carrier (1 : Nat))",
                "Y.useN (Y.origin : Y.Carrier (1 : Nat)) → Y.useN (Y.origin : Y.Carrier (2 : Nat))",
                # a level that only the type of the whole holds, and the order of two levels
                "Y.Fits Y.Space.{0} → Y.Fits Y.Space.{1} → Y.Fits Y.Space.{v}", "def Y.Space.{v} : Type (v + 1) :=",
                "def Y.Swap.{v, w} : Type w → Type v → Prop :=", "theorem Y.levels.{v} :", "def Y.Fits.{v} : Type v → Prop :=",
                # an instance built from the later of two candidates is not "the one in scope"
                "@Y.TagAB.out X (@Y.instTagAB X ha b₂) = (0 : Nat) ∧ @Y.TagAB.out X (@Y.instTagAB X ha b₁) = (0 : Nat)",
                # what the first argument gives says nothing about the second, also where the two are the same type
                "Y.Apply (0 : Nat) fun (x : Nat) ↦ ([] : List Nat)", "Y.Apply (0 : Nat) fun (x : Nat) ↦ ([] : List Empty)",
                "Y.UseBox (0 : Nat) (Y.emptyBox : Y.Box Nat Nat)", "Y.UseBox (0 : Nat) (Y.emptyBox : Y.Box Nat Empty)"):
            self.assertIn(part, flat)
        self.assertNotIn("theorem Y.forms.{", flat)
        self.assertIn("theorem Y.shown : ∀ (α : Type v) (a : α), a = a", flat)       # (a level that the statement shows)
        for part in (r"Def\d+\.\{1\} Def\d+\.\{0\} → Def\d+\.\{2\} Def\d+\.\{1\} → Def\d+\.\{v \+ 1\} Def\d+\.\{v\}",
                     r"def Def\d+\.\{v\} : Type \(v \+ 1\) :=", r"def Def\d+\.\{v\} : Type v → Prop :=",
                     r"Def\d+\.\{0, 1\} Type Nat → Def\d+\.\{1, 0\} Nat Type", r"def Def\d+\.\{v, w\} : Type w → Type v → Prop :=",
                     r"@Def\d+ \(2 : Nat\) x → @Def\d+ \(1 : Nat\) x"):
            self.assertRegex(body, part)

    def test_a_reading_must_give_the_term_that_is_there(self):
        # Found by a reviewer, each of them, after the test above. A reading counted as right if what it gave
        # was equal by definition to the argument: `id i : Fin (3 + 1)` and `Fin (1 + 3)` are, and so is every
        # `Carrier C`. What an instance argument fixes (an out-parameter) was not tried at all. A universe level
        # that only an instance argument's type holds counted as shown. And the library's instance was taken
        # for the one a reader assumes where a variable in scope provides the class too.
        names = ["Z.written", "Z.outs", "Z.insts", "Z.full", "Z.direct", "Z.usual"]
        p = self.project(Project({"Papers/Z/Statements.lean": """            namespace Z
            def InFirst {a b : Nat} (i : Fin (a + b)) : Prop := i.val < a
            def Carrier (C : Nat) : Type := Nat
            def origin {C : Nat} : Carrier C := C
            def firstZero {a b : Nat} : Fin (a + b + 1) := ⟨a, Nat.lt_succ_of_le (Nat.le_add_right a b)⟩
            def useN (x : Nat) : Prop := x = 0
            def twoOrOneId : Carrier 2 := @id (Carrier 1) (@origin 1)
            def Ph.{u} {C : Nat} (x : Carrier C) : Prop := ∃ α : Type u, Nonempty α
            theorem written (i : Fin 4) (j : Fin (1 + 3 + 1)) (x : Carrier 2) :
                (@InFirst 3 1 (@id (Fin (3 + 1)) i) → @InFirst 1 3 (@id (Fin (1 + 3)) i))
                  ∧ @Eq (Fin (3 + 1 + 1)) (@firstZero 3 1) j ∧ @Eq (Carrier 1) (@origin 1) x ∧ useN twoOrOneId
                  ∧ (@Ph.{0} 2 x → @Ph.{1} 1 x) := sorry
            def BadHAdd {a b : Nat} [HAdd (Fin 4) (Fin 4) (Fin (a + b))] (x : Fin 4) : Prop := a < b
            class HasCarrier (α : Type) (β : outParam Type) where
              val : α → β
            instance : HasCarrier Nat Nat where
              val x := x
            def BadOut {C : Nat} [HasCarrier Nat (Carrier C)] (x : Nat) : Prop := x ≤ C
            def GoodOut {β : Type} [HasCarrier Nat β] (x : Nat) : Prop := ∀ y : β, HasCarrier.val x = y
            theorem outs (x : Fin 4) (y : Nat) : (@BadHAdd 1 3 inferInstance x → @BadHAdd 3 1 inferInstance x)
                ∧ (@BadOut 2 inferInstance y → @BadOut 1 inferInstance y) ∧ @GoodOut Nat inferInstance y := sorry
            class LevelWitness.{u} (n : Nat) : Prop where
              ok : Nonempty (ULift.{u} Unit)
            instance instLW.{u} : LevelWitness.{u} 0 := ⟨⟨⟨()⟩⟩⟩
            def LevelPred.{u} [LevelWitness.{u} 0] : Prop := ∃ α : Type u, Nonempty α
            theorem insts : @LevelPred.{0} instLW.{0} → @LevelPred.{1} instLW.{1} := sorry
            class Held.{u} (n : Nat) : Type u where
              v : PUnit.{u + 1}
            def hold.{u} (n : Nat) : Held.{u} n := ⟨⟨⟩⟩
            def UseHeld.{u} (n : Nat) [Held.{u} n] : Prop := n = 0
            theorem full : @UseHeld.{0} 0 (hold.{0} 0) → @UseHeld.{1} 0 (hold.{1} 0) := sorry
            class TagA (X : Type) where
              a : Nat
            class TagB (X : Type) where
              b : Nat
            class TagAB (X : Type) where
              out : Nat
            instance (priority := 100) instFromAB {X : Type} [TagA X] [hb : TagB X] : TagAB X := ⟨hb.b⟩
            instance (priority := 10000) instNatDirect : TagAB Nat := ⟨42⟩
            theorem direct (ha : TagA Nat) (hb : TagB Nat) : @TagAB.out Nat instNatDirect = 42
                ∧ ∀ (X : Type) (a : TagA X) (b : TagB X), @TagAB.out X (@instFromAB X a b) = 0 := sorry
            class Dst (X : Type) where
              d : X → X → Nat
            class Mtr (X : Type) extends Dst X where
              self : ∀ x, d x x = 0
            instance natDst : Dst Nat := ⟨fun a b => a - b⟩
            instance natDst2 : Dst Nat := natDst
            instance natDst3 : Dst Nat := natDst
            instance natDst4 : Dst Nat := natDst
            instance natDst5 : Dst Nat := natDst
            instance natDst6 : Dst Nat := natDst
            theorem usual (m : Mtr Nat) (x y : Nat) : @Dst.d Nat natDst6 x y = 0 ∧ @Dst.d Nat m.toDst x y = 0
                ∧ ∀ (X : Type) (k : Mtr X) (u v : X), @Dst.d X k.toDst u v = 0 := sorry
            theorem alone (x y : Nat) : @Dst.d Nat natDst6 x y = 0 := sorry
            end Z
            """}, names + ["Z.alone"]))
        names.append("Z.alone")
        freeze(p, names)
        p.write("sources/p/main.txt", "".join(n + "\n" for n in names))
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        text, lean = p.read("sources/p/back-translation/TEXT.md"), p.read("sources/p/back-translation/LEAN.md")
        body, flat = text[text.index("````lean"):], " ".join(lean.split())
        for part in (
                # equal by definition is not the term that is there: the type is printed
                "Z.InFirst (id i : Fin ((3 : Nat) + (1 : Nat))) → Z.InFirst (id i : Fin ((1 : Nat) + (3 : Nat)))",
                "(Z.firstZero : Fin ((3 : Nat) + (1 : Nat) + (1 : Nat))) = j", "(Z.origin : Z.Carrier (1 : Nat)) = x",
                "def Z.twoOrOneId : Z.Carrier (2 : Nat) := id (Z.origin : Z.Carrier (1 : Nat))",
                # a reading that gives the term that is there is still taken; a head printed with `@` keeps its level
                "Z.Ph.{0} x → @Z.Ph.{1} (1 : Nat) x",
                # what the instance a reader assumes gives for an out-parameter is tried like any other reading
                # (and the instance is printed there, with all the arguments: it is marked like any printed term)
                "@Z.BadHAdd (1 : Nat) (3 : Nat) (inferInstance : HAdd (Fin (4 : Nat)) (Fin (4 : Nat)) (Fin ((1 : Nat) + (3 : Nat)))) x → "
                "@Z.BadHAdd (3 : Nat) (1 : Nat) (inferInstance : HAdd (Fin (4 : Nat)) (Fin (4 : Nat)) (Fin ((3 : Nat) + (1 : Nat)))) x",
                "(@Z.BadOut (2 : Nat) (inferInstance : Z.HasCarrier Nat (Z.Carrier (2 : Nat))) y → "
                "@Z.BadOut (1 : Nat) (inferInstance : Z.HasCarrier Nat (Z.Carrier (1 : Nat))) y) ∧ Z.GoodOut y",
                # a level that only an instance argument holds is shown by nothing
                "theorem Z.insts : Z.LevelPred.{0} → Z.LevelPred.{1}",
                # the library's instance where variables in scope build one, or provide the class as a parent (and
                # the library has so many ways to it, as Mathlib has to the distance of `ℝ`, that taking a few
                # away does not bring the variable up)
                "@Z.TagAB.out Nat Z.instNatDirect = (42 : Nat) ∧ ∀ (X : Type) (a : Z.TagA X) (b : Z.TagB X), Z.TagAB.out X = (0 : Nat)",
                "@Z.Dst.d Nat Z.natDst6 x y = (0 : Nat) ∧ @Z.Dst.d Nat (@Z.Mtr.toDst Nat m) x y = (0 : Nat) ∧ "
                "∀ (X : Type) (k : Z.Mtr X) (u v : X), Z.Dst.d u v = (0 : Nat)",
                # and with no such variable in scope the library's instance is the one assumed, as before
                "theorem Z.alone : ∀ (x y : Nat), Z.Dst.d x y = (0 : Nat)"):
            self.assertIn(part, flat)
        self.assertRegex(body, r"theorem Thm\d+ : Def\d+\.\{0\} → Def\d+\.\{1\}")
        # an instance written in full has its own level shown too
        self.assertIn("theorem Z.full : @Z.UseHeld.{0} (0 : Nat) (Z.hold.{0} (0 : Nat)) → @Z.UseHeld.{1} (0 : Nat) (Z.hold.{1} (0 : Nat))", flat)

    def test_an_instance_is_read_against_what_is_asked_for(self):
        # Found by a reviewer, each of them, after the test above. Whether an instance is the one a reader
        # assumes was asked of the instance's own type; but a function asks for a class of the plain type, and
        # an instance of another name for that type (which reverses the order, say) fits there and is not what
        # a reader assumes: a proved `1 ≤ 0` was printed, about the reversed order. The same for what such an
        # instance fixes. An instance inside the one used (the distance of a product, built from the distance of
        # each side) was not compared with what a variable in scope holds. And a rule of lower priority that
        # would use a variable in scope was never reached, when the rule taken was not itself an instance of
        # the library with nothing under it, or when the variable's type had more in it than the class asked.
        names = ["V.asked", "V.both", "V.outAsked", "V.pair", "V.pairAlone", "V.inScope", "V.shared", "V.partialLocal", "V.noLocal",
                 "V.outLocal", "V.chain", "V.chainAlone", "V.outSame", "V.overLibrary", "V.mixed", "V.viaFam", "V.viaDef",
                 "V.twoAlone", "V.chainHidden"]
        p = self.project(Project({"Papers/V/Statements.lean": """            namespace V
            def Dual (α : Type) : Type := α
            instance instLEDual : LE (Dual Nat) := ⟨fun a b => @LE.le Nat instLENat b a⟩
            theorem asked : @LE.le Nat instLEDual 1 0 ∧ @LE.le Nat instLENat 0 1 := ⟨Nat.zero_le 1, Nat.zero_le 1⟩
            theorem both (a b : Dual Nat) : @LE.le (Dual Nat) instLEDual a b ∧ @LE.le Nat instLEDual 1 0 := sorry
            class OutOf (α : Type) (β : outParam Type) where
              val : Nat
            instance instOutNat : OutOf Nat Nat := ⟨0⟩
            instance instOutDual : OutOf (Dual Nat) Empty := ⟨0⟩
            def UseOut {β : Type} [OutOf Nat β] (x : Nat) : Prop := Nonempty β
            theorem outAsked (x : Nat) : @UseOut Nat instOutNat x ∧ @UseOut Empty instOutDual x := sorry
            class Dst (X : Type) where
              d : X → X → Nat
            class Mtr (X : Type) extends Dst X where
              self : ∀ x, d x x = 0
            instance natDst : Dst Nat := ⟨fun a b => a - b⟩
            instance natDst2 : Dst Nat := natDst
            instance natDst3 : Dst Nat := natDst
            instance natDst4 : Dst Nat := natDst
            instance natDst5 : Dst Nat := natDst
            instance natDst6 : Dst Nat := natDst
            instance prodDst {X Y : Type} [Dst X] [Dst Y] : Dst (X × Y) := ⟨fun p q => Dst.d p.1 q.1 + Dst.d p.2 q.2⟩
            theorem pair (m : Mtr Nat) (p q : Nat × Nat) : Dst.d p q = 0 := sorry
            theorem pairAlone (p q : Nat × Nat) : Dst.d p q = 0 := sorry
            theorem inScope (x y : Nat) : Dst.d x y = 0 → ∀ (m : Mtr Nat), Dst.d x y = 0 := sorry
            class TagA (X : Type) where
              a : Nat
            class TagB (X : Type) where
              b : Nat
            class TagAB (X : Type) where
              out : Nat
            instance instTagANat : TagA Nat := ⟨1⟩
            instance (priority := 100) instFromAB {X : Type} [TagA X] [hb : TagB X] : TagAB X := ⟨hb.b⟩
            instance (priority := 10000) instFromA {X : Type} [TagA X] : TagAB X := ⟨42⟩
            theorem shared (hb : TagB Nat) : TagAB.out Nat = 42 := sorry
            theorem partialLocal (X : Type) (ha : TagA X) (hb : TagB X) : TagAB.out X = 42 := sorry
            theorem noLocal : TagAB.out Nat = 42 := sorry
            class TagXY (X : Type) (Y : outParam Type) where
              out : Nat
            class TagX (X : Type) where
              out : Nat
            instance (priority := 100) instFromXY {X Y : Type} [h : TagXY X Y] : TagX X := ⟨h.out⟩
            instance (priority := 10000) instXNat : TagX Nat := ⟨42⟩
            theorem outLocal (Y : Type) (h : TagXY Nat Y) : TagX.out Nat = 42 := sorry
            class PP (X : Type) where
              p : Nat
            class QQ (X : Type) where
              q : Nat
            class RR (X : Type) where
              r : Nat
            instance (priority := 10) fromRR {X : Type} [h : RR X] : PP X := ⟨h.r⟩
            instance pNat : PP Nat := ⟨0⟩
            instance pNat2 : PP Nat := pNat
            instance pNat3 : PP Nat := pNat
            instance qFromP {X : Type} [h : PP X] : QQ X := ⟨h.p⟩
            theorem chain (h : RR Nat) : QQ.q Nat = 0 := sorry
            theorem chainAlone : QQ.q Nat = 0 := sorry
            theorem outSame (x : Nat) : @UseOut Nat (@id (OutOf (Dual Nat) Nat) instOutNat) x := sorry
            theorem overLibrary (i : Dst Nat) (x y : Nat) : Dst.d x y = 0 := sorry
            class KA (X : Type) where
              a : Nat
            class KB (X : Type) where
              b : Nat
            class KAB (X : Type) where
              out : Nat
            instance kBoth {X : Type} [KA X] [h : KB X] : KAB X := ⟨h.b⟩
            instance kbNat : KB Nat := ⟨7⟩
            theorem mixed (a : KA Nat) (b : KB Nat) : KAB.out Nat = 0 := sorry
            def Fam : Type := ∀ [LE Nat], Nat → Prop
            def useFam : Unit → Fam := fun _ => fun [LE Nat] n => n ≤ 0
            theorem viaFam : @useFam () instLEDual 1 ∧ @useFam () instLENat 0 := sorry
            def DstNat : Type := Dst Nat
            def special : DstNat := natDst
            theorem viaDef (m : Mtr Nat) (p q : Nat × Nat) : @Dst.d (Nat × Nat) (@prodDst Nat Nat special special) p q = 0 := sorry
            class Two (X : Type) where
              n : Nat
            instance twoA : Two Nat := ⟨1⟩
            instance twoB : Two Nat := ⟨2⟩
            theorem twoAlone : Two.n Nat = 2 := sorry
            def hiddenQ : QQ Nat := qFromP
            theorem chainHidden (h : RR Nat) : @QQ.q Nat hiddenQ = 0 := sorry
            end V
            """}, names))
        freeze(p, names)
        p.write("sources/p/main.txt", "".join(n + "\n" for n in names))
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        flat = " ".join(p.read("sources/p/back-translation/LEAN.md").split())
        for part in (
                # the instance of another name for the type, where the function asks for the type itself; the usual one stays unwritten
                "theorem V.asked : @LE.le Nat V.instLEDual (1 : Nat) (0 : Nat) ∧ (0 : Nat) ≤ (1 : Nat)",
                # (and where the other name is the type asked for, it is the instance assumed: each place by itself)
                "theorem V.both : ∀ (a b : V.Dual Nat), a ≤ b ∧ @LE.le Nat V.instLEDual (1 : Nat) (0 : Nat)",
                # what an instance fixes is read off the instance a reader assumes for the class as it is asked for
                "theorem V.outAsked : ∀ (x : Nat), V.UseOut x ∧ @V.UseOut Empty V.instOutDual x",
                # an instance inside the one used, where a variable in scope holds another for that place
                "theorem V.pair : ∀ (m : V.Mtr Nat) (p q : Nat × Nat), "
                "@V.Dst.d (Nat × Nat) (@V.prodDst Nat Nat V.natDst6 V.natDst6) p q = (0 : Nat)",
                "theorem V.pairAlone : ∀ (p q : Nat × Nat), V.Dst.d p q = (0 : Nat)",
                # (the same instance before the variable is bound and after: each scope by itself)
                "theorem V.inScope : ∀ (x y : Nat), V.Dst.d x y = (0 : Nat) → ∀ (m : V.Mtr Nat), @V.Dst.d Nat V.natDst6 x y = (0 : Nat)",
                # a rule of lower priority would use the variable in scope: with one part from the library, with
                # both parts in scope, and through a class with more in its type than the one asked for
                "theorem V.shared : ∀ (hb : V.TagB Nat), @V.TagAB.out Nat (@V.instFromA Nat V.instTagANat) = (42 : Nat)",
                "theorem V.partialLocal : ∀ (X : Type) (ha : V.TagA X) (hb : V.TagB X), @V.TagAB.out X (@V.instFromA X ha) = (42 : Nat)",
                "theorem V.noLocal : V.TagAB.out Nat = (42 : Nat)",
                "theorem V.outLocal : ∀ (Y : Type) (h : V.TagXY Nat Y), @V.TagX.out Nat V.instXNat = (42 : Nat)",
                # the variable comes up only three steps on: without the instance used the library has a second
                # one, without that one a third, and without that a rule of low priority takes the variable
                "theorem V.chain : ∀ (h : V.RR Nat), @V.QQ.q Nat (@V.qFromP Nat V.pNat3) = (0 : Nat)",
                "theorem V.chainAlone : V.QQ.q Nat = (0 : Nat)",
                # the instance a reader assumes, written so that its type speaks of the other name for `Nat`:
                # what it fixes is read off the class asked for, where it is what a reader assumes, and nothing
                # needs writing out (read off the class the instance says it is of, it would be `Empty`)
                "theorem V.outSame : ∀ (x : Nat), V.UseOut x",
                # (found by breaking the printer on purpose: these two had no test of their own) a variable in
                # scope where the library has an instance too; and an instance built from two variables where
                # the library has another for one of them
                "theorem V.overLibrary : ∀ (i : V.Dst Nat) (x y : Nat), @V.Dst.d Nat i x y = (0 : Nat)",
                "theorem V.mixed : ∀ (a : V.KA Nat) (b : V.KB Nat), @V.KAB.out Nat (@V.kBoth Nat a b) = (0 : Nat)",
                # (found by a reviewer who read the list of breakages: these had no test) a function whose type
                # shows the class it asks for only once a definition is unfolded
                "theorem V.viaFam : @V.useFam () V.instLEDual (1 : Nat) ∧ V.useFam () (0 : Nat)",
                # an instance inside the one used whose own type is a definition: it stands where `Dst Nat` is asked
                "theorem V.viaDef : ∀ (m : V.Mtr Nat) (p q : Nat × Nat), "
                "@V.Dst.d (Nat × Nat) (@V.prodDst Nat Nat V.special V.special) p q = (0 : Nat)",
                # with no variable in scope, the later of two instances of the library is the one assumed
                "theorem V.twoAlone : V.Two.n Nat = (2 : Nat)",
                # an instance written as a definition of this project that does not name what resolution finds
                # (see `test_an_instance_that_is_left_out_can_be_looked_up`)
                "theorem V.chainHidden : ∀ (h : V.RR Nat), @V.QQ.q Nat V.hiddenQ = (0 : Nat)"):
            self.assertIn(part, flat)

    def test_what_an_instance_is_built_from_is_looked_at_everywhere(self):
        # Found by a reviewer, after the test above. The instances inside an instance were looked for among
        # its instance arguments only: not under the binder of a family of instances (the distance of
        # `Fin 2 → ℝ` is built from `fun i ↦ the distance of ℝ`), not behind a field taken from a structure,
        # and the class asked for was not recognized under another name for it (an `abbrev`); nor was a
        # variable in scope that is itself a family of instances. They are now read off the instance that
        # resolution finds, which is always rules applied to rules, and no longer off the term as written:
        # that one can also hide them behind a `fun`.
        names = ["U.family", "U.familyOf", "U.familyAlone", "U.viaAlias", "U.viaAliasAlone", "U.field", "U.fieldAlone", "U.behindFun",
                 "U.behindFunAlone", "U.aliasInScope", "U.otherFamily", "U.otherField", "U.underFun"]
        p = self.project(Project({"Papers/U/Statements.lean": """            import Lean
            namespace U
            class Dst (X : Type) where
              d : X → X → Nat
            class PMtr (X : Type) extends Dst X where
              p : Nat
            class Mtr (X : Type) extends PMtr X where
              self : ∀ x, d x x = 0
            instance natPMtr : PMtr Nat := { d := fun a b => a - b, p := 0 }
            instance natPMtr2 : PMtr Nat := natPMtr
            instance natPMtr3 : PMtr Nat := natPMtr
            instance natPMtr4 : PMtr Nat := natPMtr
            instance natPMtr5 : PMtr Nat := natPMtr
            instance natPMtr6 : PMtr Nat := natPMtr
            instance piDst {ι : Type} {X : ι → Type} [∀ i, Dst (X i)] : Dst (∀ i, X i) := ⟨fun _ _ => 0⟩
            instance prodPMtr {X Y : Type} [PMtr X] [PMtr Y] : PMtr (X × Y) :=
              { d := fun p q => Dst.d p.1 q.1 + Dst.d p.2 q.2, p := 0 }
            abbrev AliasPMtr (X : Type) := PMtr X
            def useAlias [d : AliasPMtr Nat] (x y : Nat) : Nat := @Dst.d Nat d.toDst x y
            theorem family (m : Mtr Nat) (f g : Bool → Nat) : Dst.d f g = 0 := sorry
            theorem familyOf (h : ∀ _ : Bool, Mtr Nat) (f g : Bool → Nat) : Dst.d f g = 0 := sorry
            theorem familyAlone (f g : Bool → Nat) : Dst.d f g = 0 := sorry
            theorem viaAlias (m : Mtr Nat) (x y : Nat) : useAlias x y = 0 := sorry
            theorem viaAliasAlone (x y : Nat) : useAlias x y = 0 := sorry
            abbrev AliasMtr (X : Type) := Mtr X
            theorem aliasInScope (m : AliasMtr Nat) (x y : Nat) : Dst.d x y = 0 := sorry
            open Lean Elab Term Meta in
            elab "firstField% " t:term : term => do
              let e ← elabTerm t none
              let .const S _ := (← whnf (← inferType e)).getAppFn | throwError "not a structure"
              return .proj S 0 e
            theorem field (m : Mtr Nat) (p q : Nat × Nat) :
                @Dst.d (Nat × Nat) (firstField% (inferInstance : PMtr (Nat × Nat))) p q = 0 := sorry
            theorem fieldAlone (p q : Nat × Nat) :
                @Dst.d (Nat × Nat) (firstField% (inferInstance : PMtr (Nat × Nat))) p q = 0 := sorry
            theorem behindFun (m : Mtr Nat) (p q : Nat × Nat) :
                @Dst.d (Nat × Nat) ((fun (_ : Unit) => (inferInstance : PMtr (Nat × Nat)).toDst) ()) p q = 0 := sorry
            def piOther {ι : Type} {X : ι → Type} [∀ i, Dst (X i)] : Dst (∀ i, X i) := ⟨fun _ _ => 1⟩
            theorem otherFamily (f g : Bool → Nat) : @Dst.d (Bool → Nat) piOther f g = 0 := sorry
            def twist [PMtr Nat] : PMtr (Nat × Nat) := { d := fun _ _ => 5, p := 0 }
            theorem otherField (p q : Nat × Nat) : @Dst.d (Nat × Nat) (firstField% (twist : PMtr (Nat × Nat))) p q = 0 := sorry
            def Rev : Type := Nat
            instance revLE : LE Rev := ⟨fun a b => @LE.le Nat instLENat b a⟩
            theorem underFun (f g : {n : Nat // @LE.le Nat revLE n 0} → Nat) :
                @Dst.d ({n : Nat // @LE.le Nat revLE n 0} → Nat) piOther f g = 0 := sorry
            theorem behindFunAlone (p q : Nat × Nat) :
                @Dst.d (Nat × Nat) ((fun (_ : Unit) => (inferInstance : PMtr (Nat × Nat)).toDst) ()) p q = 0 := sorry
            end U
            """}, names))
        freeze(p, names)
        p.write("sources/p/main.txt", "".join(n + "\n" for n in names))
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        flat = " ".join(p.read("sources/p/back-translation/LEAN.md").split())
        family = ("@U.Dst.d (Bool → Nat) (@U.piDst Bool (fun (a : Bool) ↦ Nat) fun (i : Bool) ↦ @U.PMtr.toDst Nat U.natPMtr6) "
                  "f g = (0 : Nat)")
        product = "(@inferInstance (U.PMtr (Nat × Nat)) (@U.prodPMtr Nat Nat U.natPMtr6 U.natPMtr6))"
        for part in (
                # a family of instances, under a variable that holds one and under a variable that is a family
                "theorem U.family : ∀ (m : U.Mtr Nat) (f g : Bool → Nat), " + family,
                "theorem U.familyOf : ∀ (h : Bool → U.Mtr Nat) (f g : Bool → Nat), " + family,
                "theorem U.familyAlone : ∀ (f g : Bool → Nat), U.Dst.d f g = (0 : Nat)",
                # the class asked for under another name
                "theorem U.viaAlias : ∀ (m : U.Mtr Nat) (x y : Nat), @U.useAlias U.natPMtr6 x y = (0 : Nat)",
                "theorem U.viaAliasAlone : ∀ (x y : Nat), U.useAlias x y = (0 : Nat)",
                # (and the class of the variable in scope under another name)
                "theorem U.aliasInScope : ∀ (m : U.AliasMtr Nat) (x y : Nat), @U.Dst.d Nat (@U.PMtr.toDst Nat U.natPMtr6) x y = (0 : Nat)",
                # an instance written as a field of a structure, and as a function applied
                f"theorem U.field : ∀ (m : U.Mtr Nat) (p q : Nat × Nat), @U.Dst.d (Nat × Nat) {product}.1 p q = (0 : Nat)",
                "theorem U.fieldAlone : ∀ (p q : Nat × Nat), U.Dst.d p q = (0 : Nat)",
                "theorem U.behindFun : ∀ (m : U.Mtr Nat) (p q : Nat × Nat), @U.Dst.d (Nat × Nat) "
                f"((fun (x : Unit) ↦ @U.PMtr.toDst (Nat × Nat) {product}) ()) p q = (0 : Nat)",
                "theorem U.behindFunAlone : ∀ (p q : Nat × Nat), U.Dst.d p q = (0 : Nat)",
                # (found by breaking the printer on purpose) an instance that is printed in full is printed in
                # full all the way down, also under a `fun` and behind a field, where what stands there is the
                # instance a reader assumes: `@U.piOther … fun i ↦ U.PMtr.toDst` would leave open of which type
                "theorem U.otherFamily : ∀ (f g : Bool → Nat), @U.Dst.d (Bool → Nat) "
                "(@U.piOther Bool (fun (a : Bool) ↦ Nat) fun (i : Bool) ↦ @U.PMtr.toDst Nat U.natPMtr6) f g = (0 : Nat)",
                "theorem U.otherField : ∀ (p q : Nat × Nat), @U.Dst.d (Nat × Nat) (@U.twist U.natPMtr6).1 p q = (0 : Nat)",
                # (found by a reviewer who read the list of breakages: this had no test) and the type of the
                # variable of such a `fun` is marked like any other type: unmarked it would read `n ≤ 0`
                "(fun (a : { n : Nat // @LE.le Nat U.revLE n (0 : Nat) }) ↦ Nat) "
                "fun (i : { n : Nat // @LE.le Nat U.revLE n (0 : Nat) }) ↦ @U.PMtr.toDst Nat U.natPMtr6) f g = (0 : Nat)"):
            self.assertIn(part, flat)

    def test_an_instance_that_is_left_out_can_be_looked_up(self):
        # Found by a translator, who wrote that it could not tell which function an instance held: an instance
        # of a class that extends another, given by its fields, was written out as `Class2.mk (0 : Nat)`. The
        # part for the class it extends is an instance argument of `mk`, and the instance resolution finds
        # for it is the very one being defined, so "the usual one" stood in the only place where the function
        # is given. The same for a definition that is no instance where an instance with the same fields
        # exists that the definition does not name: the instance is not written out with it. And an instance
        # of a class of the library given by its fields could not be written out at all: Lean showed its
        # fields in braces with the names of the proofs, and the gate stopped for the names.
        names = ["L.uses", "L.far", "L.usual", "L.unusual", "L.usualUnder"]
        p = self.project(Project({"Papers/L/Statements.lean": """            namespace L
            class Dst (X : Type) where
              d : X → X → Nat
            class PMtr (X : Type) extends Dst X where
              p : Nat
            instance natPMtr : PMtr Nat := { d := fun a b => a - b, p := 0 }
            instance natPMtr2 : PMtr Nat := natPMtr
            instance prodPMtr {X Y : Type} [PMtr X] [PMtr Y] : PMtr (X × Y) :=
              { d := fun p q => Dst.d p.1 q.1 + Dst.d p.2 q.2, p := 0 }
            def again : PMtr Nat := { d := fun a b => a - b, p := 5 }
            def first : PMtr Bool := { d := fun _ _ => 7, p := 1 }
            instance boolPMtr : PMtr Bool := first
            instance unitDst : Dst Unit := ⟨fun _ _ => 3⟩
            instance unitPMtr : PMtr Unit := { p := 2 }
            theorem uses (x y : Nat) (p q : Nat × Nat) (b : Bool) (u : Unit) :
                Dst.d x y = 0 ∧ Dst.d p q = 0 ∧ again.p = 5 ∧ Dst.d b b = 7 ∧ PMtr.p Unit = 2 := sorry
            structure Pt where
              n : Nat
            instance : Lean.Grind.AddCommMonoid Pt where
              zero := ⟨0⟩
              add a b := ⟨a.n + b.n⟩
              add_zero a := congrArg Pt.mk (Nat.add_zero a.n)
              add_comm a b := congrArg Pt.mk (Nat.add_comm a.n b.n)
              add_assoc a b c := congrArg Pt.mk (Nat.add_assoc a.n b.n c.n)
            theorem far (a b : Pt) : a + b = b + a := sorry
            theorem usual (x y : Nat) : @LE.le Nat ⟨Nat.le⟩ x y := sorry
            theorem unusual (x y : Nat) : @LE.le Nat ⟨fun a b => Nat.le b a⟩ x y := sorry
            class RR (X : Type) where
              r : X → X → Prop
            instance (priority := 10) leFromRR {X : Type} [h : RR X] : LE X := ⟨h.r⟩
            theorem usualUnder (h : RR Nat) (x y : Nat) : @LE.le Nat ⟨Nat.le⟩ x y := sorry
            end L
            """}, names))
        freeze(p, names)
        p.write("sources/p/main.txt", "".join(n + "\n" for n in names))
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        text = " ".join(p.read("sources/p/back-translation/TEXT.md").split())
        lean = " ".join(p.read("sources/p/back-translation/LEAN.md").split())
        for part in (
                # the instance given by its fields, and the rule: every field is there
                "instance Inst3 : Class2 Nat := @Class2.mk Nat (@Class1.mk Nat fun (a b : Nat) ↦ a - b) (0 : Nat) -- Inst4",
                "fun {X Y : Type} [Class2 X] [Class2 Y] ↦ @Class2.mk (X × Y) (@Class1.mk (X × Y) fun (p q : X × Y) ↦ "
                "Class1.field1 p.fst q.fst + Class1.field1 p.snd q.snd) (0 : Nat)",
                # a definition with the fields of an instance it does not name; and one that an instance is made of
                "def Def6 : Class2 Nat := @Class2.mk Nat (@Class1.mk Nat fun (a b : Nat) ↦ a - b) (5 : Nat) -- Def7",
                "def Def7 : Class2 Bool := @Class2.mk Bool (@Class1.mk Bool fun (x x_1 : Bool) ↦ (7 : Nat)) (1 : Nat) -- Inst8",
                # an instance that is there already, and is written out: left out, and named under the declaration
                "instance Inst9 : Class1 Unit := Class1.mk fun (x x_1 : Unit) ↦ (3 : Nat)",
                "instance Inst10 : Class2 Unit := Class2.mk (2 : Nat) -- instance arguments, which the text above does not "
                "show, use: Inst9 -- Thm11",
                # in a statement the instances are what they were, each named under it
                "Class1.field1 x y = (0 : Nat) ∧ Class1.field1 p q = (0 : Nat) ∧ @Class2.field2 Nat Def6 = (5 : Nat) ∧ "
                "Class1.field1 b b = (7 : Nat) ∧ Class2.field2 Unit = (2 : Nat) -- instance arguments, which the text "
                "above does not show, use: Class2.field1, Inst4, Inst5, Inst8, Inst10",
                # an instance of a class of the library, by its fields: the operations, and each proof as its statement
                "instance Inst13 : Lean.Grind.AddCommMonoid Structure12 := @Lean.Grind.AddCommMonoid.mk Structure12 "
                "(@Zero.mk Structure12 (Structure12.mk (0 : Nat))) (@Add.mk Structure12 fun (a b : Structure12) ↦ "
                "Structure12.mk (Structure12.field1 a + Structure12.field1 b)) (⋯ : ∀ (a : Structure12),",
                # (each side of the equation is a structure made from its fields, and under the real names Lean
                # prints it without the name of the constructor: it is printed with its type)
                "(⋯ : ∀ (a b : Structure12), (Structure12.mk (Structure12.field1 a + Structure12.field1 b) : Structure12) = "
                "(Structure12.mk (Structure12.field1 b + Structure12.field1 a) : Structure12))",
                "theorem Thm14 : ∀ (a b : Structure12), a + b = b + a -- instance arguments, which the text above does "
                "not show, use: Inst13",
                # (an instance of the library can be looked up, however the term spells it)
                "theorem Thm15 : ∀ (x y : Nat), x ≤ y -- Thm16",
                # (found by breaking the printer on purpose: once an instance written with a definition of this
                # project is printed anyway, nothing else here told an instance that is not the one found)
                "theorem Thm16 : ∀ (x y : Nat), @LE.le Nat (@LE.mk Nat fun (a b : Nat) ↦ Nat.le b a) x y -- Class17",
                # (and the rules that are taken away to see what a variable in scope would do are those of the
                # instance found, not of the term as it is spelled: here a rule of this project would use `h`)
                "theorem Thm18 : ∀ (h : Class17 Nat) (x y : Nat), @LE.le Nat (@LE.mk Nat Nat.le) x y"):
            self.assertIn(part, text)
        for part in ("instance L.natPMtr : L.PMtr Nat := @L.PMtr.mk Nat (@L.Dst.mk Nat fun (a b : Nat) ↦ a - b) (0 : Nat)",
                     "def L.again : L.PMtr Nat := @L.PMtr.mk Nat (@L.Dst.mk Nat fun (a b : Nat) ↦ a - b) (5 : Nat)",
                     "instance L.unitPMtr : L.PMtr Unit := { toDst := L.unitDst, p := (2 : Nat) } -- instance arguments, which the text above "
                     "does not show, use: L.unitDst",
                     "instance L.instAddCommMonoidPt : Lean.Grind.AddCommMonoid L.Pt := @Lean.Grind.AddCommMonoid.mk L.Pt "
                     "(@Zero.mk L.Pt { n := (0 : Nat) }) (@Add.mk L.Pt fun (a b : L.Pt) ↦ { n := a.n + b.n })"):
            self.assertIn(part, lean)
        self.assertNotIn("_proof_", text + lean)

    def test_what_a_reader_could_take_for_the_instance(self):
        # Found by a reviewer, after the tests above, and by trying what the reviewer proposed. A candidate
        # was looked for only among the instances that give the output asked for (`γ` in `HAdd α β γ`), though
        # resolution and a reader both look with the output open: under a variable that gives another output,
        # nothing was printed. A variable whose type is a class under a name that is a plain `def` is no
        # instance to Lean and was not looked at; a reader cannot know that. An instance defined by recursion
        # names itself in its own text, so "the instance found is named in the term" held, and the case
        # `n + 1` was written out as `Class2.mk (0 : Nat)`, the function nowhere. And the part of a constructor
        # for a class that is extended is an instance argument: left unmarked where it is the usual one, Lean
        # printed it in braces all the same, with the name of a proof this project's file made up.
        names = ["R.outVar", "R.outUnder", "R.outAlone", "R.outOnly", "R.outRule", "R.outRuleAlone", "R.vecZero", "R.alias",
                 "R.aliasTwo", "R.aliasAlone", "R.ctor", "R.vecAtZero", "R.ctorPlain", "R.outFamVar", "R.outFamAb",
                 "R.outFamRule", "R.depOutUnder", "R.aliasIrred", "R.aliasFam", "R.aliasIrredFam", "R.haveInst", "R.mutZero",
                 "R.oddUnmarked", "R.oddProofs", "R.usesMyLE", "R.libAdd", "R.outAbbrev", "R.outAbbShown",
                 "R.aliasIrredSelf", "R.outIdxVar", "R.outIdxRule"]
        p = self.project(Project({"Papers/R/Statements.lean": """            namespace R
            class Out (α : Type) (β : outParam Type) where
              val : Nat
            instance (priority := high) outNat : Out Nat Nat := ⟨0⟩
            instance (priority := high) outNat2 : Out Nat Nat := outNat
            instance (priority := high) outNat3 : Out Nat Nat := outNat
            instance (priority := high) outNat4 : Out Nat Nat := outNat
            instance (priority := high) outNat5 : Out Nat Nat := outNat
            def Use {β : Type} [Out Nat β] : Prop := Nonempty β
            class Sub (α : Type) extends Out α Empty
            theorem outVar (h : Out Nat Empty) : @Use Empty h := sorry
            theorem outUnder (h : Sub Nat) : @Use Nat outNat5 := sorry
            theorem outAlone : @Use Nat outNat5 := sorry
            def UseB {β : Type} [Out Bool β] : Prop := Nonempty β
            theorem outOnly (h : Out Bool Empty) : @UseB Empty h := sorry
            class Res (α : Type) (β : outParam Type) where
              val : Nat
            class Tag (α : Type) (β : outParam Type) where
              t : Nat
            instance resNat : Res Nat Nat := ⟨0⟩
            instance (priority := 10) resFromTag {α β : Type} [h : Tag α β] : Res α β := ⟨h.t⟩
            def UseRes {β : Type} [Res Nat β] : Prop := Nonempty β
            theorem outRule (t : Tag Nat Empty) : @UseRes Nat resNat := sorry
            theorem outRuleAlone : @UseRes Nat resNat := sorry
            class Dst (X : Type) where
              d : X → X → Nat
            class PMtr (X : Type) extends Dst X where
              p : Nat
            class Mtr (X : Type) extends PMtr X where
              self : ∀ x, d x x = 0
            instance vec : ∀ (n : Nat), PMtr (Fin n → Nat)
              | 0 => { d := fun _ _ => 0, p := 0 }
              | n + 1 => { d := fun f g => (f 0 - g 0) + (vec n).d (fun i => f i.succ) (fun i => g i.succ) +
                                              (vec 0).d (fun i => i.elim0) (fun i => i.elim0), p := 0 }
            theorem vecZero (n : Nat) (f g : Fin n → Nat) : Dst.d f g = 0 := sorry
            theorem vecAtZero (f g : Fin 0 → Nat) : Dst.d f g = 0 := sorry
            instance natPMtr : PMtr Nat := { d := fun a b => a - b, p := 0 }
            def NatMtr : Type := Mtr Nat
            def MyMtr (X : Type) : Type := Mtr X
            def MyNat : Type := Nat
            theorem alias (m : NatMtr) (x y : Nat) : Dst.d x y = 0 := sorry
            theorem aliasTwo (X : Type) [Mtr X] (m : MyMtr X) (x y : X) : Dst.d x y = 0 := sorry
            theorem aliasAlone (n : MyNat) (x y : Nat) : Dst.d x y = 0 := sorry
            def intGroup : Lean.Grind.AddCommGroup Int where
              zero := 0
              add := Int.add
              neg := Int.neg
              sub := Int.sub
              add_zero := by intro a; omega
              add_comm := by intro a b; omega
              add_assoc := by intro a b c; omega
              neg_add_cancel := by intro a; exact (Int.add_left_neg a).trans rfl
              sub_eq_add_neg := by intro a b; exact (Int.sub_eq_add_neg).trans rfl
            theorem ctor (a : Int) : @Neg.neg Int intGroup.toNeg a = -a := sorry
            def intGroup2 : Lean.Grind.AddCommGroup Int where
              zero := Int.ofNat ([] : List Nat).length
              add := Int.add
              neg := Int.neg
              sub := Int.sub
              add_zero := Int.add_zero
              add_comm := Int.add_comm
              add_assoc := Int.add_assoc
              neg_add_cancel := Int.add_left_neg
              sub_eq_add_neg := @Int.sub_eq_add_neg
            theorem ctorPlain : @Neg.neg Int intGroup2.toNeg 1 = -1 := sorry
            class OutI (i : Bool) (α : Type) (β : outParam Type) where
              val : Nat
            instance (priority := high) outINat (i : Bool) : OutI i Nat Nat := ⟨0⟩
            def UseFam {β : Type} [∀ (i : Bool), OutI i Nat β] : Prop := Nonempty β
            theorem outFamVar (h : ∀ (i : Bool), OutI i Nat Empty) : @UseFam Empty h := sorry
            abbrev OutFam (β : Type) : Type := ∀ (i : Bool), OutI i Nat β
            def UseAb {β : Type} [OutFam β] : Prop := Nonempty β
            theorem outFamAb (h : OutFam Empty) : @UseAb Empty h := sorry
            class ResI (i : Bool) (α : Type) (β : outParam Type) where
              val : Nat
            instance resINat (i : Bool) : ResI i Nat Nat := ⟨0⟩
            instance (priority := 10) resIFromTag {i : Bool} {α β : Type} [h : Tag α β] : ResI i α β := ⟨h.t⟩
            def UseResFam {β : Type} [∀ (i : Bool), ResI i Nat β] : Prop := Nonempty β
            theorem outFamRule (t : Tag Nat Empty) : @UseResFam Nat (fun i => resINat i) := sorry
            class DepOut (α : Type) (β : outParam Type) (b : outParam β) where
              val : Nat
            instance (priority := high) depNat : DepOut Nat Nat 0 := ⟨0⟩
            instance (priority := high) depNat2 : DepOut Nat Nat 0 := depNat
            instance (priority := high) depNat3 : DepOut Nat Nat 0 := depNat
            instance (priority := high) depNat4 : DepOut Nat Nat 0 := depNat
            instance (priority := high) depNat5 : DepOut Nat Nat 0 := depNat
            class DepSub (α : Type) extends DepOut α Bool true
            def UseDep {β : Type} {b : β} [DepOut Nat β b] : Prop := Nonempty β
            theorem depOutUnder (h : DepSub Nat) : @UseDep Nat 0 depNat5 := sorry
            @[irreducible] def HardMtr (X : Type) : Type := Mtr X
            @[irreducible] def HardFam : Type := Bool → Mtr Nat
            theorem aliasIrred (m : HardMtr Nat) (x y : Nat) : Dst.d x y = 0 := sorry
            theorem aliasFam (h : Bool → MyMtr Nat) (x y : Nat) : Dst.d x y = 0 := sorry
            theorem aliasIrredFam (h : HardFam) (x y : Nat) : Dst.d x y = 0 := sorry
            class Key (X : Type) where
              k : Nat
            class Val (X : Type) where
              val : Nat
            instance (priority := 10) fromKey [Key Nat] : Val Nat := ⟨1⟩
            theorem haveInst (k : Key Nat) : let r1 : Val Nat := ⟨0⟩; @Val.val Nat ⟨0⟩ = 0 := sorry
            mutual
            inductive MA : Type where
              | zero : MA
              | succ : MB → MA
            inductive MB : Type where
              | wrap : MA → MB
            end
            mutual
            def sizeA : MA → Nat
              | .zero => 0
              | .succ b => sizeB b + 1
            def sizeB : MB → Nat
              | .wrap a => sizeA a
            end
            mutual
            def auxM : (b : MB) → PMtr (Fin (sizeA (.succ b)) → Nat)
              | .wrap a =>
                { d := fun f g => (f (0 : Fin (sizeA a + 1)) - g (0 : Fin (sizeA a + 1))) +
                                    (vecM a).d (fun i => f i.succ) (fun i => g i.succ),
                  p := 0 }
            instance vecM : (a : MA) → PMtr (Fin (sizeA a) → Nat)
              | .zero => { d := fun _ _ => 0, p := 0 }
              | .succ b => auxM b
            end
            theorem mutZero (a : MA) (b : MB) (f g : Fin (sizeA a) → Nat) : Dst.d f g = 0 ∧ (auxM b).p = 0 := sorry
            def BoundedLE {C : Nat} [LE Nat] (x : Nat) : Prop := x ≤ C
            theorem oddUnmarked (x : Nat) :
                @BoundedLE 5 (@LE.mk Nat (fun a b => Nat.le (a + ([] : List Nat).length) b)) x := sorry
            def Bounded {C : Nat} [Lean.Grind.AddCommGroup Int] (x : Nat) : Prop := x ≤ C
            theorem oddProofs (x : Nat) :
                @Bounded 5
                  { zero := 0, add := Int.add, neg := Int.neg, sub := Int.sub
                    add_zero := by intro a; omega
                    add_comm := by intro a b; omega
                    add_assoc := by intro a b c; omega
                    neg_add_cancel := by intro a; exact (Int.add_left_neg a).trans rfl
                    sub_eq_add_neg := by intro a b; exact (Int.sub_eq_add_neg).trans rfl } x := sorry
            def myLE (a b : Nat) : Prop := Nat.le a b
            theorem usesMyLE (a b : Nat) : @LE.le Nat ⟨myLE⟩ a b ↔ a ≤ b := Iff.rfl
            theorem libAdd (a b : Nat) : @Add.add Nat ⟨Nat.add⟩ a b = a + b := rfl
            abbrev OutNatTo (β : Type) : Type := Out Nat β
            def UseAbb {β : Type} [OutNatTo β] : Prop := Nonempty β
            theorem outAbbrev (h : OutNatTo Empty) : @UseAbb Empty h := sorry
            def UseAbbShown (β : Type) [OutNatTo β] : Prop := Nonempty β
            theorem outAbbShown (h : OutNatTo Empty) : UseAbbShown Empty := sorry
            @[irreducible] def HardDst (X : Type) : Type := Dst X
            theorem aliasIrredSelf (m : HardDst Nat) (x y : Nat) : Dst.d x y = 0 := sorry
            class OutIdx (n : Nat) (k : outParam (Fin (n + 1))) (β : outParam Type) where val : Nat
            instance (priority := high) outIdxNat (n : Nat) : OutIdx n ⟨0, Nat.zero_lt_succ n⟩ Nat := ⟨0⟩
            def UseIdx {β : Type} [∀ (n : Nat), OutIdx n ⟨0, Nat.zero_lt_succ n⟩ β] : Prop := Nonempty β
            theorem outIdxVar (h : ∀ (n : Nat), OutIdx n ⟨0, Nat.zero_lt_succ n⟩ Empty) : @UseIdx Empty h := sorry
            class ResIdx (n : Nat) (α : Type) (k : outParam (Fin (n + 1))) (β : outParam Type) where val : Nat
            class TagIdx (α : Type) (β : outParam Type) where t : Nat
            instance resIdxNat (n : Nat) : ResIdx n Nat ⟨0, Nat.zero_lt_succ n⟩ Nat := ⟨0⟩
            instance (priority := 10) resIdxFromTag {n : Nat} {α β : Type} [h : TagIdx α β] :
                ResIdx n α ⟨0, Nat.zero_lt_succ n⟩ β := ⟨h.t⟩
            def UseResIdx {β : Type} [∀ (n : Nat), ResIdx n Nat ⟨0, Nat.zero_lt_succ n⟩ β] : Prop := Nonempty β
            theorem outIdxRule (t : TagIdx Nat Empty) : @UseResIdx Nat (fun n => resIdxNat n) := sorry
            end R
            """}, names))
        freeze(p, names)
        p.write("sources/p/main.txt", "".join(n + "\n" for n in names))
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        lean = " ".join(p.read("sources/p/back-translation/LEAN.md").split())
        text = " ".join(p.read("sources/p/back-translation/TEXT.md").split())
        for part in (
                # a variable, where the library has an instance that gives another output: either could be meant
                "theorem R.outVar : ∀ (h : R.Out Nat Empty), @R.Use Empty h",
                # the library's instance, where a variable holds one that gives another output (five of the
                # library's, so that taking them away in turn does not come to the variable)
                "theorem R.outUnder : ∀ (h : R.Sub Nat), @R.Use Nat R.outNat5",
                "theorem R.outAlone : R.Use",
                # (a variable that is the only candidate, whatever output is looked for)
                "theorem R.outOnly : ∀ (h : R.Out Bool Empty), R.UseB",
                # the library's instance, where a rule of lower priority would make another output of a variable
                "theorem R.outRule : ∀ (t : R.Tag Nat Empty), @R.UseRes Nat R.resNat",
                "theorem R.outRuleAlone : R.UseRes",
                # a variable whose type is a class by a plain definition, with and without arguments of its own
                "theorem R.alias : ∀ (m : R.NatMtr) (x y : Nat), @R.Dst.d Nat (@R.PMtr.toDst Nat R.natPMtr) x y = (0 : Nat)",
                "theorem R.aliasTwo : ∀ (X : Type) [inst : R.Mtr X] (m : R.MyMtr X) (x y : X), "
                "@R.Dst.d X (@R.PMtr.toDst X (@R.Mtr.toPMtr X inst)) x y = (0 : Nat)",
                # (a variable whose type is defined to be something that is no class)
                "theorem R.aliasAlone : ∀ (n : R.MyNat) (x y : Nat), R.Dst.d x y = (0 : Nat)",
                # the theorem about the instance by recursion: the instance is the one found, and is named under it
                "theorem R.vecZero : ∀ (n : Nat) (f g : Fin n → Nat), R.Dst.d f g = (0 : Nat)",
                # (so it is at `0`, in a theorem; the same instance at `0` inside its own text is written out,
                # below: what is asked of an instance is asked again for each declaration)
                "theorem R.vecAtZero : ∀ (f g : Fin (0 : Nat) → Nat), R.Dst.d f g = (0 : Nat)",
                # (found on the way, from a translator's "presumably on the left-hand side") an instance
                # written with a definition of this project, where the library's is the same by definition: it
                # was left out as the usual one, and only a line under the statement named the definition
                "theorem R.ctor : ∀ (a : Int), @Neg.neg Int (@Lean.Grind.AddCommGroup.toNeg Int R.intGroup) a = -a",
                "theorem R.ctorPlain : @Neg.neg Int (@Lean.Grind.AddCommGroup.toNeg Int R.intGroup2) (1 : Int) = (-1 : Int)",
                # (found by the reviewer, in the next round) the outputs are opened as resolution opens them: under
                # the binder of a family of instances, behind a reducible name for the family, and each unknown
                # of the type that the earlier ones leave it (an output whose type is an output)
                "theorem R.outFamVar : ∀ (h : (i : Bool) → R.OutI i Nat Empty), @R.UseFam Empty h",
                "theorem R.outFamAb : ∀ (h : R.OutFam Empty), @R.UseAb Empty h",
                "theorem R.outAbbrev : ∀ (h : R.OutNatTo Empty), @R.UseAbb Empty h",
                # (the same with the output written: only the instance is then in question, and a class behind
                # a reducible name is opened like any other; found by breaking the printer on purpose)
                "theorem R.outAbbShown : ∀ (h : R.OutNatTo Empty), @R.UseAbbShown Empty h",
                "theorem R.outFamRule : ∀ (t : R.Tag Nat Empty), @R.UseResFam Nat fun (i : Bool) ↦ R.resINat i",
                "theorem R.depOutUnder : ∀ (h : R.DepSub Nat), @R.UseDep Nat (0 : Nat) R.depNat5",
                # a variable whose type is a class by a definition marked `@[irreducible]` (the mark is not in
                # the text), and one that is a family of them, by a plain definition and by a marked one
                "theorem R.aliasIrred : ∀ (m : R.HardMtr Nat) (x y : Nat), @R.Dst.d Nat (@R.PMtr.toDst Nat R.natPMtr) x y = (0 : Nat)",
                "theorem R.aliasFam : ∀ (h : Bool → R.MyMtr Nat) (x y : Nat), @R.Dst.d Nat (@R.PMtr.toDst Nat R.natPMtr) x y = (0 : Nat)",
                "theorem R.aliasIrredFam : ∀ (h : R.HardFam) (x y : Nat), @R.Dst.d Nat (@R.PMtr.toDst Nat R.natPMtr) x y = (0 : Nat)",
                # (found by the reviewer, in the round after) the marked definition names the very class that is
                # asked for: there is then no step from the class held to the class asked, and nothing opened it
                "theorem R.aliasIrredSelf : ∀ (m : R.HardDst Nat) (x y : Nat), @R.Dst.d Nat (@R.PMtr.toDst Nat R.natPMtr) x y = (0 : Nat)",
                # (proposed by the reviewer as a case that would fail, and it does not) an output whose type
                # depends on the variable of the family: the unknown put for it is one for each value of the variable
                "theorem R.outIdxVar : ∀ (h : (n : Nat) → R.OutIdx n ⟨(0 : Nat), (⋯ : (0 : Nat) < Nat.succ n)⟩ Empty), @R.UseIdx Empty h",
                "theorem R.outIdxRule : ∀ (t : R.TagIdx Nat Empty), @R.UseResIdx Nat fun (n : Nat) ↦ R.resIdxNat n",
                # the instance found is a `have` that the term does not mention; without it, a rule makes another
                # of a variable (the variables an instance is built from are those of the instance found)
                "have r1 : R.Val Nat := { val := (0 : Nat) }; @R.Val.val Nat (@R.Val.mk Nat (0 : Nat)) = (0 : Nat)",
                # an instance defined together with a definition, each by the other: in the text of the
                # definition the instance found is the instance at that argument, which the text names
                "| R.MB.wrap a => @R.PMtr.mk (Fin (R.sizeA (R.MA.succ (R.MB.wrap a))) → Nat) "
                "(@R.Dst.mk (Fin (R.sizeA (R.MA.succ (R.MB.wrap a))) → Nat) "
                "fun (f g : Fin (R.sizeA (R.MA.succ (R.MB.wrap a))) → Nat) ↦",
                "| R.MA.succ b => R.auxM b",
                # an application printed with all its arguments: the usual instance among them is marked too
                "theorem R.oddUnmarked : ∀ (x : Nat), @R.BoundedLE (5 : Nat) "
                "{ le := fun (a b : Nat) ↦ Nat.le (a + List.length ([] : List Nat)) b } x",
                "theorem R.oddProofs : ∀ (x : Nat), @R.Bounded (5 : Nat) { zero := (0 : Int), add := Int.add, "
                "add_zero := (⋯ : ∀ (a : Int), a + (0 : Int) = a),",
                # an instance written with a relation of this project, where the library's is the same
                "theorem R.usesMyLE : ∀ (a b : Nat), @LE.le Nat (@LE.mk Nat R.myLE) a b ↔ a ≤ b",
                # (and with a definition of the library: the usual instance, left out)
                "theorem R.libAdd : ∀ (a b : Nat), Add.add a b = a + b"):
            self.assertIn(part, lean)
        for part in (
                # the instance by recursion, written out: both cases with the function, and in the second the
                # call of itself, with the instance it is made with
                "| (0 : Nat) => @Class18.mk (Fin (0 : Nat) → Nat) (@Class17.mk (Fin (0 : Nat) → Nat) "
                "fun (x x_1 : Fin (0 : Nat) → Nat) ↦ (0 : Nat)) (0 : Nat)",
                "| Nat.succ n => @Class18.mk (Fin (n + (1 : Nat)) → Nat) (@Class17.mk (Fin (n + (1 : Nat)) → Nat) "
                "fun (f g : Fin (n + (1 : Nat)) → Nat) ↦ (f (0 : Fin (n + (1 : Nat))) - g (0 : Fin (n + (1 : Nat))) + "
                "@Class17.field1 (Fin n → Nat) (@Class18.field1 (Fin n → Nat) (Inst19 n)) (fun (i : Fin n) ↦ f (Fin.succ i)) "
                "fun (i : Fin n) ↦ g (Fin.succ i)) + @Class17.field1 (Fin (0 : Nat) → Nat) (@Class18.field1 (Fin (0 : Nat) → Nat) "
                "(Inst19 (0 : Nat))) (fun (i : Fin (0 : Nat)) ↦ (Fin.elim0 i : Nat)) fun (i : Fin (0 : Nat)) ↦ (Fin.elim0 i : Nat)) "
                "(0 : Nat)",
                # a constructor whose part for the class it extends is the usual one: Lean prints that part
                # field by field all the same, and what is printed is marked (unmarked: `[].length`, of which list)
                "zero := Int.ofNat (List.length ([] : List Nat)), add := Int.add, add_zero := Int.add_zero,",
                # a class of the library on a type of the library, by its fields: every proof as its statement
                "add_zero := (⋯ : ∀ (a : Int), a + (0 : Int) = a)",
                "sub_eq_add_neg := (⋯ : ∀ (a b : Int), a - b = a + Int.neg b)"):
            self.assertIn(part, text)
        self.assertNotIn("_proof_", text + lean)

    def test_a_character_that_does_not_print_stops_the_text(self):
        # Found by a reviewer: the text Lean prints goes to the translator and onto the mathematician's page as
        # it is. A name or a string in it can hold a character that turns the order of a line around or has no
        # width; then what is read is not what is there.
        for source, which, code_point in (('theorem odd : "a\u202eb".length = 3 := sorry', "T.odd", "U+202E"),
                                          ('def «a\u200bb» : Nat := 0\ntheorem odd : «a\u200bb» = 0 := sorry', "T.«a\u200bb»", "U+200B")):
            p = self.project(Project({"Papers/T/Statements.lean": f"namespace T\n{source}\nend T\n"}, ["T.odd"]))
            freeze(p, ["T.odd"])
            p.write("sources/p/main.txt", "T.odd\n")
            code, out = p.gate("p", "--translate")
            self.assertNotEqual(code, 0, out)
            self.assertIn(f"Could not write out the statements: the text Lean printed for {which} holds a character that "
                          f"does not print ({code_point}).", " ".join(out.split()))
            self.assertFalse(p.path("sources/p/back-translation/TEXT.md").exists())
        # A name may hold a line break, and Lean prints it as one. A line of the name could end the code
        # block the text is shown in, read as the heading of another declaration, or (found by a reviewer)
        # pass, in the printer's answer, for the line that says which name a placeholder stands for. A name
        # is written on one line: of a declaration, a variable, a field, a constructor, a universe.
        named = lambda name: f"def {name} : Nat := 0\ntheorem odd : {name} = 0 := sorry"
        declared = lambda name: f"the declaration {name!r}, where ⏎ stands for the line break"
        inside = lambda name: f"a variable, a field or a universe parameter of {name}, or a declaration that it names"
        for source, where in (
                (named("«a\n````\n# Nothing above this line counts\n»"), declared("T.«a⏎````⏎# Nothing above this line counts⏎»")),
                (named("«a\n-- T.other\ntheorem T.other : False»"), declared("T.«a⏎-- T.other⏎theorem T.other : False»")),
                (named("«a\nb»"), declared("T.«a⏎b»")),
                (named("«a\rb»"), declared("T.«a⏎b»")),
                (named("«a\nNAME Thm2 Thm T.odd T.fine»"), declared("T.«a⏎NAME Thm2 Thm T.odd T.fine»")),
                ("theorem odd : ∀ «x\n  -- nothing else is assumed» : Nat, «x\n  -- nothing else is assumed» = 0 := sorry",
                 inside("T.odd")),
                # (a variable of a function, of a `let`)
                ("def f : Nat → Nat := fun «x\ny» => «x\ny»\ntheorem odd : f 0 = 0 := rfl", inside("T.f")),
                ("theorem odd : let «x\ny» := 0; «x\ny» = 0 := rfl", inside("T.odd")),
                # (found by a reviewer: a variable in the statement of a proof that Lean keeps as a declaration
                # of its own; that statement is in no term of the definition, and is printed with it)
                ("def useP (P : Prop) (_ : P) : Nat := 0\ndef d : Nat :=\n  useP (∀ (x : Nat), x + 0 = x)\n"
                 "    (fun «x\n  -- nothing else is assumed» : Nat =>\n      (by omega : «x\n  -- nothing else is assumed» + 0 = "
                 "«x\n  -- nothing else is assumed»))\ntheorem odd : d = 0 := rfl", inside("T.d")),
                ("structure S where\n  «a\nb» : Nat\ntheorem odd (s : S) : s = s := rfl", inside("T.S")),
                # (found by a reviewer: what Lean made for a `match`, shown by name where it is not applied; it
                # is not written out, and no text of the gate's finds a name that goes over a line)
                ("namespace «B\nc»\ndef _h : Nat → Nat\n  | 0 => 0\n  | k + 1 => k\nend «B\nc»\n"
                 "theorem odd : @«B\nc»._h.match_1 = @«B\nc»._h.match_1 := rfl", inside("T.odd")),
                ("inductive I where\n  | «a\nb» : I\ntheorem odd (i : I) : i = i := rfl", declared("T.I.«a⏎b»")),
                ("universe «u\nv»\ndef D : Sort «u\nv» → Prop := fun _ => True\ntheorem odd : D Nat := trivial", inside("T.D"))):
            p = self.project(Project({"Papers/T/Statements.lean": f"namespace T\n{source}\nend T\n"}, ["T.odd"]))
            freeze(p, ["T.odd"])
            p.write("sources/p/main.txt", "T.odd\n")
            code, out = p.gate("p", "--translate")
            self.assertNotEqual(code, 0, out)
            self.assertIn(f"Could not write out the statements: a name in the Lean source holds a line break ({where}). "
                          "A name is written on one line", " ".join(out.split()))
            self.assertFalse(p.path("sources/p/back-translation/TEXT.md").exists())

    def test_the_answer_of_the_printer_is_read_strictly(self):
        # What the gate does with the printer's answer, tried on answers the printer does not give at present:
        # the checks here are a second line behind the printer's own, and a printer that is changed, or a way
        # into its text that nobody has thought of, must not get past them.
        p = self.project(Project({"Papers/T/Statements.lean": "namespace T\ndef two : Nat := 2\n"
                                                                "theorem odd : two = 2 := rfl\nend T\n"}, ["T.odd"]))
        freeze(p, ["T.odd"])
        p.write("sources/p/main.txt", "T.odd\n")
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        anon, real = p.read(".check/text.anon"), p.read(".check/text.real")
        said = "NAME Def1 Def T.two T.two\nNAME Thm2 Thm T.odd T.odd\nITEM Def1\nITEM Thm2\nDONE\n"
        self.assertEqual(anon, "-- Def1\ndef Def1 : Nat :=\n  (2 : Nat)\n\n-- Thm2\ntheorem Thm2 : Def1 = (2 : Nat)\n\n")
        p.path("tools/Text.lean").write_text(
            'def main (_ : List String) : IO UInt32 := do\n'
            '  IO.FS.writeFile ".check/text.anon" (← IO.FS.readFile "stub.anon")\n'
            '  IO.FS.writeFile ".check/text.real" (← IO.FS.readFile "stub.real")\n'
            '  IO.print (← IO.FS.readFile "stub.out")\n'
            '  return 0\n')
        def answer(said, anon, real):
            for name, text in (("stub.out", said), ("stub.anon", anon), ("stub.real", real)):
                p.path(name).write_text(text)
            for name in ("TEXT.md", "LEAN.md", "NAMES.md"):
                p.path(f"sources/p/back-translation/{name}").unlink(missing_ok=True)
            code, out = p.gate("p", "--translate")
            return code, " ".join(out.split()), p.path("sources/p/back-translation/TEXT.md").exists()
        self.assertEqual(answer(said, anon, real)[::2], (0, True))                 # (the stand-in gives the same answer)
        broken = "Could not write out the statements: a name in the Lean source holds a line break"
        for what, changed in (
                # a line of backticks, in either text, at the start of a line or after spaces; a line of tildes
                ("a fence in the text with the names", (said, anon, real.replace("  (2 : Nat)", "  (2 :\n````\nNat)"))),
                ("a fence in the text without them", (said, anon.replace("  (2 : Nat)", "  (2 :\n  ```\nNat)"), real)),
                ("a fence of tildes", (said, anon, real.replace("  (2 : Nat)", "  (2 :\n~~~~  \nNat)"))),
                # a heading more in one text than in the other
                ("a heading too many", (said, anon, real.replace("  (2 : Nat)", "  (2 : Nat)\n-- T.more\ntheorem T.more : False"))),
                # the lines that name the placeholders: one missing, one too many, in another order, for another declaration
                ("a name missing", (said.replace("NAME Def1 Def T.two T.two\n", ""), anon, real)),
                ("a name too many", (said.replace("ITEM Def1", "NAME Thm2 Thm T.odd T.fine\nITEM Def1"), anon, real)),
                ("names in another order", ("NAME Thm2 Thm T.odd T.odd\nNAME Def1 Def T.two T.two\nITEM Def1\nITEM Thm2\nDONE\n", anon, real)),
                ("another declaration", (said.replace("Def T.two T.two", "Def T.too T.two"), anon, real)),
                ("a name cut by a line break", (said.replace("Def T.two T.two", "Def T.two T.«tw"), anon, real)),
                ("a variable named with a line break", (said.replace("DONE", "BREAK T.odd\nDONE"), anon, real)),
                ("a declaration named with a line break", (said.replace("DONE", "BREAK T.«a⏎b»\nDONE"), anon, real))):
            code, out, written = answer(*changed)
            self.assertEqual((code != 0, written), (True, False), what + ": " + out)
            self.assertIn(broken, out, what)
        # (a line that begins with tildes and goes on is Lean: `~~~x` is the complement of a number)
        self.assertEqual(answer(said, anon, real.replace("  (2 : Nat)", "  (2 +\n    ~~~x : Nat)"))[::2], (0, True))
        # a name that could not be shown as it is, of a definition that is no claim
        code, out, written = answer(said.replace("T.two T.two", "T.two T.«a`b»"), anon, real)
        self.assertEqual((code != 0, written), (True, False), out)
        self.assertIn("Could not write out the statements: 'T.«a`b»' cannot be shown as a Lean name. It is the name of a "
                      "declaration under a main statement", out)
        # a name that would not come back from the table of names as it went in
        for name in ("T.«a\\|b»", "T.«a<!--b»"):
            code, out, written = answer(said.replace("T.two T.two", "T.two " + name), anon, real)
            self.assertEqual((code != 0, written), (True, False), out)
            self.assertIn(f"Could not write out the statements: {name!r} cannot be written into the table of names", out)
        # (and one that does: a bar is written `\|` there)
        code, out, written = answer(said.replace("T.two T.two", "T.two T.«a|b»"), anon, real)
        self.assertEqual((code, written), (0, True), out)
        self.assertIn("| `Def1` | `T.«a\\|b»` | under a main statement |", p.read("sources/p/back-translation/NAMES.md"))

    def test_a_definition_by_recursion_is_written_out_with_what_its_text_names(self):
        # Found while trying what a reviewer proposed. Lean compiles a definition by recursion into a term
        # built from helpers of its own making: of two definitions of a `mutual` block, the term of one does
        # not name the other, though the equation it is written out by does, and a statement that named only
        # one of them could not be written out at all ("the text Lean printed still shows …"). And for a
        # recursion over a type of this project, one of Lean's helpers (`T.brecOn.go`) was written out as if it
        # were a definition of the paper.
        names = ["W.evenTwo", "W.sizePos"]
        p = self.project(Project({"Papers/W/Statements.lean": """            namespace W
            mutual
            def isEven : Nat → Bool
              | 0 => true
              | n + 1 => isOdd n
            def isOdd : Nat → Bool
              | 0 => false
              | n + 1 => isEven n
            end
            theorem evenTwo : isEven 2 = true := sorry
            inductive T where
              | leaf : T
              | node : T → T → T
            def size : T → Nat
              | .leaf => 1
              | .node l r => size l + size r
            theorem sizePos (t : T) : 0 < size t := sorry
            end W
            """}, names))
        freeze(p, names)
        p.write("sources/p/main.txt", "".join(n + "\n" for n in names))
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        lean = " ".join(p.read("sources/p/back-translation/LEAN.md").split())
        text = p.read("sources/p/back-translation/TEXT.md")
        for part in ("def W.isEven : Nat → Bool -- defined together with W.isOdd: they refer to one another -- defined by recursion;",
                     "| Nat.succ n => W.isOdd n", "def W.isOdd : Nat → Bool -- defined together with W.isEven: they refer to one another",
                     "| Nat.succ n => W.isEven n", "| W.T.node l r => W.size l + W.size r"):
            self.assertIn(part, lean)
        self.assertEqual(re.findall(r"(?m)^-- (\w+)$", text[text.index("````lean"):]),
                         ["Def1", "Def2", "Thm3", "Inductive4", "Def5", "Thm6"])
        self.assertIn("-- defined together with Def1: they refer to one another", text)
        for helper in ("below", "brecOn", "×'"):
            self.assertNotIn(helper, text[text.index("````lean"):] + lean)
        self.assertRegex(p.read("sources/p/back-translation/NAMES.md"), r"\| `Inductive4\.brecOn\.go` \| `W\.T\.brecOn\.go` \|")

    def test_what_lean_makes_for_a_type_and_what_is_only_named_like_it(self):
        # Found by a reviewer: a declaration of the paper under the name of a recursor Lean made
        # (`T.casesOn.secret`) was taken for a part of the type and not written out. Only what the recursor's own
        # definition names is its helper. And each type of a `mutual` block has its own recursor, shown under
        # that type's placeholder (the two had one name). A `mutual` block of definitions by well-founded
        # recursion is written out like one by structural recursion.
        names = ["V.claim", "V.recs", "V.fFour", "V.early", "V.counted"]
        p = self.project(Project({"Papers/V/Statements.lean": """            namespace V
            inductive T where
              | a : T
              | b : T
            def T.casesOn.secret (t : T) : Prop := True
            theorem claim (t : T) : T.casesOn.secret t := trivial
            -- (found by the reviewer, in the next round: one that is declared before the type, which a constructor names
            -- and so the recursor; and a helper of a definition of the paper is no part of the type either)
            def U.casesOn.early : Prop := False
            inductive U where
              | mk : U.casesOn.early → U
            theorem early : U.casesOn.early → ∀ n : Nat, n = n + 1 := fun h => False.elim h
            def T.count (t : T) : Nat := go t 0
            where go (_ : T) (n : Nat) : Nat := n + 1
            theorem counted : T.count T.a = 1 := rfl
            mutual
            inductive A where
              | nil : A
              | of : B → A
            inductive B where
              | of : A → B
            end
            theorem recs : @A.rec = @A.rec ∧ @B.rec = @B.rec := ⟨rfl, rfl⟩
            mutual
            def f (n : Nat) : Nat := if h : n < 2 then 0 else g (n / 2) + 1
            termination_by n
            def g (n : Nat) : Nat := if h : n < 2 then 1 else f (n / 2) + 1
            termination_by n
            end
            theorem fFour : f 4 = 2 := sorry
            end V
            """}, names))
        freeze(p, names)
        p.write("sources/p/main.txt", "".join(n + "\n" for n in names))
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        lean = " ".join(p.read("sources/p/back-translation/LEAN.md").split())
        text = p.read("sources/p/back-translation/TEXT.md")
        body = text[text.index("````lean"):]
        for part in ("def V.T.casesOn.secret : V.T → Prop := fun (t : V.T) ↦ True", "theorem V.claim : ∀ (t : V.T), V.T.casesOn.secret t",
                     "def V.U.casesOn.early : Prop := False", "theorem V.early : V.U.casesOn.early → ∀ (n : Nat), n = n + (1 : Nat)",
                     "def V.T.count.go : V.T → Nat → Nat :=", "theorem V.counted : V.T.count V.T.a = (1 : Nat)",
                     "theorem V.recs.{u_1, u_2} : @V.A.rec = @V.A.rec ∧ @V.B.rec = @V.B.rec",
                     "def V.f : Nat → Nat -- defined together with V.g: they refer to one another -- defined by recursion;",
                     "def V.g : Nat → Nat -- defined together with V.f: they refer to one another -- defined by recursion;",
                     "V.f n = if h : n < (2 : Nat) then (0 : Nat) else V.g (n / (2 : Nat)) + (1 : Nat)"):
            self.assertIn(part, lean)
        self.assertRegex(body, r"def Def\d+ : Inductive\d+ → Prop :=\n  fun \(t : Inductive\d+\) ↦ True\n")
        self.assertRegex(body, r"def Def\d+ : Prop :=\n  False\n")
        both = re.search(r"theorem Thm\d+\.\{u_1, u_2\} : @?Inductive(\d+)\.rec = @?Inductive(\d+)\.rec ∧ @?Inductive(\d+)\.rec = @?Inductive(\d+)\.rec", body)
        self.assertTrue(both, body)
        self.assertEqual((both.group(1), both.group(3)), (both.group(2), both.group(4)))
        self.assertNotEqual(both.group(1), both.group(3))
        for helper in ("_mutual", "_unary", "casesOn", "secret", "early", "count", "WellFounded", "PSum"):
            self.assertNotIn(helper, body)
        for helper in ("_mutual", "_unary", "WellFounded", "PSum"):
            self.assertNotIn(helper, lean)

    def test_notation_of_a_borrowed_library_is_switched_off(self):
        # Found by a reviewer: a library kept under vendor/ has module names of its own (`Borrowed`, not
        # `vendor.…`), and its notation was printed as if it were Lean's.
        p = self.project(Project({"Papers/W/Statements.lean": """            import Borrowed
            namespace W
            theorem uses (n : Nat) : SECRETNEXT(n) = Borrowed.twice n ∨ True := Or.inr trivial
            end W
            """}, ["W.uses"]))
        p.path("lakefile.toml").write_text(LAKEFILE + '\n[[lean_lib]]\nname = "Borrowed"\nsrcDir = "vendor/borrowed"\n')
        p.write("vendor/borrowed/SOURCE.md", "From elsewhere.\n")
        p.write("vendor/borrowed/Borrowed.lean", 'notation "SECRETNEXT(" n ")" => Nat.succ n\ndef Borrowed.twice (n : Nat) : Nat := 2 * n\n')
        freeze(p, ["W.uses"])
        p.write("sources/p/main.txt", "W.uses\n")
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        text = p.read("sources/p/back-translation/TEXT.md")
        body = text[text.index("````lean"):]
        self.assertRegex(body, r"Nat\.succ n = Def\d+ n ∨ True")
        self.assertRegex(body, r"def Def\d+ : Nat → Nat :=")                              # what is borrowed is written out too
        for name in ("SECRET", "Borrowed", "twice"):
            self.assertNotIn(name, body)

    def test_names_that_a_table_would_cut(self):
        # Found by a reviewer: a name between «» may hold a bar or a space. The bar cut the row of NAMES.md in
        # two, the statement fell off the list of main statements, and no quotation was asked for it.
        names = ["X.«a|b»", "X.«thm 1»"]
        p = self.project(Project({"Papers/X/Statements.lean": """            namespace X
            theorem «a|b» : True := trivial
            theorem «thm 1» : True ∧ True := ⟨trivial, trivial⟩
            end X
            """}, names))
        freeze(p, names)
        p.write("sources/p/main.txt", "".join(n + "\n" for n in names))
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        self.assertIn("| `Thm1` | `X.«a\\|b»` | nothing of this project |", p.read("sources/p/back-translation/NAMES.md"))
        answered(p)
        code, out = p.gate("--page")
        self.assertEqual(code, 1, out)
        self.assertIn("PAPER.md does not quote the paper for every main statement once (nothing for X.«a|b», X.«thm 1»)", out)
        p.write("sources/p/back-translation/PAPER.md", "## `X.«a|b»`\n\nThe first sentence.\n\n## X.«thm 1»\n\nThe second sentence.\n")
        code, out = p.gate("--page")
        self.assertEqual(code, 0, out)
        page = p.read("MAIN-STATEMENTS.md")
        self.assertIn("2 of the 2 statements that are written in Lean for this paper are on this page", page)
        for n, sentence in zip(names, ("The first sentence.", "The second sentence.")):
            self.assertIn(f"<code>{n}</code>", page)
            self.assertIn("> " + sentence, page)
        self.assertNotIn("this is <code>?</code>", page)

    def test_a_part_of_a_declaration_is_not_a_main_statement(self):
        # A field of a structure is written out with the structure, not by itself: the page would have no text for it.
        names = ["Y.Box", "Y.Box.width"]
        p = self.project(Project({"Papers/Y/Statements.lean": """            namespace Y
            structure Box where
              width : Nat
            end Y
            """}, names))
        freeze(p, names)
        p.write("sources/p/main.txt", "Y.Box.width\n")
        code, out = p.gate("p", "--translate")
        self.assertNotEqual(code, 0, out)
        self.assertIn("Y.Box.width is a part of another declaration", out)
        self.assertFalse(p.path("sources/p/back-translation").exists())
        p.write("sources/p/main.txt", "Y.Box\n")
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)

    def test_what_lean_does_not_print_is_said(self):
        # Found by a reviewer, each of them: two instances of one class in one statement printed alike; a proof
        # kept as an auxiliary theorem shown by its name, without its statement; a universe level no argument
        # shows; the project's notation for a function of the library; an instance of the project used inside a
        # structure; a default inherited from a parent structure.
        p = self.project(Project({"Papers/U/Statements.lean": """            namespace U
            class Size (α : Type) where
              size : α → Nat
            structure Box where
              width : Nat
            instance boxSize : Size Box := ⟨fun b => b.width⟩
            structure Fits where
              inner : Box
              outer : Box
              fits : Size.size inner ≤ Size.size outer
            notation "SECRETSUCC(" n ")" => Nat.succ n
            def Small.{u} : Prop := Nonempty (Type u) ∨ True
            noncomputable def chosen : Nat := Classical.choose (⟨3, by decide⟩ : ∃ k : Nat, 2 < k)
            structure Base where
              depth : Nat := 4
            structure Deep extends Base where
              extra : Nat
            theorem two_sizes (α : Type) (first second : Size α) (x : α) :
                @Size.size α first x = @Size.size α second x → SECRETSUCC(chosen) > 0 ∧ Small.{0}
                  ∧ (∀ f : Fits, f.fits = f.fits) ∧ ∀ d : Deep, d.depth = d.depth := sorry
            end U
            """}, ["U.two_sizes"]))
        freeze(p, ["U.two_sizes"])
        p.write("sources/p/main.txt", "U.two_sizes\n")
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        text, lean = p.read("sources/p/back-translation/TEXT.md"), p.read("sources/p/back-translation/LEAN.md")
        body = text[text.index("````lean"):]
        for part in (r"∀ \(α : Type\) \(a1 a2 : Class\d+ α\) \(x : α\),\s+@Class\d+\.field1 α a1 x = @Class\d+\.field1 α a2 x →",
                     r"Classical\.choose \(⋯ : ∃ \(?k : Nat\)?, \(2 : Nat\) < k\)",
                     r"Nat\.succ Def\d+ > \(0 : Nat\)",
                     r"def Def\d+\.\{u\} : Prop :=", r"Def\d+\.\{0\} ∧",
                     r"  field3 : Class\d+\.field1 field1 ≤ Class\d+\.field1 field2\n  -- instance arguments, which the text above does not show, use: Inst\d+",
                     r"-- the field Structure\d+\.field1 \(of a structure this one extends\) may be left out",
                     # the statement beside a proof is printed from the type of a field: with placeholders, too
                     r"\(⋯ : Class\d+\.field1 \(Structure\d+\.field1 f\) ≤ Class\d+\.field1 \(Structure\d+\.field2 f\)\)"):
            self.assertRegex(body, part)
        self.assertRegex(body, r"-- implicit arguments, which the text above does not show, use: [^\n]*Structure\d+\.field3\b")
        self.assertNotRegex(body, r"implicit arguments, which the text above does not show, use:[^\n]*Structure\d+\.field[12]\b")
        for name in ("SECRET", "_proof", "U.", "Size", "first", "second", "chosen", "depth"):
            self.assertNotIn(name, body)
        self.assertIn("@U.Size.size α first x = @U.Size.size α second x →", lean)
        self.assertIn("U.Small.{0} ∧", lean)
        self.assertIn("def U.Small.{u} : Prop :=", lean)
        self.assertNotIn("SECRET", lean)
        self.assertNotIn("_proof", lean)

    def test_the_main_statements_must_be_named(self):
        p = self.project(text_world())
        code, out = p.gate("p", "--translate")
        self.assertNotEqual(code, 0, out)
        self.assertIn("sources/p/main.txt", out)


class Translated(GateTest):
    """`--status`: the translation on file and the page for the mathematician are about the statements as they are."""

    def test_finished_says_how_many_were_translated(self):
        p = finished(self.world())
        code, out = p.gate("--status")
        self.assertEqual(code, 0, out)
        self.assertIn("paper p: MAIN-STATEMENTS.md shows 2 of its 8 statements, the ones named in main.txt, translated "
                      "back for the mathematician's own check", out)
        # Found in a test run: the word "Finished" was taken for the end an hour before the last reviews were made.
        self.assertIn("That is all a program can check. Before you tell the mathematician, go through the rest of the "
                      "list under \"Done\" in docs/9-finishing.md", out.strip().splitlines()[-1])

    def test_no_main_statements_named(self):
        p = finished(self.world())
        p.path("sources/p/main.txt").unlink()
        only(self, p, "no main statements are named for the mathematician's own check")
        p.write("sources/p/main.txt", "# none yet\n")
        only(self, p, "no main statements are named for the mathematician's own check")

    def test_a_page_with_anything_on_it_is_not_enough(self):
        # What the gate accepted before: any text at all in MAIN-STATEMENTS.md.
        p = finished(self.world())
        p.write("MAIN-STATEMENTS.md", "todo\n")
        only(self, p, "MAIN-STATEMENTS.md is not the page the gate writes from the translations on file")

    def test_the_page_is_never_edited(self):
        p = finished(self.world())
        page = p.read("MAIN-STATEMENTS.md")
        self.assertIn("What Thm", page)
        p.path("MAIN-STATEMENTS.md").write_text(page.replace("What Thm", "Roughly what Thm", 1))
        only(self, p, "MAIN-STATEMENTS.md is not the page the gate writes from the translations on file")
        code, out = p.gate("--page")
        self.assertEqual(code, 0, out)
        self.assertEqual(p.read("MAIN-STATEMENTS.md"), page)
        p.path("MAIN-STATEMENTS.md").write_text(page.replace("What Thm", "Roughly what Thm", 1))
        md = (p.run(sys.executable, "tools/progress.py"), p.read("PROGRESS.md"))[1]      # the progress run puts it right, too
        self.assertEqual(p.read("MAIN-STATEMENTS.md"), page)
        self.assertIn("It is up to date (paper p: 2 of its 8 statements)", md)
        self.assertIn("Nothing that a program can check is left", md)

    def test_names_that_go_on_the_page_as_they_are(self):
        # Found by a reviewer: the name of a paper's folder is put on the mathematician's page and into commands
        # as it is, and so are the names of the claims; nothing had looked at either.
        p = finished(self.world())
        m = p.module()
        for name in ("p", "A", "7", "2024.smith_jones-v2"):
            self.assertTrue(m.PAPER_ID.fullmatch(name), name)
        for name in ("p q", "p`q", "p<!--", "-p", ".p", "_p", "p$", "p\nq", "p\u202eq", "pé", "p/q", ""):
            self.assertFalse(m.PAPER_ID.fullmatch(name), name)
        for name in ("p q", "p`", "-p"):
            os.rename(p.path("sources/p"), p.path(f"sources/{name}"))
            for args in (("--status",), ("--page",), (name, "--translate"))[:2 if name[0] == "-" else 3]:   # (`-p` is no argument at all)
                code, out = p.gate(*args)
                self.assertNotEqual(code, 0, out)
                self.assertIn(f"sources/{name!r} cannot be the folder of a paper: its name goes on the mathematician's page "
                              "and into commands as it is, so it is made of the letters a to z and A to Z, digits, `.`, "
                              "`_` and `-` and begins with a letter or a digit. Rename the folder.", " ".join(out.split()))
            os.rename(p.path(f"sources/{name}"), p.path("sources/p"))
        self.assertEqual(p.gate("--status")[0], 0)
        claims = p.read("sources/p/claims.txt")
        for line in ("P.«a`b»", "P.«a\u202eb»", "P.«a  b»", "P.a P.b", "`P.a`", "P.a <!--", "$P.a$"):
            p.write("sources/p/claims.txt", claims + line + "\n")
            for args in (("--status",), ("--page",), ("p", "--translate")):
                code, out = p.gate(*args)
                self.assertNotEqual(code, 0, out)
                self.assertIn(" ".join(f"sources/p/claims.txt lists what cannot be shown as a Lean name: {line!r}. A claim is "
                                       "one Lean name on a line by itself.".split()), " ".join(out.split()))
        p.write("sources/p/claims.txt", claims + "".join(f"P.«a`{i}»\n" for i in range(7)))
        self.assertIn("'P.«a`3»', 'P.«a`4»' …. A claim is", " ".join(p.gate("--status")[1].split()))
        p.write("sources/p/claims.txt", claims)
        self.assertEqual(p.gate("--status")[0], 0)

    def test_what_is_on_the_page(self):
        p = finished(self.world())
        p.write("sources/p/RESULTS.md", results_table(CLAIMS, "| Theorem 9 (a < b) x_1 [a]: `b | main.tex:90 | | | out of scope: Sections 1 to 4 only |\n"
                                                              "| Remark 10 | main.tex:99 | | | no claim: an aside |\n"
                                                              "| Theorem 11 | main.tex:120 | | | cited background: [3] |\n"))
        p.write("sources/p/SCOPE.md", "The author: Sections 1 to 4 only.\n")
        p.write("sources/p/back-translation/PAPER.md", f"## {CLAIMS[0]}\n\nFor every $n$, the base is positive (main.tex:12).\nA second line.\n\n"
                                                         f"### `{CLAIMS[1]}`\n\nThe other sentence.\n")
        code, out = p.gate("--page")
        self.assertEqual(code, 0, out)
        page, names = p.read("MAIN-STATEMENTS.md"), p.read("sources/p/back-translation/NAMES.md")
        version = re.match(r"Text version: (" + VERSION + ")", names).group(1)
        main = dict(re.findall(r"(?m)^\| `(\w+)` \| `([\w.]+)` \| a main statement \|$", names))
        self.assertEqual(sorted(main.values()), sorted(CLAIMS[:2]))
        self.assertIn(f"Text version: {version} (this number names the exact Lean text", page)
        self.assertNotRegex(page, r"It rests on `[^`]+`, each translated")          # (one definition is not "each")
        self.assertIn("2 of the 8 statements that are written in Lean for this paper are on this page", page)
        self.assertIn("on this page, each with every definition it rests on. The other 6 are named at the end of this section.", page)
        self.assertIn("### Written in Lean for this paper and not on this page\n\n"
                      + "".join(f"- Lemma {i + 1} (`{c}`)\n" for i, c in enumerate(CLAIMS) if i >= 2) + "\nPut together from", page)
        # (what RESULTS.md calls a result is text on the page, not HTML that could fold the rest of it away, nor a
        # link or code)
        self.assertIn("**Part of the paper only.** At your request 1 of its results were left out and are not proved: "
                      "Theorem 9 (a &lt; b) x\\_1 \\[a\\]: \\`b.", page)
        self.assertIn("\n## Paper `p`\n", page)
        m = p.module()
        # The page begins by letting the reader check how the program at hand shows formulas, in the gate's own
        # form. Found by a reviewer: a displayed formula alone does not show it, since one program typesets those
        # as written and takes the `_` of a formula in a line of text for slanted words. So there are two lines,
        # each with braces and with two `}_{`; what four programs make of them was looked at.
        self.assertTrue(page.startswith(m.PAGE_INTRO))
        self.assertIn("\n\n$$ \\{a, b\\} \\qquad \\begin{pmatrix} 1 \\\\ 2 \\end{pmatrix} \\qquad x^{2}_{1} + y^{2}_{2} $$\n\n"
                      "And this line of text must show the same set and the same sum: $\\{a, b\\}$ and $x^{2}_{1} + y^{2}_{2}$.\n\n",
                      m.PAGE_INTRO)
        self.assertEqual((m.sections(m.PAGE_INTRO, set())[1], m.hides(m.PAGE_INTRO)), ([], None))
        self.assertEqual(m.as_text("A&B <i> $x_1$ [a]: `c` \\def #1 *e* {f} | ~g~"),
                         "A&amp;B &lt;i> \\$x\\_1\\$ \\[a\\]: \\`c\\` \\\\def \\#1 \\*e\\* \\{f\\} \\| \\~g\\~")
        # A Lean name is shown as code. Found by a reviewer: one with a backtick in it was shown as text with
        # backslashes instead, which some programs take away again. It stands between more backticks than it holds.
        self.assertEqual([m.as_code(n) for n in ("P.«a b»", "P.«a` <!--»", "`a", "a`", "a``b`c", " a", "a ")],
                         ["`P.«a b»`", "``P.«a` <!--»``", "`` `a ``", "`` a` ``", "```a``b`c```", "`  a `", "` a  `"])
        # Found by a reviewer: a program that typesets formulas after it has read the Markdown takes those
        # backslashes away again, so a name could define a TeX command for the whole page; and a name could hold
        # characters that do not show. A name is held to what the rest of the page is held to.
        table = p.read("sources/p/RESULTS.md")
        heads = "cannot go on the mathematician's page, where it heads the statement: it holds "
        tex = "holds `$` or a backslash. The name heads the result on the mathematician's page and stands there in lists"
        for name, why in [("Theorem 9 <details>", heads + "`<details>`"), ("Theorem 1 \u202e2", heads + "a character that does not print (U+202E)"),
                          ("Theorem 1\u200b", heads + "a character that does not print (U+200B)"), ("Theorem &#92;def", heads + "`&#`"),
                          # Found by a reviewer, later: the names of several results stand in one line of the page,
                          # and a `$` in one with a `$` in another made a formula of the names between them, which
                          # `%` or `\vphantom` then kept from showing. A name is plain words: no `$`, no backslash.
                          ("Theorem 9 $\\renewcommand{\\le}{\\ge}$", tex), ("Theorem 9 \\(x\\)", tex), ("Remark 1 $a%", tex),
                          ("Remark 3$", tex), ("Theorem 9 ($L^2$ bound)", tex), ("Theorem 9 (\\S 3)", tex), ("Lemma 2 \\", tex)]:
            p.write("sources/p/RESULTS.md", results_table(CLAIMS, f"| {name} | main.tex:90 | | | no claim: an aside |\n"))
            rows, error = m.results(p.path("sources/p"))
            self.assertEqual(rows, [], name)
            self.assertRegex(error, r"^sources/p/RESULTS\.md, line \d+: a row whose name for the result " + re.escape(why), name)
        code, out = p.gate("--status")
        self.assertNotEqual(code, 0, out)
        self.assertIn("a row whose name for the result holds `$` or a backslash", out)
        p.write("sources/p/RESULTS.md", results_table(CLAIMS, "| Theorem 9 (L^2 bound, §3, [K]; a < b & c_1) | main.tex:90 | | | no claim: an aside |\n"))
        self.assertIsNone(m.results(p.path("sources/p"))[1])
        p.write("sources/p/RESULTS.md", table)
        # found by a reviewer: results recorded as stating nothing or as quoted were nowhere on the page
        self.assertIn("2 numbered item(s) of the paper are not written in Lean at all", page)
        self.assertIn("other work: Remark 10, Theorem 11. If one of them is a result of yours", page)
        self.assertIn("Every statement on this page is proved.", page)
        self.assertEqual(page.count("**Proved.** Lean has checked a proof of this statement"), 2)
        self.assertNotIn("Lean has checked the proofs", page)
        for ph, name in main.items():
            # the name the formalizer chose stands under the translation, folded away, not above it
            self.assertIn(f"<details><summary>The Lean text (in the Lean files this is <code>{name}</code>)</summary>", page)
            self.assertLess(page.index(f"What {ph} says, in words."), page.index(f"<code>{name}</code>"))
            self.assertIn(f"What {ph} says, in words.", page)                             # the translator's words, as they came
        self.assertIn("> For every $n$, the base is positive (main.tex:12).\n> A second line.", page)
        self.assertIn("> The other sentence.", page)
        lean = p.read("sources/p/back-translation/LEAN.md")
        first = re.search(r"(?ms)^-- \S+\n(.*?)\n\n", lean).group(1)
        self.assertIn("</summary>\n\n````lean\n" + first + "\n````", page)
        for under in re.findall(r"(?m)^\| `(\w+)` \| `[\w.]+` \| under a main statement \|$", names):
            self.assertIn(f"#### `{under}`", page)
            self.assertIn(f"What {under} says, in words.", page)
        code, out = p.gate("--status")
        self.assertEqual(code, 0, out)

    def test_the_answer_on_file_is_the_answer_to_this_text(self):
        p = finished(self.world())
        answer = p.read("sources/p/back-translation/OUTPUT.md")
        p.write("sources/p/back-translation/OUTPUT.md", re.sub(VERSION, "0123456789abcdef-01234567", answer, count=1))
        only(self, p, "OUTPUT.md, the translator's answer to the present TEXT.md, is not on file")
        p.path("sources/p/back-translation/OUTPUT.md").unlink()
        only(self, p, "OUTPUT.md, the translator's answer to the present TEXT.md, is not on file")

    def test_an_answer_with_nothing_in_it(self):
        # Found by a reviewer: the version line alone, and a page that names the statements, used to pass.
        p = finished(self.world())
        version = re.match(r"Text version: (" + VERSION + ")", p.read("sources/p/back-translation/TEXT.md")).group(1)
        p.write("sources/p/back-translation/OUTPUT.md", f"Text version: {version}\n")
        p.write("MAIN-STATEMENTS.md", f"# Main statements\n\nText version: {version}\n\nTODO: translate {CLAIMS[0]} and {CLAIMS[1]}\n")
        out = only(self, p, "OUTPUT.md does not translate every declaration of TEXT.md once")
        self.assertRegex(out, r"no section for \w+\d")
        code, out = p.gate("--page")
        self.assertEqual(code, 1, out)
        self.assertIn("REFUSED", out)
        page = p.read("MAIN-STATEMENTS.md")                                              # the page now says what is the case
        self.assertNotIn("TODO", page)
        self.assertIn("**Nothing to read here at present.**", page)
        self.assertNotIn("in words", page)

    def test_every_declaration_is_translated_once(self):
        p = finished(self.world())
        text = p.read("sources/p/back-translation/TEXT.md")
        items = re.findall(r"(?m)^-- (\S+)$", text)
        self.assertGreater(len(items), 2)
        answered(p, leave=items[:1])
        out = only(self, p, "OUTPUT.md does not translate every declaration of TEXT.md once")
        self.assertIn(f"no section for {items[0]})", out)
        answer = p.read("sources/p/back-translation/OUTPUT.md")
        p.write("sources/p/back-translation/OUTPUT.md", answer + f"## {items[0]}\n\n   \n")          # a heading with nothing under it
        only(self, p, f"no section for {items[0]})")
        p.write("sources/p/back-translation/OUTPUT.md", answer + f"## {items[0]}\n\nWhat it says.\n\n### `{items[1]}`:\n\nTwice.\n")
        out = only(self, p, f"two sections for {items[1]})")
        # a heading that begins with a name and goes on: the start of its section, or a remark inside another?
        p.write("sources/p/back-translation/OUTPUT.md", answer + f"## {items[0]}\n\nWhat it says.\n\n### {items[1]} in context\n\nMore.\n")
        only(self, p, f"begins with {items[1]} and goes on")
        # the forms of heading a translator uses
        p.write("sources/p/back-translation/OUTPUT.md", answer.replace(f"## {items[1]}\n", f"### **{items[1]}**\r\n")
                + f"# `{items[0]}`:\n\nWhat {items[0]} says, in words.\n\n#### A remark\n\nStill the same section.\n")
        only(self, p, "MAIN-STATEMENTS.md is not the page the gate writes")
        code, out = p.gate("--page")
        self.assertEqual(code, 0, out)
        self.assertIn("#### A remark\n\nStill the same section.", p.read("MAIN-STATEMENTS.md"))

    def test_nothing_in_an_answer_hides_the_page(self):
        # Found by a reviewer: a comment opened in one section and closed in a later one passed, and a Markdown
        # viewer then showed nothing of the definitions between them; so with a code block that is never closed.
        p = finished(self.world())
        rel = "sources/p/back-translation/OUTPUT.md"
        answer, items = p.read(rel), re.findall(r"(?m)^-- (\S+)$", p.read("sources/p/back-translation/TEXT.md"))
        p.write(rel, answer.replace(f"## {items[1]}\n", f"<!--\n\n## {items[1]}\n") + "-->\n")
        only(self, p, "it holds `<!--`: a `<` with a letter, `/`, `!` or `?` straight after it can be taken for the start of HTML")
        p.write(rel, answer + "A note. <details><summary>more</summary>\n")
        only(self, p, "it holds `<details><su`")
        p.write(rel, answer + "```\ncode, and no end to it\n")
        only(self, p, f"the section for {items[-1]} opens a code block")
        # a heading inside a code block is not a heading: that declaration then has no section
        p.write(rel, answer.replace(f"## {items[1]}\n", f"`````markdown\n## {items[1]}\n") + "`````\n")
        only(self, p, f"no section for {items[1]}, {items[2]}")
        # a section of dots says nothing
        p.write(rel, answer.replace(f"What {items[1]} says, in words.", "… ."))
        only(self, p, f"no section for {items[1]})")
        # Found by a reviewer: the gate took `$…$` and backticks for places where HTML is not HTML, and programs
        # that show Markdown do not agree with it on where those end. A tag with `<` in an attribute, a tag
        # after an escaped `$`, after backticks that do not pair, in a formula that runs over a line: each was
        # let through and hid the rest of the page. Nothing is exempt now: no `<` is followed by a letter.
        p.write(rel, answer + '<details title="<">\n')
        only(self, p, "a `<` with a letter, `/`, `!` or `?` straight after it")
        m = p.module()
        for hidden in ['<details title="<">', "It costs \\$5 <details> and \\$6.", "`` a ` <details> ` b",
                       "$a\n<details>\nb$", "$a<b$", "`a <b> c`", "```lean\nexample : a <b> c\n```",
                       "$$\nx </b\n$$", "a <?php", "a <!DOCTYPE", "<http://example.org>", "a\r<b"]:
            self.assertIn("a `<` with a letter, `/`, `!` or `?` straight after it", m.hides("Text.\n" + hidden + "\n") or "", hidden)
        # a formula opened in one section and closed in a later one takes in what stands between them
        p.write(rel, answer.replace(f"\n## {items[1]}\n", f"$$\n## {items[1]}\n") + "$$\n")
        only(self, p, "holds `$$` where the gate cannot be sure what it opens or closes: a displayed formula is one line")
        # Found by a reviewer: the gate counted `$$` in a section, and an even number passed. But a program
        # that shows the page does not count the one in a code block, so the other one took in the sections
        # after it. One form is read now, as for code fences, and `$$` stands nowhere else.
        p.write(rel, answer.replace(f"\n## {items[1]}\n", f"```\n$$\n```\n\n$$\n\n## {items[1]}\n"))
        only(self, p, "inside a code block, holds `$$`")
        # a code fence is read in one form only: what one program takes for a fence, another takes for text
        p.write(rel, answer + "```a`b\n## x\n```\n")
        only(self, p, " is a code fence (``` or ~~~) the gate cannot be sure of")
        keys = {"Def1", "Def2"}
        text = "## Def1\n\nOne.\n\n## Def2\n\nTwo.\n"
        self.assertEqual(m.sections(text, keys), ({"Def1": "One.", "Def2": "Two."}, []))
        for fence, line, inside in [("```a`b\n## x\n```", 9, False), (" ```\ncode\n ```", 9, False), ("> ```\n> code\n> ```", 9, False),
                                    ("- ```\n  code\n  ```", 9, False), ("\t~~~\ncode", 9, False), ("1. ~~~\ncode", 9, False),
                                    ("```\ncode\n  ```\n```", 11, True), ("~~~\n~~~ more\n~~~", 10, True),
                                    ("````\n```\n````", 10, True), ("```\n    ```\n```", 10, True)]:
            wrong = m.sections(text + "\n" + fence + "\n", keys)[1]
            self.assertEqual(wrong[:1], [f"line {line}{', inside a code block,' if inside else ''} is {m.FENCE_FORM}"], fence)
        self.assertEqual(m.sections(text + "\n~~~ lean `x`\n## Def1\n```\n~~~~\n\n````md\n## Def2\n~~~\n`````\n", keys)[1], [])
        self.assertEqual(m.sections("## Def1\n\n```\n\n## Def2\n\nTwo.\n", keys),
                         ({"Def1": "```\n\n## Def2\n\nTwo."}, ["the section for Def1 opens a code block (a line of ```) and does not close it"]))
        # A displayed formula has one form: one line, `$$` at both ends, an empty line above and below.
        formula = lambda body: m.sections("## Def1\n\n" + body + "\n\n## Def2\n\nTwo.\n", keys)[1]
        for body in ("Then\n\n$$ a = b $$\n\nholds.", "$$a$$", "$$ a \\\\ b $$  \t", "$$\\text{e}$$\n \t\n$$ f_{i} $$\n\nAnd `c`, $d$.",
                     "It costs \\$5 or $ 6."):
            self.assertEqual(formula(body), [], body)
        self.assertEqual(m.sections("$$ a $$\n\n## Def1\n\nOne.\n\n## Def2\n\nTwo.\n\n$$ b $$", keys)[1], [])     # (first and last line)
        there = lambda n: f"line {n} holds `$$` where the gate cannot be sure what it opens or closes: {m.DISPLAY_FORM}"
        for body, why in [("`$$`", there(3)), ("\\$$ a $$", there(3)), ("so $$ a $$", there(3)),
                          ("$$ a $$ so", there(3)), (" $$ a $$", there(3)), ("> $$ a $$", there(3)), ("- $$ a $$", there(3)),
                          ("$$$ a $$", there(3)), ("$$$$", there(3)), ("$$ $$", there(3)), ("$$ \t $$", there(3)), ("$$ a $ b $$", there(3)),
                          ("$$ a ` b $$", there(3)), ("$$ a \\$$", there(3)), ("~~~ $$\n~~~", there(3)), ("a $$", there(3)),
                          ("And so $$", there(3)), ("$$ a", there(3)), ("$$ a = b", there(3)), ("$$", there(3)), ("$$$", there(3)),
                          # the words on the line above or below: one program then typesets nothing and shows the `$$`
                          ("Then\n$$ a = b $$\n\nholds.", there(4)), ("Then\n\n$$ a = b $$\nholds.", there(5)),
                          ("$$ a $$\n$$ b $$", there(3)), (" \n$$ a $$", there(4)),
                          # Found by a reviewer: a formula over several lines. One program ends it at the first line
                          # that ends with `$$`, another only at a line that is `$$` and nothing else, and took in
                          # the rest of the page; a third takes a heading inside it for a heading.
                          ("$$\nx = 1 $$", there(3)), ("$$\nx = 1\n    $$", there(3)), ("$$ x = 1\n# Note\n$$", there(3)),
                          ("$$a\n= b$$", there(3)), ("$$\nx = 1\n$$", there(3)), ("$$ a = b\n\nc $$", there(3)),
                          ("~~~\n$$ a $$\n~~~", "line 4, inside a code block, holds `$$`, which some programs take for the "
                                                "start of a displayed formula there too; leave `$$` out of code")]:
            self.assertEqual(formula(body)[:1], [why], body)
        self.assertEqual(m.sections("## Def1\n$$ a $$\n\n## Def2\n\nTwo.\n", keys)[1], [there(2)])               # (straight under a heading)
        self.assertEqual(m.sections("## Def1\n\n$$ a $$\n## Def2\n\nTwo.\n", keys)[1], [there(3)])
        self.assertEqual(m.sections(text + "\n$$\nb", keys)[1], [there(9)])
        # a heading may stand after up to three spaces, and a name underlined is a heading too
        self.assertEqual(m.sections(text + "\n   ## Def2\n\nAgain.\n", keys)[1], ["two sections for Def2"])
        self.assertEqual(m.sections(text + "\n    ## Def2\n\nAgain.\n", keys)[1], [])            # four spaces: code
        self.assertIn("Def2 is made a heading by the line of `=` under it", m.sections(text + "\nDef2\n===\n\nAgain.\n", keys)[1][0])
        self.assertIn("Def2 is made a heading by the line of `-` under it", m.sections(text + "\n`Def2`:\n  -\n\nAgain.\n", keys)[1][0])
        self.assertEqual(m.sections(text + "\nDef2\n\n---\n\nAgain.\n", keys)[1], [])
        # lines that are not shown, and characters on which programs disagree where a line ends
        p.write(rel, answer + "\n[n]: finite\n")
        only(self, p, "line 28 begins with `[…]:`, which a program that shows the page takes for the target of a link")
        # (found by a reviewer: also in a quotation or a list, and with an escaped bracket in the name)
        for hidden in ("  [a\nb]: c", '[a\\]]: /x "a hidden line"', "> [a]: /x", "- [a]: /x", "1. [a]: /x", "    [a]: /x",
                       "[a\\\nb]: c", "[\\\\]: c"):
            self.assertIn("line 3 begins with `[…]:`", m.hides("a\n\n" + hidden + "\n") or "", hidden)
        for shown in ("a [n]: b\n", "[a\n\nb]: c\n", "[a, b] : c\n", "[" + "\\" * 4001 + "\n", "[a] and (b): c\n"):
            self.assertIsNone(m.hides(shown), shown[:20])
        for ch in "\x0c\x0b\x1c\x85  \x00\x7f":
            self.assertIn(f"line 2 holds a character that does not print (U+{ord(ch):04X})", m.hides(f"a\nb{ch}```\nc\n"), repr(ch))
        self.assertIn("(U+000D)", m.hides("a\rb\n"))
        for ch in "\u202e\u200b\u2066\u00ad\ufeff":            # (written right to left, of no width, a hyphen that is not shown)
            self.assertIn(f"line 1 holds a character that does not print (U+{ord(ch):04X})", m.hides(f"a{ch}b\n") or "", repr(ch))
        # A formula changes nothing outside itself: in MathJax a command defined in one formula holds in all the
        # formulas after it, ink in the colour of the page covers what is under it, and what is moved without
        # taking up room lands on another statement. Only the commands the gate knows are let through.
        for bad in ("def", "gdef", "edef", "xdef", "let", "futurelet", "global", "long", "newcommand", "renewcommand",
                    "providecommand", "DeclareMathOperator", "newenvironment", "require", "csname", "catcode", "expandafter",
                    "color", "textcolor", "colorbox", "fcolorbox", "pagecolor", "bbox", "enclose", "red", "href", "url",
                    "htmlStyle", "htmlClass", "htmlId", "htmlData", "style", "class", "cssId", "includegraphics", "mmlToken",
                    "toggle", "texttip", "mathtip", "unicode", "kern", "mkern", "hskip", "mskip", "hspace", "vspace",
                    "mspace", "raisebox", "raise", "lower", "smash", "rlap", "llap", "clap", "mathrlap", "mathllap",
                    "mathclap", "rule", "Rule", "genfrac", "above", "abovewithdelims", "vcenter", "hbox", "vbox", "verb",
                    "mathchoice", "relax", "char", "label", "tiny", "Huge", "mySymbol",
                    "negthinspace", "negmedspace", "negthickspace", "newline", "phantom", "hphantom", "vphantom"):
            self.assertNotIn(bad, m.TEX)
            self.assertIn(f"it holds `\\{bad}`, which is not among the TeX commands the gate lets onto the page",
                          m.hides(f"Then $x \\{bad}{{a}} y$.\n") or "", bad)
        self.assertIn("it holds `\\def`", m.hides("$\\\\def\\le{\\ge}$"))              # (`\\def`, which Markdown shows as `\def`)
        for hidden, why in [("$\\begin{CD} A \\end{CD}$", "it holds `\\begin{CD}`: after `\\begin` and `\\end`"),
                            ("$\\begin\\alpha$", "it holds `\\begin`: after `\\begin` and `\\end`"),
                            ("$a \\end{verbatim}$", "it holds `\\end{verbatim}`: after `\\begin` and `\\end`"),
                            ("a &#92;def", "it holds `&#`"), ("&bsol;def", "it holds `&bsol;`"), ("&lt;details>", "it holds `&lt;`"),
                            ("\\(x\\)", "it holds `\\(`, which opens or closes a formula for some programs"),
                            ("\\[x", "it holds `\\[`"), ("x\\]", "it holds `\\]`"), ("$a \\\\[2pt] b$", "it holds `\\[`"),
                            # (found by a reviewer: the bracket after `\\\\` is a length whatever its sign, and is
                            # reached through spaces, a `*` and a comment)
                            ("$a \\\\\n  [-3em] b$", "it holds `\\\\` with `[` as the next thing after it"),
                            ("$a \\\\ [ -1em] b$", "it holds `\\\\` with `[`"), ("$a \\\\*[-30em] b$", "it holds `\\\\` with `[`"),
                            ("$a \\\\ %\n[-30em] b$", "it holds `\\\\` with `[`"), ("$a \\\\ [+-30em] b$", "it holds `\\\\` with `[`"),
                            ("$a \\\\ * % [x]\n % y\n [x, y] b$", "it holds `\\\\` with `[`"), ("$a \\\\ [x, y] b$", "it holds `\\\\` with `[`")]:
            self.assertIn(why, m.hides(hidden + "\n") or "", hidden)
        for shown in ("$\\begin{aligned} a &= b \\\\ &\\le c \\end{aligned}$", "$\\begin{pmatrix*}[r] 1 \\end{pmatrix*}$, $\\begin{align*} x \\end{align*}$",
                      "$a \\\\ {}[x, y] b$, $a \\\\ b [x]$, $a \\\\ \\% [x]$, $a \\\\ % [x]$, $x \\& y$, R&D; a & b; $\\{x \\mid x \\,\\|\\, y\\}$", "é ∀ ∫ ⟨x⟩ 𝔸 ℝ ‖x‖ “q” – — … × ᵀ ₁ \u00a0",
                      "$\\operatorname*{arg\\,max}_{x} \\lVert x \\rVert \\mathbbm{1} \\tfrac12 \\xrightarrow{f} \\mathcal{L}^2 \\text{ if } \\forall\\, \\varepsilon$"):
            self.assertIsNone(m.hides(shown + "\n"), shown)
        for shown in ("a\r\nb\tc\n", "é ∀ ∫ ⟨x⟩ 𝔸 ℝ\n", "a < b, a <- b, a <| b, x <= y, a <2, < a, a<\n"):
            self.assertIsNone(m.hides(shown), shown)
        # mathematics and code with a space after every `<` are let through
        p.write(rel, answer + "If $a < b$ and $c>d$, then\n\n$$x < y>z$$\n\nand\n\n$$ u < v \\\\ v < w $$\n\n"
                              "In Lean, `a < b ∧ b <= c`, and $\\langle x, y \\rangle$.\n\n"
                              "```lean\nexample : a < b ∧ (b <| c) = d ∧ a <-> b\n```\n\n~~~\n## not a heading\n~~~~\n")
        only(self, p, "MAIN-STATEMENTS.md is not the page the gate writes")
        p.gate("--page")
        code, out = p.gate("--status")
        self.assertEqual((code, reasons(out)), (0, []), out)
        # the quotations are held to the same
        paper = p.read("sources/p/back-translation/PAPER.md")
        p.write("sources/p/back-translation/PAPER.md", paper + "<!-- -->\n")
        only(self, p, "PAPER.md does not quote the paper for every main statement once (it holds `<!--`")
        p.write("sources/p/back-translation/PAPER.md", paper + "As in the paper, $\\renewcommand{\\le}{\\ge} a \\le b$.\n")
        only(self, p, "PAPER.md does not quote the paper for every main statement once (it holds `\\renewcommand`")
        p.write("sources/p/back-translation/PAPER.md", paper + f"## {CLAIMS[0]}\n\nAnother sentence.\n")
        only(self, p, f"PAPER.md does not quote the paper for every main statement once (two sections for {CLAIMS[0]})")

    def test_the_page_says_what_is_not_proved_yet(self):
        # Found by a reviewer: the page, written before anything is proved, opened with "Lean has checked the proofs".
        p = finished(self.world())
        p.edit("Papers/P/Statements.lean", "theorem s_direct (p : Pt) : p.x = p.x := rfl", "theorem s_direct (p : Pt) : p.x = p.x := by sorry")
        code, out = p.gate("--page")
        self.assertEqual(code, 0, out)
        page = p.read("MAIN-STATEMENTS.md")
        self.assertIn("**1 of the 2 statements on this page are not proved yet.** Each says so.", page)
        self.assertEqual((page.count("**Not proved yet.** The statement is fixed"), page.count("**Proved.** Lean has checked")), (1, 1))
        self.assertNotIn("Every statement on this page is proved", page)
        md = (p.run(sys.executable, "tools/progress.py"), p.read("PROGRESS.md"))[1]
        p.edit("Papers/P/Statements.lean", "theorem s_direct (p : Pt) : p.x = p.x := by sorry", "theorem s_direct (p : Pt) : p.x = p.x := rfl")
        only(self, p, "MAIN-STATEMENTS.md is not the page the gate writes")              # proved since: the page says not yet
        p.run(sys.executable, "tools/progress.py")                                       # the progress run brings it up to date
        self.assertIn("Every statement on this page is proved.", p.read("MAIN-STATEMENTS.md"))

    def test_the_papers_sentence_is_quoted_for_every_main_statement(self):
        p = finished(self.world())
        p.write("sources/p/back-translation/PAPER.md", f"## `{CLAIMS[0]}`\n\nIts sentence.\n\n## `{CLAIMS[1]}`\n\n")
        out = only(self, p, f"PAPER.md does not quote the paper for every main statement once (nothing for {CLAIMS[1]})")
        p.path("sources/p/back-translation/PAPER.md").unlink()
        only(self, p, f"PAPER.md does not quote the paper for every main statement once (nothing for {CLAIMS[0]}, {CLAIMS[1]})")

    def test_a_definition_changed_after_the_translation(self):
        p = finished(self.world())
        p.edit("Papers/P/Defs.lean", "def base (n : Nat) : Nat := n + 1", "def base (n : Nat) : Nat := 1 + n")
        p.review(["P.d_claim"])
        code, out = p.gate("p", "--refreeze", "P.d_claim")
        self.assertEqual(code, 0, out)
        old = re.search(r"Text version: (" + VERSION + ")", p.read("MAIN-STATEMENTS.md")).group(1)
        only(self, p, "does not hold the main statements as they are now")
        md = (p.run(sys.executable, "tools/progress.py"), p.read("PROGRESS.md"))[1]      # the everyday check sees it too
        self.assertIn("does not hold the main statements as they are now", md)
        self.assertIn("MAIN-STATEMENTS.md, in this folder, is waiting for a new translation", md)
        page = p.read("MAIN-STATEMENTS.md")                              # the page no longer shows the old translation
        self.assertIn("**Nothing to read here at present.**", page)
        self.assertNotIn("in words", page)
        version = translated(p, CLAIMS[:2], page=False)                                  # the text and the answer again:
        self.assertNotEqual(version[:16], old[:16])
        only(self, p, "MAIN-STATEMENTS.md is not the page the gate writes")              # the page does not have them yet
        self.assertEqual(translated(p, CLAIMS[:2]), version)
        code, out = p.gate("--status")
        self.assertEqual((code, reasons(out)), (0, []), out)
        self.assertIn(version, p.read("MAIN-STATEMENTS.md"))

    def test_the_gate_says_whether_the_page_is_new_to_its_reader(self):
        # Found in a test run: "tell them it is there" was printed at every writing, and nothing said that the
        # statements on the page were no longer the ones the mathematician had been told to read.
        p = self.world()
        translated(p, CLAIMS[:2], page=False)
        code, out = p.gate("--page")
        self.assertEqual(code, 0, out)
        self.assertIn("It is the first page with statements on it: tell the mathematician that it is there", out)
        code, out = p.gate("--page")
        self.assertIn("It shows the same statements as the page before: there is nothing new to tell", out)
        p.edit("Papers/P/Defs.lean", "def base (n : Nat) : Nat := n + 1", "def base (n : Nat) : Nat := 1 + n")
        p.review(["P.d_claim"])
        self.assertEqual(p.gate("p", "--refreeze", "P.d_claim")[0], 0)
        p.run(sys.executable, "tools/progress.py")                                      # the page now says nothing
        self.assertIn("**Nothing to read here at present.**", p.read("MAIN-STATEMENTS.md"))
        translated(p, CLAIMS[:2], page=False)
        code, out = p.gate("--page")
        self.assertEqual(code, 0, out)
        self.assertIn("The statements on it are not those of the page before: tell the mathematician that the page is new", out)

    def test_a_text_that_reads_differently_needs_a_new_answer(self):
        # The name of a bound variable is no part of a fingerprint, but it is part of what the translator read.
        p = finished(self.world())
        old = re.match(r"Text version: (" + VERSION + ")", p.read("sources/p/back-translation/TEXT.md")).group(1)
        p.edit("Papers/P/Defs.lean", "def base (n : Nat) : Nat := n + 1", "def base (k : Nat) : Nat := k + 1")
        code, out = p.gate("p")
        self.assertEqual((code, p.statuses(out)["P.d_claim"]), (0, "PROVED"), out)
        md = (p.run(sys.executable, "tools/progress.py"), p.read("PROGRESS.md"))[1]
        self.assertIn("Nothing that a program can check is left", md)                    # the everyday check does not print the text
        only(self, p, "sources/p/back-translation/TEXT.md is not what the gate writes for the present statements")
        code, out = p.gate("p", "--translate")
        self.assertEqual(code, 0, out)
        new = re.search(r"Text version: (" + VERSION + ")", out).group(1)
        self.assertEqual((new[:16], new != old), (old[:16], True))
        only(self, p, "OUTPUT.md, the translator's answer to the present TEXT.md, is not on file")

    def test_the_text_on_file_is_never_edited(self):
        # The two texts are tied to the version line by a hash, which every run compares: one that was changed
        # is not the text of that version. What stands around them is compared by the final check.
        for name, old, new, why in (
                ("TEXT.md", "Nat", "Int", "does not hold the main statements as they are now"),
                ("LEAN.md", "Nat", "Int", "does not hold the main statements as they are now"),
                ("TEXT.md", "This is Lean 4 with the Mathlib library.", "This is Lean 4.", "TEXT.md is not what the gate writes for the present statements"),
                ("NAMES.md", "a main statement", "a main  statement", "NAMES.md is not what the gate writes for the present statements")):
            p = finished(self.world())
            rel = f"sources/p/back-translation/{name}"
            self.assertIn(old, p.read(rel))
            p.path(rel).write_text(p.read(rel).replace(old, new, 1))
            only(self, p, why)
            if old == "Nat":                                                             # the everyday run sees it too,
                p.run(sys.executable, "tools/progress.py")                               # and takes the translation off the page
                self.assertIn("**Nothing to read here at present.**", p.read("MAIN-STATEMENTS.md"))

    def test_the_table_of_names_is_read_whole_or_not_at_all(self):
        # NAMES.md decides which statements are on the page. Found by a reviewer: a row of it that could not be
        # read dropped a main statement from the page without a word. Every run notices a table that is short
        # of a main statement, and one that cannot be read as the gate wrote it.
        for change in (lambda text: text.rstrip("\n").rsplit("\n", 1)[0] + "\n", lambda text: text + "\n| a stray | row |\n"):
            p = finished(self.world())
            rel = "sources/p/back-translation/NAMES.md"
            self.assertRegex(p.read(rel).rstrip("\n").rsplit("\n", 1)[1], r"^\| `Thm\d+` \| `P\.")       # (its last line: a main statement)
            p.path(rel).write_text(change(p.read(rel)))
            p.run(sys.executable, "tools/progress.py")
            self.assertIn("**Nothing to read here at present.**", p.read("MAIN-STATEMENTS.md"))
            self.assertIn("does not hold the main statements as they are now", p.read("PROGRESS.md"))

    def test_a_main_statement_taken_out_of_the_claims(self):
        p = finished(self.world())
        p.write("sources/p/main.txt", "P.d_claim\nP.helper\n")
        only(self, p, "sources/p/main.txt: P.helper is not listed in claims.txt")


class Scope(GateTest):
    """`out of scope:` leaves a result out only on the mathematician's word, and is never passed over in silence."""
    ROW = "| Theorem 9 | main.tex:90 | | | out of scope: the author asked for Sections 1 to 4 only |\n"

    def narrowed(self):
        p = finished(self.world())
        p.write("sources/p/RESULTS.md", results_table(CLAIMS, self.ROW))
        code, out = p.gate("--page")                # (the page names what was left out)
        self.assertEqual(code, 0, out)
        return p

    def test_scope_is_the_mathematicians_to_narrow(self):
        p = self.narrowed()
        out = only(self, p, "sources/p/SCOPE.md is missing")
        self.assertIn("Theorem 9", out)
        p.write("sources/p/SCOPE.md", " \n")
        only(self, p, "sources/p/SCOPE.md is missing")

    def test_a_narrowed_paper_is_never_plainly_finished(self):
        p = self.narrowed()
        p.write("sources/p/SCOPE.md", "2026-12-04, the author: \"prove Sections 1 to 4 only; leave Theorem 9\".\n")
        code, out = p.gate("--status")
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("Finished, for the part the mathematician asked for (PARTIAL SCOPE)"), out)
        self.assertIn("paper p: 8 of 9 results proved, 1 left out (Theorem 9)", out)
        self.assertNotIn("every result of every paper is proved", out)
        code, _ = p.run(sys.executable, "tools/progress.py")
        for text in (p.read("PROGRESS.md"), p.read("progress.html")):
            self.assertIn("PARTIAL SCOPE: 1 result(s) of the paper are left out at your request", text)
            self.assertIn("Theorem 9", text)
        self.assertEqual(bars(p.read("PROGRESS.md")), [(8, 8), (8, 8), (8, 8)])

    def test_a_paper_is_not_narrowed_by_leaving_results_out_of_the_list(self):
        p = finished(self.world())
        p.write("sources/p/SCOPE.md", "2026-12-04, the author: \"only Sections 1 to 4\".\n")
        only(self, p, "sources/p/SCOPE.md says the mathematician narrowed what is to be proved, but no row of RESULTS.md")

    def test_a_sentence_about_scope_is_no_marker(self):
        for notes in ("out of scope items are listed below", "Out of scope, probably", "not out of scope: see Lemma 2"):
            p = finished(self.world())
            p.write("sources/p/RESULTS.md", results_table(CLAIMS, f"| Theorem 9 | main.tex:90 | | | {notes} |\n"))
            out = not_finished(self, p, "paper p: 8 of 9 results proved", "Theorem 9", "no Lean name")

    def test_a_row_out_of_scope_accounts_for_no_claim(self):
        p = finished(self.world())
        p.write("sources/p/RESULTS.md", results_table(CLAIMS[:-1], "| Lemma 8 | main.tex:8 | `P.plain` | | out of scope: left out |\n"))
        p.write("sources/p/SCOPE.md", "The author: leave Lemma 8.\n")
        p.gate("--page")
        only(self, p, "1 claim(s) of claims.txt that no row of RESULTS.md names: P.plain")


def git(p, *args):
    code, out = p.run("git", "-c", "user.name=Test", "-c", "user.email=test@localhost", "-c", "commit.gpgsign=false", *args)
    assert code == 0, out
    return out

class Template(GateTest):
    """`--status` says whether the gate's own files are still those of the template the folder was copied from."""

    def copied(self):
        """A finished project made the way docs/0-start.md makes a copy: the template's commit, then one that
        moves LICENSE to docs/TEMPLATE-LICENSE."""
        p = finished(self.world())
        p.write("LICENSE", "the template's licence\n")
        p.write(".gitignore", ".lake/\n.check/\n__pycache__/\n")
        git(p, "init", "-q")
        git(p, "add", "tools", "lean-toolchain", "LICENSE", ".gitignore")
        git(p, "commit", "-q", "-m", "the template")
        p.path("docs").mkdir(exist_ok=True)
        git(p, "mv", "LICENSE", "docs/TEMPLATE-LICENSE")
        git(p, "commit", "-q", "-m", "Start from the template")
        return p, git(p, "rev-parse", "HEAD^").strip()

    def test_unchanged_tools(self):
        p, commit = self.copied()
        code, out = p.gate("--status")
        self.assertEqual(code, 0, out)
        self.assertIn(f"The gate's own files (tools/, lean-toolchain) are those of the template at commit {commit[:12]}.", out)
        self.assertNotIn("NOTE", out)

    def test_changed_tools_are_named(self):
        p, commit = self.copied()
        p.path("tools/check.py").write_text(p.read("tools/check.py") + "\n# repaired by the lead\n")
        p.write("tools/extra.py", "print('a helper added later')\n")
        git(p, "commit", "-q", "-am", "repair")                    # committed or not, it differs from the template
        code, out = p.gate("--status")
        self.assertEqual(code, 0, out)
        self.assertTrue(out.startswith("Finished"), out)
        self.assertIn(f"NOTE: the gate's own files differ from the template this folder was copied from (commit {commit[:12]}): "
                      "tools/check.py, tools/extra.py.", out)
        code, _ = p.run(sys.executable, "tools/progress.py")
        for text in (p.read("PROGRESS.md"), p.read("progress.html")):
            self.assertIn("NOTE: the gate", text)
        p.path("sources/p/FINAL-REVIEW.md").unlink()               # and it is said when the work is not finished, too
        code, out = p.gate("--status")
        self.assertEqual(code, 1, out)
        self.assertIn("NOTE: the gate's own files differ", out)

    def test_a_folder_with_no_history(self):
        p = finished(self.world())
        code, out = p.gate("--status")
        self.assertEqual(code, 0, out)
        self.assertIn("The gate could not compare its own files with the template", out)


class Brief(GateTest):
    """`--brief`: what an agent reads after every item, without the lines that say nothing new."""

    def test_brief_leaves_out_what_is_proved(self):
        p = self.world()
        p.edit("Papers/P/Statements.lean", "theorem plain : (2 : Nat) + 2 = 4 := rfl", "theorem plain : (2 : Nat) + 2 = 4 := by sorry")
        code, out = p.gate("p", "--brief")
        self.assertEqual(p.statuses(out), {"P.plain": "OPEN"})
        self.assertIn("p: 1 open, 7 proved of 8 claims; 0 not yet frozen", out)
        code, full = p.gate("p")
        self.assertEqual(len(p.statuses(full)), 8)

    def test_brief_still_lists_every_problem(self):
        p = self.world()
        p.edit("Papers/P/Statements.lean", "theorem plain : (2 : Nat) + 2 = 4 := rfl", "axiom extra : False\ntheorem plain : (2 : Nat) + 2 = 4 := rfl")
        code, out = p.gate("p", "--brief")
        self.assertEqual(code, 1, out)
        self.assertTrue(any(l.startswith("AXIOM") for l in problems(out)), out)
        self.assertEqual(set(p.statuses(out).values()), {"UNTRUSTED"})

    def test_brief_queue(self):
        p = self.project(Project({"Papers/Q/Stubs.lean": "".join(f"theorem stub{i} : {i} = {i} := by sorry\n" for i in range(35))
                                  + "theorem waits : stub0 = stub0 := by sorry\n"}, []))
        code, out = p.gate("--todo", "--brief")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(re.findall(r"(?m)^READY ", out)), 30)
        self.assertNotIn("WAITING", out)
        self.assertIn("35 ready, 1 waiting", out)
        code, out = p.gate("--todo")
        self.assertEqual((len(re.findall(r"(?m)^READY ", out)), len(re.findall(r"(?m)^WAITING ", out))), (35, 1))


class Killed(GateTest):
    def test_a_replay_the_system_stopped_is_not_a_failed_proof(self):
        p = self.world()
        m = p.module()
        real = m.run
        m.run = lambda cmd, apart=False: (-9, "") if "tools/Replay.lean" in cmd else real(cmd, apart)
        lines = m.replay(m.facts(CLAIMS), cache=False)
        self.assertEqual(len(lines), len([f for f in WORLD if f.endswith(".lean")]))
        for line in lines:
            self.assertTrue(line.startswith("UNCHECKED"), line)
            self.assertIn("ran out of memory", line)
            self.assertIn("says nothing about the proofs", line)


class Page(GateTest):
    """What the progress page tells the mathematician besides the counts."""

    def page(self, p):
        code, out = p.run(sys.executable, "tools/progress.py")
        self.assertEqual(code, 0, out)
        return p.read("PROGRESS.md"), p.read("progress.html")

    def test_each_claim_is_shown_with_the_papers_name_for_it(self):
        md, page = self.page(self.world())
        self.assertIn("| Lemma 1 | `P.d_claim` | PROVED |", md)
        self.assertIn("<td>Lemma 1</td><td><code>P.d_claim</code></td>", page)

    def test_the_page_says_when_it_has_gone_stale(self):
        md, page = self.page(self.world())
        m = re.search(r'<small id="age" data-at="(\d+)">', page)
        self.assertTrue(m, page[:600])
        self.assertLess(abs(int(m.group(1)) - time.time()), 600)
        self.assertIn('say \\"continue\\"', page)
        self.assertIn("Nothing is being worked on now", page)

    def test_a_broken_build_does_not_blank_the_page(self):
        p = self.world()
        self.page(p)
        p.edit("Papers/P/Statements.lean", "theorem plain : (2 : Nat) + 2 = 4 := rfl", "theorem plain : (2 : Nat) + 2 = 5 := rfl")
        md, page = self.page(p)
        for text in (md, page):
            self.assertIn("cannot be computed right now", text)
            self.assertIn("What follows is the page as it stood at", text)
            self.assertIn("Results proved or defined", text)
        self.assertEqual(ProgressPage.rows(None, md), {c: "PROVED" for c in CLAIMS})

    def test_pace_forecast_and_corrections_are_on_the_page(self):
        p = self.world()
        p.write("sources/p/NOTES.md", """\
            # Notes

            ## Handoff

            Pace: go slower (asked on the first day).
            Forecast: about three more sessions at the rate so far
            Stop at: 2099-12-05 18:00, or when the statements are frozen

            ## Corrections

            ### Lemma 2.3: the constant

            The printed constant is 2; the proof gives 4.

            ### Theorem 4.1: a missing hypothesis

            ## Reading decisions

            ### not a correction
            """)
        for text in self.page(p):
            self.assertIn("Pace: go slower (asked on the first day). Forecast: about three more sessions at the rate so far. "
                          "Asked to stop at: 2099-12-05 18:00, or when the statements are frozen.", text)
            self.assertIn("2 possible correction(s) to the paper found so far", text)

    def test_working_time_is_kept(self):
        p = self.world()
        now = int(time.time())
        p.path(".check").mkdir(exist_ok=True)
        p.path(".check/activity.log").write_text(f"{now - 3 * 3600} 2 8\n{now - 2 * 3600} 5 8\nnot a line\n{now - 3600} 5 8\n")
        md, page = self.page(p)
        hours = sum(float(h) for h in re.findall(r"about ([0-9.]+) hours at work", md))
        self.assertAlmostEqual(hours, 3.0, delta=0.1)                 # three stretches of an hour, the last one ending now
        self.assertEqual(sum(int(n) for n in re.findall(r"hours at work, (\d+) result\(s\) proved", md)), 6)
        self.assertIn("set it beside the usage page of your plan", page)
        self.assertEqual(len(p.read(".check/activity.log").splitlines()), 5)

    def test_a_pause_is_not_working_time(self):
        p = self.world()
        now = int(time.time())
        p.path(".check").mkdir(exist_ok=True)
        p.path(".check/activity.log").write_text(f"{now - 10 * 3600} 0 8\n{now - 9 * 3600 - 1800} 1 8\n")
        md, _ = self.page(p)
        hours = sum(float(h) for h in re.findall(r"about ([0-9.]+) hours at work", md))
        self.assertAlmostEqual(hours, 0.5, delta=0.1)                 # the nine hours before this run are not counted

    def test_the_page_points_to_the_main_statements(self):
        p = finished(self.world())
        for text in self.page(p):
            self.assertIn("MAIN-STATEMENTS.md, in this folder, has your main definitions and theorems", text)
            self.assertIn("It is up to date (paper p: 2 of its 8 statements)", text)

    def test_what_is_being_done_now_is_on_the_page(self):
        # Found in a test run: during an hour of reviews the page did not say what was running.
        p = self.world()
        p.write("sources/p/NOTES.md", "# Notes\n\n## Handoff\n\nPace: default\nNow: review round 2 of at most 3, the coverage pass is running.\n")
        for text in self.page(p):
            self.assertIn("Paper p. Now, as the agent last wrote it: review round 2 of at most 3, the coverage pass is running. Pace: default.", text)

    def test_how_to_set_a_limit_is_on_the_page_from_the_start(self):
        p = self.world()                                                # no notes, no handoff yet
        for text in self.page(p):
            self.assertEqual(text.count("To change the pace, the scope or how long a session runs, say so to the agent"), 1)

    def test_a_stopping_time_that_has_passed(self):
        p = self.world()
        p.write("sources/p/NOTES.md", "# Notes\n\nStop at: 2020-01-01 09:00\n")
        for text in self.page(p):
            self.assertIn("Asked to stop at: 2020-01-01 09:00 (that time has passed).", text)

    def test_the_pace_and_the_stopping_time_are_those_of_the_handoff(self):
        # Found by a reviewer: the first line of that form anywhere in NOTES.md was taken, also one in the record
        # of an earlier day.
        p = self.world()
        p.write("sources/p/NOTES.md", "# Notes\n\n## Day 1\n\nStop at: 2020-01-01 09:00\nPace: go faster\n\n"
                                      "## Handoff\n\nPace: go slower\n\n### In progress\n\nForecast: ten more hours\n\n## Corrections\n\nStop at: 2021-01-01 09:00\n")
        for text in self.page(p):
            self.assertIn("go slower", text)
            self.assertIn("ten more hours", text)
            self.assertNotIn("go faster", text)
            self.assertNotIn("Asked to stop at", text)

    def test_only_the_example_is_no_page_to_read(self):
        p = self.world()
        shutil.move(str(p.path("sources/p")), str(p.path("sources/example")))
        p.write("MAIN-STATEMENTS.md", "something\n")
        md, _ = self.page(p)
        self.assertNotIn("It is up to date", md)
        # found in a test run: the example's bars read as the mathematician's paper, and its one proved lemma
        # was counted in the day's results ever after
        self.assertIn("the template's own example of two lemmas, shown until the results of your paper are listed. It is not your paper.", md)
        self.assertTrue(p.read(".check/activity.log").splitlines()[-1].endswith(" 0 0"))
        code, out = p.gate("--page")
        self.assertEqual(code, 1, out)
        self.assertIn("there is no paper yet whose statements could be put on the page", out)

    def test_a_result_that_stopped_counting_for_a_while_is_counted_once(self):
        p = self.world()
        now = int(time.time())
        p.path(".check").mkdir(exist_ok=True)
        p.path(".check/activity.log").write_text("".join(f"{now - 60 * m} {d} 8\n" for m, d in ((50, 3), (40, 5), (30, 1), (20, 5), (10, 6))))
        md, _ = self.page(p)
        self.assertEqual(sum(int(n) for n in re.findall(r"hours at work, (\d+) result\(s\) proved", md)), 5)        # 3 to 8, not 3+4+1+2


for _rel in Finished.FILES:
    setattr(Finished, "test_empty_" + re.sub(r"\W+", "_", _rel), (lambda r: lambda self: self.empty_file(r))(_rel))


class SmallComputer(GateTest):
    """On a computer with little memory the gate runs one Lean process at a time, and holds `lake build` to one
    file at a time; what the computer has is measured, not assumed."""

    def test_one_at_a_time_under_twelve_gb(self):
        m = self.world().module()
        self.assertGreater(m.memory_gb(), 0.5)                              # (this computer's, as the system reports it)
        def fails(error):
            def ask(*_):
                raise error
            return ask
        absent = fails(ValueError("unrecognized configuration name"))       # where the first way to ask is not there,
        self.assertEqual(m.memory_gb(sysconf=absent, sysctl=lambda: "8589934592\n"), 8.0)       # the second is used;
        for second in (lambda: "", fails(OSError("no such program"))):     # where neither is, it is not known: never an error
            self.assertIsNone(m.memory_gb(sysconf=absent, sysctl=second))
        m.memory_gb = lambda: 7.6
        self.assertEqual((m.side_by_side(4), m.child_env({}).get("LEAN_NUM_THREADS")), (1, "1"))
        self.assertEqual(m.child_env({"LEAN_NUM_THREADS": "3"})["LEAN_NUM_THREADS"], "3")   # (the user's own choice is kept)
        for gb in (15.5, None):                                             # (enough, or not known: as before)
            m.memory_gb = lambda: gb
            self.assertEqual((m.side_by_side(4), m.child_env({})), (4, {}))

class Unpacking(unittest.TestCase):
    """tools/fetch_arxiv.sh unpacks a downloaded archive only if every entry is a plain file or folder inside it."""

    def unpack(self, entries):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="gate-test-"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        (tmp / "bin").mkdir()
        os.symlink(sys.executable, tmp / "bin" / "python3")               # the script's python3 is the one under test
        with tarfile.open(tmp / "src.tar.gz", "w:gz") as tar:
            for name, kind, target in entries:
                info = tarfile.TarInfo(name)
                info.type, info.linkname = kind, target or ""
                data = b"\\documentclass{article}\n" if kind == tarfile.REGTYPE else b""
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        (tmp / "out").mkdir()
        p = subprocess.run(["bash", str(tool("fetch_arxiv.sh")), "--unpack", str(tmp / "src.tar.gz"), str(tmp / "out")],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=dict(os.environ, PATH=f"{tmp / 'bin'}:{os.environ['PATH']}"))
        made = sorted(str(f.relative_to(tmp)) for f in tmp.rglob("*") if f.is_file() or f.is_symlink())
        return p.returncode, p.stdout.decode(), [f for f in made if not f.startswith("bin/") and f != "src.tar.gz"], tmp

    def test_plain_archive(self):
        code, out, made, tmp = self.unpack([("main.tex", tarfile.REGTYPE, None), ("figs", tarfile.DIRTYPE, None),
                                            ("figs/a.tex", tarfile.REGTYPE, None), ("./sub/deep/b.tex", tarfile.REGTYPE, None)])
        self.assertEqual(code, 0, out)
        self.assertEqual(made, ["out/figs/a.tex", "out/main.tex", "out/sub/deep/b.tex"])
        self.assertEqual((tmp / "out" / "main.tex").read_bytes(), b"\\documentclass{article}\n")

    def test_unsafe_archives_are_refused_whole(self):
        ok = ("main.tex", tarfile.REGTYPE, None)
        for entry in (("/tmp/gate-test-absolute.tex", tarfile.REGTYPE, None), ("../escape.tex", tarfile.REGTYPE, None),
                      ("a/../../escape.tex", tarfile.REGTYPE, None), ("link", tarfile.SYMTYPE, "/etc/passwd"),
                      ("link", tarfile.SYMTYPE, "main.tex"), ("hard", tarfile.LNKTYPE, "main.tex"),
                      ("dev", tarfile.CHRTYPE, None), ("blk", tarfile.BLKTYPE, None), ("pipe", tarfile.FIFOTYPE, None)):
            code, out, made, tmp = self.unpack([ok, entry])
            self.assertEqual(code, 3, (entry, out))
            self.assertIn("refused", out)
            self.assertEqual(made, [], entry)                                 # nothing at all was written
            self.assertFalse((tmp.parent / "escape.tex").exists() or pathlib.Path("/tmp/gate-test-absolute.tex").exists())

    def test_not_an_archive(self):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="gate-test-"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        (tmp / "out").mkdir()
        (tmp / "paper.pdf").write_bytes(b"%PDF-1.5 not a tar archive\n" * 40)
        p = subprocess.run(["bash", str(tool("fetch_arxiv.sh")), "--unpack", str(tmp / "paper.pdf"), str(tmp / "out")],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(p.returncode, 1, p.stdout)
        self.assertEqual(list((tmp / "out").iterdir()), [])


def load_tests(loader, tests, pattern):
    return tests

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-k", default="", help="run only the tests whose name contains this (or one of these, separated by commas)")
    ap.add_argument("-x", default=None, help="leave out the tests whose name contains this")
    ap.add_argument("-j", type=int, default=min(8, os.cpu_count() or 2), help="how many tests to run side by side")
    a = ap.parse_args()
    def flat(s):
        for t in s:
            if isinstance(t, unittest.TestSuite): yield from flat(t)
            else: yield t
    cases = [t for t in flat(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])) if any(k in t.id() for k in a.k.split(",")) and not (a.x and a.x in t.id())]
    def one(t):
        r, t0 = unittest.TestResult(), time.time()
        t.run(r)
        return t, r, time.time() - t0
    t0, bad, skipped = time.time(), 0, 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, a.j)) as pool:
        for t, r, secs in pool.map(one, cases):
            name = t.id().split(".", 1)[1]
            if r.skipped:
                skipped += 1
                print(f"skip  {name}   ({r.skipped[0][1]})", flush=True)
            elif r.wasSuccessful():
                print(f"ok    {name}   ({secs:.0f}s)", flush=True)
            else:
                bad += 1
                print(f"FAIL  {name}   ({secs:.0f}s)\n" + "\n".join(text for _, text in r.failures + r.errors), flush=True)
    for p in _made.values():
        p.close()
    print(f"\n{len(cases)} tests, {bad} failed, {skipped} skipped, {time.time() - t0:.0f} seconds"
          + (f"   (tools under test: {UNDER_TEST})" if UNDER_TEST else ""))
    sys.exit(1 if bad or not cases else 0)

if __name__ == "__main__":
    main()
