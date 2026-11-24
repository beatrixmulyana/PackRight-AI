
import cv2
from ultralytics import YOLO

model = YOLO("best.pt")

# SAMAKAN dengan kamera yang sudah berhasil
CAMERA_INDEX = 1
cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)

if not cap.isOpened():
    print("Kamera tidak terdeteksi!")
    raise SystemExit

# Zona hijau tetap
zona = [0.25, 0.25, 0.75, 0.75]

# Jumlah frame untuk konfirmasi masuk
CONFIRM_FRAMES = 5

# Counter berdasarkan kelas produk
counts = {name: 0 for name in model.names.values()}

# Riwayat tracking masing-masing ID
tracks = {}

while True:
    ret, frame = cap.read()
    if not ret:
        break

    hasil = model.track(
        frame,
        persist=True,
        tracker="bytetrack.yaml",
        conf=0.25,
        imgsz=640,
        verbose=False
    )

    tampilan = hasil[0].plot()
    tinggi, lebar = frame.shape[:2]

    x1 = int(zona[0] * lebar)
    y1 = int(zona[1] * tinggi)
    x2 = int(zona[2] * lebar)
    y2 = int(zona[3] * tinggi)

    cv2.rectangle(
        tampilan, (x1, y1), (x2, y2),
        (0, 255, 0), 2
    )

    cv2.putText(
        tampilan, "COUNTING ZONE",
        (x1, max(25, y1 - 10)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7, (0, 255, 0), 2
    )

    boxes = hasil[0].boxes

    if boxes is not None and boxes.id is not None:
        ids = boxes.id.int().cpu().tolist()
        classes = boxes.cls.int().cpu().tolist()
        centers = boxes.xywh.cpu().tolist()

        for track_id, cls, box in zip(ids, classes, centers):
            cx, cy = box[0], box[1]
            product = model.names[cls]

            inside = x1 <= cx <= x2 and y1 <= cy <= y2

            if track_id not in tracks:
                tracks[track_id] = {
                    "product": product,
                    "seen_outside": not inside,
                    "inside_frames": 0,
                    "counted": False
                }

            state = tracks[track_id]

            if not inside:
                if not state["counted"]:
                    state["seen_outside"] = True
                    state["inside_frames"] = 0

            elif state["seen_outside"] and not state["counted"]:
                state["inside_frames"] += 1

                    
                if state["inside_frames"] >= CONFIRM_FRAMES:
                    counted_product = state["product"]

                    counts[counted_product] += 1
                    state["counted"] = True

                    print(
                        f"IN: {counted_product} | "
                        f"ID: {track_id} | "
                        f"Total: {counts[counted_product]}"
                    )


    # Tampilkan jumlah tiap produk
    for i, (product, total) in enumerate(counts.items()):
        cv2.putText(
            tampilan,
            f"{product}: {total}",
            (20, 35 + i * 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8, (0, 255, 255), 2
        )

    cv2.imshow("Smart Packing Box - Counting", tampilan)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()
