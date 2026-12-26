"""Command line: `demo` writes the fictional Alpine Ski House data to sample_data/ and builds the outputs; `share` runs on
your own files."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from . import report, simulate
from .checks import pl, review, summary
from .model import load

OUTPUTS = {"departments.csv": ("statements", ["code", "department", "manager", "direct", "licences", "shared", "total", "previous", "change_pct", "budget", "budget_pct", "per_person"]),
           "lines.csv": ("lines", ["source", "account", "group", "service", "code", "amount", "goes_to", "how"]),
           "no-owner.csv": ("unowned", ["amount", "pct", "why", "code_or_pool", "account", "group"]),
           "pools.csv": ("pools", ["pool", "amount", "previous", "driver", "driver_date", "departments", "largest"]),
           "unit-costs.csv": ("units", ["code", "department", "unit", "quantity", "unit_cost", "previous_quantity", "previous_unit_cost", "change_pct"]),
           "invoice-check.csv": ("invoices", ["source", "month", "our_figure", "invoice", "difference", "matches"])}


def run(data: Path, out: Path, title: str | None = None) -> dict:
    d = load(data)
    rv = review(d)
    title = title or f"{d.settings.organisation} · IT showback and chargeback"
    (out / "statements").mkdir(parents=True, exist_ok=True)
    for old in [*(out / "statements").glob("*.md"), out / "journal.csv", out / "journal-draft.csv"]:
        old.unlink(missing_ok=True)
    (out / "report.html").write_text(report.render_html(d, rv, title), encoding="utf-8")
    (out / "statement-pack.md").write_text(report.pack_md(d, rv, title), encoding="utf-8")
    for x in rv.statements:
        (out / "statements" / (re.sub(r"[^\w.-]+", "-", x["code"]) + ".md")).write_text(report.statement_md(d, rv, x), encoding="utf-8")
    for name, (attr, head) in OUTPUTS.items():
        report.write_csv(out / name, getattr(rv, attr), head)
    # finance only gets a journal without «draft» in its name when the five conditions are met
    report.write_csv(out / ("journal.csv" if rv.ready else "journal-draft.csv"), rv.journal, ["month", "cost_centre", "department", "debit", "credit", "text"])
    report.write_findings(rv, out / "findings.csv")
    report.write_actions(rv, out / "actions.csv")
    return summary(d, rv) | {"currency": d.settings.currency}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="costshare", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    dm = sub.add_parser("demo", help="write the fictional data to sample_data/ and build the outputs")
    dm.add_argument("--data", type=Path, default=Path("sample_data"))
    dm.add_argument("--out", type=Path, default=Path("output"))
    rv = sub.add_parser("share", help="build the outputs from your own files")
    rv.add_argument("data", type=Path, help="folder with costs.csv and centres.csv, and optionally rules.csv, drivers.csv, licences.csv, licence-users.csv, invoices.csv, "
                    "units.csv, disputes.csv and settings.json")
    rv.add_argument("--out", type=Path, default=Path("output"))
    rv.add_argument("--title", help="title of the report and the pack")
    a = p.parse_args(argv)
    try:
        if a.cmd == "demo":
            simulate.write(a.data)
            sm = run(a.data, a.out)
        else:
            sm = run(a.data, a.out, a.title)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    cur = sm["currency"]
    print(f"{sm['status']}: {cur} {sm['total'] / 100:,.2f} in {sm['month']}, {sm['score']} % with an owner, {cur} {sm['unowned'] / 100:,.2f} without, "
          f"{pl(sm['departments'], 'department')}, {pl(sm['pools'], 'shared pool')}, {sm['gates_ok']} of {sm['gates']} conditions to charge, "
          f"{sm['red']} red and {sm['amber']} amber findings, {pl(sm['decisions'], 'decision')}")
    print(f"outputs in {a.out}/: report.html, statement-pack.md, statements/, {', '.join(OUTPUTS)}, journal{'' if sm['ready'] else '-draft'}.csv, findings.csv, actions.csv")
    return 0
