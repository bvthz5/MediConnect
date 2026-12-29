"""Pydantic v2 schemas for the Doctor Portal Notification Center."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

NotificationSeverity = Literal["info", "success", "warning", "danger"]


class DoctorNotificationItem(BaseModel):
    """Single hospital-scoped notification item for the authenticated doctor."""

    notification_id: str
    notification_type: str
    category: Literal["Appointments", "Schedule", "Investigations", "Reminders"]
    title: str
    message: str
    timestamp: datetime
    target_route: str
    severity: NotificationSeverity = "info"


class DoctorNotificationsResponse(BaseModel):
    """Aggregated doctor notifications for the active hospital."""

    hospital_id: int
    total: int
    items: list[DoctorNotificationItem] = Field(default_factory=list)


AnnouncementAudience = Literal["All", "Doctors", "Admins"]
AnnouncementPriority = Literal["Normal", "Important", "Urgent"]


class HospitalAnnouncementCreateRequest(BaseModel):
    """HospitalAdmin payload to publish a hospital-scoped announcement."""

    title: str = Field(min_length=2, max_length=160)
    body: str = Field(min_length=2, max_length=2000)
    target_audience: AnnouncementAudience = "Doctors"
    priority: AnnouncementPriority = "Normal"
    expires_at: datetime | None = None


class HospitalAnnouncementItem(BaseModel):
    """Published hospital announcement visible to doctors."""

    announcement_id: int
    hospital_id: int
    title: str
    body: str
    target_audience: AnnouncementAudience
    priority: AnnouncementPriority
    published_at: datetime
    expires_at: datetime | None = None


class HospitalAnnouncementListResponse(BaseModel):
    """List of active hospital announcements."""

    hospital_id: int
    total: int
    items: list[HospitalAnnouncementItem] = Field(default_factory=list)
