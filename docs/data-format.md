# Data format

Put the files in one folder and run `python -m costshare share <folder>`. `costs.csv` and `centres.csv` are required.
Column names are forgiving (the alternatives in `costshare/model.py` are accepted, any order, comma or semicolon, UTF-8 or
UTF-16). Months: `2026-11`, `11/2026` or a full date. Amounts: `1234.56`, `1,234.56` or `1.234,56`.

## costs.csv (required)

One line for each month, account, resource group, service and cost centre. `scripts/focus_to_costs.py` writes it from a
FOCUS export ([focus-export.md](focus-export.md)). Bring two months: the one to share out and the one before.

| Column | Example | Notes |
|---|---|---|
| `Month` | `2026-11` | |
| `Source` | `Azure` | The same name as in `invoices.csv` |
| `Account`, `Group`, `Service` | `prod-apps`, `rg-shop-prod`, `Azure App Service` | What the rules look at |
| `CostCentre` | `CC-220` | The value of the tag. Empty when there is none |
| `BilledCost` | `1533.05` | What is on the invoice |
| `EffectiveCost` | `1533.05` | With reservations and savings plans spread over what used them. With only one of the two columns, it counts as both |

## centres.csv (required)

`CostCentre`, `Name`, `Manager`, `Status`, `People`, `MonthlyBudget`. Nothing is sent to a centre marked `Closed`.

## rules.csv

| Column | Example | Notes |
|---|---|---|
| `Rule` | `Kubernetes platform` | The name of the pool, for the shared ones |
| `Account`, `Group`, `Service` | `platform`, `rg-aks-*`, `*` | `*` is anything, and `a\|b` is one or the other |
| `Method` | `shared` or `direct` | |
| `Target` | `CPU hours`, `CC-210` | A driver for `shared`; a cost centre for `direct` |

The order for each line: the first **shared** rule that matches; if there is none, the **tag**; if there is no valid tag, the
first **direct** rule; if there is none, it has no owner. A shared rule wins over a tag because the platform team tags its
own resources with its own code.

## The other files

| File | Columns | Notes |
|---|---|---|
| `drivers.csv` | `Driver`, `CostCentre`, `Share`, `Updated` | Any number: people, GB, hours or a fixed percentage. They do not have to add up to 100 |
| `licences.csv` | `Product`, `Source`, `UnitPrice`, `Month`, `Purchased` | The monthly price |
| `licence-users.csv` | `Product`, `Month`, `CostCentre`, `Users` | The licences nobody has are charged to `it_centre`, which is who can return them |
| `invoices.csv` | `Source`, `Month`, `Amount` | Without tax. It is compared with `BilledCost`, never with the effective cost |
| `units.csv` | `Unit`, `CostCentre`, `Month`, `Quantity` | What the department sells or does: orders, bookings, lessons |
| `disputes.csv` | `Reference`, `CostCentre`, `Month`, `Amount`, `Opened`, `Status`, `Reason` | `Closed`, `Resolved` or `Agreed` ones are not looked at |

## settings.json

| Setting | Default | Meaning |
|---|---|---|
| `organisation`, `currency`, `review` | | Name, currency, and the date and time of the review |
| `month` | the month before the review | The month to share out |
| `basis` | `effective` | `effective` or `billed` |
| `it_centre` | | Pays for the licences nobody has |
| `owner_target` | 95 | Share of the month with an owner before anybody is charged |
| `gap_red` | 5 | One gap this big, as a share of the month, is red |
| `min_amount` | 250 | Smaller gaps are put together, and smaller changes are left out |
| `driver_days` | 90 | How often a driver is refreshed |
| `shared_pct` | 40 | Share of the month that may be split by drivers |
| `invoice_pct` | 0.5 | Difference allowed with the invoice |
| `over_red` | 20 | Share over the budget that is red, unless the unit cost went down |
| `jump_pct`, `unit_pct` | 25, 10 | Growth on the month before |
| `unused_pct` | 5 | Licences paid and not assigned |
| `dispute_days` | 30 | Time to answer a dispute |
| `holidays` | | Due dates skip them, and the weekends |
| `owners` | | Who each kind of finding goes to |

## How it is calculated

- **To the cent:** the month is added up with every decimal and rounded once. Lines and pools are cut in whole cents, and the cents that rounding leaves go to the largest remainders, so the departments and the money with no owner always add up to the total.
- **The month before** is shared out again with the rules, the drivers and the cost centres of today. The comparison shows what was spent, not the change of a rule. It will not match an old statement if the rules have changed since.
- **Unit cost:** everything the department gets, shared parts included, over its quantity.
- **Result:** red with any red finding, amber with any other finding or less than `owner_target` with an owner, green otherwise.
- **With `basis` set to `billed`**, the purchase of a reservation is one line with no resource group: give it a rule, or it will have no owner.
