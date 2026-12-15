using '../main.bicep'

param environment = 'prod'
param location = 'centralindia'
param swaLocation = 'eastasia'
param entraSqlAdminObjectId = '00000000-0000-0000-0000-000000000000'
param entraSqlAdminLoginName = 'grp-mediconnect-sql-admins-prod'
param appServicePlanSku = 'P1v3'
param sqlDatabaseSku = 'GP_Gen5_2'
param sqlPitrDays = 35
param deployAppGateway = true
