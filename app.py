
from flask import Flask, jsonify, render_template, request
import sqlite3
from counting_validator import CountingValidator

app = Flask(__name__)

def get_db_connection():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn

@app.route("/")
def home():
    return "Warehouse Order Verification System is running!"

@app.route("/api/orders/<order_id>")
def get_order(order_id):
    conn = get_db_connection()

    order = conn.execute(
        "SELECT * FROM orders WHERE order_id = ?",
        (order_id,)
    ).fetchone()

    if order is None:
        conn.close()
        return jsonify({"error": "Order not found"}), 404

    details = conn.execute("""
        SELECT
            p.ProductID,
            p.ProductName,
            p.YOLOClass,
            od.quantity
        FROM order_details od
        JOIN MsProduct p
            ON od.product_id = p.ProductID
        WHERE od.order_id = ?
    """, (order_id,)).fetchall()

    conn.close()

    return jsonify({
        "order_id": order_id,
        "status": order["status"],
        "products": [dict(row) for row in details]
    })

@app.route("/dashboard")
def dashboard():
    return render_template("dashboard.html")


# Menyimpan order yang sedang aktif
active_order = {
    "order_id": None,
    "session_id": None
}

# Counting Validator untuk packing session
validator = CountingValidator()

# Identitas sesi yang sedang digunakan validator
validator_session_id = None


@app.route("/api/scan", methods=["POST"])
def scan_barcode():
    global validator_session_id

    data = request.get_json(silent=True) or {}
    order_id = str(data.get("order_id", "")).strip().upper()

    conn = get_db_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        # 1. Pastikan order ada
        order = conn.execute("""
            SELECT order_id
            FROM orders
            WHERE order_id = ?
        """, (order_id,)).fetchone()

        if order is None:
            conn.rollback()
            return jsonify({"error": "Order not found"}), 404

                # Cegah order berbeda aktif bersamaan
        other_session = conn.execute("""
            SELECT session_id, order_id
            FROM packing_sessions
            WHERE status = 'ACTIVE'
              AND order_id != ?
            LIMIT 1
        """, (order_id,)).fetchone()

        if other_session is not None:
            conn.rollback()

            return jsonify({
                "error": "Another packing session is active",
                "active_order_id": other_session["order_id"],
                "session_id": other_session["session_id"]
            }), 409

        # 2. Cari sesi ACTIVE untuk order ini
        session = conn.execute("""
            SELECT session_id
            FROM packing_sessions
            WHERE order_id = ? AND status = 'ACTIVE'
            ORDER BY session_id DESC
            LIMIT 1
        """, (order_id,)).fetchone()

        if session:
            # Scan ulang: lanjutkan sesi tanpa reset
            session_id = session["session_id"]

            if validator_session_id != session_id:
                conn.rollback()

                return jsonify({
                    "error": "Validator session cannot be recovered",
                    "session_id": session_id
                }), 409


            message = "Existing packing session resumed"

        else:
            # Sesi baru: reset hasil counting lama
            conn.execute("""
                DELETE FROM packing_counts
                WHERE order_id = ?
            """, (order_id,))

            conn.execute("""
                DELETE FROM wrong_item_counts
                WHERE order_id = ?
            """, (order_id,))

            # Buat sesi packing baru
            cursor = conn.execute("""
                INSERT INTO packing_sessions (order_id, status)
                VALUES (?, 'ACTIVE')
            """, (order_id,))

            session_id = cursor.lastrowid
            message = "New packing session started"

        conn.commit()

        # Reset hanya ketika packing session baru dibuat
        if validator_session_id != session_id:
            validator.reset_session()
            validator_session_id = session_id


        active_order["order_id"] = order_id
        active_order["session_id"] = session_id

        return jsonify({
            "message": message,
            "order_id": order_id,
            "session_id": session_id
        })

    except sqlite3.Error as error:
        conn.rollback()
        return jsonify({"error": str(error)}), 500

    finally:
        conn.close()


