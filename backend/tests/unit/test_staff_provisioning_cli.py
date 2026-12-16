"""Unit tests for the Workforce staff provisioning CLI validation and confirmation gates."""

import pytest

from app.core.exceptions import DomainValidationError
from app.modules.identity.staff_cli import main, validate_staff_input
from app.shared.constants.roles import RoleName


def test_validate_staff_input_accepts_doctor_and_admin_and_normalizes() -> None:
    doc = validate_staff_input(
        entra_oid="  00000000-0000-0000-0000-000000000101  ",
        display_name="  Dr.   Kavya   Menon ",
        email="  Kavya.Menon@Hospital.Example ",
        role="doctor",
    )
    assert doc.entra_oid == "00000000-0000-0000-0000-000000000101"
    assert doc.display_name == "Dr. Kavya Menon"
    assert doc.email == "kavya.menon@hospital.example"
    assert doc.role == RoleName.DOCTOR

    adm = validate_staff_input(
        entra_oid="00000000-0000-0000-0000-000000000102",
        display_name="Hospital Admin",
        email="admin@hospital.example",
        role="Admin",
    )
    assert adm.role == RoleName.ADMIN


def test_validate_staff_input_rejects_patient_and_invalid_inputs() -> None:
    with pytest.raises(DomainValidationError, match=r"Admin.*Doctor"):
        validate_staff_input(
            entra_oid="oid-1",
            display_name="Test User",
            email="user@hospital.example",
            role="Patient",
        )

    with pytest.raises(DomainValidationError, match="email"):
        validate_staff_input(
            entra_oid="oid-1",
            display_name="Test User",
            email="not-an-email",
            role="Doctor",
        )

    with pytest.raises(DomainValidationError, match="Object ID"):
        validate_staff_input(
            entra_oid="   ",
            display_name="Test User",
            email="user@hospital.example",
            role="Doctor",
        )

    with pytest.raises(DomainValidationError, match="Display name"):
        validate_staff_input(
            entra_oid="oid-1",
            display_name="   ",
            email="user@hospital.example",
            role="Doctor",
        )


def test_cli_parser_rejects_patient_role_and_aborts_when_prompt_declined(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(SystemExit):
        main(
            [
                "--oid",
                "oid-1",
                "--display-name",
                "Test",
                "--email",
                "test@hospital.example",
                "--role",
                "Patient",
            ]
        )

    monkeypatch.setattr("builtins.input", lambda _prompt: "n")
    exit_code = main(
        [
            "--oid",
            "oid-1",
            "--display-name",
            "Test",
            "--email",
            "test@hospital.example",
            "--role",
            "Doctor",
        ]
    )
    assert exit_code == 1
