"""Loading: the cost lines (costs.csv, from a FOCUS export or any other), the cost centres (centres.csv), the rules
(rules.csv), the drivers that split what is shared (drivers.csv), the licences and who has them (licences.csv,
licence-users.csv), the invoices (invoices.csv), the business units of measure (units.csv) and the open disputes
(disputes.csv). Forgiving column names. costs.csv and centres.csv are required. Money is kept in whole cents."""
from __future__ import annotations

import csv
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

COST_ALIASES = {"month": ["Month", "BillingPeriodStart", "Period", "Date"], "source": ["Source", "ProviderName", "Provider", "Vendor"],
                "account": ["Account", "SubAccountName", "SubscriptionName", "Subscription"],
                "group": ["Group", "x_ResourceGroupName", "ResourceGroupName", "ResourceGroup", "Resource group"], "service": ["Service", "ServiceName", "MeterCategory"],
                "code": ["CostCentre", "CostCenter", "Cost centre", "Cost center", "Code"], "billed": ["BilledCost", "Billed", "Cost", "Amount"],
                "effective": ["EffectiveCost", "Effective", "AmortizedCost", "AmortisedCost"]}
CENTRE_ALIASES = {"code": ["CostCentre", "CostCenter", "Cost centre", "Cost center", "Code"], "name": ["Name", "Department", "Description"],
                  "manager": ["Manager", "Owner", "Responsible"], "status": ["Status", "State"], "people": ["People", "Users", "Headcount"],
                  "budget": ["MonthlyBudget", "Monthly budget", "Budget"]}
RULE_ALIASES = {"rule": ["Rule", "Name", "Pool"], "account": ["Account", "Subscription"], "group": ["Group", "ResourceGroup", "Resource group"], "service": ["Service"],
                "method": ["Method", "Type"], "target": ["Target", "Driver", "CostCentre", "CostCenter"]}
DRIVER_ALIASES = {"driver": ["Driver", "Name"], "code": ["CostCentre", "CostCenter", "Cost centre", "Code"], "share": ["Share", "Value", "Quantity", "Usage"],
                  "updated": ["Updated", "Date", "LastUpdated"]}
LICENCE_ALIASES = {"product": ["Product", "Licence", "License", "Sku"], "source": ["Source", "Vendor", "Provider"], "price": ["UnitPrice", "Unit price", "Price"],
                   "month": ["Month", "Period"], "bought": ["Purchased", "Bought", "Quantity", "Seats"]}
USER_ALIASES = {"product": ["Product", "Licence", "License", "Sku"], "month": ["Month", "Period"], "code": ["CostCentre", "CostCenter", "Cost centre", "Code"],
                "users": ["Users", "Assigned", "Quantity"]}
INVOICE_ALIASES = {"source": ["Source", "Vendor", "Provider"], "month": ["Month", "Period"], "amount": ["Amount", "Total", "Cost"]}
UNIT_ALIASES = {"unit": ["Unit", "Name", "Metric"], "code": ["CostCentre", "CostCenter", "Cost centre", "Code"], "month": ["Month", "Period"],
                "quantity": ["Quantity", "Value", "Units"]}
DISPUTE_ALIASES = {"ref": ["Reference", "Ref", "Ticket", "ID"], "code": ["CostCentre", "CostCenter", "Cost centre", "Code"], "month": ["Month", "Period"],
                   "amount": ["Amount", "Cost"], "opened": ["Opened", "Date", "Created"], "status": ["Status", "State"], "reason": ["Reason", "Description"]}
FILES = {"costs.csv": "Cost lines", "centres.csv": "Cost centres", "rules.csv": "Rules", "drivers.csv": "Drivers", "licences.csv": "Licences",
         "licence-users.csv": "Licence users", "invoices.csv": "Invoices", "units.csv": "Business units of measure", "disputes.csv": "Disputes"}


def _norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def parse_dt(v) -> datetime | None:
    s = str(v or "").strip().replace("Z", "")
    if "." in s and ":" in s:
        s = s.split(".")[0]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%d/%m/%Y %H:%M", "%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    return None


