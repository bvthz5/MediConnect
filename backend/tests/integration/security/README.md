# M2.2H-C3.7B Two-Hospital Security Test Fixtures

Deterministic, synthetic-only fixture package for SQL Server Row-Level Security (RLS) runtime validation against `MediConnectDev_PostM1_Test`.

## Safety Boundaries

- **No import-time DB execution:** Importing any module in this package performs zero SQL queries or writes.
- **Explicit opt-in required:** `guarded_security_test_session()` requires `RUN_DB_INTEGRATION_TESTS=1` and rejects `MediConnectDev`, production/Azure names, and any database other than `MediConnectDev_PostM1_Test`.
- **Transaction & context isolation:** Live sessions wrap mutations in an outer transaction that always rolls back and explicitly execute `EXEC sec.usp_clear_tenant_context` in `finally`.
- **Synthetic identifiers only:** All hospitals use `SYNTH_RLS_*` and all identities use `synth-rls-*` / `@rls-test.mediconnect.invalid`.

## Validation

Run pure in-memory fixture integrity tests without touching SQL Server:

```powershell
uv run pytest tests/integration/security/test_fixture_integrity.py -v
```
