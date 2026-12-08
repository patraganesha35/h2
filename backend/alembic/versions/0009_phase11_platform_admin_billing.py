"""Phase 11 MealPass platform billing plans, hotel SaaS subscriptions, and platform invoice payments

Revision ID: 0009_phase11_platform_admin_billing
Revises: 0008_phase10_notifications_automation
Create Date: 2026-12-01 16:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0009_phase11_platform_admin_billing"
down_revision: Union[str, None] = "0008_phase10_notifications_automation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "platform_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("monthly_price_paise", sa.Integer(), nullable=False),
        sa.Column("annual_price_paise", sa.Integer(), nullable=False),
        sa.Column("max_students", sa.Integer(), nullable=False),
        sa.Column("max_staff", sa.Integer(), nullable=False),
        sa.Column("max_meal_plans", sa.Integer(), nullable=False),
        sa.Column("features", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_platform_plans_code"),
    )
    op.create_index(op.f("ix_platform_plans_id"), "platform_plans", ["id"], unique=False)
    op.create_index(op.f("ix_platform_plans_code"), "platform_plans", ["code"], unique=True)

    op.create_table(
        "hotel_platform_subscriptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("platform_plan_id", sa.Uuid(), nullable=False),
        sa.Column("billing_cycle", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("auto_renew", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("assigned_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["assigned_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["platform_plan_id"], ["platform_plans.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_hotel_platform_subscriptions_id"), "hotel_platform_subscriptions", ["id"], unique=False)
    op.create_index(op.f("ix_hotel_platform_subscriptions_hotel_id"), "hotel_platform_subscriptions", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_hotel_platform_subscriptions_platform_plan_id"), "hotel_platform_subscriptions", ["platform_plan_id"], unique=False)
    op.create_index(op.f("ix_hotel_platform_subscriptions_status"), "hotel_platform_subscriptions", ["status"], unique=False)

    op.create_table(
        "platform_invoice_payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("hotel_platform_subscription_id", sa.Uuid(), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("payment_method", sa.String(length=32), nullable=False),
        sa.Column("reference", sa.String(length=200), nullable=False),
        sa.Column("recorded_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["hotel_platform_subscription_id"], ["hotel_platform_subscriptions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["recorded_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_platform_invoice_payments_id"), "platform_invoice_payments", ["id"], unique=False)
    op.create_index(op.f("ix_platform_invoice_payments_hotel_id"), "platform_invoice_payments", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_platform_invoice_payments_hotel_platform_subscription_id"), "platform_invoice_payments", ["hotel_platform_subscription_id"], unique=False)
    op.create_index(op.f("ix_platform_invoice_payments_status"), "platform_invoice_payments", ["status"], unique=False)


def downgrade() -> None:
    op.drop_table("platform_invoice_payments")
    op.drop_table("hotel_platform_subscriptions")
    op.drop_table("platform_plans")
