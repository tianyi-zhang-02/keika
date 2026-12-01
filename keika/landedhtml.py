"""`keika landed --format html`: the landed result as one offline page, the figures first.

The page renders the JSON-ready result of `landed.compute` and reads nothing else, so it shows exactly what
`--format json` carries: the headline figures, when the changes landed, who brought them, what each finding kind
foretold, the changes one by one, and the whole result as text at the end. The page opens with one sentence that
carries the headline numbers, each section opens with one too, and under each figure a line in the mono face
names the command, the branch, the range and the window the figure comes from. No fonts, no network requests, no
external file; the one script positions the tooltips and remembers the theme, and every figure keeps its numbers in
text beside it, so the page reads the same without it."""

import html
import json
import math
from datetime import date, timedelta
from typing import Sequence

from . import landed

WEEKS_FROM = 92  # a range longer than this many days is drawn per week
TICKS = 4  # at most this many steps on a value axis
NAMED = 6  # findings, companions, definitions or titles named per item before "n more"
LABELS = 6  # about this many dates along a column chart

_LIGHT = (
    "color-scheme:light;--bg:#f8f8f6;--paper:#fff;--ink:#23242a;--body:#555763;--muted:#6f7180;--line:#dddde4;--grid:#ecebf1;"
    "--accent:#5a46c2;--soft:#f1eef8;--bar:#6652cb;--bar-soft:#b1a4e8;--bar-hover:#4a3aa7;--block:#96313c;--warn:#805419"
)
_DARK = (
    "color-scheme:dark;--bg:#15151a;--paper:#1e1e25;--ink:#ededf2;--body:#bdbdc9;--muted:#9293a3;--line:#3c3b49;--grid:#2a2935;"
    "--accent:#bdadff;--soft:#292534;--bar:#a393f3;--bar-soft:#564b8c;--bar-hover:#c2b6ff;--block:#f3a5af;--warn:#e6c28b"
)
STYLE = (
    ":root{" + _LIGHT + "}"
    '@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])){' + _DARK + "}}"
    ':root[data-theme="dark"]{' + _DARK + "}"
    "*{box-sizing:border-box}"
    'body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}'
    "a{color:var(--accent)}:focus-visible{outline:2px solid var(--accent);outline-offset:2px}"
    ".wrap{width:min(1120px,calc(100% - 32px));margin:auto}"
    "header{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px 20px;padding:18px 0;border-bottom:1px solid var(--line)}"
    ".brand{font-size:22px;font-weight:650;letter-spacing:-.5px}.brand span{color:var(--accent)}"
    "nav{display:flex;flex-wrap:wrap;align-items:center;gap:14px;font-size:14px}"
    ".btn{font:inherit;font-size:13px;padding:4px 10px;border:1px solid var(--line);border-radius:6px;background:var(--paper);color:var(--body);cursor:pointer}"
    "h1,h2,h3,p{margin:0}h1{font-size:clamp(28px,4vw,40px);font-weight:600;letter-spacing:-.02em;line-height:1.15;margin:30px 0 8px;max-width:32ch;text-wrap:balance}"
    "h2{font-size:22px;font-weight:600;letter-spacing:-.01em;line-height:1.3;max-width:44ch;text-wrap:balance}h3{font-size:15px;font-weight:550}"
    ".n{color:var(--accent);font-variant-numeric:tabular-nums}h2+.muted{margin-top:6px}"
    ".src{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:11px;letter-spacing:.06em;color:var(--muted);margin-top:12px;overflow-wrap:anywhere}"
    ".muted{color:var(--body);font-size:14px}.cap{color:var(--body);font-size:14px;margin-top:10px;max-width:80ch}"
    "section{margin:36px 0}"
    ".tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px 0;margin:12px 0}.tiles:first-of-type{margin-top:26px}"
    ".tile{border-left:1px solid var(--line);padding:4px 16px 4px 14px}"
    ".tile .label{color:var(--body);font-size:13px}.tile .value{font-size:30px;font-weight:600;line-height:1.2;margin:2px 0}.tile .note{color:var(--body);font-size:12.5px}"
    ".card{border-top:1px solid var(--line);padding:16px 0 0;margin-top:16px}"
    ".plot{position:relative;height:150px;margin:16px 0 28px 48px;border-bottom:1px solid var(--line)}.ylines{position:absolute;inset:0}"
    ".yl{position:absolute;left:0;right:0;border-top:1px solid var(--grid)}.yl.zero{border-top:0}"
    ".yl span{position:absolute;right:100%;margin-right:8px;top:-9px;font-size:11px;color:var(--muted);font-variant-numeric:tabular-nums;white-space:nowrap}"
    ".slots{position:absolute;inset:0;display:flex;align-items:flex-end}"
    ".slot{position:relative;flex:1;height:100%;display:flex;align-items:flex-end;justify-content:center;padding:0 1px;min-width:0}"
    ".colbar{display:block;width:100%;max-width:24px;background:var(--bar);border-radius:4px 4px 0 0}"
    ".slot:hover .colbar,.slot:focus .colbar{background:var(--bar-hover)}.slot:focus{outline:none}.slot:focus-visible{outline:2px solid var(--accent);outline-offset:-2px;border-radius:4px}"
    ".lab{position:absolute;left:50%;transform:translateX(-50%);font-size:11px;font-weight:600;color:var(--ink);font-variant-numeric:tabular-nums;white-space:nowrap}"
    ".xl{position:absolute;top:100%;margin-top:6px;left:50%;transform:translateX(-50%);font-size:11px;color:var(--muted);white-space:nowrap}"
    "code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.88em;overflow-wrap:anywhere}"
    "table{border-collapse:collapse;width:100%;font-size:14px}"
    "th{text-align:left;font-weight:600;color:var(--body);font-size:12.5px;padding:8px 10px;border-bottom:1px solid var(--line);white-space:nowrap}"
    "td{padding:9px 10px;border-bottom:1px solid var(--grid);vertical-align:top}tr:last-child td{border-bottom:0}"
    "td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}.scroll{overflow-x:auto}"
    ".meas{display:inline-block;width:88px;vertical-align:middle;margin-right:8px}.meas.small{width:100%;max-width:120px;display:block;margin:0 0 4px}table.changes{min-width:880px}"
    ".hbar{display:block;height:8px;border-radius:0 4px 4px 0;background:var(--bar);min-width:2px}"
    ".track{display:inline-block;width:72px;height:8px;background:var(--bar-soft);border-radius:4px;vertical-align:middle;margin-right:8px;overflow:hidden}.track span{display:block;height:100%;background:var(--bar)}"
    ".chip{display:inline-block;padding:0 7px;border:1px solid var(--line);border-radius:999px;font-size:12px;color:var(--body);white-space:nowrap;margin:1px 4px 1px 0}"
    ".sev{font-size:11.5px;letter-spacing:.03em;text-transform:uppercase;font-weight:650}.sev.block{color:var(--block)}.sev.warn{color:var(--warn)}.sev.info{color:var(--body)}"
    ".pairs{display:grid;gap:14px;margin-top:12px}.pair .name{font-size:14px;margin-bottom:4px}"
    ".row{display:grid;grid-template-columns:6em minmax(60px,1fr) auto;gap:10px;align-items:center;font-size:13px;margin:3px 0}.row .who{color:var(--body)}"
    ".bar{display:flex;gap:2px;height:14px}.seg{display:block;height:100%}.seg.fixed{background:var(--bar)}.seg.rest{background:var(--bar-soft)}.seg.end{border-radius:0 4px 4px 0}"
    ".bar:hover,.meas:hover .hbar,.track:hover{opacity:.8}"
    ".legend{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:13px;color:var(--body);margin-top:12px}"
    ".legend i{display:inline-block;width:12px;height:12px;border-radius:3px;vertical-align:-2px;margin-right:6px}.legend .f{background:var(--bar)}.legend .r{background:var(--bar-soft)}"
    ".meter{height:8px;border-radius:4px;background:var(--bar-soft);overflow:hidden;max-width:420px;margin:12px 0 6px}.meter span{display:block;height:100%;background:var(--bar)}"
    "details{margin-top:10px}summary{cursor:pointer;color:var(--accent);font-size:14px}.more{margin-top:12px}"
    "ul{padding-left:20px;margin:8px 0}li{margin:6px 0;font-size:14px}"
    "pre{white-space:pre-wrap;overflow-wrap:anywhere;background:var(--soft);border-radius:6px;padding:14px;font-size:12.5px;line-height:1.55}"
    ".tip{position:absolute;z-index:2;background:var(--ink);color:var(--bg);padding:6px 9px;border-radius:6px;font-size:12.5px;line-height:1.4;white-space:pre-line;pointer-events:none;max-width:320px}"
    "footer{padding:16px 0 36px;color:var(--body);font-size:13px;border-top:1px solid var(--line);margin-top:24px}"
    ".empty{color:var(--body)}.when{white-space:nowrap;color:var(--body);font-variant-numeric:tabular-nums}"
    ".after.fix{color:var(--warn)}.after.rev{color:var(--block)}.title{font-weight:500}.sub{color:var(--body);font-size:12.5px;margin-top:2px}"
    "@media (max-width:640px){.row{grid-template-columns:5em 1fr auto}.meas{width:56px}}"
)

