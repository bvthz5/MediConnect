@description('Azure region.')
param location string

@description('Environment suffix.')
param environment string

@description('Globally unique suffix.')
param uniqueSuffix string

@description('Delegated subnet ID for outbound VNet integration.')
param appIntegrationSubnetId string

@description('User-assigned managed identity resource ID.')
param workloadIdentityId string

@description('Storage account name for Azure Functions runtime & queues.')
param storageAccountName string

@description('Application Insights connection string.')
param appInsightsConnectionString string

@description('Resource tags.')
param tags object

resource funcPlan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: 'asp-mc-func-${environment}'
  location: location
  tags: tags
  kind: 'functionapp,linux'
  sku: {
    tier: 'FlexConsumption'
    name: 'FC1'
  }
  properties: {
    reserved: true
  }
}

resource functionApp 'Microsoft.Web/sites@2023-12-01' = {
  name: take(toLower('func-mc-workers-${environment}-${uniqueSuffix}'), 60)
  location: location
  tags: tags
  kind: 'functionapp,linux'
  identity: {
    type: 'SystemAssigned, UserAssigned'
    userAssignedIdentities: {
      '${workloadIdentityId}': {}
    }
  }
  properties: {
    serverFarmId: funcPlan.id
    httpsOnly: true
    virtualNetworkSubnetId: appIntegrationSubnetId
    vnetRouteAllEnabled: true
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: 'https://${storageAccountName}.blob.${az.environment().suffixes.storage}/deployments'
          authentication: {
            type: 'SystemAssignedIdentity'
          }
        }
      }
      scaleAndConcurrency: {
        maximumInstanceCount: environment == 'prod' ? 100 : 40
        instanceMemoryMB: 2048
      }
      runtime: {
        name: 'python'
        version: '3.12'
      }
    }
    siteConfig: {
      minTlsVersion: '1.2'
      ftpsState: 'Disabled'
      appSettings: [
        { name: 'AzureWebJobsStorage__accountName', value: storageAccountName }
        { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsightsConnectionString }
        { name: 'ENVIRONMENT', value: environment }
      ]
    }
  }
}

output functionAppId string = functionApp.id
output functionAppName string = functionApp.name
output principalId string = functionApp.identity.principalId
