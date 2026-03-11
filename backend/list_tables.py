
import sqlite3
import os

db_path = os.path.join(os.getcwd(), 'data', 'vault.db')
print(f"DB Path: {db_path}")

if not os.path.exists(db_path):
    print("DB file not found!")
    exit(1)

conn = sqlite3.connect(db_path)
cursor = conn.cursor()
cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
tables = cursor.fetchall()
print("Tables:", tables)
conn.close()