SCRIPT = (
    "(function(){var k='keika-theme',r=document.documentElement,b=document.getElementById('theme');"
    "function get(){try{return localStorage.getItem(k)}catch(e){return null}}"
    "function set(v){try{localStorage.setItem(k,v)}catch(e){}}"
    "var saved=get();if(saved==='dark'||saved==='light')r.setAttribute('data-theme',saved);"
    "b.addEventListener('click',function(){var t=r.getAttribute('data-theme');"
    "var dark=t==='dark'||(!t&&matchMedia('(prefers-color-scheme: dark)').matches);var v=dark?'light':'dark';r.setAttribute('data-theme',v);set(v)});"
    "var tip=document.createElement('div');tip.className='tip';tip.hidden=true;document.body.appendChild(tip);"
    "function show(el){tip.textContent=el.getAttribute('data-tip');tip.hidden=false;var c=el.getBoundingClientRect();"
    "var x=c.left+c.width/2-tip.offsetWidth/2+window.scrollX;x=Math.max(8,Math.min(x,document.documentElement.clientWidth-tip.offsetWidth-8));"
    "tip.style.left=x+'px';tip.style.top=(c.top+window.scrollY-tip.offsetHeight-8)+'px'}"
    "function hide(){tip.hidden=true}"
    "document.querySelectorAll('[data-tip]').forEach(function(el){el.addEventListener('pointerenter',function(){show(el)});"
    "el.addEventListener('pointerleave',hide);el.addEventListener('focus',function(){show(el)});el.addEventListener('blur',hide)});"
    "})();"
)


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


