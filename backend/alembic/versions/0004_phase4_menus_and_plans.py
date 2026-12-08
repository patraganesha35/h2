"""Phase 4 food items, meal types, menus with snapshots, meal plans, and meal selections

Revision ID: 0004_phase4_menus_and_plans
Revises: 0003_phase3_multi_hotel_rls
Create Date: 2026-11-29 18:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0004_phase4_menus_and_plans"
down_revision: Union[str, None] = "0003_phase3_multi_hotel_rls"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_TENANT_TABLES = [
    "meal_types",
    "food_items",
    "menu_items",
    "meal_selections",
]


def upgrade() -> None:
    op.create_table(
        "meal_types",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=48), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("default_start_time", sa.String(length=8), nullable=True),
        sa.Column("default_end_time", sa.String(length=8), nullable=True),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("hotel_id", "code", name="uq_meal_types_hotel_code"),
    )
    op.create_index(op.f("ix_meal_types_hotel_id"), "meal_types", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_meal_types_id"), "meal_types", ["id"], unique=False)

    op.create_table(
        "food_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("image_url", sa.String(length=1024), nullable=True),
        sa.Column("price_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_vegetarian", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("availability_notes", sa.String(length=255), nullable=True),
        sa.Column("available_meal_types", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_food_items_hotel_id"), "food_items", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_food_items_id"), "food_items", ["id"], unique=False)
    op.create_index(op.f("ix_food_items_is_archived"), "food_items", ["is_archived"], unique=False)

    op.add_column(
        "meal_plans",
        sa.Column(
            "plan_type",
            sa.Enum("WEEKLY", "MONTHLY", "CUSTOM", name="plan_type", native_enum=False, length=32),
            nullable=False,
            server_default="MONTHLY",
        ),
    )
    op.add_column(
        "meal_plans",
        sa.Column(
            "billing_model",
            sa.Enum("FIXED_CREDIT", "CALENDAR_BASED", name="billing_model", native_enum=False, length=32),
            nullable=False,
            server_default="FIXED_CREDIT",
        ),
    )
    op.add_column(
        "meal_plans",
        sa.Column("included_meal_types", sa.JSON(), nullable=False, server_default=sa.text("'[\"LUNCH\",\"DINNER\"]'")),
    )
    op.add_column("meal_plans", sa.Column("included_credits", sa.Integer(), nullable=True, server_default="60"))
    op.add_column(
        "meal_plans",
        sa.Column(
            "eligible_days",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[\"monday\",\"tuesday\",\"wednesday\",\"thursday\",\"friday\",\"saturday\",\"sunday\"]'"),
        ),
    )
    op.add_column(
        "meal_plans",
        sa.Column(
            "credit_expiry_policy",
            sa.Enum("EXPIRE_ON_END", "EXPIRE_AFTER_GRACE_DAYS", "CARRY_FORWARD_LIMITED", name="credit_expiry_policy", native_enum=False, length=32),
            nullable=False,
            server_default="EXPIRE_ON_END",
        ),
    )
    op.add_column("meal_plans", sa.Column("credit_grace_days", sa.Integer(), nullable=False, server_default="0"))
    op.add_column(
        "meal_plans",
        sa.Column(
            "rollover_policy",
            sa.Enum("NO_ROLLOVER", "PARTIAL_ROLLOVER", "FULL_ROLLOVER", name="rollover_policy", native_enum=False, length=32),
            nullable=False,
            server_default="NO_ROLLOVER",
        ),
    )
    op.add_column("meal_plans", sa.Column("max_rollover_credits", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("meal_plans", sa.Column("cancellation_deadline_hours", sa.Integer(), nullable=False, server_default="4"))
    op.add_column(
        "meal_plans",
        sa.Column(
            "meal_selection_policy",
            sa.Enum("DAILY_SELECTION", "WEEKLY_SELECTION", "FIXED_HOTEL_MENU", "HYBRID_SELECTION", name="meal_selection_policy", native_enum=False, length=32),
            nullable=False,
            server_default="DAILY_SELECTION",
        ),
    )

    op.alter_column("menus", "meal_type", existing_type=sa.String(length=32), type_=sa.String(length=48))
    op.add_column("menus", sa.Column("meal_type_id", sa.Uuid(), nullable=True))
    op.add_column("menus", sa.Column("title", sa.String(length=150), nullable=True))
    op.add_column("menus", sa.Column("notes", sa.Text(), nullable=True))
    op.add_column("menus", sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.text("true")))
    op.add_column("menus", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("menus", sa.Column("selection_deadline", sa.DateTime(timezone=True), nullable=True))
    op.add_column("menus", sa.Column("customization_config", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
    op.create_foreign_key("fk_menus_meal_type_id", "menus", "meal_types", ["meal_type_id"], ["id"], ondelete="SET NULL")
    op.create_unique_constraint("uq_menus_hotel_date_meal_type", "menus", ["hotel_id", "menu_date", "meal_type"])

    op.create_table(
        "menu_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("menu_id", sa.Uuid(), nullable=False),
        sa.Column("food_item_id", sa.Uuid(), nullable=True),
        sa.Column("item_name", sa.String(length=150), nullable=False),
        sa.Column("item_description", sa.Text(), nullable=True),
        sa.Column("price_paise", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_vegetarian", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("image_url", sa.String(length=1024), nullable=True),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("max_portions", sa.Integer(), nullable=True),
        sa.Column("portions_remaining", sa.Integer(), nullable=True),
        sa.Column("customization_options", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["food_item_id"], ["food_items.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["menu_id"], ["menus.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_menu_items_hotel_id"), "menu_items", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_menu_items_id"), "menu_items", ["id"], unique=False)
    op.create_index(op.f("ix_menu_items_menu_id"), "menu_items", ["menu_id"], unique=False)

    op.create_table(
        "meal_selections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hotel_id", sa.Uuid(), nullable=False),
        sa.Column("student_user_id", sa.Uuid(), nullable=False),
        sa.Column("subscription_id", sa.Uuid(), nullable=True),
        sa.Column("menu_id", sa.Uuid(), nullable=False),
        sa.Column("menu_item_id", sa.Uuid(), nullable=True),
        sa.Column("selection_date", sa.Date(), nullable=False),
        sa.Column("meal_type", sa.String(length=48), nullable=False),
        sa.Column(
            "selection_mode",
            sa.Enum("DAILY_SELECTION", "WEEKLY_SELECTION", "FIXED_HOTEL_MENU", "HYBRID_SELECTION", name="meal_selection_policy", native_enum=False, length=32),
            nullable=False,
            server_default="DAILY_SELECTION",
        ),
        sa.Column("selected_customizations", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column(
            "status",
            sa.Enum("SELECTED", "CANCELLED", name="meal_selection_status", native_enum=False, length=32),
            nullable=False,
            server_default="SELECTED",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["hotel_id"], ["hotels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["menu_id"], ["menus.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["menu_item_id"], ["menu_items.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["student_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_meal_selections_hotel_id"), "meal_selections", ["hotel_id"], unique=False)
    op.create_index(op.f("ix_meal_selections_id"), "meal_selections", ["id"], unique=False)
    op.create_index(op.f("ix_meal_selections_menu_id"), "meal_selections", ["menu_id"], unique=False)
    op.create_index(op.f("ix_meal_selections_selection_date"), "meal_selections", ["selection_date"], unique=False)
    op.create_index(op.f("ix_meal_selections_student_user_id"), "meal_selections", ["student_user_id"], unique=False)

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

    op.drop_index(op.f("ix_meal_selections_student_user_id"), table_name="meal_selections")
    op.drop_index(op.f("ix_meal_selections_selection_date"), table_name="meal_selections")
    op.drop_index(op.f("ix_meal_selections_menu_id"), table_name="meal_selections")
    op.drop_index(op.f("ix_meal_selections_id"), table_name="meal_selections")
    op.drop_index(op.f("ix_meal_selections_hotel_id"), table_name="meal_selections")
    op.drop_table("meal_selections")

    op.drop_index(op.f("ix_menu_items_menu_id"), table_name="menu_items")
    op.drop_index(op.f("ix_menu_items_id"), table_name="menu_items")
    op.drop_index(op.f("ix_menu_items_hotel_id"), table_name="menu_items")
    op.drop_table("menu_items")

    op.drop_constraint("uq_menus_hotel_date_meal_type", "menus", type_="unique")
    op.drop_constraint("fk_menus_meal_type_id", "menus", type_="foreignkey")
    for col in [
        "customization_config",
        "selection_deadline",
        "published_at",
        "is_published",
        "notes",
        "title",
        "meal_type_id",
    ]:
        op.drop_column("menus", col)
    op.alter_column("menus", "meal_type", existing_type=sa.String(length=48), type_=sa.String(length=32))

    for col in [
        "meal_selection_policy",
        "cancellation_deadline_hours",
        "max_rollover_credits",
        "rollover_policy",
        "credit_grace_days",
        "credit_expiry_policy",
        "eligible_days",
        "included_credits",
        "included_meal_types",
        "billing_model",
        "plan_type",
    ]:
        op.drop_column("meal_plans", col)

    op.drop_index(op.f("ix_food_items_is_archived"), table_name="food_items")
    op.drop_index(op.f("ix_food_items_id"), table_name="food_items")
    op.drop_index(op.f("ix_food_items_hotel_id"), table_name="food_items")
    op.drop_table("food_items")

    op.drop_index(op.f("ix_meal_types_id"), table_name="meal_types")
    op.drop_index(op.f("ix_meal_types_hotel_id"), table_name="meal_types")
    op.drop_table("meal_types")
