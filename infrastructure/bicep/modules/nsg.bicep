@description('Azure region.')
param location string

@description('Environment suffix.')
param environment string

@description('Common resource tags.')
param tags object

resource nsgAppGw 'Microsoft.Network/networkSecurityGroups@2024-01-01' = {
  name: 'nsg-mc-appgw-${environment}'
  location: location
  tags: tags
  properties: {
    securityRules: [
      {
        name: 'AllowHttpsInbound'
        properties: {
          priority: 100
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourcePortRange: '*'
          destinationPortRange: '443'
          sourceAddressPrefix: 'Internet'
          destinationAddressPrefix: '*'
        }
      }
      {
        name: 'AllowGatewayManagerInbound'
        properties: {
          priority: 110
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourcePortRange: '*'
          destinationPortRange: '65200-65535'
          sourceAddressPrefix: 'GatewayManager'
          destinationAddressPrefix: '*'
        }
      }
      {
        name: 'AllowAzureLoadBalancerInbound'
        properties: {
          priority: 120
          direction: 'Inbound'
          access: 'Allow'
          protocol: '*'
          sourcePortRange: '*'
          destinationPortRange: '*'
          sourceAddressPrefix: 'AzureLoadBalancer'
          destinationAddressPrefix: '*'
        }
      }
    ]
  }
}

resource nsgAppIntegration 'Microsoft.Network/networkSecurityGroups@2024-01-01' = {
  name: 'nsg-mc-appint-${environment}'
  location: location
  tags: tags
  properties: {
    securityRules: []
  }
}

resource nsgPrivateEndpoints 'Microsoft.Network/networkSecurityGroups@2024-01-01' = {
  name: 'nsg-mc-pe-${environment}'
  location: location
  tags: tags
  properties: {
    securityRules: []
  }
}

output appGwNsgId string = nsgAppGw.id
output appIntegrationNsgId string = nsgAppIntegration.id
output privateEndpointsNsgId string = nsgPrivateEndpoints.id
