"""Canonical MediConnect application roles (Database Design v2.0 Table 8.2 Role).

Note: Receptionist is explicitly TBC / out of scope until formally approved (DEC-05).
"""

from enum import StrEnum


class RoleName(StrEnum):
    ADMIN = "Admin"
    DOCTOR = "Doctor"
    PATIENT = "Patient"
