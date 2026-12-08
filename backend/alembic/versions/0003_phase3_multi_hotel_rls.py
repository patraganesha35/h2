"""Phase 3 multi-hotel management, tenant tables, audit logs, and PostgreSQL RLS

Revision ID: 0003_phase3_multi_hotel_rls
Revises: 0002_phase2_auth_and_roles
Create Date: 2026-11-28 19:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0003_phase3_multi_hotel_rls"
down_revision: Union[str, None] = "0002_phase2_auth_and_roles"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_TABLES = [
    "meal_plans",
    "menus",
    "subscriptions",
    "attendance_records",
    "payments",
    "hotel_invitations",
    "audit_logs",
]


def upgrade() -> None:
    op.add_column("hotels", sa.Column("owner_user_id", sa.Uuid(), nullable=True))
    op.add_column("hotels", sa.Column("owner_name", sa.String(length=255), nullable=True))
    op.add_column("hotels", sa.Column("owner_email", sa.String(length=255), nullable=True))
    op.add_column("hotels", sa.Column("owner_phone", sa.String(length=32), nullable=True))
    op.add_column("hotels", sa.Column("phone_number", sa.String(length=32), nullable=True))
    op.add_column("hotels", sa.Column("email", sa.String(length=255), nullable=True))
    op.add_column("hotels", sa.Column("address_line", sa.String(length=500), nullable=True))
    op.add_column("hotels", sa.Column("city", sa.String(length=120), nullable=True))
    op.add_column("hotels", sa.Column("state", sa.String(length=120), nullable=True))
    op.add_column("hotels", sa.Column("pin_code", sa.String(length=20), nullable=True))
    op.add_column("hotels", sa.Column("logo_url", sa.String(length=1024), nullable=True))
    op.add_column("hotels", sa.Column("images", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))
    op.add_column("hotels", sa.Column("operating_hours", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
    op.add_column("hotels", sa.Column("settings", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
    op.add_column(
        "hotels",
        sa.Column(
            "status",
            sa.Enum("PENDING", "APPROVED", "REJECTED", "SUSPENDED", name="hotel_status", native_enum=False, length=32),
            nullable=False,
            server_default="PENDING",
        ),
    )
    op.add_column("hotels", sa.Column("rejection_reason", sa.Text(), nullable=True))
    op.add_column("hotels", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("hotels", sa.Column("approved_by_id", sa.Uuid(), nullable=True))

    op.create_foreign_key("fk_hotels_owner_user_id", "hotels", "users", ["owner_user_id"], ["id"], ondelete="SET NULL")
    op.create_foreign_key("fk_hotels_approved_by_id", "hotels", "users", ["approved_by_id"], ["id"], ondelete="SET NULL")
    op.create_index(op.f("ix_hotels_city"), "hotels", ["city"], unique=False)
    op.create_index(op.f("ix_hotels_owner_user_id"), "hotels", ["owner_user_id"], unique=False)
    op.create_index(op.f("ix_hotels_status"), "hotels", ["status"], unique=False)

    op.create_table(
        "hotel_invitations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("invited_by_id", sa.Uuid(), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("role", sa.Enum("HOTEL_OWNER", "HOTEL_MANAGER", "HOTEL_STAFF", "STUDENT", name="hotel_role", native_enum=False, length=32), nullable=False),
        sa.Column("status", sa.Enum("PENDING", "ACCEPTED", "REVOKED", name="invitation_status", native_enum=False, length=32), nullable=False, server_default="PENDING"),
        sa.Column("accepted_by_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["accepted_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["invited_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_hotel_invitations_email"), "hotel_invitations", ["email"], unique=False)
    op.create_index(op.f("ix_hotel_invitations_hotel_id"), "hotel_invitations", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_hotel_invitations_id"), "hotel_invitations", ["id"], unique=False)

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.String(length=64), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_audit_logs_action"), "audit_logs", ["action"], unique=False)
    op.create_index(op.f("ix_audit_logs_actor_user_id"), "audit_logs", ["actor_user_id"], unique=False)
    op.create_index(op.f("ix_audit_logs_created_at"), "audit_logs", ["created_at"], unique=False)
    op.create_index(op.f("ix_audit_logs_hotel_id"), "audit_logs", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_audit_logs_id"), "audit_logs", ["id"], unique=False)

    op.create_table(
        "meal_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("price_paise", sa.Integer(), nullable=False),
        sa.Column("duration_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("meals_per_day", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_meal_plans_hotel_id"), "meal_plans", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_meal_plans_id"), "meal_plans", ["id"], unique=False)

    op.create_table(
        "menus",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("menu_date", sa.Date(), nullable=False),
        sa.Column("meal_type", sa.String(length=32), nullable=False),
        sa.Column("items_summary", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_menus_hotel_id"), "menus", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_menus_id"), "menus", ["id"], unique=False)
    op.create_index(op.f("ix_menus_menu_date"), "menus", ["menu_date"], unique=False)

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("student_user_id", sa.Uuid(), nullable=False),
        sa.Column("meal_plan_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.Column("meals_remaining", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["meal_plan_id"], ["meal_plans.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_subscriptions_hotel_id"), "subscriptions", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_subscriptions_id"), "subscriptions", ["id"], unique=False)
    op.create_index(op.f("ix_subscriptions_student_user_id"), "subscriptions", ["student_user_id"], unique=False)

    op.create_table(
        "attendance_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), nullable=False),
        sa.Column("student_user_id", sa.Uuid(), nullable=False),
        sa.Column("meal_type", sa.String(length=32), nullable=False),
        sa.Column("scanned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_attendance_records_hotel_id"), "attendance_records", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_attendance_records_id"), "attendance_records", ["id"], unique=False)
    op.create_index(op.f("ix_attendance_records_scanned_at"), "attendance_records", ["scanned_at"], unique=False)
    op.create_index(op.f("ix_attendance_records_student_user_id"), "attendance_records", ["student_user_id"], unique=False)

    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), nullable=True),
        sa.Column("student_user_id", sa.Uuid(), nullable=True),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="INR"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PAID"),
        sa.Column("reference", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_payments_created_at"), "payments", ["created_at"], unique=False)
    op.create_index(op.f("ix_payments_hotel_id"), "payments", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_payments_id"), "payments", ["id"], unique=False)

    # PostgreSQL Row-Level Security (RLS) policies for strict tenant isolation
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in TENANT_TABLES:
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

        op.execute("ALTER TABLE hotel_memberships ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE hotel_memberships FORCE ROW LEVEL SECURITY")
        op.execute(
            """
            CREATE POLICY tenant_isolation_hotel_memberships ON hotel_memberships
            USING (
                current_setting('app.bypass_rls', true) = 'on'
                OR hotel_id = NULLIF(current_setting('app.current_hotel_id', true), '')::uuid
                OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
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
        op.execute("DROP POLICY IF EXISTS tenant_isolation_hotel_memberships ON hotel_memberships")
        op.execute("ALTER TABLE hotel_memberships DISABLE ROW LEVEL SECURITY")
        for table in TENANT_TABLES:
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table}")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    op.drop_index(op.f("ix_payments_id"), table_name="payments")
    op.drop_index(op.f("ix_payments_hotel_id"), table_name="payments")
    op.drop_index(op.f("ix_payments_created_at"), table_name="payments")
    op.drop_table("payments")

    op.drop_index(op.f("ix_attendance_records_student_user_id"), table_name="attendance_records")
    op.drop_index(op.f("ix_attendance_records_scanned_at"), table_name="attendance_records")
    op.drop_index(op.f("ix_attendance_records_id"), table_name="attendance_records")
    op.drop_index(op.f("ix_attendance_records_hotel_id"), table_name="attendance_records")
    op.drop_table("attendance_records")

    op.drop_index(op.f("ix_subscriptions_student_user_id"), table_name="subscriptions")
    op.drop_index(op.f("ix_subscriptions_id"), table_name="subscriptions")
    op.drop_index(op.f("ix_subscriptions_hotel_id"), table_name="subscriptions")
    op.drop_table("subscriptions")

    op.drop_index(op.f("ix_menus_menu_date"), table_name="menus")
    op.drop_index(op.f("ix_menus_id"), table_name="menus")
    op.drop_index(op.f("ix_menus_hotel_id"), table_name="menus")
    op.drop_table("menus")

    op.drop_index(op.f("ix_meal_plans_id"), table_name="meal_plans")
    op.drop_index(op.f("ix_meal_plans_hotel_id"), table_name="meal_plans")
    op.drop_table("meal_plans")

    op.drop_index(op.f("ix_audit_logs_id"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_hotel_id"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_created_at"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_actor_user_id"), table_name="audit_logs")
    op.drop_index(op.f("ix_audit_logs_action"), table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index(op.f("ix_hotel_invitations_id"), table_name="hotel_invitations")
    op.drop_index(op.f("ix_hotel_invitations_hotel_id"), table_name="hotel_invitations")
    op.drop_index(op.f("ix_hotel_invitations_email"), table_name="hotel_invitations")
    op.drop_table("hotel_invitations")

    op.drop_index(op.f("ix_hotels_status"), table_name="hotels")
    op.drop_index(op.f("ix_hotels_owner_user_id"), table_name="hotels")
    op.drop_index(op.f("ix_hotels_city"), table_name="hotels")
    op.drop_constraint("fk_hotels_approved_by_id", "hotels", type_="foreignkey")
    op.drop_constraint("fk_hotels_owner_user_id", "hotels", type_="foreignkey")
    for col in [
        "approved_by_id",
        "approved_at",
        "rejection_reason",
        "status",
        "settings",
        "operating_hours",
        "images",
        "logo_url",
        "pin_code",
        "state",
        "city",
        "address_line",
        "email",
        "phone_number",
        "owner_phone",
        "owner_email",
        "owner_name",
        "owner_user_id",
    ]:
        op.drop_column("hotels", col)
