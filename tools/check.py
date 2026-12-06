#!/usr/bin/env python3
"""The gate. Reports, for every claim of a paper, whether it is proved, still open, or broken.

    python3 tools/check.py <paper>                      status of every claim in sources/<paper>/claims.txt
    python3 tools/check.py <paper> --fingerprint [NAME…] the current fingerprint of these claims (all, if none named)
    python3 tools/check.py <paper> --freeze NAME…       freeze these statements (after review, before proving)
    python3 tools/check.py <paper> --freeze-all         the same, for every claim not yet frozen
    python3 tools/check.py <paper> --refreeze NAME…     replace a frozen statement by a corrected, re-reviewed one
    python3 tools/check.py <paper> --translate          write out the paper's main statements, as Lean holds them and with
                                                        this project's names withheld, for the translation back into
                                                        mathematics (THE MAIN STATEMENTS, below)
    python3 tools/check.py --page                       write MAIN-STATEMENTS.md, the page the mathematician reads against
                                                        the paper, from the translator's answer on file
    python3 tools/check.py --todo                       the work queue: every unproved declaration in the project,
                                                        READY ones first (everything their statement mentions is proved)
    … --brief                                           with `<paper>` or `--todo`: the short form for a run after every
                                                        item. Claims that are PROVED or DEFINED are counted, not listed;
                                                        the queue shows its first 30 READY items and the counts
    python3 tools/check.py --status                     is the whole work finished? Lists what is still missing
                                                        (the final check: slower, it takes nothing from earlier runs)

A claim counts as PROVED only if
  1. the project builds: every file under Library/ and Papers/, and what they import, is compiled by lake from
     its present source (the gate names each file to lake, so nothing is read from an old compiled file),
  2. the project depends on no package but Mathlib (and what Mathlib itself brings), and has no `lakefile.lean`,
  3. every compiled module of this project passes an independent replay through Lean's kernel
     (tools/Replay.lean): whatever a file did while it was compiled, each declaration it produced is checked
     again from scratch,
  4. no declaration of this project is one the kernel does not stand behind (`unsafe`, `partial`,
     `implemented_by`, `extern`) and none is an axiom: this is read from Lean's environment, for every
     declaration, claim or not. (The one exception: the `partial` helper functions that a `deriving` clause
     makes for a recursive type are Lean's own and are no problem; see `derived`.)
  5. no file in Library/, Papers/ or vendor/ contains a shortcut that bypasses or weakens the kernel's check
     (see SHORTCUTS below: a second line of defence, read from the text), and every compiled module of the
     project was compiled from a file in one of those folders,
  6. its statement has been frozen, and neither the statement nor any definition it depends on has changed
     since (their fingerprints are kept in claims.lock.json),
  7. REVIEW.md still backs the frozen statement: the last row for the claim says "Faithful" and carries the
     statement's fingerprint, and the file has nothing in it that the gate cannot read,
  8. nothing underneath it, all the way down, uses `sorry` or any axiom beyond Lean's three standard ones.
     (The gate follows every proof of this project itself. For declarations of Mathlib and Lean's core it
     takes the axiom lists Lean recorded when those libraries were compiled; `--status` follows them too.)

WHAT EACH RUN LOOKS AT. The everyday run (`check.py <paper>`) follows the proofs under the claims of that
paper. The progress page and `--status` look at every paper and, besides, under every declaration of the
project that no claim uses. For both of them an axiom of another library, beyond the three standard ones,
under any declaration is a problem (AXIOM, below), and a `sorry` under any declaration is a reason the work is
not finished (the page lists it under "What is left"); the everyday run sees neither. Only `--status` replays
every module again whatever the record of earlier replays says, and follows the proofs of Mathlib and Lean's
core instead of taking Lean's recorded axiom lists.

Status words, one per claim:
  PROVED       all of the above hold, and the claim is a theorem
  DEFINED      the same for a claim that is a definition: nothing is proved, the gate only shows that the
               reviewed, frozen definition compiles without `sorry`
  UNFROZEN     the proof is complete, but the statement is not frozen, so it does not count
  UNREVIEWED   frozen and unchanged, but REVIEW.md no longer backs it: the last row for it is missing, is not a
               "Faithful" verdict, or carries another fingerprint; or the file has a line or a table the gate
               cannot read. It does not count; the note says what to do
  OPEN         a `sorry` remains in it or underneath it
  CHANGED      the statement, or a definition it depends on, differs from what was frozen; the note says which
  NONSTANDARD  it rests on an axiom other than propext, Classical.choice and Quot.sound, or on an `unsafe`
               or `partial` definition (one made by a `deriving` clause included), or on a constant that
               `initialize` fills in when the program starts
  MISSING      listed in claims.txt, but there is no such declaration (or two private ones of that name)
  UNTRUSTED    it would be PROVED, DEFINED, UNFROZEN or UNREVIEWED, but the project has one of the problems below
Problems, which concern the whole project and are printed first:
  SHORTCUT     a source line that bypasses or weakens the kernel's check, or hides something from the gate (a
               comment or string that never ends; a file with more ambiguous strings than the gate follows; the
               warning for `sorry` switched off, also in lakefile.toml)
  UNCHECKED    a compiled module that failed the independent kernel replay, or could not be replayed
  PACKAGE      a package other than Mathlib, or a `lakefile.lean`
  UNSCANNED    a compiled module whose source file is not under Library/, Papers/ or vendor/
  AXIOM        an axiom declared by this project; or (on the progress page and in `--status`, which look under
               every declaration) an axiom of another library, beyond the three standard ones, that a
               declaration of this project rests on. Found in the compiled files
  UNSAFE       a declaration of this project that is `unsafe` or `partial`, or carries `implemented_by` or
               `extern`; found in the compiled files, whatever the text says. Not the `partial` helpers of a
               `deriving` clause
"This project's compiled modules" are the compiled files that Lean loads from inside the project's folder,
wherever lake put them, except the downloaded packages under .lake/packages.
Exit code 0 only if there is no problem and no claim is CHANGED, MISSING, NONSTANDARD or UNREVIEWED (open and
unfrozen claims are fine). `--freeze`, `--freeze-all` and `--refreeze` print `froze NAME`, `re-froze NAME`,
`already frozen, unchanged: NAME` or `REFUSED NAME (why)`, and exit 0 only if nothing was refused.
`--fingerprint` exits 0 only if every name is a claim.

FINISHED. `--status` prints `Finished: …` and exits 0 only if all of this holds; otherwise it prints `Not
finished yet:`, one line per reason, then the problems, and exits 1:
  - the project has none of the problems above;
  - there is a paper besides the template's example, and the example is deleted;
  - for each paper, RESULTS.md can be read, has at least one row that needs a claim, and every such row is done
    (RESULTS, below);
  - every claim in claims.txt is PROVED or DEFINED, and every claim is named by some row of RESULTS.md that counts;
  - REVIEW.md can be read and has the review row of every frozen statement;
  - FINAL-REVIEW.md, COVERAGE.md, CONFIRMATION.md and a report under second-opinion/ are on file for each
    paper, and the pages for the mathematician are written (a file with nothing in it does not count);
  - for each paper, the main statements are named, written out by the gate and translated back, every
    declaration in a section of its own, and MAIN-STATEMENTS.md is the page the gate writes from that (THE MAIN
    STATEMENTS, below);
  - a paper with a row marked `out of scope:` has a SCOPE.md that records the mathematician's own words, and a
    paper with a SCOPE.md has such rows (RESULTS, below);
  - every claim is declared under Papers/<Name>/ (or in Papers/<Name>.lean), and each Papers/<Name>/ has a
    Sanity.lean that declares at least one `example`, `theorem`, `lemma`, `def`, `instance` or `abbrev`
    (modifiers, attributes and `open … in` before it are fine) and imports a file of that paper (`Papers.<Name>`
    or a module under it), so that what it tests is the paper's own definitions;
  - no open issue is about a statement, a definition or the paper;
  - nothing compiled from the project rests on `sorry`, the build warns of none, and the words `sorry` and
    `admit` are nowhere in the code of Library/ and Papers/.

What `--status` prints when all of this holds says more, none of which stops it. Its last line says that this is
all a program can check, and what is left to the lead before the mathematician is told. A paper with rows
`out of scope:` is never called plainly finished: the first line reads `Finished, for the part the mathematician
asked for (PARTIAL SCOPE)` and names what was left out. A line per paper says how many of its statements MAIN-STATEMENTS.md shows, translated back for the mathematician's
own check (the page names the others). And the last line says whether the gate's own files
(tools/, lean-toolchain) are still those of the template the folder was copied from: the copy is made by one
commit that moves LICENSE to docs/TEMPLATE-LICENSE (docs/0-start.md), so the commit before it is a commit of the
public template, and the gate compares with that. Files that differ are named after the word `NOTE`, also under
`Not finished yet` and on the progress page. This catches an honest repair that went too far; a gate changed on
purpose can be changed to pass it too, which is why HOW-TO-VERIFY.md has a reader run the template's own tools.

THE MAIN STATEMENTS. The mathematician's own check is to read the main statements, translated from the Lean back
into mathematics by an agent that has not seen the paper, against the paper (docs/9-finishing.md). The gate ties
that reading to what was proved:
  - sources/<paper>/main.txt names the main statements, one Lean name per line as in claims.txt (`#` starts a
    comment): the headline theorem, the main results, the main definitions. Each must be a claim that is frozen,
    unchanged and backed by its review row.
  - `--translate` writes sources/<paper>/back-translation/TEXT.md: these claims and every declaration of this
    project under them (the same ones the fingerprint covers), lowest first, printed by Lean from the compiled
    project (tools/Text.lean) and not copied from the source files. So `variable` lines, `open`, notation,
    implicit arguments and coercions are all resolved, and what the translator reads is what the kernel checked.
    Every name of this project is replaced by a placeholder (`Def3`, `Thm9`, `Structure5.field2`), long names of
    bound variables by `a1`, `a2`, …, and docstrings and comments are not there at all: a name can tell the
    translator what the paper meant, which is the one thing it must not know. LEAN.md is the same text under
    the real names and NAMES.md the table of placeholders; both are for the page, not for the translator. If a
    name of the project would still show, nothing is written.
  - Each of the three files begins `Text version: <16 hex digits>-<8 hex digits>`. The first half covers the
    list in main.txt, the fingerprint of each main statement (so its statement and every definition under it),
    tools/Text.lean, the Lean version and the Mathlib version; every run of the gate can compute it. The second
    half is a hash of the text itself. The translator's answer is saved as it came in OUTPUT.md under the same
    first line: it answers exactly this text. It has one section for each declaration of TEXT.md, under a
    heading line that is the placeholder and nothing else (`## Def3`).
  - PAPER.md, in the same folder, is the lead's: under a heading line `## <Lean name>` for each main statement,
    the paper's own sentence, quoted, with where it stands, and any remark.
  - Both go on the page as they are, so neither may hold what would keep a reader from seeing the rest of the
    page. HTML does (a comment or a `<details>` hides what follows it), and programs that show Markdown do
    not agree on where HTML begins, so no `<` in them has a letter, `/`, `!` or `?` straight after it, in
    formulas and code as well (`$a < b$`). No code block is left open and a code fence stands at the very
    start of its line; a displayed formula is one line that begins and ends with `$$`, between two empty
    lines, and `$$` stands nowhere else; no line has the form `[name]: …` (which is not shown),
    and every character prints. A formula changes nothing outside itself: the TeX commands in these files
    are among those the gate knows (`TEX`), which define nothing, set no colour and move nothing. A section
    with no word in it counts as missing.
  - `--page` writes MAIN-STATEMENTS.md from those files and from nothing else: for each main statement whether
    it is proved yet, the quotation, the translator's section word for word, the placeholders of what it rests
    on and the Lean text folded under it (with its real name, which the reader therefore meets after the
    translation and not before); then the same for every declaration underneath. The placeholders stay: the
    mathematician judges `Def3` by its definition, as the translator had to. The page also says how many of
    the paper's statements are on it and names the others, names the results left out of a narrowed paper,
    and names the items of the paper that RESULTS.md records as `no claim:` or `cited background:`, which are
    not in Lean at all. Nobody writes or edits this page by hand.
  - `--status` and the progress page report, as reasons not to be finished: no main.txt; a name in it that is
    not a reviewed, frozen claim; files that are missing or carry another version (a statement or a definition
    changed after the translation: translate again); an OUTPUT.md that is missing, answers another version, or
    lacks the section of a declaration or has two for one; a PAPER.md without the quotation for a main
    statement; HTML or an open code block in either; a MAIN-STATEMENTS.md that is not, byte for byte, what
    `--page` writes now (looked at last, when nothing else is left: the page follows from the other files).
    Every run also checks the two texts against the hash in their first line, and `--status` has Lean write
    the three files again and compares them with what is on disk: they are never edited.
What the gate cannot check is that the translator was really given TEXT.md and nothing else, and that OUTPUT.md
is its answer unedited. Those rest on the lead following docs/9-finishing.md. Everything else on the page is
put there by the gate, and the Lean text is on the page so that anyone can look at it.

CLAIMS. sources/<paper>/claims.txt has one full Lean name per line. Blank lines and lines that begin with `#`
are skipped. A name listed twice is an error: nothing is reported until it is removed. So is one declaration
listed under two spellings (`P.x` and `P.«x»`). The spelling in claims.txt is the claim's name everywhere:
REVIEW.md and RESULTS.md must use it character for character.

FINGERPRINTS. A claim's fingerprint covers its statement and every definition of this project that the
statement depends on, directly or through other definitions (tools/Facts.lean says exactly what is hashed, and
how; every hash is SHA-256, written as 64 hex digits). A changed proof never changes it. claims.lock.json is
    {"claims":      {"Name.of_claim": {"statement": "<hash>", "depends": {"Name.of_definition": "<hash>", …}}, …},
     "definitions": {"<hash>": {"parts": {"Name.of_definition": "<hash>"}, "uses": {"Name.of_definition": "<hash>", …}}, …}}
A claim's `depends` lists the definitions its statement mentions; the hash beside each is the key of that
definition's node under `definitions`, which holds the definition's own hash (`parts`; an inductive type and its
constructors share a node) and the nodes of the definitions IT mentions (`uses`). A node's key is the hash of
the node, so each hash in a claim's entry covers everything underneath, and every definition is stored once.
The fingerprint that `--fingerprint` prints is the hash of the claim's entry. Whether anything changed is decided
by that entry alone; the `definitions` part is what lets the gate say which definition it was.

TABLES. REVIEW.md and RESULTS.md are read as Markdown tables, in one strict form. Programs that show Markdown
do not all read it alike, and the gate must neither count a row that a reader of the page does not see as a
row nor pass over one the reader does see; so whatever is outside this form is reported, never guessed at:

  - A table is a header line, directly under it a line of dashes (divided by `|`, colons allowed), then the
    rows, one per line. Each of these lines starts at the very beginning of its line and begins and ends with
    `|` (spaces and tabs may follow, nothing else). The header, the line of dashes and every row have the same
    number of cells. There is an empty line before the header and after the last row, unless the file starts
    or ends there.
  - Inside a table every `|` divides cells, between backticks too. A bar that is text is written `\\|`; a bar
    straight after two or more backslashes is reported, because programs read it in different ways.
  - Columns are found by the names in the header, in any order, with any other columns beside them. A name
    is read by its words: capital letters, extra spaces, digits, backticks, bold marks and punctuation do not
    matter. Two columns with the same one of the names the gate reads are reported, and so is a column whose
    name has `Lean name` in it beside the `Lean name` column.
  - Outside a table, a line with a `|` is reported (a row cut off from its table, a table with no line of
    dashes), unless the bar is written `\\|` or stands between backticks.
  - A fenced code block is not read: a table inside one is not a table. The fence starts at the very
    beginning of its line, and a line that opens one with backticks has no other backtick. A fence in a list,
    in a quotation or after spaces, and one that is never closed, are reported.
  - An HTML comment that starts at the very beginning of a line, with nothing after its `-->`, is not read
    either. `<!--` anywhere else (in running text, between backticks), a comment that is never closed, a line
    that begins with any other HTML tag, and a first line `---` are reported.
  - A second line of dashes inside a table is reported: it is what two tables with no empty line between them
    look like.
  - A cell that the gate reads has one exact form, and a cell with anything more in it is not read as that:
    a Lean name is one code span (the full name between backticks); a verdict is the words alone, in any
    capitals, plain or in one pair of bold or italic marks or backticks, with or without one full stop (inside
    or after the marks); a fingerprint is its 64 hex digits, plain or between backticks. `Faithful*` is not
    `Faithful`.

While a file has anything that is reported, the gate counts nothing from it, and says which line it is.

FREEZING NEEDS A REVIEW ROW, AND SO DOES COUNTING. A claim is frozen only if sources/<paper>/REVIEW.md has a
table row for it, written after an independent review of exactly this statement (docs/3-statements.md), and a
frozen claim counts only while that is still so. The review table has the columns `Lean name`, `Verdict` and
`Fingerprint`:

    | Lean name | Verdict | Fingerprint | Notes |
    |---|---|---|---|
    | `Example.lemma_1` | Faithful | `<the 64 hex digits printed by --fingerprint>` | as in the paper |

The verdict must be `Faithful` or `Faithful to a documented correction`; `Differs` and `Cannot tell` are
refused, and so is a row whose fingerprint is not the claim's current one (the statement or a definition under
it changed after the review). Each row is about one claim: its `Lean name` cell holds that claim's name as
claims.txt lists it, between backticks, and nothing else. A row with anything else there, or with a name that
claims.txt does not list (another spelling, a claim since renamed or removed), is reported. When a name has
several rows, the last one in the file counts. A table with none
of the three columns is yours and is not read, unless one of its columns has a name that contains one of the
three (`Verdicts`, `Lean name (old)`): the gate cannot tell whether that is meant as a review table. Such a
table, and one with some of the three columns but not all, cannot be read: like a line in no table, they stop
every row of the file from counting, and stop freezing, until they are put right.

RESULTS. `--status` and the progress page count the paper's results by the rows of sources/<paper>/RESULTS.md,
not by the claims. Every table in that file is a table of results; its header row names the columns
`Lean name` and `Notes` (other columns are free, and a column `Result` is used to say which row is meant):

    | Result | Where | Lean name | Status | Notes |
    |---|---|---|---|---|
    | Lemma 2.3 | main.tex:171 | `Name.lemma_2_3` | proved | |
    | Theorem 4.1 | main.tex:300 | `Name.theorem_4_1_i`, `Name.theorem_4_1_ii` | proved | stated in two parts |
    | Theorem A | main.tex:20 | `Name.theorem_4_1_i` | proved | same as Theorem 4.1: the introduction's wording |
    | Remark 2.4 | main.tex:180 | | | cited background: [12, Thm 4.1] |

A row is done only if its `Lean name` cell names at least one Lean name, every name in it is listed in
claims.txt, and the gate reports each of them PROVED or DEFINED. (Each name stands between backticks; commas,
semicolons, spaces and `<br>` separate names. A cell with anything else in it, such as a name without
backticks, a remark or a struck-out name, is not read and its row is not done: remarks belong in `Notes`. An
empty cell, or one of dashes, names nothing.) The name a row gives its result (the `Result` cell) heads that
result on the mathematician's page, so it is plain words: a row whose name holds `$`, a backslash, HTML or a
character that does not print cannot be read.
A row is left
out of the count only if its `Notes` cell begins with the marker `no claim:` or `cited background:` (the words,
then a colon; or the words alone), and its `Lean name` cell can be read. A sentence that begins with the words
(`No claims are weakened here`, `Cited background, but the proof here is new`) is no marker. Such a row
accounts for no claim.

A third marker, `out of scope:`, is for a result of the paper that the mathematician has said need not be
proved (to keep the work, and its cost, to a part of the paper). The row is left out of the count like the two
above, with two differences: sources/<paper>/SCOPE.md must exist and hold the mathematician's words, and nothing
that reports on the paper calls it finished without the words PARTIAL SCOPE and the rows left out. The marker
is never the lead's to use for a result that turned out hard. It works in the other direction too: a paper with
a SCOPE.md and no such row is not finished, so that a paper cannot be narrowed by leaving results out of
RESULTS.md, where nothing would say that it was.

A claim may be named by more than one row only when the later row restates the earlier result, and says so:
its `Notes` cell begins with `same as`, followed by the label of the earlier row (its `Result` cell) or by the
Lean name the two rows share (`same as Theorem 4.1`, or `same as` and the name in backticks; more text may
follow). The first row that names a claim is the result; a later row that names it again without `same as`
counts for nothing and is a reason not to be finished. So is a row that names claims of two different earlier
rows, whatever its notes say: one row cannot restate two results.

Every claim in claims.txt must be named by some row that counts, and must be PROVED or DEFINED, before `--status`
says finished: a claim that no row names is not passed over. A file that is missing, has no such table, or has a
table, a row or a line the gate cannot read is a reason not to be finished, never "no results"."""
import argparse, concurrent.futures, hashlib, itertools, json, os, pathlib, re, subprocess, sys, types, unicodedata

ROOT = pathlib.Path(__file__).resolve().parent.parent
STANDARD = {"propext", "Classical.choice", "Quot.sound"}
UNSAFE = "(unsafe-or-partial-definition)"         # what tools/Facts.lean reports in place of an axiom
SCANNED = ("Library", "Papers", "vendor")
MATHLIB = r"https://github\.com/leanprover-community/mathlib4(\.git)?/?"
FAITHFUL = ("faithful", "faithful to a documented correction")
# The pages written for the mathematician at the end (docs/9-finishing.md); the cover README is not checkable.
PAGES = ("MAIN-STATEMENTS.md", "CORRECTIONS.md", "DIFFERENT-PROOFS.md", "HOW-TO-READ.md", "HOW-TO-VERIFY.md",
         "RESOURCES.md", "HOW-IT-WAS-MADE.md")

