"""Outputs: report.html (score and tiles, the five conditions, decisions, findings, statements, unit costs, pools and
money with no owner), statement-pack.md (one page for finance), a statement for each department in statements/ and the
CSVs."""
from __future__ import annotations

import csv
import html
from datetime import datetime
from pathlib import Path

from .checks import AREAS, Review, pl, summary
from .model import FILES, Data, _norm

e = html.escape


def write_csv(path: Path, rows: list[dict], header: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=header, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows([{k: ("" if r.get(k) is None else r.get(k)) for k in header} for r in rows])


def _when(x) -> str:
    return "" if not x else f"{x:%a %d %b %Y}"


def write_findings(rv: Review, path: Path) -> None:
    write_csv(path, [{"severity": f.severity, "area": AREAS[f.area], "code": f.code, "subject": f.subject, "finding": f.text, "owner": f.owner,
                      "due": f"{f.due:%Y-%m-%d}" if f.due else "", "action": f.action} for f in rv.findings],
              ["severity", "area", "code", "subject", "finding", "owner", "due", "action"])


def write_actions(rv: Review, path: Path) -> None:
    write_csv(path, [{"ref": f"A{n:03d}", "severity": f.severity, "action": f.action, "subject": f.subject, "owner": f.owner,
                      "due": f"{f.due:%Y-%m-%d}" if f.due else "", "done": ""} for n, f in enumerate(rv.findings, 1)],
              ["ref", "severity", "action", "subject", "owner", "due", "done"])


def _month(m: str) -> str:
    return f"{datetime.strptime(m, '%Y-%m'):%B %Y}"


def _money(d: Data, x) -> str:
    """Cents, or the text of a CSV column."""
    v = x / 100 if isinstance(x, int) else float(x or 0)
    return f"{d.settings.currency} {v:,.0f}"


def _exact(d: Data, x) -> str:
    return f"{d.settings.currency} {(x / 100 if isinstance(x, int) else float(x or 0)):,.2f}"


def _trend(sm: dict) -> str:
    if sm["previous"] is None:
        return ""
    diff = round(sm["score"] - sm["previous"], 1)
    return f"{'+' if diff >= 0 else ''}{diff} points on the month before, with the same rules ({sm['previous']} %)"


def pack_md(d: Data, rv: Review, title: str) -> str:
    s, sm = d.settings, summary(d, rv)
    out = [f"# {title}", "", f"{_month(s.month)} · reviewed on {s.review:%a %d %b %Y %H:%M} · {_exact(d, sm['total'])} · {pl(sm['departments'], 'department')} · {s.basis} cost", "",
           f"**Result: {rv.status}** · with an owner **{rv.score} %** ({_money(d, sm['owned'])})" + (f" · {_trend(sm)}" if _trend(sm) else ""), "",
           "## Is it ready to charge?", "", f"**{'Yes' if rv.ready else 'Not yet'}:** {sm['gates_ok']} of {sm['gates']} conditions met.", ""]
    out += [f"- [{'x' if g['ok'] else ' '}] {g['gate']}: {g['detail']}" for g in rv.gates]
    out += ["", "## Decisions", ""]
    out += [f"{n}. **{x['decision']}** — {x['detail']} · {x['owner']} · by {_when(x['due'])}" for n, x in enumerate(rv.decisions, 1)]
    out += ["", "## Red findings", ""]
    out += [f"- **{f.code}** · {f.text} → {f.action} · {f.owner} · by {_when(f.due)}" for f in rv.findings if f.severity == "RED"] or ["None."]
    out += ["", "## Amber findings", ""]
    out += [f"- **{f.code}** · {f.text}" for f in rv.findings if f.severity == "AMBER"] or ["None."]
    out += ["", "## Departments", "", "| Department | Direct | Licences | Shared | Total | Month before | Change | Budget used |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    out += [f"| {x['department']} ({x['code']}) | {_money(d, x['direct'])} | {_money(d, x['licences'])} | {_money(d, x['shared'])} | {_money(d, x['total'])} | {_money(d, x['previous'])} | "
            f"{x['change_pct'] + ' %' if x['change_pct'] else ''} | {'' if x['budget_pct'] is None else format(x['budget_pct'], 'g') + ' %'} |" for x in rv.statements]
    out += [f"| No owner | | | | {_money(d, sm['unowned'])} | {_money(d, rv.before.unowned)} | | |", f"| **Total** | | | | **{_money(d, sm['total'])}** | **{_money(d, sm['previous_total'])}** | | |"]
    out += ["", "## Unit costs", "", "| Department | For each | How many | Costs | Month before | Change |", "|---|---|---:|---:|---:|---:|"]
    out += [f"| {x['department']} | {x['unit']} | {float(x['quantity']):,.0f} | {s.currency} {x['unit_cost']} | {s.currency + ' ' + x['previous_unit_cost'] if x['previous_unit_cost'] else ''} | "
            f"{x['change_pct'] + ' %' if x['change_pct'] else ''} |" for x in rv.units]
    out += ["", "## Shared pools", "", "| Pool | Amount | Split by | Figures from | Departments | Largest |", "|---|---:|---|---|---:|---|"]
    out += [f"| {x['pool']} | {_money(d, x['amount'])} | {x['driver']} | {x['driver_date']} | {x['departments']} | {x['largest']} |" for x in rv.pools]
    out += ["", "## Sources", ""] + [f"- {FILES[k]} ({k}): {pl(v, 'row')}" for k, v in d.files.items()]
    out += ["", "## Notes", "", "- The departments and the money with no owner add up to the total, to the cent.",
            "- The month before is shared out again with the rules and drivers of today, so a new rule does not look like a change in spending.",
            "- Every line and where it goes: lines.csv. Each department's statement: statements/.", ""]
    return "\n".join(out)


def statement_md(d: Data, rv: Review, x: dict) -> str:
    """What a department gets: its lines, its shared parts with the reason, and how to disagree."""
    s = d.settings
    rows = [r for r in rv.detail if r["code"] == x["code"]]
    unit = next((u for u in rv.units if u["code"] == x["code"]), None)
    out = [f"# {x['department']} ({x['code']}) · IT in {_month(s.month)}", "", f"For: {x['manager'] or 'to be named'} · {'to be charged' if rv.ready else 'for information, nothing is charged'}", "",
           f"**{_exact(d, x['total'])}**" + (f", {x['change_pct']} % on the month before ({_exact(d, x['previous'])})" if x["change_pct"] else "")
           + (f" · {x['budget_pct']:g} % of the budget" if x["budget_pct"] is not None else "")
           + (f" · {s.currency} {x['per_person']} a person" if x["per_person"] else ""), ""]
    if unit:
        out += [f"Each {unit['unit']} costs {s.currency} {unit['unit_cost']} of IT" + (f" ({s.currency} {unit['previous_unit_cost']} the month before)" if unit["previous_unit_cost"] else "") + ".", ""]
    out += ["| What | This month | Month before |", "|---|---:|---:|"]
    out += [f"| {r['what']} | {float(r['amount']):,.2f} | {float(r['previous']):,.2f} |" for r in rows]
    out += [f"| **Total** | **{float(x['total']):,.2f}** | **{float(x['previous']):,.2f}** |", ""]
    used = [p for p in rv.pools if any(r["what"] == f"{p['pool']} (shared)" and float(r["amount"]) for r in rows)]
    if used:
        out += ["How the shared parts are split:", ""] + [f"- {p['pool']}: by {p['driver'][0].lower() + p['driver'][1:] if p['driver'][1:2].islower() else p['driver']}"
                                                         + (f", figures from {p['driver_date']}" if p["driver_date"] else "") for p in used] + [""]
    late = [f for f in rv.findings if f.code == "OLD-DISPUTE" and any(q["ref"] == f.subject and _norm(q["code"]) == _norm(x["code"]) for q in d.disputes)]
    out += [f"We still owe you an answer on {', '.join(f.subject for f in late)}." if late else "", "" if late else None,
            f"Something wrong? Tell the {s.owners['finops']} within {s.dispute_days} days, with the line, and it is answered or corrected on the next statement.", ""]
    return "\n".join(z for z in out if z is not None).replace("\n\n\n", "\n\n")


CSS = """
:root{--bg:#f2eee6;--card:#fbf8f3;--ink:#0e1a24;--muted:#5d6670;--line:#e2dccf;--ok:#1e7a4c;--warn:#a46200;--bad:#b42318;--track:#e8e2d6;--c1:#1f4e79;--c2:#c4672b;--c3:#8a9aa6}
@media (prefers-color-scheme:dark){:root{--bg:#0e1a24;--card:#142331;--ink:#f2eee6;--muted:#a9b3bb;--line:#24364a;--ok:#4cc38a;
--warn:#f0a83a;--bad:#f2685c;--track:#2b333b;--c1:#5b9bd5;--c2:#e08a4f;--c3:#77858f}}
*{box-sizing:border-box}body{border-top:4px solid #c4672b}h1{font-weight:800;letter-spacing:-.025em;text-transform:uppercase;line-height:1.05}h1::before{content:"IGG · IT Ops toolkit";display:block;font:600 11px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;letter-spacing:.14em;text-transform:uppercase;color:#c4672b;margin-bottom:10px}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:1100px;margin:0 auto;padding:28px 18px 60px}h1{font-size:26px;margin:0 0 4px}h2{font-size:18px;margin:34px 0 12px}
.muted{color:var(--muted)}.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px;margin-top:20px}
.tile{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}.tile b{display:block;font-size:24px;white-space:nowrap}
.overall{display:inline-block;margin-top:14px;padding:6px 14px;border-radius:99px;font-weight:700;border:2px solid currentColor}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}tr:last-child td{border-bottom:0}.wrap{overflow-x:auto}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.pill{display:inline-block;white-space:nowrap;padding:1px 8px;border-radius:99px;font-size:12px;font-weight:600;border:1px solid currentColor}
.red{color:var(--bad)}.amber{color:var(--warn)}.green{color:var(--ok)}.grey{color:var(--muted)}td.fix{font-size:13px;color:var(--muted);min-width:200px;max-width:340px}
.bar{display:inline-block;width:90px;height:8px;border-radius:4px;background:var(--track);vertical-align:middle;margin-right:8px;overflow:hidden}
.bar.wide{width:220px;height:12px;margin:4px 0 0}.bar.wide i{display:block;float:left;height:100%}.key{display:inline-block;width:10px;height:10px;border-radius:2px;margin:0 6px 0 12px}
.code{white-space:nowrap;font-size:13px}.subj{min-width:110px;overflow-wrap:normal;white-space:nowrap}.bar i{display:block;height:100%}.brk{overflow-wrap:anywhere;word-break:break-word}footer{margin-top:40px;font-size:13px}
"""


COLOUR = {"RED": "red", "AMBER": "amber", "GREEN": "green", "yes": "green", "no": "red", "no invoice": "amber"}


def _pill(x: str) -> str:
    return f"<span class='pill {COLOUR.get(x, 'grey')}'>{e(x)}</span>"


def _table(head: list[str], rows: list[str], empty: str = "Nothing to show.") -> str:
    if not rows:
        rows = [f"<tr><td colspan='{len(head)}'>{e(empty)}</td></tr>"]
    return "<div class='wrap'><table><tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr>" + "".join(rows) + "</table></div>"


def _bar(p, limit: float = 100) -> str:
    c = "bad" if (p or 0) > limit * 1.2 else "warn" if (p or 0) > limit else "ok"
    return "" if p is None else f"<span class='bar'><i style='width:{min(p, 100)}%;background:var(--{c})'></i></span>"


def _split(d: Data, x: dict, top: float) -> str:
    """Direct, licences and shared, to scale."""
    w = [100 * float(x[k]) / top if top else 0 for k in ("direct", "licences", "shared")]
    return "<span class='bar wide'>" + "".join(f"<i style='width:{v:.1f}%;background:var(--{c})'></i>" for v, c in zip(w, ("c1", "c2", "c3"))) + "</span>"


def render_html(d: Data, rv: Review, title: str) -> str:
    s, sm = d.settings, summary(d, rv)
    h = ["<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
         f"<title>{e(title)}</title><style>{CSS}</style></head><body><main>",
         f"<h1>{e(title)}</h1><p class='muted'>{_month(s.month)} · reviewed on {s.review:%a %d %b %Y %H:%M} · {s.basis} cost · "
         + ", ".join(f"{FILES[k]} ({v})" for k, v in d.files.items()) + "</p>",
         f"<span class='overall {rv.status.lower()}'>{rv.status} · {rv.score} % of the month with an owner</span>" + (f" <span class='muted'>{e(_trend(sm))}</span>" if _trend(sm) else ""),
         "<div class='tiles'>"]
    tiles = [("The month", _money(d, sm["total"])), ("With no owner", _money(d, sm["unowned"])), ("Shared pools", _money(d, sm["shared"])), ("Licences nobody has", _money(d, sm["unused"])),
             ("Departments", sm["departments"]), ("Over budget", sm["over"]), ("Ready to charge", "Yes" if rv.ready else f"{sm['gates_ok']} of {sm['gates']}"),
             ("Red / amber", f"{sm['red']} / {sm['amber']}")]
    h += [f"<div class='tile'><span class='muted'>{e(k)}</span><b>{e(str(v))}</b></div>" for k, v in tiles] + ["</div>"]
    h.append("<h2>Is it ready to charge?</h2>")
    h.append(_table(["Condition", "", "Detail"], [f"<tr><td><b>{e(g['gate'])}</b></td><td>{_pill('yes' if g['ok'] else 'no')}</td><td class='brk'>{e(g['detail'])}</td></tr>" for g in rv.gates]))
    h.append("<h2>Decisions</h2>")
    h.append(_table(["Decision", "Detail", "Owner", "Due"], [f"<tr><td><b>{e(x['decision'])}</b></td><td class='brk'>{e(x['detail'])}</td>"
                    f"<td>{e(x['owner'])}</td><td class='num'>{e(_when(x['due']))}</td></tr>" for x in rv.decisions]))
    top = max((float(x["total"]) for x in rv.statements), default=0)
    h.append("<h2>Departments</h2><p class='muted'><i class='key' style='background:var(--c1)'></i>direct <i class='key' style='background:var(--c2)'></i>licences "
             "<i class='key' style='background:var(--c3)'></i>shared</p>")
    h.append(_table(["Department", "", "Total", "Month before", "Budget used", "A person"],
                    [f"<tr><td class='subj'><b>{e(x['department'])}</b><br><span class='muted'>{e(x['code'])}</span></td><td>{_split(d, x, top)}</td><td class='num'><b>{_money(d, x['total'])}</b></td>"
                     f"<td class='num'>{_money(d, x['previous'])}<br><span class='muted'>{e(x['change_pct']) + ' %' if x['change_pct'] else ''}</span></td>"
                     f"<td class='num'>{_bar(x['budget_pct'])}{'' if x['budget_pct'] is None else format(x['budget_pct'], 'g') + ' %'}</td>"
                     f"<td class='num'>{x['per_person']}</td></tr>" for x in rv.statements]
                    + [f"<tr><td class='subj'><b>No owner</b></td><td></td><td class='num red'><b>{_money(d, sm['unowned'])}</b></td><td class='num'>{_money(d, rv.before.unowned)}</td><td></td><td></td></tr>",
                       f"<tr><td class='subj'><b>Total</b></td><td></td><td class='num'><b>{_exact(d, sm['total'])}</b></td><td class='num'>{_money(d, sm['previous_total'])}</td><td></td><td></td></tr>"]))
    h.append("<h2>Unit costs</h2>")
    h.append(_table(["Department", "For each", "How many", "Month before", "Costs", "Month before", "Change"],
                    [f"<tr><td class='subj'><b>{e(x['department'])}</b></td><td>{e(x['unit'])}</td><td class='num'>{float(x['quantity']):,.0f}</td>"
                     f"<td class='num'>{format(float(x['previous_quantity']), ',.0f') if x['previous_quantity'] else ''}</td><td class='num'><b>{e(s.currency)} {x['unit_cost']}</b></td>"
                     f"<td class='num'>{x['previous_unit_cost']}</td><td class='num {'amber' if x['change_pct'].startswith('+') else 'green'}'>{x['change_pct'] + ' %' if x['change_pct'] else ''}</td></tr>"
                     for x in rv.units], "Add units.csv to see what each sale, order or booking costs."))
    for area, label in AREAS.items():
        fs = [f for f in rv.findings if f.area == area]
        h.append(f"<h2>{e(label)} <span class='muted'>({len(fs)})</span></h2>")
        h.append(_table(["", "Code", "Finding", "Action", "Owner", "Due"], [f"<tr><td>{_pill(f.severity)}</td><td class='code'>{e(f.code)}</td>"
                        f"<td class='brk'>{e(f.text)}</td><td class='fix'>{e(f.action)}</td><td>{e(f.owner)}</td>"
                        f"<td class='num'>{e(_when(f.due))}</td></tr>" for f in fs], "Nothing to report."))
    h.append("<h2>Shared pools</h2>")
    h.append(_table(["Pool", "Amount", "Month before", "Split by", "Figures from", "Departments", "Largest"],
                    [f"<tr><td class='subj'><b>{e(x['pool'])}</b></td><td class='num'>{_money(d, x['amount'])}</td><td class='num'>{_money(d, x['previous'])}</td><td>{e(x['driver'])}</td>"
                     f"<td class='num'>{e(x['driver_date']) or 'none'}</td><td class='num'>{x['departments']}</td><td>{e(x['largest'])}</td></tr>" for x in rv.pools]))
    h.append("<h2>Money with no owner</h2>")
    h.append(_table(["Amount", "Of the month", "Why", "Code or pool", "Resource group", "Account"],
                    [f"<tr><td class='num'><b>{_exact(d, x['amount'])}</b></td><td class='num'>{x['pct']} %</td><td>{e(x['why'])}</td><td>{e(x['code_or_pool'])}</td><td>{e(x['group'])}</td>"
                     f"<td>{e(x['account'])}</td></tr>" for x in rv.unowned], "None."))
    h.append("<h2>Invoices</h2>")
    h.append(_table(["Source", "Our figure", "Invoice", "Difference", "Matches"],
                    [f"<tr><td class='subj'><b>{e(x['source'])}</b></td><td class='num'>{_exact(d, x['our_figure'])}</td><td class='num'>{_exact(d, x['invoice']) if x['invoice'] else ''}</td>"
                     f"<td class='num'>{format(float(x['difference']), ',.2f') if x['difference'] else ''}</td><td>{_pill(x['matches'])}</td></tr>" for x in rv.invoices]))
    h.append("<p class='muted'>Every line and where it goes is in lines.csv, and each department has its own statement in statements/.</p>")
    h.append("<footer class='muted'>The departments and the money with no owner add up to the total, to the cent. The month before is shared out again with the rules and drivers of today. "
             "The limits and the owners are this organisation's own (settings.json).</footer></main></body></html>")
    return "\n".join(h)
