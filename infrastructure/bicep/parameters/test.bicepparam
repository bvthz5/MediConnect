using '../main.bicep'

param environment = 'test'
param location = 'centralindia'
param swaLocation = 'eastasia'
param entraSqlAdminObjectId = '00000000-0000-0000-0000-000000000000'
param entraSqlAdminLoginName = 'grp-mediconnect-sql-admins-test'
param appServicePlanSku = 'P0v3'
param sqlDatabaseSku = 'GP_S_Gen5_1'
param sqlPitrDays = 14
param deployAppGateway = true
