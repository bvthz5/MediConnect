"""API tests for Hospital Configuration sync, draft saving, and Name Change Governance."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.audit.models import AuditEvent
from app.modules.hospital.dependencies import get_hospital_repository
from app.modules.hospital.models import Hospital
from app.modules.hospital.repository import SqlHospitalRepository
from app.modules.identity.models import UserAccount
from app.shared.constants.statuses import AccountStatus, IdentityProvider
from tests.api.test_hospital_operations import (
    FakeGraphProvider,
    hospital_ops_world,  # noqa: F401
)
from tests.tenant_support import HOSPITAL_A, HOSPITAL_B, TwoHospitalWorld, headers


def _ensure_name_change_table(
    sf: sessionmaker[Session], world: TwoHospitalWorld | None = None
) -> None:
    with sf() as db:
        cols = [
            row[1]
            for row in db.execute(text("PRAGMA table_info(HospitalConfiguration)")).all()
        ]
        if "Description" not in cols:
            db.execute(text("ALTER TABLE HospitalConfiguration ADD COLUMN Description TEXT NULL"))
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS HospitalNameChangeRequest (
                    RequestID INTEGER PRIMARY KEY AUTOINCREMENT,
                    HospitalID INTEGER NOT NULL,
                    RequestedByUserID INTEGER NOT NULL,
                    CurrentHospitalName TEXT NOT NULL,
                    ProposedHospitalName TEXT NOT NULL,
                    Reason TEXT NOT NULL,
                    SupportingDocumentRef TEXT NULL,
                    RequestStatus TEXT NOT NULL DEFAULT 'Pending',
                    ReviewedByUserID INTEGER NULL,
                    DecisionReason TEXT NULL,
                    ReviewedAt TEXT NULL,
                    CreatedAt TEXT NOT NULL DEFAULT (datetime('now')),
                    UpdatedAt TEXT NOT NULL DEFAULT (datetime('now'))
                )
                """
            )
        )
        if db.get(UserAccount, 4) is None:
            db.add(
                UserAccount(
                    user_id=4,
                    identity_provider=IdentityProvider.ENTRA_ID.value,
                    external_subject_id="sup-001",
                    email="sup-001@mediconnect.invalid",
                    display_name="Platform SuperAdmin",
                    account_status=AccountStatus.ACTIVE.value,
                )
            )
        db.commit()
    if world is not None:

        def _override_hospital_repo() -> Generator[SqlHospitalRepository, None, None]:
            db = sf()
            try:
                yield SqlHospitalRepository(db)
            finally:
                db.close()

        world.app.dependency_overrides[get_hospital_repository] = _override_hospital_repo


def test_config_auto_populates_from_hospital_and_supports_partial_drafts(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],  # noqa: F811
) -> None:
    world, sf, _graph = hospital_ops_world
    _ensure_name_change_table(sf, world)
    h_a = headers("admin_a", HOSPITAL_A)

    # 1. Initially HospitalConfiguration has zero rows, yet dbo.Hospital has identity!
    initial = world.client.get("/api/v1/hospital/configuration", headers=h_a)
    assert initial.status_code == 200
    body = initial.json()
    assert body["hospital_identity"]["hospital_code"] == "MEDICONNECT_A"
    assert body["hospital_identity"]["hospital_name"] == "MediConnect Test Hospital A"
    assert body["profile"]["name"] == "MediConnect Test Hospital A"
    assert body["profile"]["registration_number"] == "REG-A-001"
    assert body["is_complete"] is False
    assert body["is_active"] is False
    assert "hospital.contact.email" in body["missing_required_fields"]
    assert "hospital.profile.name" not in body["missing_required_fields"]

    # 2. Invalid email in draft is rejected
    bad_draft = world.client.put(
        "/api/v1/hospital/configuration/draft",
        headers=h_a,
        json={"contact": {"email": "not-an-email"}},
    )
    assert bad_draft.status_code == 422

    # 3. Partial draft save persists email without wiping identity or requiring full address
    draft1 = world.client.put(
        "/api/v1/hospital/configuration/draft",
        headers=h_a,
        json={"contact": {"email": "ops@hospital-a.org"}},
    )
    assert draft1.status_code == 200
    d1_body = draft1.json()
    assert d1_body["contact"]["email"] == "ops@hospital-a.org"
    assert d1_body["profile"]["name"] == "MediConnect Test Hospital A"
    assert d1_body["is_complete"] is False

    # 4. Second partial draft preserves email while adding city
    draft2 = world.client.put(
        "/api/v1/hospital/configuration/draft",
        headers=h_a,
        json={"address": {"city": "Kottayam"}},
    )
    assert draft2.status_code == 200
    d2_body = draft2.json()
    assert d2_body["contact"]["email"] == "ops@hospital-a.org"
    assert d2_body["address"]["city"] == "Kottayam"

    # 5. HospitalAdmin cannot rename hospital via upsert_configuration or PUT /profile
    upsert_attempt = world.client.put(
        "/api/v1/hospital/configuration",
        headers=h_a,
        json={
            "profile": {"name": "Sneaky Rename", "registration_number": "FAKE-REG"},
            "contact": {"email": "ops@hospital-a.org", "phone": "+91 80 1234 5678"},
            "address": {
                "line1": "100 Main Rd",
                "city": "Kottayam",
                "state": "Kerala",
                "country": "India",
                "postal_code": "686001",
            },
        },
    )
    assert upsert_attempt.status_code == 200
    assert upsert_attempt.json()["profile"]["name"] == "MediConnect Test Hospital A"
    with sf() as db:
        hosp = db.execute(select(Hospital).where(Hospital.hospital_id == HOSPITAL_A)).scalar_one()
        assert hosp.hospital_name == "MediConnect Test Hospital A"
        assert hosp.registration_number == "REG-A-001"


