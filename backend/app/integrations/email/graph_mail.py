"""Microsoft Graph Mail (`sendMail`) provider for branded HTML transactional emails.

Dispatches full branded HTML invitation and notification emails through Microsoft Graph
`POST /v1.0/users/{sender}/sendMail` using OAuth2 application authentication (Managed
Identity, certificate, or client secret) — never SMTP basic authentication or passwords.

Prerequisites in Microsoft Entra ID / Microsoft 365:
- Application permission `Mail.Send` with admin consent (scoped via Exchange RBAC for
  Applications to the sender mailbox in production).
- An Exchange Online mailbox licensed for `EMAIL_FROM_ADDRESS`.
"""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import quote

import httpx
import jwt

from app.core.config import Settings
from app.core.logging import get_logger
from app.integrations.email.contracts import (
    TransactionalEmailMessage,
    TransactionalEmailProvider,
    TransactionalEmailReceipt,
)
from app.integrations.email.graph_guard import (
    LiveGraphBlockedInTestError,
    enforce_graph_provider_guard,
    enforce_graph_token_acquisition_guard,
)

logger = get_logger(__name__)

_GRAPH_SCOPE = "https://graph.microsoft.com/.default"
_GRAPH_MAIL_REQUIRED_ROLE = "Mail.Send"
_GRAPH_VALID_AUDIENCES = frozenset(
    {
        "https://graph.microsoft.com",
        "https://graph.microsoft.com/",
        "00000003-0000-0000-c000-000000000000",
    }
)
_NON_ROUTABLE_DOMAIN_SUFFIXES = (
    ".local",
    ".localhost",
    ".invalid",
    ".internal",
    ".lan",
    ".home.arpa",
)


def _is_non_routable_recipient_domain(email: str) -> bool:
    cleaned = (email or "").strip().lower()
    if "@" not in cleaned:
        return False
    _, domain = cleaned.rsplit("@", 1)
    return domain == "localhost" or any(
        domain.endswith(suffix) for suffix in _NON_ROUTABLE_DOMAIN_SUFFIXES
    )


