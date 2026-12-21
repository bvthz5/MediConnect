"""Add DepartmentSpecialization many-to-many clinical hierarchy table.

Revision ID: a2b3c4d5e6f7
Revises: f1a2b3c4d5e6
Create Date: 2026-12-21 15:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mssql

revision: str = "a2b3c4d5e6f7"
down_revision: str | None = "f1a2b3c4d5e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "DepartmentSpecialization",
        sa.Column(
            "DepartmentSpecializationID",
            sa.BigInteger(),
            sa.Identity(always=False, start=1, increment=1),
            nullable=False,
        ),
        sa.Column("HospitalID", sa.Integer(), nullable=False),
        sa.Column("DepartmentID", sa.Integer(), nullable=False),
        sa.Column("SpecializationID", sa.Integer(), nullable=False),
        sa.Column("IsActive", mssql.BIT(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "CreatedAt",
            mssql.DATETIME2(precision=3),
            server_default=sa.text("SYSUTCDATETIME()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["HospitalID"],
            ["Hospital.HospitalID"],
            name="FK_DepartmentSpecialization_HospitalID_Hospital",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["DepartmentID"],
            ["Department.DepartmentID"],
            name="FK_DepartmentSpecialization_DepartmentID_Department",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.ForeignKeyConstraint(
            ["SpecializationID"],
            ["Specialization.SpecializationID"],
            name="FK_DepartmentSpecialization_SpecializationID_Specialization",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        ),
        sa.PrimaryKeyConstraint("DepartmentSpecializationID"),
        sa.UniqueConstraint(
            "HospitalID",
            "DepartmentID",
            "SpecializationID",
            name="UQ_DepartmentSpecialization_Hospital_Dept_Spec",
        ),
    )
    op.create_index(
        "IX_DepartmentSpecialization_Hospital_Dept",
        "DepartmentSpecialization",
        ["HospitalID", "DepartmentID"],
    )
    op.create_index(
        "IX_DepartmentSpecialization_Hospital_Spec",
        "DepartmentSpecialization",
        ["HospitalID", "SpecializationID"],
    )


def downgrade() -> None:
    op.drop_index("IX_DepartmentSpecialization_Hospital_Spec", table_name="DepartmentSpecialization")
    op.drop_index("IX_DepartmentSpecialization_Hospital_Dept", table_name="DepartmentSpecialization")
    op.drop_table("DepartmentSpecialization")