# Constructs that make Lean accept something the kernel has not fully checked from the three standard axioms, or
# that hide something from the gate. Each is searched in the whole text of a file with its comments blanked, so
# one that is broken across lines is found too. (literals that must be in the text for the pattern to match, the
# pattern, the reason given, where it is looked for). `ALONE(w)` is the keyword `w` standing by itself, not as
# part of a longer name (`P.extern`, `unsafe'`, `partial_fixpoint`, `«axiom»` are names). If a pattern has a
# group, the line reported is that of the group.
#
# Where: CODE_ONLY, for words that also occur in honest names and strings (a string "a partial order" declares
# nothing); ANYWHERE, in the contents of string literals too, for names that mean only the shortcut (a program
# can make an option's name from a string, and nothing honest spells `debug.skipKernelTC`).
#
# `unsafe`, `partial`, `implemented_by`, `extern` and `axiom` are also read from Lean's environment, for every
# declaration that was compiled (tools/Facts.lean; UNSAFE and AXIOM). The text is what sees them where the
# environment cannot: in a file under vendor/ that nothing imports, which is never compiled; and in a
# declaration that leaves nothing behind, such as an `example`. `extern` and `implemented_by` are attributes,
# and are looked for where attributes are written: inside `@[…]` and `attribute […]`.
ALONE = lambda w: r"(?<![\w.«'])" + w + r"(?![\w.'!?»])"
CODE_ONLY, ANYWHERE = False, True
SHORTCUTS = [(lits, re.compile(pat), why, where) for lits, pat, why, where in [
    (("axiom",), ALONE("axiom"), "declares an axiom", CODE_ONLY),
    (("native",), r"\bnative_decide\b|\+\s*native\b|\bnative\s*:=\s*true\b", "native evaluation trusts the compiler, not the kernel", ANYWHERE),
    (("bv_decide",), r"\bbv_decide\b", "bv_decide relies on native evaluation", ANYWHERE),
    (("ofReduce", "trustCompiler"), r"\bofReduceBool\b|\bofReduceNat\b|\btrustCompiler\b", "compiler-trust axiom", ANYWHERE),
    (("unsafe",), ALONE("unsafe"), "replaces checked code with unchecked code", CODE_ONLY),
    (("implemented_by", "extern"), r"(?:@\[|\battribute\s*\[)[^\]]*?(" + ALONE("(?:implemented_by|extern)") + ")",
     "replaces checked code with unchecked code", CODE_ONLY),
    (("partial",), ALONE("partial"), "the kernel never sees the body of a `partial` definition", CODE_ONLY),
    (("skipKernelTC", "sorryAx"), r"debug\.skipKernelTC|\bsorryAx\b", "switches off or imitates the kernel check", ANYWHERE),
    (("warn.sorry",), r"\bwarn\.sorry\b", "hides the warning for `sorry`", ANYWHERE),
    (("propext", "choice", "sound", "sorryAx"),
     r"\b(?:theorem|lemma|def|abbrev|axiom|opaque|instance)\s+(?:_root_\.)?(?:propext|Classical\.choice|Quot\.sound|sorryAx)\b",
     "redeclares a core name", CODE_ONLY),
    (("«",), r"«[^»]*(?:propext|choice|sound|sorry)[^»]*»", "quoted look-alike of a core name", CODE_ONLY),
]]
# The same idea for lakefile.toml, which can pass options to every file.
LAKEFILE_SHORTCUTS = [(re.compile(r"\bsorry\b"), "hides the warning for `sorry`"),
                      (re.compile(r"skipKernelTC"), "switches off or imitates the kernel check")]
NEVER_CLOSED = {"comment": "a comment that is never closed: everything after this line is hidden from the gate",
                "string": "a string that is never closed: the gate cannot tell where it ends",
                "readings": "a string with `{` in a file that has too many such strings: each can be an interpolated "
                            "string or a plain one, and they can be read in more ways than the gate follows. Write "
                            "the `{` of a plain string as `\\x7b`, or split the file"}

# --- reading Lean text ------------------------------------------------------------------------------------------
# Lean 4's lexical rules, as in `Lean/Parser/Basic.lean` and `Init/Meta/Defs.lean` of the toolchain.

def letterlike(c):
    o = ord(c)
    return (0x3b1 <= o <= 0x3c9 and o != 0x3bb or 0x391 <= o <= 0x3a9 and o not in (0x3a0, 0x3a3) or 0x3ca <= o <= 0x3fb
            or 0x1f00 <= o <= 0x1ffe or 0x2100 <= o <= 0x214f or 0x1d49c <= o <= 0x1d59f
            or 0xc0 <= o <= 0xff and o not in (0xd7, 0xf7) or 0x100 <= o <= 0x17f)

def id_rest(c):
    """Whether `c` can continue an identifier (so a `'` or `!` after it belongs to the name)."""
    o = ord(c)
    return (c.isascii() and (c.isalnum() or c in "_'!?")) or (o > 127 and (letterlike(c) or 0x2080 <= o <= 0x209c
                                                                         or 0x1d62 <= o <= 0x1d6a or o == 0x2c7c))

IN_CODE = re.compile(r"--|/-|[\"'«]")                   # where code stops being plain code
IN_INTERPOLATION = re.compile(r"--|/-|[\"'«{}]")
IN_COMMENT, IN_INTERPOLATED = re.compile(r"/-|-/"), re.compile(r'["\\{]')
CHARACTER = re.compile(r"'(?:\\(?:[\\\"'rnt]|x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4})|[^\\'])'", re.S)
BLANK, RUNS = re.compile(r"[^\n]"), re.compile(rb"\x00+|\x01+|\x02+")
INTERPOLATING = ("s!", "f!")                            # after these a string is an interpolated one, for certain
# (`m!` is not in the list: it belongs to the `Lean` library, so a file that does not import that may give the
# name another meaning. A string after it is read both ways, like any other string with a `{`.)
READINGS = 64                                           # how many ways of reading one file are followed at once
CODE, STRING, COMMENT = 0, 1, 2

def read(text):
    """Which parts of a Lean file are code, which are the contents of string literals and which are comments:
    (marks, problems). `marks` is a list of (start, end, kind) that covers the text in order, with kind CODE,
    STRING or COMMENT. `problems` is a list of (line, why): a comment or string that never ends, and a file
    with more ambiguous strings than the gate follows.

    What is recognised: `--` comments; `/- … -/` comments, doc comments included, nested to any depth; string
    literals with their escapes and gaps (a backslash hides whatever follows it); raw strings `r"…"`, `r#"…"#`
    with any number of `#`; interpolated strings, where the text between `{` and `}` is code again (with its
    own strings and comments); character literals, including `'"'` and `'\\"'`; names in « », inside which
    nothing means anything; and the `'` and `!` that belong to an identifier. A quote or comment opener means
    something only where Lean would look for one: inside a comment a quote is nothing, inside a string `--` is
    nothing.

    INTERPOLATED STRINGS. Whether `"…{…}…"` is an interpolated string is decided by Lean's parser, not by its
    lexer: it is one after `s!` and `f!` (with any white space and comments between), and also after `m!`,
    `dbg_trace`, `throwError`, `throwErrorAt ref`, `trace[…]`, `println!` and whatever syntax a project
    defines with `interpolatedStr`; anywhere else it is a plain string in which `{` is a character. The two
    readings can end the string in different places (`dbg_trace "{"--"}"; …` is one string and then code;
    `f "{" --"}"; …` is a string and then a comment), so a wrong guess hides code. The gate does not guess. A
    string without `{` reads the same both ways. A string after `s!` or `f!` is interpolated. Any other
    string with a `{` is read BOTH ways, and each reading is followed for as long as the two differ (they
    usually agree again within the line). A reading counts if it gets to the end of the file with every string
    and comment closed, as the reading of a file that Lean compiled does; a character is then marked with the
    most visible kind that any reading that counts gives it: CODE if one of them takes it as code. So nothing
    that Lean may read as code is hidden, whichever reading is Lean's. The price: where two readings both
    count, a word inside such a string, or in a comment after it, can be taken for code.

    A comment or string is reported as never closed only if no reading at all gets to the end of the file
    cleanly. If there are ever more than READINGS different readings to follow, the gate says so and reads
    the remaining ambiguous strings as plain ones."""
    n = len(text)
    never, gave_up, heads = [], [], {}
    CLEAN = "clean"                              # how a reading ends when nothing is left open; None when something is

    def starts_token(k):                    # an identifier beginning at k is not the tail of a longer one
        if k <= 0:
            return k == 0
        before = text[k - 2] if text[k - 1] == "." and k >= 2 else text[k - 1]
        return not (id_rest(before) or before == "»")

    # A reading is at a position, in one of two modes: "code", or "str" (the literal part of an interpolated
    # string). `nodes` says what it is inside: None at the top level; otherwise the interpolated strings one of
    # which it is in, each as (position of its quote, the `nodes` it was opened from, the `depth` there). In
    # code inside a string, `depth` counts the braces that are open (None at the top level, where they mean
    # nothing); `bang`: the last thing before this position, comments and white space aside, was `s!` or
    # `f!`. Readings in the same mode, position, depth and bang are followed as one.
    def step(mode, i, depth, bang, nodes):
        """Read on from one event to the next. Returns the ways to go on, each as (marks, where it leads):
        a reading (mode, position, depth, bang, nodes), or CLEAN or None at the end of the text."""
        if mode == "str":
            k = i
            while True:
                m = IN_INTERPOLATED.search(text, k)
                if not m:
                    never.extend((q, "string") for q, _, _ in nodes)
                    return [([(i, n, STRING)], None)]
                if m.group() != "\\":
                    break
                k = m.end() + 1                 # a backslash: whatever follows it is neither a quote nor a brace
            marks = [(i, m.start(), STRING), (m.start(), m.end(), CODE)]
            if m.group() == "{":
                return [(marks, ("code", m.end(), 0, False, nodes))]
            return [(marks, ("code", m.end(), d, False, back)) for back, d in {(back, d) for _, back, d in nodes}]    # the string ends
        m = (IN_CODE if nodes is None else IN_INTERPOLATION).search(text, i)
        if not m:
            if nodes is not None:
                never.extend((q, "string") for q, _, _ in nodes)
            return [([(i, n, CODE)], CLEAN if nodes is None else None)]
        j, t = m.start(), m.group()
        marks = [(i, j, CODE)]
        e = j
        while e > i and text[e - 1] in " \t\r\n":
            e -= 1
        if e > i:
            bang = text[max(e - 2, 0):e] in INTERPOLATING and starts_token(e - 2)
        if t == "--":
            k = text.find("\n", j)
            k = n if k < 0 else k
            return [(marks + [(j, k, COMMENT)], ("code", k, depth, bang, nodes))]
        if t == "/-":
            level, k = 1, j + 2
            while level:
                c = IN_COMMENT.search(text, k)
                if not c:
                    never.append((j, "comment"))
                    return [(marks + [(j, n, COMMENT)], None)]
                level, k = level + (1 if c.group() == "/-" else -1), c.end()
            return [(marks + [(j, k, COMMENT)], ("code", k, depth, bang, nodes))]
        if t == '"':
            return [(marks + more, to) for more, to in string(j, depth, bang, nodes)]
        if t == "«":
            k = text.find("»", j) + 1 or j + 1
        elif t == "'":
            c = None if j and (id_rest(text[j - 1]) or text[j - 1] == "»") or text[j + 1:j + 2] == "'" else CHARACTER.match(text, j)
            k = c.end() if c else j + 1
        else:
            k = j + 1
        marks.append((j, k, CODE))
        if t == "{":
            return [(marks, ("code", k, depth + 1, False, nodes))]
        if t == "}":
            return [(marks, ("code", k, depth - 1, False, nodes) if depth else ("str", k, None, False, nodes))]
        return [(marks, ("code", k, depth, False, nodes))]

    def string(j, depth, bang, nodes):          # text[j] == '"', in code: which kind of string starts here?
        quote, after = (j, j + 1, CODE), lambda k: ("code", k, depth, False, nodes)
        k = j
        while k > 0 and text[k - 1] == "#":
            k -= 1
        if k > 0 and text[k - 1] == "r" and starts_token(k - 1):      # a raw string
            close = '"' + "#" * (j - k)
            end = text.find(close, j + 1)
            if end < 0:
                never.append((j, "string"))
                return [([quote, (j + 1, n, STRING)], None)]
            return [([quote, (j + 1, end, STRING), (end, end + len(close), CODE)], after(end + len(close)))]
        k, brace, end = j + 1, False, None           # read as a plain string: where it ends, and whether it has a `{`
        while end is None:
            m = IN_INTERPOLATED.search(text, k)
            if not m:
                break
            if m.group() == '"':
                end = m.start()
            elif m.group() == "\\":
                k = m.end() + 1
            else:
                brace, k = True, m.end()
        if brace and not bang and len(heads) >= READINGS:
            gave_up.append(j)
            brace = False
        ways = []
        if not (brace and bang):                     # the plain reading
            if end is None:
                never.append((j, "string"))
                ways.append(([quote, (j + 1, n, STRING)], None))
            else:
                ways.append(([quote, (j + 1, end, STRING), (end, end + 1, CODE)], after(end + 1)))
        if brace:                                    # the interpolated reading
            ways.append(([quote], ("str", j + 1, None, False, frozenset([(j, nodes, depth)]))))
        return ways

    def flatten(over):
        """Marks that overlap, as marks that do not: each character gets the most visible kind any of them gives it."""
        lo, hi = min(a for a, _, _ in over), max(b for _, b, _ in over)
        kinds = bytearray([COMMENT]) * (hi - lo)
        for kind in (STRING, CODE):
            for a, b, k in over:
                if k == kind:
                    kinds[a - lo:b - lo] = bytes([kind]) * (b - a)
        return [(lo + m.start(), lo + m.end(), kinds[m.start()]) for m in RUNS.finditer(kinds)]

    # While there is one reading, its marks are final. From the first string that can be read two ways, every
    # piece read is kept with the reading it belongs to (`pieces`: the reading it comes from, the one it leads
    # to, its marks), and the reading furthest behind is taken a step further, until one reading is left or the
    # text ends. Then only the pieces that lead to that reading count (at the end of the text: to a clean end,
    # if there is one), and the marks of those are laid over each other.
    marks, clean, pieces, ids, fresh = [], False, None, {}, itertools.count(1)
    heads[("code", 0, None, False)] = None
    while heads:
        if pieces is None:
            key, nodes = heads.popitem()
            ways = step(*key, nodes)
            if len(ways) == 1:
                more, to = ways[0]
                marks += more
                if isinstance(to, tuple):
                    heads[to[:4]] = to[4]
                clean = clean or to is CLEAN
                continue
            pieces, ids, source, ended = [], {}, 0, False
        else:
            key = min(heads, key=lambda h: h[1])
            nodes, source = heads.pop(key), ids.pop(key)
            ways = step(*key, nodes)
        for more, to in ways:
            if isinstance(to, tuple):
                k = to[:4]
                if k in heads:
                    heads[k] = to[4] if heads[k] is None else heads[k] | to[4]
                else:
                    heads[k], ids[k] = to[4], next(fresh)
                to = ids[k]
            pieces.append((source, to, more))
        ended = any(to is CLEAN for _, to in ways) or ended
        if not heads or len(heads) == 1 and not ended:
            # The readings that count: the one that is left; at the end of the text those that ended cleanly, and
            # if none did, every one (the file is reported, and nothing in it is passed over).
            counts, keep = set(ids.values()) or ({CLEAN} if ended else {None}), []
            for source, to, more in reversed(pieces):
                if to in counts:
                    keep += more
                    counts.add(source)
            marks += flatten(keep)
            clean, pieces = clean or ended, None
    line = lambda i: text.count("\n", 0, i) + 1
    problems = set() if clean else {(line(i), NEVER_CLOSED[what]) for i, what in never}
    problems |= {(line(i), NEVER_CLOSED["readings"]) for i in gave_up[:1]}
    return [m for m in marks if m[0] < m[1]], sorted(problems)

def render(text, marks, strings=True):
    """`text` with its comments blanked out, and with strings=False the contents of string literals too.
    Line numbers are kept, and so is the position of every character that is left."""
    show = STRING if strings else CODE
    return "".join(text[a:b] if kind <= show else BLANK.sub(" ", text[a:b]) for a, b, kind in marks)

def lex(text, strings=True):
    """`text` with its comments blanked out (and with strings=False the contents of string literals too), line
    numbers kept; and a list of (line, why) for what the reading could not settle. See `read`."""
    marks, problems = read(text)
    return render(text, marks, strings), problems

def sources(*tops):
    return [f for top in tops for f in sorted((ROOT / top).rglob("*.lean"))]

def shortcuts():
    found = []
    for f in sources(*SCANNED):
        raw = f.read_text(errors="replace")
        marks, opened = read(raw)
        hits, texts = {(line, len(SHORTCUTS), why) for line, why in opened}, {}
        for k, (lits, pat, why, where) in enumerate(SHORTCUTS):
            if any(l in raw for l in lits):
                if where not in texts:
                    texts[where] = render(raw, marks, strings=where)
                hits |= {(texts[where].count("\n", 0, m.start(m.lastindex or 0)) + 1, k, why) for m in pat.finditer(texts[where])}
        found += [f"SHORTCUT     {f.relative_to(ROOT)}:{line}   ({why})" for line, _, why in sorted(hits)]
    try:
        toml = (ROOT / "lakefile.toml").read_text(errors="replace").splitlines()
    except OSError:
        toml = []
    for i, line in enumerate(toml, 1):
        found += [f"SHORTCUT     lakefile.toml:{i}   ({why})" for pat, why in LAKEFILE_SHORTCUTS if pat.search(re.sub(r"#.*", "", line))]
    return found

def packages():
    """Outside packages. The gate replays and scans this project's own files only, and takes Mathlib on trust;
    any other package would be trusted without a look. So: no `lakefile.lean` (a build file written in Lean can
    run anything), exactly one `require` in lakefile.toml, for Mathlib, and nothing in lake-manifest.json but
    Mathlib from its own repository and the packages Mathlib's own manifest lists, at the versions it lists."""
    vendor = "copy the reviewed .lean files you need into vendor/ instead (docs/5-foundations.md)"
    found = []
    if (ROOT / "lakefile.lean").exists():
        found.append("PACKAGE      lakefile.lean   (a build file written in Lean can run any program and add any "
                     "package; configure the build in lakefile.toml only)")
    try:
        toml = re.sub(r"#.*", "", (ROOT / "lakefile.toml").read_text())
    except OSError:
        toml = ""
    tables = re.split(r"^\s*\[", toml, flags=re.M)
    required = [re.search(r"""^\s*name\s*=\s*["']([^"']*)["']""", t, flags=re.M) for t in tables
                if re.match(r"""\[\s*["']?require["']?\s*\]\]""", t)]
    names = [m.group(1) if m else "?" for m in required]
    for n in names:
        if n != "mathlib":
            found.append(f"PACKAGE      lakefile.toml   (requires the package `{n}`; the only package allowed is "
                         f"Mathlib: {vendor})")
    if len(re.findall(r"\brequire\b", toml)) != len(names) or names.count("mathlib") > 1:
        found.append("PACKAGE      lakefile.toml   (mentions `require` in a way the gate cannot read; keep exactly "
                     "one [[require]] table, for Mathlib)")
    try:
        listed = json.loads((ROOT / "lake-manifest.json").read_text())["packages"]
        if not (isinstance(listed, list) and all(isinstance(p, dict) for p in listed)):
            raise ValueError
    except OSError:
        listed = []                    # no manifest: lake writes one as soon as there is a package
    except (ValueError, KeyError, TypeError):
        return found + ["PACKAGE      lake-manifest.json   (cannot be read; restore it from git)"]
    try:
        own = json.loads((ROOT / ".lake" / "packages" / "mathlib" / "lake-manifest.json").read_text())["packages"]
        own = {p["name"]: (p.get("url"), p.get("rev")) for p in own}
    except (OSError, ValueError, KeyError, TypeError):
        own = {}
    for p in listed:
        n = p.get("name")
        if n == "mathlib":
            ok = p.get("type") == "git" and not p.get("inherited") and re.fullmatch(MATHLIB, p.get("url") or "")
        else:
            ok = p.get("inherited") is True and own.get(n) == (p.get("url"), p.get("rev"))
        if not ok:
            found.append(f"PACKAGE      lake-manifest.json   (the package `{n}` is not Mathlib from its own "
                         f"repository, nor one of the packages Mathlib itself uses at the version it uses: {vendor})")
    return found

SMALL_GB = 12
def memory_gb(sysconf=None, sysctl=None):
    """The memory this computer has, in GB, as the operating system reports it; None if it does not say. (The
    two ways of asking can be given, so that the tests can stand in for another system.)"""
    try:
        sysconf = sysconf or os.sysconf
        return sysconf("SC_PHYS_PAGES") * sysconf("SC_PAGE_SIZE") / 2 ** 30
    except (AttributeError, ValueError, OSError):
        pass
    try:                                            # (macOS, where the first way is not always there)
        sysctl = sysctl or (lambda: subprocess.run(["sysctl", "-n", "hw.memsize"], stdout=subprocess.PIPE,
                                                   stderr=subprocess.DEVNULL).stdout.decode())
        return int(sysctl().strip()) / 2 ** 30
    except (OSError, ValueError):
        return None

