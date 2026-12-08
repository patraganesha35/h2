"""Phase 14 Email OTP Password Reset

Revision ID: 0011_phase14_password_reset_otp
Revises: 0010_phase13_email_otp_registration
Create Date: 2026-12-05 23:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0011_phase14_password_reset_otp"
down_revision: Union[str, None] = "0010_phase13_email_otp_registration"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("password_reset_tokens", sa.Column("otp_salt", sa.String(length=64), nullable=True))
    op.add_column(
        "password_reset_tokens",
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "password_reset_tokens",
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
    )
    op.add_column(
        "password_reset_tokens",
        sa.Column("resend_available_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "password_reset_tokens",
        sa.Column("invalidated_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("password_reset_tokens", "invalidated_at")
    op.drop_column("password_reset_tokens", "resend_available_at")
    op.drop_column("password_reset_tokens", "max_attempts")
    op.drop_column("password_reset_tokens", "attempt_count")
    op.drop_column("password_reset_tokens", "otp_salt")
