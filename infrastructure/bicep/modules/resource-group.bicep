targetScope = 'subscription'

@description('Deployment environment name.')
@allowed(['dev', 'test', 'prod'])
param environment string

@description('Primary Azure region.')
param location string = 'centralindia'

@description('Resource tags applied across MediConnect resources.')
param tags object = {
  Project: 'MediConnect'
  ProjectCode: 'ACAD-AZR-2026-01'
  ManagedBy: 'Bicep'
}

var rgName = 'rg-mediconnect-${environment}-${location}'

resource rg 'Microsoft.Resources/resourceGroups@2024-03-01' = {
  name: rgName
  location: location
  tags: union(tags, { Environment: environment })
}

output resourceGroupName string = rg.name
output resourceGroupId string = rg.id
