
import sqlite3

conn = sqlite3.connect("database.db")
cursor = conn.cursor()

cursor.execute("""
    SELECT name
    FROM sqlite_master
    WHERE type = 'table'
    ORDER BY name
""")

tables = cursor.fetchall()

for (table_name,) in tables:
    print(f"\nTABLE: {table_name}")

    cursor.execute(f'PRAGMA table_info("{table_name}")')

    for column in cursor.fetchall():
        print(f"  {column[1]} ({column[2]})")

conn.close()
