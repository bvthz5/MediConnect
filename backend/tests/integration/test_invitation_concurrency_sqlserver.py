"""Real Azure SQL Server multi-engine concurrency tests for B2B invitation & identity locking.

Targets ONLY the dedicated disposable Azure SQL test database
(`MediConnect_InviteConcurrency_Test`), NEVER `MediConnect` or `MediConnectDev`.
Requires `RUN_DB_INTEGRATION_TESTS=1` and `AZURE_SQL_INVITE_TEST_URL` (for the
scoped `db_owner` test login on `MediConnect_InviteConcurrency_Test`).
"""

from __future__ import annotations

import os
import threading
import uuid
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt
import pytest
from sqlalchemy import create_engine, func, pool, select, text
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.config import Settings
from app.core.exceptions import ConflictError
from app.integrations.email import (
    EntraB2BInvitationProvider,
    GraphInvitationRequest,
    GraphInvitationResult,
    MicrosoftGraphInvitationProvider,
)
from app.modules.hospital import invitation_selector
from app.modules.hospital import operations_service as ops_service_mod
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.invitation_selector import acquire_db_invitation_write_lock
from app.modules.hospital.models import (
    Hospital,
    HospitalAdminInvitation,
    HospitalMembership,
)
from app.modules.hospital.operations_schemas import (
    HospitalDoctorCreateRequest,
    HospitalStaffInviteRequest,
)
from app.modules.hospital.operations_service import HospitalOperationsService
from app.modules.identity.models import Role, UserAccount
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.platform import service as platform_service_mod
from app.modules.platform.schemas import PlatformHospitalAdminInviteRequest
from app.modules.platform.service import PlatformRepository, PlatformService
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, IdentityProvider

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION_TESTS") != "1" or not os.getenv("AZURE_SQL_INVITE_TEST_URL"),
    reason=(
        "Set RUN_DB_INTEGRATION_TESTS=1 and AZURE_SQL_INVITE_TEST_URL to run live "
        "Azure SQL invitation concurrency tests."
    ),
)


class _CountingGraphProvider(EntraB2BInvitationProvider):
    def __init__(self, *, hold_first: bool = False, raise_on_call: bool = False) -> None:
        self.calls: list[GraphInvitationRequest] = []
        self.lock = threading.Lock()
        self.hold_first = hold_first
        self.raise_on_call = raise_on_call
        self.entered = threading.Event()
        self.release = threading.Event()

    def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
        with self.lock:
            self.calls.append(request)
            idx = len(self.calls)
        if self.hold_first and idx == 1:
            self.entered.set()
            self.release.wait(timeout=15)
        if self.raise_on_call:
            raise RuntimeError("Simulated worker crash/network failure during Graph call")
        return GraphInvitationResult(
            outcome="invitation_created",
            http_status=201,
            graph_invitation_id=f"azsql-graph-{uuid.uuid4().hex[:12]}",
            invited_user_oid=f"azsql-oid-{uuid.uuid4().hex[:12]}",
            invite_redeem_url="https://login.microsoftonline.com/redeem?id=azsql",
            graph_status="PendingAcceptance",
            graph_request_id=f"azsql-req-{idx}",
            graph_correlation_id=f"azsql-corr-{idx}",
            delivery_mode="graph_b2b_invitation",
            email_delivery_status="graph_native",
        )


