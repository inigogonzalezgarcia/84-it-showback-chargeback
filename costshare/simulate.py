"""Fictional demo data: Alpine Ski House, a made-up group with ski resorts, hotels and shops, sharing out the cloud and
licence cost of November 2026 among its departments, reviewed on Tuesday 22 December 2026 at 09:00. The prices and the
figures are invented, and the problems are placed on purpose. Nothing is random: the files are always the same."""
from __future__ import annotations

import csv
import json
from pathlib import Path

NOW, OLD = "2026-11", "2026-10"
# code, name, manager, status, people, monthly budget
CENTRES = [
    ("CC-110", "Mountain operations", "Head of mountain", "Open", 210, 6500), ("CC-120", "Lifts and maintenance", "Head of lifts", "Open", 95, 5200),
    ("CC-210", "Ticketing and passes", "Head of ticketing", "Open", 40, 10500), ("CC-220", "Online shop", "E-commerce manager", "Open", 18, 9000),
    ("CC-310", "Ski school", "Head of ski school", "Open", 120, 3600), ("CC-320", "Equipment hire", "Rental manager", "Open", 60, 4000),
    ("CC-330", "Summer activities", "", "Closed", 0, ""), ("CC-410", "Hotels", "Hotel director", "Open", 160, 11000),
    ("CC-420", "Restaurants", "Food and drink manager", "Open", 130, 4600), ("CC-510", "Marketing", "Head of marketing", "Open", 22, 6000),
    ("CC-610", "Finance", "Finance director", "Open", 26, 5200), ("CC-620", "People team", "People director", "Open", 14, 2200), ("CC-900", "IT", "Head of IT", "Open", 31, 12500),
]
PA, PD, PL, DT, MW = "prod-apps", "prod-data", "platform", "dev-test", "marketing-web"
VM, SQL, APP, STO, NET, LOG, K8S, BK, SP, DBX = ("Virtual Machines", "Azure SQL Database", "Azure App Service", "Storage", "Virtual Network", "Azure Monitor",
                                               "Azure Kubernetes Service", "Azure Backup", "Azure Firewall", "Azure Databricks")
