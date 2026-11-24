from ultralytics import YOLO

model = YOLO("best.pt")

print("MODEL BERHASIL DIMUAT")
print("Daftar class YOLO:")

for class_id, name in model.names.items():
    print(f"ID: {class_id} | Class: {name}")

expected_classes = {
    "cimory_chocolate_almond",
    "aqua_600ml",
    "chitato"
}

actual_classes = set(model.names.values())

if actual_classes == expected_classes:
    print("CLASS VALIDATION: PASS")
else:
    print("CLASS VALIDATION: FAIL")
    print("Missing:", expected_classes - actual_classes)
    print("Unexpected:", actual_classes - expected_classes)
    