def test_azure_sql_multi_engine_invitation_concurrency(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify real SQL Server sp_getapplock, filtered indexes, and lease recovery."""
    test_url = os.environ["AZURE_SQL_INVITE_TEST_URL"]
    assert "MediConnect_InviteConcurrency_Test" in test_url

    engine_w1 = create_engine(test_url, poolclass=pool.NullPool, future=True)
    engine_w2 = create_engine(test_url, poolclass=pool.NullPool, future=True)

    try:
        # Verify target database name is strictly the disposable test DB
        with engine_w1.connect() as conn:
            db_name = conn.execute(text("SELECT DB_NAME()")).scalar_one()
            assert db_name == "MediConnect_InviteConcurrency_Test"

        # Seed minimal test hospital & actor in disposable DB (idempotent)
        run_tag = uuid.uuid4().hex[:8]
        with Session(engine_w1, future=True) as s:
            for r_id, r_name in (
                (1, RoleName.SUPER_ADMIN.value),
                (2, RoleName.HOSPITAL_ADMIN.value),
                (3, RoleName.DOCTOR.value),
            ):
                existing_role = s.execute(
                    select(Role).where(Role.role_name == r_name)
                ).scalar_one_or_none()
                if existing_role is None:
                    s.execute(
                        text(
                            "SET IDENTITY_INSERT dbo.Role ON; "
                            "INSERT INTO dbo.Role (RoleID, RoleName) VALUES (:id, :name); "
                            "SET IDENTITY_INSERT dbo.Role OFF;"
                        ),
                        {"id": r_id, "name": r_name},
                    )
            hosp = s.execute(
                select(Hospital).where(Hospital.hospital_code == "MC_AZTEST")
            ).scalar_one_or_none()
            if hosp is None:
                hosp = Hospital(
                    hospital_code="MC_AZTEST",
                    hospital_name="Azure Test Hospital",
                    registration_number="REG-AZTEST-01",
                )
                s.add(hosp)
                s.flush()
            hosp_id = hosp.hospital_id

            actor = s.execute(
                select(UserAccount).where(
                    UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                    UserAccount.external_subject_id == "aztest-sup-001",
                )
            ).scalar_one_or_none()
            if actor is None:
                actor = UserAccount(
                    identity_provider=IdentityProvider.ENTRA_ID.value,
                    external_subject_id="aztest-sup-001",
                    email="aztest.super@mediconnect.local",
                    display_name="Azure Test SuperAdmin",
                    account_status=AccountStatus.ACTIVE.value,
                )
                s.add(actor)
                s.flush()
            actor_id = actor.user_id
            s.commit()

        # Bypass all in-process locks so ONLY Azure SQL sp_getapplock + filtered indexes protect
        monkeypatch.setattr(
            platform_service_mod, "_get_invite_email_lock", lambda _e: nullcontext()
        )
        monkeypatch.setattr(
            platform_service_mod, "acquire_invitation_resend_slot", lambda _m: nullcontext()
        )
        monkeypatch.setattr(
            ops_service_mod, "_get_staff_invite_email_lock", lambda _e: nullcontext()
        )
        monkeypatch.setattr(
            ops_service_mod, "acquire_invitation_resend_slot", lambda _m: nullcontext()
        )

        sa_principal = AuthenticatedPrincipal(
            user_id=actor_id,
            subject_id="aztest-sup-001",
            identity_provider=IdentityProvider.ENTRA_ID,
            roles=frozenset({RoleName.SUPER_ADMIN.value}),
            account_status=AccountStatus.ACTIVE.value,
            email="aztest.super@mediconnect.local",
            display_name="Azure Test SuperAdmin",
            mfa_verified=True,
        )
        ha_ctx = HospitalContext(
            hospital_id=hosp_id,
            hospital_code="MC_AZTEST",
            user_id=actor_id,
            effective_role=RoleName.HOSPITAL_ADMIN,
            hospital_name="Azure Test Hospital",
        )

        # 1. Rollback & lock release on Azure SQL sp_getapplock
        entered_lock = threading.Event()
        release_lock = threading.Event()
        lock_outcomes: list[str] = []

        def _lock_w1() -> None:
            with Session(engine_w1, future=True) as s1:
                acquire_db_invitation_write_lock(s1, f"entra:lock-{run_tag}@hospital.org")
                entered_lock.set()
                release_lock.wait(timeout=15)
                s1.rollback()
                lock_outcomes.append("w1_rollback")

        def _lock_w2() -> None:
            assert entered_lock.wait(timeout=15)
            with Session(engine_w2, future=True) as s2:
                try:
                    acquire_db_invitation_write_lock(s2, f"entra:lock-{run_tag}@hospital.org")
                    lock_outcomes.append("w2_unexpected")
                except ConflictError:
                    lock_outcomes.append("w2_conflict")
                finally:
                    release_lock.set()

        tl1 = threading.Thread(target=_lock_w1)
        tl2 = threading.Thread(target=_lock_w2)
        tl1.start()
        tl2.start()
        tl1.join(timeout=20)
        tl2.join(timeout=20)
        assert sorted(lock_outcomes) == ["w1_rollback", "w2_conflict"]

        # After rollback, Engine 2 can acquire the same lock immediately
        with Session(engine_w2, future=True) as s2:
            acquire_db_invitation_write_lock(s2, f"entra:lock-{run_tag}@hospital.org")
            s2.rollback()

        # 2. Concurrent HospitalAdmin invitations on two independent Azure SQL engines
        email_ha = f"az.concurrent.ha.{run_tag}@hospital.org"
        graph_ha = _CountingGraphProvider()
        b_ha = threading.Barrier(2)
        res_ha: list[str] = []

        def _run_ha(eng: Any) -> None:
            with Session(eng, future=True) as s:
                svc = PlatformService(PlatformRepository(s), invitation_provider=graph_ha)
                b_ha.wait(timeout=10)
                try:
                    svc.invite_hospital_admin(
                        sa_principal,
                        PlatformHospitalAdminInviteRequest(
                            hospital_id=hosp_id,
                            full_name="Azure Concurrent Admin",
                            email=email_ha,
                        ),
                        correlation_id=f"az-ha-{run_tag}",
                    )
                    res_ha.append("ok")
                except ConflictError:
                    res_ha.append("conflict")

        t1 = threading.Thread(target=_run_ha, args=(engine_w1,))
        t2 = threading.Thread(target=_run_ha, args=(engine_w2,))
        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)
        assert sorted(res_ha) == ["conflict", "ok"]
        assert len(graph_ha.calls) == 1

        with Session(engine_w1, future=True) as s:
            assert (
                s.execute(
                    select(func.count(UserAccount.user_id)).where(UserAccount.email == email_ha)
                ).scalar_one()
                == 1
            )
            m_id = s.execute(
                select(HospitalMembership.membership_id)
                .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
                .where(UserAccount.email == email_ha)
            ).scalar_one()

        # 3. HospitalAdmin vs Doctor using the same identity concurrently
        email_hd = f"az.hadoc.{run_tag}@hospital.org"
        graph_hd = _CountingGraphProvider()
        b_hd = threading.Barrier(2)
        res_hd: list[str] = []

        def _hd_doc() -> None:
            with Session(engine_w1, future=True) as s:
                svc = HospitalOperationsService(s, invitation_provider=graph_hd)
                b_hd.wait(timeout=10)
                svc.create_doctor(
                    ha_ctx,
                    HospitalDoctorCreateRequest(
                        first_name="Azure",
                        last_name="Doctor",
                        email=email_hd,
                        professional_registration_no=f"REG-AZ-{run_tag}-1",
                        send_invitation=True,
                    ),
                    correlation_id=f"az-hd-doc-{run_tag}",
                )
                res_hd.append("doc_ok")

        def _hd_admin() -> None:
            with Session(engine_w2, future=True) as s:
                svc = PlatformService(PlatformRepository(s), invitation_provider=graph_hd)
                b_hd.wait(timeout=10)
                svc.invite_hospital_admin(
                    sa_principal,
                    PlatformHospitalAdminInviteRequest(
                        hospital_id=hosp_id,
                        full_name="Azure Doctor",
                        email=email_hd,
                    ),
                    correlation_id=f"az-hd-adm-{run_tag}",
                )
                res_hd.append("adm_ok")

        t3 = threading.Thread(target=_hd_doc)
        t4 = threading.Thread(target=_hd_admin)
        t3.start()
        t4.start()
        t3.join(timeout=30)
        t4.join(timeout=30)
        assert sorted(res_hd) == ["adm_ok", "doc_ok"]
        with Session(engine_w1, future=True) as s:
            assert (
                s.execute(
                    select(func.count(UserAccount.user_id)).where(UserAccount.email == email_hd)
                ).scalar_one()
                == 1
            )

        # 4. Hospital Staff vs Doctor using the same identity concurrently
        email_sd = f"az.staffdoc.{run_tag}@hospital.org"
        graph_sd = _CountingGraphProvider()
        b_sd = threading.Barrier(2)
        res_sd: list[str] = []

        def _sd_doc() -> None:
            with Session(engine_w1, future=True) as s:
                svc = HospitalOperationsService(s, invitation_provider=graph_sd)
                b_sd.wait(timeout=10)
                try:
                    svc.create_doctor(
                        ha_ctx,
                        HospitalDoctorCreateRequest(
                            first_name="Staff",
                            last_name="Doc",
                            email=email_sd,
                            professional_registration_no=f"REG-AZ-{run_tag}-2",
                            send_invitation=False,
                        ),
                        correlation_id=f"az-sd-doc-{run_tag}",
                    )
                    res_sd.append("doc_ok")
                except ConflictError:
                    res_sd.append("doc_conflict")

        def _sd_staff() -> None:
            with Session(engine_w2, future=True) as s:
                svc = HospitalOperationsService(s, invitation_provider=graph_sd)
                b_sd.wait(timeout=10)
                try:
                    svc.invite_staff(
                        ha_ctx,
                        HospitalStaffInviteRequest(
                            full_name="Staff Doc",
                            email=email_sd,
                            role_name="Doctor",
                        ),
                        correlation_id=f"az-sd-staff-{run_tag}",
                    )
                    res_sd.append("staff_ok")
                except ConflictError:
                    res_sd.append("staff_conflict")

        t5 = threading.Thread(target=_sd_doc)
        t6 = threading.Thread(target=_sd_staff)
        t5.start()
        t6.start()
        t5.join(timeout=30)
        t6.join(timeout=30)
        assert sorted(res_sd) in (["doc_ok", "staff_conflict"], ["doc_ok", "staff_ok"])
        with Session(engine_w1, future=True) as s:
            assert (
                s.execute(
                    select(func.count(UserAccount.user_id)).where(UserAccount.email == email_sd)
                ).scalar_one()
                == 1
            )

        # 5. Concurrent resend requests + lease expiry & recovery on Azure SQL
        with Session(engine_w1, future=True) as s:
            inv_row = s.execute(
                select(HospitalAdminInvitation).where(
                    HospitalAdminInvitation.membership_id == m_id
                )
            ).scalar_one()
            inv_row.last_sent_at = datetime.now(UTC) - timedelta(seconds=120)
            s.commit()

        graph_resend = _CountingGraphProvider(hold_first=True)
        res_resend: list[str] = []

        def _resend_w1() -> None:
            with Session(engine_w1, future=True) as s:
                svc = PlatformService(PlatformRepository(s), invitation_provider=graph_resend)
                svc.resend_hospital_admin_invitation(sa_principal, m_id, f"az-res-w1-{run_tag}")
                res_resend.append("w1_ok")

        def _resend_w2() -> None:
            assert graph_resend.entered.wait(timeout=15)
            with Session(engine_w2, future=True) as s:
                svc = PlatformService(PlatformRepository(s), invitation_provider=graph_resend)
                try:
                    svc.resend_hospital_admin_invitation(
                        sa_principal, m_id, f"az-res-w2-{run_tag}"
                    )
                    res_resend.append("w2_ok")
                except ConflictError:
                    res_resend.append("w2_conflict")
                finally:
                    graph_resend.release.set()

        tr1 = threading.Thread(target=_resend_w1)
        tr2 = threading.Thread(target=_resend_w2)
        tr1.start()
        tr2.start()
        tr1.join(timeout=30)
        tr2.join(timeout=30)
        assert sorted(res_resend) == ["w1_ok", "w2_conflict"]
        assert len(graph_resend.calls) == 1

        # Lease expiry recovery
        with Session(engine_w1, future=True) as s:
            inv_row = s.execute(
                select(HospitalAdminInvitation).where(
                    HospitalAdminInvitation.membership_id == m_id
                )
            ).scalar_one()
            inv_row.last_sent_at = datetime.now(UTC) - timedelta(seconds=120)
            inv_row.delivery_detail = invitation_selector.make_dispatch_lock_detail("az-crashed")
            inv_row.updated_at = datetime.now(UTC) - timedelta(
                seconds=invitation_selector.DISPATCH_LEASE_TTL_SECONDS + 30
            )
            s.commit()

        with Session(engine_w2, future=True) as s:
            svc = PlatformService(PlatformRepository(s), invitation_provider=graph_resend)
            reclaimed = svc.resend_hospital_admin_invitation(
                sa_principal, m_id, f"az-reclaim-{run_tag}"
            )
            assert reclaimed.email_delivery_status == "invitation_created"
            assert len(graph_resend.calls) == 2

        # 6. Worker failure after reservation commit clears lease cleanly
        email_crash = f"az.crash.{run_tag}@hospital.org"
        graph_crash = _CountingGraphProvider(raise_on_call=True)
        with Session(engine_w1, future=True) as s:
            svc = PlatformService(PlatformRepository(s), invitation_provider=graph_crash)
            with pytest.raises(RuntimeError, match="Simulated worker crash"):
                svc.invite_hospital_admin(
                    sa_principal,
                    PlatformHospitalAdminInviteRequest(
                        hospital_id=hosp_id,
                        full_name="Crash Test",
                        email=email_crash,
                    ),
                    correlation_id=f"az-crash-{run_tag}",
                )
        with Session(engine_w2, future=True) as s:
            inv_crash = s.execute(
                select(HospitalAdminInvitation).where(
                    HospitalAdminInvitation.invited_email == email_crash
                )
            ).scalar_one()
            assert not (inv_crash.delivery_detail or "").startswith(
                invitation_selector.DISPATCH_LOCK_PREFIX
            )

        # 7. Graph ReadTimeout after submission: zero auto-retry, persisted as ambiguous timeout
        cfg = Settings(
            _env_file=None,  # type: ignore[call-arg]
            environment="local",
            auth_mode="entra",
            email_provider="microsoft_graph",
            graph_tenant_id="11111111-1111-1111-1111-111111111111",
            graph_client_id="22222222-2222-2222-2222-222222222222",
            graph_auth_mode="managed_identity",
            mediconnect_invitation_redirect_url="https://admin.mediconnect.example/onboarding/invitation",
        )
        token_with_role = jwt.encode(
            {"aud": "https://graph.microsoft.com", "roles": ["User.Invite.All"]},
            "test-signing-key-at-least-32-bytes-long!!",
            algorithm="HS256",
        )
        timeout_calls = 0

        def _timeout_transport(request: httpx.Request) -> httpx.Response:
            nonlocal timeout_calls
            timeout_calls += 1
            raise httpx.ReadTimeout("Simulated Graph ReadTimeout", request=request)

        timeout_provider = MicrosoftGraphInvitationProvider(
            cfg,
            http_client=httpx.Client(transport=httpx.MockTransport(_timeout_transport)),
            token_provider=lambda: token_with_role,
        )
        email_to = f"az.timeout.{run_tag}@hospital.org"
        with Session(engine_w1, future=True) as s:
            svc = PlatformService(PlatformRepository(s), invitation_provider=timeout_provider)
            to_res = svc.invite_hospital_admin(
                sa_principal,
                PlatformHospitalAdminInviteRequest(
                    hospital_id=hosp_id,
                    full_name="Timeout Test",
                    email=email_to,
                ),
                correlation_id=f"az-to-{run_tag}",
            )
            assert timeout_calls == 1
            assert to_res.email_delivery_status == "delivery_failed"
            assert to_res.membership.graph_error_code == "graph_timeout_ambiguous"
    finally:
        engine_w1.dispose()
        engine_w2.dispose()
