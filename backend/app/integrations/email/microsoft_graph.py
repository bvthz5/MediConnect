"""Microsoft Graph B2B Invitations API provider for HospitalAdmin onboarding."""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Any

import httpx
import jwt

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.redirect_validation import validate_invitation_redirect_url
from app.integrations.email.acs_email import AzureCommunicationServicesEmailProvider
from app.integrations.email.contracts import (
    EntraB2BInvitationProvider,
    EntraDirectoryDeletionResult,
    EntraDirectoryUserProvider,
    EntraDirectoryUserResult,
    GraphInvitationDeliveryMode,
    GraphInvitationOutcome,
    GraphInvitationRequest,
    GraphInvitationResult,
    TransactionalEmailMessage,
    TransactionalEmailProvider,
)
from app.integrations.email.graph_errors import (
    GraphFailureCategory,
    classify_graph_exception,
    classify_graph_response,
)
from app.integrations.email.graph_guard import (
    LiveGraphBlockedInTestError,
    enforce_graph_provider_guard,
    enforce_graph_token_acquisition_guard,
)
from app.integrations.email.graph_mail import MicrosoftGraphMailProvider
from app.integrations.email.templates import (
    render_graph_b2b_custom_message,
    render_hospital_admin_invitation_email,
)
from app.modules.notifications.email_service import MediConnectEmailService
from app.modules.notifications.template_renderer import EmailTemplateKey

TENANT_INVITATIONS_BLOCKED_MESSAGE = (
    "Microsoft Entra has temporarily blocked guest invitations for this directory. "
    "Your invitation has not been submitted. Contact your Entra administrator or "
    "Microsoft Support."
)

logger = get_logger(__name__)

_GRAPH_SCOPE = "https://graph.microsoft.com/.default"
_GRAPH_REQUIRED_ROLE = "User.Invite.All"
_GRAPH_VALID_AUDIENCES = frozenset(
    {
        "https://graph.microsoft.com",
        "https://graph.microsoft.com/",
        "00000003-0000-0000-c000-000000000000",
    }
)
def validate_graph_invite_redirect_url(
    redirect_url: str,
    *,
    environment: str = "local",
    cors_origins: Sequence[str] = (),
    require_configured_domain: bool = False,
) -> str | None:
    """Validate that inviteRedirectUrl meets Microsoft Graph B2B and environment rules."""
    return validate_invitation_redirect_url(
        redirect_url,
        environment=environment,
        cors_origins=cors_origins,
        require_configured_domain=require_configured_domain,
    )


_NON_ROUTABLE_DOMAIN_SUFFIXES = (
    ".local",
    ".localhost",
    ".invalid",
    ".internal",
    ".lan",
    ".home.arpa",
)


def _is_valid_recipient_email(email: str) -> bool:
    cleaned = (email or "").strip()
    if not cleaned or any(ch in cleaned for ch in ("\r", "\n", " ")):
        return False
    if "@" not in cleaned:
        return False
    local, domain = cleaned.rsplit("@", 1)
    return bool(local) and "." in domain and not domain.startswith(".") and not domain.endswith(".")


def _is_non_routable_recipient_domain(email: str) -> bool:
    """Block synthetic/non-routable local domains from hitting live Microsoft Graph B2B."""
    cleaned = (email or "").strip().lower()
    if "@" not in cleaned:
        return False
    _, domain = cleaned.rsplit("@", 1)
    return domain == "localhost" or any(
        domain.endswith(suffix) for suffix in _NON_ROUTABLE_DOMAIN_SUFFIXES
    )


def _inspect_graph_token_permissions(access_token: str) -> str | None:
    """Safely inspect non-secret JWT claims (`aud`, `roles`) on real Entra app tokens.

    Never logs or returns the token string. Skips synthetic test tokens that are not 3-part JWTs.
    """
    if access_token.count(".") != 2:
        return None
    try:
        claims = jwt.decode(
            access_token,
            options={"verify_signature": False, "verify_exp": False, "verify_aud": False},
        )
    except Exception:
        return None

    aud = str(claims.get("aud") or "").strip()
    if aud and aud not in _GRAPH_VALID_AUDIENCES:
        return (
            f"Acquired token audience '{aud}' is not Microsoft Graph "
            "(expected https://graph.microsoft.com/.default)."
        )

    raw_roles = claims.get("roles")
    roles = (
        [str(r) for r in raw_roles]
        if isinstance(raw_roles, list)
        else ([str(raw_roles)] if isinstance(raw_roles, str) else [])
    )
    if _GRAPH_REQUIRED_ROLE not in roles:
        return (
            "Microsoft Graph app token is missing required application permission "
            "'User.Invite.All' (grant Application permission User.Invite.All with admin consent "
            "in Microsoft Entra ID)."
        )
    return None


