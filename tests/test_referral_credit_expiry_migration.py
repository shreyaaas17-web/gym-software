import importlib.util
from datetime import datetime
from pathlib import Path

import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext


MIGRATION_FILE = (
    Path(__file__).resolve().parents[1]
    / "alembic"
    / "versions"
    / "c83d5e1a9b70_add_referral_credit_expiry.py"
)


def load_migration():
    spec = importlib.util.spec_from_file_location("referral_credit_expiry_migration", MIGRATION_FILE)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load referral credit expiry migration.")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def test_additive_referral_expiry_migration_preserves_programs_and_ledger():
    migration = load_migration()
    engine = sa.create_engine("sqlite://")
    metadata = sa.MetaData()
    programs = sa.Table(
        "gym_referral_programs",
        metadata,
        sa.Column("program_id", sa.String, primary_key=True),
        sa.Column("gym_id", sa.String, nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False),
        sa.Column("invitee_discount_type", sa.String(16), nullable=True),
        sa.Column("invitee_discount_value", sa.Integer, nullable=False),
        sa.Column("referrer_credit_paise", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "invitee_discount_type IS NULL OR invitee_discount_type IN ('percentage', 'fixed')",
            name="ck_gym_referral_program_discount_type",
        ),
        sa.CheckConstraint(
            "invitee_discount_value >= 0",
            name="ck_gym_referral_discount_nonnegative",
        ),
        sa.CheckConstraint(
            "referrer_credit_paise >= 0",
            name="ck_gym_referral_credit_nonnegative",
        ),
        sa.CheckConstraint(
            "invitee_discount_type != 'percentage' OR invitee_discount_value <= 10000",
            name="ck_gym_referral_percentage_max",
        ),
    )
    ledger = sa.Table(
        "gym_referral_credit_ledger",
        metadata,
        sa.Column("ledger_id", sa.String, primary_key=True),
        sa.Column("user_id", sa.String, nullable=False),
        sa.Column("gym_id", sa.String, nullable=False),
        sa.Column("attribution_id", sa.String, nullable=True),
        sa.Column("payment_id", sa.String, nullable=True),
        sa.Column("entry_type", sa.String(24), nullable=False),
        sa.Column("amount_delta_paise", sa.Integer, nullable=False),
        sa.Column("idempotency_key", sa.String(160), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "entry_type IN ('earned', 'spent', 'earned_reversed', 'spent_restored', 'late_debit')",
            name="ck_gym_referral_ledger_type",
        ),
        sa.CheckConstraint(
            "amount_delta_paise != 0",
            name="ck_gym_referral_ledger_nonzero",
        ),
    )
    with engine.begin() as connection:
        metadata.create_all(connection)
        connection.execute(
            programs.insert(),
            {
                "program_id": "program-1",
                "gym_id": "gym-1",
                "is_active": True,
                "invitee_discount_type": None,
                "invitee_discount_value": 0,
                "referrer_credit_paise": 2500,
                "created_at": datetime(2026, 1, 1),
                "updated_at": datetime(2026, 1, 1),
            },
        )
        connection.execute(
            ledger.insert(),
            [
                {
                    "ledger_id": "earned-1",
                    "user_id": "member-1",
                    "gym_id": "gym-1",
                    "entry_type": "earned",
                    "amount_delta_paise": 2500,
                    "idempotency_key": "earned-1",
                    "created_at": datetime(2026, 1, 1),
                },
                {
                    "ledger_id": "spent-1",
                    "user_id": "member-1",
                    "gym_id": "gym-1",
                    "entry_type": "spent",
                    "amount_delta_paise": -500,
                    "idempotency_key": "spent-1",
                    "created_at": datetime(2026, 1, 2),
                },
            ],
        )
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()

        assert connection.execute(
            sa.text(
                "SELECT program_id, credit_expiry_days FROM gym_referral_programs"
            )
        ).fetchone() == ("program-1", 90)
        assert connection.execute(
            sa.text(
                "SELECT ledger_id, entry_type, amount_delta_paise, expires_at "
                "FROM gym_referral_credit_ledger ORDER BY ledger_id"
            )
        ).all() == [
            ("earned-1", "earned", 2500, "2026-04-01 00:00:00"),
            ("spent-1", "spent", -500, None),
        ]
    engine.dispose()