def _inspect_graph_mail_permissions(access_token: str) -> str | None:
    """Safely inspect non-secret JWT claims (`aud`, `roles`) for `Mail.Send`.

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
    if _GRAPH_MAIL_REQUIRED_ROLE not in roles:
        return (
            "Microsoft Graph app token is missing required application permission 'Mail.Send' "
            "for branded HTML email delivery (grant Application permission Mail.Send with admin "
            "consent in Microsoft Entra ID, or configure ACS_EMAIL_ENDPOINT for Azure "
            "Communication Services Email)."
        )
    return None


def _extract_graph_error(resp: httpx.Response) -> tuple[str | None, str | None]:
    try:
        payload = resp.json()
        err = payload.get("error") or {}
        code = str(err.get("code")) if err.get("code") else None
        msg = str(err.get("message")) if err.get("message") else None
        return code, msg
    except Exception:
        return None, None


def _parse_retry_after(header_value: str | None) -> int | None:
    if not header_value:
        return None
    try:
        return max(int(header_value.strip()), 0)
    except ValueError:
        return None


class MicrosoftGraphMailProvider(TransactionalEmailProvider):
    """Sends branded HTML emails via Microsoft Graph `POST /users/{sender}/sendMail`."""

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.Client | None = None,
        token_provider: Any | None = None,
        save_to_sent_items: bool = False,
    ) -> None:
        self._settings = settings
        self._http_client = http_client
        self._token_provider = token_provider
        self._save_to_sent_items = save_to_sent_items
        enforce_graph_provider_guard(
            provider_name="MicrosoftGraphMailProvider",
            operation="__init__",
            settings=settings,
            http_client=http_client,
            token_provider=token_provider,
        )

    def _acquire_access_token(self) -> str:
        enforce_graph_token_acquisition_guard(
            provider_name="MicrosoftGraphMailProvider",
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

    def send_email(self, message: TransactionalEmailMessage) -> TransactionalEmailReceipt:
        enforce_graph_provider_guard(
            provider_name="MicrosoftGraphMailProvider",
            operation="send_email",
            settings=self._settings,
            http_client=self._http_client,
            token_provider=self._token_provider,
        )
        sender_address = self._settings.email_from_address.strip()
        if not self._settings.is_graph_mail_configured or not sender_address:
            return TransactionalEmailReceipt(
                accepted=False,
                provider="microsoft_graph_mail",
                status="not_configured",
                error_code="graph_mail_not_configured",
                error_detail=(
                    "Microsoft Graph Mail delivery requires Graph credentials and a licensed "
                    "EMAIL_FROM_ADDRESS mailbox."
                ),
            )

        recipient_email = (message.recipient_email or "").strip()
        if (
            not recipient_email
            or any(ch in recipient_email for ch in ("\r", "\n", " "))
            or "@" not in recipient_email
            or "." not in recipient_email.rsplit("@", 1)[-1]
        ):
            return TransactionalEmailReceipt(
                accepted=False,
                provider="microsoft_graph_mail",
                status="failed",
                error_code="invalid_recipient_email",
                error_detail="Recipient email address is invalid.",
            )

        if _is_non_routable_recipient_domain(recipient_email):
            return TransactionalEmailReceipt(
                accepted=False,
                provider="microsoft_graph_mail",
                status="failed",
                error_code="non_routable_recipient_domain",
                error_detail=(
                    "Recipient email uses a non-routable local/reserved domain and "
                    "cannot be sent via Microsoft Graph sendMail."
                ),
            )

        try:
            access_token = self._acquire_access_token()
        except LiveGraphBlockedInTestError:
            raise
        except Exception as exc:
            logger.warning(
                "graph_mail_token_acquisition_failed",
                exc_type=type(exc).__name__,
                auth_mode=self._settings.graph_auth_mode,
            )
            return TransactionalEmailReceipt(
                accepted=False,
                provider="microsoft_graph_mail",
                status="failed",
                error_code="graph_mail_auth_failed",
                error_detail=f"Failed to acquire Microsoft Graph token ({type(exc).__name__}).",
            )

        permission_error = _inspect_graph_mail_permissions(access_token)
        if permission_error is not None:
            logger.warning(
                "graph_mail_token_missing_required_role",
                required_role=_GRAPH_MAIL_REQUIRED_ROLE,
            )
            return TransactionalEmailReceipt(
                accepted=False,
                provider="microsoft_graph_mail",
                status="failed",
                error_code="missing_mail_send",
                error_detail=permission_error,
            )

        if not (message.subject or "").strip():
            return TransactionalEmailReceipt(
                accepted=False,
                provider="microsoft_graph_mail",
                status="failed",
                error_code="invalid_email_subject",
                error_detail="Email subject must not be empty.",
            )

        encoded_sender = quote(sender_address, safe="")
        endpoint = f"{self._settings.graph_base_url.rstrip('/')}/users/{encoded_sender}/sendMail"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }
        has_html = bool(message.html_body and message.html_body.strip())
        payload: dict[str, Any] = {
            "message": {
                "subject": message.subject,
                "body": {
                    "contentType": "HTML" if has_html else "Text",
                    "content": message.html_body if has_html else message.plain_body,
                },
                "toRecipients": [
                    {
                        "emailAddress": {
                            "address": recipient_email,
                            "name": message.recipient_name,
                        }
                    }
                ],
            },
            "saveToSentItems": self._save_to_sent_items,
        }

        max_attempts = 2
        client_owned = self._http_client is None
        client = self._http_client or httpx.Client(timeout=15.0)
        try:
            for attempt in range(1, max_attempts + 1):
                try:
                    resp = client.post(endpoint, headers=headers, json=payload)
                except httpx.HTTPError as exc:
                    logger.warning(
                        "graph_mail_http_error",
                        attempt=attempt,
                        exc_type=type(exc).__name__,
                    )
                    if attempt < max_attempts:
                        time.sleep(0.25)
                        continue
                    return TransactionalEmailReceipt(
                        accepted=False,
                        provider="microsoft_graph_mail",
                        status="failed",
                        error_code="graph_mail_network_error",
                        error_detail=f"Microsoft Graph sendMail failed ({type(exc).__name__}).",
                    )

                if resp.status_code in (200, 202):
                    req_id = resp.headers.get("request-id") or resp.headers.get("client-request-id")
                    logger.info(
                        "graph_mail_submitted",
                        status_code=resp.status_code,
                        email_type=message.email_type,
                    )
                    return TransactionalEmailReceipt(
                        accepted=True,
                        provider="microsoft_graph_mail",
                        provider_message_ref=req_id,
                        status="accepted",
                    )

                err_code, err_msg = _extract_graph_error(resp)
                req_id = resp.headers.get("request-id") or resp.headers.get("client-request-id")
                client_req_id = resp.headers.get("client-request-id")
                www_auth = resp.headers.get("www-authenticate")

                if resp.status_code == 401:
                    logger.warning(
                        "graph_mail_rejected_401",
                        status_code=resp.status_code,
                        error_code=err_code,
                        request_id=req_id,
                        client_request_id=client_req_id,
                        has_www_authenticate=bool(www_auth),
                    )
                    if err_msg:
                        detail = (
                            f"Microsoft Graph sendMail authentication failed "
                            f"({err_code or 401}): {err_msg}"
                        )
                    else:
                        detail = (
                            f"Exchange Online rejected sendMail (HTTP 401, empty body) for "
                            f"sender '{sender_address}' even though the app token contains "
                            "Mail.Send. Verify that this tenant has an active Exchange Online "
                            "subscription and that EMAIL_FROM_ADDRESS has a licensed, "
                            "provisioned Exchange Online mailbox."
                        )
                    return TransactionalEmailReceipt(
                        accepted=False,
                        provider="microsoft_graph_mail",
                        provider_message_ref=req_id,
                        status="failed",
                        error_code=err_code or "graph_mail_http_401",
                        error_detail=detail[:480],
                    )

                if resp.status_code == 403:
                    logger.warning(
                        "graph_mail_rejected_403",
                        status_code=resp.status_code,
                        error_code=err_code,
                        request_id=req_id,
                        client_request_id=client_req_id,
                    )
                    lower_msg = (err_msg or "").lower()
                    if (
                        "policy" in lower_msg
                        or "rbac" in lower_msg
                        or err_code == "ErrorAccessDenied"
                    ):
                        fallback_403 = (
                            f"Exchange Online denied access to sender '{sender_address}'. "
                            "Check Exchange Application Access Policies or Exchange RBAC for "
                            "Applications scope for this app and sender mailbox."
                        )
                    else:
                        fallback_403 = (
                            f"Microsoft Graph sendMail returned HTTP 403 for sender "
                            f"'{sender_address}'. Verify Exchange Online mailbox access, "
                            "Application Access Policies, and Mail.Send admin consent."
                        )
                    return TransactionalEmailReceipt(
                        accepted=False,
                        provider="microsoft_graph_mail",
                        provider_message_ref=req_id,
                        status="failed",
                        error_code=err_code or "graph_mail_http_403",
                        error_detail=(
                            f"Microsoft Graph sendMail forbidden ({err_code or 403}): "
                            f"{err_msg or fallback_403}"
                        )[:480],
                    )

                if resp.status_code == 404 or (
                    err_code
                    and err_code
                    in {
                        "MailboxNotEnabledForRESTAPI",
                        "MailboxNotHostedInExchangeOnline",
                        "ResourceNotFound",
                        "ErrorInvalidUser",
                    }
                ):
                    logger.warning(
                        "graph_mail_mailbox_unavailable",
                        status_code=resp.status_code,
                        error_code=err_code,
                        request_id=req_id,
                    )
                    return TransactionalEmailReceipt(
                        accepted=False,
                        provider="microsoft_graph_mail",
                        provider_message_ref=req_id,
                        status="failed",
                        error_code=err_code or "graph_mailbox_unavailable",
                        error_detail=(
                            f"Sender '{sender_address}' does not have an active Exchange Online "
                            "mailbox for Graph sendMail. Assign an Exchange Online license and "
                            "wait for mailbox provisioning, or configure an approved transactional "
                            "email provider."
                        ),
                    )

                if resp.status_code == 429 or resp.status_code >= 500:
                    retry_after = _parse_retry_after(resp.headers.get("Retry-After"))
                    if attempt < max_attempts and (retry_after is None or retry_after <= 2):
                        time.sleep(retry_after or 0.25)
                        continue
                    return TransactionalEmailReceipt(
                        accepted=False,
                        provider="microsoft_graph_mail",
                        status="failed",
                        error_code=err_code or f"graph_mail_http_{resp.status_code}",
                        error_detail=(
                            err_msg
                            or "Microsoft Graph sendMail was throttled or temporarily unavailable."
                        )[:480],
                    )

                return TransactionalEmailReceipt(
                    accepted=False,
                    provider="microsoft_graph_mail",
                    status="failed",
                    error_code=err_code or f"graph_mail_http_{resp.status_code}",
                    error_detail=(err_msg or "Microsoft Graph sendMail rejected the email.")[:480],
                )
        finally:
            if client_owned:
                client.close()

        return TransactionalEmailReceipt(
            accepted=False,
            provider="microsoft_graph_mail",
            status="failed",
            error_code="graph_mail_unknown_failure",
            error_detail="Microsoft Graph sendMail did not complete.",
        )
