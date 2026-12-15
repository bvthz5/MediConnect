# Test / QA Environment (`test`)

- Parameter file: `infrastructure/bicep/parameters/test.bicepparam`
- Primary Region: `centralindia` (Static Web Apps in `eastasia`)
- SQL Tier: `GP_S_Gen5_1` (PITR 14 days, Entra-only auth)
- App Service Plan: `P0v3` (Linux + `staging` deployment slot)
- WAF Mode: `Detection`
- Purpose: Automated Playwright E2E verification, concurrency tests, and migration rehearsals prior to production promotion.
