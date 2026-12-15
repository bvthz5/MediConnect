# MediConnect Azure Deployment & Release Strategy

Aligned with BRD `BR-06`, `BR-08`, `BR-09`, `BR-10`, and End-to-End Plan Section 9.

> [!CAUTION]
> **Phase 1 Governance Rule:** Do **not** deploy Azure infrastructure automatically during Phase 1. Always compile templates (`az bicep build`), inspect changes with `az deployment group what-if`, and obtain explicit budget/stakeholder approval before provisioning cloud resources.

---

## 1. Environments & Parameter Files

All environments are provisioned from the same modular Bicep templates (`infrastructure/bicep/main.bicep`):

| Environment | Parameter File | Primary Region | SQL SKU | App Service SKU | WAF Mode |
|---|---|---|---|---|---|
| `dev` | `infrastructure/bicep/parameters/dev.bicepparam` | `centralindia` | `GP_S_Gen5_1` (7d PITR) | `P0v3` (Linux + `staging` slot) | `Detection` |
| `test` | `infrastructure/bicep/parameters/test.bicepparam` | `centralindia` | `GP_S_Gen5_1` (14d PITR) | `P0v3` (Linux + `staging` slot) | `Detection` |
| `prod` | `infrastructure/bicep/parameters/prod.bicepparam` | `centralindia` (DR: `southindia`) | `GP_Gen5_2` (35d PITR, LTR 52w, Zone Redundant) | `P1v3` (Linux + `staging` slot) | `Prevention` |

---

## 2. Local Template Validation & What-If Workflow

### Compile & Lint Locally (Zero Cloud Impact)
```powershell
.\scripts\validate-bicep.ps1
```

### Preview Changes Against Azure (Requires Authorized Subscription & Resource Group)
```powershell
az deployment group what-if `
  --resource-group rg-mediconnect-dev-centralindia `
  --template-file infrastructure/bicep/main.bicep `
  --parameters infrastructure/bicep/parameters/dev.bicepparam `
  --parameters entraSqlAdminObjectId="<entra-sql-admin-group-oid>"
```

---

## 3. Zero-Downtime Blue-Green Release Flow (`pipelines/deployment.yml`)

Every production release executes eight controlled stages using Azure DevOps **Workload Identity Federation** (zero stored client secrets):

1. **Build & Automated Tests:** Backend (`ruff`, `mypy`, `pytest`), Functions (`pytest`), Frontend (`typecheck`, `lint`, `test`, `build`).
2. **Infrastructure Validation:** `az bicep build` + `what-if` against target environment.
3. **Database Migrations:** Backward-compatible Alembic expand/contract migration applied via Entra Managed Identity before code swap so both blue (production) and green (staging) slots share Azure SQL safely.
4. **Deploy to Staging Slot:** FastAPI deployed to App Service `staging` slot; React portals & Functions deployed to staging targets.
5. **Playwright Smoke Tests:** `tests/e2e/` `@smoke` suite verifies `/health/live`, `/api/v1/health`, and portal rendering against staging URLs.
6. **Manual Approval Gate:** Required on Azure DevOps `mediconnect-prod` environment before production swap.
7. **Slot Swap:** `az webapp deployment slot swap --slot staging --target-slot production` achieves zero failed requests during cutover.
8. **Post-Swap Verification & Automatic Swap-Back:** Probes `${PROD_URL}/health/ready`. If the probe fails, the pipeline immediately swaps slots back to restore the previous healthy version.

---

## 4. Observability & Disaster Recovery Baselines (Sprint 4 / Phase 10)

- **Monitoring Alerts (`BR-09`):** Failed requests > 2%, API p95 latency > 1s, Azure SQL DTU/vCore > 80%, failed reminder sends, availability tests from 3 regions.
- **Backup & Failover (`BR-10`):** Azure SQL PITR (7–35 days), weekly LTR kept 1 year (`P52W`), Blob soft delete (30d) + versioning, and production auto-failover group to paired region with a timed failover drill recording measured RPO and RTO.