@app.route("/api/active-order")
def get_active_order():
    return jsonify(active_order)

@app.route("/scanner")
def scanner_page():
    return render_template("scanner.html")



@app.route("/api/finish-packing", methods=["POST"])
def finish_packing():
    global validator_session_id

    order_id = active_order["order_id"]
    active_order["session_id"] = None

    if not order_id:
        return jsonify({
            "error": "No active packing session"
        }), 400

    conn = get_db_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        # 1. Cari sesi aktif
        session = conn.execute("""
            SELECT session_id
            FROM packing_sessions
            WHERE order_id = ? AND status = 'ACTIVE'
            ORDER BY session_id DESC
            LIMIT 1
        """, (order_id,)).fetchone()

        if session is None:
            conn.rollback()
            return jsonify({
                "error": "No active session found"
            }), 404

        session_id = session["session_id"]

        # 2. Ambil semua produk yang dipesan
        products = conn.execute("""
            SELECT
                p.ProductID,
                od.quantity AS expected,
                COALESCE(pc.actual_quantity, 0) AS detected
            FROM order_details od
            JOIN MsProduct p
                ON od.product_id = p.ProductID
            LEFT JOIN packing_counts pc
                ON pc.order_id = od.order_id
                AND pc.product_id = p.ProductID
            WHERE od.order_id = ?
        """, (order_id,)).fetchall()

        # 3. Ambil produk salah yang masih tercatat
        wrong_items = conn.execute("""
            SELECT product_id, actual_quantity AS detected
            FROM wrong_item_counts
            WHERE order_id = ? AND actual_quantity > 0
        """, (order_id,)).fetchall()

        # 4. Simpan hasil akhir produk
        all_matched = len(products) > 0

        for product in products:
            expected = product["expected"]
            detected = product["detected"]

            if detected < expected:
                status = "KURANG"
                all_matched = False
            elif detected > expected:
                status = "BERLEBIH"
                all_matched = False
            else:
                status = "SESUAI"

            conn.execute("""
                INSERT INTO packing_session_items
                (session_id, product_id, expected_quantity,
                 actual_quantity, item_status)
                VALUES (?, ?, ?, ?, ?)
            """, (
                session_id,
                product["ProductID"],
                expected,
                detected,
                status
            ))

        for item in wrong_items:
            conn.execute("""
                INSERT INTO packing_session_items
                (session_id, product_id, expected_quantity,
                 actual_quantity, item_status)
                VALUES (?, ?, 0, ?, 'WRONG ITEM')
            """, (
                session_id,
                item["product_id"],
                item["detected"]
            ))

        # 5. Tentukan hasil akhir
        is_pass = all_matched and len(wrong_items) == 0
        result = "PASS" if is_pass else "FAIL"

        # 6. Tutup sesi
        conn.execute("""
            UPDATE packing_sessions
            SET status = 'FINISHED',
                finished_at = CURRENT_TIMESTAMP,
                verification_result = ?
            WHERE session_id = ?
        """, (result, session_id))

        conn.commit()

        active_order["order_id"] = None
        active_order["session_id"] = None

        validator_session_id = None

        return jsonify({
            "message": "Packing session finished",
            "order_id": order_id,
            "session_id": session_id,
            "verification_result": result
        })

    except sqlite3.Error as error:
        conn.rollback()
        return jsonify({"error": str(error)}), 500

    finally:
        conn.close()