def _tip(lines: Sequence[str]) -> str:
    """The attribute value of a tooltip, one line per entry."""
    return _e("\n".join(lines)).replace("\n", "&#10;")


def _tick(top: int) -> int:
    """The step between value-axis ticks: 1, 2 or 5 times a power of ten, at most TICKS steps up to `top`."""
    if top <= TICKS:
        return 1
    scale = 10 ** max(0, len(str(top)) - 2)
    for step in (1, 2, 5, 10, 20, 50):
        if math.ceil(top / (step * scale)) <= TICKS:
            return step * scale
    return 100 * scale


def _figure(value: int, kilo: bool) -> str:
    """An axis tick or a direct label: in full under ten thousand, compact when the axis reaches it."""
    if not kilo:
        return landed._n(value)
    return f"{value / 1000:.1f}K".replace(".0K", "K") if value else "0"


def _pct(part: int, whole: int) -> float:
    return 100 * part / whole if whole else 0.0


def _bar(part: int, whole: int, tip: str, small: bool = False) -> str:
    """A horizontal bar for a magnitude against the largest of its column."""
    return (
        f'<span class="meas{" small" if small else ""}" data-tip="{_e(tip)}" tabindex="0" role="img" aria-label="{_e(tip)}">'
        f'<span class="hbar" style="width:{_pct(part, whole):.1f}%"></span></span>'
    )


def _named(items: Sequence[str], what: str) -> str:
    shown = ", ".join(items[:NAMED])
    return shown + (f" and {len(items) - NAMED} more {what}" if len(items) > NAMED else "")


def _num(value: int) -> str:
    """A number inside a heading sentence."""
    return f'<b class="n">{landed._n(value)}</b>'


def _count(n: int, one: str, many: str | None = None) -> str:
    return f"{_num(n)} {one if n == 1 else many or one + 's'}"


def _ask(st: dict) -> str:
    """The command that gives this result, as the lines under the figures name it."""
    return f"keika landed --days {st['days']}" + (f" --branch {st['branch']}" if st["branch"] != "HEAD" else "") + (f" --window {st['window_days']}" if st["window_days"] != landed.WINDOW_DAYS else "")


def _src(*parts: str) -> str:
    """The line under a figure that names the command and the evidence: the mono face, small, the page's quietest text."""
    return '<p class="src">' + " · ".join(_e(p) for p in parts if p) + "</p>"


# --- the sections -----------------------------------------------------------------------------------------------------


