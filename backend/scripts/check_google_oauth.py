"""Safe non-secret Google OAuth 2.0 configuration diagnostic for HospitalAdmin login.

Usage:
    uv run python -m scripts.check_google_oauth
"""

from __future__ import annotations

import sys

from app.core.config import get_settings


def main() -> int:
    settings = get_settings()
    redirect_uri = settings.google_redirect_uri.strip()
    admin_base = settings.resolved_admin_portal_base_url.rstrip("/")
    print(f"Google OAuth enabled: {'YES' if settings.is_google_oauth_configured else 'NO'}")
    client_id_ok = bool(settings.google_client_id.strip())
    print(f"Google client ID configured: {'YES' if client_id_ok else 'NO'}")
    print(
        "Google client secret configured: "
        f"{'YES' if bool((settings.google_client_secret or '').strip()) else 'NO'}"
    )
    print(f"Configured Redirect URI (must match Google Cloud Console): {redirect_uri}")
    print(f"Frontend callback route: {admin_base}/auth/google/callback")
    print("Backend token exchange endpoint: /api/v1/auth/hospital-admin/google/callback")
    print("OAuth state protection: enabled (HMAC-SHA256 signed JWT + single-use JTI revocation)")
    return 0 if settings.is_google_oauth_configured else 1


if __name__ == "__main__":
    sys.exit(main())
