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

@description('User-assigned managed identity client ID (used for AZURE_CLIENT_ID).')
@minLength(36)
@maxLength(36)
param workloadIdentityClientId string

@description('Trusted proxy CIDRs for Uvicorn --forwarded-allow-ips (never use *).')
@minLength(7)
param trustedProxyCidrs string

@description('Workforce Entra ID tenant ID.')
param entraStaffTenantId string = ''

@description('Workforce Entra ID API client ID.')
param entraStaffClientId string = ''

@description('Workforce Entra ID API audience.')
param entraStaffAudience string = 'api://mediconnect-api'

@description('Patient Entra External ID tenant ID.')
param entraPatientTenantId string = ''

@description('Patient Entra External ID client ID.')
param entraPatientClientId string = ''

@description('Patient Entra External ID CIAM subdomain.')
param entraPatientSubdomain string = ''

@description('Patient Entra External ID API audience.')
param entraPatientAudience string = 'api://mediconnect-api'

@description('JSON array string of allowed CORS origins (e.g. ["https://patient.example.com"]).')
param corsOriginsJson string = ''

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

var uvicornCommand = 'uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=${trustedProxyCidrs}'

var baseAppSettings = [
  { name: 'ENVIRONMENT', value: environment == 'prod' ? 'production' : environment }
  { name: 'DB_AUTH_MODE', value: 'entra_managed_identity' }
  { name: 'AZURE_CLIENT_ID', value: workloadIdentityClientId }
  { name: 'DB_HOST', value: sqlServerFqdn }
  { name: 'DB_NAME', value: sqlDatabaseName }
  { name: 'DB_ENCRYPT', value: 'true' }
  { name: 'DB_TRUST_SERVER_CERTIFICATE', value: 'false' }
  { name: 'DB_RLS_ENABLED', value: 'false' }
  { name: 'AUTH_MODE', value: 'entra' }
  { name: 'ENTRA_STAFF_TENANT_ID', value: entraStaffTenantId }
  { name: 'ENTRA_STAFF_CLIENT_ID', value: entraStaffClientId }
  { name: 'ENTRA_STAFF_AUDIENCE', value: entraStaffAudience }
  { name: 'ENTRA_PATIENT_TENANT_ID', value: entraPatientTenantId }
  { name: 'ENTRA_PATIENT_CLIENT_ID', value: entraPatientClientId }
  { name: 'ENTRA_PATIENT_SUBDOMAIN', value: entraPatientSubdomain }
  { name: 'ENTRA_PATIENT_AUDIENCE', value: entraPatientAudience }
  { name: 'AZURE_KEY_VAULT_URL', value: keyVaultUri }
  { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsightsConnectionString }
]

var corsAppSettings = !empty(corsOriginsJson)
  ? [
      { name: 'CORS_ORIGINS', value: corsOriginsJson }
    ]
  : []

var commonAppSettings = concat(baseAppSettings, corsAppSettings)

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
      appCommandLine: uvicornCommand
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
      appCommandLine: uvicornCommand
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
