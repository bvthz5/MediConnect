"""Tests for durable, distributed TokenRevocationStore across processes & failure modes."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.core.exceptions import AuthenticationError
from app.core.security import TokenVerifier
from app.core.token_revocation import (
    TokenRevocationStore,
    TokenRevocationUnavailableError,
    configure_token_revocation_store,
    get_token_revocation_store,
)


def _create_revocation_sqlite(db_path: Path) -> sessionmaker:
    engine = create_engine(f"sqlite:///{db_path}", future=True)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE TokenRevocation (
                    RevocationKey VARCHAR(260) PRIMARY KEY,
                    RevokedAtEpoch FLOAT NOT NULL,
                    ExpiresAtEpoch FLOAT NOT NULL
                )
                """
            )
        )
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_distributed_database_revocation_across_workers_and_fail_closed(tmp_path: Path) -> None:
    db_path = tmp_path / "revocation.db"
    factory = _create_revocation_sqlite(db_path)

    # Worker 1 & Worker 2 share the same durable DB store (simulating 2 Uvicorn workers / instances)
    worker1 = TokenRevocationStore(fail_closed=True)
    worker1.configure_database_backend(factory, fail_closed=True)
    worker2 = TokenRevocationStore(fail_closed=True)
    worker2.configure_database_backend(factory, fail_closed=True)

    # 1. Single-session token revocation in worker1 is immediately visible in worker2
    worker1.revoke_token("tok-user-a-1", jti="jti-a-1", expires_at=time.time() + 300)
    assert worker2.is_token_revoked("tok-user-a-1", jti="jti-a-1") is True
    assert worker2.is_token_revoked("tok-user-b-1", jti="jti-b-1") is False

    # 2. Subject-wide revocation in worker1 blocks older tokens for user-a in worker2,
    #    while leaving user-b unaffected
    now = time.time()
    worker1.revoke_subject("oid-user-a", ttl_seconds=300)
    assert worker2.is_subject_revoked("oid-user-a", issued_at=now - 10) is True
    assert worker2.is_subject_revoked("oid-user-a", issued_at=time.time() + 10) is False
    assert worker2.is_subject_revoked("oid-user-b", issued_at=now - 10) is False

    # 3. Cross-process durability: a brand-new Python process reads the same revocation
    backend_dir = Path(__file__).resolve().parents[2]
    check_code = (
        "import sys; sys.path.insert(0, '.'); "
        "from sqlalchemy import create_engine; from sqlalchemy.orm import sessionmaker; "
        "from app.core.token_revocation import TokenRevocationStore; "
        f"eng = create_engine('sqlite:///{db_path.as_posix()}', future=True); "
        "sf = sessionmaker(bind=eng, autoflush=False, autocommit=False); "
        "st = TokenRevocationStore(fail_closed=True); "
        "st.configure_database_backend(sf, fail_closed=True); "
        "assert st.is_token_revoked('tok-user-a-1', jti='jti-a-1') is True; "
        "assert st.is_subject_revoked('oid-user-a') is True; "
        "assert st.is_subject_revoked('oid-user-b') is False; "
        "print('CROSS_PROCESS_OK')"
    )
    proc = subprocess.run(  # noqa: S603
        [sys.executable, "-c", check_code],
        cwd=str(backend_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "CROSS_PROCESS_OK" in proc.stdout

    # 4. Fail-closed when revocation database is unavailable
    broken_factory = _create_revocation_sqlite(tmp_path / "missing_table.db")
    with broken_factory() as db:
        db.execute(text("DROP TABLE TokenRevocation"))
        db.commit()
    worker_broken = TokenRevocationStore(fail_closed=True)
    worker_broken.configure_database_backend(broken_factory, fail_closed=True)
    with pytest.raises(TokenRevocationUnavailableError):
        worker_broken.is_token_revoked("any-token")

    # EntraJwtVerifier converts unavailable revocation store into HTTP 401 AuthenticationError
    store = get_token_revocation_store()
    store.configure_database_backend(broken_factory, fail_closed=True)
    try:
        verifier = TokenVerifier(
            Settings(_env_file=None, environment="local", auth_mode="entra")  # type: ignore[call-arg]
        )
        with pytest.raises(AuthenticationError, match="revocation state"):
            import asyncio

            asyncio.run(verifier.verify_bearer_token("header.payload.sig"))
    finally:
        store.configure_memory_backend(fail_closed=True)


def test_production_config_requires_durable_fail_closed_revocation() -> None:
    prod_base: dict[str, Any] = {
        "_env_file": None,
        "environment": "production",
        "debug": False,
        "database_provider": "azure_sql",
        "database_url": (
            "mssql+pyodbc://@sql-mc-prod.database.windows.net:1433/MediConnectProd"
            "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
        ),
        "db_auth_mode": "entra_managed_identity",
        "azure_client_id": "11111111-2222-3333-4444-555555555555",
        "db_encrypt": True,
        "db_trust_server_certificate": False,
        "auth_mode": "entra",
        "entra_staff_tenant_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        "entra_staff_client_id": "22222222-3333-4444-5555-666666666666",
        "entra_staff_audience": "api://mediconnect-api",
        "entra_patient_tenant_id": "ffffffff-1111-2222-3333-444444444444",
        "entra_patient_client_id": "33333333-4444-5555-6666-777777777777",
        "entra_patient_subdomain": "mediconnectpatients",
        "entra_patient_audience": "api://mediconnect-api",
    }
    with pytest.raises(ValueError, match="memory"):
        Settings(**prod_base, token_revocation_backend="memory")
    with pytest.raises(ValueError, match="TOKEN_REVOCATION_FAIL_CLOSED"):
        Settings(
            **prod_base,
            token_revocation_backend="database",
            token_revocation_fail_closed=False,
        )
    with pytest.raises(ValueError, match="REDIS_URL"):
        Settings(**prod_base, token_revocation_backend="redis", redis_url="")

    valid = Settings(**prod_base, token_revocation_backend="database")
    assert valid.token_revocation_backend == "database"
    assert valid.token_revocation_fail_closed is True
    _ = configure_token_revocation_store(valid)
