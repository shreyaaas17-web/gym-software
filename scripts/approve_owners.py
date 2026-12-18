import os, uuid
from datetime import datetime
import psycopg2
from dotenv import load_dotenv

load_dotenv()
conn = psycopg2.connect(os.environ["DATABASE_URL"])
cur = conn.cursor()
try:
    cur.execute("select user_id from users where email = 'admin@seed.example.com'")
    row = cur.fetchone()
    admin_id = row[0] if row else None
    cur.execute("select user_id from users where email like 'owner%@seed.example.com'")
    owners = [r[0] for r in cur.fetchall()]
    now = datetime.utcnow()
    for o in owners:
        cur.execute("delete from verification_applications where applicant_type='gym_owner' and applicant_id=%s", (o,))
        cur.execute("""insert into verification_applications
                       (application_id, applicant_type, applicant_id, status, submitted_at, reviewed_at, reviewed_by,
                        created_at, updated_at)
                       values (%s,'gym_owner',%s,'approved',%s,%s,%s,%s,%s)""",
                    (str(uuid.uuid4()), o, now, now, admin_id, now, now))
    conn.commit()
    print(f"Approved {len(owners)} seeded gym owners.")
except Exception as e:
    conn.rollback()
    print("FAILED:", e)
finally:
    conn.close()
