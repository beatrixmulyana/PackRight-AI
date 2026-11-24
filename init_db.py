
import sqlite3

# Membuat atau membuka database
conn = sqlite3.connect("database.db")
cursor = conn.cursor()

# Tabel pesanan
cursor.execute("""
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    status TEXT DEFAULT 'PENDING'
)
""")

# Tabel detail pesanan
cursor.execute("""
CREATE TABLE IF NOT EXISTS order_details (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL,
    product_name TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(order_id)
)
""")

# Dummy orders
orders = [
    ("ORD001", "PENDING"),
    ("ORD002", "PENDING"),
    ("ORD003", "PENDING")
]

details = [
    ("ORD001", "product_a", 3),
    ("ORD001", "product_b", 2),
    ("ORD002", "product_a", 5),
    ("ORD002", "product_c", 1),
    ("ORD003", "product_b", 4)
]

cursor.executemany(
    "INSERT OR IGNORE INTO orders VALUES (?, ?)",
    orders
)

# Menghindari duplikasi data ketika dijalankan ulang
cursor.execute("DELETE FROM order_details")

cursor.executemany("""
INSERT INTO order_details (order_id, product_name, quantity)
VALUES (?, ?, ?)
""", details)

conn.commit()
conn.close()

print("Database dummy order berhasil dibuat!")
