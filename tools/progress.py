#!/usr/bin/env python3
"""Write PROGRESS.md and progress.html: where the whole project stands, from the gate's point of view.

    python3 tools/progress.py

The page never says more than the gate: every status on it is decided by `tools/check.py` (the same function the
gate itself uses), and the list under "What is left" is the one `python3 tools/check.py --status` checks.

The three bars of a paper count the rows of its `RESULTS.md` that need a claim (`tools/check.py`, RESULTS): a
row is proved when every Lean name in it is a claim that the gate reports PROVED or DEFINED, reviewed when
every one is reviewed and frozen, written when every one is a claim of this paper that exists in Lean. A row
without a Lean name counts for none of them, and neither does a row that names a claim an earlier row already
names without saying `same as`. Claims that no row names are listed below the bars and not counted; they keep
the work from being finished. If `RESULTS.md` is missing or cannot be read, the bars are empty and the page
says why.

What Lean computes: which declarations are proved and from which axioms, and whether a frozen statement, or a
definition it depends on, has changed. What comes from files the agents write, and is not checked by Lean: how
many results the paper has (the rows of `RESULTS.md`), the review rows (`REVIEW.md`) and the review reports.

Run it after every closed item. It builds the project, so do not run it while another build is going in the same
checkout."""
import html, pathlib, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check

ROOT = check.ROOT
SOURCES = ("Computed by Lean: which results are proved and from which axioms, and whether a frozen statement or a "
           "definition it depends on has changed. Written by the agents and not checked by Lean: the list of the "
           "paper's results (RESULTS.md), the review rows (REVIEW.md) and the review reports.")
LABELS = ("Results proved or defined", "Statements reviewed by a second agent and frozen", "Statements written in Lean")

def bar(done, total, width=30):
    if not total:
        return "·" * width
    k = round(width * done / total)
    return "█" * k + "░" * (width - k)

def pct(done, total):
    return f"{100 * done / total:.0f}%" if total else "–"

PAGE_HEAD = ['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
     '<meta http-equiv="refresh" content="60"><title>Progress</title><style>',
     'body{font:16px/1.5 system-ui,sans-serif;max-width:860px;margin:28px auto;padding:0 16px;color:#111;background:#fafaf8}',
     '@media (prefers-color-scheme:dark){body{background:#111;color:#eee}.t{background:#333!important}td,th{border-color:#333!important}}',
     '.row{display:grid;grid-template-columns:minmax(0,1fr);gap:4px;margin:12px 0}.t{height:16px;background:#e3e2dd;border-radius:5px;overflow:hidden}',
     '.t i{display:block;height:100%;background:#2a78d6}b{font-weight:600;font-size:14px}h2{margin-top:34px}',
     'table{border-collapse:collapse;width:100%;font-size:14px}td,th{text-align:left;padding:5px 8px;border-bottom:1px solid #ddd;vertical-align:top}',
     'code{font-size:13px;overflow-wrap:anywhere}.ok{color:#0b7a0b;font-weight:600}.warn{color:#b83232;font-weight:600}small{color:#777}',
     'pre{overflow:auto;font-size:13px}</style><h1>Progress</h1>']

