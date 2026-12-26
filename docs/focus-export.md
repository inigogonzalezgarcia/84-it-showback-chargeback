# From a FOCUS export to costs.csv

[FOCUS](https://focus.finops.org/) is an open format for cloud bills, and Azure, AWS, Google Cloud and others can export it.
The converter reads the files you have already downloaded, one row at a time, and connects to nothing.

## In Azure

1. In the portal: Cost Management → Exports → create one of the type **Cost and usage details (FOCUS)**, for the billing account or for each subscription. Management groups do not have this type.
2. Run it for the two months you need, one at a time, and download the parts from the storage account. The `.gz` ones do not need to be unpacked; Parquet is not read, so choose CSV.
3. Convert them:
   ```bash
   python scripts/focus_to_costs.py download/*.csv.gz --tag CostCentre --tag CostCenter --source Azure --out data/costs.csv
   ```

It uses `BilledCost`, `EffectiveCost`, `BillingPeriodStart`, `ServiceName`, `ProviderName`, `SubAccountName` and `Tags`, and
two columns that Azure adds: `x_ResourceGroupName` and, when a row has no tag, `x_CostCenter`. With another provider the
resource group is empty, and the rules use the account and the service.

## Before you trust the figures

- **Tags on resource groups do not reach the cost of the resources** unless tag inheritance is on in Cost Management. Without it, a resource group that looks tagged in the portal arrives here with no owner.
- **Cost allocation rules in the portal** also move money between subscriptions, resource groups and tags. Split each shared service in one place only, there or here.
- **Compare the total** the converter prints with the invoice. `BilledCost` is the one on the invoice; `EffectiveCost` is not.

The converter is tested with rows written by hand in the FOCUS format, not against every provider.

Microsoft's own pages: [FOCUS file schema](https://learn.microsoft.com/azure/cost-management-billing/dataset-schema/cost-usage-details-focus),
[tag inheritance](https://learn.microsoft.com/azure/cost-management-billing/costs/enable-tag-inheritance) and
[cost allocation rules](https://learn.microsoft.com/azure/cost-management-billing/costs/allocate-costs).
