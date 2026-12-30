# PackRight AI

**Verifikasi pengemasan pesanan secara langsung dengan YOLOv8 dan BoT-SORT**

PackRight AI membantu petugas memastikan isi kardus sesuai dengan pesanan. Setelah petugas memindai kode batang pesanan, sistem melacak produk yang melewati bibir kardus, memperbarui jumlah setiap jenis produk, dan menandai pergerakan yang perlu diperiksa kembali.

Dalam pengujian prototipe lokal, **15 dari 20 pesanan lolos verifikasi (75%)**. Pengujian mencakup tiga produk, yaitu AQUA 600 ml, Chitato, dan Cimory Chocolate Almond.

[Cara kerja](#cara-kerja) · [Hasil pengujian](#hasil-pengujian) · [Panduan instalasi](#panduan-instalasi) · [Pemecahan masalah](#pemecahan-masalah)

## Cara kerja

Pengguna memindai kode batang pesanan lalu membuka dasbor. Untuk setiap jenis produk, dasbor menampilkan jumlah yang dipesan dan jumlah yang sudah masuk ke kardus. Saat petugas mengakhiri sesi, sistem memeriksa kesesuaian setiap jenis produk. Misalnya, jika ada satu botol AQUA berlebih dan satu bungkus Chitato kurang, pesanan tetap gagal verifikasi meskipun jumlah total barang sesuai.

### Bagaimana sistem menghitung produk?

Saat petugas memasukkan satu botol ke dalam kardus, kamera bisa menangkap botol yang sama dalam puluhan gambar berurutan (*frame*). Agar botol itu hanya terhitung sekali, sistem melacak titik tengah kotak deteksi (*bounding box*) di tiga area, yaitu bagian luar kardus, zona transisi di sekitar bibir kardus, dan bagian dalam kardus.

| Pergerakan yang teramati | Keputusan sistem | Perubahan jumlah |
| --- | --- | --- |
| Luar → zona transisi → dalam | Produk masuk terkonfirmasi (`IN`) | Bertambah satu |
| Dalam → zona transisi → luar | Produk keluar terkonfirmasi (`OUT`) | Berkurang satu |
| Produk tetap di dalam selama beberapa *frame* | Tidak ada perpindahan baru | Tetap |
| Riwayat pergerakan belum cukup untuk menentukan arah | Perlu pemeriksaan (`Pending Review`) | Menunggu konfirmasi |

Jika tangan petugas menutupi produk sesaat, sistem pelacakan bisa memberikan ID baru saat produk terlihat kembali. Modul validasi membandingkan riwayat pergerakan terbaru untuk menentukan apakah kedua ID merujuk pada produk yang sama. Jika bukti belum cukup, petugas perlu memeriksa kejadian tersebut.

### Arsitektur sistem

```mermaid
flowchart TD
    S[Pemindai kode batang] -->|ID pesanan| F[API Flask]
    F <-->|Pesanan dan hasil verifikasi| DB[(SQLite)]
    C[Kamera dan OpenCV] --> Y[YOLOv8 dan BoT-SORT]
    Y -->|ID pelacakan, kelas produk dan titik tengah| F
    Y -->|Gambar dengan kotak deteksi| F
    F <-->|Riwayat pergerakan dan jumlah produk| V[Modul validasi hitungan]
    F -->|Jumlah terkini dan hasil verifikasi| D[Dasbor web]
```

Skrip kamera menjalankan model di komputer lokal. Flask mengelola sesi pengemasan yang aktif dan meneruskan hasil deteksi ke modul validasi. Petugas dapat melihat tampilan kamera dan status pesanan melalui peramban. Prototipe ini mendukung satu sesi pengemasan aktif dalam satu waktu.

## Hasil pengujian

### Pengujian proses pengemasan

Dari 20 pesanan uji, **15 lolos verifikasi (75%) dan 5 gagal (25%)**. Tabel berikut merangkum kendala utama pada lima pesanan yang gagal.

| ID pesanan | Hasil pengamatan |
| --- | --- |
| `ORD001` | Laju pemrosesan gambar (FPS) tidak stabil sehingga sebagian pergerakan produk luput dari pengamatan. |
| `ORD006`, `ORD013` | Sistem sempat kehilangan deteksi produk selama pengemasan. |
| `ORD003`, `ORD017` | Riwayat pelacakan belum cukup untuk memastikan produk masuk ke kardus. |

**Contoh kasus ORD017**

Pesanan ini meminta dua bungkus Chitato, tetapi sistem hanya mengonfirmasi satu bungkus masuk. Catatan sistem menunjukkan dua ID pelacakan pada kejadian masuk yang belum terkonfirmasi. Kedua ID tersebut bisa saja merujuk pada bungkus yang sama. Jika sistem langsung menghitung keduanya, jumlah Chitato yang tercatat bisa melebihi isi kardus.

### Evaluasi model deteksi objek

Tim memberi anotasi pada **823 gambar** menggunakan Roboflow, lalu membaginya menjadi 577 gambar untuk pelatihan, 124 untuk validasi, dan 122 untuk pengujian.

| Produk | Precision | Recall | mAP@0.50 | mAP@0.50:0.95 |
| --- | ---: | ---: | ---: | ---: |
| **Semua kelas** | **95,3%** | **93,5%** | **98,0%** | **66,7%** |
| AQUA 600 ml | 94,4% | 94,1% | 98,3% | 66,7% |
| Chitato | 93,9% | 92,2% | 97,3% | 70,9% |
| Cimory Chocolate Almond | 97,6% | 94,3% | 98,3% | 62,4% |

**Mengapa mAP@0.50 mencapai 98% sementara hanya 75% pesanan lolos verifikasi?**

mAP@0.50 mengukur kemampuan model mendeteksi produk pada gambar individual. Agar satu pesanan lolos verifikasi, sistem juga harus mengikuti pergerakan setiap produk saat melewati bibir kardus dan menghitung jumlahnya dengan benar. Jika deteksi terputus sesaat di zona transisi, satu produk bisa terlewat dan memengaruhi hasil verifikasi seluruh pesanan.

## Panduan instalasi

Panduan ini menggunakan **Windows PowerShell**. Skrip kamera mengakses kamera melalui DirectShow di OpenCV. Jika PyTorch mendeteksi GPU yang mendukung CUDA, skrip akan menggunakannya. Jika CUDA tidak tersedia, skrip akan menggunakan CPU.

### 1. Periksa berkas proyek

Buka terminal di folder yang berisi `app.py`. Pastikan berkas berikut tersedia.

| Berkas | Fungsi |
| --- | --- |
| `app.py` | Menjalankan server Flask, mencari pesanan, dan mengelola sesi pengemasan |
| `camera_counting.py` | Mengambil gambar dari kamera, mendeteksi dan melacak produk, serta mengirim pratinjau |
| `counting_validator.py` | Menentukan batas kardus, memvalidasi pergerakan, dan menangani kejadian yang belum pasti |
| `diagnostic_logger.py` | Mencatat kejadian untuk membantu penelusuran kesalahan |
| `templates/dashboard.html` dan `templates/scanner.html` | Menampilkan dasbor dan halaman pemindai |
| `database.db` | Menyimpan data produk, pesanan, dan rincian pesanan dalam SQLite |
| Bobot model YOLOv8 hasil pelatihan (`.pt`) | Mengenali tiga jenis produk yang didukung |

Untuk menjalankan demo lengkap, siapkan bobot model hasil pelatihan dan basis data yang sudah berisi data pesanan. Jika salah satunya belum ada di folder proyek, minta berkas tersebut dari tim pengembang sebelum menjalankan aplikasi.

### 2. Siapkan lingkungan virtual Python

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install flask requests opencv-python torch torchvision ultralytics lap
```

Jika ingin menggunakan GPU, pilih versi PyTorch yang kompatibel dengan driver NVIDIA pada komputer. Jalankan perintah berikut untuk memeriksa ketersediaan CUDA.

```powershell
.\.venv\Scripts\python.exe -c "import torch; print('CUDA available:', torch.cuda.is_available())"
```

### 3. Atur model dan kamera

- Di `camera_counting.py`, sesuaikan lokasi berkas bobot pada `YOLO(...)`. Misalnya, gunakan `YOLO("best.pt")` jika berkas tersebut berada di folder tempat skrip dijalankan.
- Atur `CAMERA_INDEX` sesuai dengan kamera yang menghadap kardus. Mulai dari `0`, lalu periksa pratinjau saat pesanan aktif.
- Gunakan `http://127.0.0.1:5000` sebagai nilai `BASE_URL` jika server Flask dan skrip kamera berjalan di komputer yang sama.
- Pasang kamera di atas kardus. Di `counting_validator.py`, sesuaikan `box_left`, `box_top`, `box_right`, `box_bottom`, dan `zone_width` agar zona transisi mencakup bibir kardus pada gambar.

### 4. Jalankan server dan kamera

Di terminal pertama, jalankan server Flask.

```powershell
.\.venv\Scripts\python.exe app.py
```

Biarkan terminal pertama tetap terbuka. Buka terminal kedua di folder proyek yang sama, lalu jalankan skrip kamera.

```powershell
.\.venv\Scripts\python.exe camera_counting.py
```

### 5. Uji satu pesanan

1. Buka [dasbor](http://127.0.0.1:5000/dashboard) dan [pemindai](http://127.0.0.1:5000/scanner) di dua tab terpisah pada komputer yang menjalankan Flask.
2. Pindai kode batang pesanan yang terdaftar di basis data. Pastikan dasbor menampilkan produk dan jumlah yang dipesan.
3. Masukkan satu produk yang sesuai dengan pesanan melalui zona transisi. Tahan sebentar di dalam kardus dan pastikan jumlahnya bertambah satu.
4. Keluarkan produk melalui zona transisi. Pastikan jumlahnya kembali ke nilai semula.
5. Masukkan semua produk sesuai pesanan, tinjau pergerakan yang belum terkonfirmasi, lalu akhiri sesi. Pesanan lolos verifikasi jika jumlah setiap jenis produk sesuai dan tidak ada produk di luar pesanan.

## Pemecahan masalah

| Kendala | Langkah pemeriksaan |
| --- | --- |
| Halaman utama hanya menampilkan pesan dari server | Buka `/dashboard` atau `/scanner` secara langsung. |
| Pratinjau kamera tidak muncul | Aktifkan pesanan terlebih dahulu. Pastikan skrip kamera berjalan, indeks kamera sesuai, dan aplikasi lain tidak sedang menggunakan kamera. |
| Model gagal dimuat | Periksa nama berkas bobot dan lokasi folder tempat skrip dijalankan. |
| Pesanan tidak ditemukan | Pastikan Flask membuka `database.db` yang sudah berisi data pesanan. Cocokkan ID pesanan dengan kode batang. |
| Produk terlihat tetapi tidak terhitung | Periksa posisi zona transisi terhadap bibir kardus. Tinjau riwayat pelacakan untuk mengetahui apakah produk sempat tertutup, ada *frame* yang terlewat, atau ID berubah. |

## Keterbatasan dan rencana pengembangan

Pengujian baru mencakup tiga jenis produk dan 20 pesanan. Posisi kamera, kemampuan perangkat, pencahayaan, dan kecepatan pengemasan dapat memengaruhi hasil.

Pada pengujian berikutnya, tim dapat mengulangi gerakan yang sama dengan kecepatan berbeda dan mengatur berapa lama tangan menutupi produk. Tim kemudian dapat mencocokkan waktu pada rekaman video dengan catatan deteksi dan penghitungan untuk menemukan titik terjadinya kesalahan.

---

**BINUS University · School of Computer Science · Artificial Intelligence · Kelompok 13**

Anggota tim proyek ini adalah Averina Aprisa Wahono, Beatrix Alexandra Mulyana, Jessica Sharon, Nikita Ashiilah Lulut, dan Fiqri Ramadhan Tambunan.
