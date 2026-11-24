
from ultralytics import YOLO

model = YOLO("yolo11n.pt")

print("YOLO berhasil dimuat!")



import cv2
from ultralytics import YOLO

# Load model YOLO
model = YOLO("yolo11n.pt")
print("YOLO berhasil dimuat!")

# Kamera iPhone melalui Camo
cap = cv2.VideoCapture(0, cv2.CAP_MSMF)

if not cap.isOpened():
    print("Kamera tidak terdeteksi!")
    exit()

previous_inside = {}
counted_ids = set()
total_count = 0

while True:
    ret, frame = cap.read()

    if not ret:
        print("Gagal membaca kamera!")
        break

    # Deteksi objek menggunakan YOLO
    results = model.track(
        frame,
        persist=True,
        tracker="botsort.yaml",
        verbose=False
    )

    # Tampilkan bounding box dan label
    annotated_frame = results[0].plot()

    height, width = annotated_frame.shape[:2]

    # Area dus (sementara di tengah kamera)
    x1 = int(width * 0.25)
    y1 = int(height * 0.25)
    x2 = int(width * 0.75)
    y2 = int(height * 0.75)

    # Gambar kotak hijau sebagai zona packing
    cv2.rectangle(
        annotated_frame,
        (x1, y1),
        (x2, y2),
        (0, 255, 0),
        2
    )

    # Ambil hasil deteksi YOLO
    boxes = results[0].boxes

    if boxes is not None and boxes.id is not None:
        for box in boxes:
            track_id = int(box.id[0].item())
            # Ambil titik tengah objek
            center_x, center_y, w, h = box.xywh[0].tolist()

            # Cek apakah objek sekarang berada di dalam zona
            is_inside = x1 <= center_x <= x2 and y1 <= center_y <= y2

            # Ambil posisi objek sebelumnya
            was_inside = previous_inside.get(track_id)

            # Hitung jika objek berpindah dari luar ke dalam
            if is_inside and track_id not in counted_ids:
                total_count += 1
                counted_ids.add(track_id)

                class_id = int(box.cls[0].item())
                class_name = model.names[class_id]

                print(
                    "DIHITUNG:",
                    class_name,
                    "| ID:", track_id,
                    "| Total:", total_count
                )
            # Simpan posisi objek sekarang
            previous_inside[track_id] = is_inside

            print(
                "ID:", track_id,
                "| Sebelumnya:", was_inside,
                "| Sekarang:", is_inside
            )

            # Cek apakah titik tengah berada di zona dus
            if x1 <= center_x <= x2 and y1 <= center_y <= y2:
                cv2.putText(
                    annotated_frame,
                    "INSIDE BOX",
                    (int(center_x), int(center_y)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 0),
                    2
                )

    cv2.imshow("YOLO Real-Time Detection", annotated_frame)

    # Tekan Q untuk berhenti
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()


# import cv2

# for index in range(10):
#     cap = cv2.VideoCapture(index, cv2.CAP_MSMF)

#     if cap.isOpened():
#         ret, frame = cap.read()

#         if ret:
#             print(f"Camera index {index}: BERHASIL")
#         else:
#             print(f"Camera index {index}: Tidak ada gambar")

#     cap.release()

# print("Pengecekan selesai!")
