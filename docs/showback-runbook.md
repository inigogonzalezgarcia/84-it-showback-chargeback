# Showback runbook

## When to use it

Once a month, when the invoices of the month before are in. Show the figures for a few months before you charge anybody.

## Steps

1. **Export** the cost of the two months, and convert it.
2. **Refresh** the licences, the drivers that are due and the units each department gives you.
3. **Run it**, and start with "Do the numbers hold?". Nothing leaves until the invoices match.
4. **Give an owner** to what has none, from the largest down. Tag it at the source; a rule is the second choice.
5. **Tell the departments** that jump or go over budget, before they get the statement.
6. **Send** the statements, and write down the disputes with a date.
7. **Close:** read the five conditions with finance. While one is missing, `journal-draft.csv` stays a draft.

## Verify

The total of `departments.csv` plus `no-owner.csv` is the total of the month. Take one line of `lines.csv` and find it in the
portal; take one shared pool and do the split by hand.

## Rollback

The tool changes nothing. If a statement went out wrong, correct it on the next one with its reference, and do not send the
old month again with other figures.

## Escalation

A gap over 5 % of the month two months in a row, or an invoice that still does not match after ten days, goes to the
head of IT and to the finance director.

## What to do with each finding

| Code | Usual cause | What to do |
|---|---|---|
| NO-OWNER | A project that everybody uses and nobody asked for | Make it a shared pool with a driver, or find who would complain if it stopped |
| UNKNOWN-CODE | Two digits in the wrong order | Correct it, and let a policy accept only the codes on the list |
| CLOSED-CENTRE | The department closed and its applications did not | New owner or a date to switch it off |
| SMALL-GAPS | Sandboxes and old tests | One last rule to a single place |
| NO-MANAGER | Somebody left | Ask finance: they know who signs |
| NO-DRIVER, OLD-DRIVER | Nobody has the report by department | Start with an estimate, say that it is one, and set a date |
| DRIVER-CODE, LEFT-OUT | The list was made by hand the first time | Take it from the directory or from HR |
| MOSTLY-SHARED | It is easier to split than to tag | Take the largest pool, and tag what can be tagged |
| RULE-UNUSED | A renamed or deleted resource group | Delete the rule or correct the name |
| DIFFERS, NO-INVOICE | A product bought outside the list, or a credit | Go line by line with the invoice; do not spread the difference |
| UNUSED-LICENCES, TOO-MANY | People who joined and left | Return them at the renewal, and check the leavers' process |
| OLD-DISPUTE | Nobody has the time to look at 200 euros | Answer it: the next dispute will be about 20,000 |
| OVER-BUDGET, JUMP | More business, or a change nobody told you about | Look at the unit cost first |
| UNIT-UP | A new version that costs more, or a test left on | Ask what changed that month |