# account, resource group, service, cost centre on the tag, October and November (what was used, with commitments spread)
COSTS = [
    (PA, "rg-passes-prod", APP, "CC-210", 2140.55, 3980.20), (PA, "rg-passes-prod", SQL, "CC-210", 1822.10, 3164.75), (PA, "rg-passes-prod", STO, "CC-210", 212.40, 388.16),
    (PA, "rg-shop-prod", APP, "CC-220", 2310.00, 2655.30), (PA, "rg-shop-prod", SQL, "CC-220", 1404.90, 1533.05), (PA, "rg-shop-cdn", "Content Delivery Network", "CC-220", 518.22, 702.64),
    (PA, "rg-hotel-pms", VM, "CC-410", 2475.00, 2475.00), (PA, "rg-hotel-pms", SQL, "CC-410", 1210.75, 1236.40), (PA, "rg-hotel-booking", APP, "CC-410", 840.35, 1905.80),
    (PA, "rg-school-planner", APP, "CC-310", 604.18, 731.92), (PA, "rg-hire-stock", APP, "CC-230", 688.40, 812.35), (PA, "rg-hire-stock", SQL, "CC-230", 402.15, 431.90),
    (PA, "rg-pos-restaurants", VM, "CC-420", 1318.60, 1342.25), (PA, "rg-lift-telemetry", "Event Hubs", "CC-120", 402.80, 633.15),
    (PA, "rg-lift-telemetry", VM, "CC-120", 890.00, 890.00), (PA, "rg-snow-cameras", STO, "CC-110", 310.44, 987.02), (PA, "rg-snow-cameras", VM, "CC-110", 640.00, 640.00),
    (PA, "rg-summer-bookings", APP, "CC-330", 412.30, 398.75), (PA, "rg-summer-bookings", SQL, "CC-330", 236.10, 236.10),
    (PD, "rg-lakehouse", DBX, "", 5120.35, 6480.90), (PD, "rg-lakehouse", STO, "", 988.12, 1077.48), (PD, "rg-finance-reporting", SQL, "CC-610", 1120.00, 1120.00),
    (PD, "rg-finance-reporting", "Power BI Embedded", "", 655.00, 655.00),
    (PL, "rg-hub-network", NET, "CC-900", 1480.22, 1512.70), (PL, "rg-hub-network", SP, "CC-900", 1140.00, 1140.00), (PL, "rg-monitoring", LOG, "CC-900", 2215.60, 3120.45),
    (PL, "rg-aks-shared", K8S, "CC-900", 4180.00, 4410.35), (PL, "rg-backup", BK, "CC-900", 2904.75, 3088.20), (PL, "rg-identity", VM, "CC-900", 744.00, 744.00),
    (DT, "rg-dev-passes", VM, "", 604.30, 612.85), (DT, "rg-dev-shop", APP, "", 318.75, 344.20), (DT, "rg-sandbox-01", VM, "", 188.40, 201.15), (DT, "rg-sandbox-02", VM, "", 96.02, 88.37),
    (MW, "rg-campaign-site", APP, "CC-510", 918.40, 1512.66), (MW, "rg-campaign-site", STO, "CC-510", 140.05, 233.90), (MW, "rg-old-landing", APP, "", 74.10, 74.10),
]
# The reserved machines: used by their owners at 0 on the invoice, and paid on one line with no resource group
RESERVED = {("rg-hotel-pms", VM), ("rg-pos-restaurants", VM), ("rg-lift-telemetry", VM), ("rg-snow-cameras", VM), ("rg-identity", VM)}
# rule, account, group, service, method, target. The first one that matches wins, and a shared rule wins over a tag
RULES = [
    ("Network and firewall", PL, "rg-hub-network", "*", "shared", "People"), ("Monitoring and logs", PL, "rg-monitoring", "*", "shared", "Log volume (GB)"),
    ("Kubernetes platform", PL, "rg-aks-shared", "*", "shared", "CPU hours"), ("Backup", PL, "rg-backup", "*", "shared", "Protected data (GB)"),
    ("Development of passes", DT, "rg-dev-passes", "*", "direct", "CC-210"), ("Development of the shop", DT, "rg-dev-shop", "*", "direct", "CC-220"),
    ("Finance reports", PD, "rg-finance-*", "*", "direct", "CC-610"), ("Old intranet", PA, "rg-intranet", "*", "direct", "CC-620"),
]
DRIVERS = [
    ("People", "2026-11-02", {"CC-110": 210, "CC-120": 95, "CC-210": 40, "CC-310": 120, "CC-320": 60, "CC-410": 160, "CC-420": 130, "CC-510": 22, "CC-610": 26, "CC-620": 14, "CC-900": 31}),
    ("Log volume (GB)", "2026-12-01", {"CC-210": 612, "CC-220": 455, "CC-410": 188, "CC-120": 240, "CC-420": 61, "CC-900": 130}),
    ("CPU hours", "2026-06-30", {"CC-210": 3100, "CC-220": 2650, "CC-310": 720, "CC-330": 900, "CC-510": 410, "CC-900": 380}),
]
M365, CRM = "Microsoft 365", "Service desk"
# product, source, price, bought in October and November, people by cost centre (October, November)
LICENCES = [
    ("Microsoft 365 E3", M365, 34.40, 330, 330, {"CC-110": (28, 28), "CC-120": (22, 22), "CC-210": (38, 38), "CC-220": (18, 18), "CC-310": (14, 14), "CC-320": (12, 12), "CC-410": (58, 58),
                                                 "CC-420": (16, 16), "CC-510": (22, 22), "CC-610": (26, 26), "CC-620": (14, 14), "CC-900": (31, 31)}),
    ("Microsoft 365 F3", M365, 7.10, 620, 760, {"CC-110": (150, 182), "CC-120": (64, 73), "CC-310": (72, 106), "CC-320": (40, 48), "CC-410": (96, 102), "CC-420": (98, 114)}),
    ("Service desk agent", CRM, 92.00, 24, 24, {"CC-900": (19, 19), "CC-410": (2, 2), "CC-620": (1, 1)}),
]
# The Microsoft 365 invoice has one product that the licence list does not
INVOICES = {("Azure", OLD): None, ("Azure", NOW): None, (M365, OLD): 15754.00, (M365, NOW): 18168.00, (CRM, OLD): 2208.00, (CRM, NOW): 2208.00}
UNITS = [("pass sold", "CC-210", 14200, 38900), ("order", "CC-220", 9100, 11800), ("booking", "CC-410", 5200, 5350), ("lesson", "CC-310", 1900, 2600), ("table bill", "CC-420", 20400, 21900)]
DISPUTES = [
    ("D-014", "CC-510", OLD, 236.06, "2026-11-12", "Open", "Kubernetes share for a site that moved to App Service in July"),
    ("D-015", "CC-420", OLD, 122.50, "2026-11-13", "Agreed", "Seasonal licences counted twice"),
    ("D-016", "CC-120", NOW, 96.00, "2026-12-15", "Open", "Test sensors sending logs at full rate"),
]
SETTINGS = {"organisation": "Alpine Ski House", "currency": "EUR", "review": "2026-12-22 09:00", "month": NOW, "basis": "effective", "it_centre": "CC-900", "owner_target": 95, "gap_red": 5,
            "min_amount": 250, "driver_days": 90, "shared_pct": 40, "invoice_pct": 0.5, "over_red": 20, "jump_pct": 25, "unit_pct": 10, "unused_pct": 5, "dispute_days": 30,
            "holidays": ["2026-12-25", "2027-01-01", "2027-01-06"],
            "owners": {"finops": "FinOps lead", "platform": "Platform team", "finance": "Finance partner", "licences": "Licence manager"}}


