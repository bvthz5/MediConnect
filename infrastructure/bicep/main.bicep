targetScope = 'resourceGroup'

@description('Deployment environment (dev, test, prod).')
@allowed(['dev', 'test', 'prod'])
param environment string

@description('Primary Azure region.')
param location string = resourceGroup().location

@description('Region for Azure Static Web Apps.')
param swaLocation string = 'eastasia'

@description('Entra ID Object ID of the SQL Admin security group (Entra-only SQL auth).')
@minLength(36)
@maxLength(36)
param entraSqlAdminObjectId string

@description('Entra ID Display Name of the SQL Admin security group.')
param entraSqlAdminLoginName string

@description('App Service Plan SKU (Premium v3 required for blue-green deployment slots).')
param appServicePlanSku string = 'P0v3'

@description('Azure SQL Database SKU.')
param sqlDatabaseSku string = 'GP_S_Gen5_1'

@description('SQL Point-in-time restore window in days (7-35).')
param sqlPitrDays int = 14

@description('Enable Application Gateway WAF v2 deployment.')
param deployAppGateway bool = true

@description('Key Vault Secret ID (versionless URI) containing the TLS PFX certificate for Application Gateway.')
@secure()
param tlsCertificateKeyVaultSecretId string = ''

@description('Custom domain host name for the Application Gateway HTTPS listener.')
param customDomainHostName string = ''

@description('WAF rate-limit threshold per minute for identity endpoints.')
@minValue(10)
@maxValue(1000)
param identityRateLimitPerMin int = 60

@description('Optional list of SecOps Action Group email receivers: [{ name, emailAddress }].')
param securityEmailReceivers array = []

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

@description('JSON array string of allowed CORS origins for the API.')
param corsOriginsJson string = ''

var uniqueSuffix = take(uniqueString(resourceGroup().id, environment), 6)

var commonTags = {
  Project: 'MediConnect'
  ProjectCode: 'ACAD-AZR-2026-01'
  Environment: environment
  ManagedBy: 'Bicep'
}

module nsg './modules/nsg.bicep' = {
  name: 'deploy-nsg-${environment}'
  params: {
    location: location
    environment: environment
    tags: commonTags
  }
}

module network './modules/network.bicep' = {
  name: 'deploy-network-${environment}'
  params: {
    location: location
    environment: environment
    appGwNsgId: nsg.outputs.appGwNsgId
    appIntegrationNsgId: nsg.outputs.appIntegrationNsgId
    privateEndpointsNsgId: nsg.outputs.privateEndpointsNsgId
    tags: commonTags
  }
}

module workloadIdentity './modules/managed-identity.bicep' = {
  name: 'deploy-identity-${environment}'
  params: {
    location: location
    environment: environment
    tags: commonTags
  }
}

module monitoring './modules/monitoring.bicep' = {
  name: 'deploy-monitoring-${environment}'
  params: {
    location: location
    environment: environment
    retentionInDays: environment == 'prod' ? 90 : 30
    securityEmailReceivers: securityEmailReceivers
    tags: commonTags
  }
}

module keyVault './modules/key-vault.bicep' = {
  name: 'deploy-keyvault-${environment}'
  params: {
    location: location
    environment: environment
    uniqueSuffix: uniqueSuffix
    logAnalyticsWorkspaceId: monitoring.outputs.logAnalyticsWorkspaceId
    tags: commonTags
  }
}

module appConfig './modules/app-configuration.bicep' = {
  name: 'deploy-appconfig-${environment}'
  params: {
    location: location
    environment: environment
    uniqueSuffix: uniqueSuffix
    skuName: 'Standard'
    tags: commonTags
  }
}

module storage './modules/storage.bicep' = {
  name: 'deploy-storage-${environment}'
  params: {
    location: location
    environment: environment
    uniqueSuffix: uniqueSuffix
    tags: commonTags
  }
}

module sql './modules/sql-database.bicep' = {
  name: 'deploy-sql-${environment}'
  params: {
    location: location
    environment: environment
    uniqueSuffix: uniqueSuffix
    entraSqlAdminObjectId: entraSqlAdminObjectId
    entraSqlAdminLoginName: entraSqlAdminLoginName
    databaseSkuName: sqlDatabaseSku
    pitrRetentionDays: sqlPitrDays
    logAnalyticsWorkspaceId: monitoring.outputs.logAnalyticsWorkspaceId
    tags: commonTags
  }
}

