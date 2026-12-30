"""Pydantic v2 schemas for the Doctor Portal Notification Center."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

NotificationSeverity = Literal["info", "success", "warning", "danger"]
NotificationCategory = Literal[
    "Appointments", "Schedule", "Investigations", "Credentials", "Reminders"
]


class DoctorNotificationItem(BaseModel):
    """Single hospital-scoped notification item for the authenticated doctor."""

    notification_id: str
    notification_type: str
    category: NotificationCategory
    title: str
    message: str
    timestamp: datetime
    target_route: str
    severity: NotificationSeverity = "info"
    is_read: bool = False
    read_at: datetime | None = None


class DoctorNotificationsResponse(BaseModel):
    """Aggregated doctor notifications for the active hospital."""

    hospital_id: int
    total: int
    unread_count: int = 0
    items: list[DoctorNotificationItem] = Field(default_factory=list)


class DoctorNotificationReadAllRequest(BaseModel):
    """Optional list of notification IDs to mark read (empty marks all current)."""

    model_config = ConfigDict(extra="forbid")

    notification_ids: list[str] = Field(default_factory=list, max_length=200)


class DoctorNotificationReadResponse(BaseModel):
    """Result of marking one or more notifications as read."""

    marked_count: int
    read_at: datetime


class DoctorPreferenceResponse(BaseModel):
    """Persisted hospital-scoped doctor notification and portal display preferences."""

    hospital_id: int
    notify_appointments: bool = True
    notify_investigations: bool = True
    notify_leave_decisions: bool = True
    notify_credentials: bool = True
    compact_schedule_view: bool = False
    preferred_language: str = "en"
    date_format: str = "DD/MM/YYYY"
    time_format: Literal["12h", "24h"] = "12h"
    theme_preference: Literal["light", "dark", "system"] = "light"
    updated_at: datetime | None = None


class DoctorPreferenceUpdateRequest(BaseModel):
    """Payload to update doctor notification and portal display preferences."""

    model_config = ConfigDict(extra="forbid")

    notify_appointments: bool = True
    notify_investigations: bool = True
    notify_leave_decisions: bool = True
    notify_credentials: bool = True
    compact_schedule_view: bool = False
    preferred_language: str = Field(default="en", min_length=2, max_length=20)
    date_format: str = Field(default="DD/MM/YYYY", min_length=4, max_length=20)
    time_format: Literal["12h", "24h"] = "12h"
    theme_preference: Literal["light", "dark", "system"] = "light"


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
