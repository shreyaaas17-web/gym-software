import os

import psycopg


LEGACY_TABLES = (
    """
    CREATE TABLE gym_plans (
        plan_id VARCHAR PRIMARY KEY,
        gym_id VARCHAR NOT NULL REFERENCES gyms(gym_id) ON DELETE CASCADE,
        name VARCHAR NOT NULL,
        price_monthly NUMERIC(12, 2) NOT NULL,
        duration_days INTEGER NOT NULL,
        features JSON,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMP NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE gym_memberships (
        membership_id VARCHAR PRIMARY KEY,
        user_id VARCHAR NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
        gym_id VARCHAR NOT NULL REFERENCES gyms(gym_id) ON DELETE CASCADE,
        plan_id VARCHAR REFERENCES gym_plans(plan_id) ON DELETE SET NULL,
        plan_name VARCHAR NOT NULL,
        amount_paid NUMERIC(12, 2) NOT NULL DEFAULT 0,
        payment_method VARCHAR,
        payment_id VARCHAR,
        status VARCHAR NOT NULL DEFAULT 'active',
        starts_at TIMESTAMP NOT NULL,
        ends_at TIMESTAMP NOT NULL,
        created_at TIMESTAMP NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE gym_approvals (
        approval_id VARCHAR PRIMARY KEY,
        gym_id VARCHAR NOT NULL REFERENCES gyms(gym_id) ON DELETE CASCADE,
        decision VARCHAR NOT NULL,
        reason TEXT,
        decided_by VARCHAR REFERENCES users(user_id) ON DELETE SET NULL,
        decided_at TIMESTAMP NOT NULL DEFAULT now()
    )
    """,
)


def main():
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        with connection.cursor() as cursor:
            for statement in LEGACY_TABLES:
                cursor.execute(statement)


if __name__ == "__main__":
    main()
