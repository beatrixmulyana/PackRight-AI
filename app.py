
from flask import Flask, jsonify, render_template, request, Response
import sqlite3
import math
import uuid
import time
from copy import deepcopy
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

# Pencegahan duplikasi frame
frame_state = {
    "last_frame_id": 0,
    "last_payload": None,
    "last_response": None
}

# LIVE CAMERA FEED
live_camera = {
    "session_id": None,
    "image": None,
    "updated_at": 0
}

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

            frame_state["last_frame_id"] = 0
            frame_state["last_payload"] = None
            frame_state["last_response"] = None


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



# Menerima gambar terbaru dari camera.py
@app.route("/api/camera-frame", methods=["POST"])
def receive_camera_frame():

    session_id = request.args.get(
        "session_id",
        type=int
    )

    if (
        session_id is None
        or session_id != active_order["session_id"]
    ):
        return jsonify({
            "error": "Session mismatch"
        }), 409

    if request.mimetype != "image/jpeg":
        return jsonify({
            "error": "Invalid image format"
        }), 415

    if (
        request.content_length is None
        or request.content_length > 1024 * 1024
    ):
        return jsonify({
            "error": "Invalid image size"
        }), 413

    image_data = request.get_data()

    if (
        not image_data.startswith(b"\xff\xd8")
        or not image_data.endswith(b"\xff\xd9")
    ):
        return jsonify({
            "error": "Invalid JPEG image"
        }), 400

    live_camera["session_id"] = session_id
    live_camera["image"] = image_data
    live_camera["updated_at"] = time.monotonic()

    return jsonify({
        "message": "Camera frame received"
    })


# Menyediakan gambar terbaru untuk dashboard
@app.route("/api/camera-frame", methods=["GET"])
def get_camera_frame():

    if (
        active_order["session_id"] is None
        or live_camera["image"] is None
        or live_camera["session_id"] != active_order["session_id"]
        or time.monotonic() - live_camera["updated_at"] > 2
    ):
        return Response(
            status=404,
            headers={"Cache-Control": "no-store"}
        )

    return Response(
        live_camera["image"],
        mimetype="image/jpeg",
        headers={"Cache-Control": "no-store"}
    )


@app.route("/scanner")
def scanner_page():
    return render_template("scanner.html")

@app.route("/api/abort-packing", methods=["POST"])
def abort_packing():
    global validator_session_id

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON"}), 400

    session_id = data.get("session_id")

    if type(session_id) is not int or session_id <= 0:
        return jsonify({"error": "Invalid session ID"}), 400

    if (
        active_order["session_id"] != session_id
        or validator_session_id != session_id
    ):
        return jsonify({"error": "Session mismatch"}), 409

    conn = get_db_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        session = conn.execute("""
            SELECT session_id, order_id
            FROM packing_sessions
            WHERE session_id = ?
              AND status = 'ACTIVE'
        """, (session_id,)).fetchone()

        if session is None:
            conn.rollback()
            return jsonify({
                "error": "No active packing session"
            }), 404

        order_id = session["order_id"]

        conn.execute("""
            UPDATE packing_sessions
            SET status = 'ABORTED',
                finished_at = CURRENT_TIMESTAMP,
                verification_result = NULL
            WHERE session_id = ?
        """, (session_id,))

        conn.execute("""
            DELETE FROM packing_counts
            WHERE order_id = ?
        """, (order_id,))

        conn.execute("""
            DELETE FROM wrong_item_counts
            WHERE order_id = ?
        """, (order_id,))

        conn.commit()

        validator.reset_session()
        validator_session_id = None

        active_order["order_id"] = None
        active_order["session_id"] = None

        frame_state["last_frame_id"] = 0
        frame_state["last_payload"] = None
        frame_state["last_response"] = None

        return jsonify({
            "message": "Packing session aborted",
            "order_id": order_id,
            "session_id": session_id,
            "status": "ABORTED"
        })

    except sqlite3.Error as error:
        conn.rollback()

        return jsonify({
            "error": str(error)
        }), 500

    finally:
        conn.close()


