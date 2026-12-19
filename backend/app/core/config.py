"""Application configuration loaded via pydantic-settings.

Enforces strict safety invariants:
- No hardcoded secrets in source code.
- Development auth bypass cannot be enabled outside local/development environments.
- Production and staging environments require Entra-only database auth and Entra JWT validation.
"""

from functools import lru_cache
from typing import Literal
from urllib.parse import quote_plus
from uuid import UUID

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

EnvironmentName = Literal["local", "development", "test", "staging", "production"]
DatabaseAuthMode = Literal["entra_managed_identity", "entra_default", "sql_password"]
AuthMode = Literal["entra", "dev_mock"]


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
    db_connect_timeout: int = 15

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

        if self.environment in ("staging", "production"):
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

        if (
            self.resolved_staff_issuer
            and self.resolved_patient_issuer
            and self.resolved_staff_issuer.rstrip("/") == self.resolved_patient_issuer.rstrip("/")
        ):
            raise ValueError(
                "Staff Entra ID issuer and Patient Entra External ID issuer must be distinct."
            )

        return self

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
