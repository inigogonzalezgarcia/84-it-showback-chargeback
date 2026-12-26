import csv
import gzip
import importlib.util
import json
from decimal import Decimal
from pathlib import Path

import pytest

from costshare import simulate
from costshare.checks import apportion, review, share_out
from costshare.cli import OUTPUTS, main, run
from costshare.model import cents, dec, load, month, month_before

COST = ["Month", "Source", "Account", "Group", "Service", "CostCentre", "BilledCost", "EffectiveCost"]


def _csv(path: Path, head: list[str], rows) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(head)
        w.writerows(rows)


def cost(group="rg-a", code="C1", billed="1000", eff=None, m="2026-11", service="VM", account="prod", source="Azure"):
    return (m, source, account, group, service, code, billed, billed if eff is None else eff)


def write(folder: Path, costs=None, centres=None, rules=(), drivers=(), settings=None, **files) -> Path:
    _csv(folder / "costs.csv", COST, costs or [cost()])
    _csv(folder / "centres.csv", ["CostCentre", "Name", "Manager", "Status", "People", "MonthlyBudget"],
         centres or [("C1", "Sales", "Ana", "Open", 10, ""), ("C2", "Shop", "Luis", "Open", 5, ""), ("C9", "Old", "", "Closed", 0, "")])
    if rules:
        _csv(folder / "rules.csv", ["Rule", "Account", "Group", "Service", "Method", "Target"], rules)
    if drivers:
        _csv(folder / "drivers.csv", ["Driver", "CostCentre", "Share", "Updated"], drivers)
    heads = {"licences": ["Product", "Source", "UnitPrice", "Month", "Purchased"], "users": ["Product", "Month", "CostCentre", "Users"], "invoices": ["Source", "Month", "Amount"],
             "units": ["Unit", "CostCentre", "Month", "Quantity"], "disputes": ["Reference", "CostCentre", "Month", "Amount", "Opened", "Status", "Reason"]}
    for k, rows in files.items():
        _csv(folder / ("licence-users.csv" if k == "users" else f"{k}.csv"), heads[k], rows)
    (folder / "settings.json").write_text(json.dumps({"review": "2026-12-22 09:00"} | (settings or {})), encoding="utf-8")
    return folder


def by(rv) -> dict:
    return {f.code: f for f in rv.findings}


NET = ("Network", "platform", "rg-net", "*", "shared", "People")


def test_parsing():
    assert [str(dec(x)) for x in ("1234.56", "1,234.56", "1.234,56", "1234,56", "EUR 12", "1.2e-05", "1,234")] == ["1234.56", "1234.56", "1234.56", "1234.56", "12", "0.000012", "1234"]
    assert dec("") is None and cents("0.005") == 1 and cents("-2.345") == -235
    assert month("11/2026") == month("2026-11-01T00:00Z") == month("2026-11-01T00:00:00Z") == "2026-11" and month_before("2026-01") == "2025-12"


def test_the_parts_always_add_up():
    assert apportion(100, [1, 1, 1]) == [34, 33, 33] and sum(apportion(-100, [1, 1, 1])) == -100
    assert apportion(5, []) == [] and apportion(5, [0, 0]) == [0, 0]
    for total in range(0, 400, 7):
        assert sum(apportion(total, [3, "0.7", 11, "1.31", 0])) == total


def test_a_clean_month_is_ready_to_charge(tmp_path):
    rv = review(load(write(tmp_path, [cost(), cost("rg-net", "C1", "300", account="platform")], rules=[NET], drivers=[("People", "C1", 10, "2026-12-01"), ("People", "C2", 5, "2026-12-01")],
                           invoices=[("Azure", "2026-11", "1300")])))
    assert (rv.status, rv.score, rv.ready, rv.findings) == ("GREEN", 100.0, True, [])
    assert {x["code"]: x["total"] for x in rv.statements} == {"C1": "1200.00", "C2": "100.00"}
    assert [x["decision"] for x in rv.decisions] == ["Start charging"]
    assert rv.journal[-1]["credit"] == "1300.00" and sum(Decimal(x["debit"]) for x in rv.journal if x["debit"]) == 1300


def test_a_shared_rule_wins_over_the_tag_and_the_tag_over_a_direct_rule(tmp_path):
    d = load(write(tmp_path, [cost("rg-net", "C1", "90", account="platform"), cost("rg-b", "C2", "50"), cost("rg-b", "", "7")], rules=[NET, ("B", "*", "rg-*", "*", "direct", "C1")],
                   drivers=[("People", "C2", 1, "2026-12-01")]))
    now = share_out(d, "2026-11")
    assert (now.of("C2"), now.of("C1"), now.unowned, now.total) == (14000, 700, 0, 14700)


