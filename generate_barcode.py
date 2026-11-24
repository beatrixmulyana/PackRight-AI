
import sqlite3
import os
import barcode
from barcode.writer import ImageWriter

# Membuat folder penyimpanan barcode
os.makedirs("barcodes", exist_ok=True)

# Mengambil Order ID dari database
conn = sqlite3.connect("database.db")
cursor = conn.cursor()

cursor.execute("SELECT order_id FROM orders")
orders = cursor.fetchall()

# Generate barcode Code 128
for (order_id,) in orders:
    code = barcode.get(
        "code128",
        order_id,
        writer=ImageWriter()
    )

    filename = code.save(f"barcodes/{order_id}")
    print(f"Barcode berhasil dibuat: {filename}")

conn.close()

print("Semua barcode berhasil dibuat!")
