@description('Azure region.')
param location string

@description('Environment suffix (dev, test, prod).')
param environment string

@description('Dedicated Application Gateway subnet ID (snet-appgw).')
param appGwSubnetId string

@description('Backend App Service default hostname.')
param backendAppHostname string

@description('User-assigned Managed Identity resource ID with Key Vault Secrets User role for TLS cert.')
param appGwIdentityId string

@description('Key Vault Secret ID (versionless URI) containing the TLS PFX certificate.')
param tlsCertificateKeyVaultSecretId string

@description('Custom domain host name for the HTTPS listener (e.g., api.mediconnect.example).')
param customDomainHostName string

@description('Log Analytics Workspace resource ID for WAF and access diagnostics.')
param logAnalyticsWorkspaceId string

@description('WAF rate-limit threshold per minute for identity endpoints.')
param identityRateLimitPerMin int = 60

@description('Resource tags.')
param tags object

resource publicIp 'Microsoft.Network/publicIPAddresses@2024-01-01' = {
  name: 'pip-mc-appgw-${environment}'
  location: location
  tags: tags
  sku: { name: 'Standard' }
  properties: {
    publicIPAllocationMethod: 'Static'
  }
}

resource wafPolicy 'Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies@2024-01-01' = {
  name: 'waf-mc-${environment}'
  location: location
  tags: tags
  properties: {
    policySettings: {
      state: 'Enabled'
      mode: environment == 'prod' ? 'Prevention' : 'Detection'
      requestBodyCheck: true
      maxRequestBodySizeInKb: 128
      fileUploadLimitInMb: 20
    }
    customRules: [
      {
        name: 'RateLimitIdentityEndpoints'
        priority: 10
        ruleType: 'RateLimitRule'
        rateLimitDuration: 'OneMin'
        rateLimitThreshold: identityRateLimitPerMin
        groupByUserSession: [
          { groupByVariables: [{ variableName: 'ClientAddr' }] }
        ]
        matchConditions: [
          {
            matchVariables: [{ variableName: 'RequestUri' }]
            operator: 'BeginsWith'
            negationConditon: false
            matchValues: ['/api/v1/identity']
            transforms: ['Lowercase']
          }
        ]
        action: 'Block'
      }
    ]
    managedRules: {
      managedRuleSets: [
        {
          ruleSetType: 'OWASP'
          ruleSetVersion: '3.2'
        }
      ]
    }
  }
}