def test_money_with_no_owner(tmp_path):
    rv = review(load(write(tmp_path, [cost(), cost("rg-lake", "", "400"), cost("rg-x", "2C", "300"), cost("rg-y", "C9", "260"), cost("rg-z", "", "3")])))
    f = by(rv)
    assert f["NO-OWNER"].severity == "RED" and "20.4 %" in f["NO-OWNER"].text and f["NO-OWNER"].subject == "rg-lake"
    assert "The closest is Shop (C2)" in f["UNKNOWN-CODE"].text and "Old (C9)" in f["CLOSED-CENTRE"].text and "rg-z" in f["SMALL-GAPS"].text
    assert rv.score == 50.9 and not rv.ready and sum(Decimal(x["amount"]) for x in rv.unowned) == 963


def test_drivers(tmp_path):
    costs = [cost("rg-net", "", "900", account="platform"), cost("rg-bak", "", "500", account="platform")]
    rv = review(load(write(tmp_path, costs, rules=[NET, ("Backup", "*", "rg-bak", "*", "shared", "GB"), ("Gone", "*", "rg-gone", "*", "direct", "C1")],
                           drivers=[("People", "C1", 10, "2026-01-01"), ("People", "C9", 10, "2026-12-01")])))
    f = by(rv)
    assert {"NO-DRIVER", "OLD-DRIVER", "DRIVER-CODE", "LEFT-OUT", "RULE-UNUSED", "MOSTLY-SHARED"} <= set(f)
    assert "50.0 %" in f["DRIVER-CODE"].text and "Shop (C2), 5 people" in f["LEFT-OUT"].text and "355 days" in f["OLD-DRIVER"].text
    assert rv.now.of("C1") == 90000 and rv.unowned[0]["why"] == "shared pool with no driver"


def test_invoices_are_compared_with_what_was_billed(tmp_path):
    costs = [cost("rg-a", "C1", "0", "800"), cost("", "", "840", "0", service="Reservations")]
    rv = review(load(write(tmp_path, costs, invoices=[("Azure", "2026-11", "840"), ("Other", "2026-11", "50")])))
    assert rv.now.total == 80000 and [x["matches"] for x in rv.invoices] == ["yes", "no"] and by(rv)["DIFFERS"].subject == "other"
    billed = review(load(write(tmp_path, costs, settings={"basis": "billed"})))
    assert billed.now.total == 84000 and billed.now.unowned == 84000
    with pytest.raises(ValueError):
        load(write(tmp_path, settings={"basis": "list"}))


def test_licences_follow_the_people_and_the_rest_goes_to_it(tmp_path):
    f = {"licences": [("E3", "M365", "34.40", "2026-11", 30), ("F3", "M365", "7.10", "2026-11", 10)], "users": [("E3", "2026-11", "C1", 12), ("E3", "2026-11", "C2", 8), ("F3", "2026-11", "C1", 11)]}
    rv = review(load(write(tmp_path, settings={"it_centre": "C2"}, **f)))
    assert rv.now.of("C1") == 100000 + 41280 + 7810 and rv.now.of("C2") == 18 * 3440 and rv.unused == 34400
    assert "10 of 30 E3" in by(rv)["UNUSED-LICENCES"].text and "11 people have F3 and 10" in by(rv)["TOO-MANY"].text


def test_budget_jump_and_unit_cost(tmp_path):
    cc = [("C1", "Sales", "Ana", "Open", 10, 1000), ("C2", "Shop", "Luis", "Open", 5, 1000)]
    costs = [cost(m="2026-10"), cost(billed="1500"), cost("rg-s", "C2", "1000", m="2026-10"), cost("rg-s", "C2", "1500")]
    rv = review(load(write(tmp_path, costs, cc, units=[("order", "C1", "2026-10", 100), ("order", "C1", "2026-11", 300), ("visit", "C2", "2026-10", 100), ("visit", "C2", "2026-11", 100)])))
    over = {f.subject: f for f in rv.findings if f.code == "OVER-BUDGET"}
    assert over["C1"].severity == "AMBER" and "each order costs EUR 5.00 instead of 10.00" in over["C1"].text and over["C2"].severity == "RED"
    assert {f.subject for f in rv.findings if f.code == "UNIT-UP"} == {"C2"} and {f.subject for f in rv.findings if f.code == "JUMP"} == {"C1", "C2"}


def test_disputes_and_managers(tmp_path):
    cc = [("C1", "Sales", "", "Open", 10, "")]
    q = [("D1", "C1", "2026-10", 50, "2026-11-01", "Open", "Not ours"), ("D2", "C1", "2026-10", 50, "2026-11-01", "Agreed", ""), ("D3", "C1", "2026-11", 5, "2026-12-15", "Open", "")]
    rv = review(load(write(tmp_path, centres=cc, disputes=q)))
    assert [f.subject for f in rv.findings if f.code == "OLD-DISPUTE"] == ["D1"] and "NO-MANAGER" in by(rv)
    assert [g["ok"] for g in rv.gates] == [True, False, True, False, False]