def side_by_side(most):
    """How many Lean processes the gate runs at a time: `most`, or one on a computer with under SMALL_GB of
    memory, where several at once are stopped by the system (docs/6-pacing.md, "Memory")."""
    gb = memory_gb()
    return 1 if gb is not None and gb < SMALL_GB else most

def child_env(environ=None):
    """The environment of the commands the gate runs. On a small computer `lake build` is held to one file at a
    time (LEAN_NUM_THREADS=1; by default it compiles as many side by side as there are cores), unless whoever
    runs the gate has set that variable themselves."""
    env = dict(os.environ if environ is None else environ)
    if side_by_side(2) == 1:
        env.setdefault("LEAN_NUM_THREADS", "1")
    return env

def run(cmd, apart=False):
    """Run a command in the project's folder: (exit code, everything it printed). With apart=True, what it
    printed as its answer and what it printed as messages are returned separately."""
    try:
        p = subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=child_env())
    except OSError as e:
        return 1, (("", str(e)) if apart else str(e))
    out, err = p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
    return p.returncode, ((out, err) if apart else out + err)

# --- what Lean says ---------------------------------------------------------------------------------------------

def facts(claims, decls=False, todo=False, thorough=False, sweep=False):
    """Build the project and ask Lean, in one process, for everything the gate needs (tools/Facts.lean):
    the project's compiled modules (with the compiled file Lean really loads for each, and what each imports),
    each claim's axioms and fingerprint, what the kernel does not stand behind among the project's declarations
    (`flags`: name, module, what, and for a `partial` one the place where it was declared), and on request
    which declarations rest on more than the standard axioms (`sweep`, giving `rest`), every declaration
    (`decls`) and the work queue (`todo`). Axioms are found by following every proof of this project that is
    under what was asked about; for a declaration of Mathlib or Lean's core, the list Lean recorded when that
    library was compiled is used, unless `thorough` (the final check), which follows those proofs too. Also
    kept: the places where the build warned that a declaration uses `sorry` (`warned`; lake repeats the
    warnings of files it does not compile again), and the source file of each compiled module (`sources`, see
    `tie`)."""
    # Every source file under Library/ and Papers/ is named to lake as something to build, whatever the default
    # targets of lakefile.toml are: a file that `lake build` alone would skip keeps an old compiled file, and
    # the gate would read that. (What these files import, in vendor/ for instance, lake brings up to date too.)
    mods = [".".join(f.relative_to(ROOT).with_suffix("").parts) for f in sources("Library", "Papers")]
    code, log = run(["lake", "build"] + ["+" + m for m in mods])
    if code != 0:
        sys.exit("The project does not build. Fix that first:\n" + log[-3000:] + ("\n(Every .lean file under Library/ and "
                 "Papers/ is compiled, so each must belong to a library of lakefile.toml.)" if "unknown module" in log else ""))
    warned = sorted({(os.path.normpath(p), int(l)) for p, l in re.findall(r"(?m)^warning: (\S.*?):(\d+):\d+: declaration uses ", log)})
    d = ROOT / ".check"; d.mkdir(exist_ok=True)
    (d / "facts.request").write_text("".join(f"IMPORT {m}\n" for m in mods) + "".join(f"CLAIM {c}\n" for c in claims)
                                     + ("DECLS\n" if decls else "") + ("TODO\n" if todo else "") + ("SWEEP\n" if sweep else "")
                                     + ("FOLLOW-EVERY-PROOF\n" if thorough else ""))
    code, (log, messages) = run(["lake", "env", "lean", "--run", "tools/Facts.lean", ".check/facts.request"], apart=True)
    F = types.SimpleNamespace(modules={}, oleans={}, claims={}, nodes={}, decls={}, todo=[], axioms=[], followed=0,
                              flags=[], rest=[], warned=warned, sources={}, mods=mods, consts={})
    consts, found, rest = {}, {}, []
    for line in log.split("\n"):
        w = line.split(" ")
        if w[0] == "MODULE": F.modules[w[1]] = w[2:]
        elif w[0] == "OLEAN": F.oleans[w[1]] = ROOT / line.split(" ", 2)[2]
        elif w[0] == "CONST":
            n = int(w[5])
            consts[w[1]] = (w[3] == "1", w[4], w[6:6 + n], line.split(" ", 6 + n)[-1])     # aux?, block, mentions, text
        elif w[0] == "CLAIM": found[int(w[1])] = w[2:]
        elif w[0] == "DECL": F.decls[w[1]] = {"module": w[2], "kind": w[3], "axioms": set(w[4:])}
        elif w[0] == "TODO": F.todo.append((w[1], w[2], w[3:]))
        elif w[0] == "OWNAXIOM": F.axioms.append((w[1], w[2]))
        elif w[0] == "FLAG": F.flags.append((w[1], w[2], w[3], tuple(map(int, w[4:8])) if len(w) == 8 else None))
        elif w[0] == "REST": F.rest.append((w[1], w[2], w[3:]))
        elif w[0] == "FOLLOWED": F.followed = int(w[1])
        elif line != "DONE": rest.append(line)
    missing = [m for m in mods if m not in F.modules]
    if code != 0 or "DONE" not in log.split("\n") or len(found) != len(claims) or missing:
        sys.exit("Could not inspect the project" + (f" (the compiled file of {missing[0]} is not inside this folder, "
                 "so the gate cannot replay it; leave lake's build folder where it is)" if missing and code == 0 else "")
                 + ":\n" + (messages + "\n".join(rest))[-3000:])
    F.sources, F.consts = tie(F), consts
    # A declaration's hash: SHA-256 of its canonical text, in which each mention of an auxiliary declaration
    # that Lean made up (`@name`, flagged by Facts.lean) is replaced by that declaration's own hash.
    aux = {n for n, c in consts.items() if c[0]} - {f[0] for f in found.values()}
    hashes = {}
    def digest(n, above=()):
        if n not in hashes:
            if n in above:
                sys.exit(f"Could not inspect the project: {n} is defined in terms of itself.")
            words = [("@=" + digest(w[1:], above + (n,))) if w[:1] == "@" and w[1:] in aux else w
                     for w in consts[n][3].split(" ")]
            hashes[n] = hashlib.sha256(" ".join(words).encode("utf-8")).hexdigest()
        return hashes[n]
    # The definitions under the claims form a graph of blocks (a block is one declaration, or an inductive type
    # with its constructors). Each block gets a node: the hashes of its declarations (`parts`) and, by name, the
    # hashes of the nodes of the blocks it mentions (`uses`). A node's hash therefore covers everything under it,
    # and each block is hashed once, however many claims rest on it.
    members, used, deep = {}, {}, {}
    for n in consts:
        if n not in aux:
            members.setdefault(consts[n][1], []).append(n)
    def uses(b):                                # the blocks that `b` mentions, looking through auxiliary declarations
        out, seen, queue = set(), set(), [d for n in members[b] for d in consts[n][2]]
        while queue:
            d = queue.pop()
            if d not in seen:
                seen.add(d)
                if d in aux: queue.extend(consts[d][2])
                elif consts[d][1] != b: out.add(consts[d][1])
        return sorted(out)
    def settle(root):                           # hash `root` and every block under it, lowest first; no recursion
        stack, opened = [root], set()
        while stack:
            b = stack[-1]
            if b in deep:
                stack.pop()
                continue
            used.setdefault(b, uses(b))
            waiting = [u for u in used[b] if u not in deep]
            if waiting and b in opened:
                sys.exit(f"Could not inspect the project: {b} is defined in terms of itself.")
            opened.add(b)
            stack.extend(waiting)
            if not waiting:
                node = {"parts": {n: digest(n) for n in sorted(members[b])}, "uses": {u: deep[u] for u in used[b]}}
                deep[b] = fingerprint(node)
                F.nodes[deep[b]] = node
        return F.nodes[deep[root]]
    own, spelled = {a for a, _ in F.axioms}, {}
    for i, c in enumerate(claims):
        if found[i] == ["MISSING"]:
            F.claims[c] = None
            continue
        name, kind, module = found[i][:3]
        axioms, node = set(found[i][3:]), settle(consts[name][1])
        F.claims[c] = {"kind": kind, "module": module, "open": "sorryAx" in axioms, "name": name,
                       "nonstandard": sorted(a for a in axioms if a in own or a not in STANDARD | {"sorryAx"}),
                       "print": {"statement": fingerprint(node["parts"]), "depends": node["uses"]}}
        spelled.setdefault(name, []).append(c)
    twice = [sorted(set(cs)) for cs in spelled.values() if len(set(cs)) > 1]
    if twice:
        # Lean finds one declaration under several spellings (`P.x`, `P.«x»`, a private one by its short name).
        # Listed under two of them it would be counted as two claims, and a review row for one spelling would
        # say nothing about the other.
        sys.exit("claims.txt lists one declaration under more than one name: " + "; ".join(" and ".join(cs) for cs in twice[:5])
                 + (" …" if len(twice) > 5 else "") + ". List each declaration once, under one spelling (the same one in "
                 "every paper's claims.txt, if it is a claim of more than one paper), and use that spelling in "
                 "REVIEW.md and RESULTS.md too.")
    return F