def parse_d(v) -> date | None:
    x = parse_dt(v)
    return x.date() if x else None


def dec(v) -> Decimal | None:
    """1234.56, 1,234.56, 1234,56, 1.234,56, 1.2e-05 or EUR 12."""
    s = str(v if v is not None else "").strip()
    try:
        return Decimal(s) if s else None
    except InvalidOperation:
        pass
    s = re.sub(r"[^\d.,-]", "", s)
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".") if s.count(",") == 1 and not re.search(r",\d{3}$", s) else s.replace(",", "")
    try:
        return Decimal(s) if s else None
    except InvalidOperation:
        return None


def cents(v) -> int:
    x = v if isinstance(v, Decimal) else dec(v)
    return int((x * 100).quantize(Decimal(1), ROUND_HALF_UP)) if x is not None else 0


def month(v) -> str:
    """2026-11, 11/2026 or a full date, as 2026-11."""
    s = str(v or "").strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", s)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}"
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", s)
    if m:
        return f"{m.group(2)}-{int(m.group(1)):02d}"
    d = parse_d(s)
    return f"{d:%Y-%m}" if d else ""


def month_before(m: str) -> str:
    y, k = (int(x) for x in m.split("-"))
    return f"{y - 1}-12" if k == 1 else f"{y}-{k - 1:02d}"


def closed(v) -> bool:
    return any(w in _norm(v) for w in ("closed", "cerrad", "inactive", "retired"))


@dataclass
class Line:
    month: str
    source: str
    account: str
    group: str
    service: str
    code: str
    billed: Decimal
    effective: Decimal
    kind: str = "cloud"


@dataclass
class Centre:
    code: str
    name: str = ""
    manager: str = ""
    closed: bool = False
    people: float = 0
    budget: int | None = None


@dataclass
class Rule:
    rule: str
    account: str = "*"
    group: str = "*"
    service: str = "*"
    shared: bool = False
    target: str = ""


@dataclass
class Settings:
    organisation: str = "Our organisation"
    currency: str = "EUR"
    review: datetime = field(default_factory=lambda: datetime.now().replace(second=0, microsecond=0))
    month: str = ""                           # the month to share out; by default, the one before the review
    basis: str = "effective"                  # effective (commitments spread over their use) or billed
    it_centre: str = ""                       # pays for the licences nobody has
    owner_target: float = 95.0                # % of the cost with an owner before anybody is charged
    gap_red: float = 5.0                      # one gap this big, % of the month, is red
    min_amount: float = 250.0                 # smaller gaps and changes are grouped or left out
    driver_days: int = 90                     # a driver is refreshed this often
    shared_pct: float = 40.0
    invoice_pct: float = 0.5                  # difference allowed with the invoice
    over_red: float = 20.0                    # % over the budget
    jump_pct: float = 25.0
    unit_pct: float = 10.0
    unused_pct: float = 5.0                   # licences paid and not assigned
    dispute_days: int = 30
    holidays: list = field(default_factory=list)
    owners: dict = field(default_factory=lambda: {"finops": "FinOps lead", "platform": "Platform team", "finance": "Finance partner", "licences": "Licence manager"})


@dataclass
class Data:
    lines: list[Line]
    centres: list[Centre] = field(default_factory=list)
    rules: list[Rule] = field(default_factory=list)
    drivers: dict = field(default_factory=dict)
    licences: list[dict] = field(default_factory=list)
    users: list[dict] = field(default_factory=list)
    invoices: dict = field(default_factory=dict)
    units: list[dict] = field(default_factory=list)
    disputes: list[dict] = field(default_factory=list)
    settings: Settings = field(default_factory=Settings)
    files: dict = field(default_factory=dict)


def _rows(path: Path, aliases: dict) -> list[dict]:
    """The rows with our own column names."""
    raw = path.read_bytes()
    text = raw.decode("utf-16") if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else raw.decode("utf-8-sig")
    lines = text.splitlines()
    head = lines[0] if lines else ""
    rows = list(csv.DictReader(lines, delimiter="," if head.count(",") >= head.count(";") else ";"))
    lower = {_norm(f): f for f in (rows[0] if rows else {}) if f}
    pick = {k: next((lower[_norm(n)] for n in names if _norm(n) in lower), None) for k, names in aliases.items()}
    return [{k: str(r.get(col) or "").strip() if col else "" for k, col in pick.items()} for r in rows]


