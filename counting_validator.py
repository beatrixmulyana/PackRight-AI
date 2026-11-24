
from collections import Counter

class CountingValidator:
    def __init__(self):
        # Contoh koordinat kardus pada frame 640x480
        # Nanti disesuaikan dengan posisi kardus asli
        self.box_left = 150
        self.box_top = 100
        self.box_right = 490
        self.box_bottom = 380

        # Lebar zona di sekitar bibir kardus
        self.zone_width = 20


        # Riwayat tracking setiap barang
        self.tracking_history = {}

        # Nomor frame terakhir yang diproses
        self.current_frame = 0

        # Batas toleransi ID tidak terlihat
        self.max_missing_frames = 10

        # Jumlah produk yang sudah dikonfirmasi masuk
        self.product_counts = {}

        # Catatan kejadian yang membutuhkan verifikasi
        self.uncertain_events = []

        self.class_vote_window = 10

        self.valid_classes = {
            "aqua_600ml",
            "cimory_chocolate_almond",
            "chitato"
        }


    def reset_session(self):

        self.tracking_history.clear()
        self.product_counts.clear()
        self.uncertain_events.clear()
        self.current_frame = 0


    def get_position(self, center_x, center_y):
        # Area dalam kardus (INSIDE)
        if (
            self.box_left + self.zone_width < center_x < self.box_right - self.zone_width
            and self.box_top + self.zone_width < center_y < self.box_bottom - self.zone_width
        ):
            return "INSIDE"

        # Area kardus + zona tepi (ZONE)
        if (
            self.box_left - self.zone_width <= center_x <= self.box_right + self.zone_width
            and self.box_top - self.zone_width <= center_y <= self.box_bottom + self.zone_width
        ):
            return "ZONE"

        # Di luar kardus
        return "OUTSIDE"



    
    def advance_frame(self):
        self.current_frame += 1
        self.check_missing_in()
        self.check_missing_out()


    
    def check_missing_in(self):
        for track_id, history in self.tracking_history.items():

            missing_frames = self.get_missing_frames(track_id)

            if (
                missing_frames > self.max_missing_frames + 1
                and history["direction"] == "IN"
                and not history["counted"]
                and history["last_position"] in ("ZONE", "INSIDE")
                and not self.has_pending_in(track_id)
            ):
                self.uncertain_events.append({
                    "track_id": track_id,
                    "class_name": None,
                    "event": "IN",
                    "frame": self.current_frame,
                    "status": "PENDING",
                    "resolved": False
                })



    def check_missing_out(self):

        for track_id, history in self.tracking_history.items():

            missing_frames = self.get_missing_frames(track_id)

            if (
                missing_frames > self.max_missing_frames + 1
                and history["direction"] in (
                    "OUT", "UNCERTAIN_OUT"
                )
                and history["last_position"] in (
                    "ZONE", "OUTSIDE"
                )
                and not self.has_pending_out(track_id)
            ):

                self.uncertain_events.append({
                    "track_id": track_id,
                    "class_name": history["class_name"],
                    "event": "OUT",
                    "frame": self.current_frame,
                    "status": "PENDING",
                    "resolved": False
                })

                history["direction"] = None
                history["confirm_out_frames"] = 0
                history["identity_uncertain"] = True


    def get_missing_frames(self, track_id):
        history = self.tracking_history.get(track_id)

        if history is None:
            return None

        return self.current_frame - history["last_seen_frame"]



    def calculate_distance(self, x1, y1, x2, y2):
        return (
            (x2 - x1) ** 2 +
            (y2 - y1) ** 2
        ) ** 0.5



    
    def find_possible_id_change(
        self,
        new_track_id,
        class_name,
        center_x,
        center_y
    ):
        candidates = []

        for old_id, history in self.tracking_history.items():
            if old_id == new_track_id:
                continue

            missing = self.get_missing_frames(old_id)

            if missing is None or missing <= 0:
                continue

            if missing > self.max_missing_frames:
                continue

            if history.get("class_name") != class_name:
                continue

            distance = self.calculate_distance(
                history["last_x"],
                history["last_y"],
                center_x,
                center_y
            )

            if distance <= 80:
                candidates.append(old_id)

        return candidates


    
    def get_product_count(self, class_name):
        return self.product_counts.get(class_name, 0)

    def increase_product_count(self, class_name):
        self.product_counts[class_name] = (
            self.get_product_count(class_name) + 1
        )

    def decrease_product_count(self, class_name):
        if self.get_product_count(class_name) > 0:
            self.product_counts[class_name] -= 1
            return True

        return False



    def resolve_uncertain_in(
        self, event_index, confirmed, class_name=None
    ):
        # Validasi index peringatan
        if event_index < 0 or event_index >= len(self.uncertain_events):
            return False

        event = self.uncertain_events[event_index]

        # Pastikan peringatan merupakan IN
        if event["event"] != "IN":
            return False

        # Peringatan tidak boleh diselesaikan dua kali
        if event.get("resolved", False):
            return False

        track_id = event["track_id"]
        history = self.tracking_history.get(track_id)

        if confirmed:

            # Validasi kelas produk
            if class_name not in self.valid_classes:
                return False

            # Cegah double counting
            if history is not None and history["counted"]:
                return False

            # Tambahkan jumlah produk
            self.increase_product_count(class_name)

            # Perbarui riwayat tracking
            if history is not None:
                history["counted"] = True
                history["class_name"] = class_name
                history["class_locked"] = True
                history["class_stable"] = True
                history["identity_uncertain"] = True
                history["direction"] = None
                history["inside_frames"] = 0
                history["outside_frames"] = 0
                history["outside_confirmed"] = False

            event["class_name"] = class_name
            event["status"] = "CONFIRMED"

        else:
            event["status"] = "REJECTED"

            if history is not None:
                history["direction"] = None
                history["inside_frames"] = 0
                history["outside_frames"] = 0
                history["outside_confirmed"] = False

        event["resolved"] = True
        event["resolved_frame"] = self.current_frame

        return True

    
    def resolve_uncertain_out(self, event_index, confirmed):
        if event_index < 0 or event_index >= len(self.uncertain_events):
            return False

        event = self.uncertain_events[event_index]


        if event["event"] != "OUT":
            return False
        
        
        # Mencegah konfirmasi dua kali
        
        if event.get("resolved", False):
            return False

        # OUT lama tidak boleh langsung dikonfirmasi
        if event.get("status") == "NEEDS_REVIEW" and confirmed:
            return False

        if confirmed:

            if not self.decrease_product_count(event["class_name"]):
                return False

            # Identitas barang sejenis menjadi ambigu
            for history in self.tracking_history.values():
                if (
                    history["class_name"] == event["class_name"]
                    and history["counted"]
                ):
                    history["identity_uncertain"] = True

            event["status"] = "CONFIRMED"

        else:
            event["status"] = "REJECTED"

        event["resolved"] = True

        return True


    def has_unresolved_events(self):
        for event in self.uncertain_events:
            if not event.get("resolved", False):
                return True

        return False    



    def has_active_movements(self):

        for history in self.tracking_history.values():

            if history["direction"] in (
                "IN",
                "OUT",
                "UNCERTAIN_OUT"
            ):
                return True

        return False

    def can_finish_packing(self):

        if self.has_unresolved_events():
            return False

        if self.has_active_movements():
            return False

        return True


    def has_pending_in(self, track_id):
        for event in self.uncertain_events:
            if (
                event["track_id"] == track_id
                and event["event"] == "IN"
                and not event.get("resolved", False)
            ):
                return True

        return False


    def resolve_recovered_in(self, track_id, class_name):
        for event in self.uncertain_events:
            if (
                event["track_id"] == track_id
                and event["event"] == "IN"
                and not event.get("resolved", False)
            ):
                event["class_name"] = class_name
                event["status"] = "AUTO_RESOLVED"
                event["resolved"] = True
                event["resolved_frame"] = self.current_frame


    
    def has_pending_out(self, track_id):
        for event in self.uncertain_events:
            if (
                event["track_id"] == track_id
                and event["event"] == "OUT"
                and not event.get("resolved", False)
            ):
                return True

        return False




    
    def update_class_vote(self, history, class_name):
        if history["class_locked"]:
            return

        if class_name is None:
            history["class_stable"] = False
            return

        history["class_votes"].append(class_name)

        history["class_votes"] = (
            history["class_votes"][-self.class_vote_window:]
        )

        votes = Counter(history["class_votes"])

        majority_class, majority_count = votes.most_common(1)[0]

        if majority_count > len(history["class_votes"]) / 2:
            history["class_name"] = majority_class
            history["class_stable"] = True
        else:
            history["class_stable"] = False


    
    

    def update_tracking(self, track_id, center_x, center_y, class_name=None):

        # Tolak kelas produk yang tidak valid
        if class_name not in self.valid_classes:
            return None

        position = self.get_position(center_x, center_y)


        if not hasattr(self, "tracking_history"):
            self.tracking_history = {}

        if track_id not in self.tracking_history:
            self.tracking_history[track_id] = {
                "last_position": position,
                "outside_frames": 1 if position == "OUTSIDE" else 0,
                "inside_frames": 0,
                "confirm_out_frames": 0,
                "outside_confirmed": False,
                "direction": None,
                "counted": False,
                "identity_uncertain": False,
                "last_seen_frame": self.current_frame,
                "class_name": class_name,
                "class_votes": [class_name] if class_name is not None else [],
                "class_locked": False,
                "class_stable": False,
                "last_x": center_x,
                "last_y": center_y,
            }
            return None

        history = self.tracking_history[track_id]

        # Periksa apakah deteksi sempat terputus
        frame_gap = (
            self.current_frame -
            history["last_seen_frame"]
        )

        if frame_gap > 1:
            history["inside_frames"] = 0
            history["confirm_out_frames"] = 0
            history["outside_frames"] = 0
            history["outside_confirmed"] = False

        self.update_class_vote(history, class_name)

        history["last_x"] = center_x
        history["last_y"] = center_y
        history["last_seen_frame"] = self.current_frame
        previous = history["last_position"]

        # SKIPPED ZONE IN
        if (
            previous == "OUTSIDE"
            and position == "INSIDE"
            and history["outside_confirmed"]
            and not history["counted"]
            and not self.has_pending_in(track_id)
            and not self.has_pending_out(track_id)
        ):
            self.uncertain_events.append({
                "track_id": track_id,
                "class_name": history["class_name"],
                "event": "IN",
                "frame": self.current_frame,
                "status": "PENDING",
                "resolved": False
            })

            history["direction"] = None
            history["inside_frames"] = 0
            history["outside_frames"] = 0
            history["outside_confirmed"] = False
            history["last_position"] = position

            return "UNCERTAIN_IN"

        # SKIPPED ZONE OUT
        if (
            previous == "INSIDE"
            and position == "OUTSIDE"
            and (
                history["counted"]
                or self.get_product_count(
                    history["class_name"]
                ) > 0
            )
            and not self.has_pending_out(track_id)
            and not self.has_pending_in(track_id)
        ):
            self.uncertain_events.append({
                "track_id": track_id,
                "class_name": history["class_name"],
                "event": "OUT",
                "frame": self.current_frame,
                "status": "PENDING",
                "resolved": False
            })

            history["direction"] = None
            history["confirm_out_frames"] = 0
            history["inside_frames"] = 0
            history["outside_frames"] = 1
            history["outside_confirmed"] = False
            history["last_position"] = position

            return "UNCERTAIN_OUT"
        
        if position == "OUTSIDE":

            if history["direction"] == "OUT":
                if (
                    history["identity_uncertain"]
                    or self.get_product_count(history["class_name"]) == 0
                ):
                    history["direction"] = "UNCERTAIN_OUT"

            if history["direction"] == "UNCERTAIN_OUT":
                history["confirm_out_frames"] += 1
                history["last_position"] = position


                if history["confirm_out_frames"] >= 5:
                    self.uncertain_events.append({
                        "track_id": track_id,
                        "class_name": history["class_name"],
                        "event": "OUT",
                        "frame": self.current_frame
                    })

                    history["direction"] = None
                    history["confirm_out_frames"] = 0

                    return "UNCERTAIN_OUT"

                return None


            if history["direction"] == "OUT" and history["counted"]:
                history["confirm_out_frames"] += 1

                if history["confirm_out_frames"] >= 5:
                    history["counted"] = False
                    self.decrease_product_count(history["class_name"])
                    history["direction"] = None
                    history["confirm_out_frames"] = 0
                    history["outside_frames"] = 5
                    history["outside_confirmed"] = True
                    history["last_position"] = position
                    return "OUT"

            else:
                if previous == "OUTSIDE":
                    history["outside_frames"] += 1
                else:
                    history["outside_frames"] = 1

                if history["outside_frames"] >= 3:
                    history["outside_confirmed"] = True

                if history["direction"] == "IN":
                    history["direction"] = None
                    history["inside_frames"] = 0
                    history["outside_confirmed"] = False

        
        elif position == "ZONE":
            if previous == "OUTSIDE":
                if (
                    history["outside_confirmed"]
                    and not history["counted"]
                    and not self.has_pending_out(track_id)
                ):
                    history["direction"] = "IN"


            
            elif previous == "INSIDE":
                if (
                    history["counted"]
                    and not history["identity_uncertain"]
                ):
                    history["direction"] = "OUT"

                elif self.get_product_count(history["class_name"]) > 0:
                    history["direction"] = "UNCERTAIN_OUT"


            history["inside_frames"] = 0
            history["confirm_out_frames"] = 0

        
        
        elif position == "INSIDE":

            if self.has_pending_out(track_id):
                self.mark_pending_out_for_review(track_id)

            if history["direction"] == "IN" and not history["counted"]:
                history["inside_frames"] += 1

                if (
                    history["inside_frames"] >= 5
                    and history["class_stable"]
                ):
                    history["counted"] = True
                    history["class_locked"] = True

                    self.increase_product_count(
                        history["class_name"]
                    )

                    self.resolve_recovered_in(
                        track_id,
                        history["class_name"]
                    )

                    history["direction"] = None
                    history["inside_frames"] = 0
                    history["outside_confirmed"] = False
                    history["outside_frames"] = 0
                    history["last_position"] = position
                    return "IN"

            elif history["direction"] in ("OUT", "UNCERTAIN_OUT"):
                history["direction"] = None
                history["confirm_out_frames"] = 0

        history["last_position"] = position
        return None





    def mark_pending_out_for_review(self, track_id):
        for event in self.uncertain_events:
            if (
                event["track_id"] == track_id
                and not event.get("resolved", False)
            ):
                event["status"] = "NEEDS_REVIEW"
























if __name__ == "__main__":
    validator = CountingValidator()

    test_frames = (
        [(5, 100, 200)] * 3 +
        [(5, 150, 200)] * 2 +
        [(5, 220, 200)] * 5 +
        [None] * 30 +
        [(9, 150, 200)] * 4 +
        [(9, 350, 250)] * 5
    )

    events = []

    for frame, obj in enumerate(test_frames, start=1):
        validator.advance_frame()

        if obj is None:
            continue

        track_id, x, y = obj

        event = validator.update_tracking(
            track_id, x, y, "aqua_600ml"
        )

        print(
            f"Frame {frame}: ID={track_id} | "
            f"{validator.get_position(x, y)} | "
            f"Event={event}"
        )

        if event is not None:
            events.append((frame, track_id, event))

    print("\n=== RINGKASAN EVENT ===")
    print(events)

    assert events == [(10, 5, "IN")], (
        f"FAILED: Unexpected events {events}"
    )

    print("TEST ID CHANGE NEAR BOX EDGE: PASS")
