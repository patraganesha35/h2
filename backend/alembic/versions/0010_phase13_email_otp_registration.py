"""Phase 13 Email OTP Verification during user registration

Revision ID: 0010_phase13_email_otp_registration
Revises: 0009_phase11_platform_admin_billing
Create Date: 2026-12-03 18:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0010_phase13_email_otp_registration"
down_revision: Union[str, None] = "0009_phase11_platform_admin_billing"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "users",
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "pending_registrations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("phone_number", sa.String(length=32), nullable=True),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("account_type", sa.String(length=32), nullable=False),
        sa.Column("accepted_terms", sa.Boolean(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_pending_registrations_email"),
    )
    op.create_index("ix_pending_registrations_id", "pending_registrations", ["id"], unique=False)
    op.create_index("ix_pending_registrations_email", "pending_registrations", ["email"], unique=True)
    op.create_index("ix_pending_registrations_phone_number", "pending_registrations", ["phone_number"], unique=False)

    op.create_table(
        "email_otp_challenges",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("pending_registration_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column("otp_salt", sa.String(length=64), nullable=False),
        sa.Column("otp_hash", sa.String(length=64), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resend_available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invalidated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("requested_ip", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["pending_registration_id"], ["pending_registrations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_email_otp_challenges_id", "email_otp_challenges", ["id"], unique=False)
    op.create_index("ix_email_otp_challenges_pending_registration_id", "email_otp_challenges", ["pending_registration_id"], unique=False)
    op.create_index("ix_email_otp_challenges_email", "email_otp_challenges", ["email"], unique=False)
    op.create_index("ix_email_otp_challenges_otp_hash", "email_otp_challenges", ["otp_hash"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_email_otp_challenges_otp_hash", table_name="email_otp_challenges")
    op.drop_index("ix_email_otp_challenges_email", table_name="email_otp_challenges")
    op.drop_index("ix_email_otp_challenges_pending_registration_id", table_name="email_otp_challenges")
    op.drop_index("ix_email_otp_challenges_id", table_name="email_otp_challenges")
    op.drop_table("email_otp_challenges")
    op.drop_index("ix_pending_registrations_phone_number", table_name="pending_registrations")
    op.drop_index("ix_pending_registrations_email", table_name="pending_registrations")
    op.drop_index("ix_pending_registrations_id", table_name="pending_registrations")
    op.drop_table("pending_registrations")
    op.drop_column("users", "email_verified_at")
    op.drop_column("users", "email_verified")