class MicrosoftGraphInvitationProvider(EntraB2BInvitationProvider):
    """Creates and sends Microsoft Entra B2B guest invitations via Microsoft Graph."""

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
        token_provider: Any | None = None,
        transactional_email_provider: TransactionalEmailProvider | None = None,
        email_service: MediConnectEmailService | None = None,
    ) -> None:
        self._settings = settings
        self._http_client = http_client
        self._token_provider = token_provider
        self._transactional_email_provider = transactional_email_provider
        self._email_service = email_service
        enforce_graph_provider_guard(
            provider_name="MicrosoftGraphInvitationProvider",
            operation="__init__",
            settings=settings,
            http_client=http_client,
            token_provider=token_provider,
        )

    def _acquire_access_token(self) -> str:
        enforce_graph_token_acquisition_guard(
            provider_name="MicrosoftGraphInvitationProvider",
            settings=self._settings,
            token_provider=self._token_provider,
        )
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
        enforce_graph_provider_guard(
            provider_name="MicrosoftGraphInvitationProvider",
            operation="send_invitation",
            settings=self._settings,
            http_client=self._http_client,
            token_provider=self._token_provider,
        )
        if not self._settings.is_graph_invitation_configured:
            return GraphInvitationResult(
                outcome="not_configured",
                error_code="graph_not_configured",
                error_detail=(
                    "Microsoft Graph B2B invitation delivery is not configured in this environment."
                ),
            )

        if not _is_valid_recipient_email(request.invited_email):
            return GraphInvitationResult(
                outcome="delivery_failed",
                email_delivery_status="not_sent",
                error_code="invalid_recipient_email",
                error_detail="Recipient email address is invalid.",
            )

        if _is_non_routable_recipient_domain(request.invited_email):
            logger.warning("graph_invitation_non_routable_recipient_domain")
            return GraphInvitationResult(
                outcome="delivery_failed",
                email_delivery_status="not_sent",
                error_code="non_routable_recipient_domain",
                error_detail=(
                    "Recipient email uses a non-routable local/reserved domain "
                    "(e.g. .local, .localhost, .invalid) and cannot be invited via "
                    "Microsoft Entra B2B. Use a real routable email address."
                ),
            )

        redirect_error = validate_graph_invite_redirect_url(
            request.redirect_url,
            environment=self._settings.environment,
            cors_origins=self._settings.cors_origins,
            require_configured_domain=self._settings.environment in ("staging", "production"),
        )
        if redirect_error is not None:
            logger.warning("graph_invitation_invalid_redirect_url")
            return GraphInvitationResult(
                outcome="delivery_failed",
                error_code="invalid_redirect_url",
                error_detail=redirect_error[:480],
            )

        if (
            self._settings.email_branded_html_invitations
            and self._settings.resolved_branded_html_transport is None
            and self._transactional_email_provider is None
        ):
            logger.warning("graph_invitation_branded_email_provider_not_configured")
            return GraphInvitationResult(
                outcome="not_configured",
                error_code="branded_email_provider_not_configured",
                error_detail=(
                    "Branded HTML invitations are enabled (EMAIL_BRANDED_HTML_INVITATIONS=true), "
                    "but no HTML email provider is configured. Configure ACS_EMAIL_ENDPOINT and "
                    "EMAIL_FROM_ADDRESS (for Azure Communication Services Email), or configure "
                    "EMAIL_FROM_ADDRESS with Graph Mail.Send permission."
                ),
            )

        try:
            access_token = self._acquire_access_token()
        except LiveGraphBlockedInTestError:
            raise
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

        permission_error = _inspect_graph_token_permissions(access_token)
        if permission_error is not None:
            logger.warning("graph_token_missing_required_role", required_role=_GRAPH_REQUIRED_ROLE)
            return GraphInvitationResult(
                outcome="permission_denied",
                error_code="missing_user_invite_all",
                error_detail=permission_error,
            )

        use_branded_html = bool(
            self._settings.email_branded_html_invitations
            and (
                self._settings.resolved_branded_html_transport is not None
                or self._transactional_email_provider is not None
            )
        )
        body: dict[str, Any] = {
            "invitedUserEmailAddress": request.invited_email,
            "invitedUserDisplayName": request.display_name,
            "inviteRedirectUrl": request.redirect_url.strip(),
            "sendInvitationMessage": not use_branded_html,
            "invitedUserType": "Guest",
        }
        if request.reset_redemption:
            body["resetRedemption"] = True
        if not use_branded_html:
            custom_message = render_graph_b2b_custom_message(
                display_name=request.display_name,
                hospital_name=request.hospital_name,
                hospital_code=request.hospital_code,
                from_name=request.from_name,
                role_label=request.role_label,
            )
            body["invitedUserMessageInfo"] = {
                "customizedMessageBody": custom_message,
            }
        endpoint = f"{self._settings.graph_base_url.rstrip('/')}/invitations"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

        max_attempts = max(1, int(self._settings.graph_invitation_max_transient_attempts))
        max_inline_wait = max(
            0, int(self._settings.graph_invitation_max_inline_retry_after_seconds)
        )
        client_owned = self._http_client is None
        client = self._http_client or httpx.Client(timeout=15.0)
        try:
            for attempt in range(1, max_attempts + 1):
                try:
                    resp = client.post(endpoint, headers=headers, json=body)
                except httpx.HTTPError as exc:
                    err_info = classify_graph_exception(exc)
                    if err_info.category == GraphFailureCategory.NETWORK_CONNECT_FAILURE:
                        logger.warning(
                            "graph_invitation_connect_error",
                            attempt=attempt,
                            exc_type=type(exc).__name__,
                            failure_category=err_info.category.value,
                            retryable=attempt < max_attempts,
                        )
                        if attempt < max_attempts:
                            time.sleep(0.5 * attempt)
                            continue
                        return GraphInvitationResult(
                            outcome="delivery_failed",
                            email_delivery_status="not_sent",
                            error_code="graph_network_error",
                            error_detail=err_info.message,
                            failure_category=err_info.category.value,
                            retryable=False,
                        )
                    if err_info.category == GraphFailureCategory.NETWORK_TIMEOUT_AMBIGUOUS:
                        logger.warning(
                            "graph_invitation_timeout_ambiguous",
                            attempt=attempt,
                            exc_type=type(exc).__name__,
                            failure_category=err_info.category.value,
                            retryable=False,
                        )
                        return GraphInvitationResult(
                            outcome="delivery_failed",
                            email_delivery_status="not_sent",
                            error_code="graph_timeout_ambiguous",
                            error_detail=err_info.message,
                            failure_category=err_info.category.value,
                            retryable=False,
                        )
                    logger.warning(
                        "graph_invitation_http_error",
                        attempt=attempt,
                        exc_type=type(exc).__name__,
                        failure_category=err_info.category.value,
                        retryable=False,
                    )
                    return GraphInvitationResult(
                        outcome="delivery_failed",
                        email_delivery_status="not_sent",
                        error_code="graph_network_error",
                        error_detail=err_info.message,
                        failure_category=err_info.category.value,
                        retryable=False,
                    )

                if resp.status_code in (200, 201):
                    try:
                        data = resp.json()
                        if not isinstance(data, dict):
                            raise ValueError("Graph response JSON is not an object.")
                    except Exception:
                        graph_req_id = resp.headers.get("request-id")
                        graph_corr_id = resp.headers.get("client-request-id")
                        logger.warning(
                            "graph_invitation_malformed_response",
                            status_code=resp.status_code,
                            graph_request_id=graph_req_id,
                            failure_category=GraphFailureCategory.MALFORMED_RESPONSE.value,
                        )
                        return GraphInvitationResult(
                            outcome="delivery_failed",
                            http_status=resp.status_code,
                            graph_request_id=graph_req_id,
                            graph_correlation_id=graph_corr_id,
                            email_delivery_status="not_sent",
                            error_code="graph_malformed_response",
                            error_detail=(
                                "Microsoft Graph returned an unexpected non-JSON success response; "
                                "reconcile invitation state before retrying."
                            ),
                            failure_category=GraphFailureCategory.MALFORMED_RESPONSE.value,
                            retryable=False,
                        )
                    invited_user = data.get("invitedUser") or {}
                    graph_status = str(data.get("status") or "PendingAcceptance")
                    redeem_url = data.get("inviteRedeemUrl")
                    graph_req_id = resp.headers.get("request-id")
                    graph_corr_id = resp.headers.get("client-request-id")
                    outcome: GraphInvitationOutcome = (
                        "already_redeemed"
                        if graph_status.lower() == "completed"
                        else "invitation_created"
                    )

                    email_delivery_status = "graph_native"
                    email_provider_name: str | None = "graph_native"
                    email_msg_id: str | None = None
                    email_detail: str | None = None

                    if use_branded_html and outcome != "already_redeemed":
                        if not isinstance(redeem_url, str) or not redeem_url.strip():
                            return GraphInvitationResult(
                                outcome="email_delivery_failed",
                                http_status=resp.status_code,
                                graph_invitation_id=data.get("id"),
                                invited_user_oid=invited_user.get("id"),
                                graph_status=graph_status,
                                graph_request_id=graph_req_id,
                                graph_correlation_id=graph_corr_id,
                                delivery_mode="branded_html_email",
                                email_delivery_status="email_failed",
                                error_code="missing_redeem_url",
                                error_detail=(
                                    "Microsoft Graph created the invitation without an "
                                    "inviteRedeemUrl, so the branded HTML email could not be sent."
                                ),
                                email_delivery_detail=(
                                    "Graph invitation created without inviteRedeemUrl."
                                ),
                            )
                        transport_kind = self._settings.resolved_branded_html_transport
                        if self._transactional_email_provider is not None:
                            rendered = render_hospital_admin_invitation_email(
                                display_name=request.display_name,
                                invited_email=request.invited_email,
                                hospital_name=request.hospital_name,
                                hospital_code=request.hospital_code,
                                redeem_url=redeem_url,
                                expires_at=request.expires_at,
                                from_name=request.from_name,
                                role_label=request.role_label,
                            )
                            receipt = self._transactional_email_provider.send_email(
                                TransactionalEmailMessage(
                                    email_type="onboarding_notification",
                                    recipient_email=request.invited_email,
                                    recipient_name=request.display_name,
                                    subject=rendered.subject,
                                    plain_body=rendered.plain_body,
                                    html_body=rendered.html_body,
                                )
                            )
                            email_accepted = receipt.accepted
                            email_provider_name = receipt.provider
                            email_msg_id = receipt.provider_message_ref
                            email_err_code = receipt.error_code
                            email_detail = receipt.error_detail
                        elif transport_kind == "branded_provider":
                            email_svc = self._email_service or MediConnectEmailService(
                                self._settings
                            )
                            tpl_key: EmailTemplateKey = (
                                "doctor_invitation"
                                if request.role_label.lower() == "doctor"
                                else "hospital_admin_invitation"
                            )
                            _, send_res = email_svc.send_template_email(
                                template_key=tpl_key,
                                recipient_email=request.invited_email,
                                recipient_name=request.display_name,
                                context={
                                    "recipient_name": request.display_name,
                                    "recipient_email": request.invited_email,
                                    "hospital_name": request.hospital_name,
                                    "hospital_code": request.hospital_code,
                                    "role_name": request.role_label,
                                    "inviter_name": f"{request.from_name} Administration",
                                    "cta_url": redeem_url,
                                    "expires_at": request.expires_at,
                                    "brand_name": request.from_name,
                                },
                                idempotency_key=(
                                    f"invite-{data.get('id')}" if data.get("id") else None
                                ),
                            )
                            email_accepted = send_res.accepted
                            email_provider_name = send_res.provider
                            email_msg_id = send_res.message_id
                            email_err_code = send_res.error_code
                            email_detail = send_res.error_detail
                        elif transport_kind == "graph_mail":
                            rendered = render_hospital_admin_invitation_email(
                                display_name=request.display_name,
                                invited_email=request.invited_email,
                                hospital_name=request.hospital_name,
                                hospital_code=request.hospital_code,
                                redeem_url=redeem_url,
                                expires_at=request.expires_at,
                                from_name=request.from_name,
                                role_label=request.role_label,
                            )
                            receipt = MicrosoftGraphMailProvider(
                                self._settings,
                                http_client=client,
                                token_provider=lambda: access_token,
                            ).send_email(
                                TransactionalEmailMessage(
                                    email_type="onboarding_notification",
                                    recipient_email=request.invited_email,
                                    recipient_name=request.display_name,
                                    subject=rendered.subject,
                                    plain_body=rendered.plain_body,
                                    html_body=rendered.html_body,
                                )
                            )
                            email_accepted = receipt.accepted
                            email_provider_name = receipt.provider
                            email_msg_id = receipt.provider_message_ref
                            email_err_code = receipt.error_code
                            email_detail = receipt.error_detail
                        else:
                            rendered = render_hospital_admin_invitation_email(
                                display_name=request.display_name,
                                invited_email=request.invited_email,
                                hospital_name=request.hospital_name,
                                hospital_code=request.hospital_code,
                                redeem_url=redeem_url,
                                expires_at=request.expires_at,
                                from_name=request.from_name,
                                role_label=request.role_label,
                            )
                            receipt = AzureCommunicationServicesEmailProvider(
                                self._settings
                            ).send_email(
                                TransactionalEmailMessage(
                                    email_type="onboarding_notification",
                                    recipient_email=request.invited_email,
                                    recipient_name=request.display_name,
                                    subject=rendered.subject,
                                    plain_body=rendered.plain_body,
                                    html_body=rendered.html_body,
                                )
                            )
                            email_accepted = receipt.accepted
                            email_provider_name = receipt.provider
                            email_msg_id = receipt.provider_message_ref
                            email_err_code = receipt.error_code
                            email_detail = receipt.error_detail

                        if not email_accepted:
                            return GraphInvitationResult(
                                outcome="email_delivery_failed",
                                http_status=resp.status_code,
                                graph_invitation_id=data.get("id"),
                                invited_user_oid=invited_user.get("id"),
                                invite_redeem_url=redeem_url,
                                graph_status=graph_status,
                                graph_request_id=graph_req_id,
                                graph_correlation_id=graph_corr_id,
                                delivery_mode="branded_html_email",
                                email_delivery_status="email_failed",
                                email_provider=email_provider_name,
                                email_provider_message_id=email_msg_id,
                                email_delivery_detail=(
                                    email_detail
                                    or "Invitation created — branded email delivery failed."
                                )[:480],
                                error_code=email_err_code or "branded_email_delivery_failed",
                                error_detail=(
                                    email_detail
                                    or "Invitation created — branded HTML email delivery failed."
                                )[:480],
                            )
                        email_delivery_status = "sent"
                        email_detail = (
                            f"Branded HTML invitation email submitted via {email_provider_name}."
                        )

                    delivery_mode: GraphInvitationDeliveryMode = (
                        "branded_html_email" if use_branded_html else "graph_b2b_invitation"
                    )
                    logger.info(
                        "graph_invitation_submitted",
                        http_status=resp.status_code,
                        graph_status=graph_status,
                        has_guest_oid=bool(invited_user.get("id")),
                        branded_html=use_branded_html,
                        delivery_mode=delivery_mode,
                        email_provider=email_provider_name,
                        graph_request_id=graph_req_id,
                        graph_correlation_id=graph_corr_id,
                    )
                    return GraphInvitationResult(
                        outcome=outcome,
                        http_status=resp.status_code,
                        graph_invitation_id=data.get("id"),
                        invited_user_oid=invited_user.get("id"),
                        invite_redeem_url=redeem_url,
                        graph_status=graph_status,
                        graph_request_id=graph_req_id,
                        graph_correlation_id=graph_corr_id,
                        delivery_mode=delivery_mode,
                        email_delivery_status=email_delivery_status,
                        email_provider=email_provider_name,
                        email_provider_message_id=email_msg_id,
                        email_delivery_detail=email_detail,
                    )

                err_info = classify_graph_response(resp)
                if err_info.category in (
                    GraphFailureCategory.TENANT_INVITATIONS_BLOCKED,
                    GraphFailureCategory.INVALID_CREDENTIALS,
                    GraphFailureCategory.INSUFFICIENT_PERMISSIONS,
                ):
                    is_tenant_blocked = (
                        err_info.category == GraphFailureCategory.TENANT_INVITATIONS_BLOCKED
                    )
                    raw_err_code = err_info.graph_error_code or err_info.category.value
                    raw_msg = err_info.message
                    logger.warning(
                        "graph_invitation_permission_denied",
                        status_code=resp.status_code,
                        failure_category=err_info.category.value,
                        error_code=err_info.category.value,
                        graph_error_code=raw_err_code,
                        tenant_blocked=is_tenant_blocked,
                        graph_request_id=err_info.request_id,
                        graph_correlation_id=err_info.client_request_id,
                    )
                    if is_tenant_blocked:
                        detail = (
                            f"{TENANT_INVITATIONS_BLOCKED_MESSAGE} "
                            f"(Graph {resp.status_code} {raw_err_code}: {raw_msg})"
                        )
                        normalized_code = "tenant_invitations_blocked"
                    elif err_info.category == GraphFailureCategory.INVALID_CREDENTIALS:
                        detail = (
                            f"Microsoft Graph rejected the application token ({raw_err_code})."
                        )
                        normalized_code = "graph_auth_failed"
                    else:
                        detail = (
                            f"Microsoft Graph rejected the invitation ({raw_err_code}): {raw_msg}"
                            if raw_msg
                            else (
                                "Microsoft Graph rejected the invitation request due to missing "
                                "permissions (requires User.Invite.All with admin consent and "
                                "tenant external collaboration permissions)."
                            )
                        )
                        normalized_code = raw_err_code
                    return GraphInvitationResult(
                        outcome="permission_denied",
                        http_status=resp.status_code,
                        graph_request_id=err_info.request_id,
                        graph_correlation_id=err_info.client_request_id,
                        tenant_invitations_blocked=is_tenant_blocked,
                        email_delivery_status="not_sent",
                        error_code=normalized_code,
                        graph_error_code=raw_err_code,
                        error_detail=detail[:480],
                        failure_category=err_info.category.value,
                        retryable=False,
                    )

                if err_info.category in (
                    GraphFailureCategory.RATE_LIMITED,
                    GraphFailureCategory.TRANSIENT_SERVICE_ERROR,
                ):
                    retry_after = err_info.retry_after_seconds
                    err_code = err_info.graph_error_code or f"graph_http_{resp.status_code}"
                    logger.warning(
                        "graph_invitation_throttled_or_unavailable",
                        status_code=resp.status_code,
                        failure_category=err_info.category.value,
                        error_code=err_code,
                        attempt=attempt,
                        retry_after=retry_after,
                        graph_request_id=err_info.request_id,
                        graph_correlation_id=err_info.client_request_id,
                    )
                    if attempt < max_attempts and (
                        retry_after is None or retry_after <= max_inline_wait
                    ):
                        delay = float(retry_after) if retry_after is not None else 0.5 * attempt
                        if delay > 0:
                            time.sleep(delay)
                        continue
                    return GraphInvitationResult(
                        outcome="throttled" if resp.status_code == 429 else "delivery_failed",
                        http_status=resp.status_code,
                        graph_request_id=err_info.request_id,
                        graph_correlation_id=err_info.client_request_id,
                        email_delivery_status="not_sent",
                        error_code=err_code,
                        graph_error_code=err_info.graph_error_code,
                        error_detail=(
                            "Microsoft Graph throttled or temporarily rejected the request."
                        ),
                        retry_after_seconds=retry_after,
                        failure_category=err_info.category.value,
                        retryable=True,
                    )

                err_code = err_info.graph_error_code or f"graph_http_{resp.status_code}"
                err_msg = err_info.message or "Microsoft Graph rejected request."
                logger.warning(
                    "graph_invitation_rejected",
                    status_code=resp.status_code,
                    failure_category=err_info.category.value,
                    error_code=err_code,
                    graph_request_id=err_info.request_id,
                    graph_correlation_id=err_info.client_request_id,
                )
                return GraphInvitationResult(
                    outcome="delivery_failed",
                    http_status=resp.status_code,
                    graph_request_id=err_info.request_id,
                    graph_correlation_id=err_info.client_request_id,
                    email_delivery_status="not_sent",
                    error_code=err_code,
                    graph_error_code=err_info.graph_error_code,
                    error_detail=err_msg[:480],
                    failure_category=err_info.category.value,
                    retryable=False,
                )
        finally:
            if client_owned:
                client.close()

        return GraphInvitationResult(
            outcome="delivery_failed",
            error_code="graph_unknown_failure",
            error_detail="Microsoft Graph invitation request did not complete.",
        )


