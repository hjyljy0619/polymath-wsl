import sqlite3
import os

db_path = 'c:/Polymath/backend/vault/polymath.db'
conn = sqlite3.connect(db_path)
c = conn.cursor()

# Check existing columns
c.execute('PRAGMA table_info(outcomes)')
cols = [r[1] for r in c.fetchall()]

# Add missing columns
if 'status' not in cols:
    c.execute("ALTER TABLE outcomes ADD COLUMN status TEXT DEFAULT 'PENDING'")
    print("Added status column")

if 'target_date' not in cols:
    c.execute("ALTER TABLE outcomes ADD COLUMN target_date TEXT")
    print("Added target_date column")

if 'eval_period' not in cols:
    c.execute("ALTER TABLE outcomes ADD COLUMN eval_period INTEGER")
    print("Added eval_period column")

conn.commit()
conn.close()
print("Migration completed successfully.")
