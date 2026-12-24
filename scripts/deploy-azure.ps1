param(
    [string]$ResourceGroup = $env:AZURE_RESOURCE_GROUP,
    [string]$Location = $env:AZURE_LOCATION,
    [string]$AppName = $env:AZURE_APP_NAME,
    [string]$AppServicePlanName = $env:AZURE_APP_SERVICE_PLAN_NAME,
    [string]$BudgetContactEmail = $env:BUDGET_CONTACT_EMAIL,
    [int]$CostLimitUsd = 50,
    [int]$BudgetBillingCurrencyAmount = [int]$env:BUDGET_BILLING_CURRENCY_AMOUNT
)

$ErrorActionPreference = "Stop"
$MicrosoftClientId = $env:MICROSOFT_CLIENT_ID
$MicrosoftClientSecret = $env:MICROSOFT_CLIENT_SECRET
$SessionSecret = $env:SESSION_SECRET

if (-not $ResourceGroup -or -not $Location -or -not $AppName -or -not $AppServicePlanName) {
    throw "Set AZURE_RESOURCE_GROUP, AZURE_LOCATION, AZURE_APP_NAME, and AZURE_APP_SERVICE_PLAN_NAME."
}
if (-not $MicrosoftClientId -or -not $MicrosoftClientSecret -or -not $SessionSecret) {
    throw "Set MICROSOFT_CLIENT_ID, MICROSOFT_CLIENT_SECRET, and SESSION_SECRET."
}
if ($SessionSecret.Length -lt 32) {
    throw "SESSION_SECRET must contain at least 32 random characters."
}
if ($CostLimitUsd -lt 1 -or $CostLimitUsd -gt 50) {
    throw "CostLimitUsd must be from US$1 through US$50."
}

az account show --output none
if ($LASTEXITCODE -ne 0) {
    throw "Azure CLI is not signed in. Run 'az login' first."
}

if ((az group exists --name $ResourceGroup).Trim() -ne "true") {
    az group create --name $ResourceGroup --location $Location --output none
}

