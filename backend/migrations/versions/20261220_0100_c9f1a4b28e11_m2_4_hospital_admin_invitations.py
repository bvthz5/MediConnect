"""M2.4: HospitalAdminInvitation table for Microsoft Graph B2B onboarding lifecycle.

Revision ID: c9f1a4b28e11
Revises: b7e3d9c14a22
Create Date: 2026-12-20 01:00:00+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c9f1a4b28e11"
down_revision: str | Sequence[str] | None = "b7e3d9c14a22"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CREATE_INVITATION_TABLE_SQL = """
IF OBJECT_ID(N'dbo.HospitalAdminInvitation', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.HospitalAdminInvitation (
        InvitationID BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        HospitalID INT NOT NULL,
        MembershipID BIGINT NOT NULL,
        UserID BIGINT NOT NULL,
        InvitedEmail NVARCHAR(254) NOT NULL,
        DisplayName NVARCHAR(150) NOT NULL,
        InvitationStatus NVARCHAR(30) NOT NULL CONSTRAINT DF_HospitalAdminInvitation_Status DEFAULT (N'Pending'),
        DeliveryStatus NVARCHAR(40) NOT NULL CONSTRAINT DF_HospitalAdminInvitation_DeliveryStatus DEFAULT (N'not_configured'),
        DeliveryDetail NVARCHAR(500) NULL,
        GraphInvitationID NVARCHAR(120) NULL,
        InvitedUserEntraOID NVARCHAR(200) NULL,
        RedirectURL NVARCHAR(500) NOT NULL,
        SendCount INT NOT NULL CONSTRAINT DF_HospitalAdminInvitation_SendCount DEFAULT (1),
        LastSentAt DATETIME2(3) NULL,
        ExpiresAt DATETIME2(3) NOT NULL,
        RedeemedAt DATETIME2(3) NULL,
        RevokedAt DATETIME2(3) NULL,
        InvitedByUserID BIGINT NULL,
        CreatedAt DATETIME2(3) NOT NULL CONSTRAINT DF_HospitalAdminInvitation_CreatedAt DEFAULT (SYSUTCDATETIME()),
        UpdatedAt DATETIME2(3) NOT NULL CONSTRAINT DF_HospitalAdminInvitation_UpdatedAt DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT FK_HospitalAdminInvitation_Hospital FOREIGN KEY (HospitalID) REFERENCES dbo.Hospital(HospitalID),
        CONSTRAINT FK_HospitalAdminInvitation_Membership FOREIGN KEY (MembershipID) REFERENCES dbo.HospitalMembership(MembershipID),
        CONSTRAINT FK_HospitalAdminInvitation_User FOREIGN KEY (UserID) REFERENCES dbo.UserAccount(UserID),
        CONSTRAINT FK_HospitalAdminInvitation_InvitedBy FOREIGN KEY (InvitedByUserID) REFERENCES dbo.UserAccount(UserID),
        CONSTRAINT CK_HospitalAdminInvitation_InvitationStatus CHECK (InvitationStatus IN (N'Pending', N'Accepted', N'Expired', N'Revoked', N'Failed')),
        CONSTRAINT CK_HospitalAdminInvitation_DeliveryStatus CHECK (DeliveryStatus IN (
            N'not_configured', N'graph_request_accepted', N'invitation_created',
            N'invitation_redeemed', N'account_provisioned', N'membership_active', N'delivery_failed'
        ))
    );
    CREATE INDEX IX_HospitalAdminInvitation_MembershipID ON dbo.HospitalAdminInvitation(MembershipID);
    CREATE INDEX IX_HospitalAdminInvitation_InvitedEmail ON dbo.HospitalAdminInvitation(InvitedEmail);
    CREATE INDEX IX_HospitalAdminInvitation_InvitedUserEntraOID ON dbo.HospitalAdminInvitation(InvitedUserEntraOID);
END;
"""


def upgrade() -> None:
    op.execute(_CREATE_INVITATION_TABLE_SQL)


def downgrade() -> None:
    op.execute(
        "IF OBJECT_ID(N'dbo.HospitalAdminInvitation', N'U') IS NOT NULL "
        "DROP TABLE dbo.HospitalAdminInvitation;"
    )
