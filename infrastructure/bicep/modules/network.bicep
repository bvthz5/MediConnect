@description('Azure region.')
param location string

@description('Environment suffix.')
param environment string

@description('Virtual network CIDR block.')
param vnetAddressPrefix string = '10.20.0.0/16'

@description('Subnet CIDR for Application Gateway WAF v2.')
param appGwSubnetPrefix string = '10.20.1.0/24'

@description('Subnet CIDR delegated to App Service and Function App outbound integration.')
param appIntegrationSubnetPrefix string = '10.20.2.0/24'

@description('Subnet CIDR for Private Endpoints (SQL, Storage, Key Vault, App Config).')
param privateEndpointsSubnetPrefix string = '10.20.3.0/24'

param appGwNsgId string
param appIntegrationNsgId string
param privateEndpointsNsgId string
param tags object

resource vnet 'Microsoft.Network/virtualNetworks@2024-01-01' = {
  name: 'vnet-mediconnect-${environment}'
  location: location
  tags: tags
  properties: {
    addressSpace: {
      addressPrefixes: [vnetAddressPrefix]
    }
    subnets: [
      {
        name: 'snet-appgw'
        properties: {
          addressPrefix: appGwSubnetPrefix
          networkSecurityGroup: { id: appGwNsgId }
        }
      }
      {
        name: 'snet-app-integration'
        properties: {
          addressPrefix: appIntegrationSubnetPrefix
          networkSecurityGroup: { id: appIntegrationNsgId }
          delegations: [
            {
              name: 'delegation-web-serverfarms'
              properties: {
                serviceName: 'Microsoft.Web/serverFarms'
              }
            }
          ]
        }
      }
      {
        name: 'snet-private-endpoints'
        properties: {
          addressPrefix: privateEndpointsSubnetPrefix
          networkSecurityGroup: { id: privateEndpointsNsgId }
          privateEndpointNetworkPolicies: 'Disabled'
        }
      }
    ]
  }
}

output vnetId string = vnet.id
output vnetName string = vnet.name
output appGwSubnetId string = vnet.properties.subnets[0].id
output appGwSubnetAddressPrefix string = appGwSubnetPrefix
output appIntegrationSubnetId string = vnet.properties.subnets[1].id
output privateEndpointsSubnetId string = vnet.properties.subnets[2].id
