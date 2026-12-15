## Summary
<!-- Concise description of what changed and why. Link the Azure Boards work item (AB#<id>). -->

- Azure Boards Work Item: `AB#`
- Phase / Sprint:

## Scope & Architecture Checklist
- [ ] Preserves Modular Monolith boundaries (no microservices split; no direct FastAPI/Azure SDK imports in domain/service layers)
- [ ] Preserves Microsoft Azure SQL + SQLAlchemy 2.x + Alembic baseline (no PostgreSQL/SQLite production replacement)
- [ ] Keeps out-of-scope domains excluded (no pharmacy, lab, inpatient/beds, billing, insurance, HL7 FHIR, multi-hospital)
- [ ] No hardcoded secrets, real credentials, or real patient data (demo/fictional data only)
- [ ] Backend enforces authentication & authorization independently of frontend route guards

## Verification Evidence
- [ ] Backend: `ruff check`, `mypy`, `pytest`
- [ ] Frontend: `pnpm -r typecheck`, `pnpm -r lint`, `pnpm -r test`, `pnpm -r build`
- [ ] Database / Migrations: Alembic validated (backward-compatible expand/contract where applicable)
- [ ] Infrastructure: `az bicep build` / `what-if` validated (if `infrastructure/` modified)