def _tiles(s: dict, st: dict, r: dict, changes: Sequence[dict]) -> str:
    def tile(label: str, value: str, note: str) -> str:
        return f'<div class="tile"><div class="label">{_e(label)}</div><div class="value">{_e(value)}</div><div class="note">{note}</div></div>'

    who = landed._plural(s["bots"], "bot") if s["bots"] else "no bot"
    if s["known"]:
        rest = f"; {landed._plural(s['changes'] - s['known'], 'is', 'are')} too recent" if s["changes"] > s["known"] else ""
        after = f"{landed._plural(s['fixed_after'], 'was', 'were')} followed by a fix within {st['window_days']} days, {s['reverted']} reverted{rest}"
    else:
        after = f"the {st['window_days']}-day window after the oldest is still open"
    outside = _e(landed._n(s["outside_lines"])) if any(c["outside"]["available"] for c in changes) else "unknown"
    return '<div class="tiles">' + "".join((
        tile("Changes", landed._n(s["changes"]), _e(f"{landed._plural(s['pulls'], 'pull request')}, {landed._plural(s['changes'] - s['pulls'], 'other commit')} · {r['first']} to {r['last']}")),
        tile("Lines of code", landed._n(s["code_lines"]), _e(f"in {landed._plural(s['code_files'], 'code file')}; {landed._n(s['other_lines'])} lines in other files")),
        tile("People", landed._n(s["people"]), _e(f"brought them, and {who}")),
        tile("Outcome known", landed._n(s["known"]), _e(after)),
    )) + '</div><div class="tiles">' + "".join((
        tile("Asked for attention", landed._n(s["with_findings"]), _e(f"carried a block or warn finding as they landed: {s['findings']['block']} block, {s['findings']['warn']} warn")),
        tile("No test touched", landed._n(s["no_tests"]), "changed code and touched no test file"),
        tile("Outside own areas", outside, "lines changed in code their author had not maintained before"),
    )) + "</div>"


def _buckets(r: dict) -> tuple[list[date], int]:
    """The days (or weeks, over a long range) the changes are counted by, from the first change to the last."""
    first, last = date.fromisoformat(r["first"]), date.fromisoformat(r["last"])
    span = (last - first).days + 1
    size = 1 if span <= WEEKS_FROM else 7
    return [first + timedelta(days=i) for i in range(0, span, size)], size


