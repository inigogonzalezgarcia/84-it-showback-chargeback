#!/usr/bin/env python3
"""Turn a FOCUS cost export into costs.csv: one line for each month, account, resource group, service and cost centre.

It reads the files you already downloaded (.csv or .csv.gz, as many parts as there are) one row at a time, and connects to
nothing. The cost centre is the tag you name with --tag (the capital letters do not matter); when a row has none, the
x_CostCenter column of Azure is used if it is there."""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import sys
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

NEED = ("BilledCost", "EffectiveCost", "BillingPeriodStart", "ServiceName")
HEAD = ["Month", "Source", "Account", "Group", "Service", "CostCentre", "BilledCost", "EffectiveCost"]


def tag(text: str, names: list[str]) -> str:
    """The first of the tags that has a value. Some exports leave out the outer braces."""
    t = (text or "").strip()
    if not t:
        return ""
    try:
        tags = json.loads(t if t.startswith("{") else "{" + t + "}")
    except ValueError:
        return ""
    low = {str(k).strip().lower(): str(v if v is not None else "").strip() for k, v in tags.items()}
    return next((low[n.lower()] for n in names if low.get(n.lower())), "")


def number(v: str) -> Decimal:
    try:
        return Decimal((v or "0").strip() or "0")
    except InvalidOperation:
        raise SystemExit(f"error: «{v}» is not a number: export the file again in English format") from None


def read(paths: list[Path], names: list[str], source: str | None) -> dict:
    total: dict = defaultdict(lambda: [Decimal(0), Decimal(0)])
    money = set()
    for p in paths:
        with (gzip.open if p.suffix == ".gz" else open)(p, "rt", encoding="utf-8-sig", newline="") as fh:
            rows = csv.DictReader(fh)
            miss = [c for c in NEED if c not in (rows.fieldnames or [])]
            if miss:
                raise SystemExit(f"error: {p.name} is not a FOCUS export: it has no {', '.join(miss)}")
            for r in rows:
                group = r.get("x_ResourceGroupName") or ""
                if not group and (m := re.search(r"/resourcegroups/([^/]+)", r.get("ResourceId") or "", re.I)):
                    group = m.group(1)
                money.add(r.get("BillingCurrency") or "")
                k = (r["BillingPeriodStart"][:7], source or r.get("ProviderName") or "Cloud", r.get("SubAccountName") or r.get("SubAccountId") or "", group.lower(),
                     r["ServiceName"], tag(r.get("Tags") or "", names) or (r.get("x_CostCenter") or "").strip())
                total[k][0] += number(r["BilledCost"])
                total[k][1] += number(r["EffectiveCost"])
    if len(money - {""}) > 1:
        raise SystemExit(f"error: more than one currency ({', '.join(sorted(money - {''}))}): run it once for each")
    return total


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+", type=Path, help="the parts of the export")
    p.add_argument("--tag", action="append", help="tag with the cost centre; repeat it for old names (default: CostCentre, CostCenter)")
    p.add_argument("--source", help="name for the Source column, as in invoices.csv (default: ProviderName)")
    p.add_argument("--out", type=Path, default=Path("costs.csv"))
    a = p.parse_args(argv)
    total = read(a.files, a.tag or ["CostCentre", "CostCenter"], a.source)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(HEAD)
        w.writerows([*k, f"{b:f}", f"{c:f}"] for k, (b, c) in sorted(total.items()) if b or c)
    billed = sum(v[0] for v in total.values())
    print(f"{a.out}: {len(total)} lines, {billed:,.2f} billed, {sum(v[1] for v in total.values()):,.2f} effective", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