if ($BudgetBillingCurrencyAmount -lt 1) {
    $convertedAmount = python -m scripts.check_cost_limit `
        --resource-group $ResourceGroup `
        --threshold-usd $CostLimitUsd `
        --budget-amount-only
    if ($LASTEXITCODE -ne 0 -or -not $convertedAmount) {
        throw (
            "The billing-currency budget equivalent could not be verified. " +
            "Set BUDGET_BILLING_CURRENCY_AMOUNT for a new subscription."
        )
    }
    $BudgetBillingCurrencyAmount = [int]$convertedAmount
}

$existingAppName = az webapp list `
    --resource-group $ResourceGroup `
    --query "[0].name" `
    --output tsv
$costLimitReached = $false
$costLimitStateMonth = (Get-Date).ToUniversalTime().ToString("yyyy-MM")
$costLimitManualOverride = $false
if ($existingAppName) {
    $costLimitValue = az webapp config appsettings list `
        --resource-group $ResourceGroup `
        --name $existingAppName `
        --query "[?name=='COST_LIMIT_REACHED'].value | [0]" `
        --output tsv
    $costLimitReached = $costLimitValue -eq "true"
    $stateMonthValue = az webapp config appsettings list `
        --resource-group $ResourceGroup `
        --name $existingAppName `
        --query "[?name=='COST_LIMIT_STATE_MONTH'].value | [0]" `
        --output tsv
    if ($stateMonthValue) {
        $costLimitStateMonth = $stateMonthValue
    }
    $manualOverrideValue = az webapp config appsettings list `
        --resource-group $ResourceGroup `
        --name $existingAppName `
        --query "[?name=='COST_LIMIT_MANUAL_OVERRIDE'].value | [0]" `
        --output tsv
    $costLimitManualOverride = $manualOverrideValue -eq "true"
}

$temporaryDirectory = Join-Path ([IO.Path]::GetTempPath()) "christmas-game-$([guid]::NewGuid())"
$packagePath = Join-Path $temporaryDirectory "app.zip"
$parametersPath = Join-Path $temporaryDirectory "parameters.json"
New-Item -ItemType Directory -Path $temporaryDirectory | Out-Null

try {
    $parameters = @{
        '$schema'      = 'https://schema.management.azure.com/schemas/2019-04-01/deploymentParameters.json#'
        contentVersion = '1.0.0.0'
        parameters     = @{
            appName              = @{ value = $AppName }
            appServicePlanName   = @{ value = $AppServicePlanName }
            location             = @{ value = $Location }
            microsoftClientId    = @{ value = $MicrosoftClientId }
            microsoftClientSecret = @{ value = $MicrosoftClientSecret }
            sessionSecret        = @{ value = $SessionSecret }
            costLimitUsd         = @{ value = $CostLimitUsd }
            budgetBillingCurrencyAmount = @{ value = $BudgetBillingCurrencyAmount }
            budgetContactEmail   = @{ value = $BudgetContactEmail }
            costLimitReached     = @{ value = $costLimitReached }
            costLimitStateMonth  = @{ value = $costLimitStateMonth }
            costLimitManualOverride = @{ value = $costLimitManualOverride }
        }
    }
    $parameters | ConvertTo-Json -Depth 8 | Set-Content -Path $parametersPath -Encoding utf8

    az deployment group create `
        --resource-group $ResourceGroup `
        --name christmas-game `
        --template-file (Join-Path "infra" "main.bicep") `
        --parameters "@$parametersPath" `
        --output none
    if ($LASTEXITCODE -ne 0) {
        throw "Azure infrastructure deployment failed."
    }

    $appName = az deployment group show `
        --resource-group $ResourceGroup `
        --name christmas-game `
        --query "properties.outputs.webAppName.value" `
        --output tsv
    if ($LASTEXITCODE -ne 0 -or -not $appName.Trim()) {
        throw "The Azure deployment did not return a web app name."
    }
    $appName = $appName.Trim()
    $url = az webapp show `
        --resource-group $ResourceGroup `
        --name $appName `
        --query "defaultHostName" `
        --output tsv
    $url = $url.Trim()

    git archive --format=zip --output=$packagePath HEAD app static requirements.txt pyproject.toml
    if ($LASTEXITCODE -ne 0) {
        throw "The deployment package could not be created from HEAD. Commit first."
    }

    az webapp deploy `
        --resource-group $ResourceGroup `
        --name $appName `
        --src-path $packagePath `
        --type zip `
        --clean true `
        --output none
    $deployExitCode = $LASTEXITCODE
    $deploymentReady = $false
    for ($attempt = 1; $attempt -le 60; $attempt += 1) {
        try {
            $config = Invoke-RestMethod `
                -Uri "https://$url/api/config" `
                -Method Get `
                -TimeoutSec 15
            if ([int]$config.cost_limit_usd -eq $CostLimitUsd) {
                $deploymentReady = $true
                break
            }
        }
        catch {}
        if ($attempt -lt 60) {
            Start-Sleep -Seconds 15
        }
    }
    if (-not $deploymentReady) {
        throw "The Azure application deployment failed (exit $deployExitCode)."
    }

    python -m scripts.check_cost_limit `
        --resource-group $ResourceGroup `
        --web-app-name $appName `
        --threshold-usd $CostLimitUsd `
        --allow-unavailable
    if ($LASTEXITCODE -ne 0) {
        throw "The post-deployment cost check failed."
    }

    Write-Host "Deployed: https://$url"
    Write-Host "Register this exact Microsoft redirect URI:"
    Write-Host "https://$url/api/auth/microsoft/callback"
}
finally {
    Remove-Item -LiteralPath $parametersPath -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $packagePath -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $temporaryDirectory -Force -ErrorAction SilentlyContinue
}
