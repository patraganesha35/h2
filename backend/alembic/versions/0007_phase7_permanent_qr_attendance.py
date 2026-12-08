"""Phase 7 permanent hotel QR codes, meal service attendance gates, and atomic attendance extensions

Revision ID: 0007_phase7_permanent_qr_attendance
Revises: 0006_phase6_credit_cancellation
Create Date: 2026-11-30 21:35:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0007_phase7_permanent_qr_attendance"
down_revision: Union[str, None] = "0006_phase6_credit_cancellation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PHASE7_TENANT_TABLES = [
    "hotel_qr_codes",
    "meal_service_controls",
]


def upgrade() -> None:
    op.create_table(
        "hotel_qr_codes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("qr_token", sa.String(length=96), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("revocation_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["revoked_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("qr_token"),
    )
    op.create_index(op.f("ix_hotel_qr_codes_hotel_id"), "hotel_qr_codes", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_hotel_qr_codes_id"), "hotel_qr_codes", ["id"], unique=False)
    op.create_index(op.f("ix_hotel_qr_codes_is_active"), "hotel_qr_codes", ["is_active"], unique=False)
    op.create_index(op.f("ix_hotel_qr_codes_qr_token"), "hotel_qr_codes", ["qr_token"], unique=True)
    op.create_index(
        "uq_hotel_qr_one_active",
        "hotel_qr_codes",
        ["hotel_id"],
        unique=True,
        sqlite_where=sa.text("is_active = 1"),
        postgresql_where=sa.text("is_active IS TRUE"),
    )

    op.create_table(
        "meal_service_controls",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("service_date", sa.Date(), nullable=False),
        sa.Column("meal_type", sa.String(length=48), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("hotel_id", "service_date", "meal_type", name="uq_service_control_hotel_date_meal"),
    )
    op.create_index(op.f("ix_meal_service_controls_hotel_id"), "meal_service_controls", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_meal_service_controls_id"), "meal_service_controls", ["id"], unique=False)
    op.create_index(op.f("ix_meal_service_controls_service_date"), "meal_service_controls", ["service_date"], unique=False)

    op.add_column("attendance_records", sa.Column("service_date", sa.Date(), nullable=False, server_default=sa.func.current_date()))
    op.add_column("attendance_records", sa.Column("qr_code_id", sa.Uuid(), nullable=True))
    op.add_column("attendance_records", sa.Column("credit_transaction_id", sa.Uuid(), nullable=True))
    op.add_column("attendance_records", sa.Column("idempotency_key", sa.String(length=128), nullable=True))
    op.add_column("attendance_records", sa.Column("status", sa.String(length=32), nullable=False, server_default="CHECKED_IN"))
    op.create_index(op.f("ix_attendance_records_service_date"), "attendance_records", ["service_date"], unique=False)
    op.create_index(op.f("ix_attendance_records_subscription_id"), "attendance_records", ["subscription_id"], unique=False)
    op.create_foreign_key("fk_attendance_qr_code", "attendance_records", "hotel_qr_codes", ["qr_code_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_attendance_credit_tx", "attendance_records", "credit_transactions", ["credit_transaction_id"], ["id"], ondelete="SET NULL")
    op.create_unique_constraint("uq_attendance_sub_date_meal", "attendance_records", ["subscription_id", "service_date", "meal_type"])
    op.create_unique_constraint("uq_attendance_student_idempotency", "attendance_records", ["student_user_id", "idempotency_key"])

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in PHASE7_TENANT_TABLES:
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
        for table in PHASE7_TENANT_TABLES:
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    op.drop_constraint("uq_attendance_student_idempotency", "attendance_records", type_="unique")
    op.drop_constraint("uq_attendance_sub_date_meal", "attendance_records", type_="unique")
    op.drop_constraint("fk_attendance_credit_tx", "attendance_records", type_="foreignkey")
    op.drop_constraint("fk_attendance_qr_code", "attendance_records", type_="foreignkey")
    op.drop_index(op.f("ix_attendance_records_subscription_id"), table_name="attendance_records")
    op.drop_index(op.f("ix_attendance_records_service_date"), table_name="attendance_records")
    for col in ["status", "idempotency_key", "credit_transaction_id", "qr_code_id", "service_date"]:
        op.drop_column("attendance_records", col)

    op.drop_index(op.f("ix_meal_service_controls_service_date"), table_name="meal_service_controls")
    op.drop_index(op.f("ix_meal_service_controls_id"), table_name="meal_service_controls")
    op.drop_index(op.f("ix_meal_service_controls_hotel_id"), table_name="meal_service_controls")
    op.drop_table("meal_service_controls")

    op.drop_index("uq_hotel_qr_one_active", table_name="hotel_qr_codes")
    op.drop_index(op.f("ix_hotel_qr_codes_qr_token"), table_name="hotel_qr_codes")
    op.drop_index(op.f("ix_hotel_qr_codes_is_active"), table_name="hotel_qr_codes")
    op.drop_index(op.f("ix_hotel_qr_codes_id"), table_name="hotel_qr_codes")
    op.drop_index(op.f("ix_hotel_qr_codes_hotel_id"), table_name="hotel_qr_codes")
    op.drop_table("hotel_qr_codes")
