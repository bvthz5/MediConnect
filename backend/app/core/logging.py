"""Structured logging setup using structlog with automatic sensitive-field scrubbing."""

import logging
import re
import sys
from collections.abc import MutableMapping
from typing import Any

import structlog

from app.core.config import Settings

REDACTED_KEYS = frozenset(
    {
        "authorization",
        "password",
        "passwd",
        "database_url",
        "database_migration_url",
        "db_password",
        "db_migration_password",
        "odbc_connect",
        "connection_string",
        "secret",
        "client_secret",
        "token",
        "access_token",
        "refresh_token",
        "national_id",
        "nationalid",
        "phone",
        "cookie",
        "api_key",
        "email_api_key",
        "smtp_password",
        "invite_redeem_url",
        "sas_token",
        "code",
        "state",
        "nonce",
        "otpauth_uri",
        "recovery_code",
        "mfa_secret",
        "encryption_key",
        "email",
        "invited_email",
        "target_email",
    }
)

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_SQL_HOST_RE = re.compile(r"([a-z0-9-]+)(\.database\.windows\.net)", re.IGNORECASE)


def _scrub_value(value: Any) -> Any:
    if isinstance(value, str):
        cleaned = _BEARER_RE.sub(r"\1[REDACTED]", value)
        cleaned = _EMAIL_RE.sub(r"\1***@\2", cleaned)
        cleaned = _SQL_HOST_RE.sub(r"[sql-host]\2", cleaned)
        return cleaned
    if isinstance(value, dict):
        return {
            k: ("[REDACTED]" if str(k).lower() in REDACTED_KEYS else _scrub_value(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_scrub_value(item) for item in value]
    return value


def _classify_log_tag(event_dict: MutableMapping[str, Any]) -> str:
    level = str(event_dict.get("level", "")).lower()
    if level in ("error", "critical"):
        return "ERROR"
    if level == "warning":
        return "WARN"
    logger_name = str(event_dict.get("logger", "")).lower()
    event_name = str(event_dict.get("event", "")).lower()
    if "database" in logger_name or "alembic" in logger_name or "azure_sql" in event_name:
        return "DB"
    if (
        "identity" in logger_name
        or "security" in logger_name
        or "auth" in event_name
        or "security_event" in event_dict
    ):
        return "AUTH"
    if "middleware" in logger_name or event_name.startswith("http_"):
        return "HTTP"
    return "APP"


def _scrub_sensitive_fields(
    _logger: Any,
    _method_name: str,
    event_dict: MutableMapping[str, Any],
) -> MutableMapping[str, Any]:
    """Ensure credentials, tokens, emails, and hostnames never leak in logs, and add [TAG]."""
    for key in list(event_dict.keys()):
        if key.lower() in REDACTED_KEYS:
            event_dict[key] = "[REDACTED]"
        elif key != "event":
            event_dict[key] = _scrub_value(event_dict[key])

    tag = _classify_log_tag(event_dict)
    event_dict.setdefault("tag", tag)
    raw_event = str(event_dict.get("event", ""))
    if raw_event and not raw_event.startswith("["):
        event_dict["event"] = f"[{tag}] {raw_event}"
    return event_dict


def configure_logging(settings: Settings) -> None:
    """Configure stdlib logging and structlog processors for console or JSON output."""
    log_level = getattr(logging, settings.log_level.upper(), logging.INFO)

    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        _scrub_sensitive_fields,
    ]

    renderer: structlog.types.Processor = (
        structlog.processors.JSONRenderer()
        if settings.log_format == "json" or not settings.is_local
        else structlog.dev.ConsoleRenderer()
    )

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(log_level)

    for noisy in (
        "uvicorn.access",
        "sqlalchemy.engine",
        "azure.identity",
        "azure.core.pipeline.policies.http_logging_policy",
    ):
        logging.getLogger(noisy).setLevel(logging.WARNING if not settings.debug else logging.INFO)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a structured logger bound to the given module name."""
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(name)
    return logger