def main():
    now = time.strftime("%Y-%m-%d %H:%M %Z")
    try:
        S = check.survey(decls=True)
    except SystemExit as e:
        err = str(e)[-1500:].replace(str(ROOT), ".").replace(str(pathlib.Path.home()), "~")   # nothing about this machine
        why = ("The figures cannot be computed right now: the project does not build, or cannot be inspected (an "
               "agent is probably in the middle of an edit). This page is rewritten as soon as it works again.")
        (ROOT / "PROGRESS.md").write_text(f"# Progress\n\nUpdated {now}.\n\n**{why}**\n\n```\n{err}\n```\n")
        (ROOT / "progress.html").write_text("\n".join(PAGE_HEAD + [
            f"<small>Updated {now}. This page reloads itself every minute.</small>",
            f'<p class="warn">{why}</p>', f"<pre>{html.escape(err)}</pre>"]))
        return
    bad, decls = S.problems, S.facts.decls
    papers = [P for P in S.papers if P.id != "example" or len(S.papers) == 1]
    claims = {n for P in S.papers for n in P.names}
    # Nothing counts as proved while the project has problems: the same rule as for the claims.
    proved = lambda n: not bad and not (decls[n]["axioms"] - check.STANDARD)
    lib = [n for n, f in decls.items() if f["kind"] == "thm" and f["module"].startswith("Library")]
    steps = [n for n, f in decls.items() if f["kind"] == "thm" and f["module"].startswith("Papers")
             and n not in claims and not f["module"].startswith("Papers.Example")]
    lib_done, steps_done = sum(map(proved, lib)), sum(map(proved, steps))
    left = check.unfinished(S)
    all_done = ("Nothing that a program can check is left. Before the work is called finished, run "
                "`python3 tools/check.py --status`: it goes through the same list after replaying every compiled "
                "file once more.")
    trouble = f"{len(bad)} problem(s) found: {check.tally(bad)}. Nothing counts as proved until they are removed."

    md = ["# Progress", "", f"Updated {now}.", "", SOURCES, ""]
    h = PAGE_HEAD + [f"<small>Updated {now}. This page reloads itself every minute.</small>", f"<p><small>{html.escape(SOURCES)}</small></p>"]
    def hbar(label, done, total):
        w = 100 * done / total if total else 0
        return (f'<div class="row"><span>{html.escape(label)}</span><div class="t"><i style="width:{w:.1f}%"></i></div>'
                f'<b>{done} of {total} ({pct(done, total)})</b></div>')
    if bad:
        md += [f"**{trouble}**", ""] + [f"- `{c}`" for c in bad] + [""]
        h += [f'<p class="warn">{trouble}</p><ul>'] + [f"<li><code>{html.escape(c)}</code></li>" for c in bad] + ["</ul>"]
    for P in papers:
        words = [P.status[n][0] for n in P.names]
        counts = P.counts
        extra = []                              # what the bars leave out, in words
        if P.table:
            extra.append(f"The results cannot be counted: {P.table}.")
        else:
            unstated = [r["label"] for r in P.rows if not r["written"] and not r["repeat"]]
            if unstated:
                extra.append(f"{len(unstated)} of the paper's results are not yet written in Lean, or their row in "
                             "RESULTS.md names no claim: " + ", ".join(unstated[:8]) + (" …" if len(unstated) > 8 else "") + ".")
            again = [r["label"] for r in P.rows if r["repeat"]]
            if again:
                extra.append(f"{len(again)} row(s) of RESULTS.md name a claim that an earlier row already names, and are "
                             "not counted: " + ", ".join(again[:8]) + (" …" if len(again) > 8 else "") + ". A row that "
                             "restates an earlier result begins its Notes with `same as` and that result's label or Lean "
                             "name; any other row needs a claim of its own.")
        if P.unmatched:
            extra.append(f"{len(P.unmatched)} claim(s) are named by no row of RESULTS.md and are not counted above: "
                         + ", ".join(f"`{n}`" for n in P.unmatched) + ". Every claim must be named by a row that counts (not one "
                         "marked `no claim` or `cited background`) before the work is finished.")
        detail = (f"{words.count('PROVED')} theorem(s) proved, {words.count('DEFINED')} definition(s) in place (a "
                  "definition has nothing to prove: it counts once it is reviewed, frozen and free of `sorry`).")
        final = ("Final review of the statements: done." if check.written(P.dir / "FINAL-REVIEW.md") else
                 "Final review of the statements: not yet done (it happens after every result is proved).")
        md += [f"## Paper {P.id}", "", "```"]
        md += [f"{label:<{max(map(len, LABELS))}}  {bar(k, P.total)}  {k} of {P.total}  ({pct(k, P.total)})"
               for label, k in zip(LABELS, counts)]
        md += ["```", "", detail, "", final, ""]
        for line in extra:
            md += [line, ""]
        md += ["| Result (Lean name) | Status | Note |", "|---|---|---|"]
        md += [f"| `{n}` | {P.status[n][0]} | {P.status[n][1].replace('|', chr(92) + '|')} |" for n in P.names] + [""]
        h += [f"<h2>Paper {html.escape(P.id)}</h2>"] + [hbar(label, k, P.total) for label, k in zip(LABELS, counts)]
        h += [f"<p><small>{html.escape(detail)}</small></p>", f"<p>{html.escape(final)}</p>"]
        h += [f"<p>{html.escape(line)}</p>" for line in extra] + ["<table><tr><th>Result</th><th>Status</th><th>Note</th></tr>"]
        h += [f'<tr><td><code>{html.escape(n)}</code></td><td class="{"ok" if P.status[n][0] in ("PROVED", "DEFINED") else ""}">'
              f'{P.status[n][0]}</td><td><small>{html.escape(P.status[n][1])}</small></td></tr>' for n in P.names] + ["</table>"]
    md += ["## What is left", "", "The part of the finishing list that a program can check (`python3 tools/check.py --status`):", ""]
    md += [f"- {w}" for w in left] if left else [all_done]
    md += ["", "## Foundations (background theory built for the papers)", "", "```",
           f"Library theorems    {bar(lib_done, len(lib))}  {lib_done} of {len(lib)} proved  ({pct(lib_done, len(lib))})",
           f"Intermediate steps  {bar(steps_done, len(steps))}  {steps_done} of {len(steps)} proved  ({pct(steps_done, len(steps))})",
           "```", "",
           "These totals grow as the work goes on: each time a hard step is split, its parts are added here. "
           "A falling percentage with a rising count is normal while foundations are being laid out.", ""]
    h += ["<h2>What is left</h2>", "<p><small>The part of the finishing list that a program can check.</small></p>"]
    h += ["<ul>"] + [f"<li>{html.escape(w)}</li>" for w in left] + ["</ul>"] if left else [f"<p>{html.escape(all_done)}</p>"]
    h += ["<h2>Foundations</h2>", hbar("Library theorems proved", lib_done, len(lib)),
          hbar("Intermediate steps proved", steps_done, len(steps)),
          "<p><small>These totals grow as hard steps are split into parts.</small></p>"]
    open_issues = sorted(p for p in (ROOT / "issues" / "open").glob("*.md")) if (ROOT / "issues").exists() else []
    closed_issues = len(list((ROOT / "issues" / "closed").glob("*.md"))) if (ROOT / "issues").exists() else 0
    title = lambda p: (p.read_text(errors="replace").splitlines() or [""])[0].lstrip("# ").strip() or p.name
    md += ["## Problems the agents have reported", "",
           f"{len(open_issues)} open, {closed_issues} resolved. The lead agent works through the open ones on its own; "
           "they are listed so you can see what is in the way.", ""]
    md += [f"- {title(p)} (`issues/open/{p.name}`)" for p in open_issues] + [""]
    for f in sorted((ROOT / "sources").glob("*/BLUEPRINT.md")):
        md += [f"The plan of what must be built, layer by layer: `{f.relative_to(ROOT)}`.", ""]
    h += ["<h2>Problems the agents have reported</h2>",
          f"<p>{len(open_issues)} open, {closed_issues} resolved. The lead agent works through the open ones on its own.</p><ul>"]
    h += [f"<li>{html.escape(title(p))}</li>" for p in open_issues] + ["</ul>"]
    (ROOT / "PROGRESS.md").write_text("\n".join(md))
    (ROOT / "progress.html").write_text("\n".join(h))
    print("\n".join(md[:24]))

if __name__ == "__main__":
    main()
