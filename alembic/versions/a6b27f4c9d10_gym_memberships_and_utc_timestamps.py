"""Move gym-flow tables into Alembic and standardize UTC timestamps.

Revision ID: a6b27f4c9d10
Revises: c4e8f2a9b1d6
Create Date: 2026-12-18
"""
from alembic import op
import sqlalchemy as sa


revision = "a6b27f4c9d10"
down_revision = "c4e8f2a9b1d6"
branch_labels = None
depends_on = None


def _table_names(bind):
    return set(sa.inspect(bind).get_table_names())


def _ensure_column(table_name, column):
    inspector = sa.inspect(op.get_bind())
    columns = {item["name"] for item in inspector.get_columns(table_name)}
    if column.name not in columns:
        op.add_column(table_name, column)


def _ensure_check(table_name, name, condition):
    inspector = sa.inspect(op.get_bind())
    constraints = {item["name"] for item in inspector.get_check_constraints(table_name)}
    if name not in constraints:
        op.create_check_constraint(name, table_name, condition)


def _ensure_index(table_name, name, columns):
    inspector = sa.inspect(op.get_bind())
    indexes = {item["name"] for item in inspector.get_indexes(table_name)}
    if name not in indexes:
        op.create_index(name, table_name, columns, unique=False)


def _create_gym_plans():
    op.create_table(
        "gym_plans",
        sa.Column("plan_id", sa.String(), nullable=False),
        sa.Column("gym_id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("price_monthly", sa.DECIMAL(12, 2), nullable=False),
        sa.Column("duration_days", sa.Integer(), nullable=False),
        sa.Column("features", sa.JSON(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("price_monthly >= 0", name="ck_gym_plans_price_nonnegative"),
        sa.CheckConstraint("duration_days > 0", name="ck_gym_plans_duration_positive"),
        sa.ForeignKeyConstraint(["gym_id"], ["gyms.gym_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("plan_id"),
    )


def _create_gym_memberships():
    op.create_table(
        "gym_memberships",
        sa.Column("membership_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("gym_id", sa.String(), nullable=False),
        sa.Column("plan_id", sa.String(), nullable=True),
        sa.Column("plan_name", sa.String(), nullable=False),
        sa.Column("amount_paid", sa.DECIMAL(12, 2), server_default="0", nullable=False),
        sa.Column("payment_method", sa.String(), nullable=True),
        sa.Column("payment_id", sa.String(), nullable=True),
        sa.Column("status", sa.String(), server_default="active", nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("amount_paid >= 0", name="ck_gym_memberships_amount_nonnegative"),
        sa.CheckConstraint("ends_at > starts_at", name="ck_gym_memberships_period_valid"),
        sa.CheckConstraint("status IN ('active', 'cancelled')", name="ck_gym_memberships_status"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["gym_id"], ["gyms.gym_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["plan_id"], ["gym_plans.plan_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("membership_id"),
    )


def _create_gym_approvals():
    op.create_table(
        "gym_approvals",
        sa.Column("approval_id", sa.String(), nullable=False),
        sa.Column("gym_id", sa.String(), nullable=False),
        sa.Column("decision", sa.String(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("decided_by", sa.String(), nullable=True),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "decision IN ('approved', 'rejected', 'resubmitted')",
            name="ck_gym_approvals_decision",
        ),
        sa.ForeignKeyConstraint(["gym_id"], ["gyms.gym_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["decided_by"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("approval_id"),
    )


def _ensure_existing_gym_flow_tables():
    tables = _table_names(op.get_bind())
    if "gym_plans" not in tables:
        _create_gym_plans()
    else:
        _ensure_column("gym_plans", sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False))
        _ensure_column(
            "gym_plans",
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        _ensure_column(
            "gym_plans",
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        _ensure_column("gym_plans", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        _ensure_check("gym_plans", "ck_gym_plans_price_nonnegative", "price_monthly >= 0")
        _ensure_check("gym_plans", "ck_gym_plans_duration_positive", "duration_days > 0")

    tables = _table_names(op.get_bind())
    if "gym_memberships" not in tables:
        _create_gym_memberships()
    else:
        _ensure_column(
            "gym_memberships",
            sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        )
        _ensure_column(
            "gym_memberships",
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        _ensure_column(
            "gym_memberships",
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        _ensure_column("gym_memberships", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        _ensure_check(
            "gym_memberships",
            "ck_gym_memberships_amount_nonnegative",
            "amount_paid >= 0",
        )
        _ensure_check("gym_memberships", "ck_gym_memberships_period_valid", "ends_at > starts_at")
        _ensure_check(
            "gym_memberships",
            "ck_gym_memberships_status",
            "status IN ('active', 'cancelled')",
        )

    tables = _table_names(op.get_bind())
    if "gym_approvals" not in tables:
        _create_gym_approvals()
    else:
        _ensure_column(
            "gym_approvals",
            sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
        )
        _ensure_column(
            "gym_approvals",
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        _ensure_column(
            "gym_approvals",
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        _ensure_column("gym_approvals", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        _ensure_check(
            "gym_approvals",
            "ck_gym_approvals_decision",
            "decision IN ('approved', 'rejected', 'resubmitted')",
        )
        foreign_keys = sa.inspect(op.get_bind()).get_foreign_keys("gym_approvals")
        if not any(item.get("constrained_columns") == ["decided_by"] for item in foreign_keys):
            op.create_foreign_key(
                "fk_gym_approvals_decided_by_users",
                "gym_approvals",
                "users",
                ["decided_by"],
                ["user_id"],
                ondelete="SET NULL",
            )

    _ensure_index("gym_plans", "ix_gym_plans_gym_id", ["gym_id"])
    _ensure_index("gym_memberships", "ix_gym_memberships_user_id", ["user_id"])
    _ensure_index("gym_memberships", "ix_gym_memberships_gym_id", ["gym_id"])
    _ensure_index("gym_approvals", "ix_gym_approvals_gym_id", ["gym_id"])


def _ensure_demo_flags():
    demo_tables = (
        "users",
        "gyms",
        "gym_photos",
        "files",
        "subscription_tiers",
        "subscriptions",
        "payments",
        "exercises",
        "checkins",
        "ratings",
        "user_favorite_gyms",
        "verification_applications",
        "gym_plans",
        "gym_memberships",
        "gym_approvals",
    )
    existing_tables = _table_names(op.get_bind())
    for table_name in demo_tables:
        if table_name in existing_tables:
            _ensure_column(
                table_name,
                sa.Column("is_demo", sa.Boolean(), server_default=sa.false(), nullable=False),
            )

    bind = op.get_bind()
    if "users" in existing_tables:
        bind.execute(sa.text("UPDATE users SET is_demo = TRUE WHERE email LIKE '%@seed.example.com'"))
    if "gyms" in existing_tables:
        bind.execute(sa.text("UPDATE gyms SET is_demo = TRUE WHERE contact_email LIKE '%@seed.example.com'"))
    if "subscription_tiers" in existing_tables:
        bind.execute(sa.text("UPDATE subscription_tiers SET is_demo = TRUE WHERE substr(tier_id, 1, 5) = 'seed_'"))
    if "exercises" in existing_tables:
        bind.execute(sa.text("UPDATE exercises SET is_demo = TRUE WHERE substr(exercise_id, 1, 8) = 'seed_ex_'"))
    if "subscriptions" in existing_tables:
        bind.execute(sa.text(
            "UPDATE subscriptions SET is_demo = TRUE "
            "WHERE user_id IN (SELECT user_id FROM users WHERE is_demo = TRUE)"
        ))
    if "payments" in existing_tables:
        bind.execute(sa.text("UPDATE payments SET is_demo = TRUE WHERE provider = 'demo'"))
    if "checkins" in existing_tables:
        bind.execute(sa.text(
            "UPDATE checkins SET is_demo = TRUE "
            "WHERE user_id IN (SELECT user_id FROM users WHERE is_demo = TRUE) "
            "OR gym_id IN (SELECT gym_id FROM gyms WHERE is_demo = TRUE)"
        ))
    if "ratings" in existing_tables:
        bind.execute(sa.text(
            "UPDATE ratings SET is_demo = TRUE "
            "WHERE user_id IN (SELECT user_id FROM users WHERE is_demo = TRUE) "
            "OR target_id IN (SELECT gym_id FROM gyms WHERE is_demo = TRUE)"
        ))
    if "user_favorite_gyms" in existing_tables:
        bind.execute(sa.text(
            "UPDATE user_favorite_gyms SET is_demo = TRUE "
            "WHERE user_id IN (SELECT user_id FROM users WHERE is_demo = TRUE) "
            "OR gym_id IN (SELECT gym_id FROM gyms WHERE is_demo = TRUE)"
        ))
    if "files" in existing_tables:
        bind.execute(sa.text(
            "UPDATE files SET is_demo = TRUE "
            "WHERE owner_id IN (SELECT user_id FROM users WHERE is_demo = TRUE) "
            "OR owner_id IN (SELECT gym_id FROM gyms WHERE is_demo = TRUE)"
        ))
    if "gym_photos" in existing_tables:
        bind.execute(sa.text(
            "UPDATE gym_photos SET is_demo = TRUE "
            "WHERE gym_id IN (SELECT gym_id FROM gyms WHERE is_demo = TRUE)"
        ))
    if "verification_applications" in existing_tables:
        bind.execute(sa.text(
            "UPDATE verification_applications SET is_demo = TRUE "
            "WHERE applicant_id IN (SELECT user_id FROM users WHERE is_demo = TRUE)"
        ))
    for table_name, expression in (
        ("gym_plans", "gym_id IN (SELECT gym_id FROM gyms WHERE is_demo = TRUE)"),
        ("gym_memberships", "user_id IN (SELECT user_id FROM users WHERE is_demo = TRUE) "
         "OR gym_id IN (SELECT gym_id FROM gyms WHERE is_demo = TRUE)"),
        ("gym_approvals", "gym_id IN (SELECT gym_id FROM gyms WHERE is_demo = TRUE)"),
    ):
        if table_name in existing_tables:
            bind.execute(sa.text(f"UPDATE {table_name} SET is_demo = TRUE WHERE {expression}"))


def _upgrade_timestamp_columns():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    inspector = sa.inspect(bind)
    for table_name in inspector.get_table_names():
        for column in inspector.get_columns(table_name):
            column_type = column["type"]
            if isinstance(column_type, sa.DateTime) and not column_type.timezone:
                escaped_column = column["name"].replace('"', '""')
                op.alter_column(
                    table_name,
                    column["name"],
                    existing_type=sa.DateTime(timezone=False),
                    type_=sa.DateTime(timezone=True),
                    postgresql_using=f'"{escaped_column}" AT TIME ZONE \'UTC\'',
                )


def upgrade():
    _ensure_existing_gym_flow_tables()
    _ensure_demo_flags()
    _upgrade_timestamp_columns()


def downgrade():
    # Keep data created before this migration; rollback only reverts timestamp types.
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    inspector = sa.inspect(bind)
    for table_name in inspector.get_table_names():
        for column in inspector.get_columns(table_name):
            column_type = column["type"]
            if isinstance(column_type, sa.DateTime) and column_type.timezone:
                escaped_column = column["name"].replace('"', '""')
                op.alter_column(
                    table_name,
                    column["name"],
                    existing_type=sa.DateTime(timezone=True),
                    type_=sa.DateTime(timezone=False),
                    postgresql_using=f'"{escaped_column}" AT TIME ZONE \'UTC\'',
                )