def fingerprint(entry):
    """One hash for a lock entry or for a node."""
    return hashlib.sha256(json.dumps(entry, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()

def reviewed_as(fact):
    """The fingerprint a review row must carry: the hash of the claim's lock entry, which covers the statement
    and, through the nodes, every definition under it."""
    return fingerprint(fact["print"])

# --- the statements, written out to be translated back -----------------------------------------------------------
# The one check that is the mathematician's own is to read what the main statements say, translated back from
# Lean into plain mathematics by an agent that has not seen the paper, against the paper (docs/9-finishing.md).
# That is worth as much as the text the translator was given. So the gate writes that text itself, from the
# compiled declarations (tools/Text.lean), and ties everything that follows to it by one short number.

BACK = "back-translation"
BACK_FILES = ("TEXT.md", "LEAN.md", "NAMES.md")
LEGEND = """This is Lean 4 with the Mathlib library. Each declaration below is printed as Lean itself holds it after
reading the source: every variable is bound where it is used, coercions (`↑`, with the type coerced to) and
the types of numerals are written out, and nothing is abbreviated by an `open`, a `variable` or notation of
the project these come from.

Names of the form `Def3`, `Thm9`, `Structure5`, `Structure5.field2`, `Class2`, `Inst4`, `Inductive7.ctor1`,
`Const8` and `a1`, `a2`, … stand for names that are withheld; every other name is Lean's or Mathlib's own.

What Lean does not print, and how to read the text all the same:
- Implicit arguments (those a definition binds in braces, `{C : ℝ}`). One is left out only where the types
  say what it is: match the type the definition asks of an argument that is printed (`i : Fin n`) with the
  type that argument has in the text (`Fin 4`), and what you get (`n` is 4) is the value that is meant. That
  has been checked at each place. Where it cannot be read so, the text shows it: `@f c x` is `f x` with every
  argument written out, in the order in which the definition binds them, and `(∅ : Set ℕ)` is a term printed
  with its type. Where an argument that is left out is a declaration of this text that the text does not
  otherwise show, a line under the declaration says so.
- Instance arguments. An operation printed without `@`, such as `dist x y`, uses the only instance there can
  be at that place: the one variable in scope that provides it, whether bound as `[MetricSpace X]` or as
  `(m : MetricSpace X)`, or, where no variable does, the library's instance for the type. Wherever there is a
  choice (two variables that both provide a metric, a variable and the library), and wherever a term uses
  anything else, the instance is written out in full, with `@`. Where the instance is a declaration of this
  text, a line under the declaration names it. (Which instance of `Decidable` an `if` uses is never shown: it
  does not change the value.)
- Universe levels, except where no argument shows them: `Def3.{0}` is `Def3` at universe level 0, the levels
  in the order of the parameters in its heading, `def Def3.{u, v}`.
- Proofs. `⋯` stands for a proof, and the statement it proves is written beside it.

Precedence, where it is easy to misread. `∑`, `∏`, `∑'` and `∏'` bind more tightly than `+` and less tightly
than `*`: `∑ i, f i + c` is `(∑ i, f i) + c`, and `∑ i, f i * c` is `∑ i, (f i * c)`. The other binders of
this kind (`∫`, `∫⁻`, `⨆`, `⨅`, `⋃`, `⋂`) take in everything up to the next relation sign (`=`, `≤`, `∈`,
`⊆`): `∫ x, f x + c` is `∫ x, (f x + c)`. `∀`, `∃` and `fun` take in everything to their right. Lean has
printed parentheses wherever the other reading is the one meant.

A line that begins with `--` under a declaration says something the printed text does not show. The
declarations come lowest first: each uses only Mathlib and the ones above it (those that are defined together
refer to one another, and a line under each says so)."""
VERSION = r"[0-9a-f]{16}-[0-9a-f]{8}"

def main_names(pdir):
    """The names in sources/<paper>/main.txt, in order: the main statements, the ones translated back for the
    mathematician. One Lean name per line, as in claims.txt; None if there is no such file."""
    f = pdir / "main.txt"
    if not f.is_file():
        return None
    lines = [l.strip() for l in f.read_text(encoding="utf-8-sig", errors="replace").splitlines()]
    return list(dict.fromkeys(l for l in lines if l and not l.startswith("#")))

def text_version(F, names):
    """The first half of a text version, a short number for "these statements, as they are now": it changes
    when the list of main statements changes, when the fingerprint of one of them changes (so: its statement,
    or any definition of this project under it), and when what writes the text does (tools/Text.lean, the Lean
    version, Mathlib). Computing it needs no run of Lean beyond what the gate has done already, so every run
    can tell that the text on file is out of date. The second half is a hash of the text itself (`translation`):
    the translator's answer carries both, and so answers exactly the text that Lean prints now."""
    h = hashlib.sha256()
    for f in ("tools/Text.lean", "lean-toolchain", "lake-manifest.json"):
        h.update(hashlib.sha256((ROOT / f).read_bytes() if (ROOT / f).is_file() else b"").digest())
    for n in names:
        h.update(n.encode("utf-8") + b"\0" + reviewed_as(F.claims[n]).encode() + b"\n")
    return h.hexdigest()[:16]

def written_out(F, names):
    """The claims `names` and every declaration of this project under them, written out by Lean
    (tools/Text.lean): (the text with placeholders for this project's names, the text with the real names,
    rows of (placeholder, kind, name as tools/Facts.lean writes it, name as Lean prints it) for every name that
    was replaced, and for each claim the names, as tools/Facts.lean writes them, of what is under it).
    "Under them" is what the fingerprint covers: the same walk, from the same answer of tools/Facts.lean."""
    order, seen, below = [], set(), {}
    for c in names:
        mine, stack = set(), [(F.claims[c]["name"], False)]
        while stack:                                # everything under this claim, for the page
            n, _ = stack.pop()
            if n not in mine:
                mine.add(n)
                stack.extend((d, False) for d in F.consts[n][2])
        below[c] = mine
        stack = [(F.claims[c]["name"], False)]
        while stack:                                # lowest first, without recursion
            n, done = stack.pop()
            if done:
                if not F.consts[n][0]:              # (what Lean made up, `match_1` and the like, is not written out)
                    order.append(n)
            elif n not in seen:
                seen.add(n)
                stack.append((n, True))
                stack.extend((d, False) for d in reversed(F.consts[n][2]) if d not in seen)
    d = ROOT / ".check"; d.mkdir(exist_ok=True)
    (d / "text.request").write_text("".join(f"IMPORT {m}\n" for m in F.mods) + "".join(f"PRINT {n}\n" for n in order)
                                    + "ANON .check/text.anon\nREAL .check/text.real\n")
    code, (log, messages) = run(["lake", "env", "lean", "--run", "tools/Text.lean", ".check/text.request"], apart=True)
    lines = log.split("\n")
    if code != 0 or "DONE" not in lines:
        sys.exit("Could not write out the statements (tools/Text.lean):\n" + (messages + log)[-3000:])
    leaks = [l.split(" ", 1)[1] for l in lines if l.startswith("LEAK ")]
    if leaks:
        sys.exit("Could not write out the statements with their names withheld: a statement, or a definition under "
                 "one, uses " + ", ".join(leaks[:8]) + (" …" if len(leaks) > 8 else "")
                 + (" (⏎ stands for a line break in the name)" if any("⏎" in l for l in leaks) else "")
                 + ", which is not written out, or the text Lean printed still shows that name. Nothing was written. "
                 "(Three known causes. A definition or an instance named as Lean names its own helpers, with a part "
                 "that begins with `_` or is `match_1`, `proof_1` or `eq_1`: such a declaration is kept off the page, "
                 "so give it another name. A declaration with no namespace whose name is also the name of a bound "
                 "variable: put the paper's declarations in a namespace. A helper declaration of Lean's making that "
                 "Lean shows by name inside a statement: state it so that the helper is not needed, or file an issue "
                 "of kind \"environment\" with this message, docs/7-issues.md.)")
    rows = [tuple(w[1:]) for w in (l.split(" ", 4) for l in lines) if w[0] == "NAME" and len(w) == 5]
    anon, real = (d / "text.anon").read_text(), (d / "text.real").read_text()
    # A name is written on one line. Lean takes a line break in a name (`«a⏎b»`) and prints it as one: in the
    # text such a name could end the code block the text is shown in, pass for the heading of another
    # declaration, or put any line it likes under one. The printer says which declaration is named so, or has a
    # variable, a field or a universe parameter named so (`BREAK`, with `⏎` for the break). Its answer is held
    # to its form besides: a name that does not end on its line (its `«` is then without a `»`; what follows
    # could pass for a line about another declaration), and the lines must be those asked for, one for each,
    # in order.
    cut = [name for _, _, _, name in rows if name.count("«") != name.count("»")]
    inside = [l.split(" ", 1)[1] for l in lines if l.startswith("BREAK ")]
    if (cut or inside or [token for _, _, token, _ in rows] != order or len(items_of(real)) != len(items_of(anon))
            or re.search(r"(?m)^[ \t]*(?:`{3,}|~{3,}[ \t]*$)", real + "\n" + anon)):
        where = (f"the declaration whose name begins {cut[0]!r}" if cut else
                 "a declaration or a variable" if not inside else
                 f"the declaration {inside[0]!r}, where ⏎ stands for the line break" if "⏎" in inside[0] else
                 f"a variable, a field or a universe parameter of {inside[0]}, or a declaration that it names")
        sys.exit("Could not write out the statements: a name in the Lean source holds a line break "
                 f"({where}). A name is written on one line: with a line break in it, the text Lean prints could show "
                 "a line that is not there, to the translator and on the mathematician's page. Nothing was written. "
                 "Rename what is named so.")
    m = unprinting(real)              # (the other text is this one with names replaced: it holds nothing more)
    if m:
        text = "\n" + real + "\n"           # (each declaration is under a line `-- its name`, the first one too)
        at = text.rfind("\n-- ", 0, m.start() + 1)
        which = text[at + 4:text.find("\n", at + 1)].strip() if at >= 0 else "a declaration"
        sys.exit(f"Could not write out the statements: the text Lean printed for {which} holds a character that "
                 f"does not print (U+{ord(m.group()):04X}). Such a character hides in the text or changes the order in "
                 "which a line is shown, to the translator and on the mathematician's page, so nothing was written. "
                 "It stands in a name or in a string of the Lean source: write the source without it.")
    # Every name that is shown goes into NAMES.md and onto the page as it is, the names of the definitions
    # under a claim too: each is held to what a claim's own name is held to (`claim_names`).
    odd = [name for _, _, _, name in rows if not is_name(name)]
    if odd:
        sys.exit(f"Could not write out the statements: {odd[0]!r} cannot be shown as a Lean name"
                 + (f" (and {len(odd) - 1} more)" if len(odd) > 1 else "") + ". It is the name of a declaration under a "
                 "main statement, or of a field or constructor of one, and goes on the mathematician's page as it is: "
                 "a name that holds a backtick or two spaces in a row cannot. Nothing was written. Rename the "
                 "declaration.")
    return anon, real, rows, below

def items_of(body):
    """The declarations of a text written by tools/Text.lean, in order: [(heading, text)]. Each begins with a
    line `-- <name>` at the very start of a line; every other line of a declaration is indented or is its
    first line."""
    out = []
    for line in body.split("\n"):
        if line.startswith("-- "):
            out.append([line[3:].strip(), []])
        elif out:
            out[-1][1].append(line)
    return [(head, "\n".join(lines).strip("\n")) for head, lines in out]

def fenced(text):
    """What stands inside the one code fence of TEXT.md or LEAN.md."""
    m = re.search(r"(?ms)^````lean\n(.*?)^````[ \t]*$", text)
    return m.group(1) if m else ""

def text_hash(anon, real):
    """The second half of a text version: a short hash of the two texts as they stand in TEXT.md and LEAN.md."""
    return hashlib.sha256((anon + "\0" + real).encode("utf-8")).hexdigest()[:8]

def translation(F, names):
    """What `--translate` writes into sources/<paper>/back-translation/: (text version, {file name: contents})."""
    anon, real, rows, below = written_out(F, names)
    part = [n for n in names if any(kind == "part" and token == F.claims[n]["name"] for _, kind, token, _ in rows)]
    if part:
        sys.exit(f"{part[0]} is a part of another declaration (a field of a structure, a constructor): it is shown where "
                 "that declaration is written out. Name the structure or the type in main.txt instead.")
    fence = lambda body: "````lean\n" + body.rstrip("\n") + "\n````\n"
    version = text_version(F, names) + "-" + text_hash(fenced(fence(anon)), fenced(fence(real)))
    head = f"Text version: {version}\n\n"
    main = {F.claims[n]["name"]: n for n in names}
    what = lambda kind, token: ("a part of the declaration it is named after" if kind == "part" else
                                "a main statement" if token in main else "under a main statement")
    bar = lambda name: name.replace("|", "\\|")      # (a name between «» may hold a bar: written `\|` in a table)
    table = ("| Placeholder | Name in Lean | What it is |\n|---|---|---|\n"
             + "".join(f"| `{ph}` | `{bar(name)}` | {what(kind, token)} |\n" for ph, kind, token, name in rows))
    written = [ph for ph, _ in items_of(anon)]              # the declarations that are written out, lowest first
    of = {token: ph for ph, kind, token, name in rows}
    rests = ("| Main statement | Lean name | Rests on |\n|---|---|---|\n"
             + "".join("| `{}` | `{}` | {} |\n".format(of[F.claims[n]["name"]], bar(n), ", ".join(
                 f"`{ph}`" for ph in written if ph != of[F.claims[n]["name"]] and ph in {of.get(t) for t in below[n]})
                 or "nothing of this project") for n in names))
    # The page is made from NAMES.md as it is read back from the file. A name can pass for a Lean name and
    # still make a table that the gate will not read (a backslash before a bar, `<!--`): then the page would
    # never be written, with no word of why. So what was written is read here, once, before anything is on file.
    files = {"TEXT.md": head + LEGEND + "\n\n" + fence(anon),
             "LEAN.md": head + "The same declarations under this project's own names, as Lean holds them. Written by "
                        "`tools/check.py --translate`; do not edit.\n\n" + fence(real),
             "NAMES.md": head + "Which name each placeholder of TEXT.md stands for, and which declarations each main "
                         "statement rests on. Not for the translator. Written by `tools/check.py --translate`; do "
                         "not edit.\n\n" + table + "\n" + rests}
    if names_listed(files["NAMES.md"]) is None:
        lost = [name for name in [name for _, _, _, name in rows] + list(names)
                if (names_listed(f"| Placeholder | Name in Lean | What it is |\n|---|---|---|\n| `x` | `{bar(name)}` | y |\n")
                    or ({}, []))[0] != {"x": name}]
        sys.exit("Could not write out the statements: " + (", ".join(repr(n) for n in dict.fromkeys(lost[:5])) or "a name")
                 + " cannot be written into the table of names (sources/…/back-translation/NAMES.md) so that it is read "
                 "back as it is: a backslash before a bar, or the beginning of an HTML comment, in a name between `«` and "
                 "`»`. Nothing was written. Rename the declaration.")
    return version, files

def names_listed(text):
    """What a NAMES.md says, read as the gate reads any table: ({placeholder: Lean name}, [(placeholder of a
    main statement, its Lean name, [placeholders it rests on])]); None if the gate cannot be sure how to read
    the file."""
    cell = lambda c: c.strip().strip("`").replace("\\|", "|")
    name, main = {}, []
    listed, unread = tables(text)
    if unread:
        return None
    for t in listed:
        heads = [column(c) for c in t.head]
        for _, raw in t.rows:
            if heads[:1] == ["placeholder"] and len(raw) >= 2:
                name[cell(raw[0])] = cell(raw[1])
            elif heads[:1] == ["main statement"] and len(raw) >= 3:
                main.append((cell(raw[0]), cell(raw[1]), re.findall(r"`([^`]+)`", raw[2])))
    return name, main

def translatable(P_names, status_of, lock, F, rows, names):
    """Why the main statements cannot be written out yet, as a list of reasons; empty when they can."""
    why = []
    for n in names:
        fact = F.claims.get(n) if n in P_names else None
        if n not in P_names:
            why.append(f"{n} is not listed in claims.txt: a main statement is one of the paper's claims, spelled as there")
        elif fact is None:
            why.append(f"{n} is listed in claims.txt but is not a declaration of the project")
        elif frozen(lock.claims.get(n)) != fact["print"] or unreviewed(n, fact, rows):
            why.append(f"{n} is not reviewed and frozen in its present form: only a statement that has passed its "
                       "review is translated back")
    return why

HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(\S.*?)[ \t]*#*[ \t]*$")
def sections(text, keys):
    """The sections of a Markdown file that are headed by one of `keys`: ({key: body}, what is wrong with the
    file, as a list of sentences). A section starts at a heading line (`#` to `######`) whose text is the key
    and nothing else, plain or between backticks or bold marks, with or without a colon or full stop after it,
    and runs to the next such heading. Other headings are part of the body, with one exception: a heading that
    begins with a key and goes on is reported, because it cannot be told whether it starts that key's section.

    The bodies are put on the mathematician's page as they are, so nothing in one may reach past its end. The
    gate does not try to read Markdown as the programs that show it do, which differ: it takes one strict form
    and reports the rest. A code block is fenced by a line of three or more backticks or tildes at the very
    beginning of a line (the opening line may name a language, and with backticks holds no other backtick) and
    closed by such a line with nothing else on it; any other line that begins with such a mark, after spaces, a
    quotation mark or a list mark, or inside a code block, is reported. Lines inside a code block are never
    headings, and a block must be closed in the section it is opened in. A displayed formula is held to one
    form in the same way (DISPLAY_FORM): one line that begins and ends with `$$`, with no other `$` and no
    backtick in it and no backslash before the closing `$$`, between two empty lines. The programs differ on
    everything else: one takes `$$` at the start of a line for the start of a block that runs to the next line
    ending in `$$`, another to the next line that is `$$` and nothing else, others pair `$$` within a paragraph
    and skip those in code or after a backslash, and one typesets only a formula that is a paragraph by itself.
    Written in this form the formula begins and ends in its line for all of them, so none takes in what
    follows it. A `$$` anywhere else, and one in a code block, is reported. A key that heads two sections is
    reported, and so is a key that is underlined (`===`, `---`) to make a heading of it."""
    found, wrong, at, fence = {}, [], None, None
    bare = lambda w: w.strip().strip("`*").rstrip(":.").strip().strip("`*")
    lines = text.split("\n")
    for i, line in enumerate(lines):
        lead = LEAD.match(line).end()
        mark = re.match(r"`{3,}|~{3,}", line[lead:])
        after = mark and line[lead + mark.end():]
        body = line.rstrip(" \t\r")
        h = None if fence else HEADING.match(line)
        key = h and bare(h.group(1))
        if fence:
            if mark and mark.group()[0] == fence[0]:
                if lead == 0 and len(mark.group()) >= len(fence) and not after.strip(" \t\r"):
                    fence = None
                else:
                    wrong.append(f"line {i + 1}, inside a code block, is {FENCE_FORM}")
            if "$$" in line:
                wrong.append(f"line {i + 1}, inside a code block, holds `$$`, which some programs take for the start of "
                             "a displayed formula there too; leave `$$` out of code")
        elif mark:
            if lead == 0 and not (mark.group()[0] == "`" and "`" in after):
                fence = mark.group()
            else:
                wrong.append(f"line {i + 1} is {FENCE_FORM}")
            if "$$" in line:
                wrong.append(f"line {i + 1} holds `$$` where the gate cannot be sure what it opens or closes: {DISPLAY_FORM}")
        else:
            if "$$" in line:
                inner = body[2:-2]
                whole = body.startswith("$$") and body.endswith("$$") and inner.strip(" \t")
                apart = all(not lines[k].strip(" \t\r") for k in (i - 1, i + 1) if 0 <= k < len(lines))
                if not whole or "$" in inner or "`" in inner or inner.endswith("\\") or not apart:
                    wrong.append(f"line {i + 1} holds `$$` where the gate cannot be sure what it opens or closes: {DISPLAY_FORM}")
            if h and key in keys:
                at = key
                if key in found:
                    wrong.append(f"two sections for {key}")
                found.setdefault(key, [])
                continue
            first = h and bare(re.split(r"[ \t(:,;—–]", h.group(1).strip("`* "), maxsplit=1)[0])
            if h and first in keys:
                wrong.append(f"the heading `{line.strip()}` begins with {first} and goes on: a section is headed by "
                             f"the name and nothing else (`## {first}`)")
            if bare(line) in keys and i + 1 < len(lines) and re.fullmatch(r" {0,3}(=+|-+)[ \t\r]*", lines[i + 1]):
                wrong.append(f"{bare(line)} is made a heading by the line of `{lines[i + 1].strip()[0]}` under it: a "
                             f"section is headed by a line `## {bare(line)}`")
        if at is not None:
            found[at].append(line)
    if fence and at is not None:        # (no heading is read inside a code block, so it was opened in the last section)
        wrong.append(f"the section for {at} opens a code block (a line of {fence[0] * 3}) and does not close it")
    found = {k: "\n".join(v).strip("\n") for k, v in found.items()}
    return found, wrong

def unprinting(text):
    """The first character of `text` that does not print, as a match, or None: a carriage return that does not
    end a line, a control character, a format character (among them the marks that turn the order of a line
    around and the characters of no width), half of a surrogate pair, a line or paragraph separator."""
    return re.search(r"\r(?!\n)", text) or next((m for m in re.finditer(r"[^\n\t\r -~]", text)
                                                  if unicodedata.category(m.group()) in ("Cc", "Cf", "Cs", "Zl", "Zp")), None)

def hides(text):
    """What in a text that is put on the mathematician's page could keep a reader from seeing part of the page,
    as a phrase for the refusal, or None.

    HTML does: a comment (`<!--`) swallows what follows it, a `<details>` folds it away, and a program that
    shows Markdown obeys both. Where such a program takes HTML to begin depends on the program, on code spans,
    on `$` signs and on what stands in the lines before, so the gate does not try to tell: HTML of any kind
    begins with `<` and then a letter, `/`, `!` or `?`, and a text that holds no `<` followed by one of these
    holds no HTML, whatever the program. Formulas and code are held to the same; `a < b` with a space is
    always possible. Two more things are not shown: a line `[name]: target`, which is taken for the target of
    a link (also in a list or a quotation, and with `\\]` inside the name), and characters that do not print,
    among them line breaks other than the usual one, on which programs disagree, and the marks that turn the
    order of a line around.

    A formula can reach outside itself as well: a command defined in one formula holds in the formulas after
    it (in MathJax), and ink in the colour of the page, or moved to where it takes up no room, covers or
    changes another statement. So every TeX command in the text is one the gate knows (`TEX`); `\\(` and
    `\\[`, which begin a formula for some programs only, and characters written by name or number (`&#92;`),
    which become a backslash only after the gate has looked, are refused."""
    m = re.search(r"<[A-Za-z/!?]", text)
    if m:
        piece = re.split(r"\s", text[m.start():m.start() + 12])[0]
        return (f"it holds `{piece}`: a `<` with a letter, `/`, `!` or `?` straight after it can be taken for the "
                "start of HTML, which can hide what follows it on the page; in formulas and in code too, a space "
                "follows every `<` (`$a < b$`)")
    m = unprinting(text)
    if m:
        return (f"line {text.count(chr(10), 0, m.start()) + 1} holds a character that does not print (U+{ord(m.group()):04X}): "
                "such a character hides in the text, and some of them end a line for one program and not for "
                "another, or change the order in which a line is shown")
    m = re.search(r"(?m)^" + LEAD.pattern + r"\[(?:\\(?:[^\n]|(?=\n))|[^\]\\\n]|\n(?![ \t\r]*\n))*\]:", text)
    if m:
        return (f"line {text.count(chr(10), 0, m.start()) + 1} begins with `[…]:`, which a program that shows the page "
                "takes for the target of a link and does not show; begin the line with another word")
    m = re.search(r"&#|&[A-Za-z][A-Za-z0-9]+;", text)
    if m:
        return (f"it holds `{m.group()}`, which a program that shows the page can take for a character written by its "
                "name or number (`&#92;` is a backslash, `&lt;` a `<`) and so for something the gate has not read; "
                "write the character itself, and put a space after an `&` in a formula")
    m = re.search(r"\\[()\[\]]", text)
    if m:
        return (f"it holds `{m.group()}`, which opens or closes a formula for some programs and is a bracket for "
                "others; a formula stands between `$` signs, a bracket that is text needs no backslash, and no "
                "bracket follows the `\\\\` that ends a row of a formula")
    for m in re.finditer(r"\\([A-Za-z]+)", text):
        if m.group(1) not in TEX:
            return (f"it holds `{m.group()}`, which is not among the TeX commands the gate lets onto the page. Those "
                    "are the usual symbols, operators, accents, fonts, fractions, delimiters and matrices of LaTeX "
                    "mathematics; a command that defines commands, sets a colour or moves what it prints could "
                    "change or cover another part of the page, so what the gate does not know is refused. Write "
                    "the formula without it (`\\operatorname{name}` for a named operator, `\\text{…}` for words)")
        if m.group(1) in ("begin", "end"):
            env = re.match(r"\{([A-Za-z]+)\*?\}", text[m.end():])
            if not env or env.group(1) not in TEX_ENVS:
                named = re.match(r"\{[^}\n]{0,30}\}", text[m.end():])
                return (f"it holds `{m.group()}{named.group() if named else ''}`: after `\\begin` and `\\end` "
                        "the gate lets through the environments of LaTeX mathematics only (`aligned`, `cases`, "
                        "`pmatrix` and the like), named between braces straight after")
    m = re.search(r"\\\\(?:\s|\*|%[^\n]*\n)*\[", text)
    if m:
        return ("it holds `\\\\` with `[` as the next thing after it (spaces, a `*` and a `%` comment do not count): "
                "TeX reads that bracket as a length by which to move the next row, and a negative one puts the row "
                "on top of what stands above it. Write `\\\\` alone; where a row begins with a bracket, put `{}` "
                "before the bracket")
    return None

def says_nothing(body):
    """Whether a section says nothing: no letter or digit in it."""
    return not re.search(r"\w", body)

def on_file(P):
    """The translation of paper `P` as it is on file, for the page: None if the three files the gate writes are
    not all there under one text version. Otherwise `version`; `items`, the placeholders of the declarations
    written out, in order; `anon` and `real`, their texts by placeholder; `name`, the Lean name of each; `main`,
    [(placeholder, Lean name, [placeholders it rests on])]; `answer`, the text of OUTPUT.md, and `paper`, that of
    PAPER.md ("" when missing)."""
    d = P.dir / BACK
    have = {f: (d / f).read_text(errors="replace") if (d / f).is_file() else None for f in BACK_FILES}
    heads = {(v or "").split("\n", 1)[0] for v in have.values()}
    m = re.fullmatch(r"Text version: (" + VERSION + ")", heads.pop()) if len(heads) == 1 else None
    if not m:
        return None
    if m.group(1).split("-")[1] != text_hash(fenced(have["TEXT.md"]), fenced(have["LEAN.md"])):
        return None                                 # (one of the two texts is not the text of this version)
    anon, real = items_of(fenced(have["TEXT.md"])), items_of(fenced(have["LEAN.md"]))
    listed = names_listed(have["NAMES.md"])
    if listed is None or len(anon) != len(real):
        return None
    name, main = listed
    read = lambda f: (d / f).read_text(errors="replace") if (d / f).is_file() else ""
    if any(ph not in name for ph, _ in anon) or any(ph not in dict(anon) for ph, _, _ in main):
        return None
    return types.SimpleNamespace(version=m.group(1), have=have, items=[ph for ph, _ in anon], anon=dict(anon),
                                 real={ph: text for (ph, _), (_, text) in zip(anon, real)}, name=name, main=main,
                                 answer=read("OUTPUT.md"), paper=read("PAPER.md"))

def untranslated(P, F, lock, thorough):
    """Why the back-translation of paper `P` does not stand for its present statements, as reasons; empty when it
    does. The everyday check compares the first half of the text version, which it can compute; the final
    check (`thorough`) also has Lean write the text again and compares every file with what is on disk."""
    names, where = main_names(P.dir), f"sources/{P.id}/{BACK}"
    redo = f"run `python3 tools/check.py {P.id} --translate` and have the new TEXT.md translated (docs/9-finishing.md)"
    if not names:
        return [f"paper {P.id}: no main statements are named for the mathematician's own check: list the headline "
                f"theorem, the main results and the main definitions in sources/{P.id}/main.txt, one Lean name per line, "
                f"then {redo}"]
    bad = translatable(set(P.names), P.status, lock, F, P.reviews, names)
    if bad:
        return [f"paper {P.id}: sources/{P.id}/main.txt: {bad[0]}" + (f" (and {len(bad) - 1} more)" if len(bad) > 1 else "")]
    T = on_file(P)
    if T is None or not T.version.startswith(text_version(F, names) + "-") or [n for _, n, _ in T.main] != names:
        return [f"paper {P.id}: {where}/ does not hold the main statements as they are now: {redo}"]
    if thorough:
        fresh = translation(F, names)[1]
        edited = [f for f in BACK_FILES if T.have[f] != fresh[f]]
        if edited:
            return [f"paper {P.id}: {where}/{edited[0]} is not what the gate writes for the present statements (these files "
                    f"are never edited, and the translator's answer must be to the text as Lean prints it now): {redo}"]
    why = []
    lines = [l.strip() for l in T.answer.split("\n") if l.strip()]
    if not lines or lines[0] != f"Text version: {T.version}":
        return [f"paper {P.id}: {where}/OUTPUT.md, the translator's answer to the present TEXT.md, is not on file: it is "
                f"the answer as it came, under a first line `Text version: {T.version}`"]
    found, wrong = sections(T.answer, set(T.items))
    absent = [ph for ph in T.items if says_nothing(found.get(ph, ""))]
    hidden = hides(T.answer)
    if absent or wrong or hidden:
        why.append(f"paper {P.id}: {where}/OUTPUT.md does not translate every declaration of TEXT.md once, in a form "
                   "that can be put on the page ("
                   + (f"no section for {', '.join(absent[:6])}{' …' if len(absent) > 6 else ''}" if absent else
                      wrong[0] if wrong else hidden)
                   + "): each has a section of its own, under a heading line of the form `## Def3`, with mathematics "
                   "between `$` signs, a space after every `<`, and no HTML. Ask the translator for the answer in "
                   "that form; never write, complete or repair a section yourself")
    quoted, wrong = sections(T.paper, {n for _, n, _ in T.main})
    absent = [n for _, n, _ in T.main if says_nothing(quoted.get(n, ""))]
    hidden = hides(T.paper)
    if absent or wrong or hidden:
        why.append(f"paper {P.id}: {where}/PAPER.md does not quote the paper for every main statement once ("
                   + (f"nothing for {', '.join(absent[:6])}{' …' if len(absent) > 6 else ''}" if absent else
                      wrong[0] if wrong else hidden)
                   + "): under a heading line `## <Lean name>` for each main statement, the paper's own sentence with "
                   "where it stands, so that the mathematician can find it; a space after every `<`, and no HTML")
    return why

PAGE_INTRO = """# The main statements, as the Lean files have them

*Written by the gate (`python3 tools/check.py --page`) from the files named at the end. Not edited by hand.*

**For the author of the paper.** Lean checks proofs: under each statement below it says whether a proof of it
has been checked yet. No program can check whether the statements themselves are the statements of your
paper. This page is for that check, and it is yours to make.

Each statement below was translated from Lean back into ordinary mathematics by an agent that had not seen your
paper. It was given only the Lean text folded under each item, printed by Lean itself, with every name chosen
during the formalization replaced by a neutral one such as `Def3` or `Thm9`. So a name on this page tells you
nothing: whether `Def3` is your object is for you to judge from what its definition says. With each statement
is your paper's own sentence, as the agent that did the formalization quoted it; your paper is the authority
for that. The heading of each entry is the name that agent's list of results gives it. "Mathlib" is the
library of mathematics that Lean proofs are built on; what it defines is not repeated here.

Read each pair. If a translation says something other than what you meant (a hypothesis you did not make, a
weaker conclusion, a different object), tell the agent in your own words, for example: "the statement of
Theorem 2 is not what I meant, because …".

**First check how this page is shown to you.** The formulas are written in TeX, and programs differ in how
they show them. The next line must show three things: the set of a and b, with its braces; a column with 1
above 2; and a sum of x and y, each with a small 2 set high and a number set low (1 under x, 2 under y):

$$ \\{a, b\\} \\qquad \\begin{pmatrix} 1 \\\\ 2 \\end{pmatrix} \\qquad x^{2}_{1} + y^{2}_{2} $$

And this line of text must show the same set and the same sum: $\\{a, b\\}$ and $x^{2}_{1} + y^{2}_{2}$.

If braces are missing, if 1 and 2 stand side by side, or if one of the two lines shows underscores, dollar
signs or slanted words where the other shows a formula, the program you are reading with changes formulas
before it shows them (the GitHub website does this), and a formula on this page may then not show what was
written: open the file in a program that shows both lines as described, for example the Markdown preview of
VS Code. If you see the dollar signs and backslashes themselves in both lines, the formulas are not typeset;
they are then exactly what was written, to be read as TeX.
"""

STATE = {"PROVED": "**Proved.** Lean has checked a proof of this statement, from the standard axioms.",
         "DEFINED": "**A definition.** There is nothing to prove; Lean has accepted it as written."}

def as_text(text):
    """`text` as Markdown that shows it as it is: the name RESULTS.md gives a result is text on the page, so no
    HTML, link or code comes from it. A program that typesets formulas after it has read the Markdown takes
    the backslashes away again and would typeset what stands between two `$`, also between the `$` of one name
    and that of the next in a list; so `results` lets no `$` and no backslash into a name, and holds it to
    what any text on the page is held to (`hides`)."""
    return re.sub(r"([\\`*_{}\[\]#$|~])", r"\\\1", text).replace("&", "&amp;").replace("<", "&lt;")

def as_code(name):
    """The Lean name `name` as code: between backticks, one more of them than the longest run of backticks in
    the name, and a space apart from them where the name begins or ends with a backtick or a space (so
    CommonMark reads code spans). Nothing in the name is then read as Markdown or as a formula."""
    run = "`" * (1 + max((len(r) for r in re.findall(r"`+", name)), default=0))
    pad = " " if name[:1] in ("`", " ") or name[-1:] in ("`", " ") else ""
    return f"{run}{pad}{name}{pad}{run}"

def page_text(S):
    """MAIN-STATEMENTS.md, as the gate writes it: for each paper whose translation is on file and complete, every
    main statement with whether it is proved, the paper's sentence (PAPER.md), the translator's words
    (OUTPUT.md) and the Lean (LEAN.md), then the declarations they rest on. Nothing on it is the lead's wording
    except the quotations from the paper, which are marked as such, and the names of the results as RESULTS.md
    has them. The same function decides whether the page on file is current."""
    out = [PAGE_INTRO]
    quote = lambda text: "\n".join(("> " + l).rstrip() for l in text.split("\n"))
    plain, tick = as_text, as_code
    lean = lambda name, text: (f"<details><summary>The Lean text (in the Lean files this is <code>"
                               f"{name.replace('&', '&amp;').replace('<', '&lt;')}</code>)"
                               f"</summary>\n\n````lean\n{text}\n````\n\n</details>\n")
    several = lambda items: ", ".join(items[:40]) + (" …" if len(items) > 40 else "")
    for P in S.papers:
        if P.id == "example" and len(S.papers) > 1:
            continue
        out.append(f"## Paper {as_code(P.id)}\n")
        T = on_file(P) if not P.untranslated else None
        if T is None:
            out.append("**Nothing to read here at present.** The main statements of this paper are not translated yet, or "
                       "they have changed since they were translated and the translation is being made again. This page "
                       "is rewritten when it is.\n")
            continue
        label = {}
        for r in P.rows:
            for n in r["names"]:
                label.setdefault(n, plain(r["label"]))
        shown = {n for _, n, _ in T.main}
        others = [f"{label[n]} ({tick(n)})" if n in label else tick(n) for n in P.names if n not in shown]
        open_ = [n for _, n, _ in T.main if P.status[n][0] not in STATE]
        out.append(f"Text version: {T.version} (this number names the exact Lean text that was translated; it changes "
                   "whenever a statement on this page does)\n")
        out.append(f"{len(T.main)} of the {len(P.names)} statements that are written in Lean for this paper are on this "
                   "page, each with every definition it rests on."
                   + (f" The other {len(others)} are named at the end of this section." if others else "") + "\n")
        out.append((f"**{len(open_)} of the {len(T.main)} statements on this page are not proved yet.** Each says so. "
                    "What can be judged now is whether they are the right statements."
                    if open_ else "Every statement on this page is proved.") + "\n")
        if P.scoped:
            out.append(f"**Part of the paper only.** At your request {len(P.scoped)} of its results were left out and are "
                       "not proved: " + several([plain(l) for l in P.scoped]) + ".\n")
        if P.exempt:
            out.append(f"{len(P.exempt)} numbered item(s) of the paper are not written in Lean at all, because the agent "
                       "that did the formalization recorded them as stating nothing to prove or as results quoted from "
                       "other work: " + several([plain(l) for l in P.exempt]) + ". If one of them is a result of yours "
                       "that needs a proof, say so.\n")
        answer, quoted = sections(T.answer, set(T.items))[0], sections(T.paper, shown)[0]
        for ph, n, rests in T.main:
            out.append(f"### {label.get(n, 'A statement with no row in RESULTS.md')}: `{ph}`\n")
            out.append(STATE.get(P.status[n][0], "**Not proved yet.** The statement is fixed; its proof is still to be "
                                                 "done or is not accepted as it stands.") + "\n")
            out.append("**In your paper** (quoted, with any remark, by the agent that did the formalization):\n")
            out.append(quote(quoted[n]) + "\n")
            out.append("**What the Lean states, translated back:**\n")
            out.append(answer[ph] + "\n")
            out.append(("It rests on " + ", ".join(f"`{r}`" for r in rests)
                        + (", each translated on this page." if len(rests) > 1 else ", which is translated on this page.")
                        if rests else "It rests on nothing but Mathlib.") + "\n")
            out.append(lean(n, T.real[ph]))
        rest = [ph for ph in T.items if ph not in {m for m, _, _ in T.main}]
        if rest:
            out.append("### The definitions these statements rest on\n")
        for ph in rest:
            out.append(f"#### `{ph}`\n")
            out.append(answer[ph] + "\n")
            out.append(lean(T.name.get(ph, "?"), T.real[ph]))
        if others:
            out.append("### Written in Lean for this paper and not on this page\n")
            out.append("\n".join(f"- {o}" for o in others[:40] + (["…"] if len(others) > 40 else [])) + "\n")
        out.append(f"Put together from `sources/{P.id}/{BACK}/`: `OUTPUT.md` (the translator's answer, as it came), "
                   "`PAPER.md` (the quotations), `LEAN.md` and `NAMES.md` (written by the gate); `TEXT.md` there is "
                   "what the translator was given.\n")
    return "\n".join(out)

def page_state(S, write=False):
    """Whether MAIN-STATEMENTS.md is the page the gate writes now: "none" if there is no such file, "current",
    or "stale". With `write` (the progress page, `--page`) a file that is there is brought up to date first: the
    page is the gate's, and the mathematician may open it at any time, so it must never show a translation of
    statements that have since changed. What is then left to say is whether every paper is on it: "current",
    or "waiting" when a paper's statements are not translated, or no longer."""
    f = ROOT / "MAIN-STATEMENTS.md"
    if not f.is_file():
        return "none"
    text = page_text(S)
    if f.read_text(errors="replace") != text:
        if not write:
            return "stale"
        f.write_text(text)
    papers = [P for P in S.papers if P.id != "example"]
    return "waiting" if not papers or any(P.untranslated for P in papers) else "current"

def translate(pdir, F, lock, rows, claims):
    """`--translate`: write out the main statements of a paper for the translator."""
    names = main_names(pdir)
    if not names:
        sys.exit(f"No main statements named. List them in sources/{pdir.name}/main.txt, one Lean name per line (lines "
                 "starting with `#` are comments): the headline theorem, the main results and the main definitions, "
                 "the ones the mathematician will compare with the paper.")
    bad = translatable(set(claims), None, lock, F, rows, names)
    for why in bad:
        print(f"REFUSED      {why}")
    if bad:
        sys.exit(1)
    version, files = translation(F, names)
    (pdir / BACK).mkdir(exist_ok=True)
    for name, text in files.items():
        (pdir / BACK / name).write_text(text)
    where = f"sources/{pdir.name}/{BACK}"
    print(f"wrote {where}/TEXT.md, LEAN.md and NAMES.md for {len(names)} main statement(s) and the definitions under "
          f"them.\nText version: {version}\n\nNext (docs/9-finishing.md, \"The main statements, translated back\"): give "
          f"TEXT.md, as a file in a folder of its own, and nothing else of this project, to a fresh translator that "
          f"writes its answer into a file; copy that answer by a command to {where}/OUTPUT.md under a first line "
          f"`Text version: {version}`; quote the paper's sentence for each main statement in {where}/PAPER.md; then "
          "`python3 tools/check.py --page` writes MAIN-STATEMENTS.md.")

def write_page():
    """`--page`: write MAIN-STATEMENTS.md from the translations on file."""
    S = survey()
    papers = [P for P in S.papers if P.id != "example"]
    waiting = [w for P in papers for w in P.untranslated]
    for w in waiting:
        print(f"REFUSED      {w}")
    f = ROOT / "MAIN-STATEMENTS.md"
    if not papers:
        print("REFUSED      there is no paper yet whose statements could be put on the page (only the example)")
    if not f.is_file() and all(P.untranslated for P in papers):
        sys.exit(1)                                 # nothing to put on a first page yet
    # What to tell the mathematician depends on what they may have read: nothing yet, other statements, or these.
    # The statements last shown are kept apart from the page, which says nothing while a translation is awaited.
    versions = lambda text: re.findall(r"(?m)^Text version: (" + VERSION + ")", text)
    kept = ROOT / ".check" / "page.shown"
    before = (kept.read_text().split() if kept.is_file() else versions(f.read_text(errors="replace")) if f.is_file() else None)
    text = page_text(S)
    f.write_text(text)
    if not papers:
        sys.exit(1)
    if versions(text):
        kept.parent.mkdir(exist_ok=True)
        kept.write_text("\n".join(versions(text)) + "\n")
    tell = ("It is the first page with statements on it: tell the mathematician that it is there" if not before else
            "The statements on it are not those of the page before: tell the mathematician that the page is new and "
            "which entries changed" if before != versions(text) else
            "It shows the same statements as the page before: there is nothing new to tell the mathematician")
    print("wrote MAIN-STATEMENTS.md" + (". It says, for the papers named above, that their statements are not translated "
                                        "as they are now." if waiting else ", the page the mathematician reads against the "
                                        f"paper. {tell} (docs/9-finishing.md)."))
    sys.exit(1 if waiting else 0)

# --- problems that concern the whole project --------------------------------------------------------------------

def replay_keys(F):
    """For each module, a hash that changes whenever its replay could come out differently: it covers the
    module's compiled files, the same hash of every project module it imports, tools/Replay.lean, the Lean
    version and lake-manifest.json (which pins Mathlib)."""
    modules = F.modules
    salt = hashlib.sha256()
    for part in (run(["lake", "env", "lean", "--version"])[1].encode(), (ROOT / "tools" / "Replay.lean").read_bytes(),
                 (ROOT / "lean-toolchain").read_bytes() if (ROOT / "lean-toolchain").exists() else b"",
                 (ROOT / "lake-manifest.json").read_bytes() if (ROOT / "lake-manifest.json").exists() else b""):
        salt.update(hashlib.sha256(part).digest())
    keys, left = {}, dict(modules)
    while left:                                          # a module's key needs the keys of what it imports
        ready = [m for m in left if all(i in keys or i not in modules for i in left[m])] or list(left)
        for m in ready:
            h = hashlib.sha256(salt.digest() + m.encode())
            for part in ("", ".server", ".private"):          # a `module` file is compiled into three parts
                f = pathlib.Path(str(F.oleans[m]) + part)
                h.update(hashlib.sha256(f.read_bytes()).digest() if f.exists() else b"-")
            for i in sorted(set(left.pop(m))):
                h.update(keys.get(i, "").encode() + b";")
            keys[m] = h.hexdigest()
    return keys

def replay(F, cache=True):
    """Replay this project's compiled modules through Lean's kernel (tools/Replay.lean), independently of the
    session that compiled them. This is what catches a declaration that was added without the kernel's check
    (by a metaprogram, an option, or anything else the text scan cannot see). Returns report lines, empty when
    every module passes. If the check cannot be run, that is reported too: nothing counts as proved on an
    unchecked build.

    A module that passed is not replayed again until its key changes (`replay_keys`). The record is
    .check/replayed.json. An entry whose key does not match is ignored, and so is a record that cannot be
    read. The record is a convenience, not evidence: anyone who can write files here can write it. With
    cache=False (`--status`, the final check) every module is replayed whatever the record says."""
    d = ROOT / ".check"; d.mkdir(exist_ok=True)
    record = d / "replayed.json"
    try:
        seen = json.loads(record.read_text())
    except (OSError, ValueError):
        seen = {}
    seen = seen if isinstance(seen, dict) else {}
    keys, modules = replay_keys(F), F.modules
    todo = sorted(m for m in modules if not (cache and seen.get(m) == keys[m]))
    # One module per process, a few at a time: each needs under a GB of its own memory. (Lean's `leanchecker`
    # does the same replay, but takes a name as "this module and everything under it" and replays all of those
    # at once, which needs tens of GB on a large project. tools/Replay.lean replays exactly one module.)
    def one(m):
        return m, run(["lake", "env", "lean", "--run", "tools/Replay.lean", m])
    failures, passed = [], {m: keys[m] for m in modules if m not in todo}
    with concurrent.futures.ThreadPoolExecutor(max_workers=side_by_side(max(1, min((os.cpu_count() or 2) // 2, 4)))) as pool:
        for m, (code, log) in pool.map(one, todo):
            if code == 0:
                passed[m] = keys[m]
            elif code < 0 or code in (137, 143):
                # Stopped from outside (a signal): on a small computer that is the system running out of memory.
                failures.append(f"UNCHECKED    {m}   (the kernel replay did not finish: the system stopped it, most likely "
                                "because the computer ran out of memory. This says nothing about the proofs: close other "
                                "programs or run fewer agents at once, and run the gate again)")
            else:
                why = " ".join(l.strip() for l in log.strip().splitlines()[-6:])[:400] or f"the replay exited with code {code}"
                failures.append(f"UNCHECKED    {m}   (failed the independent kernel replay: {why})")
    record.write_text(json.dumps(passed, indent=0, sort_keys=True) + "\n")
    return failures

def tie(F):
    """The source file of each compiled module of this project, as {module: path}, with None where lake knows
    no source for it (a compiled file left behind by a library that is no longer in lakefile.toml, which Lean
    still finds). lake is asked, for all modules at once; it builds nothing for this."""
    found, unknown = {m: None for m in F.modules}, set()
    names = [m for m in sorted(F.modules) if re.fullmatch(r"[\w.'!?]+", m)]      # (names lake's command line can take)
    while True:
        ask = [m for m in names if m not in unknown]
        if not ask:
            return found
        code, (out, err) = run(["lake", "query", "--json"] + [f"+{m}:lean" for m in ask], apart=True)
        new = set(re.findall(r"unknown module `([^`]+)`", out + err)) & set(ask)
        if code == 0 or not new:
            break
        unknown |= new
    try:
        paths = [json.loads(l) for l in out.splitlines() if l.startswith('"')]
        if code != 0 or len(paths) != len(ask) or not all(isinstance(p, str) for p in paths):
            raise ValueError
    except ValueError:
        sys.exit("Could not inspect the project: lake did not say which file each module is compiled from:\n" + (out + err)[-2000:])
    found.update(zip(ask, map(pathlib.Path, paths)))
    return found

def unscanned(F):
    """Compiled modules of this project whose source file the shortcut scan never reads."""
    tops = [os.path.realpath(ROOT / top) + os.sep for top in SCANNED]
    out = []
    for m in sorted(F.modules):
        source = F.sources.get(m)
        if source is None:
            out.append(f"UNSCANNED    {m}   (compiled into this project, but lake knows no source file for it, so "
                       "the gate cannot read it; remove the stray compiled file)")
        elif not any(os.path.realpath(source).startswith(top) for top in tops):
            where = os.path.relpath(os.path.realpath(source), os.path.realpath(ROOT))
            out.append(f"UNSCANNED    {m}   (compiled into this project from {where}, which is not under Library/, "
                       "Papers/ or vendor/, where the gate looks for shortcuts; move it there)")
    return out

FLAGS = {"unsafe": "an `unsafe` definition, in {m}: the kernel does not check it",
         "partial": "a `partial` definition, in {m}: the kernel never sees its body, only some value of its type; "
                    "define it by a recursion Lean can check",
         "implemented_by": "carries `implemented_by`, in {m}: compiled code runs another definition than the one the kernel has",
         "extern": "carries `extern`, in {m}: compiled code runs foreign code in place of the definition the kernel has"}

DERIVING = re.compile(ALONE("deriving") + r"(?:\s+instance)?\s+(?:[\w.'!?«»]+\s*,\s*)*$")

def derived(F, module, at, texts):
    """Whether a `partial` constant was made by a deriving handler: `deriving Repr`, `BEq`, `Hashable`, `Ord` and
    others define their functions on a recursive type as `partial` ones. Those are Lean's own helpers for
    printing, comparing and hashing, and are not a problem of the project. (A claim that rests on one is
    NONSTANDARD all the same: tools/Facts.lean marks every `partial` constant under a claim.)

    Lean records where each declaration was written (`at`: line, column, end line, end column, as
    tools/Facts.lean reports them). For a handler's helper that place is the name of the class in the
    `deriving` clause, and nothing else. So the constant is taken for a derived one only if the source file, read
    as code, has exactly a name there and before it `deriving`, or `deriving instance`, and the names before it
    in the list. A `partial def` that someone wrote sits at its own `partial def …`, wherever it is and whatever
    it is called, and stays a problem; so does one made by a macro, which sits where the macro is used."""
    source = F.sources.get(module)
    if at is None or source is None:
        return False
    if module not in texts:
        try:
            code = lex(pathlib.Path(source).read_text(errors="replace"), strings=False)[0]
        except OSError:
            code = ""
        texts[module] = (code, [0] + [m.end() for m in re.finditer("\n", code)])
    code, starts = texts[module]
    line, col, end_line, end_col = at
    if not (1 <= line == end_line <= len(starts) and col < end_col):
        return False
    a, b = starts[line - 1] + col, starts[line - 1] + end_col
    return bool(re.fullmatch(r"[\w.'!?«»]+", code[a:b]) and DERIVING.search(code[max(a - 2000, 0):a]))

def problems(F, cache=True):
    """Everything that makes the whole project untrusted, as report lines."""
    own = [f"AXIOM        {a}   (an axiom declared by this project, in {m}: prove it instead)" for a, m in F.axioms]
    mine, users = {a for a, _ in F.axioms}, {}
    for n, m, axioms in F.rest:                 # axioms of other libraries under any declaration of this project
        for a in axioms:
            if a not in mine and a not in STANDARD | {"sorryAx", UNSAFE}:
                users.setdefault(a, []).append(f"{n} in {m}")
    other = [f"AXIOM        {a}   (an axiom of another library, not one of Lean's three standard ones; used by "
             + ", ".join(users[a][:3]) + (f" and {len(users[a]) - 3} more" if len(users[a]) > 3 else "") + ")" for a in sorted(users)]
    texts = {}
    flagged = [f"UNSAFE       {n}   ({FLAGS.get(what, what + ', in {m}').format(m=m)})" for n, m, what, at in F.flags
               if not (what == "partial" and derived(F, m, at, texts))]
    return packages() + unscanned(F) + replay(F, cache) + own + other + flagged + shortcuts()

# --- one claim --------------------------------------------------------------------------------------------------

def hashes(d):
    return isinstance(d, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in d.items())

def frozen(entry):
    """A claim's lock entry, if it is in the current format; None for no entry or an old-format one."""
    ok = isinstance(entry, dict) and set(entry) == {"statement", "depends"} and isinstance(entry["statement"], str) and hashes(entry["depends"])
    return entry if ok else None

def under(depends, nodes):
    """Every definition under a claim, as {name: hash}, found by following its `depends` through `nodes`; and
    whether every node on the way was there."""
    parts, whole, seen, queue = {}, True, set(), list(depends.values())
    while queue:
        k = queue.pop()
        if k not in seen:
            seen.add(k)
            if k in nodes:
                parts.update(nodes[k]["parts"]); queue.extend(nodes[k]["uses"].values())
            else:
                whole = False
    return parts, whole

def difference(old, lock, new, F):
    """In words: what differs between a frozen entry and the current one."""
    out = ["the statement itself"] if old["statement"] != new["statement"] else []
    if old["depends"] != new["depends"]:
        (a, whole), (b, _) = under(old["depends"], lock.nodes), under(new["depends"], F.nodes)
        defs = ([f"{n} (changed)" for n in sorted(a.keys() & b.keys()) if a[n] != b[n]]
                + [f"{n} (now used)" for n in sorted(b.keys() - a.keys())]
                + [f"{n} (no longer used)" for n in sorted(a.keys() - b.keys())])
        if not whole or not defs:
            out.append("definitions it depends on (claims.lock.json no longer holds the frozen ones, so the gate cannot say which)")
        else:
            out.append("definitions it depends on: " + ", ".join(defs[:12]) + (f" and {len(defs) - 12} more" if len(defs) > 12 else ""))
    return "; ".join(out)

def status(F, lock, name, bad, rows):
    """The status of one claim, as (word, note): from what Lean says about it (`F`), its entry in
    claims.lock.json (`lock`), whether the project has problems (`bad`), and the review rows of REVIEW.md
    (`rows`). This is the only place where a status is decided: the gate, `--status` and the progress page all
    call it."""
    fact, entry = F.claims[name], lock.claims.get(name)
    if fact is None:
        return "MISSING", ("listed in claims.txt but not in the Lean project (or it is the name of more than one "
                           "private declaration)")
    was, notes = frozen(entry), []
    # A frozen, unchanged statement that REVIEW.md no longer backs.
    withdrawn = unreviewed(name, fact, rows) if was and was == fact["print"] else None
    if was and was != fact["print"]:
        word = "CHANGED"
        notes.append(f"differs from what was frozen: {difference(was, lock, fact['print'], F)}. If the change was "
                     "not meant, restore the statement. If it was meant, it is a correction: give it a new name beside "
                     "the old one, or keep the name, have the new statement reviewed and run --refreeze "
                     "(docs/3-statements.md)")
    elif fact["nonstandard"]:
        word, axioms = "NONSTANDARD", [a for a in fact["nonstandard"] if a != UNSAFE]
        notes += ["uses axioms " + ", ".join(axioms)] if axioms else []
        notes += ["rests on an `unsafe` or `partial` definition (or on a constant filled in by `initialize`), of which "
                  "the kernel checks nothing or has only some value of the type"] if UNSAFE in fact["nonstandard"] else []
    elif fact["open"]:
        word = "OPEN"; notes.append("a `sorry` remains in it or underneath it")
    elif bad:
        word = "UNTRUSTED"; notes.append("the project has the problems listed above; remove them first")
    elif not was:
        word = "UNFROZEN"; notes.append(("its proof is complete" if fact["kind"] == "thm" else "it is written out in full")
                                        + ", but the statement is not yet reviewed and frozen, so it does not count")
    elif withdrawn:
        word = "UNREVIEWED"
    else:
        word = "PROVED" if fact["kind"] == "thm" else "DEFINED"
    if withdrawn:
        notes.append(f"frozen, but REVIEW.md does not back it, so it does not count: {withdrawn}. Nothing needs "
                     "freezing again unless the statement changes")
    if entry is not None and not was:
        notes.append("its entry in claims.lock.json is in an old format that did not cover the definitions it "
                     "depends on: have the statement reviewed again and freeze it again (--fingerprint, a row in "
                     "REVIEW.md, --freeze)")
    elif not was and word != "UNFROZEN":
        notes.append("statement not yet frozen")
    if fact["kind"] != "thm":
        notes.append("this is a definition, not a theorem: the gate only shows it compiles without `sorry`")
    return word, "; ".join(notes)

class Reviews(dict):
    """The review rows, {Lean name: (verdict, fingerprint)}; and `unreadable`, (line, what is wrong there) when
    REVIEW.md has something the gate cannot read as rows, or None."""
    unreadable = None

REVIEW_COLUMNS = ("lean name", "verdict", "fingerprint")
FORM = ("A table is a header line, a line of dashes under it, then its rows, with an empty line before the header and "
        "after the last row; each of these lines starts at the very beginning of its line and begins and ends with `|`")
NO_TABLE = ("a line with `|` that is in no table. " + FORM + ". Make the line a row of a table; if it is not meant as "
            "one, write the bar as `\\|` or put the text in backticks (in a formula, write `\\lvert x \\rvert` or `\\mid`)")
SECOND_RULE = ("a second line of dashes inside a table. If a new table starts here, put an empty line before its header "
               "line; if a row has nothing to say, leave its cells empty instead of filling the row with dashes")
BEFORE_TABLE = "a table directly under other text. Put an empty line before its header line"
AFTER_TABLE = ("a line directly under a table that is not one of its rows (programs that show Markdown may still take "
               "it for a row). Put an empty line after the table's last row")
OUTER_BARS = ("a table line that does not both begin and end with `|`, so that its cells cannot be counted with "
              "certainty. Begin and end every line of a table with `|`")
INDENTED = ("a table line that does not start at the very beginning of its line. Remove what stands before its first "
            "`|`: a table is not put in a list, in a quotation or after spaces")
CELL_COUNT = ("a row whose number of cells is not the number of its table's columns. Inside a table every `|` divides "
              "cells, between backticks too: write a bar that is text as `\\|` (in a formula, `\\lvert x \\rvert` or `\\mid`)")
HEAD_COUNT = ("a line of dashes that does not have exactly one group of dashes for each cell of the header line "
              "above it, which is not a table. Give it one group of dashes for each column, and nothing else")
TWO_BACKSLASHES = ("a `|` straight after two or more backslashes, which programs that show Markdown read in different "
                   "ways. Put a space between the backslashes and the bar")
# The TeX commands that may stand in a text that goes on the mathematician's page (`hides`): the symbols, accents,
# fonts, operators, fractions, delimiters, arrows and spaces of LaTeX mathematics, as KaTeX 0.16 lists them,
# with a few more that MathJax knows. Left out on purpose, and so refused like any name that is not here:
# commands that define commands (`\def`, `\newcommand`, `\let`, `\require`: in MathJax a definition made in
# one formula holds in every formula after it), colours (ink in the colour of the page covers what is under
# it), commands that take HTML or links (`\href`, `\htmlStyle`, `\class`, `\style`), and commands that put
# ink where it takes up no room (`\kern`, `\hspace`, `\raisebox`, `\smash`, `\rlap`, `\rule`). With none of
# these a formula changes nothing outside itself, and nothing it draws can pass for the page being empty.
TEX = frozenset("""
AA AE Alpha And Bbb Bbbk Beta Big Bigg Biggl Biggm Biggr Bigl Bigm Bigr Box Bra Braket Bumpeq Cap Chi Colonapprox
Coloneq Coloneqq Colonsim Complex Cup DOTSB DOTSI DOTSX Dagger Darr Delta Diamond Doteq Downarrow Epsilon Eqcolon
Eqqcolon Eta Finv Game Gamma H Harr Im Iota Join KaTeX Kappa Ket LaTeX Lambda Larr Leftarrow Leftrightarrow
Lleftarrow Longleftarrow Longleftrightarrow Longmapsto Longrightarrow Lrarr Lsh Mu N Nu O OE Omega Omicron
Overrightarrow P Phi Pi Pr Psi R Rarr Re Reals Rho Rightarrow Rrightarrow Rsh S Set Sigma Subset Supset Tau TeX
Theta Uarr Uparrow Updownarrow Upsilon Vdash Vert Vvdash Xi Z Zeta aa acute ae alef alefsym aleph allowbreak alpha
amalg angl angle angln approx approxcolon approxcoloncolon approxeq arccos arcctg arcsin arctan arctg arg argmax
argmin ast asymp atop backepsilon backprime backsim backsimeq backslash bar barwedge bcancel because begin beta beth
between bf big bigcap bigcirc bigcup bigg biggl biggm biggr bigl bigm bigodot bigoplus bigotimes bigr bigsqcup
bigstar bigtriangledown bigtriangleup biguplus bigvee bigwedge binom blacklozenge blacksquare blacktriangle
blacktriangledown blacktriangleleft blacktriangleright bm bmod bold boldsymbol bot bowtie boxdot boxed boxminus
boxplus boxtimes bra brace brack braket breve bull bullet bumpeq c cal cancel cancelto cap cdot cdotp cdots
centerdot cfrac ch check checkmark chi choose circ circeq circlearrowleft circlearrowright circledR circledS
circledast circledcirc circleddash cite clubs clubsuit cnums colon colonapprox coloncolon coloncolonapprox
coloncolonequals coloncolonminus coloncolonsim coloneq coloneqq colonequals colonminus colonsim complement cong
coprod copyright cos cosec cosh cot cotg coth csc ctg cth cup curlyeqprec curlyeqsucc curlyvee curlywedge
curvearrowleft curvearrowright dArr dag dagger daleth darr dashleftarrow dashrightarrow dashv dbinom dblcolon ddag
ddagger ddddot dddot ddot ddots deg degree delta det dfrac diagdown diagup diamond diamonds diamondsuit digamma dim
displaylimits displaystyle div divideontimes dot doteq doteqdot dotplus dots dotsb dotsc dotsi dotsm dotso dotsx
doublebarwedge doublecap doublecup downarrow downdownarrows downharpoonleft downharpoonright ell emph empty emptyset
end enskip enspace epsilon eqcirc eqcolon eqqcolon eqref eqsim eqslantgtr eqslantless equalscolon equalscoloncolon
equiv eta eth exist exists exp fallingdotseq fbox flat forall frac frak frown gamma gcd ge geq geqq geqslant gets gg
ggg gggtr gimel gnapprox gneq gneqq gnsim grave gt gtrapprox gtrdot gtreqless gtreqqless gtrless gtrsim gvertneqq
hArr harr hat hbar hdashline hearts heartsuit hline hom hookleftarrow hookrightarrow hslash i idotsint iff
iiiint iiint iint image imageof imath impliedby implies in inf infin infty injlim int intercal intertext intop iota
isin it j jmath kappa ker ket lArr lBrace lVert lambda land lang langle larr lbrace lbrack lceil ldotp ldots le
leadsto left leftarrow leftarrowtail leftharpoondown leftharpoonup leftleftarrows leftrightarrow leftrightarrows
leftrightharpoons leftrightsquigarrow leftthreetimes leq leqq leqslant lessapprox lessdot lesseqgtr lesseqqgtr
lessgtr lesssim lfloor lg lgroup lhd lim liminf limits limsup ll llbracket llcorner lll llless lmoustache ln
lnapprox lneq lneqq lnot lnsim log longleftarrow longleftrightarrow longmapsfrom longmapsto longrightarrow
looparrowleft looparrowright lor lozenge lparen lq lrArr lrarr lrcorner lt ltimes lvert lvertneqq maltese mapsfrom
mapsto mathbb mathbbm mathbf mathbin mathcal mathclose mathds mathellipsis mathfrak mathinner mathit mathnormal
mathop mathopen mathord mathpunct mathrel mathring mathrm mathscr mathsf mathsfit mathsterling mathstrut mathtt max
mbox measuredangle medspace mho mid middle min minuscolon minuscoloncolon minuso mod models mp mu multimap
nLeftarrow nLeftrightarrow nRightarrow nVDash nVdash nabla natnums natural ncong ne nearrow neg 
neq nexists ngeq ngeqq ngeqslant ngtr ni nleftarrow nleftrightarrow nleq nleqq
nleqslant nless nmid nobreak nobreakspace nolimits nonumber not notag notin notni nparallel nprec npreceq
nrightarrow nshortmid nshortparallel nsim nsubseteq nsubseteqq nsucc nsucceq nsupseteq nsupseteqq ntriangleleft
ntrianglelefteq ntriangleright ntrianglerighteq nu nvDash nvdash nwarrow o odot oe oiiint oiint oint omega omicron
ominus operatorname operatornamewithlimits oplus ordinarycolon origof oslash otimes over overbrace overgroup
overleftarrow overleftharpoon overleftrightarrow overline overlinesegment overrightarrow overrightharpoon overset
owns parallel partial perp phase phi pi pitchfork plim plusmn pm pmb pmod pod pounds prec precapprox
preccurlyeq preceq precnapprox precneqq precnsim precsim prime prod projlim propto psi qquad quad r rArr rBrace
rVert rang rangle rarr ratio rbrace rbrack rceil real reals ref restriction rfloor rgroup rhd rho right rightarrow
rightarrowtail rightharpoondown rightharpoonup rightleftarrows rightleftharpoons rightrightarrows rightsquigarrow
rightthreetimes risingdotseq rm rmoustache rparen rq rrbracket rtimes rvert scriptscriptstyle scriptstyle sdot
searrow sec sect set setminus sf sh sharp shortmid shortparallel sigma sim simcolon simcoloncolon simeq sin sinh
smallfrown smallint smallsetminus smallsmile smile sout space spades spadesuit sphericalangle sqcap sqcup sqrt
sqsubset sqsubseteq sqsupset sqsupseteq square ss stackrel star sub sube subset subseteq subseteqq subsetneq
subsetneqq substack succ succapprox succcurlyeq succeq succnapprox succneqq succnsim succsim sum sup supe supset
supseteq supseteqq supsetneq supsetneqq surd swarrow tag tan tanh tau tbinom text textasciicircum textasciitilde
textbackslash textbar textbardbl textbf textbraceleft textbraceright textcircled textcopyright textdagger
textdaggerdbl textdegree textdollar textellipsis textemdash textendash textgreater textit textless textmd textnormal
textquotedblleft textquotedblright textquoteleft textquoteright textregistered textrm textsc textsf textsterling
textstyle texttt textunderscore textup tfrac tg th therefore theta thetasym thickapprox thicksim thickspace
thinspace tilde times to top triangle triangledown triangleleft trianglelefteq triangleq triangleright
trianglerighteq tt twoheadleftarrow twoheadrightarrow u uArr uarr ulcorner underbar underbrace undergroup
underleftarrow underleftrightarrow underline underlinesegment underrightarrow underset unlhd unrhd uparrow
updownarrow upharpoonleft upharpoonright uplus upsilon upuparrows urcorner utilde v vDash varDelta varGamma
varLambda varOmega varPhi varPi varPsi varSigma varTheta varUpsilon varXi varcoppa varepsilon varinjlim varkappa
varliminf varlimsup varnothing varphi varpi varprojlim varpropto varrho varsigma varsubsetneq varsubsetneqq
varsupsetneq varsupsetneqq vartheta vartriangle vartriangleleft vartriangleright varvdots vcentcolon vdash vdots vec
vee veebar vert wedge weierp widecheck widehat widetilde wp wr xLeftarrow xLeftrightarrow xRightarrow
xcancel xhookleftarrow xhookrightarrow xi xleftarrow xleftequilibrium xleftharpoondown xleftharpoonup
xleftrightarrow xleftrightharpoons xlongequal xmapsto xrightarrow xrightequilibrium xrightharpoondown
xrightharpoonup xrightleftarrows xrightleftharpoons xtofrom xtwoheadleftarrow xtwoheadrightarrow yen zeta
""".split())
TEX_ENVS = frozenset("""array matrix pmatrix bmatrix Bmatrix vmatrix Vmatrix smallmatrix subarray cases dcases rcases
drcases align aligned split gather gathered alignat alignedat equation multline""".split())
DISPLAY_FORM = ("a displayed formula is one line with an empty line above it and below it; the line begins with "
                "`$$` and ends with `$$` and holds no other `$`, no backtick and no backslash straight before the "
                "closing `$$` (`$$ a = b $$`; a long formula stays on its one line)")
FENCE_FORM = ("a code fence (``` or ~~~) the gate cannot be sure of. A code fence starts at the very beginning of "
              "its line (not in a list, in a quotation or after spaces), the line that opens one with backticks has "
              "no other backtick, and the line that closes it has nothing else on it")
UNCLOSED_FENCE = ("a code fence (``` or ~~~) that is never closed, so the gate cannot tell which of the lines after it are "
                  "code. Close it")
COMMENT_FORM = ("`<!--` where the gate cannot be sure what is commented out. An HTML comment starts at the very "
                "beginning of a line and nothing follows its `-->` on that line (and `<!-->` and `<!--->` are not "
                "comments for every program: write `<!-- -->`); in running text, leave `<!--` out")
UNCLOSED_COMMENT = "an HTML comment (`<!--`) that is never closed. Close it with `-->`"
RAW_HTML = ("a line that begins with an HTML tag. HTML can hide the lines after it from a reader, or show them as "
            "something other than a table, so the gate does not read past it: write this file without HTML")
FRONT_MATTER = ("a first line `---`, which some programs take for the start of a block of settings and do not show. "
                "Begin the file with a heading or with text")

def column(cell):
    """A header cell as the name of a column: its letters, in lower case, with single spaces. Backticks, bold
    and italic marks, colons, extra spaces and the like do not make it another name."""
    return " ".join(re.sub(r"[^a-z]+", " ", cell.lower()).split())

# What the gate takes from a cell it reads. Each has one exact form: a program that shows Markdown shows that form
# as what is typed, and anything else in the cell (a star, an underscore, a remark, a space that is not a space)
# may be shown as something else, so the cell is then not read as that name, verdict or fingerprint at all.
SPAN = re.compile(r"(`+)([^`]+)\1(?!`)")                    # a code span: text between backticks, shown as typed
VERDICT = re.compile(r"(\*\*|__|\*|_|`+|)(faithful(?:[ \t]+to[ \t]+a[ \t]+documented[ \t]+correction)?)(\.?)\1(\.?)", re.I)
PRINT = re.compile(r"(`+|)([0-9a-f]{64})\1", re.I)
BETWEEN_NAMES = re.compile(r"(?:[ \t,;]|<br[ \t]*/?>)+", re.I)

def is_name(s):
    """Whether `s` can be a Lean name: letters, digits, the other characters Lean takes in a name (`℘`, `ₙ`)
    and `_ . ' ! ?`, with at least one that is none of these five, and nothing else (no space, no mark of Markdown). A
    part written between `«` and `»` may hold any printing characters, and single spaces between them. (This only says the cell holds a name and nothing more. Which
    claim it is, is settled by claims.txt: a name counts only if it is listed there, character for character.)"""
    parts = re.findall(r"«([^«»]*)»", s)
    rest = re.sub(r"«[^«»]*»", "x", s)
    def shows(part):
        return (bool(part) and all(ch == " " or (ch.isprintable() and not ch.isspace()) for ch in part)
                and "`" not in part and "  " not in part and part == part.strip(" "))
    def letter(ch):
        return ch.isalnum() or (ch.isprintable() and id_rest(ch) and ch not in "_'!?")
    return (any(letter(ch) for ch in rest) and all(letter(ch) or ch in "_.'!?" for ch in rest)
            and all(shows(part) for part in parts))

def name_in(cell):
    """The Lean name in a `Lean name` cell of REVIEW.md: the cell is one code span holding one Lean name, and
    nothing else. None for any other cell."""
    m = SPAN.fullmatch(cell.strip(" \t"))
    name = m.group(2).strip(" \t") if m else ""
    return name if is_name(name) else None

def verdict_in(cell):
    """The verdict a cell gives: `faithful` or `faithful to a documented correction` when the cell says exactly
    that (in any capitals, with or without one full stop, plain or in one pair of bold or italic marks or of
    backticks around the whole of it); otherwise the cell as it is written, which is then neither."""
    c = cell.strip(" \t")
    m = VERDICT.fullmatch(c)
    return " ".join(m.group(2).lower().split()) if m and not (m.group(3) and m.group(4)) else c.lower()

def print_in(cell):
    """The fingerprint a cell gives: 64 hex digits, plain or between backticks; otherwise the cell as written."""
    c = cell.strip(" \t")
    m = PRINT.fullmatch(c)
    return m.group(2).lower() if m else c.lower()

def names_in(cell):
    """The Lean names in a `Lean name` cell of RESULTS.md, or None if the cell holds anything besides names.
    Each name stands between backticks; commas, semicolons, spaces and `<br>` separate names; an empty cell,
    or one of nothing but dashes, names nothing. Whatever else stands in the cell (a name without backticks, a
    remark, a struck-out name) is something a reader of the page sees and the gate would otherwise pass over
    or read differently, so the cell is not read at all."""
    c = cell.strip(" \t")
    if not c or re.fullmatch(r"[-–—]+", c):
        return []
    names, pos = [], 0
    while pos < len(c):
        m = SPAN.match(c, pos)
        name = m.group(2).strip(" \t") if m else ""
        if not is_name(name):
            return None
        names.append(name)
        pos = m.end()
        gap = BETWEEN_NAMES.match(c, pos)
        if pos < len(c) and not gap:
            return None
        pos = gap.end() if gap else pos
    return names

def reviews(pdir):
    """The review rows of sources/<paper>/REVIEW.md. The format is in the docstring at the top. The last row for a
    name counts. Anything that may be a row and cannot be read as one makes the whole file unreadable: the gate
    cannot know which statement it is about. So does a row for a name that is not a claim of the paper."""
    rows, bad = Reviews(), []
    f = pdir / "REVIEW.md"
    found, stray = tables(f.read_text(errors="replace")) if f.is_file() else ([], [])
    listed = set(claim_names(pdir)) if found and (pdir / "claims.txt").is_file() else set()
    squeezed = [k.replace(" ", "") for k in REVIEW_COLUMNS]
    for t in found:
        heads = [column(c) for c in t.head]
        have = [k for k in REVIEW_COLUMNS if k in heads]
        near = [c for c in heads if c not in REVIEW_COLUMNS and any(k in c.replace(" ", "") for k in squeezed)]
        if near:
            bad.append((t.line, "a table with a column named `{}`, which has the name of one of the review columns "
                                "(`Lean name`, `Verdict`, `Fingerprint`) in it: the gate cannot tell whether the table "
                                "is meant as reviews. In a table of reviews name the three columns exactly so; give "
                                "any other column, and any other table, names without these words".format(
                                    next(c.strip(" \t") for c in t.head if column(c) == near[0]))))
            continue
        if 0 < len(have) < len(REVIEW_COLUMNS):
            bad.append((t.line, "a table with some, but not all, of the columns `Lean name`, `Verdict` and `Fingerprint`: "
                                "the gate cannot read its rows as reviews. Name the three columns exactly so"))
            continue
        if not have:
            continue                                                 # some other table: not the gate's business
        if any(heads.count(k) > 1 for k in REVIEW_COLUMNS):
            bad.append((t.line, "a table with two columns of the same name among `Lean name`, `Verdict` and "
                                "`Fingerprint`: the gate cannot tell which of them counts"))
            continue
        cols = [heads.index(k) for k in REVIEW_COLUMNS]
        for i, raw in t.rows:
            if len(raw) <= max(cols):
                bad.append((i, CELL_COUNT))
                continue
            name = name_in(raw[cols[0]])
            if name is None:
                bad.append((i, "a row whose `Lean name` cell is not one Lean name between backticks, so that the gate "
                               "cannot tell which statement the row is about. Write the full Lean name between "
                               "backticks, and nothing else in the cell; each statement has a row of its own"))
            elif name not in listed:
                # A row under another spelling of a claim (`P.«x»` for `P.x`), or for a claim that was renamed,
                # is a row a reader takes to be about that claim; the gate cannot tell, so it does not pass it over.
                bad.append((i, f"a row for `{name}`, which claims.txt does not list. Every row is about a claim, "
                               "under exactly the name claims.txt gives it: if the claim is listed under another "
                               "spelling, use that one; if it was renamed or taken out, take its rows out too (git "
                               "keeps them)"))
            else:
                rows[name] = (verdict_in(raw[cols[1]]), print_in(raw[cols[2]]))
    bad += stray
    rows.unreadable = min(bad) if bad else None
    return rows

def unreviewed(name, fact, rows, where="REVIEW.md"):
    """None if `name` has a review row that allows freezing its current statement; otherwise why not."""
    fp = reviewed_as(fact)
    if getattr(rows, "unreadable", None):
        return ("{}, line {}: {}. Until that is put right the gate relies on no row of the file".format(where, *rows.unreadable))
    if name not in rows:
        return (f"no row for it in {where}. After the independent review (docs/3-statements.md) the row is: "
                f"| `{name}` | Faithful | `{fp}` |")
    verdict, seen = rows[name]
    if verdict not in FAITHFUL:
        return (f"its row in {where} says \"{verdict}\"; only Faithful or Faithful to a documented correction can be "
                "frozen. Fix the statement, have it reviewed again, and record the new row"
                + (" (if the reviewer's verdict was one of those two, write it in the cell with nothing added)"
                   if "faithful" in verdict else ""))
    if not re.fullmatch(r"[0-9a-f]{64}", seen):
        return (f"its row in {where} has no fingerprint the gate can read ("
                + (f"the cell holds \"{seen[:24]}{'…' if len(seen) > 24 else ''}\"" if seen else "the cell is empty")
                + "): it holds the 64 characters that --fingerprint printed for the version the reviewer saw, plain or "
                f"between backticks, and nothing else. The statement as it is now has {fp}")
    if seen != fp:
        return (f"its row in {where} is for another version: the statement, or a definition it depends on, has "
                f"changed since that review (row {seen[:12]}…, now {fp[:12]}…). Have the current version "
                f"reviewed, then record its fingerprint: {fp}")
    return None

# --- every paper at once: the progress page and the finish checklist ---------------------------------------------

PAPER_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
def claim_names(pdir):
    """The names in claims.txt, in order: one per line, blank lines and lines beginning with `#` skipped. A
    name listed twice stops the gate: counting it twice is how copies of one claim look like several results.
    So does a folder or a claim whose name could not be shown as it is: both go on the mathematician's page."""
    if not PAPER_ID.fullmatch(pdir.name):
        sys.exit(f"sources/{pdir.name!r} cannot be the folder of a paper: its name goes on the mathematician's page and "
                 "into commands as it is, so it is made of the letters a to z and A to Z, digits, `.`, `_` and `-` and "
                 "begins with a letter or a digit. Rename the folder.")
    lines = [l.strip() for l in (pdir / "claims.txt").read_text(encoding="utf-8-sig", errors="replace").splitlines()]
    names = [l for l in lines if l and not l.startswith("#")]
    odd = [n for n in names if not is_name(n)]
    if odd:
        sys.exit(f"sources/{pdir.name}/claims.txt lists what cannot be shown as a Lean name: {', '.join(repr(n) for n in odd[:5])}"
                 + (" …" if len(odd) > 5 else "") + ". A claim is one Lean name on a line by itself. A name that holds "
                 "a backtick, a character that does not print or two spaces in a row cannot be put on the mathematician's "
                 "page as it is: rename the declaration.")
    twice = sorted({n for n in names if names.count(n) > 1}) if len(set(names)) < len(names) else []
    if twice:
        sys.exit(f"sources/{pdir.name}/claims.txt lists a claim more than once: {', '.join(twice[:10])}"
                 + (" …" if len(twice) > 10 else "") + ". Each claim is listed once; remove the repeated lines.")
    return names

def loose(line):
    """Whether a line of running text has a bar that may be meant to divide cells: a `|` that is not written
    `\\|` and does not stand in a code span (between backticks). Lean text is full of bars, and in running text
    backticks are how they are written. (Inside a table that is different: see `split`.)"""
    i, n = 0, len(line)
    while i < n:
        c = line[i]
        if c == "\\":
            j = i
            while j < n and line[j] == "\\":
                j += 1
            if line[j:j + 1] == "|" and j - i > 1:          # after two backslashes or more the gate is not sure:
                return True                                 # the line is looked at, and `split` reports it
            # `\|` is a bar that is text, and `\`` a backtick that opens no code span.
            i = j + 1 if line[j:j + 1] == "|" or (line[j:j + 1] == "`" and (j - i) % 2) else j
        elif c == "`":
            j = i
            while j < n and line[j] == "`":
                j += 1
            close = next((m for m in re.finditer(r"`+", line[j:]) if len(m.group()) == j - i), None)
            i = j + close.end() if close else j             # a run of backticks that is never closed is just text
        elif c == "|":
            return True
        else:
            i += 1
    return False

def split(line):
    """A line of a table, divided at its bars: (pieces, sure). Every `|` divides, between backticks too, as
    in the programs that show Markdown tables; only `\\|` is a bar that is text. `sure` is False when a bar
    follows two or more backslashes, which those programs do not all read alike."""
    parts, cur, i, n, sure = [], [], 0, len(line), True
    while i < n:
        c = line[i]
        if c == "\\":
            j = i
            while j < n and line[j] == "\\":
                j += 1
            if line[j:j + 1] == "|":
                sure = sure and j - i == 1
                cur.append(line[i:j - 1] + "|"); i = j + 1
            else:
                cur.append(line[i:j]); i = j
        elif c == "|":
            parts.append("".join(cur)); cur = []; i += 1
        else:
            cur.append(c); i += 1
    parts.append("".join(cur))
    return parts, sure

def cells(line):
    """The cells of a table line that begins and ends with `|`, or None if it does not begin and end so."""
    parts, _ = split(line.rstrip(" \t"))
    if len(parts) < 3 or parts[0] or parts[-1]:
        return None
    return [c.strip(" \t") for c in parts[1:-1]]

DASHES = re.compile(r":?-+:?")
LEAD = re.compile(r"(?:[ \t>]|[-*+][ \t]|\d{1,9}[.)][ \t])*")       # spaces, quotation marks and list marks before a line's text
TAG = re.compile(r"<(?:[A-Za-z][A-Za-z0-9-]*(?=[ \t/>]|$)|[/!?])")

def tables(text):
    """The Markdown tables of a file, and everything in it that the gate cannot be sure how to read:
    (tables, problems), where `problems` is a sorted list of (line, what is wrong there). Each table has
    `line` (of its header), `head` (the header's cells) and `rows`, a list of (line, cells).

    Markdown is read differently by different programs, and the gate must not count a row that a reader of
    the page does not see as one, nor pass over a row that the reader does see. So it reads one strict form,
    on which those programs agree, and reports everything else that could be, hide or disguise a table:

    - A table is a header line, directly under it a line of dashes, then its rows. Every one of these lines
      starts at the very beginning of its line and begins and ends with `|`; the header, the line of dashes and
      every row have the same number of cells; there is an empty line (or the start of the file) before the
      header and an empty line (or the end of the file) after the last row. Inside a table every `|` divides
      cells, between backticks too; a bar that is text is written `\\|`.
    - Any other line with a `|` is a problem, unless the bar is written `\\|` or stands between backticks.
    - A fenced code block is not read: a table inside one is not a table. Its fence starts at the very
      beginning of a line; a fence anywhere else (in a list, in a quotation, after spaces), three backticks
      with more backticks after them on the line, and a fence that is never closed are problems.
    - An HTML comment is not read either, if it starts at the very beginning of a line and nothing follows its
      `-->`. `<!--` anywhere else, a comment that is never closed, and a line that begins with any other HTML
      tag are problems: HTML can hide what follows it, or stop it from being shown as a table.
    - A second line of dashes inside a table is a problem: it is what two tables with no empty line between
      them look like."""
    lines = re.split(r"\r\n|\r|\n", text[1:] if text.startswith("\ufeff") else text)
    n, problems = len(lines), []
    shown, i = list(lines), 0                       # None for the lines of code blocks and comments
    if lines[0].rstrip() == "---":
        problems.append((1, FRONT_MATTER))
    while i < n:
        line = lines[i]
        lead = LEAD.match(line).end()
        rest = line[lead:]
        if rest.startswith(("```", "~~~")):
            mark = re.match(r"`+|~+", rest).group()
            if lead or (mark[0] == "`" and "`" in rest[len(mark):]):
                problems.append((i + 1, FENCE_FORM))                # and the line is read as ordinary text
            else:
                close = re.compile(r"( *)" + re.escape(mark[0]) + "{%d,}[ \t]*" % len(mark))
                j, m = i + 1, None
                while j < n:
                    m = close.fullmatch(lines[j])
                    if m and len(m.group(1)) <= 3:                  # deeper in than that, it is a line of the code
                        break
                    j, m = j + 1, None
                if m is None:
                    problems.append((i + 1, UNCLOSED_FENCE))        # and its lines are then read as ordinary text
                else:
                    if m.group(1):
                        problems.append((j + 1, FENCE_FORM))
                    shown[i:j + 1] = [None] * (j + 1 - i)
                    i = j
        elif line.startswith(("<!-->", "<!--->")):                  # a whole comment for some programs, an open one for others
            problems.append((i + 1, COMMENT_FORM))
        elif line.startswith("<!--"):
            j, e = i, line.find("-->", 4)
            while e < 0 and j + 1 < n:
                j += 1
                e = lines[j].find("-->")
            if e < 0:
                problems.append((i + 1, UNCLOSED_COMMENT))          # and its lines are then read as ordinary text
                shown[i] = ""
            else:
                if lines[j][e + 3:].strip():
                    problems.append((j + 1, COMMENT_FORM))
                shown[i:j + 1] = [None] * (j + 1 - i)
                i = j
        elif "<!--" in line:
            problems.append((i + 1, COMMENT_FORM))
        elif TAG.match(rest):
            problems.append((i + 1, RAW_HTML))
        i += 1
    empty = lambda k: k < 0 or k >= n or (shown[k] is not None and not shown[k].strip(" \t"))
    def dashes(l):
        """Whether a line is meant as the line of dashes under a header (its form is then checked by `read`)."""
        if l is None or not loose(l):
            return False
        l = l.strip(" \t")
        l = l[1:] if l.startswith("|") else l
        l = l[:-1] if l.endswith("|") and not l.endswith("\\|") else l
        return all(DASHES.fullmatch(c.strip(" \t")) for c in split(l)[0])
    def read(k):
        """The cells of table line k, with what is wrong with its form reported."""
        line = shown[k]
        if not line.startswith("|"):
            problems.append((k + 1, INDENTED if line[LEAD.match(line).end():].startswith("|") else OUTER_BARS))
        elif not split(line)[1]:
            problems.append((k + 1, TWO_BACKSLASHES))
        elif cells(line) is None:
            problems.append((k + 1, OUTER_BARS))
        else:
            return cells(line)
        return None
    found, i = [], 0
    while i < n:
        line = shown[i]
        if line is None or not loose(line):                         # (an empty line, or text without a bar)
            i += 1
            continue
        if dashes(line) or not (i + 1 < n and dashes(shown[i + 1])):
            problems.append((i + 1, NO_TABLE))
            i += 1
            continue
        if not empty(i - 1):
            problems.append((i + 1, BEFORE_TABLE))
        head, under = read(i), read(i + 1)
        t = types.SimpleNamespace(line=i + 1, head=head or [], rows=[])
        if under is not None and not all(DASHES.fullmatch(c) for c in under):
            problems.append((i + 2, HEAD_COUNT))
        elif head is not None and under is not None and len(head) != len(under):
            problems.append((i + 2, HEAD_COUNT))
        i += 2
        while i < n and shown[i] is not None and (loose(shown[i]) or shown[i].lstrip().startswith("|")):
            if dashes(shown[i]):
                problems.append((i + 1, SECOND_RULE))
            else:
                row = read(i)
                if row is not None and head is not None and len(row) != len(head):
                    problems.append((i + 1, CELL_COUNT))
                elif row is not None:
                    t.rows.append((i + 1, row))
            i += 1
        if not empty(i):
            problems.append((i + 1, AFTER_TABLE))
        found.append(t)
    return found, sorted(set(problems))

# What leaves a row of RESULTS.md out of the count: its Notes are, or begin with, one of these two markers and a
# colon (`no claim: notation`, `**Cited background**: [3]`, `No claim.`). Anything else that begins with the
# words is a sentence about a result and no marker: `No claims are weakened here`, `No claim of optimality is
# made`, `Cited background, but the proof here is new`.
EXEMPT = re.compile(r"(?:no claim|cited background)_{0,2}(?::|\.?$)")
# A third marker, `out of scope:`, leaves out a result that the mathematician has said need not be proved. It is
# theirs alone to use: the gate asks for sources/<paper>/SCOPE.md, which quotes what they said, and never says
# plain "finished" for a paper with such rows.
SCOPED = re.compile(r"out of scope_{0,2}(?::|\.?$)")

def results(pdir):
    """The paper's results, from sources/<paper>/RESULTS.md: (rows, error). Each row is a dict with `label`
    (what the row calls the result), `names` (the Lean names in its `Lean name` cell; none, and `odd`, when
    the cell holds something besides names), `notes` (its `Notes`
    cell, in lower case without backticks and stars), `exempt` (the notes begin with the marker `no claim:` or
    `cited background:`, and the name cell could be read) and `near` (they begin with those words, but not as
    a marker). The format is in the docstring at the top. `error` says, in words, why the file cannot be
    read, and is None when it can; then there are no rows."""
    f, where = pdir / "RESULTS.md", f"sources/{pdir.name}/RESULTS.md"
    advice = "(the form is in docs/2-workflow.md)"
    if not f.is_file():
        return [], f"{where} is missing: the paper's results are counted by its rows {advice}"
    found, stray = tables(f.read_text(errors="replace"))
    rows, bad = [], [(i, what + (": the gate will not pass over what may be a result" if what is NO_TABLE else ""))
                     for i, what in stray]
    for t in found:
        heads = [column(c) for c in t.head]
        if "lean name" not in heads or "notes" not in heads:
            bad.append((t.line, "a table without the columns `Lean name` and `Notes`, which the gate cannot read as "
                                "results; keep only tables of results in this file"))
            continue
        if any(heads.count(k) > 1 for k in ("lean name", "notes", "result")):
            bad.append((t.line, "a table with two columns of the same name among `Result`, `Lean name` and `Notes`: "
                                "the gate cannot tell which of them counts"))
            continue
        more = [c.strip(" \t") for c in t.head if column(c) != "lean name" and "leanname" in column(c).replace(" ", "")]
        if more:
            bad.append((t.line, f"a table with a second column for Lean names (`{more[0]}`), which the gate would not "
                                "read: put every Lean name of a row in its `Lean name` cell"))
            continue
        name_at, notes_at, label_at = heads.index("lean name"), heads.index("notes"), heads.index("result") if "result" in heads else None
        for i, raw in t.rows:
            if len(raw) <= max(name_at, notes_at):
                bad.append((i, CELL_COUNT))
                continue
            plain = [c.strip(" \t`*_") for c in raw]                 # for the row's label, which only says which row is meant
            notes = " ".join(re.sub(r"[`*]", "", raw[notes_at]).lower().split()).strip("_ ")
            names = names_in(raw[name_at])
            label = plain[label_at] if label_at is not None and len(plain) > label_at else next((c for k, c in enumerate(plain) if k != name_at and c), "")
            if "$" in label or "\\" in label:
                bad.append((i, "a row whose name for the result holds `$` or a backslash. The name heads the result on "
                               "the mathematician's page and stands there in lists beside the names of other results; "
                               "some programs would typeset a formula in it, and with it whatever stands between two "
                               "such names. Write the name in plain words, without TeX (\"Theorem 2.4\", \"Lemma 3 "
                               "(compactness)\")"))
                continue
            hidden = hides(label)
            if hidden:              # (the label is one line, so "line 1" is the label)
                bad.append((i, "a row whose name for the result cannot go on the mathematician's page, where it heads "
                               "the statement: " + re.sub(r"^line 1 ", "it ", hidden)))
                continue
            rows.append({"label": label or f"the row at line {i}", "names": names or [], "odd": names is None, "line": i,
                         "notes": notes, "exempt": bool(EXEMPT.match(notes)) and names is not None,
                         "scoped": bool(SCOPED.match(notes)) and names is not None,
                         "near": notes.startswith(("no claim", "cited background", "out of scope"))
                                 and not EXEMPT.match(notes) and not SCOPED.match(notes)})
    if bad:
        i, what = min(bad)
        return [], f"{where}, line {i}: {what} {advice}"
    if not found:
        return [], f"{where} has no table of results: no table with the columns `Lean name` and `Notes` {advice}"
    return rows, None

def restates(row, earlier):
    """Whether a row that names a claim again says which earlier row it restates: its Notes begin with `same as`
    and then the label of that row (its `Result` cell) or the Lean name they share. `earlier` has, for each
    claim the row repeats, the row that named it first. Capital letters, backticks and stars do not matter;
    after the label or name the notes may go on, but not with more of a word or number (`same as Lemma 1` does
    not restate Lemma 10)."""
    if not row["notes"].startswith("same as "):
        return False
    rest = row["notes"][len("same as "):]
    def said(target):
        target = " ".join(re.sub(r"[`*]", "", target).lower().split())
        tail = rest[len(target):]
        return bool(target) and rest.startswith(target) and not re.match(r"[\w']|\.\w", tail)
    return all(said(first["label"]) or said(n) for n, first in earlier.items())

def read_lock(pdir):
    """claims.lock.json: `claims`, the entry of each frozen claim, and `nodes`, the definitions under them (only
    nodes that hash to their own key are kept: they are an aid for saying WHICH definition changed; whether
    anything changed is decided by the claim's entry alone)."""
    f = pdir / "claims.lock.json"
    try:
        raw = json.loads(f.read_text()) if f.exists() else {}
    except ValueError:
        raw = None
    if not isinstance(raw, dict):
        sys.exit(f"{f.relative_to(ROOT)} cannot be read. It is written only by --freeze: restore it from git.")
    if set(raw) <= {"claims", "definitions"} and all(isinstance(v, dict) for v in raw.values()):
        claims, nodes = raw.get("claims", {}), raw.get("definitions", {})
    else:
        claims, nodes = raw, {}                 # an older format: one value per claim, straight at the top
    ok = lambda v: isinstance(v, dict) and set(v) == {"parts", "uses"} and hashes(v["parts"]) and hashes(v["uses"])
    return types.SimpleNamespace(claims=claims, nodes={k: v for k, v in nodes.items() if ok(v) and fingerprint(v) == k})

def write_lock(pdir, lock, F):
    """Write claims.lock.json, one line per claim and per definition. The definitions kept are the ones under
    some frozen claim; they come from the present state of the project (`F`) or from the lock as it was."""
    keep, queue = {}, [h for e in lock.claims.values() if frozen(e) for h in e["depends"].values()]
    while queue:
        k = queue.pop()
        node = F.nodes.get(k) or lock.nodes.get(k)
        if node and k not in keep:
            keep[k] = node; queue.extend(node["uses"].values())
    rows = lambda d, keys: ",\n".join(f"  {json.dumps(k)}: {json.dumps(d[k], sort_keys=True)}" for k in keys)
    (pdir / "claims.lock.json").write_text(
        '{\n "claims": {\n' + rows(lock.claims, sorted(lock.claims)) + '\n },\n "definitions": {\n'
        + rows(keep, sorted(keep, key=lambda k: (sorted(keep[k]["parts"]), k))) + "\n }\n}\n")

def survey(cache=True, decls=False):
    """The whole project: what Lean says, the project's problems, and every paper with the status of each claim
    and of each row of its RESULTS.md. With cache=False (the final check) nothing is taken from an earlier run
    or from a record: every module is replayed again, and every proof is followed for axioms, in Mathlib too.

    For a paper `P`: `status` has (word, note) for each claim; `rows` are the rows of RESULTS.md that need a
    claim, each with `why`, the reason it is not done (None when it is: every Lean name in the row is a claim
    that reads PROVED or DEFINED), and with `reviewed` and `written` (every name in the row is a claim that is
    reviewed and frozen; that exists in Lean); `table` says why RESULTS.md cannot be read, if it cannot;
    `repeat` says, for a row that names a claim an earlier row already names without saying `same as`, what is
    wrong (such a row counts for nothing); `unmatched` are the claims no counted row names; `loose` are the claims that
    are neither PROVED nor DEFINED and that no counted row names (as "Name (STATUS)"). The three counts on the
    progress page are counts of rows."""
    dirs = [f.parent for f in sorted((ROOT / "sources").glob("*/claims.txt"))]
    names = {d: claim_names(d) for d in dirs}
    F = facts([n for d in dirs for n in names[d]], decls=decls, thorough=not cache, sweep=True)
    S = types.SimpleNamespace(facts=F, problems=problems(F, cache), papers=[], thorough=not cache)
    for d in dirs:
        lock, rows = read_lock(d), reviews(d)
        P = types.SimpleNamespace(id=d.name, dir=d, names=names[d], reviews=rows, lock=lock,
                                  status={n: status(F, lock, n, S.problems, rows) for n in names[d]})
        P.done = [n for n in P.names if P.status[n][0] in ("PROVED", "DEFINED")]
        # Reviewed and frozen: frozen, unchanged since, and the review row for exactly that statement is on file.
        P.reviewed = [n for n in P.names if F.claims[n] and frozen(lock.claims.get(n)) == F.claims[n]["print"]
                      and not unreviewed(n, F.claims[n], rows)]
        P.frozen = [n for n in P.names if F.claims[n] and frozen(lock.claims.get(n))]
        listed, P.table = results(d)
        P.rows = [r for r in listed if not r["exempt"] and not r["scoped"]]
        P.scoped = [r["label"] for r in listed if r["scoped"]]      # left out at the mathematician's request
        P.exempt = [r["label"] for r in listed if r["exempt"]]      # recorded as stating nothing, or as quoted
        first = {}                                  # for each claim, the first row that names it
        for r in P.rows:
            stray = [n for n in r["names"] if n not in P.status]
            short = [n for n in r["names"] if n in P.status and n not in P.done]
            again = {n: first[n] for n in r["names"] if n in first}
            r["repeat"] = None
            if again and (len({id(row) for row in again.values()}) > 1 or not restates(r, again)):
                labels = sorted({row["label"] for row in again.values()})
                if len({id(row) for row in again.values()}) > 1:
                    lines = sorted({row["line"] for row in again.values()})
                    r["repeat"] = ("it names claims of more than one earlier row (" + ", ".join(labels) + "; lines "
                                   + ", ".join(map(str, lines)) + " of RESULTS.md), and one row "
                                   "cannot restate two results: give it a claim of its own that states what it says, or "
                                   "split it into one row for each result it restates")
                else:
                    n, label = next((n, row["label"]) for n, row in again.items())
                    r["repeat"] = (f"{n} is already the claim of {label}: if this row restates that result, begin its "
                                   f"Notes with `same as {label}`; if not, it needs a claim of its own")
            for n in r["names"]:
                first.setdefault(n, r)
            marker = (" (to leave a row out of the count, begin its Notes with `no claim:` or `cited background:`; "
                      "`out of scope:` is for a result the mathematician has said need not be proved)"
                      if r["near"] else "")
            r["why"] = ("its `Lean name` cell holds more than Lean names: write only the names there, each between "
                        "backticks, with commas between them, and put anything else in Notes" if r["odd"]
                        else "no Lean name" + marker if not r["names"]
                        else f"{stray[0]} is not listed in claims.txt" + marker if stray
                        else f"{short[0]} is {P.status[short[0]][0]}" if short else r["repeat"])
            r["reviewed"] = bool(r["names"]) and not r["repeat"] and all(n in P.reviewed for n in r["names"])
            # Written in Lean: every name is a claim of THIS paper and a declaration (a name that is a claim of
            # another paper says nothing about this one).
            r["written"] = bool(r["names"]) and not r["repeat"] and all(n in P.status and F.claims.get(n) for n in r["names"])
        P.total = len(P.rows)
        P.counts = tuple(sum(1 for r in P.rows if ok(r)) for ok in (lambda r: not r["why"], lambda r: r["reviewed"], lambda r: r["written"]))
        counted = {n for r in P.rows for n in r["names"]}
        P.unmatched = [n for n in P.names if n not in counted] if not P.table else []
        P.loose = [f"{n} ({P.status[n][0]})" for n in P.names if n not in P.done and n not in counted]
        P.untranslated = untranslated(P, F, lock, S.thorough) if d.name != "example" else []
        S.papers.append(P)
    return S

def written(path):
    return path.is_file() and path.read_text(errors="replace").strip() != ""

def example(path):
    """Whether a file or module belongs to the template's own example, which ships with a `sorry` on purpose and
    has to be deleted anyway."""
    return re.split(r"[./\\]", str(path))[:2] == ["Papers", "Example"]

DECLARES = re.compile(ALONE("(?:example|theorem|lemma|def|instance|abbrev)") + r"(?=\s*\S)")

def has_test(text):
    """Whether the text of a Sanity.lean declares anything: an `example`, `theorem`, `lemma`, `def`, `instance`
    or `abbrev`, outside comments and strings, whatever stands before it (`private`, `noncomputable`,
    `@[simp]`, `open X in`, a doc comment). The keyword must be followed by something, and does not count
    inside brackets (`attribute [local instance] foo`) or after `deriving`: those declare no test."""
    code = lex(text, strings=False)[0]
    for m in DECLARES.finditer(code):
        before = code[max(m.start() - 300, 0):m.start()].rstrip()
        if not (before.endswith("deriving") or re.search(r"\[[^\]]*$", before)):
            return True
    return False

def tally(problems):
    """How many problems of each kind, in the order they are listed: `2 AXIOM, 1 UNSAFE`."""
    words = [line.split(" ", 1)[0] for line in problems]
    return ", ".join(f"{words.count(w)} {w}" for w in dict.fromkeys(words))

def sorries_left():
    """How often the words `sorry` and `admit` stand in the text of Library/ and Papers/ (comments and strings
    ignored). A finished project has none, including in second proofs and side work that no claim depends on."""
    n = 0
    for f in sources("Library", "Papers"):
        raw = f.read_text(errors="replace")
        if ("sorry" in raw or "admit" in raw) and not example(f.relative_to(ROOT)):
            n += len(re.findall(r"\b(?:sorry|admit)\b", lex(raw, strings=False)[0]))
    return n

def blocking_issues():
    """Open issues that question a statement, a definition or the paper. Proofs being finished is not enough
    while one of these is open."""
    out = []
    for f in sorted((ROOT / "issues" / "open").glob("*.md")):
        head = f.read_text(errors="replace")[:1500].lower()
        m = re.search(r"^- kind:(.*)$", head, flags=re.M)
        kind = m.group(1) if m else head
        if any(k in kind for k in ("statement", "definition", "faithful", "false", "vacuous", "paper error", "review")):
            out.append(f.name)
    return out

def unfinished(S):
    """Why the work is not finished yet, as a list of reasons; empty when it is. This is the part of the list
    under "Done" in docs/9-finishing.md that a program can check. A file counts as written only if it has
    something in it."""
    why, F = [], S.facts
    some = lambda items, k=5: ", ".join(items[:k]) + (" …" if len(items) > k else "")
    if S.problems:
        why.append(f"{len(S.problems)} problem(s) reported by the gate: {tally(S.problems)} (each is listed with what to "
                   "do about it; nothing counts as proved until they are gone)")
    papers = [P for P in S.papers if P.id != "example"]
    if not papers:
        why.append("no paper has its results listed yet (sources/<id>/claims.txt)")
    sanity = {d.name for d in (ROOT / "Papers").glob("*") if d.is_dir()}
    for P in papers:
        if P.table:
            why.append(f"paper {P.id}: {P.table}")
        elif not (P.total > 0 and P.counts[0] == P.total):
            left = [f"{r['label']} ({r['why']})" for r in P.rows if r["why"]]
            why.append(f"paper {P.id}: {P.counts[0]} of {P.total} results proved (the rows of RESULTS.md that need a "
                       f"claim)" + ("; not done: " + some(left, 6) if left else ""))
        # Every claim, whether or not a row names it: none may be other than PROVED or DEFINED. (Those that a
        # counted row names are in the line above, under their row.)
        if P.loose:
            why.append(f"paper {P.id}: {len(P.loose)} claim(s) of claims.txt that are not PROVED or DEFINED: " + some(P.loose, 8))
        if P.unmatched:
            why.append(f"paper {P.id}: {len(P.unmatched)} claim(s) of claims.txt that no row of RESULTS.md names: "
                       + some(P.unmatched, 8) + ". Every claim must be accounted for by a row: write its name in the `Lean "
                       "name` cell of the result it states (a row marked `no claim` or `cited background` is left out "
                       "of the count and accounts for no claim), or take it out of claims.txt if it is not a result of "
                       "the paper")
        gap = [n for n in P.frozen if n not in P.reviewed and P.status[n][0] != "CHANGED"]
        if P.reviews.unreadable:
            why.append("paper {}: sources/{}/REVIEW.md, line {}: {}. Until that is put right no statement counts as "
                       "reviewed".format(P.id, P.id, *P.reviews.unreadable))
        elif gap:
            why.append(f"paper {P.id}: {len(gap)} frozen claim(s) with no review row for the frozen statement in "
                       f"REVIEW.md (Faithful, with the fingerprint from --fingerprint): " + some(gap))
        if P.scoped and not written(P.dir / "SCOPE.md"):
            why.append(f"paper {P.id}: {len(P.scoped)} row(s) of RESULTS.md are marked `out of scope:` ({some(P.scoped)}), but "
                       f"sources/{P.id}/SCOPE.md is missing. Only the mathematician narrows what is to be proved: that file "
                       "quotes what they said, with the date; without it every result of the paper is in scope")
        if written(P.dir / "SCOPE.md") and not P.scoped and not P.table:
            why.append(f"paper {P.id}: sources/{P.id}/SCOPE.md says the mathematician narrowed what is to be proved, but no "
                       "row of RESULTS.md is marked `out of scope:`. RESULTS.md lists every result of the paper, the ones "
                       "left out too, each with Notes that begin `out of scope:`; a narrowed paper is then reported as "
                       "partial, with what was left out. If the limit was withdrawn, delete SCOPE.md")
        why += P.untranslated
        if not written(P.dir / "FINAL-REVIEW.md"):
            why.append(f"paper {P.id}: no final review on file (sources/{P.id}/FINAL-REVIEW.md)")
        if not written(P.dir / "COVERAGE.md"):
            why.append(f"paper {P.id}: no coverage pass on file (sources/{P.id}/COVERAGE.md)")
        if not any(written(f) for f in (P.dir / "second-opinion").rglob("*")):
            why.append(f"paper {P.id}: no skeptical-referee report on file (sources/{P.id}/second-opinion/)")
        if not written(P.dir / "CONFIRMATION.md"):
            why.append(f"paper {P.id}: no confirmation round on file (sources/{P.id}/CONFIRMATION.md): it comes after "
                       "the pages for the mathematician are written, and its reviewer reads them (docs/9-finishing.md)")
        # The paper's tests live in Papers/<Name>/Sanity.lean, where <Name> is where its claims are declared
        # (Papers/<Name>/… or the single file Papers/<Name>.lean).
        for n in P.names:
            module = (F.claims[n] or {}).get("module", "Papers.?").split(".")
            if module[0] == "Papers" and len(module) > 1:
                sanity.add(module[1])
            else:
                why.append(f"paper {P.id}: the claim {n} is declared in {'.'.join(module)}, not under Papers/, so the "
                           "gate cannot tell which Sanity.lean tests its definitions; state the paper's results "
                           "under Papers/<Name>/")
    if (ROOT / "Papers" / "Example").exists() or (ROOT / "sources" / "example").exists():
        why.append("the template's example is still here (delete Papers/Example and sources/example)")
    for name in sorted(sanity - {"Example", "?"}):
        f = ROOT / "Papers" / name / "Sanity.lean"
        # (A Sanity.lean that is there is part of the build: `facts` stops if any file under Papers/ is not compiled.)
        if not (f.is_file() and has_test(f.read_text(errors="replace"))):
            why.append(f"Papers/{name}/Sanity.lean, the tests of the definitions, is missing or has no test in it: the gate "
                       "looks there for at least one `example`, `theorem`, `lemma`, `def`, `instance` or `abbrev` outside "
                       "comments and strings (modifiers and attributes before it are fine)")
        elif not any((m == f"Papers.{name}" or m.startswith(f"Papers.{name}.")) and m in F.modules
                     for m in F.modules.get(f"Papers.{name}.Sanity", ())):
            why.append(f"Papers/{name}/Sanity.lean imports no file of Papers/{name}/, so it cannot be testing the paper's "
                       "definitions: import the files that state them and test those")
    issues = blocking_issues()
    if issues:
        why.append(f"{len(issues)} open issue(s) about a statement, a definition or the paper")
    missing = [f for f in PAGES if not written(ROOT / f)]
    if missing:
        why.append("pages for the mathematician not yet written: " + ", ".join(missing))
    # Nothing unproved anywhere, decided three ways: from Lean's environment (every declaration compiled from
    # the project), from the build's warnings (an `example` leaves no declaration behind), and from the text.
    resting = sorted({n for n, m, axioms in F.rest if "sorryAx" in axioms and not example(m)})
    if resting:
        why.append(f"{len(resting)} declaration(s) of this project still rest on `sorry`: " + some(resting, 8))
    tops = tuple(top + os.sep for top in SCANNED)
    warned = [f"{p}:{l}" for p, l in F.warned if p.startswith(tops) and not example(p)]
    if warned:
        why.append(f"the build reports `sorry` in {len(warned)} place(s): " + some(warned, 8))
    n = sorries_left()
    if n:
        why.append(f"{n} `sorry` or `admit` left in the text of Library/ or Papers/")
    # Last, and only when nothing else is left: the page for the mathematician is the one the gate writes now.
    # (It follows from the files above, so while one of them is still wrong the page is not looked at; the
    # progress run rewrites it in any case.)
    if not why and page_state(S) == "stale":
        why.append("MAIN-STATEMENTS.md is not the page the gate writes from the translations on file: run `python3 "
                   "tools/check.py --page` (the page is never written or changed by hand; `tools/progress.py` also "
                   "brings it up to date)")
    return why

# --- the gate's own files ---------------------------------------------------------------------------------------

def template():
    """Whether the gate's own files are still those of the template this folder was copied from:
    (commit, changed files), with commit None when that cannot be told.

    A copy is made by `git clone` of the template followed by one commit that moves LICENSE to
    docs/TEMPLATE-LICENSE (docs/0-start.md), so the commit before that one is the template, and it is a commit
    of the public repository, which anyone can look up. This is a check on honest repairs: a gate that was
    changed on purpose can be changed to pass it too. Whoever needs more runs the template's own tools over the
    project (HOW-TO-VERIFY.md)."""
    code, (out, _) = run(["git", "log", "--diff-filter=A", "--format=%H", "--", "docs/TEMPLATE-LICENSE"], apart=True)
    if code != 0 or not out.split():
        return None, []
    code, (parent, _) = run(["git", "rev-parse", "--verify", "-q", out.split()[-1] + "^"], apart=True)
    if code != 0 or not parent.strip():
        return None, []
    code, (out, _) = run(["git", "diff", "--name-only", parent.strip(), "--", "tools", "lean-toolchain"], apart=True)
    code2, (more, _) = run(["git", "ls-files", "--others", "--exclude-standard", "--", "tools"], apart=True)    # files added since
    if code != 0 or code2 != 0:
        return None, []
    return parent.strip(), sorted({l for l in (out + "\n" + more).split("\n") if l.strip()})

def template_line():
    """One sentence on the gate's own files, for `--status` and the progress page; and whether they are changed."""
    commit, changed = template()
    if commit is None:
        return ("The gate could not compare its own files with the template: this folder's git history does not show "
                "the commit it was copied from.", False)
    if changed:
        return (f"NOTE: the gate's own files differ from the template this folder was copied from (commit {commit[:12]}): "
                + ", ".join(changed[:6]) + (" …" if len(changed) > 6 else "") + ". A result checked by a changed gate is "
                "checked again with the template's own tools before it is relied on (HOW-TO-VERIFY.md).", True)
    return f"The gate's own files (tools/, lean-toolchain) are those of the template at commit {commit[:12]}.", False

NOT_CHECKED = ("That is all a program can check. Before you tell the mathematician, go through the rest of the list "
               "under \"Done\" in docs/9-finishing.md: what the last confirmation round listed about a statement, "
               "that every page is complete and true, and the fresh-copy check.")

def finished_line(S):
    """What `--status` says when nothing is left: never plain "finished" for a paper that was narrowed."""
    papers = [P for P in S.papers if P.id != "example"]
    narrowed = [P for P in papers if P.scoped]
    back = "; ".join(f"paper {P.id}: MAIN-STATEMENTS.md shows {len(main_names(P.dir) or [])} of its {len(P.names)} "
                     "statements, the ones named in main.txt, translated back for the mathematician's own check"
                     for P in papers)
    if narrowed:
        left = "; ".join(f"paper {P.id}: {P.total} of {P.total + len(P.scoped)} results proved, {len(P.scoped)} left out "
                         f"({', '.join(P.scoped[:8])}{' …' if len(P.scoped) > 8 else ''})" for P in narrowed)
        head = ("Finished, for the part the mathematician asked for (PARTIAL SCOPE): every result in scope is proved, the "
                f"reviews are on file and the pages are written. Left out at their request, and not proved: {left}.")
    else:
        head = "Finished: every result of every paper is proved, the reviews are on file and the pages are written."
    return head + "\n" + back + ".\n" + template_line()[0] + "\n" + NOT_CHECKED

# --- commands ---------------------------------------------------------------------------------------------------

def todo(brief=False):
    """Every declaration in Library/ and Papers/ whose own proof contains `sorry`, split into READY and WAITING.
    With `brief`, the first thirty READY ones and the two counts: on a large project the whole queue is
    thousands of lines, read again after every item."""
    rows = [(n, m, w) for n, m, w in facts([], todo=True).todo if m.split(".")[0] in ("Library", "Papers")]
    ready = sorted((m, n) for n, m, w in rows if not w)
    waiting = sorted((m, n, w) for n, m, w in rows if w)
    for m, n in ready[:30] if brief else ready:
        print(f"READY    {n}   ({m})")
    for m, n, w in [] if brief else waiting:
        print(f"WAITING  {n}   ({m}; its statement mentions unproved: {', '.join(w)})")
    print(f"\n{len(ready)} ready, {len(waiting)} waiting")

def freeze(pdir, F, chosen, again):
    """Record the fingerprints of `chosen` in claims.lock.json. Each needs a review row for exactly its current
    statement; an entry that is already there and differs is replaced only with `again` (--refreeze)."""
    lock, rows, refused, done = read_lock(pdir), reviews(pdir), 0, 0
    where = f"sources/{pdir.name}/REVIEW.md"
    for n in chosen:
        fact, was = F.claims.get(n), frozen(lock.claims.get(n))
        if fact is None:
            why = "not a claim: it must be listed in claims.txt, spelled in full, and be a declaration in the project"
        elif was == fact["print"]:
            print(f"already frozen, unchanged: {n}")
            continue
        elif was and not again:
            why = (f"already frozen, and it differs from what was frozen: {difference(was, lock, fact['print'], F)}. A frozen "
                   "statement is not edited: restore it. If this is a correction that has been reviewed again, "
                   f"record why in NOTES.md and use --refreeze {n}")
        else:
            why = unreviewed(n, fact, rows, where)
        if why:
            print(f"REFUSED      {n}   ({why})")
            refused += 1
        else:
            lock.claims[n], done = fact["print"], done + 1
            print(f"re-froze {n} (its statement had changed; record why in NOTES.md)" if was else f"froze {n}")
    if done:
        write_lock(pdir, lock, F)
    elif not chosen:
        print("nothing to freeze: every claim is frozen already")
    sys.exit(1 if refused else 0)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, usage=argparse.SUPPRESS)
    ap.add_argument("paper", nargs="?", help="the folder name under sources/")
    act = ap.add_mutually_exclusive_group()
    act.add_argument("--fingerprint", nargs="*", metavar="NAME")
    act.add_argument("--freeze", nargs="+", metavar="NAME")
    act.add_argument("--refreeze", nargs="+", metavar="NAME")
    act.add_argument("--freeze-all", action="store_true")
    act.add_argument("--todo", action="store_true")
    act.add_argument("--status", action="store_true")
    act.add_argument("--translate", action="store_true")
    act.add_argument("--page", action="store_true")
    ap.add_argument("--brief", action="store_true")
    a = ap.parse_args()
    if a.todo:
        return todo(a.brief)
    if a.page:
        return write_page()
    if a.status:
        S = survey(cache=False)
        why = unfinished(S)
        note, changed = template_line()
        print("Not finished yet:\n" + "\n".join("  - " + w for w in why) + ("\n" + note if changed else "") if why else finished_line(S))
        if S.problems:
            print("\nThe problems reported by the gate:\n" + "\n".join(S.problems))
        sys.exit(1 if why else 0)
    if not a.paper:
        sys.exit(__doc__)
    pdir = ROOT / "sources" / a.paper
    if not (pdir / "claims.txt").exists():
        sys.exit(f"No sources/{a.paper}/claims.txt. List the paper's results there, one Lean name per line.")
    names, lock = claim_names(pdir), read_lock(pdir)
    F = facts(names)
    if a.fingerprint is not None:
        for n in a.fingerprint or names:
            fact = F.claims.get(n)
            print(f"{reviewed_as(fact) if fact else 'MISSING (no such claim in claims.txt and in Lean)':<64}  {n}")
        sys.exit(0 if all(F.claims.get(n) for n in a.fingerprint or names) else 1)
    if a.freeze or a.refreeze or a.freeze_all:
        chosen = a.freeze or a.refreeze or [n for n in names if not frozen(lock.claims.get(n))]
        return freeze(pdir, F, chosen, again=bool(a.refreeze))
    if a.translate:
        return translate(pdir, F, lock, reviews(pdir), names)

    bad, rows = problems(F), reviews(pdir)
    for line in bad:
        print(line)
    counts = {}
    for n in names:
        word, note = status(F, lock, n, bad, rows)
        counts[word] = counts.get(word, 0) + 1
        if not (a.brief and word in ("PROVED", "DEFINED")):
            print(f"{word:<12} {n}" + (f"   ({note})" if note else ""))
    unsigned = sum(1 for n in names if not frozen(lock.claims.get(n)))
    print(f"\n{a.paper}: " + ", ".join(f"{v} {k.lower()}" for k, v in sorted(counts.items())) +
          f" of {len(names)} claims; {unsigned} not yet frozen")
    sys.exit(1 if bad or any(k in counts for k in ("MISSING", "CHANGED", "NONSTANDARD", "UNREVIEWED")) else 0)

if __name__ == "__main__":
    main()
