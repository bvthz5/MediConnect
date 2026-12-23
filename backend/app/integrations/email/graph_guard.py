"""Zero-network Entra provider stubs and re-exported Graph test-isolation guard primitives."""

from __future__ import annotations

from app.core.graph_safety import (
    TEST_STRIPPED_DOTENV_KEYS,
    LiveGraphBlockedInTestError,
    enforce_graph_provider_guard,
    enforce_graph_token_acquisition_guard,
    is_mocked_http_client,
    is_test_execution_context,
)
from app.integrations.email.contracts import (
    EntraB2BInvitationProvider,
    EntraDirectoryDeletionResult,
    EntraDirectoryUserProvider,
    EntraDirectoryUserResult,
    GraphInvitationRequest,
    GraphInvitationResult,
)


def _is_valid_oid_format(entra_oid: str | None) -> bool:
    cleaned = (entra_oid or "").strip()
    if not cleaned or cleaned.startswith("pending-invite:"):
        return False
    return "/" not in cleaned and "\\" not in cleaned and " " not in cleaned


class DisabledEntraInvitationProvider(EntraB2BInvitationProvider):
    """Zero-network provider used when Microsoft Graph invitations are not configured."""

    def send_invitation(self, request: GraphInvitationRequest) -> GraphInvitationResult:
        _ = request
        return GraphInvitationResult(
            outcome="not_configured",
            email_delivery_status="not_configured",
            error_code="graph_not_configured",
            error_detail=(
                "Microsoft Graph B2B invitation delivery is not configured in this environment."
            ),
        )


class DisabledEntraDirectoryProvider(EntraDirectoryUserProvider):
    """Zero-network directory provider used when Microsoft Graph is not configured."""

    def get_user_status(self, entra_oid: str) -> EntraDirectoryUserResult:
        oid = (entra_oid or "").strip()
        if not _is_valid_oid_format(oid):
            return EntraDirectoryUserResult(
                status="not_linked",
                error_code="not_linked",
                error_detail="No immutable Microsoft Entra Object ID is linked.",
            )
        return EntraDirectoryUserResult(
            status="not_configured",
            entra_oid=oid,
            error_code="graph_not_configured",
            error_detail="Microsoft Graph is not configured in this environment.",
        )

    def delete_user(self, entra_oid: str) -> EntraDirectoryDeletionResult:
        oid = (entra_oid or "").strip()
        if not _is_valid_oid_format(oid):
            return EntraDirectoryDeletionResult(
                outcome="not_linked",
                error_code="not_linked",
                error_detail="No immutable Microsoft Entra Object ID is linked.",
            )
        return EntraDirectoryDeletionResult(
            outcome="not_configured",
            entra_oid=oid,
            error_code="graph_not_configured",
            error_detail="Microsoft Graph is not configured in this environment.",
        )

    def restore_deleted_user(self, entra_oid: str) -> EntraDirectoryDeletionResult:
        oid = (entra_oid or "").strip()
        if not _is_valid_oid_format(oid):
            return EntraDirectoryDeletionResult(
                outcome="not_linked",
                error_code="not_linked",
                error_detail="No immutable Microsoft Entra Object ID is linked.",
            )
        return EntraDirectoryDeletionResult(
            outcome="not_configured",
            entra_oid=oid,
            error_code="graph_not_configured",
            error_detail="Microsoft Graph is not configured in this environment.",
        )


__all__ = [
    "TEST_STRIPPED_DOTENV_KEYS",
    "DisabledEntraDirectoryProvider",
    "DisabledEntraInvitationProvider",
    "LiveGraphBlockedInTestError",
    "enforce_graph_provider_guard",
    "enforce_graph_token_acquisition_guard",
    "is_mocked_http_client",
    "is_test_execution_context",
]