resource appGateway 'Microsoft.Network/applicationGateways@2024-01-01' = {
  name: 'agw-mc-${environment}'
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${appGwIdentityId}': {}
    }
  }
  properties: {
    sku: {
      name: 'WAF_v2'
      tier: 'WAF_v2'
    }
    autoscaleConfiguration: {
      minCapacity: 1
      maxCapacity: environment == 'prod' ? 5 : 2
    }
    firewallPolicy: {
      id: wafPolicy.id
    }
    sslPolicy: {
      policyType: 'Predefined'
      policyName: 'AppGwSslPolicy20220101S'
    }
    sslCertificates: [
      {
        name: 'cert-mc-api-tls'
        properties: {
          keyVaultSecretId: tlsCertificateKeyVaultSecretId
        }
      }
    ]
    gatewayIPConfigurations: [
      {
        name: 'appgw-ip-config'
        properties: {
          subnet: { id: appGwSubnetId }
        }
      }
    ]
    frontendIPConfigurations: [
      {
        name: 'appgw-public-frontend'
        properties: {
          publicIPAddress: { id: publicIp.id }
        }
      }
    ]
    frontendPorts: [
      {
        name: 'port-80'
        properties: { port: 80 }
      }
      {
        name: 'port-443'
        properties: { port: 443 }
      }
    ]
    backendAddressPools: [
      {
        name: 'bepool-fastapi'
        properties: {
          backendAddresses: [
            { fqdn: backendAppHostname }
          ]
        }
      }
    ]
    probes: [
      {
        name: 'probe-fastapi-live'
        properties: {
          protocol: 'Https'
          path: '/health/live'
          interval: 30
          timeout: 15
          unhealthyThreshold: 3
          pickHostNameFromBackendHttpSettings: true
          match: {
            statusCodes: ['200-399']
          }
        }
      }
    ]
    backendHttpSettingsCollection: [
      {
        name: 'bhs-fastapi-https'
        properties: {
          port: 443
          protocol: 'Https'
          cookieBasedAffinity: 'Disabled'
          pickHostNameFromBackendAddress: true
          requestTimeout: 30
          probe: {
            id: resourceId('Microsoft.Network/applicationGateways/probes', 'agw-mc-${environment}', 'probe-fastapi-live')
          }
        }
      }
    ]
    httpListeners: [
      {
        name: 'listener-http-redirect'
        properties: {
          frontendIPConfiguration: {
            id: resourceId('Microsoft.Network/applicationGateways/frontendIPConfigurations', 'agw-mc-${environment}', 'appgw-public-frontend')
          }
          frontendPort: {
            id: resourceId('Microsoft.Network/applicationGateways/frontendPorts', 'agw-mc-${environment}', 'port-80')
          }
          protocol: 'Http'
        }
      }
      {
        name: 'listener-https'
        properties: {
          frontendIPConfiguration: {
            id: resourceId('Microsoft.Network/applicationGateways/frontendIPConfigurations', 'agw-mc-${environment}', 'appgw-public-frontend')
          }
          frontendPort: {
            id: resourceId('Microsoft.Network/applicationGateways/frontendPorts', 'agw-mc-${environment}', 'port-443')
          }
          protocol: 'Https'
          hostName: customDomainHostName
          requireServerNameIndication: true
          sslCertificate: {
            id: resourceId('Microsoft.Network/applicationGateways/sslCertificates', 'agw-mc-${environment}', 'cert-mc-api-tls')
          }
        }
      }
    ]
    redirectConfigurations: [
      {
        name: 'redirect-http-to-https'
        properties: {
          redirectType: 'Permanent'
          targetListener: {
            id: resourceId('Microsoft.Network/applicationGateways/httpListeners', 'agw-mc-${environment}', 'listener-https')
          }
          includePath: true
          includeQueryString: true
        }
      }
    ]
    rewriteRuleSets: [
      {
        name: 'rewrite-security-headers'
        properties: {
          rewriteRules: [
            {
              name: 'AddHstsHeader'
              ruleSequence: 100
              actionSet: {
                responseHeaderConfigurations: [
                  {
                    headerName: 'Strict-Transport-Security'
                    headerValue: 'max-age=31536000; includeSubDomains'
                  }
                ]
              }
            }
          ]
        }
      }
    ]
    requestRoutingRules: [
      {
        name: 'rule-http-redirect'
        properties: {
          priority: 90
          ruleType: 'Basic'
          httpListener: {
            id: resourceId('Microsoft.Network/applicationGateways/httpListeners', 'agw-mc-${environment}', 'listener-http-redirect')
          }
          redirectConfiguration: {
            id: resourceId('Microsoft.Network/applicationGateways/redirectConfigurations', 'agw-mc-${environment}', 'redirect-http-to-https')
          }
        }
      }
      {
        name: 'rule-fastapi-https'
        properties: {
          priority: 100
          ruleType: 'Basic'
          httpListener: {
            id: resourceId('Microsoft.Network/applicationGateways/httpListeners', 'agw-mc-${environment}', 'listener-https')
          }
          backendAddressPool: {
            id: resourceId('Microsoft.Network/applicationGateways/backendAddressPools', 'agw-mc-${environment}', 'bepool-fastapi')
          }
          backendHttpSettings: {
            id: resourceId('Microsoft.Network/applicationGateways/backendHttpSettingsCollection', 'agw-mc-${environment}', 'bhs-fastapi-https')
          }
          rewriteRuleSet: {
            id: resourceId('Microsoft.Network/applicationGateways/rewriteRuleSets', 'agw-mc-${environment}', 'rewrite-security-headers')
          }
        }
      }
    ]
  }
}

resource appGwDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'diag-agw-mc-${environment}'
  scope: appGateway
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      { category: 'ApplicationGatewayAccessLog', enabled: true }
      { category: 'ApplicationGatewayPerformanceLog', enabled: true }
      { category: 'ApplicationGatewayFirewallLog', enabled: true }
    ]
    metrics: [
      { category: 'AllMetrics', enabled: true }
    ]
  }
}

output appGatewayId string = appGateway.id
output publicIpAddress string = publicIp.properties.ipAddress
