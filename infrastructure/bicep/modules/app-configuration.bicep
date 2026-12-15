@description('Azure region.')
param location string

@description('Environment suffix.')
param environment string

@description('Unique suffix for globally unique App Configuration name.')
param uniqueSuffix string

@description('App Configuration SKU (Standard required for Private Endpoints).')
@allowed(['Free', 'Standard'])
param skuName string = 'Standard'

@description('Resource tags.')
param tags object

resource appConfig 'Microsoft.AppConfiguration/configurationStores@2024-05-01' = {
  name: take('appcs-mc-${environment}-${uniqueSuffix}', 50)
  location: location
  tags: tags
  sku: {
    name: skuName
  }
  properties: {
    disableLocalAuth: true
    publicNetworkAccess: 'Disabled'
    softDeleteRetentionInDays: 7
    enablePurgeProtection: environment == 'prod'
  }
}

output appConfigId string = appConfig.id
output appConfigName string = appConfig.name
output appConfigEndpoint string = appConfig.properties.endpoint
