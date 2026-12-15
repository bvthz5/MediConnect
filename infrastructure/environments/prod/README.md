# Production Environment (`prod`)

- Parameter file: `infrastructure/bicep/parameters/prod.bicepparam`
- Primary Region: `centralindia` (Paired DR region: `southindia` — confirm before failover group provisioning)
- SQL Tier: `GP_Gen5_2` (Zone-redundant, PITR 35 days, LTR 52 weeks, Entra-only auth, TDE + Always Encrypted)
- App Service Plan: `P1v3` (Linux + `staging` slot for zero-downtime blue-green swaps)
- WAF Mode: `Prevention` (OWASP 3.2)
- Governance: Requires Azure DevOps manual approval gate, passing Playwright smoke tests on staging, and post-swap `/health/ready` check with automatic swap-back on failure.
