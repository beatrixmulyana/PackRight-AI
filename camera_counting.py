import cv2
import time
import torch
import requests
from ultralytics import YOLO
from counting_validator import CountingValidator
from diagnostic_logger import DiagnosticLogger

DEBUG = False
SHOW_PREVIEW = False

http_session = requests.Session()


def get_active_session():
    response = http_session.get(
        f"{BASE_URL}/api/active-order",
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    return response.json()


def send_detections(session_id, frame_id, detections):

    payload = {
        "session_id": session_id,
        "frame_id": frame_id,
        "detections": [
            {
                "track_id": track_id,
                "center_x": cx,
                "center_y": cy,
                "class_name": product
            }
            for track_id, cx, cy, product in detections
        ]
    }

    response = http_session.post(
        f"{BASE_URL}/api/detections",
        json=payload,
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    return response.json()



def send_camera_frame(session_id, image):

    success, encoded_image = cv2.imencode(
        ".jpg",
        image,
        [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY]
    )

    if not success:
        return False

    try:
        response = http_session.post(
            f"{BASE_URL}/api/camera-frame",
            params={"session_id": session_id},
            data=encoded_image.tobytes(),
            headers={"Content-Type": "image/jpeg"},
            timeout=LIVE_FRAME_TIMEOUT
        )

        response.raise_for_status()

        return True

    except requests.RequestException as error:
        if DEBUG:
            print(f"Live camera error: {error}")

        return False



# BACKEND CONFIGURATION
BASE_URL = "http://127.0.0.1:5000"
REQUEST_TIMEOUT = 3
SESSION_CHECK_INTERVAL = 0.2


# LIVE CAMERA CONFIGURATION
LIVE_FRAME_INTERVAL = 0.04
LIVE_FRAME_TIMEOUT = 0.5
JPEG_QUALITY = 70


# MODEL YOLO
model = YOLO("best_gagal.pt")

DEVICE = 0 if torch.cuda.is_available() else "cpu"
print("YOLO Device:", DEVICE)

# COUNTING VALIDATOR
validator = CountingValidator()

# CAMERA
CAMERA_INDEX = 0
cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)

cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
cap.set(cv2.CAP_PROP_FPS, 30)

if not cap.isOpened():
    print("Kamera tidak terdeteksi!")
    raise SystemExit

prev_time = time.perf_counter()

active_session_id = None
active_order_id = None
frame_id = 0

product_counts = {
    "aqua_600ml": 0,
    "cimory_chocolate_almond": 0,
    "chitato": 0
}

pending_review = 0
backend_connected = False

perf_samples = []

last_live_frame = float("-inf")

last_session_check = float("-inf")

session_data = {
    "order_id": None,
    "session_id": None
}

try:
    DEBUG_LOGGING = True

    diagnostic = DiagnosticLogger(
        enabled=DEBUG_LOGGING
    )

    frame_number = 0

    while True:
        t_start = time.perf_counter()

        ret, frame = cap.read()

        t_capture = time.perf_counter()

        if not ret:
            break

        frame_number += 1

        # Samakan resolusi dengan koordinat validator
        frame = cv2.resize(frame, (640, 480))


        # Ambil active session secara berkala
        t_get_start = time.perf_counter()

        if (
            t_get_start - last_session_check
            >= SESSION_CHECK_INTERVAL
        ):

            try:
                session_data = get_active_session()

                last_session_check = time.perf_counter()
                backend_connected = True

            except requests.RequestException as error:

                backend_connected = False

                print(f"Backend connection error: {error}")

                # Jangan lanjutkan packing jika koneksi
                # terputus saat session aktif
                if active_session_id is not None:
                    print("COUNTING STOPPED")
                    print("Do not continue packing.")
                    break

                if SHOW_PREVIEW:
                    cv2.imshow("PackRight AI", frame)

                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break

                continue

        t_get_end = time.perf_counter()


        new_session_id = session_data.get("session_id")
        new_order_id = session_data.get("order_id")

        # Jika session berubah
        if new_session_id != active_session_id:

            if new_session_id is not None:
                try:
                    response = http_session.get(
                        f"{BASE_URL}/api/validator-status",
                        timeout=REQUEST_TIMEOUT
                    )

                    response.raise_for_status()
                    status = response.json()

                except requests.RequestException as error:
                    print(f"Session verification failed: {error}")
                    break

                if status["session_id"] != new_session_id:
                    print("SESSION MISMATCH")
                    break

                if status["current_frame"] != 0:
                    print("CANNOT RESUME EXISTING SESSION")
                    print("Start a new packing session.")
                    break            

            active_session_id = new_session_id
            active_order_id = new_order_id

            # DIAGNOSTIC LOGGING
            if active_session_id is not None:
                diagnostic.start_session(
                    active_order_id,
                    active_session_id
                )
            else:
                diagnostic.close()

            frame_id = 0
            pending_review = 0

            for product in product_counts:
                product_counts[product] = 0

            # Reset YOLO tracker
            if model.predictor is not None:
                trackers = getattr(
                    model.predictor,
                    "trackers",
                    []
                )

                for tracker in trackers:
                    tracker.reset()

            print("\n=== SESSION CHANGED ===")
            print(f"Order: {active_order_id}")
            print(f"Session: {active_session_id}")

        # Jangan melakukan counting tanpa active order
        if active_session_id is None:

            cv2.putText(
                frame,
                "Waiting for barcode scan...",
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 255),
                2
            )

            cv2.imshow("PackRight AI", frame)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

            continue        


        t_yolo_start = time.perf_counter()

        # YOLO DETECTION & TRACKING
        hasil = model.track(
            frame,
            persist=True,
            tracker="botsort.yaml",
            conf=0.25,
            iou=0.30,
            imgsz=640,
            device=DEVICE,
            verbose=False
        )

        t_yolo_end = time.perf_counter()

        tampilan = hasil[0].plot()

        t_plot_end = time.perf_counter()

        # # Majukan frame validator satu kali
        # validator.advance_frame()

        # KOORDINAT KARDUS
        x1 = validator.box_left
        y1 = validator.box_top
        x2 = validator.box_right
        y2 = validator.box_bottom
        z = validator.zone_width

        # Batas luar zona
        cv2.rectangle(
            tampilan,
            (x1 - z, y1 - z),
            (x2 + z, y2 + z),
            (0, 255, 255),
            2
        )

        # Batas dalam zona
        cv2.rectangle(
            tampilan,
            (x1 + z, y1 + z),
            (x2 - z, y2 - z),
            (0, 255, 0),
            2
        )

        boxes = hasil[0].boxes
        detections = []

        if boxes is not None and boxes.id is not None:

            ids = boxes.id.int().cpu().tolist()
            classes = boxes.cls.int().cpu().tolist()
            centers = boxes.xywh.cpu().tolist()

            for track_id, cls, box in zip(
                ids, classes, centers
            ):

                cx, cy = box[0], box[1]
                product = model.names[cls]

                detections.append(
                    (track_id, cx, cy, product)
                )

                cv2.circle(
                    tampilan,
                    (int(cx), int(cy)),
                    4,
                    (0, 0, 255),
                    -1
                )

               # Nomor frame yang akan dikirim
        next_frame_id = frame_id + 1

        result = None
        session_changed = False

        t_post_start = time.perf_counter()

        # Maksimal 3 percobaan pengiriman frame
        for attempt in range(3):

            try:
                result = send_detections(
                    active_session_id,
                    next_frame_id,
                    detections
                )

                backend_connected = True
                break

            except (
                requests.Timeout,
                requests.ConnectionError
            ) as error:

                backend_connected = False

                print(
                    f"Retry {attempt + 1}/3: {error}"
                )

                time.sleep(0.2)


            except requests.RequestException as error:

                backend_connected = False

                # Periksa apakah session sudah ditutup
                # atau diganti oleh operator
                if (
                    error.response is not None
                    and error.response.status_code == 409
                ):

                    try:
                        latest_session = get_active_session()

                        if (
                            latest_session.get("session_id")
                            != active_session_id
                        ):

                            session_data = latest_session
                            last_session_check = time.perf_counter()

                            session_changed = True
                            backend_connected = True

                            print("Packing session changed.")

                            break

                    except requests.RequestException as check_error:

                        print(
                            f"Session check failed: {check_error}"
                        )

                print(f"Backend rejected frame: {error}")

                if error.response is not None:
                    print(error.response.text)

                break

        # Kembali ke awal loop jika session berubah
        if session_changed:
            continue

        # Hentikan kamera jika frame gagal diproses
        if result is None:
            print("COUNTING STOPPED")
            print("Frame delivery could not be confirmed.")
            print("Do not continue packing.")
            break

        t_post_end = time.perf_counter()
        
        # Update nomor frame setelah backend berhasil
        frame_id = next_frame_id

        # Ambil hasil counting dari backend
        product_counts = result["product_counts"]
        pending_review = result["uncertain_count"]

        # Tampilkan event counting
        if not result.get("duplicate", False):

            for event_data in result["events"]:

                product = event_data["class_name"]
                event = event_data["event"]
                track_id = event_data["track_id"]

                print(
                    f"{event} | "
                    f"ID: {track_id} | "
                    f"Product: {product} | "
                    f"Total: {product_counts.get(product, 0)}"
                )

        # TAMPILKAN JUMLAH PRODUK
        for i, product in enumerate(sorted(product_counts)):
            total = product_counts[product]

            cv2.putText(
                tampilan,
                f"{product}: {total}",
                (10, 25 + i * 25),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 255, 255),
                2
            )

        # TAMPILKAN UNCERTAIN EVENTS
        pending = pending_review

        cv2.putText(
            tampilan,
            f"Pending Review: {pending}",
            (10, 455),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 165, 255),
            2
        )

        # MENGHITUNG FPS AKTUAL
        current_time = time.perf_counter()
        fps = 1 / max(current_time - prev_time, 0.000001)
        prev_time = current_time

        cv2.putText(
            tampilan,
            f"FPS: {fps:.1f}",
            (480, 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2
        )

        cv2.putText(
            tampilan,
            f"Order: {active_order_id}",
            (10, 400),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2
        )

        cv2.putText(
            tampilan,
            f"Session: {active_session_id} | Frame: {frame_id}",
            (10, 425),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 255, 0),
            2
        )


        # KIRIM LIVE CAMERA FRAME KE DASHBOARD
        live_now = time.monotonic()

        if (
            active_session_id is not None
            and live_now - last_live_frame >= LIVE_FRAME_INTERVAL
        ):
            last_live_frame = live_now

            send_camera_frame(
                active_session_id,
                tampilan
            )

        key = -1

        if SHOW_PREVIEW:
            cv2.imshow("PackRight AI", tampilan)
            key = cv2.waitKey(1) & 0xFF

        t_end = time.perf_counter()

        perf_samples.append({
            "capture": (t_capture - t_start) * 1000,
            "get": (t_get_end - t_get_start) * 1000,
            "yolo": (t_yolo_end - t_yolo_start) * 1000,
            "plot": (t_plot_end - t_yolo_end) * 1000,
            "post": (t_post_end - t_post_start) * 1000,
            "total": (t_end - t_start) * 1000
        })

        if len(perf_samples) >= 100:

            avg = {
                name: sum(
                    sample[name]
                    for sample in perf_samples
                ) / len(perf_samples)

                for name in perf_samples[0]
            }

            # print("\n=== PERFORMANCE REPORT ===")
            # print(f"Camera Capture : {avg['capture']:.2f} ms")
            # print(f"GET Session    : {avg['get']:.2f} ms")
            # print(f"YOLO Tracking  : {avg['yolo']:.2f} ms")
            # print(f"Plot Rendering  : {avg['plot']:.2f} ms")
            # print(f"POST Detection : {avg['post']:.2f} ms")
            # print(f"Total Frame    : {avg['total']:.2f} ms")
            # print(f"Average FPS    : {1000 / avg['total']:.2f}")
            # print("==========================\n")

            perf_samples.clear()

        if key == ord("q"):
            break

        elif key == ord("r"):
            print("Manual review is temporarily disabled.")
            print("Pending review:", pending_review)


finally:
    diagnostic.close()
    cap.release()
    cv2.destroyAllWindows()