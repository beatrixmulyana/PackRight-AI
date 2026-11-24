
import torch
from ultralytics import YOLO

print("GPU:", torch.cuda.get_device_name(0))
print("CUDA:", torch.cuda.is_available())

# Tes model YOLO bawaan
model = YOLO("yolov8n.pt")

# Jalankan inference menggunakan GPU
results = model.predict(
    source="https://ultralytics.com/images/bus.jpg",
    device=0,
    imgsz=640,
    half=True
)

print("YOLO berhasil berjalan menggunakan GPU!")
