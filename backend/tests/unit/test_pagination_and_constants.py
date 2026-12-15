"""Unit tests for shared pagination envelopes and Database Design v2.0 status constants."""

from app.shared.constants.statuses import (
    AppointmentStatus,
    DoctorStatus,
    PrescriptionStatus,
    SlotStatus,
)
from app.shared.utilities.pagination import PageParams, PaginatedResponse


def test_paginated_response_computes_metadata_accurately() -> None:
    params = PageParams(page=2, page_size=10)
    page = PaginatedResponse.create(items=["a", "b"], total_items=25, params=params)
    assert params.offset == 10
    assert page.meta.total_pages == 3
    assert page.meta.has_previous is True
    assert page.meta.has_next is True


def test_database_v2_status_enums_match_check_constraints() -> None:
    assert {s.value for s in AppointmentStatus} == {"Booked", "Completed", "Cancelled", "NoShow"}
    assert {s.value for s in SlotStatus} == {"Available", "Reserved", "Blocked"}
    assert {s.value for s in DoctorStatus} == {"Pending", "Active", "Inactive"}
    assert {s.value for s in PrescriptionStatus} == {"Issued", "Amended", "Withdrawn"}
