@description('Azure region.')
param location string

@description('Environment suffix.')
param environment string

@description('Log retention in days (90 recommended for production).')
param retentionInDays int = 30

@description('Optional list of Action Group email receiver objects: [{ name, emailAddress }].')
param securityEmailReceivers array = []

@description('Resource tags.')
param tags object

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'law-mediconnect-${environment}'
  location: location
  tags: tags
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: retentionInDays
    features: {
      enableLogAccessUsingOnlyResourcePermissions: true
    }
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: 'appi-mediconnect-${environment}'
  location: location
  kind: 'web'
  tags: tags
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logAnalytics.id
    RetentionInDays: retentionInDays
    publicNetworkAccessForIngestion: 'Enabled'
    publicNetworkAccessForQuery: 'Enabled'
  }
}

resource secOpsActionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: 'ag-mediconnect-secops-${environment}'
  location: 'Global'
  tags: tags
  properties: {
    groupShortName: 'McSecOps'
    enabled: true
    emailReceivers: [
      for receiver in securityEmailReceivers: {
        name: receiver.name
        emailAddress: receiver.emailAddress
        useCommonAlertSchema: true
      }
    ]
  }
}

resource staffProvisionedAlert 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-mc-staff-provisioned-${environment}'
  location: location
  tags: tags
  properties: {
    description: 'Alert on StaffAccountProvisioned events in backend telemetry.'
    severity: 1
    enabled: true
    evaluationFrequency: 'PT5M'
    scopes: [logAnalytics.id]
    windowSize: 'PT5M'
    criteria: {
      allOf: [
        {
          query: 'AppTraces | where Message has "security_telemetry_event" | extend parsed = parse_json(Message) | where parsed.event_name == "StaffAccountProvisioned"'
          timeAggregation: 'Count'
          operator: 'GreaterThanOrEqual'
          threshold: 1
          failingPeriods: { numberOfEvaluationPeriods: 1, minFailingPeriodsToAlert: 1 }
        }
      ]
    }
    actions: { actionGroups: [secOpsActionGroup.id] }
  }
}

resource mfaRequiredAlert 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-mc-workforce-mfa-denied-${environment}'
  location: location
  tags: tags
  properties: {
    description: 'Alert on repeated workforce MFA denials (AuthenticationMfaDenied).'
    severity: 2
    enabled: true
    evaluationFrequency: 'PT5M'
    scopes: [logAnalytics.id]
    windowSize: 'PT15M'
    criteria: {
      allOf: [
        {
          query: 'AppTraces | where Message has "security_telemetry_event" | extend parsed = parse_json(Message) | where parsed.event_name == "AuthenticationMfaDenied"'
          timeAggregation: 'Count'
          operator: 'GreaterThanOrEqual'
          threshold: 3
          failingPeriods: { numberOfEvaluationPeriods: 1, minFailingPeriodsToAlert: 1 }
        }
      ]
    }
    actions: { actionGroups: [secOpsActionGroup.id] }
  }
}

resource superAdminClinicalDeniedAlert 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-mc-superadmin-clinical-denied-${environment}'
  location: location
  tags: tags
  properties: {
    description: 'Alert when SuperAdmin attempts direct access to SDR-19 clinical resources.'
    severity: 1
    enabled: true
    evaluationFrequency: 'PT5M'
    scopes: [logAnalytics.id]
    windowSize: 'PT5M'
    criteria: {
      allOf: [
        {
          query: 'AppTraces | where Message has "security_telemetry_event" | extend parsed = parse_json(Message) | where parsed.event_name == "AuthzSuperAdminClinicalDenied"'
          timeAggregation: 'Count'
          operator: 'GreaterThanOrEqual'
          threshold: 1
          failingPeriods: { numberOfEvaluationPeriods: 1, minFailingPeriodsToAlert: 1 }
        }
      ]
    }
    actions: { actionGroups: [secOpsActionGroup.id] }
  }
}

resource wafBlockedRequestsAlert 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-mc-waf-blocked-requests-${environment}'
  location: location
  tags: tags
  properties: {
    description: 'Alert on elevated WAF blocked request spikes.'
    severity: 2
    enabled: true
    evaluationFrequency: 'PT5M'
    scopes: [logAnalytics.id]
    windowSize: 'PT5M'
    criteria: {
      allOf: [
        {
          query: 'AzureDiagnostics | where Category == "ApplicationGatewayFirewallLog" and action_s == "Blocked"'
          timeAggregation: 'Count'
          operator: 'GreaterThanOrEqual'
          threshold: 25
          failingPeriods: { numberOfEvaluationPeriods: 1, minFailingPeriodsToAlert: 1 }
        }
      ]
    }
    actions: { actionGroups: [secOpsActionGroup.id] }
  }
}

resource keyVaultAccessAnomalyAlert 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-mc-keyvault-denied-${environment}'
  location: location
  tags: tags
  properties: {
    description: 'Alert on Key Vault Forbidden/Unauthorized access attempts.'
    severity: 1
    enabled: true
    evaluationFrequency: 'PT5M'
    scopes: [logAnalytics.id]
    windowSize: 'PT5M'
    criteria: {
      allOf: [
        {
          query: 'AzureDiagnostics | where ResourceProvider == "MICROSOFT.KEYVAULT" and ResultSignature in ("Forbidden", "Unauthorized")'
          timeAggregation: 'Count'
          operator: 'GreaterThanOrEqual'
          threshold: 3
          failingPeriods: { numberOfEvaluationPeriods: 1, minFailingPeriodsToAlert: 1 }
        }
      ]
    }
    actions: { actionGroups: [secOpsActionGroup.id] }
  }
}

resource sqlErrorsAlert 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-mc-sql-errors-${environment}'
  location: location
  tags: tags
  properties: {
    description: 'Alert on Azure SQL diagnostic error spikes.'
    severity: 2
    enabled: true
    evaluationFrequency: 'PT5M'
    scopes: [logAnalytics.id]
    windowSize: 'PT5M'
    criteria: {
      allOf: [
        {
          query: 'AzureDiagnostics | where ResourceProvider == "MICROSOFT.SQL" and Category == "Errors"'
          timeAggregation: 'Count'
          operator: 'GreaterThanOrEqual'
          threshold: 5
          failingPeriods: { numberOfEvaluationPeriods: 1, minFailingPeriodsToAlert: 1 }
        }
      ]
    }
    actions: { actionGroups: [secOpsActionGroup.id] }
  }
}

output logAnalyticsWorkspaceId string = logAnalytics.id
output appInsightsId string = appInsights.id
output appInsightsConnectionString string = appInsights.properties.ConnectionString
output secOpsActionGroupId string = secOpsActionGroup.id
