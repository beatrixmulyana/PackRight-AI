
import sqlite3
from pathlib import Path

db_path = Path(__file__).resolve().parent / "database.db"

if not db_path.exists():
    raise FileNotFoundError("database.db tidak ditemukan")

conn = sqlite3.connect(db_path)

try:
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("BEGIN IMMEDIATE")

    columns = conn.execute(
        "PRAGMA table_info(counting_events)"
    ).fetchall()

    column_names = [column[1] for column in columns]

    if "session_id" not in column_names:

        conn.execute("""
            ALTER TABLE counting_events
            ADD COLUMN session_id INTEGER
            REFERENCES packing_sessions(session_id)
        """)

        print("Session ID berhasil ditambahkan.")

    else:
        print("Session ID sudah tersedia.")

    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_counting_session
        ON counting_events(session_id)
    """)

    conn.commit()

    # Verifikasi struktur tabel
    columns = conn.execute(
        "PRAGMA table_info(counting_events)"
    ).fetchall()

    print("\n=== COUNTING EVENTS COLUMNS ===")

    for column in columns:
        print(column[1])

    assert "session_id" in [
        column[1] for column in columns
    ]

    print("\nMIGRATION TEST: PASS")

except Exception:
    conn.rollback()
    raise

finally:
    conn.close()
