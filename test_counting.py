
import unittest
from counting_validator import CountingValidator


class TestCountingValidator(unittest.TestCase):

    def setUp(self):
        self.validator = CountingValidator()

    def simulate(self, frames):
        events = []

        for frame_number, objects in enumerate(frames, start=1):
            self.validator.advance_frame()

            if objects is None:
                continue

            for track_id, x, y in objects:
                event = self.validator.update_tracking(
                    track_id, x, y, "aqua_600ml"
                )

                if event is not None:
                    events.append(
                        (frame_number, track_id, event)
                    )

        return events

    def test_01_normal_in(self):
        frames = (
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5
        )

        self.assertEqual(
            self.simulate(frames),
            [(10, 5, "IN")]
        )

    def test_02_normal_in_out(self):
        frames = (
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +
            [[(5, 220, 200)]] * 2 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 100, 200)]] * 5
        )

        self.assertEqual(
            self.simulate(frames),
            [(10, 5, "IN"), (19, 5, "OUT")]
        )

    def test_03_cancel_in(self):
        frames = (
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 100, 200)]] * 5
        )

        self.assertEqual(self.simulate(frames), [])

    def test_04_short_inside(self):
        frames = (
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 2 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 100, 200)]] * 5
        )

        self.assertEqual(self.simulate(frames), [])

    def test_05_temporary_id_loss(self):
        frames = (
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +
            [None] * 3 +
            [[(5, 220, 200)]] * 3
        )

        self.assertEqual(
            self.simulate(frames),
            [(10, 5, "IN")]
        )

    def test_06_long_occlusion_id_change(self):
        frames = (
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +
            [None] * 30 +
            [[(9, 350, 250)]] * 5
        )

        self.assertEqual(
            self.simulate(frames),
            [(10, 5, "IN")]
        )

    def test_07_reposition_inside(self):
        frames = (
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +
            [[(5, 220, 200)]] * 3 +
            [[(5, 150, 200)]] * 4 +
            [[(5, 220, 200)]] * 5
        )

        self.assertEqual(
            self.simulate(frames),
            [(10, 5, "IN")]
        )

    def test_08_id_change_near_edge(self):
        frames = (
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +
            [None] * 30 +
            [[(9, 150, 200)]] * 4 +
            [[(9, 350, 250)]] * 5
        )

        self.assertEqual(
            self.simulate(frames),
            [(10, 5, "IN")]
        )

    def test_09_two_real_products(self):
        frames = (
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +
            [[(8, 100, 200)]] * 3 +
            [[(8, 150, 200)]] * 2 +
            [[(8, 250, 200)]] * 5
        )

        self.assertEqual(
            self.simulate(frames),
            [(10, 5, "IN"), (20, 8, "IN")]
        )


    
    def test_10_out_after_id_change(self):
        frames = (
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +
            [None] * 30 +
            [[(9, 350, 250)]] * 5 +
            [[(9, 150, 200)]] * 2 +
            [[(9, 100, 200)]] * 5
        )


        self.assertEqual(
            self.simulate(frames),
            [(10, 5, "IN"), (52, 9, "UNCERTAIN_OUT")]
        )

        # Jumlah belum boleh berkurang
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Harus ada tepat satu peringatan
        self.assertEqual(
            len(self.validator.uncertain_events),
            1
        )

        # Pastikan isi peringatan benar
        self.assertEqual(
            self.validator.uncertain_events[0],
            {
                "track_id": 9,
                "class_name": "aqua_600ml",
                "event": "OUT",
                "frame": 52
            }
        )



    def test_11_confirm_uncertain_out(self):
        frames = (
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +
            [None] * 30 +
            [[(9, 350, 250)]] * 5 +
            [[(9, 150, 200)]] * 2 +
            [[(9, 100, 200)]] * 5
        )

        self.simulate(frames)

        # Sebelum dikonfirmasi, jumlah masih 1
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Operator mengonfirmasi barang keluar
        result = self.validator.resolve_uncertain_out(0, True)

        self.assertTrue(result)

        # Setelah dikonfirmasi, jumlah menjadi 0
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            0
        )

        # Pastikan peringatan sudah diselesaikan
        self.assertTrue(
            self.validator.uncertain_events[0]["resolved"]
        )

        # Konfirmasi kedua harus ditolak
        result = self.validator.resolve_uncertain_out(0, True)

        self.assertFalse(result)



    def test_12_reject_uncertain_out(self):
        frames = (
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +
            [None] * 30 +
            [[(9, 350, 250)]] * 5 +
            [[(9, 150, 200)]] * 2 +
            [[(9, 100, 200)]] * 5
        )

        self.simulate(frames)

        # Jumlah sebelum konfirmasi
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Operator menolak peringatan OUT
        result = self.validator.resolve_uncertain_out(0, False)

        self.assertTrue(result)

        # Jumlah produk harus tetap 1
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Status harus REJECTED
        self.assertEqual(
            self.validator.uncertain_events[0]["status"],
            "REJECTED"
        )

        # Peringatan sudah diselesaikan
        self.assertTrue(
            self.validator.uncertain_events[0]["resolved"]
        )

        # Peringatan tidak boleh dikonfirmasi ulang
        self.assertFalse(
            self.validator.resolve_uncertain_out(0, True)
        )

        # Jumlah harus tetap 1
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )



    def test_13_old_id_double_out(self):
        frames = (
            # AQUA pertama masuk (ID 5)
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +

            # AQUA kedua masuk (ID 6)
            [[(6, 100, 200)]] * 3 +
            [[(6, 150, 200)]] * 2 +
            [[(6, 250, 200)]] * 5 +

            # Barang tertutup
            [None] * 30 +

            # AQUA pertama muncul dengan ID baru
            [[(9, 350, 250)]] * 5 +

            # AQUA pertama keluar
            [[(9, 150, 200)]] * 2 +
            [[(9, 100, 200)]] * 5
        )

        self.simulate(frames)

        # Sebelum konfirmasi, jumlah masih 2
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            2
        )

        # Konfirmasi AQUA pertama keluar
        self.assertTrue(
            self.validator.resolve_uncertain_out(0, True)
        )

        # Jumlah sekarang 1
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Simulasi ID lama muncul kembali secara keliru
        old_id_frames = (
            [[(5, 220, 200)]] * 5 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 100, 200)]] * 5
        )

        self.simulate(old_id_frames)

        # Jumlah tidak boleh berkurang lagi
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )



    def test_14_out_becomes_uncertain(self):
        frames = (
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +

            [[(6, 100, 200)]] * 3 +
            [[(6, 150, 200)]] * 2 +
            [[(6, 250, 200)]] * 5 +

            [None] * 30 +

            [[(9, 350, 250)]] * 5 +
            [[(9, 150, 200)]] * 2 +
            [[(9, 100, 200)]] * 5
        )

        self.simulate(frames)

        # ID lama mulai bergerak keluar
        self.simulate(
            [[(5, 220, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 100, 200)]] * 2
        )

        # Operator mengonfirmasi OUT dari ID 9
        self.assertTrue(
            self.validator.resolve_uncertain_out(0, True)
        )

        # ID lama melanjutkan proses OUT
        events = self.simulate(
            [[(5, 100, 200)]] * 3
        )

        # Tidak boleh menghasilkan OUT otomatis
        self.assertEqual(
            events,
            [(3, 5, "UNCERTAIN_OUT")]
        )

        # Jumlah AQUA harus tetap 1
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )



    def test_15_normal_reentry(self):
        frames = (
            # Barang masuk
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +

            # Barang keluar
            [[(5, 150, 200)]] * 2 +
            [[(5, 100, 200)]] * 5 +

            # Barang dimasukkan kembali
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5
        )

        events = self.simulate(frames)

        self.assertEqual(
            events,
            [
                (10, 5, "IN"),
                (17, 5, "OUT"),
                (24, 5, "IN")
            ]
        )

        # Jumlah akhir harus tepat 1
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )


    def test_16_reentry_before_resolution(self):
        frames = (
            # Barang masuk dengan ID 5
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +

            # Barang tertutup
            [None] * 30 +

            # Barang muncul dengan ID 9
            [[(9, 350, 250)]] * 5 +

            # Barang keluar
            [[(9, 150, 200)]] * 2 +
            [[(9, 100, 200)]] * 5
        )

        self.simulate(frames)

        # Jumlah masih 1 karena OUT belum dikonfirmasi
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Barang dimasukkan kembali sebelum konfirmasi
        events = self.simulate(
            [[(9, 100, 200)]] * 5 +
            [[(9, 150, 200)]] * 2 +
            [[(9, 220, 200)]] * 5
        )

        # Tidak boleh menghasilkan IN tambahan
        self.assertFalse(
            any(event[2] == "IN" for event in events)
        )

        # Jumlah harus tetap 1
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

    
    def test_17_confirm_out_after_reentry(self):
        frames = (
            # Barang masuk dengan ID 5
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +

            # Barang tertutup
            [None] * 30 +

            # Barang muncul dengan ID 9
            [[(9, 350, 250)]] * 5 +

            # Barang keluar
            [[(9, 150, 200)]] * 2 +
            [[(9, 100, 200)]] * 5
        )

        self.simulate(frames)

        # Barang dimasukkan kembali
        self.simulate(
            [[(9, 100, 200)]] * 5 +
            [[(9, 150, 200)]] * 2 +
            [[(9, 220, 200)]] * 5
        )

        # Jumlah harus tetap 1
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Operator mencoba mengonfirmasi OUT lama
        result = self.validator.resolve_uncertain_out(0, True)

        # Konfirmasi lama harus ditolak
        self.assertFalse(result)

        # Jumlah tidak boleh berkurang
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )


    def test_18_reentry_after_confirmed_out(self):
        frames = (
            # Barang masuk dengan ID 5
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5 +

            # Barang tertutup
            [None] * 30 +

            # Barang muncul dengan ID 9
            [[(9, 350, 250)]] * 5 +

            # Barang keluar
            [[(9, 150, 200)]] * 2 +
            [[(9, 100, 200)]] * 5
        )

        self.simulate(frames)

        # Operator mengonfirmasi OUT
        self.assertTrue(
            self.validator.resolve_uncertain_out(0, True)
        )

        # Jumlah harus menjadi 0
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            0
        )

        # Barang dimasukkan kembali
        events = self.simulate(
            [[(9, 100, 200)]] * 5 +
            [[(9, 150, 200)]] * 2 +
            [[(9, 220, 200)]] * 5
        )

        # Harus menghasilkan satu IN
        self.assertEqual(
            events,
            [(12, 9, "IN")]
        )

        # Jumlah akhir harus 1
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )


    def test_19_wrong_initial_class(self):
        frames = (
            # Frame pertama salah mendeteksi Chitato
            [(5, 100, 200, "chitato")] +

            # Frame berikutnya mendeteksi AQUA
            [(5, 100, 200, "aqua_600ml")] * 2 +
            [(5, 150, 200, "aqua_600ml")] * 2 +
            [(5, 220, 200, "aqua_600ml")] * 5
        )

        events = []

        for track_id, x, y, class_name in frames:
            self.validator.advance_frame()

            event = self.validator.update_tracking(
                track_id, x, y, class_name
            )

            if event is not None:
                events.append(event)

        # Harus menghasilkan tepat satu IN
        self.assertEqual(events, ["IN"])

        # Produk yang dihitung harus AQUA
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Chitato tidak boleh ikut terhitung
        self.assertEqual(
            self.validator.get_product_count("chitato"),
            0
        )


    def test_20_class_lock_after_in(self):
        frames = (
            # AQUA berada di luar
            [(5, 100, 200, "aqua_600ml")] * 3 +

            # AQUA melewati zona
            [(5, 150, 200, "aqua_600ml")] * 2 +

            # AQUA berhasil masuk
            [(5, 220, 200, "aqua_600ml")] * 5 +

            # YOLO mulai salah mendeteksi
            [(5, 220, 200, "chitato")] * 10 +

            # Barang menuju keluar
            [(5, 150, 200, "chitato")] * 2 +

            # Barang berhasil keluar
            [(5, 100, 200, "chitato")] * 5
        )

        events = []

        for track_id, x, y, class_name in frames:
            self.validator.advance_frame()

            event = self.validator.update_tracking(
                track_id, x, y, class_name
            )

            if event is not None:
                events.append(event)

        # Harus menghasilkan satu IN dan satu OUT
        self.assertEqual(events, ["IN", "OUT"])

        # Kelas produk harus tetap AQUA
        self.assertEqual(
            self.validator.tracking_history[5]["class_name"],
            "aqua_600ml"
        )

        # AQUA sudah dikeluarkan
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            0
        )

        # Chitato tidak pernah dimasukkan
        self.assertEqual(
            self.validator.get_product_count("chitato"),
            0
        )



    def test_21_ambiguous_class_vote(self):
        frames = [
            # Barang di luar
            (5, 100, 200, "aqua_600ml"),
            (5, 100, 200, "chitato"),
            (5, 100, 200, "aqua_600ml"),

            # Barang melewati zona
            (5, 150, 200, "chitato"),
            (5, 150, 200, "aqua_600ml"),

            # Barang berada di dalam
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato")
        ]

        events = []

        for track_id, x, y, class_name in frames:
            self.validator.advance_frame()

            event = self.validator.update_tracking(
                track_id, x, y, class_name
            )

            if event is not None:
                events.append(event)

        # Tidak boleh menghasilkan IN
        self.assertNotIn("IN", events)

        # AQUA belum boleh dihitung
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            0
        )

        # Chitato belum boleh dihitung
        self.assertEqual(
            self.validator.get_product_count("chitato"),
            0
        )

        # Kelas belum boleh dikunci
        self.assertFalse(
            self.validator.tracking_history[5]["class_locked"]
        )



    def test_22_recover_from_ambiguous_vote(self):
        frames = [
            # Barang berada di luar
            (5, 100, 200, "aqua_600ml"),
            (5, 100, 200, "chitato"),
            (5, 100, 200, "aqua_600ml"),

            # Barang melewati zona
            (5, 150, 200, "chitato"),
            (5, 150, 200, "aqua_600ml"),

            # Barang berada di dalam
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato")
        ]

        events = []

        for track_id, x, y, class_name in frames:
            self.validator.advance_frame()

            event = self.validator.update_tracking(
                track_id, x, y, class_name
            )

            if event is not None:
                events.append(event)

        # Voting masih ambigu
        self.assertEqual(events, [])

        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            0
        )

        # YOLO mulai konsisten mendeteksi AQUA
        for _ in range(10):
            self.validator.advance_frame()

            event = self.validator.update_tracking(
                5, 220, 200, "aqua_600ml"
            )

            if event is not None:
                events.append(event)

        # Harus menghasilkan tepat satu IN
        self.assertEqual(events, ["IN"])

        # AQUA berhasil dihitung
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Chitato tidak ikut terhitung
        self.assertEqual(
            self.validator.get_product_count("chitato"),
            0
        )

        # Kelas produk sudah terkunci
        self.assertTrue(
            self.validator.tracking_history[5]["class_locked"]
        )


    def test_23_occlusion_before_class_confirmation(self):
        frames = [
            # Barang berada di luar
            (5, 100, 200, "aqua_600ml"),
            (5, 100, 200, "chitato"),
            (5, 100, 200, "aqua_600ml"),

            # Barang melewati zona
            (5, 150, 200, "chitato"),
            (5, 150, 200, "aqua_600ml"),

            # Barang berada di dalam
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato")
        ]

        events = []

        for track_id, x, y, class_name in frames:
            self.validator.advance_frame()

            event = self.validator.update_tracking(
                track_id, x, y, class_name
            )

            if event is not None:
                events.append(event)

        # Barang belum berhasil dihitung
        self.assertEqual(events, [])

        # Barang tertutup selama 30 frame
        for _ in range(30):
            self.validator.advance_frame()

        # Tidak boleh menebak kelas produk
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            0
        )

        self.assertEqual(
            self.validator.get_product_count("chitato"),
            0
        )

        # Harus menghasilkan tepat satu peringatan IN
        pending_events = [
            event
            for event in self.validator.uncertain_events
            if event["event"] == "IN"
            and not event.get("resolved", False)
        ]

        self.assertEqual(len(pending_events), 1)

        self.assertEqual(
            pending_events[0]["track_id"],
            5
        )



    def test_24_recover_from_uncertain_in(self):
        frames = [
            # Barang berada di luar
            (5, 100, 200, "aqua_600ml"),
            (5, 100, 200, "chitato"),
            (5, 100, 200, "aqua_600ml"),

            # Barang melewati zona
            (5, 150, 200, "chitato"),
            (5, 150, 200, "aqua_600ml"),

            # Barang berada di dalam
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato")
        ]

        events = []

        for track_id, x, y, class_name in frames:
            self.validator.advance_frame()

            event = self.validator.update_tracking(
                track_id, x, y, class_name
            )

            if event is not None:
                events.append(event)

        # Barang tertutup selama 30 frame
        for _ in range(30):
            self.validator.advance_frame()

        # Harus ada satu peringatan aktif
        self.assertTrue(
            self.validator.has_pending_in(5)
        )

        # Barang muncul kembali dengan ID yang sama
        for _ in range(10):
            self.validator.advance_frame()

            event = self.validator.update_tracking(
                5, 220, 200, "aqua_600ml"
            )

            if event is not None:
                events.append(event)

        # Harus menghasilkan tepat satu IN
        self.assertEqual(events, ["IN"])

        # AQUA berhasil dihitung
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Chitato tidak boleh ikut dihitung
        self.assertEqual(
            self.validator.get_product_count("chitato"),
            0
        )

        # Peringatan IN harus sudah diselesaikan
        self.assertFalse(
            self.validator.has_pending_in(5)
        )

        # Riwayat peringatan tetap tersimpan
        self.assertEqual(
            len(self.validator.uncertain_events),
            1
        )

        self.assertTrue(
            self.validator.uncertain_events[0]["resolved"]
        )



    def test_25_uncertain_in_with_new_id(self):
        frames = [
            # Barang berada di luar
            (5, 100, 200, "aqua_600ml"),
            (5, 100, 200, "chitato"),
            (5, 100, 200, "aqua_600ml"),

            # Barang melewati zona
            (5, 150, 200, "chitato"),
            (5, 150, 200, "aqua_600ml"),

            # Barang berada di dalam
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato")
        ]

        events = []

        for track_id, x, y, class_name in frames:
            self.validator.advance_frame()

            event = self.validator.update_tracking(
                track_id, x, y, class_name
            )

            if event is not None:
                events.append(event)

        # Barang tertutup selama 30 frame
        for _ in range(30):
            self.validator.advance_frame()

        self.assertTrue(
            self.validator.has_pending_in(5)
        )

        # Barang muncul dengan Tracking ID baru
        for _ in range(15):
            self.validator.advance_frame()

            event = self.validator.update_tracking(
                9, 220, 200, "aqua_600ml"
            )

            if event is not None:
                events.append(event)

        # Tidak boleh langsung menghasilkan IN
        self.assertEqual(events, [])

        # Tidak boleh menebak jumlah produk
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            0
        )

        self.assertEqual(
            self.validator.get_product_count("chitato"),
            0
        )

        # Peringatan ID lama harus tetap aktif
        self.assertTrue(
            self.validator.has_pending_in(5)
        )

        # Tidak boleh membuat peringatan duplikat
        self.assertEqual(
            len(self.validator.uncertain_events),
            1
        )

        # ID baru belum boleh dianggap sudah dihitung
        self.assertFalse(
            self.validator.tracking_history[9]["counted"]
        )



    def test_26_confirm_uncertain_in(self):
        frames = [
            (5, 100, 200, "aqua_600ml"),
            (5, 100, 200, "chitato"),
            (5, 100, 200, "aqua_600ml"),

            (5, 150, 200, "chitato"),
            (5, 150, 200, "aqua_600ml"),

            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato")
        ]

        for track_id, x, y, class_name in frames:
            self.validator.advance_frame()

            self.validator.update_tracking(
                track_id, x, y, class_name
            )

        # Barang tertutup selama 30 frame
        for _ in range(30):
            self.validator.advance_frame()

        # Peringatan harus aktif
        self.assertTrue(
            self.validator.has_pending_in(5)
        )

        # Operator memastikan barang adalah AQUA
        result = self.validator.resolve_uncertain_in(
            0, True, "aqua_600ml"
        )

        self.assertTrue(result)

        # Jumlah AQUA harus bertambah
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Peringatan tidak lagi aktif
        self.assertFalse(
            self.validator.has_pending_in(5)
        )

        # Status peringatan harus CONFIRMED
        self.assertEqual(
            self.validator.uncertain_events[0]["status"],
            "CONFIRMED"
        )

        # Konfirmasi kedua harus ditolak
        result = self.validator.resolve_uncertain_in(
            0, True, "aqua_600ml"
        )

        self.assertFalse(result)

        # Jumlah tidak boleh bertambah lagi
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )


    def test_27_reject_uncertain_in(self):
        frames = [
            # Barang berada di luar
            (5, 100, 200, "aqua_600ml"),
            (5, 100, 200, "chitato"),
            (5, 100, 200, "aqua_600ml"),

            # Barang melewati zona
            (5, 150, 200, "chitato"),
            (5, 150, 200, "aqua_600ml"),

            # Voting masih ambigu
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato")
        ]

        for track_id, x, y, class_name in frames:
            self.validator.advance_frame()

            self.validator.update_tracking(
                track_id, x, y, class_name
            )

        # Barang hilang selama 30 frame
        for _ in range(30):
            self.validator.advance_frame()

        # Peringatan harus aktif
        self.assertTrue(
            self.validator.has_pending_in(5)
        )

        # Operator menolak peringatan
        result = self.validator.resolve_uncertain_in(
            0, False
        )

        self.assertTrue(result)

        # Tidak boleh ada produk yang bertambah
        for class_name in [
            "aqua_600ml",
            "cimory_chocolate_almond",
            "chitato"
        ]:
            self.assertEqual(
                self.validator.get_product_count(class_name),
                0
            )

        # Peringatan tidak lagi aktif
        self.assertFalse(
            self.validator.has_pending_in(5)
        )

        # Status harus REJECTED
        self.assertEqual(
            self.validator.uncertain_events[0]["status"],
            "REJECTED"
        )

        # Peringatan yang ditolak tidak boleh dikonfirmasi ulang
        self.assertFalse(
            self.validator.resolve_uncertain_in(
                0, True, "aqua_600ml"
            )
        )

        # Barang tetap tidak dihitung
        self.assertFalse(
            self.validator.tracking_history[5]["counted"]
        )

        # Pastikan peringatan tidak muncul kembali
        for _ in range(30):
            self.validator.advance_frame()

        self.assertEqual(
            len(self.validator.uncertain_events),
            1
        )

        self.assertFalse(
            self.validator.has_pending_in(5)
        )


    def test_28_invalid_class_confirmation(self):
        frames = [
            # Barang berada di luar
            (5, 100, 200, "aqua_600ml"),
            (5, 100, 200, "chitato"),
            (5, 100, 200, "aqua_600ml"),

            # Barang melewati zona
            (5, 150, 200, "chitato"),
            (5, 150, 200, "aqua_600ml"),

            # Voting masih ambigu
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato")
        ]

        for track_id, x, y, class_name in frames:
            self.validator.advance_frame()

            self.validator.update_tracking(
                track_id, x, y, class_name
            )

        # Barang tertutup selama 30 frame
        for _ in range(30):
            self.validator.advance_frame()

        self.assertTrue(
            self.validator.has_pending_in(5)
        )

        # Daftar kelas yang tidak valid
        invalid_classes = [
            None,
            "",
            "unknown",
            "indomie",
            "AQUA",
            "aqua_600ml "
        ]

        for class_name in invalid_classes:

            with self.subTest(class_name=class_name):

                result = self.validator.resolve_uncertain_in(
                    0, True, class_name
                )

                # Konfirmasi harus ditolak
                self.assertFalse(result)

                # Peringatan harus tetap aktif
                self.assertTrue(
                    self.validator.has_pending_in(5)
                )

                # Tidak boleh ada perubahan jumlah
                self.assertEqual(
                    sum(self.validator.product_counts.values()),
                    0
                )

                # Status tetap PENDING
                self.assertEqual(
                    self.validator.uncertain_events[0]["status"],
                    "PENDING"
                )

        # Konfirmasi dengan kelas yang benar
        self.assertTrue(
            self.validator.resolve_uncertain_in(
                0, True, "aqua_600ml"
            )
        )

        # AQUA berhasil dihitung
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        self.assertFalse(
            self.validator.has_pending_in(5)
        )



    def test_29_reappear_after_manual_confirmation(self):
        frames = [
            # Barang berada di luar
            (5, 100, 200, "aqua_600ml"),
            (5, 100, 200, "chitato"),
            (5, 100, 200, "aqua_600ml"),

            # Barang melewati zona
            (5, 150, 200, "chitato"),
            (5, 150, 200, "aqua_600ml"),

            # Voting masih ambigu
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato")
        ]

        for track_id, x, y, class_name in frames:
            self.validator.advance_frame()

            self.validator.update_tracking(
                track_id, x, y, class_name
            )

        # Barang tertutup selama 30 frame
        for _ in range(30):
            self.validator.advance_frame()

        # Operator mengonfirmasi barang
        self.assertTrue(
            self.validator.resolve_uncertain_in(
                0, True, "aqua_600ml"
            )
        )

        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Barang muncul kembali dan ditata ulang
        events = self.simulate(
            [[(5, 220, 200)]] * 20 +
            [[(5, 150, 200)]] * 4 +
            [[(5, 350, 250)]] * 10
        )

        # Tidak boleh menghasilkan IN atau OUT baru
        self.assertEqual(events, [])

        # Jumlah AQUA harus tetap 1
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Barang tetap dianggap sudah dihitung
        self.assertTrue(
            self.validator.tracking_history[5]["counted"]
        )

        # Kelas produk tetap terkunci
        self.assertTrue(
            self.validator.tracking_history[5]["class_locked"]
        )

        # Tidak boleh ada peringatan aktif
        self.assertFalse(
            self.validator.has_pending_in(5)
        )

        self.assertFalse(
            self.validator.has_pending_out(5)
        )

        # Tidak boleh muncul peringatan tambahan
        self.assertEqual(
            len(self.validator.uncertain_events),
            1
        )


    def test_30_new_id_after_manual_confirmation(self):
        frames = [
            # Barang berada di luar
            (5, 100, 200, "aqua_600ml"),
            (5, 100, 200, "chitato"),
            (5, 100, 200, "aqua_600ml"),

            # Barang melewati zona
            (5, 150, 200, "chitato"),
            (5, 150, 200, "aqua_600ml"),

            # Voting masih ambigu
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato")
        ]

        for track_id, x, y, class_name in frames:
            self.validator.advance_frame()

            self.validator.update_tracking(
                track_id, x, y, class_name
            )

        # Barang tertutup selama 30 frame
        for _ in range(30):
            self.validator.advance_frame()

        # Operator mengonfirmasi AQUA
        self.assertTrue(
            self.validator.resolve_uncertain_in(
                0, True, "aqua_600ml"
            )
        )

        # Jumlah AQUA sudah 1
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Barang muncul dengan ID baru
        # dan ditata ulang di dalam kardus
        events = self.simulate(
            [[(9, 220, 200)]] * 20 +
            [[(9, 150, 200)]] * 4 +
            [[(9, 350, 250)]] * 10
        )

        # Tidak boleh ada counting tambahan
        self.assertEqual(events, [])

        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # ID baru tidak boleh otomatis dianggap
        # sebagai barang yang sudah teridentifikasi
        self.assertFalse(
            self.validator.tracking_history[9]["counted"]
        )

        # Tidak boleh ada peringatan aktif
        pending_events = [
            event
            for event in self.validator.uncertain_events
            if not event.get("resolved", False)
        ]

        self.assertEqual(len(pending_events), 0)

        # Riwayat peringatan tetap satu
        self.assertEqual(
            len(self.validator.uncertain_events),
            1
        )


    def test_31_reentry_after_rejected_in(self):
        frames = [
            # Barang berada di luar
            (5, 100, 200, "aqua_600ml"),
            (5, 100, 200, "chitato"),
            (5, 100, 200, "aqua_600ml"),

            # Barang melewati zona
            (5, 150, 200, "chitato"),
            (5, 150, 200, "aqua_600ml"),

            # Voting masih ambigu
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato"),
            (5, 220, 200, "aqua_600ml"),
            (5, 220, 200, "chitato")
        ]

        for track_id, x, y, class_name in frames:
            self.validator.advance_frame()

            self.validator.update_tracking(
                track_id, x, y, class_name
            )

        # Barang hilang selama 30 frame
        for _ in range(30):
            self.validator.advance_frame()

        # Operator menolak peringatan
        self.assertTrue(
            self.validator.resolve_uncertain_in(
                0, False
            )
        )

        # Jumlah masih 0
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            0
        )

        # Barang kembali terlihat di luar,
        # kemudian benar-benar dimasukkan
        events = self.simulate(
            [[(5, 100, 200)]] * 5 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 10
        )

        # Harus menghasilkan tepat satu IN
        self.assertEqual(
            events,
            [(12, 5, "IN")]
        )

        # Jumlah akhir harus 1
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Peringatan lama tetap REJECTED
        self.assertEqual(
            self.validator.uncertain_events[0]["status"],
            "REJECTED"
        )

        # Tidak boleh ada peringatan aktif
        self.assertFalse(
            self.validator.has_pending_in(5)
        )

        self.assertEqual(
            len(self.validator.uncertain_events),
            1
        )


    def test_32_has_unresolved_events(self):

        # Awalnya tidak ada peringatan
        self.assertFalse(
            self.validator.has_unresolved_events()
        )

        # Simulasi UNCERTAIN_IN
        self.validator.uncertain_events.append({
            "track_id": 5,
            "class_name": None,
            "event": "IN",
            "frame": 20,
            "status": "PENDING",
            "resolved": False
        })

        self.assertTrue(
            self.validator.has_unresolved_events()
        )

        # Simulasi UNCERTAIN_OUT
        self.validator.uncertain_events.append({
            "track_id": 9,
            "class_name": "aqua_600ml",
            "event": "OUT",
            "frame": 30
        })

        self.assertTrue(
            self.validator.has_unresolved_events()
        )

        # Selesaikan peringatan IN
        self.assertTrue(
            self.validator.resolve_uncertain_in(
                0, False
            )
        )

        # Masih ada peringatan OUT
        self.assertTrue(
            self.validator.has_unresolved_events()
        )

        # Selesaikan peringatan OUT
        self.assertTrue(
            self.validator.resolve_uncertain_out(
                1, False
            )
        )

        # Semua peringatan sudah selesai
        self.assertFalse(
            self.validator.has_unresolved_events()
        )

        # Riwayat peringatan tetap tersimpan
        self.assertEqual(
            len(self.validator.uncertain_events),
            2
        )



    def test_33_invalid_yolo_class(self):

        invalid_classes = [
            None,
            "",
            "unknown",
            "person",
            "bottle",
            "indomie"
        ]

        for track_id, class_name in enumerate(
            invalid_classes, start=1
        ):

            with self.subTest(class_name=class_name):

                frames = (
                    [(100, 200)] * 3 +
                    [(150, 200)] * 2 +
                    [(220, 200)] * 5
                )

                events = []

                for x, y in frames:
                    self.validator.advance_frame()

                    event = self.validator.update_tracking(
                        track_id, x, y, class_name
                    )

                    if event is not None:
                        events.append(event)

                # Produk tidak valid tidak boleh dihitung
                self.assertEqual(events, [])

                # Jumlah produk harus tetap 0
                self.assertEqual(
                    sum(self.validator.product_counts.values()),
                    0
                )

                # ID produk tidak valid tidak perlu disimpan
                self.assertNotIn(
                    track_id,
                    self.validator.tracking_history
                )


    def test_34_multiple_product_classes(self):

        products = [
            (5, "aqua_600ml", 180),
            (6, "aqua_600ml", 220),
            (7, "cimory_chocolate_almond", 260),
            (8, "chitato", 300)
        ]

        events = []

        # Seluruh produk bergerak dari luar
        # melewati zona, kemudian masuk kardus
        positions = (
            [100] * 3 +
            [150] * 2 +
            [220] * 5
        )

        for x in positions:

            # Satu kali untuk setiap frame kamera
            self.validator.advance_frame()

            # Empat produk dalam frame yang sama
            for track_id, class_name, y in products:

                event = self.validator.update_tracking(
                    track_id,
                    x,
                    y,
                    class_name
                )

                if event is not None:
                    events.append(
                        (track_id, class_name, event)
                    )

        # Setiap barang menghasilkan satu IN
        self.assertEqual(
            events,
            [
                (5, "aqua_600ml", "IN"),
                (6, "aqua_600ml", "IN"),
                (7, "cimory_chocolate_almond", "IN"),
                (8, "chitato", "IN")
            ]
        )

        # Validasi jumlah masing-masing produk
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            2
        )

        self.assertEqual(
            self.validator.get_product_count("cimory_chocolate_almond"),
            1
        )

        self.assertEqual(
            self.validator.get_product_count("chitato"),
            1
        )

        # Total seluruh produk
        self.assertEqual(
            sum(self.validator.product_counts.values()),
            4
        )

        # Semua produk sudah dihitung
        for track_id, class_name, y in products:

            history = self.validator.tracking_history[track_id]

            self.assertTrue(history["counted"])
            self.assertTrue(history["class_locked"])

            self.assertEqual(
                history["class_name"],
                class_name
            )

        # Tidak ada peringatan yang belum diselesaikan
        self.assertFalse(
            self.validator.has_unresolved_events()
        )


    def test_35_multiple_product_out(self):

        products = [
            (5, "aqua_600ml", 180),
            (6, "aqua_600ml", 220),
            (7, "cimory_chocolate_almond", 260),
            (8, "chitato", 300)
        ]

        # Masukkan seluruh produk
        positions = (
            [100] * 3 +
            [150] * 2 +
            [220] * 5
        )

        for x in positions:
            self.validator.advance_frame()

            for track_id, class_name, y in products:
                self.validator.update_tracking(
                    track_id, x, y, class_name
                )

        # Pastikan awalnya terdapat 4 produk
        self.assertEqual(
            sum(self.validator.product_counts.values()),
            4
        )

        events = []

        # Keluarkan AQUA ID 5 dan Chitato ID 8
        positions_out = (
            [150] * 2 +
            [100] * 5
        )

        for x in positions_out:
            self.validator.advance_frame()

            for track_id, class_name, y in products:

                if track_id in (5, 8):
                    current_x = x
                else:
                    # Produk lain tetap di dalam
                    current_x = 220

                event = self.validator.update_tracking(
                    track_id,
                    current_x,
                    y,
                    class_name
                )

                if event is not None:
                    events.append(
                        (track_id, class_name, event)
                    )

        # Hanya dua produk menghasilkan OUT
        self.assertEqual(
            events,
            [
                (5, "aqua_600ml", "OUT"),
                (8, "chitato", "OUT")
            ]
        )

        # AQUA tersisa 1
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Ultra Milk tidak berubah
        self.assertEqual(
            self.validator.get_product_count("cimory_chocolate_almond"),
            1
        )

        # Chitato sudah dikeluarkan
        self.assertEqual(
            self.validator.get_product_count("chitato"),
            0
        )

        # Total tersisa 2
        self.assertEqual(
            sum(self.validator.product_counts.values()),
            2
        )

        # Produk yang keluar tidak lagi counted
        self.assertFalse(
            self.validator.tracking_history[5]["counted"]
        )

        self.assertFalse(
            self.validator.tracking_history[8]["counted"]
        )

        # Produk di dalam tetap counted
        self.assertTrue(
            self.validator.tracking_history[6]["counted"]
        )

        self.assertTrue(
            self.validator.tracking_history[7]["counted"]
        )

        # Tidak ada peringatan aktif
        self.assertFalse(
            self.validator.has_unresolved_events()
        )


    def test_36_skipped_zone_in(self):

        # Barang terdeteksi di luar selama 3 frame,
        # kemudian langsung berada di dalam kardus
        # tanpa terdeteksi pada ZONE.
        events = self.simulate(
            [[(5, 100, 200)]] * 3 +
            [[(5, 220, 200)]] * 5
        )

        # Barang tidak boleh otomatis dihitung
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            0
        )

        # Harus ada peringatan aktif
        self.assertTrue(
            self.validator.has_unresolved_events()
        )

        # Tidak boleh membuat peringatan berulang
        self.assertEqual(
            len(self.validator.uncertain_events),
            1
        )

        event = self.validator.uncertain_events[0]

        self.assertEqual(event["track_id"], 5)
        self.assertEqual(event["event"], "IN")
        self.assertFalse(event.get("resolved", False))

        # Operator memastikan barang benar-benar masuk
        self.assertTrue(
            self.validator.resolve_uncertain_in(
                0, True, "aqua_600ml"
            )
        )

        # Baru setelah dikonfirmasi, jumlah menjadi 1
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        self.assertFalse(
            self.validator.has_unresolved_events()
        )


    def test_37_skipped_zone_out(self):

        # Masukkan barang secara normal
        events_in = self.simulate(
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5
        )

        self.assertEqual(
            events_in,
            [(10, 5, "IN")]
        )

        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Barang langsung berpindah dari INSIDE
        # ke OUTSIDE tanpa melewati ZONE
        events_out = self.simulate(
            [[(5, 100, 200)]] * 10
        )

        # Jumlah tidak boleh langsung berkurang
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Harus menghasilkan satu UNCERTAIN_OUT
        self.assertEqual(
            len(events_out),
            1
        )

        self.assertEqual(
            events_out[0][2],
            "UNCERTAIN_OUT"
        )

        # Harus ada peringatan aktif
        self.assertTrue(
            self.validator.has_unresolved_events()
        )

        # Tidak boleh ada peringatan ganda
        self.assertEqual(
            len(self.validator.uncertain_events),
            1
        )

        event = self.validator.uncertain_events[0]

        self.assertEqual(event["track_id"], 5)
        self.assertEqual(event["event"], "OUT")
        self.assertEqual(event["class_name"], "aqua_600ml")

        # Operator memastikan barang keluar
        self.assertTrue(
            self.validator.resolve_uncertain_out(
                0, True
            )
        )

        # Jumlah baru berkurang setelah konfirmasi
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            0
        )

        # Tidak ada peringatan aktif
        self.assertFalse(
            self.validator.has_unresolved_events()
        )

        # Konfirmasi kedua harus ditolak
        self.assertFalse(
            self.validator.resolve_uncertain_out(
                0, True
            )
        )

    
    def test_38_interrupted_in_frames(self):

        events = self.simulate(
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 3 +
            [None] * 4 +
            [[(5, 220, 200)]] * 2
        )

        # Belum boleh menghasilkan IN
        self.assertEqual(events, [])

        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            0
        )

        # Baru memiliki 2 frame berturut-turut
        self.assertEqual(
            self.validator.tracking_history[5]["inside_frames"],
            2
        )

        # Tambahkan 3 frame lagi
        events = self.simulate(
            [[(5, 220, 200)]] * 3
        )

        # Sekarang sudah 5 frame berturut-turut
        self.assertEqual(
            events,
            [(3, 5, "IN")]
        )

        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )




    def test_39_interrupted_out_frames(self):

        # Masukkan produk secara normal
        self.simulate(
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5
        )

        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Keluarkan produk, tetapi deteksi terputus
        events = self.simulate(
            [[(5, 150, 200)]] * 2 +
            [[(5, 100, 200)]] * 3 +
            [None] * 4 +
            [[(5, 100, 200)]] * 2
        )

        # Belum boleh menghasilkan OUT
        self.assertEqual(events, [])

        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        self.assertEqual(
            self.validator.tracking_history[5]["confirm_out_frames"],
            2
        )

        # Tambahkan 3 frame lagi
        events = self.simulate(
            [[(5, 100, 200)]] * 3
        )

        self.assertEqual(
            events,
            [(3, 5, "OUT")]
        )

        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            0
        )



    def test_40_long_occlusion_during_out(self):

        # Masukkan barang secara normal
        self.simulate(
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5
        )

        # Barang mulai keluar, kemudian hilang
        self.simulate(
            [[(5, 150, 200)]] * 2 +
            [None] * 30
        )

        # Jumlah belum boleh berkurang
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Harus ada peringatan OUT
        self.assertTrue(
            self.validator.has_pending_out(5)
        )

        self.assertTrue(
            self.validator.has_unresolved_events()
        )

        self.assertEqual(
            len(self.validator.uncertain_events),
            1
        )

        # Barang masih tidak terlihat
        self.simulate([None] * 30)

        # Tidak boleh menghasilkan peringatan ganda
        self.assertEqual(
            len(self.validator.uncertain_events),
            1
        )

        # Operator memastikan barang sudah keluar
        self.assertTrue(
            self.validator.resolve_uncertain_out(
                0, True
            )
        )

        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            0
        )

        self.assertFalse(
            self.validator.has_unresolved_events()
        )


    def test_41_long_occlusion_inside_box(self):

        # Masukkan barang secara normal
        self.simulate(
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5
        )

        # Barang tertutup produk lain
        self.simulate([None] * 100)

        # Barang tetap dihitung
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Tidak boleh ada peringatan
        self.assertFalse(
            self.validator.has_unresolved_events()
        )

        self.assertEqual(
            len(self.validator.uncertain_events),
            0
        )

        self.assertTrue(
            self.validator.tracking_history[5]["counted"]
        )



    def test_42_finish_during_in(self):

        # Belum ada aktivitas
        self.assertTrue(
            self.validator.can_finish_packing()
        )

        # Barang sedang dalam proses masuk
        self.simulate(
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 2
        )

        # IN belum selesai
        self.assertTrue(
            self.validator.has_active_movements()
        )

        self.assertFalse(
            self.validator.can_finish_packing()
        )

        # Selesaikan proses IN
        self.simulate(
            [[(5, 220, 200)]] * 3
        )

        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        self.assertFalse(
            self.validator.has_active_movements()
        )

        self.assertTrue(
            self.validator.can_finish_packing()
        )



    def test_43_finish_during_out(self):

        # Masukkan produk secara normal
        self.simulate(
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5
        )

        self.assertTrue(
            self.validator.can_finish_packing()
        )

        # Barang sedang dikeluarkan
        self.simulate(
            [[(5, 150, 200)]] * 2 +
            [[(5, 100, 200)]] * 2
        )

        # OUT belum selesai
        self.assertTrue(
            self.validator.has_active_movements()
        )

        self.assertFalse(
            self.validator.can_finish_packing()
        )

        # Selesaikan proses OUT
        self.simulate(
            [[(5, 100, 200)]] * 3
        )

        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            0
        )

        self.assertFalse(
            self.validator.has_active_movements()
        )

        self.assertTrue(
            self.validator.can_finish_packing()
        )


    def test_44_finish_with_unresolved_event(self):

        # Barang melewati ZONE terlalu cepat
        self.simulate(
            [[(5, 100, 200)]] * 3 +
            [[(5, 220, 200)]] * 5
        )

        # Terdapat UNCERTAIN_IN
        self.assertTrue(
            self.validator.has_unresolved_events()
        )

        # Finish Packing harus diblokir
        self.assertFalse(
            self.validator.can_finish_packing()
        )

        # Operator mengonfirmasi barang
        self.assertTrue(
            self.validator.resolve_uncertain_in(
                0, True, "aqua_600ml"
            )
        )

        # Semua peringatan selesai
        self.assertFalse(
            self.validator.has_unresolved_events()
        )

        self.assertTrue(
            self.validator.can_finish_packing()
        )


    def test_45_reset_session(self):

        # Masukkan AQUA secara normal
        self.simulate(
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5
        )

        # Produk kedua melewati ZONE terlalu cepat
        self.simulate(
            [[(9, 100, 200)]] * 3 +
            [[(9, 220, 200)]] * 5
        )

        # Pastikan sesi memiliki data
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        self.assertTrue(
            self.validator.has_unresolved_events()
        )

        self.assertGreater(
            self.validator.current_frame,
            0
        )

        # Reset sesi
        self.validator.reset_session()

        # Seluruh data sesi harus kosong
        self.assertEqual(
            self.validator.product_counts,
            {}
        )

        self.assertEqual(
            self.validator.tracking_history,
            {}
        )

        self.assertEqual(
            self.validator.uncertain_events,
            []
        )

        self.assertEqual(
            self.validator.current_frame,
            0
        )

        self.assertFalse(
            self.validator.has_unresolved_events()
        )

        self.assertFalse(
            self.validator.has_active_movements()
        )



    def test_46_reuse_id_after_reset(self):

        frames = (
            [[(5, 100, 200)]] * 3 +
            [[(5, 150, 200)]] * 2 +
            [[(5, 220, 200)]] * 5
        )

        # Sesi pertama
        events = self.simulate(frames)

        self.assertEqual(
            events,
            [(10, 5, "IN")]
        )

        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        # Mulai sesi baru
        self.validator.reset_session()

        # Tracking ID 5 digunakan kembali
        events = self.simulate(frames)

        self.assertEqual(
            events,
            [(10, 5, "IN")]
        )

        # Jumlah harus 1, bukan 2
        self.assertEqual(
            self.validator.get_product_count("aqua_600ml"),
            1
        )

        self.assertFalse(
            self.validator.has_unresolved_events()
        )


    def test_47_preserve_configuration_after_reset(self):

        configuration = {
            "box_left": 120,
            "box_right": 520,
            "box_top": 80,
            "box_bottom": 400,
            "zone_width": 30,
            "max_missing_frames": 15,
            "class_vote_window": 12
        }

        for name, value in configuration.items():
            setattr(self.validator, name, value)

        self.validator.reset_session()

        # Seluruh konfigurasi harus tetap sama
        for name, value in configuration.items():

            self.assertEqual(
                getattr(self.validator, name),
                value
            )

        self.assertEqual(
            self.validator.valid_classes,
            {
                "aqua_600ml",
                "cimory_chocolate_almond",
                "chitato"
            }
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
