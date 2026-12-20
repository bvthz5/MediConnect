"""M2.3: Global audit stored procedure (sec.usp_record_global_audit_event) and canonical roles.

Revision ID: b7e3d9c14a22
Revises: a3c9e1b72f04
Create Date: 2026-12-19 23:50:00+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b7e3d9c14a22"
down_revision: str | Sequence[str] | None = "a3c9e1b72f04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ENSURE_SEC_SCHEMA_AND_EXECUTOR = """
IF SCHEMA_ID(N'sec') IS NULL
    EXEC(N'CREATE SCHEMA [sec] AUTHORIZATION [dbo]');

IF DATABASE_PRINCIPAL_ID(N'sec_audit_executor') IS NULL
    CREATE USER [sec_audit_executor] WITHOUT LOGIN;

GRANT INSERT, SELECT ON OBJECT::dbo.AuditEvent TO [sec_audit_executor];
GRANT SELECT ON OBJECT::dbo.UserAccount TO [sec_audit_executor];
GRANT SELECT ON OBJECT::dbo.Patient TO [sec_audit_executor];
"""

_CREATE_OR_ALTER_GLOBAL_AUDIT_PROC = """
CREATE OR ALTER PROCEDURE sec.usp_record_global_audit_event
    @ActorUserID BIGINT = NULL,
    @EventType NVARCHAR(MAX),
    @EntityName NVARCHAR(MAX),
    @EntityID NVARCHAR(MAX) = NULL,
    @EventSummary NVARCHAR(MAX),
    @CorrelationID UNIQUEIDENTIFIER = NULL
WITH EXECUTE AS N'sec_audit_executor'
AS
BEGIN
    SET NOCOUNT ON;

    IF @EventType IS NULL OR LTRIM(RTRIM(@EventType)) = N''
        OR LEN(@EventType) > 60 OR DATALENGTH(@EventType) > 120
        THROW 50400, N'EventType must be between 1 and 60 characters.', 1;

    IF @EntityName IS NULL OR LTRIM(RTRIM(@EntityName)) = N''
        OR LEN(@EntityName) > 128 OR DATALENGTH(@EntityName) > 256
        THROW 50400, N'EntityName must be between 1 and 128 characters.', 1;

    IF @EventSummary IS NULL OR LTRIM(RTRIM(@EventSummary)) = N''
        OR LEN(@EventSummary) > 500 OR DATALENGTH(@EventSummary) > 1000
        THROW 50400, N'EventSummary must be between 1 and 500 characters.', 1;

    IF @EntityID IS NOT NULL
        AND (LTRIM(RTRIM(@EntityID)) = N'' OR LEN(@EntityID) > 80 OR DATALENGTH(@EntityID) > 160)
        THROW 50400, N'EntityID must be between 1 and 80 characters when provided.', 1;

    DECLARE @RawHospitalCtx SQL_VARIANT = SESSION_CONTEXT(N'hospital_id');
    IF @RawHospitalCtx IS NOT NULL
        THROW 50403, N'Global audit insertion is not allowed in hospital context.', 1;

    DECLARE @RequiresNullActor BIT = NULL;
    IF (@EventType = N'AuthIdentityNotFound' AND @EntityName = N'UserAccount')
        OR (@EventType = N'AuthzProviderBoundaryDenied' AND @EntityName = N'UserAccount')
        SET @RequiresNullActor = 1;
    ELSE IF (@EventType = N'AuthAccountInactive' AND @EntityName = N'UserAccount')
        OR (@EventType = N'AuthNoActiveRoles' AND @EntityName = N'UserRole')
        OR (@EventType = N'AuthzRoleDenied' AND @EntityName = N'UserRole')
        OR (@EventType = N'AuthzMfaRequired' AND @EntityName = N'UserAccount')
        OR (@EventType = N'AuthzPatientOwnershipDenied' AND @EntityName = N'Patient')
        OR (@EventType = N'PatientRegistered' AND @EntityName = N'Patient')
        OR (@EventType = N'PatientProfileUpdated' AND @EntityName = N'Patient')
        OR (@EventType = N'PatientConsentUpdated' AND @EntityName = N'PatientConsent')
        OR (@EventType = N'StaffAccountProvisioned' AND @EntityName = N'UserAccount')
        SET @RequiresNullActor = 0;
    ELSE
        THROW 50400, N'Unsupported EventType and EntityName combination for global audit.', 1;

    IF @RequiresNullActor = 1 AND @ActorUserID IS NOT NULL
        THROW 50400, N'ActorUserID must be NULL for unauthenticated global audit events.', 1;

    IF @RequiresNullActor = 0
    BEGIN
        IF @ActorUserID IS NULL OR @ActorUserID <= 0
            THROW 50400, N'Positive ActorUserID is required for this global audit event.', 1;

        IF NOT EXISTS (SELECT 1 FROM dbo.UserAccount WHERE UserID = @ActorUserID)
            THROW 50400, N'Referenced ActorUserID does not exist.', 1;
    END;

    DECLARE @RawPatientSelf SQL_VARIANT = SESSION_CONTEXT(N'is_global_patient_self');
    DECLARE @RawPatientID SQL_VARIANT = SESSION_CONTEXT(N'patient_id');
    DECLARE @PatientSelf BIT = TRY_CAST(@RawPatientSelf AS BIT);
    DECLARE @CtxPatientID BIGINT = TRY_CAST(@RawPatientID AS BIGINT);

    IF @RawPatientSelf IS NOT NULL AND @PatientSelf IS NULL
        THROW 50403, N'Malformed patient self-service session context.', 1;

    IF @RawPatientID IS NOT NULL
        AND (
            @PatientSelf IS NULL
            OR @PatientSelf <> 1
            OR @CtxPatientID IS NULL
            OR @CtxPatientID <= 0
        )
        THROW 50403, N'Inconsistent or malformed patient_id session context.', 1;

    IF @PatientSelf = 1
    BEGIN
        IF @CtxPatientID IS NULL OR @CtxPatientID <= 0
            THROW 50403, N'Valid patient_id is required in patient self-service context.', 1;

        IF @EventType NOT IN (N'PatientProfileUpdated', N'PatientConsentUpdated')
            THROW 50403, N'EventType is not permitted in patient self-service context.', 1;

        DECLARE @ResolvedPatientUserID BIGINT = NULL;
        SELECT @ResolvedPatientUserID = p.UserID
        FROM dbo.Patient p
        INNER JOIN dbo.UserAccount ua ON ua.UserID = p.UserID
        WHERE p.PatientID = @CtxPatientID
          AND p.IsActive = 1
          AND ua.AccountStatus = N'Active';

        IF @ResolvedPatientUserID IS NULL
            OR @ActorUserID IS NULL
            OR @ResolvedPatientUserID <> @ActorUserID
            THROW 50403, N'ActorUserID does not match active patient self-service identity.', 1;
    END;

    INSERT INTO dbo.AuditEvent (
        ActorUserID,
        EventType,
        EntityName,
        EntityID,
        EventSummary,
        CorrelationID,
        HospitalID
    )
    VALUES (
        @ActorUserID,
        CAST(@EventType AS NVARCHAR(60)),
        CAST(@EntityName AS NVARCHAR(128)),
        CAST(@EntityID AS NVARCHAR(80)),
        CAST(@EventSummary AS NVARCHAR(500)),
        COALESCE(@CorrelationID, NEWID()),
        NULL
    );
