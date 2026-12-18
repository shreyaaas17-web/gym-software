import os, psycopg
from dotenv import load_dotenv
load_dotenv()
c = psycopg.connect(os.environ["DATABASE_URL"])
cur = c.cursor()
cur.execute("select column_name from information_schema.columns where table_name='users' order by ordinal_position")
print("columns:", [r[0] for r in cur.fetchall()])
cur.execute("select count(*) from users")
print("rows:", cur.fetchone()[0])
cur.execute("select * from users limit 3")
print(cur.fetchall())
c.close()
