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
import html, json, pathlib, re, sys, time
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
     '#age{display:block;margin:6px 0}#age.old{color:#b83232;font-weight:600;font-size:16px}',
     'body{font:16px/1.5 system-ui,sans-serif;max-width:860px;margin:28px auto;padding:0 16px;color:#111;background:#fafaf8}',
     '@media (prefers-color-scheme:dark){body{background:#111;color:#eee}.t{background:#333!important}td,th{border-color:#333!important}}',
     '.row{display:grid;grid-template-columns:minmax(0,1fr);gap:4px;margin:12px 0}.t{height:16px;background:#e3e2dd;border-radius:5px;overflow:hidden}',
     '.t i{display:block;height:100%;background:#2a78d6}b{font-weight:600;font-size:14px}h2{margin-top:34px}',
     'table{border-collapse:collapse;width:100%;font-size:14px}td,th{text-align:left;padding:5px 8px;border-bottom:1px solid #ddd;vertical-align:top}',
     'code{font-size:13px;overflow-wrap:anywhere}.ok{color:#0b7a0b;font-weight:600}.warn{color:#b83232;font-weight:600}small{color:#777}',
     'pre{overflow:auto;font-size:13px}</style><h1>Progress</h1>']

STALE_HOURS = 2
def age_line(now):
    """The line under the title: when the page was written, and, worked out in the browser each time the page
    reloads, how long ago that was. A page that has not been rewritten for two hours belongs to a session that
    has stopped: the page says so, and what to do."""
    return (f'<small id="age" data-at="{int(time.time())}">Updated {now}. This page reloads itself every minute.</small>'
            '<script>(function(){var e=document.getElementById("age"),m=Math.floor(Date.now()/60000-e.dataset.at/60);'
            'var ago=m<1?"less than a minute ago":m<60?m+" minute"+(m==1?"":"s")+" ago":Math.floor(m/60)+" hour"+(m<120?"":"s")+" ago";'
            f'if(m>={60 * STALE_HOURS}){{e.className="old";e.textContent="Last updated "+ago+". Nothing is being worked on now: '
            'the session has stopped (a usage limit, a sleeping computer or a closed window). Nothing is lost. To go on, '
            'open your agent in this folder and say \\"continue\\"."}'
            'else{e.textContent=e.textContent.replace("This page","That was "+ago+". This page")}})()</script>')

def passed(stop):
    """Whether the time in a `Stop at:` line, written `2026-12-05 18:00`, is in the past; None if it is no time."""
    m = re.search(r"(\d{4})-(\d\d)-(\d\d)[ T](\d\d?):(\d\d)", stop)
    try:
        return m and time.mktime(tuple(map(int, m.groups())) + (0, 0, 0, -1)) < time.time()
    except (ValueError, OverflowError):
        return None

def noted(text, word):
    """The line `Pace: …`, `Now: …`, `Forecast: …` or `Stop at: …` that the lead keeps at the top of the handoff in NOTES.md.
    It is looked for in the section headed "Handoff", if there is one: the same words further down, in the
    record of an earlier day, are not the present pace or stopping time."""
    m = re.search(r"(?mis)^(#+)[ \t]*[^\n]*\bHandoff\b[^\n]*\n(.*?)(?=^#{1,6}[ \t]|\Z)", text)
    if m:
        level = len(m.group(1))
        text = re.search(r"(?mis)^#{%d}[ \t]*[^\n]*\bHandoff\b[^\n]*\n(.*?)(?=^#{1,%d}[ \t]|\Z)" % (level, level), text).group(1)
    m = re.search(r"(?mi)^[ \t>*-]*\**" + word + r"\**[ \t]*:[ \t]*\**[ \t]*(\S.*)$", text)
    return m.group(1).strip() if m else None

def corrections(text):
    """How many corrections to the paper NOTES.md lists under its heading "Corrections": the sub-headings there,
    or else the list items."""
    m = re.search(r"(?mis)^(#+)[ \t]*Corrections\b[^\n]*\n(.*?)(?=^#{1,6}[ \t]|\Z)", text)
    if not m:
        return 0
    level = len(m.group(1))
    body = re.search(r"(?mis)^#{%d}[ \t]*Corrections\b[^\n]*\n(.*?)(?=^#{1,%d}[ \t]|\Z)" % (level, level), text).group(1)
    return len(re.findall(r"(?m)^#{%d,}[ \t]" % (level + 1), body)) or len(re.findall(r"(?m)^[-*][ \t]|^\d+[.)][ \t]", body))

