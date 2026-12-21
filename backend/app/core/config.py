"""Application configuration loaded via pydantic-settings.

Enforces strict safety invariants:
- No hardcoded secrets in source code.
- Development auth bypass cannot be enabled outside local/development environments.
- Production and staging environments require Entra-only database auth and Entra JWT validation.
"""

import re
from functools import lru_cache
from typing import Literal
from urllib.parse import quote_plus
from uuid import UUID

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.redirect_validation import validate_invitation_redirect_url

EnvironmentName = Literal["local", "development", "test", "staging", "production"]
DatabaseAuthMode = Literal["entra_managed_identity", "entra_default", "sql_password"]
DatabaseBootstrapAuthMode = Literal["windows_integrated", "sql_password"]
AuthMode = Literal["entra", "dev_mock"]
EmailProviderName = Literal["none", "microsoft_graph", "azure_communication_services"]
EmailHtmlTransport = Literal["auto", "acs", "graph_mail"]
GraphAuthMode = Literal["managed_identity", "certificate", "client_secret"]
TokenRevocationBackend = Literal["auto", "memory", "database", "redis"]

_SAFE_DB_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")


class Settings(BaseSettings):
    """Strongly typed runtime configuration for the MediConnect FastAPI backend."""

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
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

    # Database — Microsoft Azure SQL / SQL Server (ODBC Driver 18 + pyodbc)
    db_auth_mode: DatabaseAuthMode = "sql_password"
    db_driver: str = "ODBC Driver 18 for SQL Server"
    db_host: str = "localhost"
    db_port: int = 1433
    db_name: str = "MediConnectDev"
    db_user: str | None = None
    db_password: str | None = Field(default=None, repr=False)
    db_migration_user: str | None = None
    db_migration_password: str | None = Field(default=None, repr=False)
    db_encrypt: bool = True
    db_trust_server_certificate: bool = False
    db_always_encrypted: bool = False
    db_rls_enabled: bool = False
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800
    db_connect_timeout: int = 15

    # Automatic local database provisioning & initialization (disabled in staging/production)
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
    db_bootstrap_auth_mode: DatabaseBootstrapAuthMode | None = None
    db_bootstrap_user: str | None = Field(
        default=None,
        validation_alias=AliasChoices("DB_BOOTSTRAP_USER", "DB_BOOTSTRAP_USERNAME"),
    )
    db_bootstrap_password: str | None = Field(default=None, repr=False)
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
    email_branded_html_invitations: bool = False
    email_html_transport: EmailHtmlTransport = "auto"
    acs_email_endpoint: str = ""
    acs_email_connection_string: str | None = Field(default=None, repr=False)

    @model_validator(mode="after")
    def validate_security_invariants(self) -> "Settings":
        """Prevent unsafe development settings from ever activating in non-local environments."""
        is_local = self.environment in ("local", "development")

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

        if not _SAFE_DB_IDENTIFIER_RE.match(self.db_name):
            raise ValueError(
                "DB_NAME must start with a letter or underscore and contain only "
                "alphanumeric characters and underscores (max 128 chars)."
            )

        if self.db_port < 1 or self.db_port > 65535:
            raise ValueError("DB_PORT must be between 1 and 65535.")

        if self.environment in ("staging", "production"):
            if self.db_auto_create:
                raise ValueError(
                    "DB_AUTO_CREATE is strictly prohibited in staging/production environments."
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
            if self.db_trust_server_certificate:
                raise ValueError("DB_TRUST_SERVER_CERTIFICATE must be false in staging/production.")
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

        if (
            self.db_bootstrap_auth_mode == "sql_password"
            and self.db_auto_create
            and (not self.db_bootstrap_user or not self.db_bootstrap_password)
        ):
            raise ValueError(
                "DB_BOOTSTRAP_USER and DB_BOOTSTRAP_PASSWORD must be configured when "
                "DB_BOOTSTRAP_AUTH_MODE=sql_password and DB_AUTO_CREATE=true."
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
    def resolved_branded_html_transport(self) -> Literal["acs", "graph_mail"] | None:
        """Select the active HTML delivery transport when branded invitations are enabled."""
        if not self.email_branded_html_invitations:
            return None
        if self.email_html_transport == "acs":
            return "acs" if self.is_acs_email_configured else None
        if self.email_html_transport == "graph_mail":
            return "graph_mail" if self.is_graph_mail_configured else None
        if self.is_acs_email_configured:
            return "acs"
        if self.is_graph_mail_configured:
            return "graph_mail"
        return None

    @property
    def use_branded_html_invitations(self) -> bool:
        """True when custom MediConnect HTML invitations dispatch via ACS or Graph Mail."""
        return self.resolved_branded_html_transport is not None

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
        """Build an ODBC Driver 18 connection string for SQL Server / Azure SQL."""
        parts = [
            f"DRIVER={{{self.db_driver}}}",
            f"SERVER=tcp:{self.db_host},{self.db_port}",
            f"DATABASE={self.db_name}",
            f"Encrypt={'yes' if self.db_encrypt else 'no'}",
            f"TrustServerCertificate={'yes' if self.db_trust_server_certificate else 'no'}",
            f"Connection Timeout={self.db_connect_timeout}",
        ]
        if self.db_always_encrypted:
            parts.append("ColumnEncryption=Enabled")

        if self.db_auth_mode == "sql_password":
            user: str | None
            password: str | None
            if use_migration_credentials and self.db_migration_user:
                user = self.db_migration_user
                password = self.db_migration_password
                if not password:
                    raise ValueError(
                        "DB_MIGRATION_PASSWORD must be set when DB_MIGRATION_USER is configured."
                    )
            else:
                user = self.db_user
                password = self.db_password

            if user:
                escaped_user = user.replace("}", "}}")
                parts.append(f"UID={{{escaped_user}}}")
            if password:
                escaped_pwd = password.replace("}", "}}")
                parts.append(f"PWD={{{escaped_pwd}}}")

        return ";".join(parts) + ";"

    def build_bootstrap_odbc_connection_string(self, *, database: str = "master") -> str:
        """Build an ODBC Driver 18 connection string for the separate bootstrap principal."""
        if not self.db_bootstrap_auth_mode:
            raise ValueError(
                "DB_BOOTSTRAP_AUTH_MODE is not configured. Set DB_BOOTSTRAP_AUTH_MODE to "
                "'windows_integrated' or 'sql_password' (with DB_BOOTSTRAP_USER and "
                "DB_BOOTSTRAP_PASSWORD) to enable automatic local database creation."
            )
        server_host = (
            "localhost"
            if self.db_bootstrap_auth_mode == "windows_integrated" and self.db_host == "127.0.0.1"
            else self.db_host
        )
        encrypt_val = (
            "optional"
            if self.db_bootstrap_auth_mode == "windows_integrated"
            else ("yes" if self.db_encrypt else "no")
        )
        parts = [
            f"DRIVER={{{self.db_driver}}}",
            f"SERVER={server_host},{self.db_port}",
            f"DATABASE={database}",
            f"Encrypt={encrypt_val}",
            f"TrustServerCertificate={'yes' if self.db_trust_server_certificate else 'no'}",
            f"Connection Timeout={self.db_connect_timeout}",
        ]
        if self.db_bootstrap_auth_mode == "windows_integrated":
            parts.append("Trusted_Connection=yes")
        else:
            if not self.db_bootstrap_user or not self.db_bootstrap_password:
                raise ValueError(
                    "DB_BOOTSTRAP_USER and DB_BOOTSTRAP_PASSWORD are required when "
                    "DB_BOOTSTRAP_AUTH_MODE=sql_password."
                )
            escaped_user = self.db_bootstrap_user.replace("}", "}}")
            escaped_pwd = self.db_bootstrap_password.replace("}", "}}")
            parts.append(f"UID={{{escaped_user}}}")
            parts.append(f"PWD={{{escaped_pwd}}}")
        return ";".join(parts) + ";"

    def build_sqlalchemy_url(self, *, use_migration_credentials: bool = False) -> str:
        """Return the SQLAlchemy 2.x mssql+pyodbc URL using odbc_connect."""
        odbc_str = self.build_odbc_connection_string(
            use_migration_credentials=use_migration_credentials
        )
        return f"mssql+pyodbc:///?odbc_connect={quote_plus(odbc_str)}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings instance."""
    return Settings()
