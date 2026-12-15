@description('Azure Static Web Apps region (e.g., eastasia or westus2 where SWA is available).')
param swaLocation string = 'eastasia'

@description('Environment suffix.')
param environment string

@description('Static Web Apps SKU.')
@allowed(['Free', 'Standard'])
param skuName string = 'Standard'

@description('Resource tags.')
param tags object

var portals = ['patient', 'doctor', 'admin']

resource staticWebApps 'Microsoft.Web/staticSites@2023-12-01' = [
  for portal in portals: {
    name: 'swa-mc-${portal}-${environment}'
    location: swaLocation
    tags: union(tags, { Portal: portal })
    sku: {
      name: skuName
      tier: skuName
    }
    properties: {
      stagingEnvironmentPolicy: 'Enabled'
      allowConfigFileUpdates: true
      enterpriseGradeCdnStatus: 'Disabled'
    }
  }
]

output portalHostnames array = [
  for (portal, i) in portals: {
    portal: portal
    name: staticWebApps[i].name
    hostname: staticWebApps[i].properties.defaultHostname
  }
]