def test_hospital_name_change_governance_workflow(
    hospital_ops_world: tuple[TwoHospitalWorld, sessionmaker[Session], FakeGraphProvider],  # noqa: F811
) -> None:
    world, sf, _graph = hospital_ops_world
    _ensure_name_change_table(sf, world)
    h_a = headers("admin_a", HOSPITAL_A)
    h_b = headers("admin_b", HOSPITAL_B)
    sup = headers("superadmin")

    # 1. Submit valid name change request as HospitalAdmin A
    req_res = world.client.post(
        "/api/v1/hospital/name-change-requests",
        headers=h_a,
        json={
            "proposed_hospital_name": "Apollo Medical Centre, Kottayam",
            "reason": "Official state healthcare registration name update 2026.",
            "supporting_document_ref": "https://docs.example.org/cert-2026.pdf",
        },
    )
    assert req_res.status_code == 201
    req_id = req_res.json()["request_id"]
    assert req_res.json()["request_status"] == "Pending"

    # 2. Duplicate pending request for same hospital is rejected (409)
    dup_res = world.client.post(
        "/api/v1/hospital/name-change-requests",
        headers=h_a,
        json={
            "proposed_hospital_name": "Another Name",
            "reason": "Trying to submit duplicate pending request.",
        },
    )
    assert dup_res.status_code == 409

    # 3. Cross-hospital admin B cannot see or cancel Hospital A's request
    b_reqs = world.client.get("/api/v1/hospital/name-change-requests", headers=h_b)
    assert b_reqs.json()["total"] == 0
    assert (
        world.client.post(
            f"/api/v1/hospital/name-change-requests/{req_id}/cancel",
            headers=h_b,
        ).status_code
        == 404
    )

    # 4. HospitalAdmin cannot approve their own request (403)
    assert (
        world.client.post(
            f"/api/v1/platform/name-change-requests/{req_id}/approve",
            headers=h_a,
            json={"decision_reason": "Self approval attempt"},
        ).status_code
        == 403
    )

    # 5. SuperAdmin marks UnderReview, then Rejects first request with mandatory reason
    rev = world.client.post(
        f"/api/v1/platform/name-change-requests/{req_id}/review",
        headers=sup,
    )
    assert rev.status_code == 200
    assert rev.json()["request_status"] == "UnderReview"

    rej = world.client.post(
        f"/api/v1/platform/name-change-requests/{req_id}/reject",
        headers=sup,
        json={"decision_reason": "Certificate scan is expired."},
    )
    assert rej.status_code == 200
    assert rej.json()["request_status"] == "Rejected"

    # Original name preserved
    with sf() as db:
        hosp = db.execute(select(Hospital).where(Hospital.hospital_id == HOSPITAL_A)).scalar_one()
        assert hosp.hospital_name == "MediConnect Test Hospital A"

    # 6. Resubmit and SuperAdmin Approves -> updates dbo.Hospital.HospitalName, preserves ID & Code
    req2 = world.client.post(
        "/api/v1/hospital/name-change-requests",
        headers=h_a,
        json={
            "proposed_hospital_name": "Apollo Medical Centre, Kottayam",
            "reason": "Verified 2026 state registration certificate attached.",
        },
    )
    assert req2.status_code == 201
    req2_id = req2.json()["request_id"]

    app_res = world.client.post(
        f"/api/v1/platform/name-change-requests/{req2_id}/approve",
        headers=sup,
        json={"decision_reason": "Verified against state medical registry."},
    )
    assert app_res.status_code == 200
    assert app_res.json()["request_status"] == "Approved"

    with sf() as db:
        hosp_after = db.execute(
            select(Hospital).where(Hospital.hospital_id == HOSPITAL_A)
        ).scalar_one()
        assert hosp_after.hospital_id == HOSPITAL_A
        assert hosp_after.hospital_code == "MEDICONNECT_A"
        assert hosp_after.hospital_name == "Apollo Medical Centre, Kottayam"
        audits = (
            db.execute(
                select(AuditEvent.event_type).where(AuditEvent.hospital_id == HOSPITAL_A)
            )
            .scalars()
            .all()
        )
        assert "HospitalNameChangeApproved" in audits
        assert "HospitalNameChangeRejected" in audits
