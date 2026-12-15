"""Audit module — owns immutable PatientRecordAccessLog and AuditEvent tables."""

MODULE_NAME = "audit"
OWNED_TABLES = ("PatientRecordAccessLog", "AuditEvent")
