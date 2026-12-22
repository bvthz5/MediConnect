"""Pure in-memory validation tests for M2.2H-C3.7B two-hospital synthetic fixtures."""

import pytest

from app.core.config import Settings
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AccountStatus, HospitalStatus
from tests.integration.security.conftest import (
    DISPOSABLE_DB_NAME,
    PROTECTED_MAIN_DB_NAME,
    FixtureSafetyError,
    build_two_hospital_fixture_bundle,
    validate_fixture_environment_opt_in,
    validate_synthetic_bundle_markers,
)
from tests.integration.security.fixtures.clinical_records import STRICT_TENANT_TABLES
from tests.integration.security.fixtures.hospitals import SYNTHETIC_HOSPITAL_KEY_PREFIX
from tests.integration.security.fixtures.identities import (
    SYNTHETIC_EMAIL_DOMAIN,
    SYNTHETIC_SUBJECT_PREFIX,
)


def _settings_for_db(db_name: str) -> Settings:
    db_url = (
        f"mssql+pyodbc://mediconnect_app:UnusedInMemoryTest!123"
        f"@sql-test.database.windows.net:1433/{db_name}"
        f"?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
        if db_name
        else ""
    )
    return Settings(
        _env_file=None,
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        mediconnect_bootstrap_admin_enabled=False,
        database_url=db_url,
        db_auth_mode="sql_password",
        db_trust_server_certificate=False,
    )


def test_fixture_bundle_is_deterministic() -> None:
    b1 = build_two_hospital_fixture_bundle()
    b2 = build_two_hospital_fixture_bundle()
    assert b1 == b2


def test_fixture_keys_and_synthetic_labels_are_unique() -> None:
    bundle = build_two_hospital_fixture_bundle()
    validate_synthetic_bundle_markers(bundle)

    hosp_a, hosp_b = bundle.hospitals
    assert hosp_a.hospital_code != hosp_b.hospital_code
    assert hosp_a.hospital_name != hosp_b.hospital_name
    assert hosp_a.hospital_status == HospitalStatus.ACTIVE
    assert hosp_b.hospital_status == HospitalStatus.ACTIVE
    assert hosp_a.hospital_code.startswith(SYNTHETIC_HOSPITAL_KEY_PREFIX)
    assert hosp_b.hospital_code.startswith(SYNTHETIC_HOSPITAL_KEY_PREFIX)

    ident_keys = [i.fixture_key for i in bundle.identities]
    subject_ids = [i.external_subject_id for i in bundle.identities]
    emails = [i.email for i in bundle.identities]
    assert len(ident_keys) == len(set(ident_keys)) == 8
    assert len(subject_ids) == len(set(subject_ids)) == 8
    assert len(emails) == len(set(emails)) == 8
    for ident in bundle.identities:
        assert ident.external_subject_id.startswith(SYNTHETIC_SUBJECT_PREFIX)
        assert ident.email.endswith(f"@{SYNTHETIC_EMAIL_DOMAIN}")


def test_identities_and_memberships_cover_active_suspended_and_platform_roles() -> None:
    bundle = build_two_hospital_fixture_bundle()
    by_key = {i.fixture_key: i for i in bundle.identities}

    assert set(by_key) == {
        "HOSP_ADMIN_A",
        "HOSP_ADMIN_B",
        "DOCTOR_A",
        "DOCTOR_B",
        "PATIENT_A",
        "PATIENT_B",
        "SUPER_ADMIN",
        "SUSPENDED_MEMBER_A",
    }
    assert by_key["SUPER_ADMIN"].role == RoleName.SUPER_ADMIN
    assert by_key["SUPER_ADMIN"].hospital_key is None
    assert by_key["SUSPENDED_MEMBER_A"].membership_status == "Suspended"
    assert by_key["SUSPENDED_MEMBER_A"].account_status == AccountStatus.ACTIVE

    mem_by_ident = {m.identity_key: m for m in bundle.memberships.memberships}
    assert mem_by_ident["HOSP_ADMIN_A"].is_active is True
    assert mem_by_ident["HOSP_ADMIN_B"].is_active is True
    assert mem_by_ident["DOCTOR_A"].is_active is True
    assert mem_by_ident["DOCTOR_B"].is_active is True
    assert mem_by_ident["PATIENT_A"].is_active is True
    assert mem_by_ident["PATIENT_B"].is_active is True
    assert mem_by_ident["SUSPENDED_MEMBER_A"].is_active is False
    assert mem_by_ident["SUSPENDED_MEMBER_A"].membership_status == "Suspended"


