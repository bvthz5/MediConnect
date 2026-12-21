"""M2.7 Add HospitalNameChangeRequest table for SuperAdmin-approved hospital renames.

Revision ID: f1a2b3c4d5e6
Revises: e7b9c4d21f08
Create Date: 2026-12-21 13:35:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mssql import DATETIME2, NVARCHAR

revision: str = "f1a2b3c4d5e6"
down_revision: str | Sequence[str] | None = "e7b9c4d21f08"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create dbo.HospitalNameChangeRequest with single active request constraint."""
    op.create_table(
        "HospitalNameChangeRequest",
        sa.Column("RequestID", sa.BigInteger(), sa.Identity(start=1, increment=1), nullable=False),
        sa.Column("HospitalID", sa.Integer(), nullable=False),
        sa.Column("RequestedByUserID", sa.BigInteger(), nullable=False),
        sa.Column("CurrentHospitalName", NVARCHAR(length=150), nullable=False),
        sa.Column("ProposedHospitalName", NVARCHAR(length=150), nullable=False),
        sa.Column("Reason", NVARCHAR(length=500), nullable=False),
        sa.Column("SupportingDocumentRef", NVARCHAR(length=500), nullable=True),
        sa.Column(
            "RequestStatus",
            NVARCHAR(length=30),
            nullable=False,
            server_default=sa.text("N'Pending'"),
        ),
        sa.Column("ReviewedByUserID", sa.BigInteger(), nullable=True),
        sa.Column("DecisionReason", NVARCHAR(length=500), nullable=True),
        sa.Column("ReviewedAt", DATETIME2(precision=3), nullable=True),
        sa.Column(
            "CreatedAt",
            DATETIME2(precision=3),
            nullable=False,
            server_default=sa.text("SYSUTCDATETIME()"),
        ),
        sa.Column(
            "UpdatedAt",
            DATETIME2(precision=3),
            nullable=False,
            server_default=sa.text("SYSUTCDATETIME()"),
        ),
        sa.ForeignKeyConstraint(
            ["HospitalID"],
            ["Hospital.HospitalID"],
            name=op.f("FK_HospitalNameChangeRequest_HospitalID_Hospital"),
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["RequestedByUserID"],
            ["UserAccount.UserID"],
            name=op.f("FK_HospitalNameChangeRequest_RequestedByUserID_UserAccount"),
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["ReviewedByUserID"],
            ["UserAccount.UserID"],
            name=op.f("FK_HospitalNameChangeRequest_ReviewedByUserID_UserAccount"),
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("RequestID", name=op.f("PK_HospitalNameChangeRequest")),
        sa.CheckConstraint(
            "RequestStatus IN (N'Draft', N'Pending', N'UnderReview', N'Approved', "
            "N'Rejected', N'Cancelled')",
            name="CK_HospitalNameChangeRequest_RequestStatus",
        ),
    )
    op.create_index(
        "IX_HospitalNameChangeRequest_HospitalID",
        "HospitalNameChangeRequest",
        ["HospitalID"],
        unique=False,
    )
    op.create_index(
        "IX_HospitalNameChangeRequest_RequestStatus",
        "HospitalNameChangeRequest",
        ["RequestStatus"],
        unique=False,
    )
    op.create_index(
        "UX_HospitalNameChangeRequest_ActivePerHospital",
        "HospitalNameChangeRequest",
        ["HospitalID"],
        unique=True,
        mssql_where=sa.text("RequestStatus IN (N'Pending', N'UnderReview')"),
    )


def downgrade() -> None:
    """Drop dbo.HospitalNameChangeRequest."""
    op.drop_index(
        "UX_HospitalNameChangeRequest_ActivePerHospital",
        table_name="HospitalNameChangeRequest",
    )
    op.drop_index(
        "IX_HospitalNameChangeRequest_RequestStatus",
        table_name="HospitalNameChangeRequest",
    )
    op.drop_index(
        "IX_HospitalNameChangeRequest_HospitalID",
        table_name="HospitalNameChangeRequest",
    )
    op.drop_table("HospitalNameChangeRequest")
