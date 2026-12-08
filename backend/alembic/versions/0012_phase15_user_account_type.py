"""Phase 15 Persist account_type on users table

Revision ID: 0012_phase15_user_account_type
Revises: 0011_phase14_password_reset_otp
Create Date: 2026-12-06 00:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0012_phase15_user_account_type"
down_revision: Union[str, None] = "0011_phase14_password_reset_otp"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("account_type", sa.String(length=32), nullable=False, server_default="STUDENT"),
    )
    # Backfill existing hotel owners from hotel memberships and registration audit logs
    op.execute(
        """
        UPDATE users
        SET account_type = 'HOTEL_OWNER'
        WHERE id IN (
            SELECT DISTINCT user_id FROM hotel_memberships WHERE role = 'HOTEL_OWNER'
        )
        OR id IN (
            SELECT DISTINCT owner_user_id FROM hotels
        )
        """
    )
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            """
            UPDATE users
            SET account_type = 'HOTEL_OWNER'
            WHERE id IN (
                SELECT DISTINCT actor_user_id
                FROM audit_logs
                WHERE action = 'auth.email_verified_registered'
                  AND actor_user_id IS NOT NULL
                  AND details->>'account_type' = 'HOTEL_OWNER'
            )
            """
        )


def downgrade() -> None:
    op.drop_column("users", "account_type")