GAP = 90 * 60       # two runs of this script further apart than this are not one stretch of work
def activity(done, total):
    """Record this run in .check/activity.log (time, results proved, results in all) and return the working time
    of the last days: [(day, hours worked, results proved that day)], newest first. Working time is the time
    between runs of this script that are at most ninety minutes apart; the agents run it at the start of a
    session and after every item, so that is the time a session was at work. It is a measure of time, not of
    the plan's allowance: that is on the provider's usage page, and the two are to be read side by side."""
    log = ROOT / ".check" / "activity.log"
    log.parent.mkdir(exist_ok=True)
    with log.open("a") as f:
        f.write(f"{int(time.time())} {done} {total}\n")
    rows = []
    for line in log.read_text().splitlines():
        try:
            t, d, n = map(int, line.split())
            rows.append((t, d, n))
        except ValueError:
            pass
    days, before = {}, {}                           # per day: [hours, the count at its last run]; the count before it
    for (t0, d0, _), (t1, d1, _) in zip(rows, rows[1:]):
        day = time.strftime("%Y-%m-%d", time.localtime(t1))
        if day not in days:
            days[day], before[day] = [0.0, d1], d0
        days[day][0] += (t1 - t0 if t1 - t0 <= GAP else 0) / 3600
        days[day][1] = d1
    # (Proved that day: the count at the day's end less the count before it, so that a result which stopped
    # counting for an hour, while a statement was being corrected, is not counted twice.)
    return [(day, days[day][0], max(days[day][1] - before[day], 0)) for day in sorted(days, reverse=True)[:14]
            if days[day][0] >= 0.05 or days[day][1] > before[day]]

