import os
import sys
import psycopg2
from dotenv import load_dotenv

load_dotenv()
email = sys.argv[1].strip().lower()
conn = psycopg2.connect(os.getenv("DATABASE_URL"))
cur = conn.cursor()

cur.execute("UPDATE users SET is_admin = TRUE WHERE email = %s;", (email,))
print("Promoted." if cur.rowcount else "No user found with that email.")

conn.commit()
cur.close()
conn.close()