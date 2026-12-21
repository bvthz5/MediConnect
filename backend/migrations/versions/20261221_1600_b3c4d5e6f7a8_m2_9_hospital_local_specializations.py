"""M2.9 Add hospital-local specialization support on Specialization table.

Revision ID: b3c4d5e6f7a8
Revises: a2b3c4d5e6f7
Create Date: 2026-12-21 16:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

revision: str = "b3c4d5e6f7a8"
down_revision: str | None = "a2b3c4d5e6f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    # 1. Drop legacy unconditional UNIQUE constraint on SpecializationName so different
    #    hospitals can define local specializations with independent uniqueness.
    if dialect == "mssql":
        op.execute(
            """
            DECLARE @ConstraintName NVARCHAR(256);
            SELECT @ConstraintName = kc.name
            FROM sys.key_constraints kc
            JOIN sys.index_columns ic ON kc.parent_object_id = ic.object_id AND kc.unique_index_id = ic.index_id
            JOIN sys.columns c ON ic.object_id = c.object_id AND ic.column_id = c.column_id
            WHERE kc.parent_object_id = OBJECT_ID(N'dbo.Specialization')
              AND kc.type = 'UQ'
              AND c.name = N'SpecializationName';
            IF @ConstraintName IS NOT NULL
            BEGIN
                EXEC(N'ALTER TABLE dbo.Specialization DROP CONSTRAINT [' + @ConstraintName + N']');
            END;
            """
        )

    op.add_column("Specialization", sa.Column("HospitalID", sa.Integer(), nullable=True))
    op.add_column(
        "Specialization",
        sa.Column("NormalizedName", sa.NVARCHAR(length=100), nullable=True),
    )
    op.add_column(
        "Specialization",
        sa.Column("Description", sa.NVARCHAR(length=300), nullable=True),
    )
    op.add_column(
        "Specialization",
        sa.Column(
            "SourceType",
            sa.NVARCHAR(length=20),
            nullable=False,
            server_default=sa.text("N'Global'"),
        ),
    )
    op.add_column("Specialization", sa.Column("CreatedByUserID", sa.BigInteger(), nullable=True))
    op.add_column(
        "Specialization",
        sa.Column(
            "CreatedAt",
            mssql.DATETIME2(precision=3) if dialect == "mssql" else sa.DateTime(),
            nullable=False,
            server_default=sa.text("SYSUTCDATETIME()") if dialect == "mssql" else sa.func.now(),
        ),
    )
    op.add_column(
        "Specialization",
        sa.Column(
            "UpdatedAt",
            mssql.DATETIME2(precision=3) if dialect == "mssql" else sa.DateTime(),
            nullable=False,
            server_default=sa.text("SYSUTCDATETIME()") if dialect == "mssql" else sa.func.now(),
        ),
    )

    op.execute(
        "UPDATE Specialization SET NormalizedName = LOWER(LTRIM(RTRIM(SpecializationName))) "
        "WHERE NormalizedName IS NULL"
    )
    op.alter_column(
        "Specialization",
        "NormalizedName",
        existing_type=sa.NVARCHAR(length=100),
        nullable=False,
    )

    op.create_foreign_key(
        "FK_Specialization_HospitalID_Hospital",
        "Specialization",
        "Hospital",
        ["HospitalID"],
        ["HospitalID"],
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    )
    op.create_foreign_key(
        "FK_Specialization_CreatedByUserID_UserAccount",
        "Specialization",
        "UserAccount",
        ["CreatedByUserID"],
        ["UserID"],
        ondelete="NO ACTION",
        onupdate="NO ACTION",
    )
    op.create_check_constraint(
        "CK_Specialization_SourceType",
        "Specialization",
        "SourceType IN (N'Global', N'HospitalLocal')",
    )
    op.create_check_constraint(
        "CK_Specialization_SourceHospitalConsistency",
        "Specialization",
        "(SourceType = N'Global' AND HospitalID IS NULL) OR "
        "(SourceType = N'HospitalLocal' AND HospitalID IS NOT NULL)",
    )
    op.create_index(
        "UX_Specialization_Global_NormalizedName",
        "Specialization",
        ["NormalizedName"],
        unique=True,
        mssql_where=sa.text("HospitalID IS NULL"),
        sqlite_where=sa.text("HospitalID IS NULL"),
    )
    op.create_index(
        "UX_Specialization_HospitalLocal_NormalizedName",
        "Specialization",
        ["HospitalID", "NormalizedName"],
        unique=True,
        mssql_where=sa.text("HospitalID IS NOT NULL"),
        sqlite_where=sa.text("HospitalID IS NOT NULL"),
    )


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    op.drop_index("UX_Specialization_HospitalLocal_NormalizedName", table_name="Specialization")
    op.drop_index("UX_Specialization_Global_NormalizedName", table_name="Specialization")
    op.drop_constraint("CK_Specialization_SourceHospitalConsistency", "Specialization", type_="check")
    op.drop_constraint("CK_Specialization_SourceType", "Specialization", type_="check")
    op.drop_constraint(
        "FK_Specialization_CreatedByUserID_UserAccount", "Specialization", type_="foreignkey"
    )
    op.drop_constraint("FK_Specialization_HospitalID_Hospital", "Specialization", type_="foreignkey")

    if dialect == "mssql":
        op.execute(
            """
            DECLARE @dfSql NVARCHAR(MAX) = N'';
            SELECT @dfSql += N'ALTER TABLE dbo.Specialization DROP CONSTRAINT [' + dc.name + N']; '
            FROM sys.default_constraints dc
            JOIN sys.columns c ON dc.parent_object_id = c.object_id AND dc.parent_column_id = c.column_id
            WHERE dc.parent_object_id = OBJECT_ID(N'dbo.Specialization')
              AND c.name IN (N'SourceType', N'CreatedAt', N'UpdatedAt');
            IF LEN(@dfSql) > 0 EXEC(@dfSql);
            """
        )

    op.drop_column("Specialization", "UpdatedAt")
    op.drop_column("Specialization", "CreatedAt")
    op.drop_column("Specialization", "CreatedByUserID")
    op.drop_column("Specialization", "SourceType")
    op.drop_column("Specialization", "Description")
    op.drop_column("Specialization", "NormalizedName")
    op.drop_column("Specialization", "HospitalID")
