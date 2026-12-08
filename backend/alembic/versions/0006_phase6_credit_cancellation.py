"""Phase 6 meal credit accounts, immutable credit ledger, reservations, cancellations, and hotel closures

Revision ID: 0006_phase6_credit_cancellation
Revises: 0005_phase5_subscriptions_payments
Create Date: 2026-11-30 09:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0006_phase6_credit_cancellation"
down_revision: Union[str, None] = "0005_phase5_subscriptions_payments"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PHASE6_TENANT_TABLES = [
    "credit_accounts",
    "credit_transactions",
    "meal_reservations",
    "meal_cancellations",
    "hotel_closures",
]


def upgrade() -> None:
    op.create_table(
        "credit_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), nullable=False),
        sa.Column("student_user_id", sa.Uuid(), nullable=False),
        sa.Column("initial_credits", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("current_balance", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reserved_credits", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rollover_credits", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("grace_ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_reconciled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("current_balance >= 0", name="ck_credit_accounts_non_negative_balance"),
        sa.CheckConstraint("reserved_credits >= 0", name="ck_credit_accounts_non_negative_reserved"),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("subscription_id"),
    )
    op.create_index(op.f("ix_credit_accounts_hotel_id"), "credit_accounts", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_credit_accounts_id"), "credit_accounts", ["id"], unique=False)
    op.create_index(op.f("ix_credit_accounts_status"), "credit_accounts", ["status"], unique=False)
    op.create_index(op.f("ix_credit_accounts_student_user_id"), "credit_accounts", ["student_user_id"], unique=False)
    op.create_index(op.f("ix_credit_accounts_subscription_id"), "credit_accounts", ["subscription_id"], unique=True)

    op.create_table(
        "credit_transactions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column("transaction_type", sa.String(length=32), nullable=False),
        sa.Column("reference_id", sa.String(length=160), nullable=True),
        sa.Column("idempotency_key", sa.String(length=160), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["account_id"], ["credit_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_id", "idempotency_key", name="uq_credit_tx_account_idempotency"),
    )
    op.create_index(op.f("ix_credit_transactions_account_id"), "credit_transactions", ["account_id"], unique=False)
    op.create_index(op.f("ix_credit_transactions_created_at"), "credit_transactions", ["created_at"], unique=False)
    op.create_index(op.f("ix_credit_transactions_hotel_id"), "credit_transactions", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_credit_transactions_id"), "credit_transactions", ["id"], unique=False)
    op.create_index(op.f("ix_credit_transactions_reference_id"), "credit_transactions", ["reference_id"], unique=False)
    op.create_index(op.f("ix_credit_transactions_transaction_type"), "credit_transactions", ["transaction_type"], unique=False)

    op.create_table(
        "meal_reservations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), nullable=False),
        sa.Column("credit_account_id", sa.Uuid(), nullable=False),
        sa.Column("student_user_id", sa.Uuid(), nullable=False),
        sa.Column("menu_id", sa.Uuid(), nullable=True),
        sa.Column("meal_date", sa.Date(), nullable=False),
        sa.Column("meal_type", sa.String(length=48), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="RESERVED"),
        sa.Column("credit_deducted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["credit_account_id"], ["credit_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["menu_id"], ["menus.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["student_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("subscription_id", "meal_date", "meal_type", name="uq_meal_res_sub_date_type"),
    )
    op.create_index(op.f("ix_meal_reservations_credit_account_id"), "meal_reservations", ["credit_account_id"], unique=False)
    op.create_index(op.f("ix_meal_reservations_hotel_id"), "meal_reservations", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_meal_reservations_id"), "meal_reservations", ["id"], unique=False)
    op.create_index(op.f("ix_meal_reservations_meal_date"), "meal_reservations", ["meal_date"], unique=False)
    op.create_index(op.f("ix_meal_reservations_status"), "meal_reservations", ["status"], unique=False)
    op.create_index(op.f("ix_meal_reservations_student_user_id"), "meal_reservations", ["student_user_id"], unique=False)
    op.create_index(op.f("ix_meal_reservations_subscription_id"), "meal_reservations", ["subscription_id"], unique=False)

    op.create_table(
        "meal_cancellations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), nullable=False),
        sa.Column("credit_account_id", sa.Uuid(), nullable=False),
        sa.Column("student_user_id", sa.Uuid(), nullable=False),
        sa.Column("meal_date", sa.Date(), nullable=False),
        sa.Column("meal_type", sa.String(length=48), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("credits_restored", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("credit_transaction_id", sa.Uuid(), nullable=True),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["credit_account_id"], ["credit_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["credit_transaction_id"], ["credit_transactions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("subscription_id", "meal_date", "meal_type", name="uq_meal_cancel_sub_date_type"),
    )
    op.create_index(op.f("ix_meal_cancellations_credit_account_id"), "meal_cancellations", ["credit_account_id"], unique=False)
    op.create_index(op.f("ix_meal_cancellations_hotel_id"), "meal_cancellations", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_meal_cancellations_id"), "meal_cancellations", ["id"], unique=False)
    op.create_index(op.f("ix_meal_cancellations_meal_date"), "meal_cancellations", ["meal_date"], unique=False)
    op.create_index(op.f("ix_meal_cancellations_student_user_id"), "meal_cancellations", ["student_user_id"], unique=False)
    op.create_index(op.f("ix_meal_cancellations_subscription_id"), "meal_cancellations", ["subscription_id"], unique=False)

    op.create_table(
        "hotel_closures",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("closure_date", sa.Date(), nullable=False),
        sa.Column("meal_type", sa.String(length=48), nullable=False, server_default="ALL"),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("hotel_id", "closure_date", "meal_type", name="uq_hotel_closure_date_meal_type"),
    )
    op.create_index(op.f("ix_hotel_closures_closure_date"), "hotel_closures", ["closure_date"], unique=False)
    op.create_index(op.f("ix_hotel_closures_hotel_id"), "hotel_closures", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_hotel_closures_id"), "hotel_closures", ["id"], unique=False)

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in PHASE6_TENANT_TABLES:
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
        for table in PHASE6_TENANT_TABLES:
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    op.drop_index(op.f("ix_hotel_closures_id"), table_name="hotel_closures")
    op.drop_index(op.f("ix_hotel_closures_hotel_id"), table_name="hotel_closures")
    op.drop_index(op.f("ix_hotel_closures_closure_date"), table_name="hotel_closures")
    op.drop_table("hotel_closures")

    op.drop_index(op.f("ix_meal_cancellations_subscription_id"), table_name="meal_cancellations")
    op.drop_index(op.f("ix_meal_cancellations_student_user_id"), table_name="meal_cancellations")
    op.drop_index(op.f("ix_meal_cancellations_meal_date"), table_name="meal_cancellations")
    op.drop_index(op.f("ix_meal_cancellations_id"), table_name="meal_cancellations")
    op.drop_index(op.f("ix_meal_cancellations_hotel_id"), table_name="meal_cancellations")
    op.drop_index(op.f("ix_meal_cancellations_credit_account_id"), table_name="meal_cancellations")
    op.drop_table("meal_cancellations")

    op.drop_index(op.f("ix_meal_reservations_subscription_id"), table_name="meal_reservations")
    op.drop_index(op.f("ix_meal_reservations_student_user_id"), table_name="meal_reservations")
    op.drop_index(op.f("ix_meal_reservations_status"), table_name="meal_reservations")
    op.drop_index(op.f("ix_meal_reservations_meal_date"), table_name="meal_reservations")
    op.drop_index(op.f("ix_meal_reservations_id"), table_name="meal_reservations")
    op.drop_index(op.f("ix_meal_reservations_hotel_id"), table_name="meal_reservations")
    op.drop_index(op.f("ix_meal_reservations_credit_account_id"), table_name="meal_reservations")
    op.drop_table("meal_reservations")

    op.drop_index(op.f("ix_credit_transactions_transaction_type"), table_name="credit_transactions")
    op.drop_index(op.f("ix_credit_transactions_reference_id"), table_name="credit_transactions")
    op.drop_index(op.f("ix_credit_transactions_id"), table_name="credit_transactions")
    op.drop_index(op.f("ix_credit_transactions_hotel_id"), table_name="credit_transactions")
    op.drop_index(op.f("ix_credit_transactions_created_at"), table_name="credit_transactions")
    op.drop_index(op.f("ix_credit_transactions_account_id"), table_name="credit_transactions")
    op.drop_table("credit_transactions")

    op.drop_index(op.f("ix_credit_accounts_subscription_id"), table_name="credit_accounts")
    op.drop_index(op.f("ix_credit_accounts_student_user_id"), table_name="credit_accounts")
    op.drop_index(op.f("ix_credit_accounts_status"), table_name="credit_accounts")
    op.drop_index(op.f("ix_credit_accounts_id"), table_name="credit_accounts")
    op.drop_index(op.f("ix_credit_accounts_hotel_id"), table_name="credit_accounts")
    op.drop_table("credit_accounts")