def _columns(starts: Sequence[date], values: Sequence[int], tips: Sequence[Sequence[str]]) -> str:
    """One column per bucket on a shared baseline, the tallest labelled, every column a hover and keyboard target.

    Plain elements rather than an SVG, so the text stays the page's size however wide the card is."""
    n = len(values)
    peak = max(values)
    step = _tick(peak) if peak else 1
    axis = max(step, math.ceil(peak / step) * step)
    kilo = axis >= 10000
    ticks = "".join(f'<div class="yl{" zero" if k == 0 else ""}" style="bottom:{100 * k / axis:.1f}%"><span>{_figure(k, kilo)}</span></div>' for k in range(0, axis + 1, step))
    every = max(1, math.ceil(n / LABELS))
    last = ((n - 1) // every) * every  # the last regularly dated column; the final one is dated too when it is clear of it
    labelled = values.index(peak) if peak else -1
    slots = []
    for i, v in enumerate(values):
        height = 100 * v / axis
        parts = f'<i class="colbar" style="height:{height:.1f}%"></i>' if v else ""
        if i == labelled:
            parts += f'<b class="lab" style="bottom:calc({height:.1f}% + 4px)">{_figure(v, kilo)}</b>'
        if i % every == 0 or (i == n - 1 and n - 1 - last >= every / 2):
            parts += f'<small class="xl">{starts[i].strftime("%m-%d")}</small>'
        slots.append(f'<div class="slot" tabindex="0" role="img" aria-label="{_e(tips[i][0] + ": " + tips[i][1])}" data-tip="{_tip(tips[i])}">{parts}</div>')
    return f'<div class="plot"><div class="ylines">{ticks}</div><div class="slots">{"".join(slots)}</div></div>'


def _when(result: dict) -> str:
    r, st, changes = result["range"], result["settings"], result["changes"]
    starts, size = _buckets(r)
    counts, lines, titles = [0] * len(starts), [0] * len(starts), [[] for _ in starts]
    first = starts[0]
    for c in reversed(changes):  # oldest first, so a day's titles read in landing order
        i = (date.fromisoformat(c["when"]) - first).days // size
        counts[i] += 1
        lines[i] += c["files"]["lines"]
        titles[i].append((f"#{c['pull']} " if c["pull"] is not None else "") + landed._clip(c["title"], 56))
    unit = "day" if size == 1 else "week"

    def label(i: int) -> str:
        return starts[i].isoformat() if size == 1 else f"week of {starts[i].isoformat()}"

    count_tips = [[label(i), landed._plural(counts[i], "change"), *titles[i][:NAMED], *([f"… and {len(titles[i]) - NAMED} more"] if len(titles[i]) > NAMED else [])] for i in range(len(starts))]
    line_tips = [[label(i), f"{landed._n(lines[i])} lines of code in {landed._plural(counts[i], 'change')}"] for i in range(len(starts))]
    busiest, largest = counts.index(max(counts)), lines.index(max(lines))
    sentence = f"{_count(counts[busiest], 'change')} landed on {_e(label(busiest))}, the busiest {unit}" + (
        f", with {_num(lines[busiest])} lines of code." if busiest == largest else f"; {_num(lines[largest])} lines of code on {_e(label(largest))}."
    )
    rows = "".join(f'<tr><td class="when">{_e(label(i))}</td><td class="num">{counts[i]}</td><td class="num">{landed._n(lines[i])}</td></tr>' for i in range(len(starts)) if counts[i])
    return (
        f'<section id="when"><h2>{sentence}</h2><p class="muted">Per {unit}, from the first change to the last; a column is a hover or keyboard target.</p>'
        f'<div class="card"><h3>Changes per {unit}</h3>{_columns(starts, counts, count_tips)}'
        f'<p class="cap">Most on {_e(label(busiest))}: {landed._plural(counts[busiest], "change")}.</p></div>'
        f'<div class="card"><h3>Lines of code per {unit}</h3>{_columns(starts, lines, line_tips)}'
        f'<p class="cap">Most on {_e(label(largest))}: {landed._n(lines[largest])} lines in {landed._plural(counts[largest], "change")}.</p>'
        + _src(_ask(st), f"first-parent line of {st['branch']}", f"{r['first']} to {r['last']}", f"per {unit}") + "</div>"
        f'<details><summary>As a table</summary><div class="scroll"><table><thead><tr><th>{unit.capitalize()}</th><th class="num">Changes</th><th class="num">Lines of code</th></tr></thead><tbody>{rows}</tbody></table></div></details>'
        "</section>"
    )


def _people(people: Sequence[dict], st: dict) -> str:
    most_changes = max(p["changes"] for p in people)
    most_lines = max(p["lines"] for p in people)
    rows = []
    for p in people:
        name = _e(p["name"]) + (' <span class="sub">(bot)</span>' if p["bot"] else "")
        areas = " ".join(f'<span class="chip"><code>{_e(a["name"])}</code> {landed._n(a["lines"])}</span>' for a in p["areas"]) or "-"
        findings = str(p["with_findings"]) + (f'<div class="sub">{p["findings"]["block"]} block, {p["findings"]["warn"]} warn</div>' if p["with_findings"] else "")
        if p["outside"]["available"]:
            o = p["outside"]
            share = _pct(o["lines"], p["lines"])
            tip = f"{landed._n(o['lines'])} of {landed._n(p['lines'])} lines, in {landed._plural(o['files'], 'file')}"
            outside = (
                f'<span class="track" data-tip="{_e(tip)}" tabindex="0" role="img" aria-label="{share:.0f} percent">'
                f'<span style="width:{share:.1f}%"></span></span>{landed._n(o["lines"])} <span class="sub">({share:.0f}%)</span>'
            )
        else:
            outside = '<span class="sub">unknown</span>'
        changes_tip = f"{landed._plural(p['changes'], 'change')}, {landed._plural(p['pulls'], 'pull request')}"
        lines_tip = f"{landed._n(p['lines'])} lines in {landed._plural(p['files'], 'code file')}"
        rows.append(
            f"<tr><td>{name}</td>"
            f'<td class="num">{_bar(p["changes"], most_changes, changes_tip)}{p["changes"]}</td>'
            f'<td class="num">{_bar(p["lines"], most_lines, lines_tip)}{landed._n(p["lines"])}</td>'
            f'<td>{areas}</td><td class="num">{findings}</td><td class="num">{p["no_tests"]}</td><td class="num">{outside}</td></tr>'
        )
    humans = sum(1 for p in people if not p["bot"])
    who = _count(humans, "person", "people") + (f" and {_count(len(people) - humans, 'bot')}" if len(people) > humans else "")
    top = people[0]
    sentence = f"{who} brought all of them: {_e(top['name'])}." if len(people) == 1 else f"{who} brought them, {_e(top['name'])} the most with {_count(top['changes'], 'change')}."
    return (
        f'<section id="people"><h2>{sentence}</h2><p class="muted">Review demand, not a leaderboard: ordered by changes brought, bots last.</p>'
        '<div class="card"><div class="scroll"><table><thead><tr><th>Person</th><th class="num">Changes</th><th class="num">Lines of code</th><th>Mostly in</th>'
        '<th class="num">With findings</th><th class="num">No test touched</th><th class="num">Outside own areas</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>"
        '<p class="cap">Mostly in: the modules or directories where most of the person’s changed lines fell. With findings: changes that carried a block or warn finding as they landed. '
        "Outside own areas: lines changed in files the person had not held a listed share of before the change.</p>" + _src(_ask(st), "per person, ordered by changes brought", "bots last") + "</div></section>"
    )


def _pair(name: str, carrying: dict, widest: int, window: int) -> str:
    def row(who: str, n: int, fixed: int) -> str:
        segs = ""
        if fixed:
            segs += f'<span class="seg fixed{" end" if fixed == n else ""}" style="flex:{fixed}"></span>'
        if n - fixed:
            segs += f'<span class="seg rest end" style="flex:{n - fixed}"></span>'
        fig = f"{fixed} of {n} followed by a fix" if n else "no change"
        tip = f"{who}: {landed._plural(n, 'change')}, {fig}" if n else f"{who}: no change"
        return (
            f'<div class="row"><span class="who">{_e(who)}</span>'
            f'<div class="bar" style="width:{_pct(n, widest):.1f}%" data-tip="{_e(tip)}" tabindex="0" role="img" aria-label="{_e(tip)}">{segs}</div>'
            f'<span class="fig">{_e(fig)}</span></div>'
        )

    few = "" if carrying["enough"] else f' <span class="sub">(few: under {landed.MIN_CHANGES})</span>'
    return f'<div class="pair"><div class="name">{name}{few}</div>{row("carried it", carrying["changes"], carrying["fixed"])}{row("did not", carrying["others"], carrying["others_fixed"])}</div>'


def _foretold(fore: dict, st: dict) -> str:
    window = st["window_days"]
    source = _src(_ask(st), f"changes whose {window}-day window has closed", "outcome: a fix or revert commit touching the changed files")
    if not fore["known_changes"]:
        return (
            f'<section id="foretold"><h2>No outcome is known yet: the {window}-day window after the oldest change is still open.</h2>'
            f'<p class="cap">No change that touched code is old enough: its outcome is known once {window} days have passed.</p>{source}</section>'
        )
    co = fore["companions"]
    companions = ""
    if co["untouched"]:
        share = _pct(co["touched_after"], co["untouched"])
        companions = (
            f'<h3>Companions left untouched</h3><div class="meter" data-tip="{co["touched_after"]} of {co["untouched"]} touched within {window} days" tabindex="0" role="img" aria-label="{share:.0f} percent">'
            f'<span style="width:{share:.1f}%"></span></div>'
            f'<p class="cap">Of the {landed._plural(co["untouched"], "companion")} that {landed._plural(co["changes"], "change")} left untouched, {landed._plural(co["touched_after"], "was", "were")} touched within {window} days after.</p>'
        )
    else:
        companions = '<p class="cap">No companion was left untouched by those changes.</p>'
    a = fore["any_finding"]
    if not fore["kinds"]:
        return (
            f'<section id="foretold"><h2>None of the {_count(fore["known_changes"], "change")} with a known outcome carried a finding as {"it" if fore["known_changes"] == 1 else "they"} landed; {_num(a["others_fixed"])} {"was" if a["others_fixed"] == 1 else "were"} followed by a fix.</h2>'
            f'<p class="cap">Nothing to compare: no change that touched code and whose {window}-day window has closed carried a finding when it landed; '
            f'{landed._share(a["others_fixed"], a["others"])} of them were followed by a fix or revert touching their files.</p>{source}<div class="card">{companions}</div></section>'
        )
    widest = max([k["changes"] for k in fore["kinds"]] + [k["others"] for k in fore["kinds"]] + [a["changes"], a["others"], 1])
    pairs = "".join(_pair(f'<code>{_e(k["kind"])}</code> <span class="sev {_e(k["severity"])}">{_e(k["severity"])}</span>', k, widest, window) for k in fore["kinds"])
    pairs += _pair("any block or warn", a, widest, window)
    note = f'<p class="cap">Fewer than {landed.MIN_CHANGES} changes carry any one kind: the counts say little yet.</p>' if not any(k["enough"] for k in fore["kinds"]) else ""
    sentence = (
        f"{_count(a['changes'], 'change')} carried a block or warn finding as {'it' if a['changes'] == 1 else 'they'} landed; "
        f"{_num(a['fixed'])} {'was' if a['fixed'] == 1 else 'were'} followed by a fix, against {_num(a['others_fixed'])} of {_num(a['others'])} without one."
    )
    return (
        f'<section id="foretold"><h2>{sentence}</h2><p class="muted">Over the {landed._plural(fore["known_changes"], "change")} that touched code and whose {window}-day window has closed, counting a fix or revert commit touching the changed files as the outcome.</p>'
        f'<div class="card"><div class="legend"><span><i class="f"></i>followed by a fix</span><span><i class="r"></i>not followed by one</span></div><div class="pairs">{pairs}</div>{note}{source}</div>'
        f'<div class="card">{companions}</div></section>'
    )


def _evidence(c: dict) -> str:
    """What a change's row folds away: its findings, the companions it left, the definitions it touched, its people."""
    e = c["eval"]
    items = []
    for f in e["findings"]:
        items.append(f'<li><span class="sev {_e(f["severity"])}">{_e(f["severity"])}</span> <code>{_e(f["kind"])}</code>: {_e(f["title"])}</li>')
    d = e["definitions"]
    if d.get("available"):
        for path, names in list(d["files"].items())[:NAMED]:
            parts = [f"{kind} {_e(_named(names[kind], 'definitions'))}" for kind in ("changed", "added", "removed") if names[kind]]
            if parts:
                items.append(f'<li><code>{_e(path)}</code>: {"; ".join(parts)}</li>')
    for g in e["companions"][:NAMED]:
        with_ = ", ".join(f'<code>{_e(w["path"])}</code> {w["together"]} of {w["of"]}' for w in g["with"][:3])
        items.append(f'<li><code>{_e(g["path"])}</code> usually changes with {with_}; untouched</li>')
    if len(e["companions"]) > NAMED:
        items.append(f'<li class="sub">… and {len(e["companions"]) - NAMED} more companions</li>')
    if c["merge"]:
        who = ", ".join(f'{_e(p["name"])} ({landed._plural(p["commits"], "commit")})' for p in c["people"])
        items.append(f'<li>{who}; merged by {_e(c["merged_by"])}</li>')
    if c["reviewers"]:
        items.append(f'<li>Reviewed-by: {_e(", ".join(c["reviewers"]))}</li>')
    return f'<details><summary>Evidence</summary><ul>{"".join(items)}</ul></details>' if items else ""


def _findings(c: dict) -> str:
    e = c["eval"]
    if e["structure"] == "unavailable":
        return '<span class="sub">unavailable</span>'
    if e["structure"] == "skipped":
        return '<span class="sub">-</span>'
    parts = [f'<span class="sev {_e(f["severity"])}">{_e(f["severity"])}</span> <code>{_e(f["kind"])}</code>' for f in e["findings"] if f["severity"] != "info"]
    if e["companions"]:
        parts.append(f'<span class="sub">{landed._plural(len(e["companions"]), "companion")} untouched</span>')
    return "<br>".join(parts) if parts else '<span class="sub">none</span>'


def _after(c: dict) -> str:
    o = c["outcome"]
    parts = []
    if o["reverted_by"]:
        parts.append(f'<span class="after rev">reverted {_e(o["reverted_by"]["when"])}</span>')
    if o["fixed"]:
        first = o["fixes"][0]
        files = ", ".join(f"<code>{_e(p)}</code>" for p in first["files"][:2]) + (f" and {len(o['fixed_files']) - 2} more" if len(o["fixed_files"]) > 2 else "")
        parts.append(f'<span class="after fix">fixed {_e(first["when"])}</span>: {files}')
    if o["companions_touched"]:
        parts.append(f'{landed._plural(len(o["companions_touched"]), "companion")} touched after')
    if not parts:
        return '<span class="sub">nothing in the window</span>' if o["known"] else '<span class="sub">too recent</span>'
    return "<br>".join(parts) + ("" if o["known"] else ' <span class="sub">(window open)</span>')


def _row(c: dict, most_lines: int) -> str:
    label = (f"#{c['pull']} " if c["pull"] is not None else f"<code>{_e(c['sha'])}</code> ") + _e(landed._clip(c["title"], 96))
    sub = f'<div class="sub">from {_e(c["from"])}</div>' if c["from"] else ""
    by = _e(c["by"]["name"]) + (' <span class="sub">(bot)</span>' if c["by"]["bot"] else "")
    what = _e(landed._what(c))
    if c["files"]["code"]:
        what = _bar(c["files"]["lines"], most_lines, f"{landed._n(c['files']['lines'])} lines of code", small=True) + what
    return (
        f'<tr><td class="when">{_e(c["when"])}</td><td><span class="title">{label}</span>{sub}{_evidence(c)}</td><td>{by}</td>'
        f"<td>{what}</td><td>{_findings(c)}</td><td>{_after(c)}</td></tr>"
    )


def _changes(changes: Sequence[dict], limit: int, s: dict, st: dict) -> str:
    most_lines = max(c["files"]["lines"] for c in changes)
    head = '<div class="scroll"><table class="changes"><thead><tr><th>Landed</th><th>Change</th><th>By</th><th>What</th><th>Findings as it landed</th><th>Afterwards</th></tr></thead><tbody>'
    shown = head + "".join(_row(c, most_lines) for c in changes[:limit]) + "</tbody></table></div>"
    more = ""
    if len(changes) > limit:
        more = (
            f'<details class="more"><summary>{len(changes) - limit} more, older ({len(changes)} in all)</summary>'
            + head + "".join(_row(c, most_lines) for c in changes[limit:]) + "</tbody></table></div></details>"
        )
    sentence = f"{_count(len(changes), 'change')}, newest first; {_num(s['with_findings'])} carried a block or warn finding as {'it' if len(changes) == 1 else 'they'} landed, {_num(s['no_tests'])} touched no test."
    return (
        f'<section id="changes"><h2>{sentence}</h2><p class="muted">What: code files and lines, definitions touched, whether a test file was touched. '
        "Findings: what <code>check</code> would have said as the change landed. Afterwards: a fix or revert commit touching its files within the window.</p>"
        f'<div class="card">{shown}{more}' + _src(_ask(st), "check at each landing", f"fix window {st['window_days']} days", "newest first") + "</div></section>"
    )


def render(result: dict, limit: int = landed.LISTED) -> str:
    """Render the JSON-ready result of `landed.compute` without changing its facts or rereading the repository."""
    s, st, r, changes = result["summary"], result["settings"], result["range"], result["changes"]
    days = f"{st['days']} {'day' if st['days'] == 1 else 'days'}"
    if changes:
        outcome = f", {_num(s['fixed_after'])} followed by a fix" if s["known"] else ", none old enough for its outcome to be known"
        headline = f"{_count(s['changes'], 'change')} landed on <code>{_e(st['branch'])}</code> in {days}{outcome}."
        body = (
            _tiles(s, st, r, changes) + _src(_ask(st), f"first-parent line of {st['branch']}", f"{r['first']} to {r['last']}", f"a fix or revert within {st['window_days']} days counts as the outcome")
            + _when(result) + _people(result["people"], st) + _foretold(result["foretold"], st) + _changes(changes, limit, s, st)
        )
    else:
        headline = f"Nothing landed on <code>{_e(st['branch'])}</code> in {days}."
        body = _src(_ask(st), f"first-parent line of {st['branch']}")
    notes = '<section id="care"><h2>Read this with care</h2><ul>' + "".join(f"<li>{_e(n)}</li>" for n in result["notes"]) + "</ul></section>"
    raw = f'<details id="json"><summary>The full result as JSON</summary><pre>{_e(json.dumps(result, ensure_ascii=False, indent=2))}</pre></details>'
    a = result["meta"]["analysis"]
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>What landed: {_e(result["repo"]["name"])}</title><style>{STYLE}</style></head><body><div class="wrap">'
        '<header><div class="brand">keika<span>.</span></div><nav aria-label="Sections"><a href="#when">When</a><a href="#people">People</a><a href="#foretold">Foretold</a>'
        '<a href="#changes">Changes</a><a href="#json">JSON</a><button class="btn" id="theme" type="button">Theme</button></nav></header>'
        f'<main><h1>{headline}</h1><p class="muted"><code>{_e(result["repo"]["name"])}</code> · generated {_e(result["generated_at"])}</p>{body}{notes}{raw}</main>'
        f'<footer>keika {_e(result["tool"]["version"])} · {a["evaluated"]} of {a["changes"]} changes evaluated in this run, {a["from_cache"]} read from the cache · '
        "No scripts beyond the tooltips and the theme, no network requests, no change to the repository.</footer>"
        f"</div><script>{SCRIPT}</script></body></html>"
    )
