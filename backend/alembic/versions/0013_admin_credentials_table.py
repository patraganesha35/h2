"""Add admin_credentials table for direct admin login management

Revision ID: 0013_admin_credentials_table
Revises: 0012_phase15_user_account_type
Create Date: 2026-12-06 11:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0013_admin_credentials_table"
down_revision: Union[str, None] = "0012_phase15_user_account_type"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "admin_credentials",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_admin_credentials_email"),
    )
    op.create_index("ix_admin_credentials_id", "admin_credentials", ["id"], unique=False)
    op.create_index("ix_admin_credentials_email", "admin_credentials", ["email"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_admin_credentials_email", table_name="admin_credentials")
    op.drop_index("ix_admin_credentials_id", table_name="admin_credentials")
    op.drop_table("admin_credentials")
