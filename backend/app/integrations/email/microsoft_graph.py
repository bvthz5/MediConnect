"""Microsoft Graph B2B Invitations API provider for HospitalAdmin onboarding."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.core.config import Settings
from app.core.logging import get_logger
from app.integrations.email.contracts import (
    EntraB2BInvitationProvider,
    GraphInvitationOutcome,
    GraphInvitationRequest,
    GraphInvitationResult,
)

logger = get_logger(__name__)

_GRAPH_SCOPE = "https://graph.microsoft.com/.default"


class MicrosoftGraphInvitationProvider(EntraB2BInvitationProvider):
    """Creates and sends Microsoft Entra B2B guest invitations via Microsoft Graph."""

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
        token_provider: Any | None = None,
    ) -> None:
        self._settings = settings
        self._http_client = http_client
        self._token_provider = token_provider

    def _acquire_access_token(self) -> str:
        if self._token_provider is not None:
            return str(self._token_provider())

        tenant_id = self._settings.resolved_graph_tenant_id
        auth_mode = self._settings.graph_auth_mode

        if auth_mode == "managed_identity":
            from azure.identity import ManagedIdentityCredential

            client_id = self._settings.azure_client_id.strip() or None
            mi_cred = ManagedIdentityCredential(client_id=client_id)
            return str(mi_cred.get_token(_GRAPH_SCOPE).token)

        if auth_mode == "certificate":
            from azure.identity import CertificateCredential

            cred_kwargs: dict[str, Any] = {
                "tenant_id": tenant_id,
                "client_id": self._settings.graph_client_id.strip(),
                "certificate_path": self._settings.graph_certificate_path.strip(),
            }
            if self._settings.graph_certificate_password:
                cred_kwargs["password"] = self._settings.graph_certificate_password
            cert_cred = CertificateCredential(**cred_kwargs)
            return str(cert_cred.get_token(_GRAPH_SCOPE).token)

        if auth_mode == "client_secret":
            from azure.identity import ClientSecretCredential

            secret_cred = ClientSecretCredential(
                tenant_id=tenant_id,
                client_id=self._settings.graph_client_id.strip(),
                client_secret=self._settings.graph_client_secret or "",
            )
            return str(secret_cred.get_token(_GRAPH_SCOPE).token)

        raise ValueError(f"Unsupported GRAPH_AUTH_MODE: {auth_mode}")

    def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
        if not self._settings.is_graph_invitation_configured:
            return GraphInvitationResult(
                outcome="not_configured",
                error_code="graph_not_configured",
                error_detail=(
                    "Microsoft Graph B2B invitation delivery is not configured in this environment."
                ),
            )

        try:
            access_token = self._acquire_access_token()
        except Exception as exc:
            logger.warning(
                "graph_token_acquisition_failed",
                exc_type=type(exc).__name__,
                auth_mode=self._settings.graph_auth_mode,
            )
            return GraphInvitationResult(
                outcome="delivery_failed",
                error_code="graph_auth_failed",
                error_detail=f"Failed to acquire Microsoft Graph token ({type(exc).__name__}).",
            )

        custom_message = (
            f"You have been invited by {request.from_name} to administer "
            f"{request.hospital_name} ({request.hospital_code}) on MediConnect. "
            "Authentication is handled securely by Microsoft Entra ID; no MediConnect password is "
            "used or issued."
        )
        body = {
            "invitedUserEmailAddress": request.invited_email,
            "invitedUserDisplayName": request.display_name,
            "inviteRedirectUrl": request.redirect_url,
            "sendInvitationMessage": True,
            "invitedUserType": "Guest",
            "invitedUserMessageInfo": {
                "customizedMessageBody": custom_message,
            },
        }
        endpoint = f"{self._settings.graph_base_url.rstrip('/')}/invitations"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

        max_attempts = 2
        client_owned = self._http_client is None
        client = self._http_client or httpx.Client(timeout=15.0)
        try:
            for attempt in range(1, max_attempts + 1):
                try:
                    resp = client.post(endpoint, headers=headers, json=body)
                except httpx.HTTPError as exc:
                    logger.warning(
                        "graph_invitation_http_error",
                        attempt=attempt,
                        exc_type=type(exc).__name__,
                    )
                    if attempt < max_attempts:
                        time.sleep(0.25)
                        continue
                    return GraphInvitationResult(
                        outcome="delivery_failed",
                        error_code="graph_network_error",
                        error_detail=f"Microsoft Graph request failed ({type(exc).__name__}).",
                    )

                if resp.status_code in (200, 201):
                    data = resp.json()
                    invited_user = data.get("invitedUser") or {}
                    graph_status = str(data.get("status") or "PendingAcceptance")
                    outcome: GraphInvitationOutcome = (
                        "already_redeemed"
                        if graph_status.lower() == "completed"
                        else "invitation_created"
                    )
                    return GraphInvitationResult(
                        outcome=outcome,
                        graph_invitation_id=data.get("id"),
                        invited_user_oid=invited_user.get("id"),
                        invite_redeem_url=data.get("inviteRedeemUrl"),
                        graph_status=graph_status,
                    )

                if resp.status_code in (401, 403):
                    err_code = _extract_graph_error_code(resp) or "graph_permission_denied"
                    logger.warning(
                        "graph_invitation_permission_denied",
                        status_code=resp.status_code,
                        error_code=err_code,
                    )
                    return GraphInvitationResult(
                        outcome="permission_denied",
                        error_code=err_code,
                        error_detail=(
                            "Microsoft Graph rejected the invitation request due to missing "
                            "permissions (requires User.Invite.All)."
                        ),
                    )

                if resp.status_code == 429 or resp.status_code >= 500:
                    retry_after = _parse_retry_after(resp.headers.get("Retry-After"))
                    logger.warning(
                        "graph_invitation_throttled_or_unavailable",
                        status_code=resp.status_code,
                        attempt=attempt,
                        retry_after=retry_after,
                    )
                    if attempt < max_attempts and (retry_after is None or retry_after <= 2):
                        time.sleep(retry_after or 0.25)
                        continue
                    return GraphInvitationResult(
                        outcome="throttled" if resp.status_code == 429 else "delivery_failed",
                        error_code=f"graph_http_{resp.status_code}",
                        error_detail=(
                            "Microsoft Graph throttled or temporarily rejected the request."
                        ),
                        retry_after_seconds=retry_after,
                    )

                err_code = _extract_graph_error_code(resp) or f"graph_http_{resp.status_code}"
                err_msg = _extract_graph_error_message(resp) or "Microsoft Graph rejected request."
                return GraphInvitationResult(
                    outcome="delivery_failed",
                    error_code=err_code,
                    error_detail=err_msg[:450],
                )
        finally:
            if client_owned:
                client.close()

        return GraphInvitationResult(
            outcome="delivery_failed",
            error_code="graph_unknown_failure",
            error_detail="Microsoft Graph invitation request did not complete.",
        )


def _extract_graph_error_code(resp: httpx.Response) -> str | None:
    try:
        payload = resp.json()
        err = payload.get("error") or {}
        code = err.get("code")
        return str(code) if code else None
    except Exception:
        return None


def _extract_graph_error_message(resp: httpx.Response) -> str | None:
    try:
        payload = resp.json()
        err = payload.get("error") or {}
        msg = err.get("message")
        return str(msg) if msg else None
    except Exception:
        return None


def _parse_retry_after(header_value: str | None) -> int | None:
    if not header_value:
        return None
    try:
        val = int(header_value.strip())
        return max(val, 0)
    except ValueError:
        return None