END;
"""

_GRANT_APP_EXECUTE = """
IF DATABASE_PRINCIPAL_ID(N'mediconnect_app') IS NOT NULL
    GRANT EXECUTE ON OBJECT::sec.usp_record_global_audit_event TO [mediconnect_app];
"""

_SEED_CANONICAL_ROLES = """
IF NOT EXISTS (SELECT 1 FROM dbo.Role WHERE RoleName = N'HospitalAdmin')
    INSERT INTO dbo.Role (RoleName) VALUES (N'HospitalAdmin');

IF NOT EXISTS (SELECT 1 FROM dbo.Role WHERE RoleName = N'Doctor')
    INSERT INTO dbo.Role (RoleName) VALUES (N'Doctor');

IF NOT EXISTS (SELECT 1 FROM dbo.Role WHERE RoleName = N'Patient')
    INSERT INTO dbo.Role (RoleName) VALUES (N'Patient');

IF NOT EXISTS (SELECT 1 FROM dbo.Role WHERE RoleName = N'SuperAdmin')
    INSERT INTO dbo.Role (RoleName) VALUES (N'SuperAdmin');
"""


def upgrade() -> None:
    """Ensure sec schema, sec.usp_record_global_audit_event, permissions, and canonical roles."""
    op.execute(_ENSURE_SEC_SCHEMA_AND_EXECUTOR)
    op.execute(_CREATE_OR_ALTER_GLOBAL_AUDIT_PROC)
    op.execute(_GRANT_APP_EXECUTE)
    op.execute(_SEED_CANONICAL_ROLES)


def downgrade() -> None:
    """Drop the global audit stored procedure (retains schema and referenced roles safely)."""
    op.execute("DROP PROCEDURE IF EXISTS sec.usp_record_global_audit_event;")
