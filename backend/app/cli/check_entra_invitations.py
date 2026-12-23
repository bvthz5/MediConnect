"""Read-only Microsoft Entra & Graph B2B invitation diagnostic CLI + support report generator.

Usage:
    python -m app.cli.check_entra_invitations
    python -m app.cli.check_entra_invitations --json
    python -m app.cli.check_entra_invitations --support-report <private_output_path.md>

Safety invariants:
- Never creates or mutates Microsoft Entra policies or client secrets.
- Never submits or retries B2B invitations against a blocked directory.
- Never prints access tokens, client secrets, or raw sensitive Graph responses.
- Reports "Not verifiable with current permissions" when least-privilege permissions cannot read
  tenant-level policy endpoints.
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.core.graph_safety import (
    LiveGraphBlockedInTestError,
    enforce_graph_provider_guard,
)
from app.database.connection import create_database_engine
from app.integrations.email.microsoft_graph import MicrosoftGraphInvitationProvider


@dataclass(slots=True)
class EntraPolicyCheckResult:
    """Result of a single read-only Microsoft Graph policy inspection."""

    endpoint: str
    status: str  # "verified" | "not_verifiable_with_current_permissions" | "unavailable" | "error"
    http_status: int | None = None
    request_id: str | None = None
    correlation_id: str | None = None
    summary: str = ""


@dataclass(slots=True)
class RecordedGraphFailure:
    """Most recent recorded Graph failure from Azure SQL (read-only, secret-free)."""

    invitation_id: int | None = None
    occurred_at_utc: str | None = None
    delivery_status: str | None = None
    error_detail: str | None = None
    correlation_id: str | None = None
    graph_request_id: str | None = None
    graph_correlation_id: str | None = None
    graph_error_code: str | None = None
    tenant_blocked_detected: bool = False


@dataclass(slots=True)
class EntraInvitationDiagnosticReport:
    """Secret-free diagnostic summary for Microsoft Entra B2B invitation readiness."""

    checked_at_utc: str
    tenant_id: str
    tenant_domain_hint: str
    graph_app_id: str
    graph_auth_mode: str
    token_acquired: bool = False
    token_audience: str | None = None
    token_tenant_id: str | None = None
    granted_app_permissions: list[str] = field(default_factory=list)
    has_user_invite_all: bool = False
    has_mail_send: bool = False
    has_user_read_all: bool = False
    has_user_readwrite_all: bool = False
    organization_check: EntraPolicyCheckResult | None = None
    external_collaboration_policy: EntraPolicyCheckResult | None = None
    cross_tenant_access_policy: EntraPolicyCheckResult | None = None
    graph_invitations_endpoint: str = "https://graph.microsoft.com/v1.0/invitations"
    latest_recorded_failure: RecordedGraphFailure | None = None
    diagnosis_classification: str = "unknown"
    remediation_summary: str = ""
    detail: str | None = None


def _decode_jwt_claims_unverified(token: str) -> dict[str, Any]:
    if token.count(".") != 2:
        return {}
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    decoded = base64.urlsafe_b64decode(payload)
    parsed = json.loads(decoded)
    return parsed if isinstance(parsed, dict) else {}


def _check_policy_endpoint(
    client: httpx.Client,
    headers: dict[str, str],
    *,
    label: str,
    url: str,
) -> EntraPolicyCheckResult:
    try:
        resp = client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        return EntraPolicyCheckResult(
            endpoint=label,
            status="error",
            summary=f"Network error contacting Microsoft Graph ({type(exc).__name__}).",
        )

    req_id = resp.headers.get("request-id")
    corr_id = resp.headers.get("client-request-id")
    if resp.status_code == 200:
        try:
            body = resp.json()
        except Exception:
            body = {}
        if label == "organization":
            orgs = body.get("value") or []
            if orgs:
                domains = [
                    d.get("name")
                    for d in (orgs[0].get("verifiedDomains") or [])
                    if isinstance(d, dict) and d.get("name")
                ]
                summary = f"DisplayName={orgs[0].get('displayName')}; Domains={domains}"
            else:
                summary = "Organization returned empty list."
        elif label == "authorizationPolicy":
            summary = (
                f"allowInvitesFrom={body.get('allowInvitesFrom')}, "
                f"guestUserRoleId={body.get('guestUserRoleId')}"
            )
        else:
            summary = "Accessible and configured."
        return EntraPolicyCheckResult(
            endpoint=label,
            status="verified",
            http_status=200,
            request_id=req_id,
            correlation_id=corr_id,
            summary=summary,
        )

    if resp.status_code in (401, 403):
        return EntraPolicyCheckResult(
            endpoint=label,
            status="not_verifiable_with_current_permissions",
            http_status=resp.status_code,
            request_id=req_id,
            correlation_id=corr_id,
            summary="Not verifiable with current permissions (least-privilege app registration).",
        )

    return EntraPolicyCheckResult(
        endpoint=label,
        status="unavailable",
        http_status=resp.status_code,
        request_id=req_id,
        correlation_id=corr_id,
        summary=f"Endpoint returned HTTP {resp.status_code}.",
    )


def _load_latest_recorded_failure(settings: Settings) -> RecordedGraphFailure | None:
    if not settings.database_url.strip():
        return None
    try:
        engine = create_database_engine(settings)
    except Exception:
        return None

    try:
        with engine.connect() as conn:
            graph_req_id: str | None = None
            graph_corr_id: str | None = None
            graph_err_code: str | None = None
            try:
                inv_row = conn.execute(
                    text(
                        "SELECT TOP 1 InvitationID, DeliveryStatus, DeliveryDetail, UpdatedAt, "
                        "GraphRequestID, GraphCorrelationID, GraphErrorCode "
                        "FROM dbo.HospitalAdminInvitation "
                        "WHERE DeliveryStatus = N'delivery_failed' OR InvitationStatus = N'Failed' "
                        "ORDER BY UpdatedAt DESC, InvitationID DESC"
                    )
                ).first()
                if inv_row is not None:
                    graph_req_id = str(inv_row[4]) if inv_row[4] is not None else None
                    graph_corr_id = str(inv_row[5]) if inv_row[5] is not None else None
                    graph_err_code = str(inv_row[6]) if inv_row[6] is not None else None
            except Exception:
                inv_row = conn.execute(
                    text(
                        "SELECT TOP 1 InvitationID, DeliveryStatus, DeliveryDetail, UpdatedAt "
                        "FROM dbo.HospitalAdminInvitation "
                        "WHERE DeliveryStatus = N'delivery_failed' OR InvitationStatus = N'Failed' "
                        "ORDER BY UpdatedAt DESC, InvitationID DESC"
                    )
                ).first()
            audit_row = conn.execute(
                text(
                    "SELECT TOP 1 CorrelationID, OccurredAt, EventSummary "
                    "FROM dbo.AuditEvent "
                    "WHERE EventType = N'HospitalAdminInvitationDeliveryFailed' "
                    "ORDER BY AuditEventID DESC"
                )
            ).first()
            if inv_row is None and audit_row is None:
                return None
            detail = str(inv_row[2]) if inv_row and inv_row[2] is not None else None
            lower = (detail or "").lower()
            tenant_blocked = (
                (graph_err_code or "") == "tenant_invitations_blocked"
                or "suspicious" in lower
                or "blocked for this directory" in lower
            )
            occurred_dt = (
                audit_row[1]
                if audit_row and audit_row[1] is not None
                else (inv_row[3] if inv_row else None)
            )
            return RecordedGraphFailure(
                invitation_id=int(inv_row[0]) if inv_row else None,
                occurred_at_utc=occurred_dt.isoformat() if occurred_dt else None,
                delivery_status=str(inv_row[1]) if inv_row else None,
                error_detail=detail,
                correlation_id=str(audit_row[0]) if audit_row and audit_row[0] else None,
                graph_request_id=graph_req_id,
                graph_correlation_id=graph_corr_id,
                graph_error_code=graph_err_code,
                tenant_blocked_detected=tenant_blocked,
            )
    except Exception:
        return None
    finally:
        engine.dispose()


def _infer_tenant_domain(settings: Settings) -> str:
    for candidate in (settings.email_from_address, settings.mediconnect_bootstrap_admin_email):
        if "@" in (candidate or ""):
            return candidate.split("@", 1)[1].strip()
    return "<your-entra-tenant-domain.onmicrosoft.com>"


def run_entra_invitation_diagnostics(
    settings: Settings | None = None,
    *,
    http_client: httpx.Client | None = None,
    token_provider: Any | None = None,
) -> EntraInvitationDiagnosticReport:
    """Inspect Graph token claims, tenant policies (read-only), and recorded invitation errors."""
    cfg = settings or get_settings()
    report = EntraInvitationDiagnosticReport(
        checked_at_utc=datetime.now(UTC).isoformat(),
        tenant_id=cfg.resolved_graph_tenant_id,
        tenant_domain_hint=_infer_tenant_domain(cfg),
        graph_app_id=cfg.graph_client_id.strip(),
        graph_auth_mode=cfg.graph_auth_mode,
        graph_invitations_endpoint=f"{cfg.graph_base_url.rstrip('/')}/invitations",
        latest_recorded_failure=_load_latest_recorded_failure(cfg),
    )

    if not cfg.is_graph_invitation_configured:
        report.diagnosis_classification = "application_configuration"
        report.remediation_summary = (
            "Microsoft Graph B2B invitation settings are incomplete. Configure "
            "EMAIL_PROVIDER=microsoft_graph, GRAPH_TENANT_ID, GRAPH_CLIENT_ID, and auth mode."
        )
        return report

    enforce_graph_provider_guard(
        provider_name="check_entra_invitations",
        operation="run_entra_invitation_diagnostics",
        settings=cfg,
        http_client=http_client,
        token_provider=token_provider,
    )
    provider = MicrosoftGraphInvitationProvider(
        cfg,
        http_client=http_client,
        token_provider=token_provider,
    )
    try:
        access_token = provider._acquire_access_token()
    except LiveGraphBlockedInTestError:
        raise
    except Exception as exc:
        report.diagnosis_classification = "authentication_failed"
        report.detail = f"Failed to acquire Microsoft Graph token ({type(exc).__name__})."
        report.remediation_summary = (
            "Verify GRAPH_TENANT_ID, GRAPH_CLIENT_ID, GRAPH_AUTH_MODE, and credentials."
        )
        return report

    report.token_acquired = True
    claims = _decode_jwt_claims_unverified(access_token)
    report.token_audience = str(claims.get("aud")) if claims.get("aud") else None
    report.token_tenant_id = str(claims.get("tid")) if claims.get("tid") else None
    raw_roles = claims.get("roles")
    if isinstance(raw_roles, list):
        report.granted_app_permissions = sorted(str(r) for r in raw_roles)
    elif isinstance(raw_roles, str):
        report.granted_app_permissions = [raw_roles]
    report.has_user_invite_all = "User.Invite.All" in report.granted_app_permissions
    report.has_mail_send = "Mail.Send" in report.granted_app_permissions
    report.has_user_read_all = "User.Read.All" in report.granted_app_permissions
    report.has_user_readwrite_all = "User.ReadWrite.All" in report.granted_app_permissions

    headers = {"Authorization": f"Bearer {access_token}"}
    base = cfg.graph_base_url.rstrip("/")
    client_owned = http_client is None
    client = http_client or httpx.Client(timeout=15.0)
    try:
        report.organization_check = _check_policy_endpoint(
            client,
            headers,
            label="organization",
            url=f"{base}/organization?$select=id,displayName,verifiedDomains",
        )
        report.external_collaboration_policy = _check_policy_endpoint(
            client,
            headers,
            label="authorizationPolicy",
            url=f"{base}/policies/authorizationPolicy?$select=allowInvitesFrom,guestUserRoleId",
        )
        report.cross_tenant_access_policy = _check_policy_endpoint(
            client,
            headers,
            label="crossTenantAccessPolicy",
            url=f"{base}/policies/crossTenantAccessPolicy/default",
        )
    finally:
        if client_owned:
            client.close()

    if not report.has_user_invite_all:
        report.diagnosis_classification = "graph_permission_missing"
        report.remediation_summary = (
            "Grant Microsoft Graph Application permission 'User.Invite.All' with admin consent."
        )
    elif report.latest_recorded_failure and report.latest_recorded_failure.tenant_blocked_detected:
        report.diagnosis_classification = "microsoft_tenant_suspicious_activity_block"
        report.remediation_summary = (
            "App permissions (User.Invite.All) and token audience are valid. Microsoft Entra "
            "has imposed a directory-wide anti-abuse restriction on B2B guest invitations. "
            "Application code cannot bypass this restriction; escalate via Microsoft Support "
            "from the tenant Global Administrator account."
        )
    else:
        report.diagnosis_classification = "graph_token_and_permissions_valid"
        report.remediation_summary = (
            "Graph token audience and User.Invite.All permission are valid. Tenant policy "
            "endpoints require Policy.Read.All if deeper inspection is needed."
        )

    return report


def render_microsoft_support_escalation_report(report: EntraInvitationDiagnosticReport) -> str:
    """Build a private Microsoft Support escalation ticket template (zero secrets)."""
    fail = report.latest_recorded_failure
    exact_error = (
        fail.error_detail
        if fail and fail.error_detail
        else (
            "HTTP 403 Forbidden: Invitations are blocked for this directory due to suspicious "
            "activity. Please contact Microsoft support for help."
        )
    )
    timestamp = fail.occurred_at_utc if fail and fail.occurred_at_utc else report.checked_at_utc
    req_id = (
        (fail.graph_request_id if fail and fail.graph_request_id else None)
        or "<capture-from-latest-failed-invitation-drawer>"
    )
    corr_id = (
        (fail.graph_correlation_id if fail and fail.graph_correlation_id else None)
        or (fail.correlation_id if fail and fail.correlation_id else None)
        or "<capture-from-latest-failed-invitation-drawer>"
    )
    graph_err_code = (fail.graph_error_code if fail and fail.graph_error_code else None) or (
        "Forbidden"
    )

    perms_str = ", ".join(report.granted_app_permissions)
    return (
        "# Microsoft Support Escalation — Unblock Microsoft Entra B2B Guest Invitations\n\n"
        "> **CONFIDENTIAL / INTERNAL USE ONLY — Do not publish publicly.**\n\n"
        "## 1. Tenant & Application Metadata\n"
        f"- **Tenant ID:** `{report.tenant_id}`\n"
        f"- **Primary Tenant Domain:** `{report.tenant_domain_hint}`\n"
        "- **Global Administrator Contact:** "
        "`<GLOBAL_ADMIN_FULL_NAME> (<GLOBAL_ADMIN_EMAIL>, <PHONE_OPTIONAL>)`\n"
        f"- **Graph Application (Client) ID:** `{report.graph_app_id}`\n"
        f"- **Graph Endpoint:** `POST {report.graph_invitations_endpoint}`\n"
        f"- **Granted Application Permissions Verified:** `{perms_str}` "
        f"(`User.Invite.All` present: `{report.has_user_invite_all}`)\n\n"
        "## 2. Exact Error Details\n"
        "- **HTTP Status:** `403 Forbidden`\n"
        f"- **Graph Error Code:** `{graph_err_code}`\n"
        f"- **Exact Error Message:** `{exact_error}`\n"
        f"- **Observed UTC Timestamp:** `{timestamp}`\n"
        f"- **Graph Request ID (POST /v1.0/invitations):** `{req_id}`\n"
        f"- **Graph / API Correlation ID:** `{corr_id}`\n\n"
        "## 3. Business Justification\n"
        "MediConnect is a healthcare hospital appointment management and telehealth "
        "platform. Our platform administrator uses Microsoft Graph B2B Invitations "
        "strictly to invite verified, individual Hospital Administrators and Doctors "
        "(one-to-one) to access their assigned hospital portal using Microsoft Entra ID "
        "with mandatory MFA.\n\n"
        "## 4. Anti-Abuse & Volume Confirmation\n"
        "- We confirm that **no bulk invitation automation, scraping, or mass "
        "marketing/spam activity** is performed.\n"
        "- All invitations are manually initiated one-by-one by an MFA-authenticated "
        "SuperAdmin through a rate-limited, audited administrative console.\n"
        "- Earlier test invitations during initial development (December 20-22, 2026) "
        "included automated integration test runs and a small number of developer-owned "
        "test accounts. Those integration tests are now isolated with mock providers and "
        "non-routable local domains (`.local`) are blocked before reaching Microsoft Graph.\n"
        "- We have implemented strict rate-limiting, deduplication, and zero-retry "
        "handling on HTTP 403 responses.\n\n"
        "## 5. Requested Action\n"
        "Please review and lift the directory-wide suspicious-activity block on "
        f"Microsoft Entra B2B guest invitations (`POST /v1.0/invitations`) for tenant "
        f"`{report.tenant_id}`.\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli.check_entra_invitations",
        description="Read-only Microsoft Entra B2B invitation diagnostic & support report tool.",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON report.")
    parser.add_argument(
        "--support-report",
        type=str,
        default=None,
        help="Optional private file path to write the Microsoft Support escalation report.",
    )
    args = parser.parse_args(argv)

    report = run_entra_invitation_diagnostics()
    if args.support_report:
        out_path = Path(args.support_report)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(render_microsoft_support_escalation_report(report), encoding="utf-8")

    if args.as_json:
        print(json.dumps(asdict(report), indent=2))
    else:
        print("MediConnect Microsoft Entra B2B Invitation Diagnostics")
        print(f"  Tenant ID                   : {report.tenant_id} ({report.tenant_domain_hint})")
        print(
            f"  Graph App ID                : {report.graph_app_id} "
            f"(auth={report.graph_auth_mode})"
        )
        print(f"  Token Acquired              : {report.token_acquired}")
        print(f"  Token Audience              : {report.token_audience}")
        print(f"  Granted Permissions         : {', '.join(report.granted_app_permissions)}")
        print(f"  User.Invite.All Granted     : {report.has_user_invite_all}")
        print(
            f"  Directory Perms (Read/Write): User.Read.All={report.has_user_read_all}, "
            f"User.ReadWrite.All={report.has_user_readwrite_all}"
        )
        for check in (
            report.organization_check,
            report.external_collaboration_policy,
            report.cross_tenant_access_policy,
        ):
            if check is not None:
                print(f"  Policy ({check.endpoint:23}): {check.status} — {check.summary}")
        if report.latest_recorded_failure:
            f = report.latest_recorded_failure
            print(
                f"  Latest Recorded Failure     : invitation={f.invitation_id}, "
                f"blocked={f.tenant_blocked_detected}"
            )
            if f.graph_request_id or f.graph_correlation_id or f.graph_error_code:
                print(
                    f"  Graph Failure IDs           : request-id={f.graph_request_id}, "
                    f"correlation-id={f.graph_correlation_id}, code={f.graph_error_code}"
                )
            print(f"  Recorded Error Detail       : {f.error_detail}")
        print(f"  Classification              : {report.diagnosis_classification}")
        print(f"  Remediation                 : {report.remediation_summary}")
        if args.support_report:
            print(f"  Support Escalation Report   : written to {args.support_report} (private)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
