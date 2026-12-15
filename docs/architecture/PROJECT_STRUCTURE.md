# MediConnect Project Structure

MediConnect is structured as a unified monorepo containing the three React portals, shared TypeScript packages, the FastAPI modular monolith backend, Python Azure Functions workers, modular Azure Bicep IaC, Azure DevOps YAML pipelines, E2E test scaffolding, and technical documentation.

```text
MediConnect/
├── frontend/                           # pnpm workspace monorepo
│   ├── apps/
│   │   ├── patient-portal/             # React + TS + Vite (port 5173)
│   │   ├── doctor-portal/              # React + TS + Vite (port 5174)
│   │   └── admin-portal/               # React + TS + Vite (port 5175)
│   ├── packages/
│   │   ├── ui/                         # Shared accessible UI primitives & PortalShell
│   │   ├── api-client/                 # Centralized Axios client & typed error normalization
│   │   ├── shared-types/               # Canonical TypeScript types aligned w/ DB Design v2.0
│   │   ├── validation/                 # Shared Zod validation schemas
│   │   └── shared-config/              # Shared ESLint & CSS design tokens
│   ├── package.json
│   ├── pnpm-workspace.yaml
│   ├── tsconfig.base.json
│   └── eslint.config.mjs
├── backend/                            # FastAPI Modular Monolith (Python 3.12 + uv)
│   ├── app/
│   │   ├── main.py                     # App factory, probes (/health/live, /health/ready), middleware
│   │   ├── core/                       # config, security, logging, exceptions, dependencies
│   │   ├── api/                        # Versioned /api/v1/ router aggregation
│   │   ├── database/                   # Azure SQL SQLAlchemy 2.x engine, session, Base, health
│   │   ├── modules/                    # 13 vertical domain modules
│   │   ├── integrations/               # Azure Blob, Queue, ACS, Entra JWKS adapters/ports
│   │   └── shared/                     # Constants, pagination/UTC utilities, ASGI middleware
│   ├── migrations/                     # Alembic env.py, script.py.mako, versions/
│   ├── tests/                          # API, unit, and SQL integration test suites
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── .env.example
│   └── Dockerfile
├── functions/                          # Azure Functions Python v2 (Flex Consumption)
│   ├── function_app.py                 # Registers all 4 worker blueprints
│   ├── host.json
│   ├── local.settings.example.json
│   ├── pyproject.toml
│   ├── shared/                         # Deterministic idempotency keys & queue schemas
│   ├── reminder_worker/                # Timer trigger: 24h & 1h appointment reminders
│   ├── cancellation_worker/            # Queue trigger: cancellation post-processing
│   ├── notification_worker/            # Queue trigger: ACS SMS/Email dispatch & retries
│   ├── waiting_list_worker/            # Queue trigger: waiting-list slot offer processing
│   └── tests/                          # Contract & idempotency unit tests
├── infrastructure/                     # Infrastructure as Code (Azure Bicep)
│   ├── bicep/
│   │   ├── main.bicep                  # Resource-group deployment orchestrator
│   │   ├── bicepconfig.json
│   │   ├── modules/                    # 14 modular Bicep resource templates
│   │   └── parameters/                 # dev.bicepparam, test.bicepparam, prod.bicepparam
│   ├── networking/                     # VNet subnet & private DNS documentation
│   └── environments/                   # dev/, test/, prod/ environment baselines
├── pipelines/                          # Azure DevOps YAML CI/CD definitions
│   ├── frontend-ci.yml
│   ├── backend-ci.yml
│   ├── database-ci.yml
│   ├── infrastructure-ci.yml
│   └── deployment.yml                  # Multi-stage blue-green release & auto swap-back
├── docs/
│   ├── reference/                      # Uploaded BRD, DB Design v2.0, Portal specs, Diagram
│   ├── architecture/                   # System, Modular Monolith, Structure, ADRs
│   ├── api/                            # API standards & versioning
│   ├── database/                       # 27-table schema-to-module mapping & gap log
│   ├── security/                       # Identity, RBAC, encryption, audit, dev auth guardrails
│   └── deployment/                     # Local development & Azure deployment guides
├── scripts/                            # Windows PowerShell helper scripts
├── tests/
│   └── e2e/                            # Playwright E2E configuration & smoke tests
├── .github/                            # PR template & governance checklist
├── .gitignore
├── .editorconfig
├── .pre-commit-config.yaml
├── .env.example
├── docker-compose.yml
├── Makefile
├── README.md
└── AGENTS.md
```

## Phase 1 Structural Refinements (Documented Justifications)
1. **No empty dummy module files:** Only purposeful Phase 1 files (`__init__.py` ownership metadata + `router.py` versioned route group) exist under `backend/app/modules/*` until Phases 2–9 implement models/services/repositories.
2. **Added `app-configuration.bicep`:** Aligns IaC with the Architecture Diagram's 4 private endpoints (SQL, Storage, Key Vault, App Configuration) and BRD BR-11 feature flags.
3. **Added `azurite` in `docker-compose.yml`:** Allows local Blob Storage, Queue Storage, and Azure Functions testing without live Azure cloud accounts.
4. **Added `scripts/*.ps1` alongside `Makefile`:** Enables native Windows PowerShell validation without requiring GNU `make` or WSL.
