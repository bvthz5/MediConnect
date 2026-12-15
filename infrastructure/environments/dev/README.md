# Development Environment (`dev`)

- Parameter file: `infrastructure/bicep/parameters/dev.bicepparam`
- Primary Region: `centralindia` (Static Web Apps in `eastasia`)
- SQL Tier: `GP_S_Gen5_1` (Serverless General Purpose, PITR 7 days, Entra-only auth)
- App Service Plan: `P0v3` (Linux, supports staging slot validation)
- WAF Mode: `Detection`
- Deployment Rule: Validate with `az deployment group what-if` before any manual or pipeline apply. Never commit real tenant/group secrets.
