param(
    [string]$ResourceGroup = $env:AZURE_RESOURCE_GROUP,
    [string]$Location = $env:AZURE_LOCATION,
    [string]$NamePrefix = $env:AZURE_APP_NAME_PREFIX,
    [string]$BudgetContactEmail = $env:BUDGET_CONTACT_EMAIL,
    [int]$BudgetAmount = 50
)

$ErrorActionPreference = "Stop"
$MicrosoftClientId = $env:MICROSOFT_CLIENT_ID
$MicrosoftClientSecret = $env:MICROSOFT_CLIENT_SECRET
$SessionSecret = $env:SESSION_SECRET

if (-not $ResourceGroup -or -not $Location -or -not $NamePrefix) {
    throw "Set AZURE_RESOURCE_GROUP, AZURE_LOCATION, and AZURE_APP_NAME_PREFIX."
}
if (-not $MicrosoftClientId -or -not $MicrosoftClientSecret -or -not $SessionSecret) {
    throw "Set MICROSOFT_CLIENT_ID, MICROSOFT_CLIENT_SECRET, and SESSION_SECRET."
}
if ($SessionSecret.Length -lt 32) {
    throw "SESSION_SECRET must contain at least 32 random characters."
}
if ($BudgetAmount -lt 1 -or $BudgetAmount -gt 50) {
    throw "BudgetAmount must be from US$1 through US$50."
}

az account show --output none
if ($LASTEXITCODE -ne 0) {
    throw "Azure CLI is not signed in. Run 'az login' first."
}

if ((az group exists --name $ResourceGroup).Trim() -ne "true") {
    az group create --name $ResourceGroup --location $Location --output none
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
            namePrefix           = @{ value = $NamePrefix }
            location             = @{ value = $Location }
            microsoftClientId    = @{ value = $MicrosoftClientId }
            microsoftClientSecret = @{ value = $MicrosoftClientSecret }
            sessionSecret        = @{ value = $SessionSecret }
            budgetAmount         = @{ value = $BudgetAmount }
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
    for ($attempt = 1; $attempt -le 20; $attempt += 1) {
        try {
            $config = Invoke-RestMethod `
                -Uri "https://$url/api/config" `
                -Method Get `
                -TimeoutSec 15
            if ([int]$config.cost_limit_usd -eq $BudgetAmount) {
                $deploymentReady = $true
                break
            }
        }
        catch {}
        if ($attempt -lt 20) {
            Start-Sleep -Seconds 15
        }
    }
    if (-not $deploymentReady) {
        throw "The Azure application deployment failed (exit $deployExitCode)."
    }

    python -m scripts.check_cost_limit `
        --resource-group $ResourceGroup `
        --web-app-name $appName `
        --threshold-usd $BudgetAmount `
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