def test_clinical_dataset_covers_all_17_strict_tables_with_valid_hospital_parent_links() -> None:
    bundle = build_two_hospital_fixture_bundle()
    c = bundle.clinical
    assert len(STRICT_TENANT_TABLES) == 17

    dept_hosp = {d.fixture_key: d.hospital_key for d in c.departments}
    slot_hosp = {s.fixture_key: s.hospital_key for s in c.appointment_slots}
    appt_hosp = {a.fixture_key: a.hospital_key for a in c.appointments}
    cons_hosp = {x.fixture_key: x.hospital_key for x in c.consultations}
    rx_hosp = {r.fixture_key: r.hospital_key for r in c.prescriptions}
    notif_hosp = {n.fixture_key: n.hospital_key for n in c.notifications}
    ident_hosp = {i.fixture_key: i.hospital_key for i in bundle.identities}

    for group in (
        c.departments,
        c.doctor_departments,
        c.doctor_working_hours,
        c.doctor_leaves,
        c.appointment_slots,
        c.appointments,
        c.waiting_list_entries,
        c.consultations,
        c.consultation_notes,
        c.prescriptions,
        c.prescription_items,
        c.telehealth_sessions,
        c.medical_documents,
        c.notifications,
        c.notification_deliveries,
        c.hospital_configurations,
        c.hospital_holidays,
    ):
        assert len(group) == 2
        assert {item.hospital_key for item in group} == {"HOSP_A", "HOSP_B"}  # type: ignore[attr-defined]

    # Verify composite FK hospital alignment across all 8 parent-child chains
    for dd in c.doctor_departments:
        assert dd.hospital_key == dept_hosp[dd.department_key]
        assert dd.hospital_key == ident_hosp[dd.doctor_identity_key]
    for appt in c.appointments:
        assert appt.hospital_key == slot_hosp[appt.slot_key]
        assert appt.hospital_key == ident_hosp[appt.doctor_identity_key]
        assert appt.hospital_key == ident_hosp[appt.patient_identity_key]
    for cons in c.consultations:
        assert cons.hospital_key == appt_hosp[cons.appointment_key]
    for note in c.consultation_notes:
        assert note.hospital_key == cons_hosp[note.consultation_key]
    for rx in c.prescriptions:
        assert rx.hospital_key == cons_hosp[rx.consultation_key]
    for item in c.prescription_items:
        assert item.hospital_key == rx_hosp[item.prescription_key]
    for tele in c.telehealth_sessions:
        assert tele.hospital_key == appt_hosp[tele.appointment_key]
    for deliv in c.notification_deliveries:
        assert deliv.hospital_key == notif_hosp[deliv.notification_key]


def test_hybrid_and_audit_fixtures_separate_global_and_hospital_records() -> None:
    bundle = build_two_hospital_fixture_bundle()

    consents = bundle.hybrid.patient_consents
    assert len(consents) == 4
    assert {c.hospital_key for c in consents} == {None, "HOSP_A", "HOSP_B"}
    assert sum(1 for c in consents if c.hospital_key is None) == 2

    logs = bundle.hybrid.access_logs
    assert len(logs) == 4
    assert {log.hospital_key for log in logs} == {None, "HOSP_A", "HOSP_B"}
    assert sum(1 for log in logs if log.hospital_key is None) == 2

    audits = bundle.audit
    assert len(audits) == 3
    assert {a.hospital_key for a in audits} == {None, "HOSP_A", "HOSP_B"}
    global_audit = [a for a in audits if a.hospital_key is None]
    assert len(global_audit) == 1
    assert global_audit[0].actor_identity_key == "SUPER_ADMIN"


@pytest.mark.parametrize(
    ("opt_in", "db_name", "should_pass"),
    [
        (None, DISPOSABLE_DB_NAME, False),
        ("0", DISPOSABLE_DB_NAME, False),
        ("1", PROTECTED_MAIN_DB_NAME, False),
        ("1", "MediConnectProd", False),
        ("1", "UnknownOtherDB", False),
        ("1", "", False),
        ("1", DISPOSABLE_DB_NAME, True),
    ],
)
def test_database_safety_guards_reject_unauthorized_targets(
    opt_in: str | None,
    db_name: str,
    should_pass: bool,
) -> None:
    if should_pass:
        cfg = _settings_for_db(db_name)
        validate_fixture_environment_opt_in(run_db_integration_tests=opt_in, settings=cfg)
    else:
        with pytest.raises((FixtureSafetyError, ValueError)):
            cfg = _settings_for_db(db_name)
            validate_fixture_environment_opt_in(run_db_integration_tests=opt_in, settings=cfg)
