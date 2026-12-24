param(
    [string]$ResourceGroup = $env:AZURE_RESOURCE_GROUP,
    [string]$Location = $env:AZURE_LOCATION,
    [string]$NamePrefix = $env:AZURE_APP_NAME_PREFIX,
    [string]$BudgetContactEmail = $env:BUDGET_CONTACT_EMAIL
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

az account show --output none
if ($LASTEXITCODE -ne 0) {
    throw "Azure CLI is not signed in. Run 'az login' first."
}

if ((az group exists --name $ResourceGroup).Trim() -ne "true") {
    az group create --name $ResourceGroup --location $Location --output none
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
            budgetContactEmail   = @{ value = $BudgetContactEmail }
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
    if ($LASTEXITCODE -ne 0) {
        throw "The Azure application deployment failed."
    }

    $url = az webapp show `
        --resource-group $ResourceGroup `
        --name $appName `
        --query "defaultHostName" `
        --output tsv
    Write-Host "Deployed: https://$($url.Trim())"
    Write-Host "Register this exact Microsoft redirect URI:"
    Write-Host "https://$($url.Trim())/api/auth/microsoft/callback"
}
finally {
    Remove-Item -LiteralPath $parametersPath -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $packagePath -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $temporaryDirectory -Force -ErrorAction SilentlyContinue
}
