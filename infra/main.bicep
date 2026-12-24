targetScope = 'resourceGroup'

@description('Globally unique App Service name without a numeric suffix.')
@minLength(3)
@maxLength(60)
param appName string = 'christmas-game'

@description('Existing or new plan name; the name may contain internal infrastructure-safe digits.')
param appServicePlanName string = 'christmasgame-p6eh433a-plan'

param location string = resourceGroup().location

@secure()
param microsoftClientId string

@secure()
param microsoftClientSecret string

@description('At least 32 random characters; rotate it to invalidate sessions.')
@secure()
param sessionSecret string

param microsoftTenantId string = 'common'
param avatarContainer string = 'santa-avatars'
@minValue(1)
@maxValue(50)
param costLimitUsd int = 50
@minValue(1)
param budgetBillingCurrencyAmount int = 50
param budgetContactEmail string = ''
param budgetStartDate string = utcNow('yyyy-MM-01')
param costLimitReached bool = false
param costLimitStateMonth string = utcNow('yyyy-MM')
param costLimitManualOverride bool = false

var storageName = 'xmas${take(uniqueString(resourceGroup().id), 16)}'
var storageAccountUrl = storage.properties.primaryEndpoints.blob
var blobContributorRoleId = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions',
  'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
)

resource plan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: appServicePlanName
  location: location
  kind: 'linux'
  sku: {
    name: 'B1'
    tier: 'Basic'
    size: 'B1'
    capacity: 1
  }
  properties: {
    reserved: true
    perSiteScaling: false
    zoneRedundant: false
  }
}

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS'
  }
  properties: {
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    publicNetworkAccess: 'Enabled'
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
  properties: {
    deleteRetentionPolicy: {
      enabled: true
      days: 7
    }
    containerDeleteRetentionPolicy: {
      enabled: true
      days: 7
    }
  }
}

resource container 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobService
  name: avatarContainer
  properties: {
    publicAccess: 'None'
    immutableStorageWithVersioning: {
      enabled: false
    }
  }
}

resource app 'Microsoft.Web/sites@2023-12-01' = {
  name: appName
  location: location
  kind: 'app,linux'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    clientAffinityEnabled: false
    publicNetworkAccess: 'Enabled'
    siteConfig: {
      linuxFxVersion: 'PYTHON|3.12'
      appCommandLine: 'python -m uvicorn app.main:app --host 0.0.0.0 --port 8000'
      alwaysOn: true
      http20Enabled: true
      ftpsState: 'Disabled'
      minTlsVersion: '1.2'
      scmMinTlsVersion: '1.2'
      healthCheckPath: '/api/health'
      use32BitWorkerProcess: false
      appSettings: [
        {
          name: 'APP_ENVIRONMENT'
          value: 'production'
        }
        {
          name: 'APP_BASE_URL'
          value: 'https://${appName}.azurewebsites.net'
        }
        {
          name: 'DEV_AUTH_ENABLED'
          value: 'false'
        }
        {
          name: 'COST_LIMIT_USD'
          value: string(costLimitUsd)
        }
        {
          name: 'COST_LIMIT_REACHED'
          value: string(costLimitReached)
        }
        {
          name: 'COST_LIMIT_STATE_MONTH'
          value: costLimitStateMonth
        }
        {
          name: 'COST_LIMIT_MANUAL_OVERRIDE'
          value: string(costLimitManualOverride)
        }
        {
          name: 'GAME_DATABASE_PATH'
          value: '/home/data/game.db'
        }
        {
          name: 'AVATAR_DIRECTORY'
          value: '/home/data/avatars'
        }
        {
          name: 'AZURE_STORAGE_ACCOUNT_URL'
          value: storageAccountUrl
        }
        {
          name: 'AZURE_AVATAR_CONTAINER'
          value: avatarContainer
        }
        {
          name: 'MICROSOFT_TENANT_ID'
          value: microsoftTenantId
        }
        {
          name: 'MICROSOFT_CLIENT_ID'
          value: microsoftClientId
        }
        {
          name: 'MICROSOFT_CLIENT_SECRET'
          value: microsoftClientSecret
        }
        {
          name: 'SESSION_SECRET'
          value: sessionSecret
        }
        {
          name: 'SCM_DO_BUILD_DURING_DEPLOYMENT'
          value: 'true'
        }
        {
          name: 'PYTHONUNBUFFERED'
          value: '1'
        }
        {
          name: 'WEBSITES_PORT'
          value: '8000'
        }
      ]
    }
  }
}

resource blobRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, app.id, blobContributorRoleId)
  scope: storage
  properties: {
    roleDefinitionId: blobContributorRoleId
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource budget 'Microsoft.Consumption/budgets@2023-11-01' = if (!empty(budgetContactEmail)) {
  name: 'christmas-game-monthly'
  properties: {
    category: 'Cost'
    amount: budgetBillingCurrencyAmount
    timeGrain: 'Monthly'
    timePeriod: {
      startDate: '${budgetStartDate}T00:00:00Z'
    }
    notifications: {
      firstLimit: {
        enabled: true
        operator: 'GreaterThan'
        threshold: 80
        contactEmails: [
          budgetContactEmail
        ]
        thresholdType: 'Actual'
      }
      secondLimit: {
        enabled: true
        operator: 'GreaterThan'
        threshold: 100
        contactEmails: [
          budgetContactEmail
        ]
        thresholdType: 'Forecasted'
      }
    }
  }
}

output webAppName string = app.name
output deploymentUrl string = 'https://${app.properties.defaultHostName}'
output microsoftRedirectUri string = 'https://${app.properties.defaultHostName}/api/auth/microsoft/callback'
output storageAccountName string = storage.name
