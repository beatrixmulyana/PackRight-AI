
import sqlite3

conn = sqlite3.connect("database.db")
cursor = conn.cursor()

# Tabel untuk menyimpan jumlah produk aktual
cursor.execute("""
CREATE TABLE IF NOT EXISTS packing_counts (
    order_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    actual_quantity INTEGER NOT NULL DEFAULT 0
        CHECK (actual_quantity >= 0),

    PRIMARY KEY (order_id, product_id),

    FOREIGN KEY (order_id)
        REFERENCES orders(order_id),

    FOREIGN KEY (product_id)
        REFERENCES MsProduct(ProductID)
)
""")

# Tabel untuk menyimpan riwayat IN/OUT
cursor.execute("""
CREATE TABLE IF NOT EXISTS counting_events (
    event_id TEXT PRIMARY KEY,
    session_id INTEGER REFERENCES packing_sessions(session_id),
    order_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    event_type TEXT NOT NULL
        CHECK (event_type IN ('IN', 'OUT')),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (order_id)
        REFERENCES orders(order_id),

    FOREIGN KEY (product_id)
        REFERENCES MsProduct(ProductID)
)
""")



# Menyimpan jumlah produk yang tidak dipesan
cursor.execute("""
CREATE TABLE IF NOT EXISTS wrong_item_counts (
    order_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    actual_quantity INTEGER NOT NULL DEFAULT 0
        CHECK (actual_quantity >= 0),

    PRIMARY KEY (order_id, product_id),

    FOREIGN KEY (order_id)
        REFERENCES orders(order_id),

    FOREIGN KEY (product_id)
        REFERENCES MsProduct(ProductID)
)
""")


# Tabel untuk menyimpan sesi packing
cursor.execute("""
CREATE TABLE IF NOT EXISTS packing_sessions (
    session_id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    started_at TEXT DEFAULT CURRENT_TIMESTAMP,
    finished_at TEXT,
    verification_result TEXT,

    FOREIGN KEY (order_id)
        REFERENCES orders(order_id)
)
""")

# Tabel untuk menyimpan hasil akhir setiap sesi
cursor.execute("""
CREATE TABLE IF NOT EXISTS packing_session_items (
    session_id INTEGER NOT NULL,
    product_id TEXT NOT NULL,
    expected_quantity INTEGER NOT NULL DEFAULT 0,
    actual_quantity INTEGER NOT NULL DEFAULT 0,
    item_status TEXT NOT NULL,

    PRIMARY KEY (session_id, product_id),

    FOREIGN KEY (session_id)
        REFERENCES packing_sessions(session_id),

    FOREIGN KEY (product_id)
        REFERENCES MsProduct(ProductID)
)
""")


conn.commit()
conn.close()

print("Counting tables berhasil dibuat!")