def main():
    now = time.strftime("%Y-%m-%d %H:%M %Z")
    kept = ROOT / ".check" / "progress.last.json"
    try:
        S = check.survey(decls=True)
    except SystemExit as e:
        # The page as it last was stays readable under the notice: a build that is broken for a minute, in the
        # middle of an edit, must not blank the mathematician's page.
        err = str(e)[-1500:].replace(str(ROOT), ".").replace(str(pathlib.Path.home()), "~")   # nothing about this machine
        why = ("The figures cannot be computed right now: the project does not build, or cannot be inspected "
               "(an agent is probably in the middle of an edit). This page is rewritten as soon as it works again.")
        try:
            last = json.loads(kept.read_text())
        except (OSError, ValueError):
            last = {"md": [], "html": [], "at": None}
        was = f" What follows is the page as it stood at {last['at']}." if last.get("at") else ""
        (ROOT / "PROGRESS.md").write_text("\n".join(["# Progress", "", f"Updated {now}.", "", f"**{why}{was}**", "", "```", err,
                                                     "```", ""] + last.get("md", [])))
        (ROOT / "progress.html").write_text("\n".join(PAGE_HEAD + [age_line(now), f'<p class="warn">{why}{was}</p>',
                                                                   f"<pre>{html.escape(err)}</pre>"] + last.get("html", [])))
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
    state = check.page_state(S, write=True)         # (first: the list below then finds the page as it now is)
    left = check.unfinished(S)
    all_done = ("Nothing that a program can check is left. Before the work is called finished, run "
                "`python3 tools/check.py --status`: it goes through the same list after replaying every compiled "
                "file once more.")
    trouble = f"{len(bad)} problem(s) found: {check.tally(bad)}. Nothing counts as proved until they are removed."

    md, h = [], []                 # the page below its first lines (kept, for when the figures cannot be computed)
    def say(line, cls=""):
        md.extend([line, ""])
        h.append(f'<p class="{cls}">{html.escape(line)}</p>' if cls else f"<p>{html.escape(line)}</p>")
    note, changed = check.template_line()
    if changed:
        say(note, "warn")
    if state == "current":
        shown = "; ".join(f"paper {P.id}: {len(check.main_names(P.dir) or [])} of its {len(P.names)} statements" for P in papers)
        say("MAIN-STATEMENTS.md, in this folder, has your main definitions and theorems as the Lean states them, translated "
            "back into plain mathematics, each with your own sentence. Comparing the two is the one check that is yours, "
            f"and the earlier a difference is found the less is spent on it. It is up to date ({shown}).")
    elif state == "waiting":
        say("MAIN-STATEMENTS.md, in this folder, is waiting for a new translation: a main statement, or a definition "
            "under one, has changed since the last one was made, or none has been made yet. The page says so itself; the "
            "agent is to have the statements translated again (see \"What is left\").", "warn")
    notes = {P.id: (P.dir / "NOTES.md").read_text(errors="replace") if (P.dir / "NOTES.md").is_file() else "" for P in papers}
    limits = ("To change the pace, the scope or how long a session runs, say so to the agent "
              "(\"go slower\", \"work for three hours\", \"stop when the statements are frozen\").")
    said = False
    for P in papers:
        doing, pace, forecast, stop = (noted(notes[P.id], w) for w in ("Now", "Pace", "Forecast", "Stop at"))
        if doing or pace or forecast or stop:
            said = True
            say(f"Paper {P.id}. " + (f"Now, as the agent last wrote it: {doing.rstrip(chr(46))}. " if doing else "")
                + (f"Pace: {pace.rstrip(chr(46))}. " if pace else "") + (f"Forecast: {forecast.rstrip(chr(46))}. " if forecast else "")
                + (f"Asked to stop at: {stop.rstrip(chr(46))}{' (that time has passed)' if passed(stop) else ''}. " if stop else "")
                + limits)
    if not said:
        say(limits)
    mine = [P for P in papers if P.id != "example"]
    if not mine:
        say("What follows is the template's own example of two lemmas, shown until the results of your paper are "
            "listed. It is not your paper.")
    worked = activity(sum(P.counts[0] for P in mine), sum(P.total for P in mine))
    if worked:
        md += ["Working time, from this page's own record (set it beside the usage page of your plan; a stretch of more "
               "than ninety minutes in which no result was finished is not counted, so the true time can be longer):", ""]
        md += [f"- {day}: about {hours:.1f} hours at work, {proved} result(s) proved" for day, hours, proved in worked] + [""]
        h += ["<p>Working time, from this page's own record (set it beside the usage page of your plan; a stretch of more "
              "than ninety minutes in which no result was finished is not counted, so the true time can be longer):</p><ul>"]
        h += [f"<li>{day}: about {hours:.1f} hours at work, {proved} result(s) proved</li>" for day, hours, proved in worked] + ["</ul>"]
    def hbar(label, done, total):
        w = 100 * done / total if total else 0
        return (f'<div class="row"><span>{html.escape(label)}</span><div class="t"><i style="width:{w:.1f}%"></i></div>'
                f'<b>{done} of {total} ({pct(done, total)})</b></div>')
    md += [SOURCES, ""]
    h += [f"<p><small>{html.escape(SOURCES)}</small></p>"]
    if bad:
        md += [f"**{trouble}**", ""] + [f"- `{c}`" for c in bad] + [""]
        h += [f'<p class="warn">{trouble}</p><ul>'] + [f"<li><code>{html.escape(c)}</code></li>" for c in bad] + ["</ul>"]
    for P in papers:
        words = [P.status[n][0] for n in P.names]
        counts = P.counts
        label = {}                              # the paper's own name for the result each claim states
        for r in P.rows:
            for n in r["names"]:
                label.setdefault(n, r["label"])
        extra = []                              # what the bars leave out, in words
        if P.scoped:
            extra.append(f"PARTIAL SCOPE: {len(P.scoped)} result(s) of the paper are left out at your request and are not "
                         f"being proved (sources/{P.id}/SCOPE.md): " + ", ".join(P.scoped[:12]) + (" …" if len(P.scoped) > 12 else "")
                         + ". The bars count the other " + str(P.total) + ".")
        found = corrections(notes[P.id])
        if found:
            extra.append(f"{found} possible correction(s) to the paper found so far: sources/{P.id}/NOTES.md, under "
                         "\"Corrections\". They are leads found by agents, to be checked, not verdicts.")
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
        on_file = lambda stem: sum(1 for f in P.dir.glob(stem + "*.md")
                                   if re.fullmatch(stem + r"(-\d+)?\.md", f.name) and check.written(f))
        referees = sum(1 for f in (P.dir / "second-opinion").rglob("*")         # (a brief is kept beside each report)
                       if check.written(f) and not f.name.endswith("-brief.md"))
        final = ("Review reports on file since the last result was proved: "
                 f"final review {on_file('FINAL-REVIEW')}, coverage pass {on_file('COVERAGE')}, skeptical referees {referees}, "
                 f"confirmation round {on_file('CONFIRMATION')}. A report on file says that a review was made, not that "
                 "what it found is settled; the reviews are over when the last confirmation round lists nothing about a "
                 "statement and nothing is left below." if check.written(P.dir / "FINAL-REVIEW.md") else
                 "Final review of the statements: not yet done (it happens after every result is proved).")
        md += [f"## Paper {P.id}", "", "```"]
        md += [f"{label:<{max(map(len, LABELS))}}  {bar(k, P.total)}  {k} of {P.total}  ({pct(k, P.total)})"
               for label, k in zip(LABELS, counts)]
        md += ["```", "", detail, "", final, ""]
        for line in extra:
            md += [line, ""]
        md += ["| Result | Lean name | Status | Note |", "|---|---|---|---|"]
        md += [f"| {label.get(n, '').replace('|', chr(92) + '|')} | `{n}` | {P.status[n][0]} | {P.status[n][1].replace('|', chr(92) + '|')} |"
               for n in P.names] + [""]
        h += [f"<h2>Paper {html.escape(P.id)}</h2>"] + [hbar(label, k, P.total) for label, k in zip(LABELS, counts)]
        h += [f"<p><small>{html.escape(detail)}</small></p>", f"<p>{html.escape(final)}</p>"]
        h += [f"<p>{html.escape(line)}</p>" for line in extra] + ["<table><tr><th>Result</th><th>Lean name</th><th>Status</th><th>Note</th></tr>"]
        h += [f'<tr><td>{html.escape(label.get(n, ""))}</td><td><code>{html.escape(n)}</code></td><td class="{"ok" if P.status[n][0] in ("PROVED", "DEFINED") else ""}">'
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
    kept.write_text(json.dumps({"md": md, "html": h, "at": now}))
    (ROOT / "PROGRESS.md").write_text("\n".join(["# Progress", "", f"Updated {now}.", ""] + md))
    (ROOT / "progress.html").write_text("\n".join(PAGE_HEAD + [age_line(now)] + h))
    print("\n".join(md[:24]))

if __name__ == "__main__":
    main()
