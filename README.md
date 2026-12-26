# IT Showback & Chargeback

Finance asks for it every year: charge each department for the IT it uses. Then the first statement goes out, and the
answer is "that is not ours". This tool shares out a month of cloud and licence cost by cost centre, and says whether the
figures are good enough to charge anybody. It answers:

- **Does every euro have an owner?** Resource groups with no tag and no rule, tags with a code that does not exist, and money that still goes to departments that have closed.
- **Is the split fair?** Shared services with no figures to split them, figures from June, a department that closed still counted, and one that opened and pays nothing.
- **Do the numbers hold?** Each source against its invoice, licences paid that nobody has, and disputes with no answer.
- **What changed for each department?** Over budget, jumps and what explains them, with the **unit cost** next to it: what each order, booking or pass costs in IT.
- **Is it ready to charge?** Five conditions. Until the five are met, the file for finance is called `journal-draft.csv`.

The departments and the money with no owner always add up to the total, to the cent.

Python 3.10+, standard library only. It runs with fictional demo data out of the box. A converter reads the
[FOCUS](https://focus.finops.org/) export of Azure and other clouds ([docs/focus-export.md](docs/focus-export.md)).

It sits next to [43-azure-cost-rightsizing](https://github.com/inigogonzalezgarcia/43-azure-cost-rightsizing), which looks
for what can be saved, [50-saas-licence-spend-review](https://github.com/inigogonzalezgarcia/50-saas-licence-spend-review),
for the licences, and [01-finops-cloud-cost-dashboard](https://github.com/inigogonzalezgarcia/01-finops-cloud-cost-dashboard),
to follow the cost day by day.

![Report generated from the demo data](docs/report.webp)

## Why

Showback is telling a department what it uses. Chargeback is taking it from its budget. The arithmetic is the same, and
what changes is how much a mistake costs. The usual ones:

- the data platform everybody uses has no owner, so its cost disappears into a line called "other";
- the network is split by people, with a list from before the last reorganisation;
- two digits of a cost centre are the wrong way round, and nobody sees it for months;
- the total sent to the departments is not the total of the invoice, and finance finds it first;
- a department gets a warning for spending more, in the month it sold three times as much.

The rules are in `costshare/checks.py`, and the limits in `settings.json`.

## What it checks

| Area | Code | Finding | Severity |
|---|---|---|---|
| Does every euro have an owner? | NO-OWNER | No cost centre on the tag and no rule | RED from 5 % of the month |
| Does every euro have an owner? | UNKNOWN-CODE | A tag with a code that is not on the list, with the closest one that is | RED from 5 % |
| Does every euro have an owner? | CLOSED-CENTRE | It still goes to a closed cost centre | RED from 5 % |
| Does every euro have an owner? | SMALL-GAPS | The small ones, together | AMBER |
| Does every euro have an owner? | NO-MANAGER | A department with cost and nobody to send it to | AMBER |
| Is the split fair? | NO-DRIVER | A shared pool with no figures to split it | RED from 5 % |
| Is the split fair? | DRIVER-CODE | The figures still count a closed or unknown department | AMBER |
| Is the split fair? | OLD-DRIVER | Figures more than 90 days old | AMBER |
| Is the split fair? | LEFT-OUT | A department with people that is not in a split by people | AMBER |
| Is the split fair? | MOSTLY-SHARED | Over 40 % of the month is split by drivers | AMBER |
| Is the split fair? | RULE-UNUSED | A rule that has found nothing in two months | AMBER |
| Do the numbers hold? | DIFFERS | More than 0.5 % away from the invoice | RED |
| Do the numbers hold? | NO-INVOICE | A source with no invoice for the month | AMBER |
| Do the numbers hold? | UNUSED-LICENCES | More than 5 % of the licences with nobody | AMBER |
| Do the numbers hold? | TOO-MANY | More people than licences | AMBER |
| Do the numbers hold? | OLD-DISPUTE | A dispute with no answer after 30 days | AMBER |
| What changed for each department? | OVER-BUDGET | Over the monthly budget | RED over 20 %, unless each unit costs less |
| What changed for each department? | JUMP | 25 % more than the month before, and the line that explains it | AMBER |
| What changed for each department? | UNIT-UP | Each unit costs 10 % more than the month before | AMBER |

The limits are this tool's example of an organisation's own, not a standard.
[docs/data-format.md](docs/data-format.md) has every column, setting and calculation.

## Outputs

| File | What |
|---|---|
| `report.html` | Score, the five conditions, decisions, departments, unit costs, every finding, the shared pools, the money with no owner and the invoices |
| `statement-pack.md` | One page for the meeting with finance |
| `statements/` | A page for each department: its lines, how the shared parts are split and how to disagree |
| `departments.csv` | Direct, licences, shared, total, month before, budget and cost for each person |
| `lines.csv` | Every line of the month, and where it went |
| `no-owner.csv`, `pools.csv`, `unit-costs.csv`, `invoice-check.csv` | The money with no owner, the splits, the unit costs and the comparison with the invoices |
| `journal.csv` or `journal-draft.csv` | The entries for finance, a draft until the five conditions are met |
| `findings.csv`, `actions.csv` | Every finding with severity, owner and due date; the same as actions with a reference and a done column |

## Try it

```bash
git clone https://github.com/inigogonzalezgarcia/84-it-showback-chargeback.git
cd 84-it-showback-chargeback
python -m costshare demo
```

Open `output/report.html`, `output/statement-pack.md` and `output/statements/CC-210.md`.

### The demo data

The demo is a made-up group with ski resorts, hotels and shops, Alpine Ski House, that wants to start charging its
departments in January. It shares out November 2026, EUR 70,517.05 of Azure, Microsoft 365 and its service desk, among 12
departments, and reviews it on Tuesday 22 December 2026.

Everything is fictional: the company, the prices and the figures. The problems are placed on purpose:

- **The data platform:** EUR 7,558 in a resource group with no tag and no rule, 10.7 % of the month.
- **Equipment hire:** its application is tagged CC-230 instead of CC-320, so EUR 1,244 reach nobody.
- **Backup:** EUR 3,088 that nobody can split, because there are no figures of protected data by department.
- **Kubernetes:** split with figures from June, which still count a department that has closed.
- **Microsoft 365:** the invoice is EUR 1,420 higher than the licence list. Something is bought that is not on the list.
- **Ticketing:** 20 % over its budget. It sold 38,900 season passes against 14,200 the month before, and each one cost EUR 0.32 of IT instead of 0.62.
- **Hotels:** 15 % under its budget, and each booking costs 12 % more.

The result: **RED**; 81.7 % of the month with an owner, 0.3 points up on October with the same rules, EUR 12,889 with none, 2
red and 16 amber findings, 6 decisions, and one of the five conditions met: not ready to charge.

## Use it with your own data

1. Export two months of cost in FOCUS format, and convert them:
   ```bash
   python scripts/focus_to_costs.py download/*.csv.gz --tag CostCentre --source Azure --out data/costs.csv
   ```
   With another tool, export the same columns in CSV.
2. Ask finance for `centres.csv`: the codes, the names, who signs and the budget. With these two files you can already run it.
3. Add the rest as you get it: the rules, the drivers, the licences, the invoices and what each department sells.
   ```bash
   python -m costshare share data/
   ```

[docs/showback-runbook.md](docs/showback-runbook.md) has the monthly cycle and what to do with each finding.

The files describe your costs and your organisation. Keep them inside it:

- real files at the top level (`costs*.csv`, `centres*.csv`, `rules*.csv`, `drivers*.csv`, `licences*.csv`, `licence-users*.csv`, `invoices*.csv`, `units*.csv`, `disputes*.csv`, `settings.json`, `data/`) and the `output/` folder are excluded from Git by `.gitignore`;
- only the fictional files in `sample_data/` are committed;
- nothing here connects to a cloud or changes anything: the converter only reads files you have downloaded.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

GitHub Actions runs them on Python 3.10 and 3.12 on every push, checks that the committed sample data is what the simulator writes, and keeps the demo report and a screenshot as build artifacts.

15 tests: parsing; parts that always add up; a clean month ready to charge; the order of shared rules, tags and direct rules; money with no owner; drivers; invoices against what was billed; licences; budget, jumps and unit costs; disputes and managers; credits; other column names; the FOCUS converter; the demo end to end; and a deterministic demo.

## Next steps

- Show the figures for three months before charging anybody.
- Turn on tag inheritance, and a policy that only accepts the codes on the list.
- Ask each department for one unit: what it sells or does every month.
- Put the drivers in the calendar every quarter, with a name next to each.

## Background

Built from my work with IT budgets, cloud cost and licences:

- showback and chargeback of IT cost, and unit costs;
- Azure Cost Management and FOCUS exports;
- vendor contracts and licences, and the invoices that come with them.

Written from scratch with fictional data; no employer data, systems or exports are used.

## Customisation and contact

Want this adapted to your environment? For example:

- the bills of AWS, Google Cloud or your data centre next to Azure;
- the drivers read from your monitoring, your backup or your directory;
- the journal in the format of your accounting system;
- the statements sent to each manager every month.

Get in touch:

- Website (contact form): [inigogonzalezgarcia.github.io](https://inigogonzalezgarcia.github.io/about.html#contacto)
- LinkedIn: [linkedin.com/in/igonzalez93](https://www.linkedin.com/in/igonzalez93)

## License

MIT