def _csv(path: Path, head: list[str], rows) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(head)
        w.writerows(rows)


def cost_rows() -> list[tuple]:
    out = []
    for i, m in enumerate((OLD, NOW)):
        prepaid = 0.0
        for account, group, service, code, *v in COSTS:
            res = (group, service) in RESERVED
            prepaid += v[i] if res else 0
            out.append((m, "Azure", account, group, service, code, "0.00" if res else f"{v[i]:.2f}", f"{v[i]:.2f}"))
        out.append((m, "Azure", PL, "", "Azure Reservations", "", f"{prepaid:.2f}", "0.00"))
    return out


def write(folder: Path) -> None:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rows = cost_rows()
    _csv(folder / "costs.csv", ["Month", "Source", "Account", "Group", "Service", "CostCentre", "BilledCost", "EffectiveCost"], rows)
    _csv(folder / "centres.csv", ["CostCentre", "Name", "Manager", "Status", "People", "MonthlyBudget"], CENTRES)
    _csv(folder / "rules.csv", ["Rule", "Account", "Group", "Service", "Method", "Target"], RULES)
    _csv(folder / "drivers.csv", ["Driver", "CostCentre", "Share", "Updated"], [(n, c, v, day) for n, day, x in DRIVERS for c, v in x.items()])
    _csv(folder / "licences.csv", ["Product", "Source", "UnitPrice", "Month", "Purchased"], [(p, s, f"{price:.2f}", m, n) for p, s, price, a, b, _ in LICENCES for m, n in ((OLD, a), (NOW, b))])
    _csv(folder / "licence-users.csv", ["Product", "Month", "CostCentre", "Users"], [(p, m, c, v[i]) for p, *_, x in LICENCES for i, m in enumerate((OLD, NOW)) for c, v in x.items()])
    _csv(folder / "invoices.csv", ["Source", "Month", "Amount"],
         [(s, m, f"{v if v is not None else sum(float(r[6]) for r in rows if r[0] == m):.2f}") for (s, m), v in INVOICES.items()])
    _csv(folder / "units.csv", ["Unit", "CostCentre", "Month", "Quantity"], [(u, c, m, n) for u, c, a, b in UNITS for m, n in ((OLD, a), (NOW, b))])
    _csv(folder / "disputes.csv", ["Reference", "CostCentre", "Month", "Amount", "Opened", "Status", "Reason"], [(r, c, m, f"{a:.2f}", o, st, w) for r, c, m, a, o, st, w in DISPUTES])
    (folder / "settings.json").write_text(json.dumps(SETTINGS, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