@app.route("/api/finish-packing", methods=["POST"])
def finish_packing():
    global validator_session_id

    order_id = active_order["order_id"]
    active_session_id = active_order["session_id"]

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Invalid JSON"
        }), 400

    requested_session_id = data.get("session_id")

    if type(requested_session_id) is not int or requested_session_id <= 0:
        return jsonify({
            "error": "Invalid session ID"
        }), 400

    if requested_session_id != active_session_id:
        return jsonify({
            "error": "Session mismatch"
        }), 409

    if not order_id or active_session_id is None:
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

        # Validasi konsistensi packing session
        if (
            session_id != active_session_id
            or session_id != validator_session_id
        ):
            conn.rollback()

            return jsonify({
                "error": "Packing session mismatch"
            }), 409

        # Uncertain event hanya menjadi warning
        uncertain_count = len([
            event
            for event in validator.uncertain_events
            if not event.get("resolved", False)
        ])

        has_counting_warning = uncertain_count > 0

        # Cegah finish jika barang masih dalam proses IN atau OUT
        if validator.has_active_movements():
            conn.rollback()

            return jsonify({
                "error": "Product movement is still in progress"
            }), 409

        # Validasi akhir Counting Validator
        if not validator.can_finish_packing():
            conn.rollback()

            return jsonify({
                "error": "Counting validation is not complete"
            }), 409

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
                verification_result = ?,
                has_counting_warning = ?,
                uncertain_count = ?
            WHERE session_id = ?
        """, (
            result,
            int(has_counting_warning),
            uncertain_count,
            session_id
        ))

        conn.commit()

        active_order["order_id"] = None
        active_order["session_id"] = None

        validator_session_id = None

        return jsonify({
            "message": "Packing session finished",
            "order_id": order_id,
            "session_id": session_id,
            "verification_result": result,
            "has_counting_warning": has_counting_warning,
            "uncertain_count": uncertain_count
        })

    except sqlite3.Error as error:
        conn.rollback()
        return jsonify({"error": str(error)}), 500

    finally:
        conn.close()




@app.route("/api/counting", methods=["POST"])
def update_counting():

    return jsonify({
        "error": "Direct counting is disabled",
        "message": "Use /api/detections instead"
    }), 410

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


@app.route("/api/dashboard-state")
def get_dashboard_state():

    conn = get_db_connection()

    try:

        session = conn.execute("""
            SELECT
                session_id,
                order_id,
                status,
                verification_result,
                has_counting_warning,
                uncertain_count
            FROM packing_sessions
            ORDER BY session_id DESC
            LIMIT 1
        """).fetchone()

        # 1. Tidak ada sesi atau sesi dibatalkan
        if session is None or session["status"] == "ABORTED":

            return jsonify({
                "order_id": None,
                "session_id": None,
                "session_status": None,
                "dashboard_status": "WAITING FOR ORDER",
                "products": [],
                "wrong_items": [],
                "uncertain_count": 0,
                "has_counting_warning": False,
                "has_active_movements": False,
                "can_finish": False,
                "current_frame": 0,
                "verification_result": None
            })

        session_id = session["session_id"]
        order_id = session["order_id"]

        # 2. Packing sudah selesai
        if session["status"] == "FINISHED":

            rows = conn.execute("""
                SELECT
                    p.ProductID,
                    p.ProductName,
                    p.YOLOClass,
                    psi.expected_quantity AS expected,
                    psi.actual_quantity AS detected,
                    psi.item_status AS status

                FROM packing_session_items psi

                JOIN MsProduct p
                    ON psi.product_id = p.ProductID

                WHERE psi.session_id = ?
            """, (session_id,)).fetchall()

            products = []
            wrong_items = []

            for row in rows:

                item = dict(row)

                if item["status"] == "WRONG ITEM":
                    wrong_items.append(item)
                else:
                    products.append(item)

            return jsonify({
                "order_id": order_id,
                "session_id": session_id,
                "session_status": "FINISHED",
                "dashboard_status": session["verification_result"],
                "products": products,
                "wrong_items": wrong_items,
                "uncertain_count": session["uncertain_count"],
                "has_counting_warning": (
                    bool(session["has_counting_warning"])
                    if session["has_counting_warning"] is not None
                    else None
                ),
                "has_active_movements": False,
                "can_finish": False,
                "current_frame": 0,
                "verification_result": session["verification_result"]
            })

        # 3. Packing sedang berlangsung
        if session["status"] == "ACTIVE":

            if (
                active_order["session_id"] != session_id
                or active_order["order_id"] != order_id
                or validator_session_id != session_id
            ):

                return jsonify({
                    "error": "Active session mismatch"
                }), 409

            packing_response = get_packing(order_id)

            if isinstance(packing_response, tuple):
                return packing_response

            packing_data = packing_response.get_json()

            uncertain_count = sum(
                1
                for event in validator.uncertain_events
                if not event.get("resolved", False)
            )

            has_active_movements = (
                validator.has_active_movements()
            )

            can_finish = (
                validator.can_finish_packing()
            )

            # Counting warning tidak memblokir Finish
            has_counting_warning = uncertain_count > 0

            # Tentukan status dashboard
            if validator.current_frame == 0:

                dashboard_status = "WAITING FOR CAMERA"

            elif has_active_movements:

                dashboard_status = "PACKING IN PROGRESS"

            elif packing_data["has_wrong_items"]:

                dashboard_status = "WRONG ITEM DETECTED"

            elif packing_data["is_pass"] and can_finish:

                dashboard_status = "READY TO FINISH"

            else:

                dashboard_status = "PACKING IN PROGRESS"

            return jsonify({
                "order_id": order_id,
                "session_id": session_id,
                "session_status": "ACTIVE",
                "dashboard_status": dashboard_status,
                "products": packing_data["products"],
                "wrong_items": packing_data["wrong_items"],
                "uncertain_count": uncertain_count,
                "has_counting_warning": has_counting_warning,
                "has_active_movements": has_active_movements,
                "can_finish": can_finish,
                "current_frame": validator.current_frame,
                "verification_result": None
            })

        return jsonify({
            "error": "Unknown packing session status"
        }), 409

    except sqlite3.Error as error:

        return jsonify({
            "error": str(error)
        }), 500

    finally:

        conn.close()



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

def save_counting_event(
    conn,
    session_id,
    order_id,
    product_class,
    event_type
):

    if event_type not in ("IN", "OUT"):
        raise ValueError("Invalid counting event")

    # Cari produk berdasarkan YOLO class
    product = conn.execute("""
        SELECT ProductID
        FROM MsProduct
        WHERE YOLOClass = ?
    """, (product_class,)).fetchone()

    if product is None:
        raise ValueError("Unknown product class")

    product_id = product["ProductID"]

    # Periksa apakah produk termasuk order
    ordered = conn.execute("""
        SELECT quantity
        FROM order_details
        WHERE order_id = ?
          AND product_id = ?
    """, (order_id, product_id)).fetchone()

    table_name = (
        "packing_counts"
        if ordered is not None
        else "wrong_item_counts"
    )

    # Ambil jumlah saat ini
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

    # Proses IN atau OUT
    if event_type == "IN":
        quantity += 1

    elif event_type == "OUT":
        if quantity <= 0:
            raise ValueError(
                "Cannot count OUT: quantity is zero"
            )

        quantity -= 1

    # Update database
    conn.execute(f"""
        INSERT INTO {table_name}
        (order_id, product_id, actual_quantity)
        VALUES (?, ?, ?)

        ON CONFLICT(order_id, product_id)
        DO UPDATE SET
            actual_quantity = excluded.actual_quantity

    """, (order_id, product_id, quantity))

    # Buat event ID unik
    event_id = str(uuid.uuid4())

    # Simpan riwayat counting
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

    return {
        "event_id": event_id,
        "class_name": product_class,
        "event": event_type,
        "actual_quantity": quantity
    }


@app.route("/api/detections", methods=["POST"])
def receive_detections():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON"}), 400

    session_id = data.get("session_id")
    detections = data.get("detections")
    frame_id = data.get("frame_id")

    if type(frame_id) is not int or frame_id <= 0:
        return jsonify({
            "error": "Invalid frame ID"
        }), 400

    if type(session_id) is not int or session_id <= 0:
        return jsonify({"error": "Invalid session ID"}), 400

    if validator_session_id is None:
        return jsonify({"error": "No active session"}), 409

    if session_id != validator_session_id:
        return jsonify({"error": "Session mismatch"}), 409

    if not isinstance(detections, list):
        return jsonify({"error": "Invalid detections"}), 400

    validated_detections = []
    seen_track_ids = set()

    for detection in detections:

        if not isinstance(detection, dict):
            return jsonify({
                "error": "Invalid detection format"
            }), 400

        track_id = detection.get("track_id")
        class_name = detection.get("class_name")
        cx = detection.get("center_x")
        cy = detection.get("center_y")

        # Validasi tracking ID
        if type(track_id) is not int or track_id < 0:
            return jsonify({
                "error": "Invalid track ID"
            }), 400

        # Cegah tracking ID duplikat dalam satu frame
        if track_id in seen_track_ids:
            return jsonify({
                "error": "Duplicate track ID in frame"
            }), 400

        seen_track_ids.add(track_id)

        # Validasi class produk
        if (
            not isinstance(class_name, str)
            or class_name not in validator.valid_classes
        ):
            return jsonify({
                "error": "Invalid product class"
            }), 400

        # Validasi tipe koordinat
        if (
            type(cx) not in (int, float)
            or type(cy) not in (int, float)
        ):
            return jsonify({
                "error": "Invalid center coordinates"
            }), 400

        # Validasi batas koordinat frame 640x480
        if not (
            0 <= cx < 640
            and 0 <= cy < 480
            and math.isfinite(cx)
            and math.isfinite(cy)
        ):
            return jsonify({
                "error": "Coordinates outside frame"
            }), 400

        validated_detections.append(
            (track_id, cx, cy, class_name)
        )

    last_frame_id = frame_state["last_frame_id"]

    # Frame terakhir dikirim ulang
    if frame_id == last_frame_id:

        if validated_detections != frame_state["last_payload"]:
            return jsonify({
                "error": "Frame ID conflict"
            }), 409

        cached_response = deepcopy(
            frame_state["last_response"]
        )

        cached_response["duplicate"] = True

        return jsonify(cached_response)

    # Frame lama atau urutan frame salah
    if frame_id != last_frame_id + 1:
        return jsonify({
            "error": "Unexpected frame ID",
            "expected_frame_id": last_frame_id + 1,
            "received_frame_id": frame_id
        }), 409


    # Simpan kondisi validator sebelum memproses frame
    previous_state = deepcopy(validator.__dict__)

    conn = get_db_connection()

    try:
        conn.execute("BEGIN IMMEDIATE")

        # Pastikan packing session masih aktif
        sessions = conn.execute("""
            SELECT session_id, order_id
            FROM packing_sessions
            WHERE status = 'ACTIVE'
        """).fetchall()

        if (
            len(sessions) != 1
            or sessions[0]["session_id"] != session_id
            or active_order["session_id"] != session_id
            or active_order["order_id"] != sessions[0]["order_id"]
        ):
            conn.rollback()

            return jsonify({
                "error": "Active packing session mismatch"
            }), 409

        order_id = sessions[0]["order_id"]

        # Proses seluruh detection dalam satu frame
        events = validator.update_frame(
            validated_detections
        )

        processed_events = []

        for track_id, event in events:

            if event is None:
                continue

            history = validator.tracking_history.get(
                track_id
            )

            if history is None:
                raise RuntimeError(
                    "Tracking history not found"
                )

            actual_product = history["class_name"]

            event_data = {
                "track_id": track_id,
                "event": event,
                "class_name": actual_product
            }

            # Hanya confirmed IN dan OUT
            # yang mengubah jumlah di database
            if event in ("IN", "OUT"):

                saved_event = save_counting_event(
                    conn,
                    session_id,
                    order_id,
                    actual_product,
                    event
                )

                event_data.update(saved_event)

            processed_events.append(event_data)

        # Pastikan jumlah database sama dengan validator
        for class_name in validator.valid_classes:

            row = conn.execute("""
                SELECT
                    COALESCE(pc.actual_quantity, 0)
                    + COALESCE(wc.actual_quantity, 0)
                    AS actual_quantity

                FROM MsProduct p

                LEFT JOIN packing_counts pc
                    ON pc.product_id = p.ProductID
                    AND pc.order_id = ?

                LEFT JOIN wrong_item_counts wc
                    ON wc.product_id = p.ProductID
                    AND wc.order_id = ?

                WHERE p.YOLOClass = ?

            """, (
                order_id,
                order_id,
                class_name
            )).fetchone()

            if row is None:
                raise RuntimeError(
                    f"Product not found: {class_name}"
                )

            database_count = row["actual_quantity"]

            validator_count = validator.get_product_count(
                class_name
            )

            if database_count != validator_count:
                raise RuntimeError(
                    f"Counting mismatch: {class_name} | "
                    f"Database: {database_count} | "
                    f"Validator: {validator_count}"
                )

        response = jsonify({
            "message": "Detections processed",
            "session_id": session_id,
            "received_count": len(validated_detections),
            "current_frame": validator.current_frame,

            "events": processed_events,

            "product_counts": {
                class_name: validator.get_product_count(
                    class_name
                )
                for class_name in sorted(
                    validator.valid_classes
                )
            },

            "uncertain_count": sum(
                1 for event in validator.uncertain_events
                if not event.get("resolved", False)
            ),

            "has_active_movements":
                validator.has_active_movements(),

            "can_finish":
                validator.can_finish_packing()
        })

        response_data = response.get_json()
        response_data["frame_id"] = frame_id
        response_data["duplicate"] = False

        cached_payload = deepcopy(validated_detections)
        cached_response = deepcopy(response_data)

        response = jsonify(response_data)

        conn.commit()

        # Simpan frame hanya setelah commit berhasil
        frame_state["last_frame_id"] = frame_id
        frame_state["last_payload"] = cached_payload
        frame_state["last_response"] = cached_response

        return response

    except Exception as error:

        conn.rollback()

        # Kembalikan kondisi validator
        validator.__dict__.clear()
        validator.__dict__.update(previous_state)

        return jsonify({
            "error": "Failed to process detections",
            "details": str(error)
        }), 500

    finally:
        conn.close()

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False,
        threaded=False
    )

