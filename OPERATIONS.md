# Operations

## US$50 production cost gate

The deployment is limited to one fixed B1 App Service and one low-usage LRS
Storage account. Bicep and the deployment workflow reject a configured limit
above US$50. Azure budgets use the subscription billing currency, so deployment
queries the existing budget currency and converts US$50 with the ECB daily
reference rate, rounding down. The normal B1 operating cost is around US$13
per month, but tax, region, transfer, and use can change the bill.

`.github/workflows/cost-limit.yml` runs every six hours and on demand. It uses
the existing GitHub OIDC identity to query current-month `ActualCost` for the
resource group and update the settings below. That identity needs `Cost
Management Reader` plus the deployment roles `Contributor` and `User Access
Administrator`, all scoped only to the resource group.

- `COST_LIMIT_REACHED`
- `COST_LIMIT_STATE_MONTH`
- `COST_LIMIT_USD`

Only a successful USD query below US$50 can clear `COST_LIMIT_REACHED`. At the
start of a month, delayed or failed cost data preserves the old gate; the next
successful below-limit check clears it for the new month. The monitor never
changes `COST_LIMIT_MANUAL_OVERRIDE`.

At or above the limit, the server blocks a new Microsoft/local account and
blocks starting a new game. It does not block jumps for an active run, so an
existing player can finish. Public pages, health, and the exact **Limit reached**
state remain available.

## Manual emergency override

The normal state is operator-free. Only in a documented emergency may a
subscription owner intentionally bypass the gate:

```powershell
az webapp config appsettings set `
  --resource-group christmas-game-rg `
  --name <WEB_APP_NAME> `
  --settings COST_LIMIT_MANUAL_OVERRIDE=true
```

This is not a secret and is deliberately not generated or stored in the
repository. Record the reason, then restore `false` as soon as possible:

```powershell
az webapp config appsettings set `
  --resource-group christmas-game-rg `
  --name <WEB_APP_NAME> `
  --settings COST_LIMIT_MANUAL_OVERRIDE=false
```

The monitor-owned `COST_LIMIT_REACHED` value continues to reflect the latest
verified cost. Removing the override therefore reapplies the gate immediately
if cost is still at or above US$50.

## Billing caveat

Azure Cost Management is delayed. A budget alert, scheduled query, and
application gate are best-effort controls; they are not a mathematically
instantaneous hard cap and cannot retrospectively prevent charges. The B1
resource count, disabled autoscaling, private low-usage Storage, and lack of
additional paid services enforce the main cost boundary. Stop or delete the
deployment only from Azure if the owner wants to halt all billing, but normal
US$50 handling keeps App Service online to show **Limit reached**.

## Verify the monitor

Run the GitHub workflow `Sync monthly cost limit` manually, then check:

```powershell
az webapp config appsettings list `
  --resource-group christmas-game-rg `
  --name <WEB_APP_NAME> `
  --query "[?starts_with(name, 'COST_LIMIT_')].{name:name,value:value}" `
  --output table
```

Never print the Microsoft client secret or `SESSION_SECRET` while checking the
configuration.
