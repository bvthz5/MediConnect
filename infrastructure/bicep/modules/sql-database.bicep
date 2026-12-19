@description('Primary Azure region.')
param location string

@description('Environment suffix.')
param environment string

@description('Globally unique suffix.')
param uniqueSuffix string

@description('Entra ID Object ID of the SQL Admin security group (no SQL logins allowed).')
@minLength(36)
@maxLength(36)
param entraSqlAdminObjectId string

@description('Entra ID Display Name of the SQL Admin security group.')
param entraSqlAdminLoginName string

@description('Azure SQL Database SKU name (e.g., GP_S_Gen5_1 for dev, GP_Gen5_2 for prod).')
param databaseSkuName string = 'GP_S_Gen5_1'

@description('Point-in-time restore retention days (7 to 35 per BR-10).')
@minValue(7)
@maxValue(35)
param pitrRetentionDays int = 14

@description('Log Analytics Workspace resource ID for SQL audit and diagnostic logs.')
param logAnalyticsWorkspaceId string

@description('Resource tags.')
param tags object

resource sqlServer 'Microsoft.Sql/servers@2023-08-01-preview' = {
  name: take(toLower('sql-mc-${environment}-${uniqueSuffix}'), 63)
  location: location
  tags: tags
  properties: {
    version: '12.0'
    minimalTlsVersion: '1.2'
    publicNetworkAccess: 'Disabled'
    administrators: {
      administratorType: 'ActiveDirectory'
      azureADOnlyAuthentication: true
      login: entraSqlAdminLoginName
      sid: entraSqlAdminObjectId
      tenantId: subscription().tenantId
      principalType: 'Group'
    }
  }
}

resource sqlDatabase 'Microsoft.Sql/servers/databases@2023-08-01-preview' = {
  parent: sqlServer
  name: 'MediConnect'
  location: location
  tags: tags
  sku: {
    name: databaseSkuName
  }
  properties: {
    collation: 'SQL_Latin1_General_CP1_CI_AS'
    zoneRedundant: environment == 'prod'
  }
}

resource tde 'Microsoft.Sql/servers/databases/transparentDataEncryption@2023-08-01-preview' = {
  parent: sqlDatabase
  name: 'current'
  properties: {
    state: 'Enabled'
  }
}

resource shortTermRetention 'Microsoft.Sql/servers/databases/backupShortTermRetentionPolicies@2023-08-01-preview' = {
  parent: sqlDatabase
  name: 'default'
  properties: {
    retentionDays: pitrRetentionDays
  }
}

resource longTermRetention 'Microsoft.Sql/servers/databases/backupLongTermRetentionPolicies@2023-08-01-preview' = {
  parent: sqlDatabase
  name: 'default'
  properties: {
    weeklyRetention: 'P52W'
  }
}

resource sqlDbDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'diag-${sqlDatabase.name}-${environment}'
  scope: sqlDatabase
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      { category: 'SQLSecurityAuditEvents', enabled: true }
      { category: 'Errors', enabled: true }
      { category: 'Deadlocks', enabled: true }
    ]
    metrics: [
      { category: 'AllMetrics', enabled: true }
    ]
  }
}

output sqlServerId string = sqlServer.id
output sqlServerName string = sqlServer.name
output sqlServerFqdn string = sqlServer.properties.fullyQualifiedDomainName
output sqlDatabaseName string = sqlDatabase.name
