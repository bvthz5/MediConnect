"""Centralized Microsoft Graph test-isolation and production-safety guard.

Located in `app.core` with zero dependency on `app.core.config` or `app.integrations`
to prevent circular imports while enforcing fail-closed protection across configuration
loading, Graph providers, and CLI diagnostics.

Security invariants:
- In pytest or any designated test environment, live Microsoft Graph access
  (invitation creation, resend, revocation, guest status/deletion/restoration,
  Graph sendMail, and Graph diagnostics) is strictly blocked unless BOTH an
  explicit mocked HTTP transport (`httpx.MockTransport` or custom non-network
  `httpx.BaseTransport`) AND an explicit `token_provider` are supplied.
- Does NOT rely solely on `PYTEST_CURRENT_TEST` (which may be absent during
  pytest collection, module import, fixture setup, or worker threads).
- Fails closed immediately if an unrestricted live Graph provider is
  accidentally constructed in test mode.
- Strips live Graph and external email credentials from `.env` file loading
  whenever executing inside a test context.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import httpx
import structlog

logger = structlog.get_logger(__name__)

# Keys that MUST NEVER leak from a local `.env` file into Settings during test execution.
TEST_STRIPPED_DOTENV_KEYS: frozenset[str] = frozenset(
    {
        "email_provider",
        "email_branded_provider",
        "email_branded_html_invitations",
        "email_html_transport",
        "email_from_address",
        "email_api_key",
        "email_api_base_url",
        "smtp_host",
        "smtp_username",
        "smtp_password",
        "graph_tenant_id",
        "graph_client_id",
        "graph_auth_mode",
        "graph_certificate_path",
        "graph_certificate_password",
        "graph_client_secret",
        "acs_email_endpoint",
        "acs_email_connection_string",
    }
)

_TRUTHY_VALUES: frozenset[str] = frozenset({"1", "true", "yes", "on"})


class ExternalDispatchBlockedError(RuntimeError):
    """Fail-closed exception raised when live external email/identity dispatch is attempted."""


class LiveGraphBlockedInTestError(ExternalDispatchBlockedError):
    """Fail-closed exception raised when live Microsoft Graph access is attempted in tests."""


def is_test_execution_context(settings: Any | None = None) -> bool:
    """Return True whenever code executes under pytest or an explicit test environment.

    Checks multiple independent signals so test collection, fixture setup,
    background threads, and explicit `ENVIRONMENT=test` runs are all protected
    without relying solely on `PYTEST_CURRENT_TEST`.
    """
    if settings is not None and str(getattr(settings, "environment", "")).strip().lower() == "test":
        return True

    if os.environ.get("ENVIRONMENT", "").strip().lower() == "test":
        return True

    if os.environ.get("MEDICONNECT_TEST_MODE", "").strip().lower() in _TRUTHY_VALUES:
        return True

    if os.environ.get("MEDICONNECT_BLOCK_LIVE_GRAPH", "").strip().lower() in _TRUTHY_VALUES:
        return True

    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("PYTEST_VERSION"):
        return True

    if "pytest" in sys.modules or "_pytest" in sys.modules:
        return True

    return any(arg and "pytest" in Path(arg).name.lower() for arg in sys.argv[:2])


def is_mocked_http_client(http_client: httpx.Client | None) -> bool:
    """Return True iff `http_client` uses an in-memory/mocked transport (never live sockets)."""
    if http_client is None:
        return False
    transport = getattr(http_client, "_transport", None)
    if transport is None:
        return False
    if isinstance(transport, httpx.MockTransport):
        return True
    if isinstance(transport, (httpx.HTTPTransport, httpx.AsyncHTTPTransport)):
        return False
    return isinstance(transport, httpx.BaseTransport)


def enforce_graph_provider_guard(
    *,
    provider_name: str,
    operation: str,
    settings: Any | None = None,
    http_client: httpx.Client | None = None,
    token_provider: Any | None = None,
    require_token_provider: bool = True,
) -> None:
    """Fail closed in test contexts unless BOTH mocked HTTP transport and token_provider exist."""
    if not is_test_execution_context(settings):
        return

    missing: list[str] = []
    if not is_mocked_http_client(http_client):
        missing.append("mocked httpx.Client (httpx.MockTransport)")
    if require_token_provider and token_provider is None:
        missing.append("explicit token_provider")

    if missing:
        missing_str = " and ".join(missing)
        logger.warning(
            "live_graph_blocked_in_test_mode",
            provider=provider_name,
            operation=operation,
            missing=missing_str,
        )
        raise LiveGraphBlockedInTestError(
            f"Live Microsoft Graph access via {provider_name}.{operation} is strictly blocked "
            f"in test environments (missing {missing_str}). Inject an isolated fake provider "
            "(EntraB2BInvitationProvider / EntraDirectoryUserProvider) or pass both a mocked "
            "httpx.Client(transport=httpx.MockTransport(...)) and an explicit token_provider."
        )


def enforce_graph_token_acquisition_guard(
    *,
    provider_name: str,
    settings: Any | None = None,
    token_provider: Any | None = None,
) -> None:
    """Block live Azure Identity token acquisition for Microsoft Graph in test contexts."""
    if not is_test_execution_context(settings):
        return
    if token_provider is None:
        logger.warning(
            "live_graph_token_blocked_in_test_mode",
            provider=provider_name,
        )
        raise LiveGraphBlockedInTestError(
            f"Live Microsoft Graph token acquisition via {provider_name} is strictly blocked "
            "in test environments. Inject an explicit token_provider or fake provider."
        )


def enforce_external_email_dispatch_guard(
    *,
    provider_name: str,
    settings: Any | None = None,
    http_client: httpx.Client | None = None,
    smtp_factory: Any | None = None,
) -> None:
    """Block live SMTP or HTTPS transactional email dispatch in test environments."""
    if not is_test_execution_context(settings):
        return
    if provider_name == "smtp":
        if smtp_factory is not None:
            return
        logger.warning("external_dispatch_blocked", provider=provider_name)
        raise ExternalDispatchBlockedError(
            "Live SMTP email dispatch is strictly blocked in test environments. "
            "Inject a fake EmailProvider or smtp_factory."
        )
    if not is_mocked_http_client(http_client):
        logger.warning("external_dispatch_blocked", provider=provider_name)
        raise ExternalDispatchBlockedError(
            f"Live transactional email dispatch via '{provider_name}' is strictly blocked "
            "in test environments. Inject a fake EmailProvider or mocked httpx.Client."
        )
