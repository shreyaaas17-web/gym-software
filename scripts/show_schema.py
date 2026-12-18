import os, psycopg2
from dotenv import load_dotenv
load_dotenv()
c = psycopg2.connect(os.environ["DATABASE_URL"])
cur = c.cursor()
for t in ["users", "gyms", "subscription_tiers", "exercises", "files", "gym_photos", "checkins", "subscriptions", "ratings"]:
    print("\n==", t)
    cur.execute("""select column_name, data_type, udt_name, is_nullable, column_default
                   from information_schema.columns where table_schema='public' and table_name=%s
                   order by ordinal_position""", (t,))
    for name, dtype, udt, nullable, default in cur.fetchall():
        req = "REQUIRED" if nullable == "NO" and default is None else ""
        kind = udt if dtype == "USER-DEFINED" else dtype
        print(f"  {name}: {kind} {req}")
        if dtype == "USER-DEFINED":
            cur.execute("select enumlabel from pg_enum e join pg_type t on t.oid=e.enumtypid where t.typname=%s order by enumsortorder", (udt,))
            print("     values:", [r[0] for r in cur.fetchall()])
c.close()
