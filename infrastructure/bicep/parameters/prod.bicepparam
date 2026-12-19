using '../main.bicep'

param environment = 'prod'
param location = 'centralindia'
param swaLocation = 'eastasia'

// REQUIRED AT DEPLOYMENT (zero-GUID placeholder removed per M2.2H-C3.11B):
// Provide the real Microsoft Entra SQL Admin security group Object ID, Key Vault TLS secret URI,
// and verified production API custom domain before deploying.
// param entraSqlAdminObjectId = '<ENTRA-SQL-ADMIN-GROUP-OID>'
// param tlsCertificateKeyVaultSecretId = '<KEY-VAULT-TLS-SECRET-URI>'
// param customDomainHostName = '<API-CUSTOM-DOMAIN>'

param entraSqlAdminLoginName = 'grp-mediconnect-sql-admins-prod'
param appServicePlanSku = 'P1v3'
param sqlDatabaseSku = 'GP_Gen5_2'
param sqlPitrDays = 35
param deployAppGateway = true
