@description('Azure region.')
param location string

@description('Environment suffix.')
param environment string

@description('Globally unique suffix.')
param uniqueSuffix string

@description('Linux App Service Plan SKU (P0v3/P1v3 supports deployment slots for blue-green swaps).')
param planSkuName string = 'P0v3'

@description('Delegated subnet ID for outbound VNet integration.')
param appIntegrationSubnetId string

@description('User-assigned managed identity resource ID.')
param workloadIdentityId string

@description('Application Insights connection string.')
param appInsightsConnectionString string

@description('Key Vault URI.')
param keyVaultUri string

@description('Azure SQL FQDN.')
param sqlServerFqdn string

@description('Azure SQL database name.')
param sqlDatabaseName string

@description('Resource tags.')
param tags object

resource plan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: 'asp-mc-api-${environment}'
  location: location
  tags: tags
  kind: 'linux'
  sku: {
    name: planSkuName
  }
  properties: {
    reserved: true
  }
}

var commonAppSettings = [
  { name: 'ENVIRONMENT', value: environment == 'prod' ? 'production' : environment }
  { name: 'DB_AUTH_MODE', value: 'entra_managed_identity' }
  { name: 'DB_HOST', value: sqlServerFqdn }
  { name: 'DB_NAME', value: sqlDatabaseName }
  { name: 'DB_ENCRYPT', value: 'true' }
  { name: 'DB_TRUST_SERVER_CERTIFICATE', value: 'false' }
  { name: 'AUTH_MODE', value: 'entra' }
  { name: 'AZURE_KEY_VAULT_URL', value: keyVaultUri }
  { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsightsConnectionString }
]

resource apiApp 'Microsoft.Web/sites@2023-12-01' = {
  name: take(toLower('app-mc-api-${environment}-${uniqueSuffix}'), 60)
  location: location
  tags: tags
  kind: 'app,linux'
  identity: {
    type: 'SystemAssigned, UserAssigned'
    userAssignedIdentities: {
      '${workloadIdentityId}': {}
    }
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    virtualNetworkSubnetId: appIntegrationSubnetId
    vnetRouteAllEnabled: true
    siteConfig: {
      linuxFxVersion: 'PYTHON|3.12'
      appCommandLine: 'uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers'
      alwaysOn: true
      minTlsVersion: '1.2'
      ftpsState: 'Disabled'
      healthCheckPath: '/health/ready'
      appSettings: commonAppSettings
    }
  }
}

resource stagingSlot 'Microsoft.Web/sites/slots@2023-12-01' = {
  parent: apiApp
  name: 'staging'
  location: location
  tags: tags
  kind: 'app,linux'
  identity: {
    type: 'SystemAssigned, UserAssigned'
    userAssignedIdentities: {
      '${workloadIdentityId}': {}
    }
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    virtualNetworkSubnetId: appIntegrationSubnetId
    vnetRouteAllEnabled: true
    siteConfig: {
      linuxFxVersion: 'PYTHON|3.12'
      appCommandLine: 'uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers'
      alwaysOn: true
      minTlsVersion: '1.2'
      ftpsState: 'Disabled'
      healthCheckPath: '/health/ready'
      appSettings: commonAppSettings
    }
  }
}

output appServiceId string = apiApp.id
output appServiceName string = apiApp.name
output defaultHostname string = apiApp.properties.defaultHostName
output stagingHostname string = stagingSlot.properties.defaultHostName
output principalId string = apiApp.identity.principalId