def test_credits(tmp_path):
    rv = review(load(write(tmp_path, [cost(billed="100.005"), cost("rg-b", "C2", "-30.333"), cost("rg-c", "C2", "10.111")])))
    assert rv.now.total == 7978 == rv.now.of("C1") + rv.now.of("C2")


def test_other_column_names_and_missing_files(tmp_path):
    (tmp_path / "costs.csv").write_text("BillingPeriodStart;SubscriptionName;ResourceGroup;MeterCategory;Cost center;Cost\n2026-11-01;prod;rg;VM;c1;1.234,50\n", encoding="utf-16")
    with pytest.raises(FileNotFoundError):
        load(tmp_path)
    (tmp_path / "centres.csv").write_text("Code,Department\nC1,Sales\n", encoding="utf-8")
    (tmp_path / "settings.json").write_text('{"month": "11/2026"}', encoding="utf-8")
    assert review(load(tmp_path)).now.of("C1") == 123450


def test_focus_converter(tmp_path):
    spec = importlib.util.spec_from_file_location("focus", Path(__file__).parents[1] / "scripts" / "focus_to_costs.py")
    fo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fo)
    head = ["BilledCost", "EffectiveCost", "BillingPeriodStart", "BillingCurrency", "ServiceName", "ProviderName", "SubAccountName", "x_ResourceGroupName", "ResourceId", "Tags", "x_CostCenter"]
    a = [("0.1", "0.1", "2026-11-01T00:00:00Z", "EUR", "VM", "Microsoft", "prod", "RG-A", "", '{"costcentre":"C1"}', ""), ("0.2", "0.2", "2026-11-01T00:00Z", "EUR", "VM", "Microsoft", "prod", "rg-a", "", '"CostCentre":"C1"', ""),
         ("5", "0", "2026-11-01T00:00:00Z", "EUR", "Reservations", "Microsoft", "", "", "", "", "C7"), ("0", "0", "2026-11-01T00:00:00Z", "EUR", "Free", "Microsoft", "prod", "rg-a", "", "", "")]
    b = [("1e-05", "0.00001", "2026-11-01T00:00:00Z", "EUR", "DNS", "Microsoft", "prod", "", "/subscriptions/1/resourceGroups/rg-dns/x", "not json", "")]
    _csv(tmp_path / "p1.csv", head, a)
    with gzip.open(tmp_path / "p2.csv.gz", "wt", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows([head, *b])
    assert fo.main([str(tmp_path / "p1.csv"), str(tmp_path / "p2.csv.gz"), "--source", "Azure", "--out", str(tmp_path / "o" / "costs.csv")]) == 0
    rows = list(csv.reader(open(tmp_path / "o" / "costs.csv", encoding="utf-8")))[1:]
    assert ["2026-11", "Azure", "prod", "rg-a", "VM", "C1", "0.3", "0.3"] in rows and ["2026-11", "Azure", "", "", "Reservations", "C7", "5", "0"] in rows and len(rows) == 3
    assert any(r[3] == "rg-dns" and r[5] == "" for r in rows)
    _csv(tmp_path / "bad.csv", ["Cost"], [("1",)])
    with pytest.raises(SystemExit):
        fo.main([str(tmp_path / "bad.csv")])


def test_demo_end_to_end(tmp_path):
    simulate.write(tmp_path / "data")
    sm = run(tmp_path / "data", tmp_path / "out")
    assert (sm["status"], sm["score"], sm["previous"], sm["total"], sm["unowned"], sm["shared"]) == ("RED", 81.7, 81.4, 7051705, 1288930, 1327170)
    assert (sm["gates_ok"], sm["ready"], sm["red"], sm["amber"], sm["decisions"], sm["departments"]) == (1, False, 2, 16, 6, 12)
    for f in ("report.html", "statement-pack.md", "findings.csv", "actions.csv", "journal-draft.csv", *OUTPUTS):
        assert (tmp_path / "out" / f).stat().st_size > 100
    assert len(list((tmp_path / "out" / "statements").glob("*.md"))) == 12 and not (tmp_path / "out" / "journal.csv").exists()
    given = sum(cents(r["total"]) for r in csv.DictReader(open(tmp_path / "out" / "departments.csv", encoding="utf-8")))
    assert given + sm["unowned"] == sm["total"] == sum(cents(r["amount"]) for r in csv.DictReader(open(tmp_path / "out" / "lines.csv", encoding="utf-8")))
    assert main(["share", str(tmp_path / "data"), "--out", str(tmp_path / "o2")]) == 0
    assert main(["share", str(tmp_path / "missing")]) == 2


def test_demo_is_deterministic(tmp_path):
    simulate.write(tmp_path / "a")
    simulate.write(tmp_path / "b")
    files = sorted(f.name for f in (tmp_path / "a").iterdir())
    assert len(files) == 10 and all((tmp_path / "a" / f).read_bytes() == (tmp_path / "b" / f).read_bytes() for f in files)