def _settings(path: Path) -> Settings:
    s = Settings()
    if path.exists():
        for k, v in json.loads(path.read_text(encoding="utf-8")).items():
            if k == "review":
                s.review = parse_dt(v) or s.review
            elif k == "owners" and isinstance(v, dict):
                s.owners.update(v)
            elif hasattr(s, k):
                setattr(s, k, v)
    s.month = month(s.month) or month_before(f"{s.review:%Y-%m}")
    if s.basis not in {"effective", "billed"}:
        raise ValueError("settings.json: basis is «effective» or «billed»")
    return s


def load(folder: Path) -> Data:
    folder = Path(folder)
    for need in ("costs.csv", "centres.csv"):
        if not (folder / need).exists():
            raise FileNotFoundError(f"{folder / need} not found: see docs/data-format.md")
    d = Data(lines=[], settings=_settings(folder / "settings.json"))

    def read(name, aliases, *need):
        if not (folder / name).exists():
            return []
        rows = [r for r in _rows(folder / name, aliases) if all(r[k] for k in need)]
        d.files[name] = len(rows)
        return rows
    for r in read("costs.csv", COST_ALIASES, "month"):
        billed, eff = dec(r["billed"]), dec(r["effective"])
        if billed is None and eff is None:
            continue
        d.lines.append(Line(month(r["month"]), r["source"] or "Cloud", r["account"], r["group"], r["service"], r["code"], eff if billed is None else billed,
                            billed if eff is None else eff))
    d.centres = [Centre(r["code"], r["name"] or r["code"], r["manager"], closed(r["status"]), float(dec(r["people"]) or 0), cents(r["budget"]) if r["budget"] else None)
                 for r in read("centres.csv", CENTRE_ALIASES, "code")]
    for r in read("rules.csv", RULE_ALIASES, "rule"):
        d.rules.append(Rule(r["rule"], r["account"] or "*", r["group"] or "*", r["service"] or "*", "shar" in _norm(r["method"]), r["target"]))
    for r in read("drivers.csv", DRIVER_ALIASES, "driver", "code"):
        x = d.drivers.setdefault(_norm(r["driver"]), {"name": r["driver"], "shares": [], "updated": None})
        x["shares"].append((r["code"], dec(r["share"]) or Decimal(0)))
        t = parse_d(r["updated"])
        x["updated"] = min(filter(None, (x["updated"], t)), default=None)
    d.licences = [{"product": r["product"], "source": r["source"] or "Licences", "price": dec(r["price"]) or Decimal(0), "month": month(r["month"]),
                   "bought": int(dec(r["bought"]) or 0)} for r in read("licences.csv", LICENCE_ALIASES, "product", "month")]
    d.users = [{"product": r["product"], "month": month(r["month"]), "code": r["code"], "users": int(dec(r["users"]) or 0)}
               for r in read("licence-users.csv", USER_ALIASES, "product", "month")]
    d.invoices = {(_norm(r["source"]), month(r["month"])): cents(r["amount"]) for r in read("invoices.csv", INVOICE_ALIASES, "source", "month")}
    d.units = [{"unit": r["unit"], "code": r["code"], "month": month(r["month"]), "quantity": dec(r["quantity"]) or Decimal(0)}
               for r in read("units.csv", UNIT_ALIASES, "unit", "code", "month")]
    d.disputes = [{"ref": r["ref"], "code": r["code"], "month": month(r["month"]), "amount": cents(r["amount"]), "opened": parse_d(r["opened"]),
                   "closed": any(w in _norm(r["status"]) for w in ("closed", "solved", "resolved", "agreed", "cerrad")), "reason": r["reason"]}
                  for r in read("disputes.csv", DISPUTE_ALIASES, "ref")]
    return d
