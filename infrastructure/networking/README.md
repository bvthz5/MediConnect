# MediConnect Virtual Network & Private Endpoint Topology

Aligned with `docs/reference/MediConnect – Architecture Diagram.pdf`:

| Subnet | Default CIDR | Delegation / Policy | Hosted Components |
|---|---|---|---|
| `snet-appgw` | `10.20.1.0/24` | Public ingress via NSG (`443`, `GatewayManager`, `AzureLoadBalancer`) | Application Gateway WAF v2 |
| `snet-app-integration` | `10.20.2.0/24` | Delegated to `Microsoft.Web/serverFarms` | App Service Linux (Prod + Staging slots) & Function App (Flex Consumption) outbound VNet integration |
| `snet-private-endpoints` | `10.20.3.0/24` | `privateEndpointNetworkPolicies: Disabled` | Private Endpoints for Azure SQL, Storage, Key Vault, App Configuration |

## Private DNS Zones
- `privatelink.database.windows.net` -> Azure SQL Server (`publicNetworkAccess: Disabled`)
- `privatelink.blob.core.windows.net` -> Private Blob Storage (`allowBlobPublicAccess: false`, `publicNetworkAccess: Disabled`)
- `privatelink.vaultcore.azure.net` -> Azure Key Vault (`enableRbacAuthorization: true`, `publicNetworkAccess: Disabled`)
- `privatelink.azconfig.io` -> Azure App Configuration (`disableLocalAuth: true`, `publicNetworkAccess: Disabled`)
