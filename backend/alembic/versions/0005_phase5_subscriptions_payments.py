"""Phase 5 subscriptions, payment orders, immutable payment ledger, refunds, and webhook idempotency

Revision ID: 0005_phase5_subscriptions_payments
Revises: 0004_phase4_menus_and_plans
Create Date: 2026-11-29 20:25:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0005_phase5_subscriptions_payments"
down_revision: Union[str, None] = "0004_phase4_menus_and_plans"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_TENANT_TABLES = [
    "payment_orders",
    "refunds",
]


def upgrade() -> None:
    op.add_column("subscriptions", sa.Column("total_credits", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("subscriptions", sa.Column("credits_issued", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("subscriptions", sa.Column("credits_issued_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("subscriptions", sa.Column("amount_paise", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("subscriptions", sa.Column("currency", sa.String(length=8), nullable=False, server_default="INR"))
    op.add_column("subscriptions", sa.Column("plan_snapshot", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
    op.add_column("subscriptions", sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("subscriptions", sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("subscriptions", sa.Column("cancellation_reason", sa.Text(), nullable=True))
    op.create_index(op.f("ix_subscriptions_status"), "subscriptions", ["status"], unique=False)

    op.create_table(
        "payment_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), nullable=False),
        sa.Column("student_user_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="RAZORPAY"),
        sa.Column("provider_order_id", sa.String(length=120), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="INR"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="CREATED"),
        sa.Column("receipt", sa.String(length=120), nullable=False),
        sa.Column("notes", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_payment_orders_hotel_id"), "payment_orders", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_payment_orders_id"), "payment_orders", ["id"], unique=False)
    op.create_index(op.f("ix_payment_orders_provider_order_id"), "payment_orders", ["provider_order_id"], unique=True)
    op.create_index(op.f("ix_payment_orders_student_user_id"), "payment_orders", ["student_user_id"], unique=False)
    op.create_index(op.f("ix_payment_orders_subscription_id"), "payment_orders", ["subscription_id"], unique=False)

    op.add_column("payments", sa.Column("payment_order_id", sa.Uuid(), nullable=True))
    op.add_column("payments", sa.Column("provider", sa.String(length=32), nullable=False, server_default="RAZORPAY"))
    op.add_column("payments", sa.Column("provider_order_id", sa.String(length=120), nullable=True))
    op.add_column("payments", sa.Column("provider_payment_id", sa.String(length=120), nullable=True))
    op.add_column("payments", sa.Column("payment_method", sa.String(length=32), nullable=False, server_default="ONLINE"))
    op.add_column("payments", sa.Column("is_manual", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("payments", sa.Column("recorded_by_user_id", sa.Uuid(), nullable=True))
    op.add_column("payments", sa.Column("failure_reason", sa.Text(), nullable=True))
    op.add_column("payments", sa.Column("metadata_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
    op.alter_column("payments", "reference", existing_type=sa.String(length=120), type_=sa.String(length=200))
    op.create_foreign_key("fk_payments_payment_order_id", "payments", "payment_orders", ["payment_order_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_payments_recorded_by_user_id", "payments", "users", ["recorded_by_user_id"], ["id"], ondelete="SET NULL")
    op.create_index(op.f("ix_payments_payment_order_id"), "payments", ["payment_order_id"], unique=False)
    op.create_index(op.f("ix_payments_provider_order_id"), "payments", ["provider_order_id"], unique=False)
    op.create_index(op.f("ix_payments_provider_payment_id"), "payments", ["provider_payment_id"], unique=True)
    op.create_index(op.f("ix_payments_student_user_id"), "payments", ["student_user_id"], unique=False)
    op.create_index(op.f("ix_payments_subscription_id"), "payments", ["subscription_id"], unique=False)

    op.create_table(
        "refunds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="RAZORPAY"),
        sa.Column("provider_refund_id", sa.String(length=120), nullable=True),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="INR"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PROCESSED"),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("initiated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["initiated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_refund_id"),
    )
    op.create_index(op.f("ix_refunds_created_at"), "refunds", ["created_at"], unique=False)
    op.create_index(op.f("ix_refunds_hotel_id"), "refunds", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_refunds_id"), "refunds", ["id"], unique=False)
    op.create_index(op.f("ix_refunds_payment_id"), "refunds", ["payment_id"], unique=False)
    op.create_index(op.f("ix_refunds_subscription_id"), "refunds", ["subscription_id"], unique=False)

    op.create_table(
        "webhook_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="RAZORPAY"),
        sa.Column("event_id", sa.String(length=160), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=True),
        sa.Column("processing_status", sa.String(length=32), nullable=False, server_default="PROCESSED"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("raw_payload", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_webhook_events_event_id"), "webhook_events", ["event_id"], unique=True)
    op.create_index(op.f("ix_webhook_events_hotel_id"), "webhook_events", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_webhook_events_id"), "webhook_events", ["id"], unique=False)

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in NEW_TENANT_TABLES:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            op.execute(
                f"""
                CREATE POLICY tenant_isolation_{table} ON {table}
                USING (
                    current_setting('app.bypass_rls', true) = 'on'
                    OR hotel_id = NULLIF(current_setting('app.current_hotel_id', true), '')::uuid
                )
                WITH CHECK (
                    current_setting('app.bypass_rls', true) = 'on'
                    OR hotel_id = NULLIF(current_setting('app.current_hotel_id', true), '')::uuid
                );
                """
            )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in NEW_TENANT_TABLES:
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    op.drop_index(op.f("ix_webhook_events_id"), table_name="webhook_events")
    op.drop_index(op.f("ix_webhook_events_hotel_id"), table_name="webhook_events")
    op.drop_index(op.f("ix_webhook_events_event_id"), table_name="webhook_events")
    op.drop_table("webhook_events")

    op.drop_index(op.f("ix_refunds_subscription_id"), table_name="refunds")
    op.drop_index(op.f("ix_refunds_payment_id"), table_name="refunds")
    op.drop_index(op.f("ix_refunds_id"), table_name="refunds")
    op.drop_index(op.f("ix_refunds_hotel_id"), table_name="refunds")
    op.drop_index(op.f("ix_refunds_created_at"), table_name="refunds")
    op.drop_table("refunds")

    op.drop_index(op.f("ix_payments_subscription_id"), table_name="payments")
    op.drop_index(op.f("ix_payments_student_user_id"), table_name="payments")
    op.drop_index(op.f("ix_payments_provider_payment_id"), table_name="payments")
    op.drop_index(op.f("ix_payments_provider_order_id"), table_name="payments")
    op.drop_index(op.f("ix_payments_payment_order_id"), table_name="payments")
    op.drop_constraint("fk_payments_recorded_by_user_id", "payments", type_="foreignkey")
    op.drop_constraint("fk_payments_payment_order_id", "payments", type_="foreignkey")
    op.alter_column("payments", "reference", existing_type=sa.String(length=200), type_=sa.String(length=120))
    for col in [
        "metadata_json",
        "failure_reason",
        "recorded_by_user_id",
        "is_manual",
        "payment_method",
        "provider_payment_id",
        "provider_order_id",
        "provider",
        "payment_order_id",
    ]:
        op.drop_column("payments", col)

    op.drop_index(op.f("ix_payment_orders_subscription_id"), table_name="payment_orders")
    op.drop_index(op.f("ix_payment_orders_student_user_id"), table_name="payment_orders")
    op.drop_index(op.f("ix_payment_orders_provider_order_id"), table_name="payment_orders")
    op.drop_index(op.f("ix_payment_orders_id"), table_name="payment_orders")
    op.drop_index(op.f("ix_payment_orders_hotel_id"), table_name="payment_orders")
    op.drop_table("payment_orders")

    op.drop_index(op.f("ix_subscriptions_status"), table_name="subscriptions")
    for col in [
        "cancellation_reason",
        "cancelled_at",
        "activated_at",
        "plan_snapshot",
        "currency",
        "amount_paise",
        "credits_issued_at",
        "credits_issued",
        "total_credits",
    ]:
        op.drop_column("subscriptions", col)