module appService './modules/app-service.bicep' = {
  name: 'deploy-appservice-${environment}'
  params: {
    location: location
    environment: environment
    uniqueSuffix: uniqueSuffix
    planSkuName: appServicePlanSku
    appIntegrationSubnetId: network.outputs.appIntegrationSubnetId
    workloadIdentityId: workloadIdentity.outputs.identityId
    workloadIdentityClientId: workloadIdentity.outputs.clientId
    trustedProxyCidrs: network.outputs.appGwSubnetAddressPrefix
    entraStaffTenantId: entraStaffTenantId
    entraStaffClientId: entraStaffClientId
    entraStaffAudience: entraStaffAudience
    entraPatientTenantId: entraPatientTenantId
    entraPatientClientId: entraPatientClientId
    entraPatientSubdomain: entraPatientSubdomain
    entraPatientAudience: entraPatientAudience
    corsOriginsJson: corsOriginsJson
    appInsightsConnectionString: monitoring.outputs.appInsightsConnectionString
    keyVaultUri: keyVault.outputs.keyVaultUri
    sqlServerFqdn: sql.outputs.sqlServerFqdn
    sqlDatabaseName: sql.outputs.sqlDatabaseName
    tags: commonTags
  }
}

module functionApp './modules/function-app.bicep' = {
  name: 'deploy-functions-${environment}'
  params: {
    location: location
    environment: environment
    uniqueSuffix: uniqueSuffix
    appIntegrationSubnetId: network.outputs.appIntegrationSubnetId
    workloadIdentityId: workloadIdentity.outputs.identityId
    storageAccountName: storage.outputs.storageAccountName
    appInsightsConnectionString: monitoring.outputs.appInsightsConnectionString
    tags: commonTags
  }
}

module staticWebApps './modules/static-web-apps.bicep' = {
  name: 'deploy-swa-${environment}'
  params: {
    swaLocation: swaLocation
    environment: environment
    skuName: environment == 'dev' ? 'Free' : 'Standard'
    tags: commonTags
  }
}

module appGateway './modules/app-gateway-waf.bicep' = if (deployAppGateway) {
  name: 'deploy-appgw-${environment}'
  params: {
    location: location
    environment: environment
    appGwSubnetId: network.outputs.appGwSubnetId
    backendAppHostname: appService.outputs.defaultHostname
    appGwIdentityId: workloadIdentity.outputs.identityId
    tlsCertificateKeyVaultSecretId: tlsCertificateKeyVaultSecretId
    customDomainHostName: customDomainHostName
    logAnalyticsWorkspaceId: monitoring.outputs.logAnalyticsWorkspaceId
    identityRateLimitPerMin: identityRateLimitPerMin
    tags: commonTags
  }
}

// 4 Private Endpoints matching Architecture Diagram (SQL, Storage Blob/Queue, Key Vault, App Config)
module peSql './modules/private-endpoint.bicep' = {
  name: 'deploy-pe-sql-${environment}'
  params: {
    location: location
    name: 'pe-mc-sql-${environment}'
    subnetId: network.outputs.privateEndpointsSubnetId
    vnetId: network.outputs.vnetId
    targetResourceId: sql.outputs.sqlServerId
    groupId: 'sqlServer'
    privateDnsZoneName: 'privatelink${az.environment().suffixes.sqlServerHostname}'
    tags: commonTags
  }
}

module peBlob './modules/private-endpoint.bicep' = {
  name: 'deploy-pe-blob-${environment}'
  params: {
    location: location
    name: 'pe-mc-blob-${environment}'
    subnetId: network.outputs.privateEndpointsSubnetId
    vnetId: network.outputs.vnetId
    targetResourceId: storage.outputs.storageAccountId
    groupId: 'blob'
    privateDnsZoneName: 'privatelink.blob.${az.environment().suffixes.storage}'
    tags: commonTags
  }
}

module peKeyVault './modules/private-endpoint.bicep' = {
  name: 'deploy-pe-kv-${environment}'
  params: {
    location: location
    name: 'pe-mc-kv-${environment}'
    subnetId: network.outputs.privateEndpointsSubnetId
    vnetId: network.outputs.vnetId
    targetResourceId: keyVault.outputs.keyVaultId
    groupId: 'vault'
    privateDnsZoneName: 'privatelink.vaultcore.azure.net'
    tags: commonTags
  }
}

module peAppConfig './modules/private-endpoint.bicep' = {
  name: 'deploy-pe-appcs-${environment}'
  params: {
    location: location
    name: 'pe-mc-appcs-${environment}'
    subnetId: network.outputs.privateEndpointsSubnetId
    vnetId: network.outputs.vnetId
    targetResourceId: appConfig.outputs.appConfigId
    groupId: 'configurationStores'
    privateDnsZoneName: 'privatelink.azconfig.io'
    tags: commonTags
  }
}

output apiHostname string = appService.outputs.defaultHostname
output apiStagingHostname string = appService.outputs.stagingHostname
output sqlServerFqdn string = sql.outputs.sqlServerFqdn
output keyVaultUri string = keyVault.outputs.keyVaultUri
output staticWebApps array = staticWebApps.outputs.portalHostnames
