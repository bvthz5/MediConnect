"""Application configuration loaded via pydantic-settings.

Enforces strict cloud-only Azure SQL & security invariants:
- Microsoft Azure SQL Database (`DATABASE_PROVIDER=azure_sql`) is the ONLY supported database.
- `DATABASE_URL` is the single explicit database configuration (zero local SQL Server / SQLite
  / Docker fallbacks).
- No hardcoded secrets in source code; credential-bearing URLs are never included in repr/logs.
- Development auth bypass cannot be enabled outside local/development environments.
- Production and staging environments require Entra-only database auth and Entra JWT validation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal
from urllib.parse import quote_plus
from uuid import UUID

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict
from sqlalchemy.engine.url import make_url

from app.core.graph_safety import (
    TEST_STRIPPED_DOTENV_KEYS,
    is_test_execution_context,
)
from app.core.redirect_validation import validate_invitation_redirect_url

EnvironmentName = Literal["local", "development", "test", "staging", "production"]
DatabaseProviderName = Literal["azure_sql"]
DatabaseAuthMode = Literal["entra", "entra_managed_identity", "entra_default", "sql_password"]
ResolvedDatabaseAuthMode = Literal["entra_managed_identity", "entra_default", "sql_password"]
AuthMode = Literal["entra", "dev_mock"]
EmailProviderName = Literal[
    "none",
    "microsoft_graph",
    "smtp",
    "azure_communication_services",
]
GraphAuthMode = Literal["managed_identity", "certificate", "client_secret"]
TokenRevocationBackend = Literal["auto", "memory", "database", "redis"]

_SAFE_DB_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
_AZURE_SQL_HOST_SUFFIXES: tuple[str, ...] = (
    ".database.windows.net",
    ".database.usgovcloudapi.net",
    ".database.chinacloudapi.cn",
    ".database.cloudapi.de",
)
_DISALLOWED_LOCAL_HOSTS: frozenset[str] = frozenset(
    {
        "localhost",
        "127.0.0.1",
        "::1",
        "0.0.0.0",  # noqa: S104
        "mssql",
        "(local)",
        ".",
        "localdb",
    }
)


@dataclass(frozen=True, slots=True)
class AzureSqlTarget:
    """Validated Azure SQL connection target parsed from DATABASE_URL."""

    host: str
    port: int
    database: str
    driver: str
    username: str | None = None
    password: str | None = None
    connect_timeout: int | None = None
    column_encryption: bool = False

    @property
    def has_sql_credentials(self) -> bool:
        return bool(self.username or self.password)

    def redacted_summary(self) -> str:
        """Return a credential-free Azure SQL target description safe for logs."""
        return f"azure_sql://{self.host}:{self.port}/{self.database}"


def _unescape_odbc_value(raw: str) -> str:
    val = raw.strip()
    if len(val) >= 2 and val.startswith("{") and val.endswith("}"):
        val = val[1:-1].replace("}}", "}")
    return val


def _parse_odbc_pairs(odbc_str: str) -> dict[str, str]:
    pairs: dict[str, str] = {}
    i = 0
    n = len(odbc_str)
    while i < n:
        while i < n and odbc_str[i] in "; \t\r\n":
            i += 1
        if i >= n:
            break
        eq = odbc_str.find("=", i)
        if eq == -1:
            break
        key = odbc_str[i:eq].strip().lower()
        i = eq + 1
        if i < n and odbc_str[i] == "{":
            # Parse brace-quoted ODBC value where `}}` escapes a literal `}`
            j = i + 1
            while j < n:
                if odbc_str[j] == "}":
                    if j + 1 < n and odbc_str[j + 1] == "}":
                        j += 2
                        continue
                    j += 1
                    break
                j += 1
            raw_val = odbc_str[i:j]
            i = j
            if i < n and odbc_str[i] == ";":
                i += 1
        else:
            semi = odbc_str.find(";", i)
            if semi == -1:
                raw_val = odbc_str[i:]
                i = n
            else:
                raw_val = odbc_str[i:semi]
                i = semi + 1
        pairs[key] = _unescape_odbc_value(raw_val)
    return pairs


def _validate_azure_sql_host(host: str) -> str:
    cleaned = host.strip().lower()
    if not cleaned:
        raise ValueError("Azure SQL DATABASE_URL must include a server hostname.")
    if cleaned in _DISALLOWED_LOCAL_HOSTS or cleaned.startswith("(localdb)") or "\\" in cleaned:
        raise ValueError(
            "Local SQL Server, Docker SQL Server, and loopback database hosts are not supported. "
            "Configure DATABASE_URL for Microsoft Azure SQL (*.database.windows.net)."
        )
    if not any(cleaned.endswith(suffix) for suffix in _AZURE_SQL_HOST_SUFFIXES):
        raise ValueError(
            "DATABASE_URL host must be a Microsoft Azure SQL logical server "
            "(*.database.windows.net). Local or non-Azure database hosts are prohibited."
        )
    # Must have a non-empty server label before the Azure SQL suffix
    for suffix in _AZURE_SQL_HOST_SUFFIXES:
        if cleaned.endswith(suffix):
            prefix = cleaned[: -len(suffix)]
            if not prefix or "." in prefix:
                raise ValueError("DATABASE_URL Azure SQL server hostname is malformed.")
            break
    return cleaned


def _validate_tls_params(*, encrypt_raw: str | None, tsc_raw: str | None) -> None:
    if encrypt_raw is not None:
        enc = encrypt_raw.strip().lower()
        if enc in ("no", "false", "0", "optional"):
            raise ValueError(
                "Azure SQL requires encrypted TLS connections; Encrypt=no/optional is prohibited."
            )
    if tsc_raw is not None:
        tsc = tsc_raw.strip().lower()
        if tsc in ("yes", "true", "1"):
            raise ValueError(
                "Azure SQL requires verified TLS certificates; "
                "TrustServerCertificate=yes is prohibited."
            )


def parse_azure_sql_url(
    raw_url: str,
    *,
    default_driver: str = "ODBC Driver 18 for SQL Server",
    field_name: str = "DATABASE_URL",
) -> AzureSqlTarget:
    """Parse and strictly validate a Microsoft Azure SQL SQLAlchemy URL."""
    stripped = raw_url.strip()
    if not stripped:
        raise ValueError(
            f"{field_name} is required and must point to Microsoft Azure SQL "
            "(*.database.windows.net). Local SQL Server and SQLite fallbacks are not supported."
        )

    lowered = stripped.lower()
    if lowered.startswith("sqlite"):
        raise ValueError(
            f"{field_name} cannot use SQLite. Microsoft Azure SQL Database is the only "
            "supported database."
        )
    if not lowered.startswith("mssql+pyodbc://"):
        raise ValueError(
            f"{field_name} must use the 'mssql+pyodbc://' SQLAlchemy driver scheme for "
            "Microsoft Azure SQL."
        )

    try:
        parsed = make_url(stripped)
    except Exception as exc:
        raise ValueError(f"{field_name} is not a valid SQLAlchemy URL.") from exc

    query_lower = {
        k.lower(): (v[0] if isinstance(v, (list, tuple)) else str(v))
        for k, v in parsed.query.items()
    }

    if "odbc_connect" in query_lower:
        odbc_raw = query_lower["odbc_connect"]
        pairs = _parse_odbc_pairs(odbc_raw)
        server_val = pairs.get("server") or pairs.get("addr") or pairs.get("address") or ""
        if server_val.lower().startswith("tcp:"):
            server_val = server_val[4:]
        if "," in server_val:
            host_part, port_part = server_val.rsplit(",", 1)
            try:
                port = int(port_part.strip())
            except ValueError as exc:
                raise ValueError(f"{field_name} contains an invalid port number.") from exc
        else:
            host_part = server_val
            port = 1433
        host = _validate_azure_sql_host(host_part)
        database = (pairs.get("database") or pairs.get("initial catalog") or "").strip()
        driver = (pairs.get("driver") or default_driver).strip()
        username = pairs.get("uid") or pairs.get("user id") or None
        password = pairs.get("pwd") or pairs.get("password") or None
        _validate_tls_params(
            encrypt_raw=pairs.get("encrypt"),
            tsc_raw=pairs.get("trustservercertificate"),
        )
        timeout_raw = pairs.get("connection timeout") or pairs.get("connect timeout")
        connect_timeout: int | None = None
        if timeout_raw is not None:
            try:
                connect_timeout = int(timeout_raw)
            except ValueError as exc:
                raise ValueError(f"{field_name} contains an invalid Connection Timeout.") from exc
        col_enc = (pairs.get("columnencryption") or "").strip().lower() == "enabled"
    else:
        host = _validate_azure_sql_host(parsed.host or "")
        port = int(parsed.port) if parsed.port is not None else 1433
        database = (parsed.database or "").strip()
        driver = (query_lower.get("driver") or default_driver).strip()
        username = parsed.username or None
        password = parsed.password or None
        _validate_tls_params(
            encrypt_raw=query_lower.get("encrypt"),
            tsc_raw=query_lower.get("trustservercertificate"),
        )
        timeout_raw = (
            query_lower.get("connection timeout")
            or query_lower.get("connect timeout")
            or query_lower.get("timeout")
        )
        connect_timeout = None
        if timeout_raw is not None:
            try:
                connect_timeout = int(timeout_raw)
            except ValueError as exc:
                raise ValueError(f"{field_name} contains an invalid Connection Timeout.") from exc
        col_enc = (query_lower.get("columnencryption") or "").strip().lower() == "enabled"

    if port < 1 or port > 65535:
        raise ValueError(f"{field_name} port must be between 1 and 65535.")

    if not database or not _SAFE_DB_IDENTIFIER_RE.match(database):
        raise ValueError(
            f"{field_name} must specify a valid Azure SQL database name "
            "(alphanumeric/underscore, starting with a letter or underscore)."
        )

    if not driver:
        raise ValueError(f"{field_name} must specify a valid SQL Server ODBC driver.")

    return AzureSqlTarget(
        host=host,
        port=port,
        database=database,
        driver=driver,
        username=username,
        password=password,
        connect_timeout=connect_timeout,
        column_encryption=col_enc,
    )


class _TestSafeDotEnvSettingsSource(PydanticBaseSettingsSource):
    """Filters live Graph/email credentials out of `.env` files during test execution."""

    def __init__(
        self,
        settings_cls: type[BaseSettings],
        wrapped: PydanticBaseSettingsSource,
    ) -> None:
        super().__init__(settings_cls)
        self._wrapped = wrapped

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:
        if is_test_execution_context() and field_name.lower() in TEST_STRIPPED_DOTENV_KEYS:
            return None, field_name, False
        return self._wrapped.get_field_value(field, field_name)

    def __call__(self) -> dict[str, Any]:
        values = self._wrapped()
        if not is_test_execution_context():
            return values
        return {
            key: val
            for key, val in values.items()
            if key.lower() not in TEST_STRIPPED_DOTENV_KEYS
        }


class Settings(BaseSettings):
    """Strongly typed runtime configuration for the MediConnect FastAPI backend."""

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Never allow `.env` files to inject live Graph/email credentials in test execution."""
        return (
            init_settings,
            env_settings,
            _TestSafeDotEnvSettingsSource(settings_cls, dotenv_settings),
            file_secret_settings,
        )

    # Application metadata
    app_name: str = "MediConnect API"
    app_version: str = "0.1.0"
    environment: EnvironmentName = "local"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["console", "json"] = "console"

    # API & CORS
    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://localhost:5174",
            "http://localhost:5175",
            "http://127.0.0.1:5173",
            "http://127.0.0.1:5174",
            "http://127.0.0.1:5175",
        ]
    )

    # Cloud-Only Database — Microsoft Azure SQL Database (ODBC Driver 18 + pyodbc)
    database_provider: DatabaseProviderName = "azure_sql"
    database_url: str = Field(default="", repr=False)
    database_migration_url: str | None = Field(default=None, repr=False)
    db_auth_mode: DatabaseAuthMode = "entra"
    db_driver: str = "ODBC Driver 18 for SQL Server"
    db_encrypt: bool = True
    db_trust_server_certificate: bool = False
    db_always_encrypted: bool = False
    db_rls_enabled: bool = False
    db_pool_size: int = Field(default=10, ge=1, le=200)
    db_max_overflow: int = Field(default=20, ge=0, le=200)
    db_pool_timeout: int = Field(default=30, ge=1, le=300)
    db_pool_recycle: int = Field(default=1800, ge=60, le=86400)
    db_pool_pre_ping: bool = True
    db_connect_timeout: int = Field(default=30, ge=5, le=120)
    db_query_timeout: int = Field(default=30, ge=5, le=300)

    # Startup initialization guards (automatic local DB creation is permanently disabled)
    db_auto_create: bool = Field(
        default=False,
        validation_alias=AliasChoices("DB_AUTO_CREATE", "DATABASE_AUTO_CREATE"),
    )
    db_auto_migrate: bool = Field(
        default=False,
        validation_alias=AliasChoices("DB_AUTO_MIGRATE", "DATABASE_AUTO_MIGRATE"),
    )
    db_auto_seed: bool = Field(
        default=False,
        validation_alias=AliasChoices("DB_AUTO_SEED", "DATABASE_AUTO_SEED"),
    )
    db_reset_allowed: bool = Field(
        default=False,
        validation_alias=AliasChoices("DB_RESET_ALLOWED"),
    )
    db_init_max_retries: int = Field(default=3, ge=1, le=10)
    db_init_retry_delay_seconds: float = Field(default=1.0, ge=0.0, le=30.0)

    # Optional initial SuperAdmin bootstrap (strictly local/development only, disabled by default)
    mediconnect_bootstrap_admin_enabled: bool = False
    mediconnect_bootstrap_admin_oid: str = Field(default="", repr=False)
    mediconnect_bootstrap_admin_email: str = Field(default="", repr=False)
    mediconnect_bootstrap_admin_name: str = Field(default="", repr=False)

    # Authentication — Microsoft Entra ID (workforce) & Entra External ID (patients)
    auth_mode: AuthMode = "entra"
    dev_auth_allow_insecure_local: bool = False

    entra_staff_tenant_id: str = ""
    entra_staff_client_id: str = ""
    entra_staff_audience: str = "api://mediconnect-api"
    entra_staff_issuer: str = ""
    entra_staff_authority: str = ""
    entra_staff_metadata_url: str = ""
    entra_staff_jwks_uri: str = ""

    entra_patient_tenant_id: str = ""
    entra_patient_client_id: str = ""
    entra_patient_subdomain: str = ""
    entra_patient_audience: str = "api://mediconnect-api"
    entra_patient_issuer: str = ""
    entra_patient_authority: str = ""
    entra_patient_metadata_url: str = ""
    entra_patient_jwks_uri: str = ""
    jwks_cache_ttl_seconds: int = 3600

    # Azure Services (Managed Identity in cloud; Azurite locally)
    azure_client_id: str = Field(
        default="",
        validation_alias=AliasChoices("AZURE_CLIENT_ID", "MANAGED_IDENTITY_CLIENT_ID"),
    )
    azure_storage_account_url: str = ""
    azure_queue_account_url: str = ""
    azure_documents_container: str = "medical-documents"
    azure_prescriptions_container: str = "prescriptions"
    azure_communication_endpoint: str = ""
    azure_key_vault_url: str = ""
    azure_app_config_endpoint: str = ""
    applicationinsights_connection_string: str = ""

    # Operational defaults
    default_hospital_timezone: str = "Asia/Kolkata"

    # API Anti-Abuse & Perimeter Security Controls
    rate_limit_enabled: bool = True
    rate_limit_requests_per_minute: int = Field(default=300, ge=1, le=10000)
    rate_limit_sensitive_requests_per_minute: int = Field(default=60, ge=1, le=5000)
    max_request_body_bytes: int = Field(default=2_097_152, ge=1024, le=52_428_800)
    token_revocation_backend: TokenRevocationBackend = "auto"  # noqa: S105
    token_revocation_fail_closed: bool = True
    redis_url: str | None = Field(default=None, repr=False)

    # Email Delivery & Microsoft Graph B2B Invitations
    email_provider: EmailProviderName = "none"
    email_from_name: str = "MediConnect"
    email_from_address: str = ""
    graph_tenant_id: str = ""
    graph_client_id: str = ""
    graph_auth_mode: GraphAuthMode = "managed_identity"
    graph_certificate_path: str = ""
    graph_certificate_password: str | None = Field(default=None, repr=False)
    graph_client_secret: str | None = Field(default=None, repr=False)
    graph_base_url: str = "https://graph.microsoft.com/v1.0"
    mediconnect_invitation_redirect_url: str = "https://myapplications.microsoft.com"
    invitation_expiry_days: int = Field(default=7, ge=1, le=90)
    invitation_resend_cooldown_seconds: int = Field(default=60, ge=0, le=3600)
    invitation_max_send_count: int = Field(default=10, ge=1, le=50)
    graph_invitation_circuit_breaker_enabled: bool = True
    graph_invitation_block_cooldown_seconds: int = Field(default=3600, ge=60, le=86400)
    graph_invitation_half_open_lease_seconds: int = Field(default=120, ge=15, le=1800)
    graph_invitation_max_transient_attempts: int = Field(default=2, ge=1, le=5)
    graph_invitation_max_inline_retry_after_seconds: int = Field(default=2, ge=0, le=10)
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: str | None = Field(default=None, repr=False)
    smtp_use_tls: bool = True
    email_template_base_url: str = ""
    email_support_address: str = ""
    acs_email_endpoint: str = ""
    acs_email_connection_string: str | None = Field(default=None, repr=False)

    # Application Portal URLs & Google OAuth (HospitalAdmin & Doctor Authentication)
    app_base_url: str = "http://localhost:5175"
    admin_portal_base_url: str = ""
    google_client_id: str = ""
    google_client_secret: str | None = Field(default=None, repr=False)
    google_redirect_uri: str = ""
    google_doctor_redirect_uri: str = ""
    google_patient_redirect_uri: str = ""

    # Patient Portal Configuration
    patient_portal_port: int = Field(default=5173, ge=1, le=65535)
    patient_portal_base_url: str = "http://localhost:5173"
    patient_registration_enabled: bool = True
    patient_email_verification_required: bool = True
    patient_email_verification_token_ttl_minutes: int = Field(default=30, ge=5, le=1440)
    patient_email_resend_cooldown_seconds: int = Field(default=60, ge=0, le=3600)
    patient_onboarding_required: bool = True

    # Local Doctor Password Authentication, Invitations, MFA & Password Lifecycle
    local_password_auth_enabled: bool = True
    doctor_invitation_enabled: bool = True
    doctor_mfa_required: bool = False
    doctor_mfa_totp_enabled: bool = True
    mfa_encryption_key: str = Field(default="", repr=False)
    doctor_activation_token_ttl_minutes: int = Field(default=1440, ge=5, le=43200)
    password_reset_token_ttl_minutes: int = Field(default=30, ge=5, le=1440)
    password_hash_algorithm: Literal["argon2id"] = "argon2id"  # noqa: S105
    password_min_length: int = Field(default=12, ge=8, le=128)
    auth_login_max_attempts: int = Field(default=5, ge=3, le=20)
    auth_login_lockout_minutes: int = Field(default=15, ge=1, le=1440)
    auth_require_email_verification: bool = True
    local_jwt_signing_key: str = Field(default="", repr=False)
    local_jwt_access_ttl_minutes: int = Field(default=480, ge=5, le=1440)
    doctor_portal_base_url: str = "https://doctor.mediconnect.example"

    @model_validator(mode="after")
    def validate_security_invariants(self) -> Settings:
        """Prevent unsafe settings or non-Azure SQL fallbacks from ever activating."""
        is_local = self.environment in ("local", "development")

        if (
            "local_password_auth_enabled" not in self.model_fields_set
            and self.environment in ("staging", "production")
        ):
            self.local_password_auth_enabled = False

        if self.auth_mode == "dev_mock" and (
            not is_local or not self.dev_auth_allow_insecure_local
        ):
            raise ValueError(
                "AUTH_MODE=dev_mock is strictly prohibited unless ENVIRONMENT is "
                "'local'/'development' AND DEV_AUTH_ALLOW_INSECURE_LOCAL=true."
            )

        if self.azure_client_id:
            try:
                UUID(self.azure_client_id)
            except ValueError as exc:
                raise ValueError("AZURE_CLIENT_ID must be a valid UUID.") from exc

        if self.db_auto_create:
            raise ValueError(
                "DB_AUTO_CREATE is not supported in cloud-only Azure SQL architecture. "
                "Provision Azure SQL Database via Azure CLI or Bicep."
            )
        if self.db_reset_allowed and self.environment in ("staging", "production"):
            raise ValueError(
                "DB_RESET_ALLOWED=true is strictly prohibited in staging and production."
            )

        if not self.db_encrypt:
            raise ValueError("DB_ENCRYPT must be true for Microsoft Azure SQL Database.")

        if self.db_trust_server_certificate:
            raise ValueError(
                "DB_TRUST_SERVER_CERTIFICATE must be false for Microsoft Azure SQL Database."
            )

        if self.database_url.strip():
            runtime_target = parse_azure_sql_url(
                self.database_url,
                default_driver=self.db_driver,
                field_name="DATABASE_URL",
            )
            if self.db_auth_mode == "sql_password":
                if not runtime_target.username or not runtime_target.password:
                    raise ValueError(
                        "DATABASE_URL must include SQL credentials when DB_AUTH_MODE=sql_password."
                    )
            elif runtime_target.has_sql_credentials:
                raise ValueError(
                    "DATABASE_URL must not contain SQL username/password when using Entra "
                    "authentication (DB_AUTH_MODE=entra/entra_default/entra_managed_identity)."
                )

        if self.database_migration_url and self.database_migration_url.strip():
            mig_target = parse_azure_sql_url(
                self.database_migration_url,
                default_driver=self.db_driver,
                field_name="DATABASE_MIGRATION_URL",
            )
            if self.environment in ("staging", "production") and mig_target.has_sql_credentials:
                raise ValueError(
                    "DATABASE_MIGRATION_URL cannot use SQL credentials in staging/production; "
                    "use Entra authentication."
                )
            if self.database_url.strip():
                runtime_target_check = parse_azure_sql_url(
                    self.database_url,
                    default_driver=self.db_driver,
                    field_name="DATABASE_URL",
                )
                if (
                    mig_target.host != runtime_target_check.host
                    or mig_target.database.casefold() != runtime_target_check.database.casefold()
                ):
                    raise ValueError(
                        "DATABASE_MIGRATION_URL and DATABASE_URL must target the same "
                        "Azure SQL logical server and database."
                    )

        if self.environment in ("staging", "production"):
            if not self.database_url.strip():
                raise ValueError(
                    "DATABASE_URL must be configured for Microsoft Azure SQL in "
                    "staging/production environments."
                )
            if self.db_auto_migrate:
                raise ValueError(
                    "DB_AUTO_MIGRATE on application startup is prohibited in staging/production; "
                    "run Alembic in a controlled deployment stage."
                )
            if self.db_auth_mode == "sql_password":
                raise ValueError(
                    "SQL password authentication is prohibited in staging/production; "
                    "use Entra-only authentication (entra_managed_identity)."
                )
            if self.debug:
                raise ValueError("DEBUG must be false in staging/production.")
            if not self.resolved_staff_issuer or not self.entra_staff_audience:
                raise ValueError(
                    "Entra ID staff issuer and audience must be configured in staging/production."
                )
            if not self.resolved_patient_issuer or not self.entra_patient_audience:
                raise ValueError(
                    "Entra External ID patient issuer and audience must be configured "
                    "in staging/production."
                )
            if self.token_revocation_backend == "memory":  # noqa: S105
                raise ValueError(
                    "TOKEN_REVOCATION_BACKEND=memory is prohibited in staging/production; "
                    "use 'database' or 'redis'."
                )
            if not self.token_revocation_fail_closed:
                raise ValueError(
                    "TOKEN_REVOCATION_FAIL_CLOSED must be true in staging/production."
                )
            if self.local_password_auth_enabled and len(self.local_jwt_signing_key.strip()) < 32:
                raise ValueError(
                    "LOCAL_JWT_SIGNING_KEY (min 32 characters) must be configured in "
                    "staging/production when LOCAL_PASSWORD_AUTH_ENABLED=true."
                )
            if not self.doctor_portal_base_url.strip().lower().startswith("https://"):
                raise ValueError(
                    "DOCTOR_PORTAL_BASE_URL must use https:// in staging/production."
                )

        if self.token_revocation_backend == "redis" and not (self.redis_url or "").strip():  # noqa: S105
            raise ValueError(
                "REDIS_URL must be configured when TOKEN_REVOCATION_BACKEND=redis."
            )

        if (
            self.resolved_staff_issuer
            and self.resolved_patient_issuer
            and self.resolved_staff_issuer.rstrip("/") == self.resolved_patient_issuer.rstrip("/")
        ):
            raise ValueError(
                "Staff Entra ID issuer and Patient Entra External ID issuer must be distinct."
            )

        if self.mediconnect_bootstrap_admin_enabled:
            if not self.is_local:
                raise ValueError(
                    "MEDICONNECT_BOOTSTRAP_ADMIN_ENABLED is strictly prohibited outside "
                    "local/development environments."
                )
            if self.auth_mode != "entra":
                raise ValueError("MEDICONNECT_BOOTSTRAP_ADMIN_ENABLED requires AUTH_MODE=entra.")
            if not self.entra_staff_tenant_id or not self.resolved_staff_issuer:
                raise ValueError(
                    "ENTRA_STAFF_TENANT_ID and Entra staff issuer must be configured when "
                    "MEDICONNECT_BOOTSTRAP_ADMIN_ENABLED=true."
                )
            try:
                UUID(self.entra_staff_tenant_id.strip())
            except ValueError as exc:
                raise ValueError(
                    "ENTRA_STAFF_TENANT_ID must be a valid UUID when "
                    "MEDICONNECT_BOOTSTRAP_ADMIN_ENABLED=true."
                ) from exc

            oid_val = self.mediconnect_bootstrap_admin_oid.strip()
            email_val = self.mediconnect_bootstrap_admin_email.strip().lower()
            name_val = self.mediconnect_bootstrap_admin_name.strip()
            if not oid_val or not email_val or not name_val:
                raise ValueError(
                    "MEDICONNECT_BOOTSTRAP_ADMIN_OID, MEDICONNECT_BOOTSTRAP_ADMIN_EMAIL, and "
                    "MEDICONNECT_BOOTSTRAP_ADMIN_NAME are all required when "
                    "MEDICONNECT_BOOTSTRAP_ADMIN_ENABLED=true."
                )
            try:
                UUID(oid_val)
            except ValueError as exc:
                raise ValueError(
                    "MEDICONNECT_BOOTSTRAP_ADMIN_OID must be a valid Entra Object ID UUID."
                ) from exc
            if "@" not in email_val or "." not in email_val.split("@", 1)[-1]:
                raise ValueError("MEDICONNECT_BOOTSTRAP_ADMIN_EMAIL must be a valid email address.")

        if self.graph_tenant_id.strip():
            try:
                UUID(self.graph_tenant_id.strip())
            except ValueError as exc:
                raise ValueError("GRAPH_TENANT_ID must be a valid UUID.") from exc

        if self.graph_client_id.strip():
            try:
                UUID(self.graph_client_id.strip())
            except ValueError as exc:
                raise ValueError("GRAPH_CLIENT_ID must be a valid UUID.") from exc

        if (
            self.environment in ("staging", "production")
            or self.email_provider == "microsoft_graph"
        ):
            redirect_error = validate_invitation_redirect_url(
                self.mediconnect_invitation_redirect_url,
                environment=self.environment,
                cors_origins=self.cors_origins,
                require_configured_domain=(
                    self.environment in ("staging", "production")
                    and self.email_provider == "microsoft_graph"
                ),
            )
            if redirect_error is not None:
                raise ValueError(redirect_error)

        return self

    def validate_database_configuration(
        self, *, use_migration_credentials: bool = False
    ) -> AzureSqlTarget:
        """Validate and return the parsed Azure SQL target, failing fast if missing/invalid."""
        if (
            use_migration_credentials
            and self.database_migration_url
            and self.database_migration_url.strip()
        ):
            return parse_azure_sql_url(
                self.database_migration_url,
                default_driver=self.db_driver,
                field_name="DATABASE_MIGRATION_URL",
            )
        return parse_azure_sql_url(
            self.database_url,
            default_driver=self.db_driver,
            field_name="DATABASE_URL",
        )

    def resolved_db_auth_mode(
        self, *, use_migration_credentials: bool = False
    ) -> ResolvedDatabaseAuthMode:
        """Resolve the effective Azure SQL authentication mode for runtime or migration."""
        if (
            use_migration_credentials
            and self.database_migration_url
            and self.database_migration_url.strip()
        ):
            target = self.validate_database_configuration(use_migration_credentials=True)
            if target.has_sql_credentials:
                return "sql_password"
            if self.environment in ("staging", "production"):
                return "entra_managed_identity"
            return "entra_default"

        if self.db_auth_mode == "sql_password":
            return "sql_password"
        if self.db_auth_mode == "entra_managed_identity":
            return "entra_managed_identity"
        if self.db_auth_mode == "entra_default":
            return "entra_default"
        # `entra`: Managed Identity in staging/prod; Entra Default locally.
        if self.environment in ("staging", "production"):
            return "entra_managed_identity"
        return "entra_default"

    def uses_entra_auth(self, *, use_migration_credentials: bool = False) -> bool:
        return self.resolved_db_auth_mode(
            use_migration_credentials=use_migration_credentials
        ) in ("entra_managed_identity", "entra_default")

    @property
    def db_host(self) -> str:
        """Non-secret Azure SQL logical server hostname parsed from DATABASE_URL."""
        if not self.database_url.strip():
            return ""
        return parse_azure_sql_url(self.database_url, default_driver=self.db_driver).host

    @property
    def db_port(self) -> int:
        """Azure SQL TCP port parsed from DATABASE_URL."""
        if not self.database_url.strip():
            return 1433
        return parse_azure_sql_url(self.database_url, default_driver=self.db_driver).port

    @property
    def db_name(self) -> str:
        """Non-secret Azure SQL database name parsed from DATABASE_URL."""
        if not self.database_url.strip():
            return ""
        return parse_azure_sql_url(self.database_url, default_driver=self.db_driver).database

    def redact_database_url(self, *, use_migration_credentials: bool = False) -> str:
        """Return a safe, secret-free Azure SQL target string for diagnostics/logging."""
        target = self.validate_database_configuration(
            use_migration_credentials=use_migration_credentials
        )
        return target.redacted_summary()

    @property
    def resolved_graph_tenant_id(self) -> str:
        return self.graph_tenant_id.strip() or self.entra_staff_tenant_id.strip()

    @property
    def is_graph_invitation_configured(self) -> bool:
        if self.email_provider != "microsoft_graph":
            return False
        if not self.resolved_graph_tenant_id:
            return False
        if self.graph_auth_mode == "managed_identity":
            return True
        if self.graph_auth_mode == "certificate":
            return bool(self.graph_client_id.strip() and self.graph_certificate_path.strip())
        return bool(self.graph_client_id.strip() and self.graph_client_secret)

    @property
    def is_acs_email_configured(self) -> bool:
        return bool(
            (self.acs_email_endpoint.strip() or self.azure_communication_endpoint.strip())
            and self.email_from_address.strip()
        )

    @property
    def is_graph_mail_configured(self) -> bool:
        return bool(self.is_graph_invitation_configured and self.email_from_address.strip())

    @property
    def is_branded_email_provider_configured(self) -> bool:
        """True when a provider-independent SMTP/API transactional email provider is configured."""
        from app.modules.notifications.email_provider import create_email_provider

        return create_email_provider(self).verify_provider().configured

    @property
    def resolved_admin_portal_base_url(self) -> str:
        """Return the base URL for the Admin Portal (activation & reset links)."""
        return (
            self.admin_portal_base_url.strip()
            or self.email_template_base_url.strip()
            or self.app_base_url.strip()
            or "http://localhost:5175"
        ).rstrip("/")

    @property
    def is_google_oauth_configured(self) -> bool:
        """True when Google OAuth 2.0 credentials and redirect URI are configured."""
        return bool(
            self.google_client_id.strip()
            and (self.google_client_secret or "").strip()
            and self.google_redirect_uri.strip()
        )

    @property
    def resolved_google_doctor_redirect_uri(self) -> str:
        """Return the configured Doctor Portal Google OAuth callback URL."""
        configured = self.google_doctor_redirect_uri.strip()
        if configured:
            return configured
        base = self.doctor_portal_base_url.strip().rstrip("/")
        return f"{base}/auth/google/callback" if base else ""

    @property
    def is_doctor_google_oauth_configured(self) -> bool:
        """Return True when Google OAuth 2.0 is configured for the Doctor Portal."""
        return bool(
            self.google_client_id.strip()
            and (self.google_client_secret or "").strip()
            and self.resolved_google_doctor_redirect_uri
        )

    @property
    def resolved_google_patient_redirect_uri(self) -> str:
        """Return the configured Patient Portal Google OAuth callback URL."""
        configured = self.google_patient_redirect_uri.strip()
        if configured:
            return configured
        base = self.patient_portal_base_url.strip().rstrip("/")
        return f"{base}/auth/google/callback" if base else ""

    @property
    def is_patient_google_oauth_configured(self) -> bool:
        """Return True when Google OAuth 2.0 is configured for the Patient Portal."""
        return bool(
            self.google_client_id.strip()
            and (self.google_client_secret or "").strip()
            and self.resolved_google_patient_redirect_uri
        )

    @property
    def is_local(self) -> bool:
        return self.environment in ("local", "development")

    @property
    def resolved_staff_authority(self) -> str:
        if self.entra_staff_authority:
            return self.entra_staff_authority.rstrip("/")
        if self.entra_staff_tenant_id:
            return f"https://login.microsoftonline.com/{self.entra_staff_tenant_id}"
        return ""

    @property
    def resolved_staff_issuer(self) -> str:
        if self.entra_staff_issuer:
            return self.entra_staff_issuer.rstrip("/")
        if self.entra_staff_tenant_id:
            return f"https://login.microsoftonline.com/{self.entra_staff_tenant_id}/v2.0"
        return ""

    @property
    def resolved_staff_metadata_url(self) -> str:
        if self.entra_staff_metadata_url:
            return self.entra_staff_metadata_url
        if self.resolved_staff_issuer:
            return f"{self.resolved_staff_issuer}/.well-known/openid-configuration"
        return ""

    @property
    def resolved_patient_authority(self) -> str:
        if self.entra_patient_authority:
            return self.entra_patient_authority.rstrip("/")
        if self.entra_patient_subdomain and self.entra_patient_tenant_id:
            return (
                f"https://{self.entra_patient_subdomain}.ciamlogin.com/"
                f"{self.entra_patient_tenant_id}"
            )
        return ""

    @property
    def resolved_patient_issuer(self) -> str:
        if self.entra_patient_issuer:
            return self.entra_patient_issuer.rstrip("/")
        if self.entra_patient_tenant_id:
            return (
                f"https://{self.entra_patient_tenant_id}.ciamlogin.com/"
                f"{self.entra_patient_tenant_id}/v2.0"
            )
        return ""

    @property
    def resolved_patient_metadata_url(self) -> str:
        if self.entra_patient_metadata_url:
            return self.entra_patient_metadata_url
        if self.resolved_patient_issuer:
            return f"{self.resolved_patient_issuer}/.well-known/openid-configuration"
        return ""

    def build_odbc_connection_string(self, *, use_migration_credentials: bool = False) -> str:
        """Build an ODBC Driver 18 connection string strictly for Microsoft Azure SQL."""
        target = self.validate_database_configuration(
            use_migration_credentials=use_migration_credentials
        )
        effective_auth = self.resolved_db_auth_mode(
            use_migration_credentials=use_migration_credentials
        )
        timeout = target.connect_timeout or self.db_connect_timeout
        parts = [
            f"DRIVER={{{target.driver}}}",
            f"SERVER=tcp:{target.host},{target.port}",
            f"DATABASE={target.database}",
            "Encrypt=yes",
            "TrustServerCertificate=no",
            f"Connection Timeout={timeout}",
        ]
        if self.db_always_encrypted or target.column_encryption:
            parts.append("ColumnEncryption=Enabled")

        if effective_auth == "sql_password":
            if not target.username or not target.password:
                raise ValueError(
                    "Azure SQL credentials are required in DATABASE_URL when "
                    "DB_AUTH_MODE=sql_password."
                )
            escaped_user = target.username.replace("}", "}}")
            escaped_pwd = target.password.replace("}", "}}")
            parts.append(f"UID={{{escaped_user}}}")
            parts.append(f"PWD={{{escaped_pwd}}}")

        return ";".join(parts) + ";"

    def build_sqlalchemy_url(self, *, use_migration_credentials: bool = False) -> str:
        """Return the SQLAlchemy 2.x mssql+pyodbc URL for Microsoft Azure SQL."""
        odbc_str = self.build_odbc_connection_string(
            use_migration_credentials=use_migration_credentials
        )
        return f"mssql+pyodbc:///?odbc_connect={quote_plus(odbc_str)}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings instance."""
    return Settings()
