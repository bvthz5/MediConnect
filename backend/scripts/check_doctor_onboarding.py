"""Non-secret diagnostic check for Doctor multi-auth onboarding readiness.

Usage:
    uv run python -m scripts.check_doctor_onboarding --json
"""

from __future__ import annotations

import argparse
import json
import sys

from app.core.config import get_settings
from app.database.bootstrap import verify_database_initialization


def main() -> int:
    parser = argparse.ArgumentParser(description="Check Doctor onboarding configuration.")
    parser.add_argument("--json", action="store_true", help="Output JSON.")
    args = parser.parse_args()

    settings = get_settings()
    db_status = verify_database_initialization(settings)
    report = {
        "local_password_auth": "CONFIGURED" if settings.local_password_auth_enabled else "DISABLED",
        "google_oauth": (
            "CONFIGURED" if settings.is_doctor_google_oauth_configured else "MISSING"
        ),
        "google_doctor_redirect_uri": settings.resolved_google_doctor_redirect_uri,
        "microsoft_entra": (
            "CONFIGURED" if settings.entra_staff_tenant_id.strip() else "MISSING"
        ),
        "doctor_portal_base_url": settings.doctor_portal_base_url,
        "email_provider": settings.email_provider,
        "doctor_mfa_required": settings.doctor_mfa_required,
        "doctor_mfa_totp_enabled": settings.doctor_mfa_totp_enabled,
        "migration_status": (
            "CURRENT"
            if db_status.current_revision == db_status.head_revision
            and db_status.head_revision is not None
            else "PENDING"
        ),
        "current_revision": db_status.current_revision,
        "head_revision": db_status.head_revision,
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for k, v in report.items():
            print(f"{k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