def _extract_graph_diagnostic_ids(resp: httpx.Response) -> tuple[str | None, str | None]:
    """Extract request-id and client-request-id from Graph headers or error.innerError."""
    req_id = resp.headers.get("request-id")
    corr_id = resp.headers.get("client-request-id")
    if req_id and corr_id:
        return req_id, corr_id
    try:
        payload = resp.json()
        inner = (payload.get("error") or {}).get("innerError") or {}
        if not req_id and inner.get("request-id"):
            req_id = str(inner["request-id"])
        if not corr_id and inner.get("client-request-id"):
            corr_id = str(inner["client-request-id"])
    except Exception:
        return req_id, corr_id or req_id
    return req_id, corr_id or req_id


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


def _is_valid_entra_oid(entra_oid: str | None) -> bool:
    cleaned = (entra_oid or "").strip()
    if not cleaned or cleaned.startswith("pending-invite:"):
        return False
    return "/" not in cleaned and "\\" not in cleaned and " " not in cleaned


class MicrosoftGraphDirectoryProvider(EntraDirectoryUserProvider):
    """Inspects and soft-deletes Microsoft Entra users by immutable Object ID."""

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
        enforce_graph_provider_guard(
            provider_name="MicrosoftGraphDirectoryProvider",
            operation="__init__",
            settings=settings,
            http_client=http_client,
            token_provider=token_provider,
        )
        self._token_helper = MicrosoftGraphInvitationProvider(
            settings,
            http_client=http_client,
            token_provider=token_provider,
        )

    def _acquire_headers(self) -> tuple[dict[str, str] | None, str | None]:
        if not self._settings.is_graph_invitation_configured:
            return None, "graph_not_configured"
        try:
            token = self._token_helper._acquire_access_token()
        except LiveGraphBlockedInTestError:
            raise
        except Exception as exc:
            logger.warning("graph_directory_token_failed", exc_type=type(exc).__name__)
            return None, f"Failed to acquire Microsoft Graph token ({type(exc).__name__})."
        return {"Authorization": f"Bearer {token}"}, None

    def get_user_status(self, entra_oid: str) -> EntraDirectoryUserResult:
        enforce_graph_provider_guard(
            provider_name="MicrosoftGraphDirectoryProvider",
            operation="get_user_status",
            settings=self._settings,
            http_client=self._http_client,
            token_provider=self._token_provider,
        )
        oid = (entra_oid or "").strip()
        if not _is_valid_entra_oid(oid):
            return EntraDirectoryUserResult(
                status="not_linked",
                error_code="not_linked",
                error_detail="No immutable Microsoft Entra Object ID is linked.",
            )
        headers, err = self._acquire_headers()
        if err == "graph_not_configured":
            return EntraDirectoryUserResult(
                status="not_configured",
                entra_oid=oid,
                error_code="graph_not_configured",
                error_detail="Microsoft Graph is not configured in this environment.",
            )
        if headers is None:
            return EntraDirectoryUserResult(
                status="failed",
                entra_oid=oid,
                error_code="graph_auth_failed",
                error_detail=err,
            )

        base = self._settings.graph_base_url.rstrip("/")
        client_owned = self._http_client is None
        client = self._http_client or httpx.Client(timeout=15.0)
        try:
            resp = client.get(
                f"{base}/users/{oid}",
                params={"$select": "id,accountEnabled,userType"},
                headers=headers,
            )
            if resp.status_code == 200:
                data = resp.json()
                enabled = bool(data.get("accountEnabled", True))
                return EntraDirectoryUserResult(
                    status="active" if enabled else "disabled",
                    http_status=200,
                    entra_oid=oid,
                    account_enabled=enabled,
                )
            if resp.status_code == 404:
                del_resp = client.get(
                    f"{base}/directory/deletedItems/{oid}",
                    params={"$select": "id,deletedDateTime"},
                    headers=headers,
                )
                if del_resp.status_code == 200:
                    return EntraDirectoryUserResult(
                        status="deleted_recoverable",
                        http_status=200,
                        entra_oid=oid,
                    )
                return EntraDirectoryUserResult(
                    status="not_found",
                    http_status=404,
                    entra_oid=oid,
                    error_code="user_not_found",
                    error_detail="No user found in this Microsoft Entra tenant for the linked OID.",
                )
            if resp.status_code in (401, 403):
                err_code = _extract_graph_error_code(resp) or "graph_permission_denied"
                err_msg = _extract_graph_error_message(resp)
                return EntraDirectoryUserResult(
                    status="permission_denied",
                    http_status=resp.status_code,
                    entra_oid=oid,
                    error_code=err_code,
                    error_detail=(err_msg or "Microsoft Graph denied user directory read.")[:480],
                    required_permission="User.Read.All",
                )
            return EntraDirectoryUserResult(
                status="failed",
                http_status=resp.status_code,
                entra_oid=oid,
                error_code=_extract_graph_error_code(resp) or f"graph_http_{resp.status_code}",
                error_detail=(_extract_graph_error_message(resp) or "Graph lookup failed.")[:480],
            )
        except httpx.HTTPError as exc:
            return EntraDirectoryUserResult(
                status="failed",
                entra_oid=oid,
                error_code="graph_network_error",
                error_detail=f"Microsoft Graph request failed ({type(exc).__name__}).",
            )
        finally:
            if client_owned:
                client.close()

    def delete_user(self, entra_oid: str) -> EntraDirectoryDeletionResult:
        """Move Entra user to recoverable deleted-users container (never permanently purges)."""
        enforce_graph_provider_guard(
            provider_name="MicrosoftGraphDirectoryProvider",
            operation="delete_user",
            settings=self._settings,
            http_client=self._http_client,
            token_provider=self._token_provider,
        )
        oid = (entra_oid or "").strip()
        if not _is_valid_entra_oid(oid):
            return EntraDirectoryDeletionResult(
                outcome="not_linked",
                error_code="not_linked",
                error_detail="No immutable Microsoft Entra Object ID is linked.",
            )
        headers, err = self._acquire_headers()
        if err == "graph_not_configured":
            return EntraDirectoryDeletionResult(
                outcome="not_configured",
                entra_oid=oid,
                error_code="graph_not_configured",
                error_detail="Microsoft Graph is not configured in this environment.",
            )
        if headers is None:
            return EntraDirectoryDeletionResult(
                outcome="failed",
                entra_oid=oid,
                error_code="graph_auth_failed",
                error_detail=err,
            )

        base = self._settings.graph_base_url.rstrip("/")
        client_owned = self._http_client is None
        client = self._http_client or httpx.Client(timeout=15.0)
        try:
            resp = client.delete(f"{base}/users/{oid}", headers=headers)
            if resp.status_code in (200, 204):
                logger.info("graph_directory_user_soft_deleted", entra_oid=oid)
                return EntraDirectoryDeletionResult(
                    outcome="deleted_in_entra",
                    http_status=resp.status_code,
                    entra_oid=oid,
                )
            if resp.status_code == 404:
                del_resp = client.get(
                    f"{base}/directory/deletedItems/{oid}",
                    params={"$select": "id"},
                    headers=headers,
                )
                if del_resp.status_code == 200:
                    return EntraDirectoryDeletionResult(
                        outcome="already_deleted",
                        http_status=200,
                        entra_oid=oid,
                    )
                return EntraDirectoryDeletionResult(
                    outcome="not_found",
                    http_status=404,
                    entra_oid=oid,
                    error_code="user_not_found",
                    error_detail="User not found in Microsoft Entra directory.",
                )
            if resp.status_code in (401, 403):
                err_code = _extract_graph_error_code(resp) or "graph_permission_denied"
                err_msg = _extract_graph_error_message(resp)
                return EntraDirectoryDeletionResult(
                    outcome="permission_denied",
                    http_status=resp.status_code,
                    entra_oid=oid,
                    error_code=err_code,
                    error_detail=(
                        err_msg
                        or "Microsoft Graph denied user deletion (requires User.ReadWrite.All "
                        "application permission with admin consent)."
                    )[:480],
                    required_permission="User.ReadWrite.All",
                )
            return EntraDirectoryDeletionResult(
                outcome="failed",
                http_status=resp.status_code,
                entra_oid=oid,
                error_code=_extract_graph_error_code(resp) or f"graph_http_{resp.status_code}",
                error_detail=(_extract_graph_error_message(resp) or "Graph delete failed.")[:480],
            )
        except httpx.HTTPError as exc:
            return EntraDirectoryDeletionResult(
                outcome="failed",
                entra_oid=oid,
                error_code="graph_network_error",
                error_detail=f"Microsoft Graph request failed ({type(exc).__name__}).",
            )
        finally:
            if client_owned:
                client.close()

    def restore_deleted_user(self, entra_oid: str) -> EntraDirectoryDeletionResult:
        """Restore a recoverable deleted Entra user via /directory/deletedItems/{id}/restore."""
        enforce_graph_provider_guard(
            provider_name="MicrosoftGraphDirectoryProvider",
            operation="restore_deleted_user",
            settings=self._settings,
            http_client=self._http_client,
            token_provider=self._token_provider,
        )
        oid = (entra_oid or "").strip()
        if not _is_valid_entra_oid(oid):
            return EntraDirectoryDeletionResult(
                outcome="not_linked",
                error_code="not_linked",
                error_detail="No immutable Microsoft Entra Object ID is linked.",
            )
        headers, err = self._acquire_headers()
        if err == "graph_not_configured":
            return EntraDirectoryDeletionResult(
                outcome="not_configured",
                entra_oid=oid,
                error_code="graph_not_configured",
                error_detail="Microsoft Graph is not configured in this environment.",
            )
        if headers is None:
            return EntraDirectoryDeletionResult(
                outcome="failed",
                entra_oid=oid,
                error_code="graph_auth_failed",
                error_detail=err,
            )

        base = self._settings.graph_base_url.rstrip("/")
        client_owned = self._http_client is None
        client = self._http_client or httpx.Client(timeout=15.0)
        try:
            resp = client.post(
                f"{base}/directory/deletedItems/{oid}/restore",
                headers=headers,
            )
            if resp.status_code in (200, 204):
                logger.info("graph_directory_user_restored", entra_oid=oid)
                return EntraDirectoryDeletionResult(
                    outcome="deleted_in_entra",
                    http_status=resp.status_code,
                    entra_oid=oid,
                )
            if resp.status_code == 404:
                return EntraDirectoryDeletionResult(
                    outcome="not_found",
                    http_status=404,
                    entra_oid=oid,
                    error_code="deleted_user_not_found",
                    error_detail="No recoverable deleted Entra user found for this OID.",
                )
            if resp.status_code in (401, 403):
                return EntraDirectoryDeletionResult(
                    outcome="permission_denied",
                    http_status=resp.status_code,
                    entra_oid=oid,
                    error_code=_extract_graph_error_code(resp) or "graph_permission_denied",
                    error_detail=(
                        _extract_graph_error_message(resp)
                        or "Microsoft Graph denied restoring deleted user."
                    )[:480],
                    required_permission="User.ReadWrite.All",
                )
            return EntraDirectoryDeletionResult(
                outcome="failed",
                http_status=resp.status_code,
                entra_oid=oid,
                error_code=_extract_graph_error_code(resp) or f"graph_http_{resp.status_code}",
                error_detail=(
                    _extract_graph_error_message(resp) or "Graph restore failed."
                )[:480],
            )
        except httpx.HTTPError as exc:
            return EntraDirectoryDeletionResult(
                outcome="failed",
                entra_oid=oid,
                error_code="graph_network_error",
                error_detail=f"Microsoft Graph request failed ({type(exc).__name__}).",
            )
        finally:
            if client_owned:
                client.close()