@app.route("/api/counting", methods=["POST"])
def update_counting():

    data = request.get_json(silent=True) or {}

    event_id = str(data.get("event_id", "")).strip()
    product_class = str(data.get("product_class", "")).strip()
    event_type = str(data.get("event", "")).strip().upper()
    session_id = data.get("session_id")

    # 1. Validasi data event
    if not event_id or not product_class:
        return jsonify({
            "error": "Missing event data"
        }), 400

    if type(session_id) is not int or session_id <= 0:
        return jsonify({
            "error": "Invalid or missing session ID"
        }), 400

    if event_type not in ("IN", "OUT"):
        return jsonify({
            "error": "Invalid event type"
        }), 400

    conn = get_db_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        # 2. Cari packing session aktif
        session = conn.execute("""
            SELECT session_id, order_id
            FROM packing_sessions
            WHERE status = 'ACTIVE'
        """).fetchall()

        if len(session) != 1:
            conn.rollback()

            return jsonify({
                "error": "No unique active packing session"
            }), 409

        active_session = session[0]
        order_id = active_session["order_id"]

        # 3. Tolak event dari sesi berbeda
        if session_id != active_session["session_id"]:
            conn.rollback()

            return jsonify({
                "error": "Session mismatch",
                "active_session_id": active_session["session_id"]
            }), 409

        # Pastikan validator terhubung dengan sesi ini
        if validator_session_id != session_id:
            conn.rollback()

            return jsonify({
                "error": "Validator session mismatch"
            }), 409

        # 4. Cari produk berdasarkan YOLO class
        product = conn.execute("""
            SELECT ProductID, ProductName
            FROM MsProduct
            WHERE YOLOClass = ?
        """, (product_class,)).fetchone()

        if product is None:
            conn.rollback()

            return jsonify({
                "error": "Unknown product class"
            }), 404

        product_id = product["ProductID"]

        # 5. Periksa event duplikat
        existing = conn.execute("""
            SELECT session_id, order_id,
                   product_id, event_type
            FROM counting_events
            WHERE event_id = ?
        """, (event_id,)).fetchone()

        if existing is not None:

            same_event = (
                existing["session_id"] == session_id
                and existing["order_id"] == order_id
                and existing["product_id"] == product_id
                and existing["event_type"] == event_type
            )

            conn.rollback()

            if same_event:
                return jsonify({
                    "message": "Event already processed",
                    "duplicate": True
                }), 200

            return jsonify({
                "error": "Event ID conflict"
            }), 409

        # 6. Periksa apakah produk termasuk order
        ordered = conn.execute("""
            SELECT quantity
            FROM order_details
            WHERE order_id = ?
              AND product_id = ?
        """, (order_id, product_id)).fetchone()

        is_wrong_item = ordered is None

        table_name = (
            "wrong_item_counts"
            if is_wrong_item
            else "packing_counts"
        )

        # 7. Ambil jumlah produk saat ini
        current = conn.execute(f"""
            SELECT actual_quantity
            FROM {table_name}
            WHERE order_id = ?
              AND product_id = ?
        """, (order_id, product_id)).fetchone()

        quantity = (
            current["actual_quantity"]
            if current else 0
        )

        # 8. Proses IN dan OUT
        if event_type == "IN":
            quantity += 1

        elif event_type == "OUT":

            if quantity == 0:
                conn.rollback()

                return jsonify({
                    "error": "Cannot count OUT: quantity is zero"
                }), 400

            quantity -= 1

        # 9. Update jumlah produk
        conn.execute(f"""
            INSERT INTO {table_name}
            (order_id, product_id, actual_quantity)
            VALUES (?, ?, ?)

            ON CONFLICT(order_id, product_id)
            DO UPDATE SET
                actual_quantity = excluded.actual_quantity

        """, (order_id, product_id, quantity))

        # 10. Simpan event beserta session ID
        conn.execute("""
            INSERT INTO counting_events
            (
                event_id,
                order_id,
                product_id,
                event_type,
                session_id
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            event_id,
            order_id,
            product_id,
            event_type,
            session_id
        ))

        conn.commit()

        return jsonify({
            "message": "Counting updated successfully",
            "order_id": order_id,
            "session_id": session_id,
            "event_id": event_id,
            "product": product["ProductName"],
            "event": event_type,
            "actual_quantity": quantity,
            "status": (
                "WRONG ITEM"
                if is_wrong_item
                else "ORDERED"
            )
        })

    except sqlite3.Error as error:
        conn.rollback()

        return jsonify({
            "error": str(error)
        }), 500

    finally:
        conn.close()




@app.route("/api/packing/<order_id>")
def get_packing(order_id):
    conn = get_db_connection()

    order = conn.execute("""
        SELECT order_id, status
        FROM orders
        WHERE order_id = ?
    """, (order_id,)).fetchone()

    if order is None:
        conn.close()
        return jsonify({"error": "Order not found"}), 404

    # 1. Ambil produk yang seharusnya ada dalam order
    rows = conn.execute("""
        SELECT
            p.ProductID,
            p.ProductName,
            p.YOLOClass,
            od.quantity AS expected,
            COALESCE(pc.actual_quantity, 0) AS detected
        FROM order_details od
        JOIN MsProduct p
            ON od.product_id = p.ProductID
        LEFT JOIN packing_counts pc
            ON pc.order_id = od.order_id
            AND pc.product_id = p.ProductID
        WHERE od.order_id = ?
    """, (order_id,)).fetchall()

    products = []

    for row in rows:
        item = dict(row)

        if item["detected"] < item["expected"]:
            item["status"] = "KURANG"
        elif item["detected"] > item["expected"]:
            item["status"] = "BERLEBIH"
        else:
            item["status"] = "SESUAI"

        products.append(item)

    # 2. Ambil produk salah yang masih berada di kardus
    wrong_rows = conn.execute("""
        SELECT
            p.ProductID,
            p.ProductName,
            p.YOLOClass,
            w.actual_quantity AS detected
        FROM wrong_item_counts w
        JOIN MsProduct p
            ON w.product_id = p.ProductID
        WHERE w.order_id = ?
          AND w.actual_quantity > 0
    """, (order_id,)).fetchall()

    wrong_items = []

    for row in wrong_rows:
        item = dict(row)
        item["status"] = "WRONG ITEM"
        wrong_items.append(item)

    # 3. Tentukan apakah isi kardus sudah sesuai
    all_matched = all(
        item["status"] == "SESUAI"
        for item in products
    )

    has_wrong_items = len(wrong_items) > 0

    is_pass = (
        len(products) > 0
        and all_matched
        and not has_wrong_items
    )

    conn.close()

    # 4. Kirim seluruh hasil ke dashboard
    return jsonify({
        "order_id": order_id,
        "products": products,
        "wrong_items": wrong_items,
        "has_wrong_items": has_wrong_items,
        "is_pass": is_pass,
        "verification_status": "PASS" if is_pass else "FAIL"
    })


@app.route("/api/validator-status")
def get_validator_status():

    return jsonify({
        "session_id": validator_session_id,

        "current_frame": validator.current_frame,

        "product_counts": {
            class_name: validator.get_product_count(class_name)
            for class_name in sorted(validator.valid_classes)
        },

        "tracking_count": len(
            validator.tracking_history
        ),

        "uncertain_count": len([
            event
            for event in validator.uncertain_events
            if not event.get("resolved", False)
        ]),

        "has_active_movements":
            validator.has_active_movements(),

        "can_finish":
            validator_session_id is not None
            and validator.can_finish_packing()
    })

@app.route("/api/detections", methods=["POST"])
def receive_detections():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON"}), 400

    session_id = data.get("session_id")
    detections = data.get("detections")

    if type(session_id) is not int:
        return jsonify({"error": "Invalid session ID"}), 400

    if validator_session_id is None:
        return jsonify({"error": "No active session"}), 409

    if session_id != validator_session_id:
        return jsonify({"error": "Session mismatch"}), 409

    if not isinstance(detections, list):
        return jsonify({"error": "Invalid detections"}), 400

    return jsonify({
        "message": "Detections received",
        "session_id": session_id,
        "received_count": len(detections),
        "detections": detections
    })

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False,
        threaded=False
    )

