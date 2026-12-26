"""The month, shared out. Every cost line goes to one place: a shared pool (a rule, split by a driver), the cost centre on
its tag, the one a rule gives it, or the list of money with no owner. Whatever happens, the parts add up to the total, to
the cent. Then the checks: money with no owner, splits that are not fair, invoices that do not match, and what changed for
each department, with its unit cost next to it. Then the question finance asks: is it ready to charge?"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from decimal import Decimal
from difflib import get_close_matches
from fnmatch import fnmatchcase

from .model import Centre, Data, Line, Rule, _norm, cents, month_before, parse_d

AREAS = {"owner": "Does every euro have an owner?", "split": "Is the split fair?", "numbers": "Do the numbers hold?", "change": "What changed for each department?"}
SEV = {"RED": 0, "AMBER": 1}


@dataclass
class Finding:
    code: str
    severity: str
    area: str
    subject: str
    text: str
    owner: str = ""
    due: datetime | None = None
    action: str = ""
    brief: str = ""


@dataclass
class Share:
    """One month shared out. Money in cents."""
    total: int = 0
    direct: dict = field(default_factory=lambda: defaultdict(int))      # (centre, source, what) -> cents
    shared: dict = field(default_factory=lambda: defaultdict(int))      # (centre, pool) -> cents
    pools: dict = field(default_factory=lambda: defaultdict(int))       # pool -> cents
    gaps: dict = field(default_factory=lambda: defaultdict(int))        # (why, code or pool, account, group) -> cents
    lines: list = field(default_factory=list)
    used: set = field(default_factory=set)

    def of(self, code: str) -> int:
        return sum(v for k, v in self.direct.items() if k[0] == code) + sum(v for k, v in self.shared.items() if k[0] == code)

    @property
    def unowned(self) -> int:
        return sum(self.gaps.values())


@dataclass
class Review:
    findings: list[Finding] = field(default_factory=list)
    statements: list[dict] = field(default_factory=list)
    detail: list[dict] = field(default_factory=list)
    lines: list[dict] = field(default_factory=list)
    unowned: list[dict] = field(default_factory=list)
    pools: list[dict] = field(default_factory=list)
    units: list[dict] = field(default_factory=list)
    invoices: list[dict] = field(default_factory=list)
    journal: list[dict] = field(default_factory=list)
    gates: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
    now: Share = field(default_factory=Share)
    before: Share = field(default_factory=Share)
    score: float = 0.0
    status: str = "GREEN"
    ready: bool = False
    unused: int = 0


def pl(n: float, word: str, plural: str | None = None) -> str:
    return f"{n:,g} {word if n == 1 else plural or word + 's'}"


def _list(xs, n: int = 6) -> str:
    xs = list(xs)
    return ", ".join(xs[:n]) + (f" and {len(xs) - n} more" if len(xs) > n else "")


def apportion(total: int, weights: list) -> list[int]:
    """Whole cents in proportion to the weights; what rounding leaves goes to the largest remainders, so the parts always add up."""
    ws = [Decimal(w) for w in weights]
    whole = sum(ws)
    if not ws or not whole:
        return [0] * len(ws)
    exact = [Decimal(total) * w / whole for w in ws]
    out = [int(x.to_integral_value(rounding="ROUND_FLOOR")) for x in exact]
    left = total - sum(out)
    for i in sorted(range(len(ws)), key=lambda i: (-(exact[i] - out[i]), i))[:left]:
        out[i] += 1
    return out


def matches(r: Rule, x: Line) -> bool:
    return all(any(fnmatchcase(_norm(v), _norm(p)) for p in pat.split("|")) for pat, v in ((r.account, x.account), (r.group, x.group), (r.service, x.service)))


def licence_lines(d: Data, m: str) -> list[Line]:
    """Each licence at its price, for the cost centre of the person who has it; the ones nobody has go to whoever can return them."""
    out = []
    for lic in (x for x in d.licences if x["month"] == m):
        given = 0
        for u in (u for u in d.users if u["month"] == m and _norm(u["product"]) == _norm(lic["product"])):
            given += u["users"]
            c = lic["price"] * u["users"]
            out.append(Line(m, lic["source"], "Licences", lic["product"], lic["product"], u["code"], c, c, "licence"))
        if lic["bought"] > given:
            c = lic["price"] * (lic["bought"] - given)
            out.append(Line(m, lic["source"], "Licences", lic["product"], f"{lic['product']} (nobody has it)", d.settings.it_centre, c, c, "unused"))
    return out


def valid_shares(d: Data, driver: str, centres: dict[str, Centre]) -> tuple[list, list]:
    """The shares of a driver that can be used, and the codes that cannot."""
    x = d.drivers.get(_norm(driver))
    good, bad = [], []
    for code, share in (x["shares"] if x else []):
        c = centres.get(_norm(code))
        (good if c and not c.closed and share > 0 else bad if share > 0 else []).append((c.code if c else code, share))
    return good, bad


def share_out(d: Data, m: str) -> Share:
    s, sh = d.settings, Share()
    centres = {_norm(c.code): c for c in d.centres}
    lines = [x for x in d.lines if x.month == m] + licence_lines(d, m)
    amount = [x.billed if s.basis == "billed" else x.effective for x in lines]
    sh.total = cents(sum(amount, Decimal(0)))
    where = []
    for x in lines:
        rule = next((r for r in d.rules if r.shared and x.kind == "cloud" and matches(r, x)), None)
        c = centres.get(_norm(x.code)) if x.code else None
        if not rule and not (c and not c.closed):
            rule = next((r for r in d.rules if not r.shared and x.kind == "cloud" and matches(r, x)), None)
        if rule:
            sh.used.add(rule.rule)
        if rule and rule.shared:
            where.append(("pool", rule.rule))
        elif c and not c.closed:
            where.append(("centre", c.code, "tag" if x.kind == "cloud" else "licence"))
        elif rule and (t := centres.get(_norm(rule.target))) and not t.closed:
            where.append(("centre", t.code, "rule"))
        else:
            why = "closed" if c or (rule and _norm(rule.target) in centres) else "unknown" if x.code else "none"
            where.append(("gap", why, x.code if why != "none" else ""))
    # cents: first the whole month over its lines, then every pool over its driver
    neg = min(amount, default=Decimal(0)) < 0
    parts = apportion(sh.total, amount) if not neg else _signed(sh.total, amount)
    for x, w, c in zip(lines, where, parts):
        if w[0] == "pool":
            sh.pools[w[1]] += c
        elif w[0] == "centre":
            sh.direct[(w[1], x.source, x.service if x.kind != "cloud" else x.group or x.service)] += c
        elif c:
            sh.gaps[(w[1], w[2], x.account, x.group)] += c
        if c:
            sh.lines.append({"source": x.source, "account": x.account, "group": x.group, "service": x.service, "code": x.code, "amount": f"{c / 100:.2f}",
                             "goes_to": w[1] if w[0] != "gap" else "", "how": {"pool": "shared", "gap": "no owner"}.get(w[0], w[-1])})
    for name, c in sh.pools.items():
        rule = next(r for r in d.rules if r.rule == name)
        good, _ = valid_shares(d, rule.target, centres)
        if not good:
            sh.gaps[("driver", name, "", "")] += c
            continue
        for (code, _), v in zip(good, apportion(c, [w for _, w in good])):
            sh.shared[(code, name)] += v
    return sh


def _signed(total: int, amount: list) -> list[int]:
    """The same with credits in the month: round each line, and give the difference to the largest."""
    out = [cents(a) for a in amount]
    left, step = total - sum(out), 1 if total >= sum(out) else -1
    order = sorted(range(len(out)), key=lambda i: -abs(amount[i]))
    for k in range(abs(left)):
        out[order[k % len(order)]] += step
    return out


def review(d: Data) -> Review:
    s, own = d.settings, d.settings.owners
    rv = Review()
    m, prev = s.month, month_before(s.month)
    if not any(x.month == m for x in d.lines):
        raise ValueError(f"costs.csv has no line for {m}: set «month» in settings.json")
    now, old = rv.now, rv.before = share_out(d, m), share_out(d, prev)
    today = s.review.date()
    off = {parse_d(x) for x in s.holidays}
    centres = {_norm(c.code): c for c in d.centres}
    live = [c for c in d.centres if not c.closed]
    cloud = [x for x in d.lines if x.month == m]

    def due(days: int) -> datetime:
        x = today + timedelta(days=days)
        while x.weekday() >= 5 or x in off:
            x += timedelta(days=1)
        return datetime.combine(x, time(17, 0))

    def add(code, sev, area, subject, text, owner, action, brief, days=None):
        rv.findings.append(Finding(code, sev, area, subject, text, owner, due(days if days is not None else 5 if sev == "RED" else 15), action, brief))

    def money(c: int) -> str:
        return f"{s.currency} {c / 100:,.0f}"

    def pct(c: int, of: int | None = None) -> float:
        of = now.total if of is None else of
        return round(100 * c / of, 1) if of else 0.0

    def nm(code: str) -> str:
        c = centres.get(_norm(code))
        return f"{c.name} ({c.code})" if c else code

    # --- does every euro have an owner?
    small, floor = [], int(s.min_amount * 100)
    codes = [c.code for c in live]
    grouped = defaultdict(int)
    for (why, code, account, group), c in now.gaps.items():
        if why != "driver":
            grouped[(why, code, "" if why != "none" else account, "" if why != "none" else group)] += c
    for (why, code, account, group), c in sorted(grouped.items(), key=lambda kv: -kv[1]):
        sev = "RED" if pct(c) >= s.gap_red else "AMBER"
        place = f"{group or 'no resource group'} ({account or 'no account'})"
        if c < floor:
            small.append((code or place, c))
        elif why == "none":
            add("NO-OWNER", sev, "owner", group or account, f"{money(c)} in {place} with no cost centre and no rule: {pct(c)} % of the month", own["finops"],
                "Ask who uses it; tag the resource group, or make it a shared pool with a driver", f"{group or account}, {money(c)}")
        elif why == "unknown":
            near = [x for x in codes if sorted(x.upper()) == sorted(code.upper())] or get_close_matches(code.upper(), [x.upper() for x in codes], 1, 0.75)
            where = sorted({x.group for x in cloud if _norm(x.code) == _norm(code)} - {""})
            add("UNKNOWN-CODE", sev, "owner", code, f"{money(c)} tagged {code}, which is not a cost centre: {_list(where)}" + (f". The closest is {nm(near[0])}" if near else ""),
                own["finops"], "Correct the tag, and only allow the codes on the list", f"{code}, {money(c)}")
        else:
            cc = centres.get(_norm(code))
            add("CLOSED-CENTRE", sev, "owner", code or "Rules", f"{money(c)} still goes to {cc.name + ' (' + cc.code + ')' if cc else 'a closed cost centre'}, which is closed: "
                + _list(sorted({x.group for x in cloud if _norm(x.code) == _norm(code)} - {""})), own["finops"],
                "Find who took it over, or switch it off", f"{cc.name if cc else 'a closed centre'}, {money(c)}")
    if small:
        add("SMALL-GAPS", "AMBER", "owner", "Small amounts", f"{money(sum(c for _, c in small))} in {pl(len(small), 'small gap')}: " + _list(x for x, _ in small), own["finops"],
            "Give them all to one place with a last rule, and look again when they grow", f"{pl(len(small), 'small gap')}, {money(sum(c for _, c in small))}", 25)
    nobody = [c for c in live if not c.manager and now.of(c.code)]
    if nobody:
        add("NO-MANAGER", "AMBER", "owner", "Cost centres", f"{pl(len(nobody), 'cost centre')} with cost and nobody to send it to: " + _list(f"{nm(c.code)}, {money(now.of(c.code))}"
            for c in nobody), own["finance"], "Ask finance who signs for it", f"{pl(len(nobody), 'cost centre')} with no manager", 10)

    # --- is the split fair?
    for r in (r for r in d.rules if r.shared):
        c = now.pools.get(r.rule, 0)
        x = d.drivers.get(_norm(r.target))
        good, bad = valid_shares(d, r.target, centres)
        if c and not good:
            add("NO-DRIVER", "RED" if pct(c) >= s.gap_red else "AMBER", "split", r.rule, f"{money(c)} of {r.rule} cannot be shared out: "
                + (f"there are no figures for «{r.target}»" if not x else f"no share of «{r.target}» is for an open cost centre"), own["platform"],
                f"Get «{r.target}» by department, even if the first one is an estimate", f"{r.rule}, {money(c)}")
            continue
        if not c or not x:
            continue
        if bad:
            tot = sum(w for _, w in good) + sum(w for _, w in bad)
            lost = sum(w for _, w in bad)
            add("DRIVER-CODE", "AMBER", "split", r.rule, f"«{x['name']}» still gives {100 * lost / tot:.1f} % of {r.rule} to {_list(nm(k) for k, _ in bad)}; "
                "the other departments are paying for it", own["platform"], "Move that share to whoever uses it today", f"{r.rule} counts {_list(k for k, _ in bad)}")
        if x["updated"] and (today - x["updated"]).days > s.driver_days:
            add("OLD-DRIVER", "AMBER", "split", r.rule, f"{r.rule} ({money(c)}) is split with «{x['name']}» from {x['updated']:%d %b %Y}, {(today - x['updated']).days} days old",
                own["platform"], "Refresh it, and put it in the calendar every quarter", f"{r.rule}, {(today - x['updated']).days} days old")
        if "people" in _norm(r.target) or "headcount" in _norm(r.target):
            has = {k for k, _ in good}
            out = [c2 for c2 in live if c2.people and c2.code not in has]
            if out:
                add("LEFT-OUT", "AMBER", "split", r.rule, f"{_list(f'{nm(c2.code)}, {c2.people:g} people' for c2 in out)} pay nothing of {r.rule} ({money(c)})", own["platform"],
                    "Add them to the driver, and tell them before the statement does", f"{_list(c2.name for c2 in out)} left out of {r.rule}")
    pool = sum(now.pools.values())
    if pct(pool) > s.shared_pct:
        add("MOSTLY-SHARED", "AMBER", "split", "Shared pools", f"{pct(pool)} % of the month is split by a driver, over the {s.shared_pct:g} % agreed: departments cannot act on it",
            own["finops"], "Take out of the pools what can be tagged", f"{pct(pool)} % shared", 25)
    idle = [r.rule for r in d.rules if r.rule not in now.used and r.rule not in old.used]
    if idle:
        add("RULE-UNUSED", "AMBER", "split", "Rules", f"{pl(len(idle), 'rule')} found nothing in two months: {_list(idle)}", own["finops"],
            "Delete it, or check the name it looks for: a renamed resource group ends with no owner", f"{pl(len(idle), 'rule')} with nothing", 25)

    # --- do the numbers hold?
    billed = defaultdict(lambda: Decimal(0))
    src = {}
    for x in cloud + licence_lines(d, m):
        billed[_norm(x.source)] += x.billed
        src[_norm(x.source)] = x.source
    for k in sorted(set(billed) | {a for a, b in d.invoices if b == m}):
        inv, ours = d.invoices.get((k, m)), cents(billed.get(k, Decimal(0)))
        diff = None if inv is None else ours - inv
        ok = diff is not None and abs(diff) <= abs(inv) * s.invoice_pct / 100
        rv.invoices.append({"source": src.get(k, k), "month": m, "our_figure": f"{ours / 100:.2f}", "invoice": "" if inv is None else f"{inv / 100:.2f}",
                            "difference": "" if diff is None else f"{diff / 100:.2f}", "matches": "no invoice" if inv is None else "yes" if ok else "no"})
        if inv is None and d.invoices:
            add("NO-INVOICE", "AMBER", "numbers", src.get(k, k), f"No {m} invoice for {src.get(k, k)}, {money(ours)}", own["finance"], "Ask for it before the month is closed",
                f"{src.get(k, k)} with no invoice", 10)
        elif diff is not None and not ok:
            add("DIFFERS", "RED", "numbers", src.get(k, k), f"The {src.get(k, k)} invoice is {money(inv)} and our figure {money(ours)}: {money(abs(diff))} {'more' if diff > 0 else 'less'} "
                f"than was billed ({abs(100 * diff / inv) if inv else 100:.1f} %)", own["licences"] if any(_norm(x["source"]) == k for x in d.licences) else own["finops"],
                "Find the difference before anything is charged: what is missing here is paid by nobody", f"{src.get(k, k)}, {money(abs(diff))}")
    rv.unused = 0
    for lic in (x for x in d.licences if x["month"] == m):
        given = sum(u["users"] for u in d.users if u["month"] == m and _norm(u["product"]) == _norm(lic["product"]))
        spare = lic["bought"] - given
        if spare > 0:
            rv.unused += cents(lic["price"] * spare)
        if spare < 0:
            add("TOO-MANY", "AMBER", "numbers", lic["product"], f"{given} people have {lic['product']} and {lic['bought']} were bought", own["licences"], "Correct the count, or buy the rest",
                f"{lic['product']}, {-spare} over", 10)
        elif lic["bought"] and 100 * spare / lic["bought"] > s.unused_pct and cents(lic["price"] * spare) >= floor:
            add("UNUSED-LICENCES", "AMBER", "numbers", lic["product"], f"{spare} of {lic['bought']} {lic['product']} licences have nobody, {money(cents(lic['price'] * spare))} a month"
                + (f", charged to {nm(s.it_centre)}" if s.it_centre else ""), own["licences"], "Return them at the renewal, or hand them out before buying more",
                f"{lic['product']}, {money(cents(lic['price'] * spare))}")
    late = [x for x in d.disputes if not x["closed"] and x["opened"] and (today - x["opened"]).days > s.dispute_days]
    for x in sorted(late, key=lambda x: x["opened"]):
        add("OLD-DISPUTE", "AMBER", "numbers", x["ref"], f"{nm(x['code'])} disputed {money(x['amount'])} of {x['month']} {(today - x['opened']).days} days ago and has no answer: {x['reason']}",
            own["finops"], "Answer with the lines, or correct the next statement", f"{x['ref']}, {money(x['amount'])}", 5)

    # --- what changed for each department?
    qty = {(_norm(u["code"]), u["month"], u["unit"]): u["quantity"] for u in d.units}
    unit_of = {}
    for (k, um, unit), q in sorted(qty.items()):
        if um != m or k not in centres or q <= 0:
            continue
        c = centres[k].code
        a, q0 = Decimal(now.of(c)) / 100 / q, qty.get((k, prev, unit), Decimal(0))
        b = Decimal(old.of(c)) / 100 / q0 if q0 > 0 and old.of(c) else None
        ch = float(round(100 * (a / b - 1), 1)) if b else None
        unit_of[c] = (unit, a, b, ch, q, q0)
        rv.units.append({"code": c, "department": centres[k].name, "unit": unit, "quantity": f"{q:f}", "unit_cost": f"{a:.3f}", "previous_quantity": f"{q0:f}" if q0 else "",
                         "previous_unit_cost": f"{b:.3f}" if b else "", "change_pct": "" if ch is None else f"{ch:+.1f}"})
        if ch is not None and ch > s.unit_pct:
            add("UNIT-UP", "AMBER", "change", c, f"Each {unit} costs {nm(c)} {s.currency} {a:.2f} of IT, {ch:.0f} % more than in {prev}", centres[k].manager or own["finops"],
                "Look at what grew and did not bring more of them", f"{centres[k].name}, {ch:+.0f} % for each {unit}")

    def items(sh: Share, code: str) -> dict:
        out = defaultdict(int)
        for (c, source, what), v in sh.direct.items():
            if c == code:
                out[what] += v
        for (c, p), v in sh.shared.items():
            if c == code:
                out[f"{p} (shared)"] += v
        return out

    for c in live:
        a, b = now.of(c.code), old.of(c.code)
        over = a - c.budget if c.budget else 0
        note = ""
        if c.code in unit_of and unit_of[c.code][3] is not None:
            unit, ua, ub, ch, q, q0 = unit_of[c.code]
            note = f"; but with {q:,f} against {q0:,f} in {prev}, each {unit} costs {s.currency} {ua:.2f} instead of {ub:.2f}" if ch < 0 else ""
        jump = b and a - b >= floor and 100 * (a - b) / b > s.jump_pct
        if over > floor and c.budget:
            p = 100 * over / c.budget
            add("OVER-BUDGET", "RED" if p > s.over_red and not note else "AMBER", "change", c.code, f"{nm(c.code)} spent {money(a)}, {p:.0f} % over its {money(c.budget)}{note}",
                c.manager or own["finops"], "Agree with the manager: act on it, or change the budget", f"{c.name}, {p:.0f} % over")
        if jump:
            x, y = items(now, c.code), items(old, c.code)
            top = max(x, key=lambda k: x[k] - y.get(k, 0))
            add("JUMP", "AMBER", "change", c.code, f"{nm(c.code)} goes from {money(b)} to {money(a)} (+{100 * (a - b) / b:.0f} %); {top} explains {money(x[top] - y.get(top, 0))} of it",
                c.manager or own["finops"], "Tell the manager before the statement does", f"{c.name}, +{100 * (a - b) / b:.0f} %", 5)

    # --- is it ready to charge?
    rv.score = pct(now.total - now.unowned)
    f = {x.code for x in rv.findings}
    drivers = [x.subject for x in rv.findings if x.code in {"NO-DRIVER", "OLD-DRIVER", "DRIVER-CODE", "LEFT-OUT"}]
    wrong = [x["source"] for x in rv.invoices if x["matches"] != "yes"]
    rv.gates = [{"gate": g, "ok": ok, "detail": t} for g, ok, t in (
        (f"At least {s.owner_target:g} % of the month has an owner", rv.score >= s.owner_target, f"{rv.score} %"),
        ("Every invoice matches", bool(d.invoices) and not wrong, "No invoices to compare with" if not d.invoices else f"To check: {_list(wrong)}" if wrong else "All of them"),
        ("Every split uses current figures", not drivers, f"To check: {_list(dict.fromkeys(drivers))}" if drivers else "All of them"),
        ("No dispute waiting for an answer", not late, f"{pl(len(late), 'dispute')} over {s.dispute_days} days" if late else "None"),
        ("Every department has somebody who signs", not nobody, _list(nm(c.code) for c in nobody) if nobody else "All of them"))]
    rv.ready = all(g["ok"] for g in rv.gates)

    # --- tables
    for c in sorted(live, key=lambda c: -now.of(c.code)):
        a, b = now.of(c.code), old.of(c.code)
        part = defaultdict(int)
        lic = {x["source"] for x in d.licences}
        for (k, source, what), v in now.direct.items():
            if k == c.code:
                part["licences" if source in lic else "direct"] += v
        sh = sum(v for (k, _), v in now.shared.items() if k == c.code)
        rv.statements.append({"code": c.code, "department": c.name, "manager": c.manager, "direct": f"{part['direct'] / 100:.2f}", "licences": f"{part['licences'] / 100:.2f}",
                              "shared": f"{sh / 100:.2f}", "total": f"{a / 100:.2f}", "previous": f"{b / 100:.2f}", "change_pct": f"{100 * (a - b) / b:+.1f}" if b else "",
                              "budget": "" if c.budget is None else f"{c.budget / 100:.2f}", "budget_pct": round(100 * a / c.budget, 1) if c.budget else None,
                              "per_person": f"{a / 100 / c.people:.2f}" if c.people else ""})
        x, y = items(now, c.code), items(old, c.code)
        for k in sorted(set(x) | set(y), key=lambda k: (-x.get(k, 0), k)):
            if x.get(k, 0) or y.get(k, 0):
                rv.detail.append({"code": c.code, "department": c.name, "what": k, "amount": f"{x.get(k, 0) / 100:.2f}", "previous": f"{y.get(k, 0) / 100:.2f}"})
        if a:
            rv.journal.append({"month": m, "cost_centre": c.code, "department": c.name, "debit": f"{a / 100:.2f}", "credit": "", "text": f"IT services {m}"})
    kept = sum(cents(x["debit"]) for x in rv.journal)
    rv.journal.append({"month": m, "cost_centre": s.it_centre or "IT", "department": "IT recharge", "debit": "", "credit": f"{kept / 100:.2f}", "text": f"IT services {m} charged out"})
    rv.lines = sorted(now.lines, key=lambda x: (x["goes_to"] == "", x["how"], x["goes_to"], x["source"], x["account"], x["group"], x["service"]))
    why = {"none": "no cost centre and no rule", "unknown": "code not on the list", "closed": "closed cost centre", "driver": "shared pool with no driver"}
    rv.unowned = [{"amount": f"{c / 100:.2f}", "pct": pct(c), "why": why[k[0]], "code_or_pool": k[1], "account": k[2], "group": k[3]}
                  for k, c in sorted(now.gaps.items(), key=lambda kv: (-kv[1], kv[0])) if c]
    for r in (r for r in d.rules if r.shared and now.pools.get(r.rule)):
        x = d.drivers.get(_norm(r.target))
        to = sorted(((v, k[0]) for k, v in now.shared.items() if k[1] == r.rule), reverse=True)
        rv.pools.append({"pool": r.rule, "amount": f"{now.pools[r.rule] / 100:.2f}", "previous": f"{old.pools.get(r.rule, 0) / 100:.2f}", "driver": r.target,
                         "driver_date": f"{x['updated']:%Y-%m-%d}" if x and x["updated"] else "", "departments": len(to),
                         "largest": f"{centres[_norm(to[0][1])].name}, {100 * to[0][0] / now.pools[r.rule]:.0f} %" if to else "nobody"})

    def fs(*codes_):
        return [x for x in rv.findings if x.code in codes_]

    def decide(t, found, owner_, days_):
        if found:
            rv.decisions.append({"decision": t, "detail": "; ".join(dict.fromkeys(x.brief for x in found)), "owner": owner_, "due": due(days_)})
    decide("Give an owner to the money that has none", fs("NO-OWNER", "UNKNOWN-CODE", "CLOSED-CENTRE"), own["finops"], 10)
    decide("Agree how the shared services are split", fs("NO-DRIVER", "DRIVER-CODE", "OLD-DRIVER", "LEFT-OUT", "MOSTLY-SHARED"), own["platform"], 15)
    decide("Close the difference with the invoice", fs("DIFFERS", "NO-INVOICE", "TOO-MANY"), own["finance"], 5)
    decide("Talk to the departments before the statement does", fs("OVER-BUDGET", "JUMP", "UNIT-UP", "OLD-DISPUTE"), own["finops"], 5)
    decide("Return or hand out the licences nobody has", fs("UNUSED-LICENCES"), own["licences"], 20)
    missing = [g for g in rv.gates if not g["ok"]]
    rv.decisions.append({"decision": "Start charging" if rv.ready else "Keep showing it, and do not charge yet", "owner": own["finance"], "due": due(15),
                         "detail": "The five conditions are met" if rv.ready else f"{pl(len(missing), 'condition')} of {len(rv.gates)} missing: "
                         + "; ".join(g["gate"][0].lower() + g["gate"][1:] for g in missing)})
    red = "RED" in {x.severity for x in rv.findings}
    rv.status = "RED" if red else "AMBER" if f or rv.score < s.owner_target else "GREEN"
    rv.findings.sort(key=lambda x: (SEV[x.severity], list(AREAS).index(x.area)))
    return rv


def summary(d: Data, rv: Review) -> dict:
    sev = [x.severity for x in rv.findings]
    return {"status": rv.status, "score": rv.score, "previous": round(100 * (rv.before.total - rv.before.unowned) / rv.before.total, 1) if rv.before.total else None, "month": d.settings.month, "total": rv.now.total, "previous_total": rv.before.total,
            "owned": rv.now.total - rv.now.unowned, "unowned": rv.now.unowned, "shared": sum(rv.now.pools.values()), "pools": len(rv.pools), "departments": len(rv.statements),
            "unused": rv.unused, "gates_ok": sum(g["ok"] for g in rv.gates), "gates": len(rv.gates), "ready": rv.ready,
            "over": sum(1 for x in rv.findings if x.code == "OVER-BUDGET"), "red": sev.count("RED"), "amber": sev.count("AMBER"), "decisions": len(rv.decisions)}
