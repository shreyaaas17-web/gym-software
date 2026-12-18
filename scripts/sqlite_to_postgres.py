#!/usr/bin/env python3
"""
Copy all data from the local SQLite file (gym_local.db) into PostgreSQL.

Works with a local Postgres or a hosted one (Neon, Supabase, Render ...).

Usage (run from the project root):

    python scripts/sqlite_to_postgres.py --target "postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require"

Or put the URL in .env as DATABASE_URL and just run:

    python scripts/sqlite_to_postgres.py

Options:
    --source PATH     SQLite file (default: gym_local.db)
    --target URL      Postgres URL (default: DATABASE_URL from .env)
    --truncate        Empty the Postgres tables first (use when re-running)
    --batch N         Rows per insert batch (default: 500)

What it does:
    1. creates every table in Postgres from your SQLAlchemy models (if missing)
    2. copies rows table by table in foreign-key order
    3. fixes the auto-increment counters so new rows get fresh ids
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
from sqlalchemy import create_engine, text, select, inspect

load_dotenv()

from app.core.database import Base, normalize_database_url  # noqa: E402
import app.models  # noqa: E402,F401  (registers every model on Base.metadata)


def main() -> int:
    ap = argparse.ArgumentParser(description="Copy SQLite data into PostgreSQL")
    ap.add_argument("--source", default="gym_local.db")
    ap.add_argument("--target", default=os.getenv("DATABASE_URL"))
    ap.add_argument("--truncate", action="store_true")
    ap.add_argument("--batch", type=int, default=500)
    args = ap.parse_args()

    if not os.path.exists(args.source):
        print(f"❌ SQLite file not found: {args.source}")
        return 1
    if not args.target:
        print("❌ No target. Pass --target or set DATABASE_URL in .env")
        return 1

    target_url = normalize_database_url(args.target)
    if not target_url.startswith("postgresql"):
        print("❌ Target is not PostgreSQL. Check your DATABASE_URL.")
        return 1

    src = create_engine(f"sqlite:///{args.source}")
    dst = create_engine(target_url, pool_pre_ping=True)

    print("=" * 60)
    print(f"📦 Source : {args.source}")
    print(f"🐘 Target : {dst.url.render_as_string(hide_password=True)}")
    print("=" * 60)

    # 1. make sure all tables exist in Postgres
    Base.metadata.create_all(bind=dst)
    print("✅ Tables ready in PostgreSQL")

    src_tables = set(inspect(src).get_table_names())
    tables = [t for t in Base.metadata.sorted_tables if t.name in src_tables]
    skipped = [t.name for t in Base.metadata.sorted_tables if t.name not in src_tables]
    if skipped:
        print(f"ℹ️  Not in SQLite (skipped): {', '.join(skipped)}")

    # 2. optionally empty the target first (reverse FK order)
    if args.truncate:
        with dst.begin() as conn:
            for t in reversed(tables):
                conn.execute(text(f'TRUNCATE TABLE "{t.name}" RESTART IDENTITY CASCADE'))
        print("🧹 Target tables emptied")

    # 3. copy rows
    total = 0
    failed = []
    for t in tables:
        try:
            with src.connect() as s_conn:
                rows = [dict(r._mapping) for r in s_conn.execute(select(t))]
            if not rows:
                print(f"  {t.name:35s} 0 rows")
                continue
            with dst.begin() as d_conn:
                for i in range(0, len(rows), args.batch):
                    d_conn.execute(t.insert(), rows[i : i + args.batch])
            total += len(rows)
            print(f"  {t.name:35s} {len(rows)} rows")
        except Exception as e:  # keep going so one bad table doesn't stop the rest
            failed.append(t.name)
            print(f"  ❌ {t.name}: {str(e).splitlines()[0]}")

    # 4. reset auto-increment counters
    with dst.begin() as conn:
        for t in tables:
            for col in t.primary_key.columns:
                seq = conn.execute(
                    text("SELECT pg_get_serial_sequence(:tbl, :col)"),
                    {"tbl": f'"{t.name}"', "col": col.name},
                ).scalar()
                if seq:
                    conn.execute(
                        text(
                            f"SELECT setval(:seq, COALESCE((SELECT MAX(\"{col.name}\") "
                            f"FROM \"{t.name}\"), 1), "
                            f"(SELECT MAX(\"{col.name}\") FROM \"{t.name}\") IS NOT NULL)"
                        ),
                        {"seq": seq},
                    )
    print("🔢 Id counters updated")

    print("=" * 60)
    print(f"🎉 Done. {total} rows copied.")
    if failed:
        print(f"⚠️  Tables with errors: {', '.join(failed)}")
        print("   Fix the error shown above, then re-run with --truncate.")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
