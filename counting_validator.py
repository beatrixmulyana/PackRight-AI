
from collections import Counter

class CountingValidator:
    def __init__(self):
        # Koordinat kardus pada frame 640x480
        self.box_left = 200
        self.box_top = 150
        self.box_right = 440
        self.box_bottom = 330
        self.zone_width = 25

        self.in_confirm_frames = 3
        self.out_confirm_frames = 2
        self.out_start_inside_frames = 2
        self.outside_confirm_frames = 2
        self.short_gap = 6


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
                    "class_name": history["class_name"],
                    "event": "IN",
                    "frame": self.current_frame,
                    "status": "PENDING",
                    "resolved": False
                })
                history["direction"] = None
                history["inside_reviewed"] = True
                history["identity_uncertain"] = True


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
                print(f"OUT_MISSING | ID: {track_id} | Gap: {missing_frames}")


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
                history["inside_reviewed"] = True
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

        if len(history["class_votes"]) >= 3 and majority_count > len(history["class_votes"]) / 2:
            history["class_name"] = majority_class
            history["class_stable"] = True
        else:
            history["class_stable"] = False


    
    

    def update_frame(self, detections):
        self.advance_frame()

        detections = list(detections)
        visible = {d[0] for d in detections}
        candidates = {}

        for tid, x, y, cls in detections:

            if tid in self.tracking_history:
                continue

            if cls not in self.valid_classes:
                continue

            matches = []

            for old, h in self.tracking_history.items():

                if old in visible:
                    continue

                if h["identity_uncertain"]:
                    continue

                if h["class_name"] != cls:
                    continue

                if not h["class_stable"]:
                    continue

                if self.has_pending_in(old):
                    print(f"RECOVERY_SKIP | {old} -> {tid} | Pending IN")
                    continue

                if self.has_pending_out(old):
                    continue

                gap = self.get_missing_frames(old)

                if not 1 <= gap <= 10:
                    print(f"RECOVERY_SKIP | {old} -> {tid} | Gap: {gap}")
                    continue

                if not (
                    h["counted"]
                    or h["outside_confirmed"]
                    or h["direction"] == "IN"
                    or (h["direction"] == "OUT" and gap <= self.short_gap)
                ):
                    continue

                distance = self.calculate_distance(
                    h["last_x"],
                    h["last_y"],
                    x,
                    y
                )

                if distance > 80:
                    print(
                        f"RECOVERY_REJECT | {old} -> {tid}"
                        f" | Distance: {distance:.1f}"
                    )
                    continue

                nearby_product = any(
                    t != tid
                    and c == cls
                    and self.calculate_distance(
                        x, y, u, v
                    ) <= 60
                    for t, u, v, c in detections
                )

                if nearby_product:
                    print(
                        f"RECOVERY_REJECT | {old} -> {tid}"
                        f" | Nearby product"
                    )
                    continue

                matches.append(old)

                print(
                    f"RECOVERY_CANDIDATE | {old} -> {tid}"
                    f" | Gap: {gap}"
                    f" | Distance: {distance:.1f}"
                )

            candidates[tid] = matches

        for tid, matches in candidates.items():

            if len(matches) != 1:
                if len(matches) > 1:
                    print(
                        f"RECOVERY_REJECT | ID: {tid}"
                        f" | Multiple candidates"
                    )
                continue

            old = matches[0]

            if sum(
                old in m for m in candidates.values()
            ) != 1:
                continue

            history = self.tracking_history.pop(old)

            self.tracking_history[tid] = history

            print(
                f"ID_RECOVERY | {old} -> {tid}"
                f" | Product: {history['class_name']}"
                f" | Counted: {history['counted']}"
            )

        return [
            (tid, self.update_tracking(tid, x, y, cls))
            for tid, x, y, cls in detections
        ]


    def can_start_out(self, track_id, history, frame_gap, observed_class=None):
        checks = {
            "Class unstable": history["class_stable"],
            "Class mismatch": observed_class is None or observed_class == history["class_name"],
            "Insufficient inside frames": history["inside_frames"] >= self.out_start_inside_frames,
            "Identity uncertain": not history["identity_uncertain"],
            "Frame gap too long": frame_gap <= self.short_gap,
            "Pending IN": not self.has_pending_in(track_id),
            "Pending OUT": not self.has_pending_out(track_id),
            "No recorded stock": self.get_product_count(history["class_name"]) > 0,
        }
        reasons = [reason for reason, ok in checks.items() if not ok]
        if reasons:
            print(f"OUT_REJECT | ID: {track_id} | " + ", ".join(reasons))
        return not reasons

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
                "inside_frames": 1 if position == "INSIDE" else 0,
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

        if frame_gap > self.short_gap:
            if frame_gap > self.max_missing_frames:
                history["identity_uncertain"] = True
                if history["direction"] == "IN":
                    if not self.has_pending_in(track_id):
                        self.uncertain_events.append({"track_id": track_id, "class_name": history["class_name"], "event": "IN", "frame": self.current_frame, "status": "PENDING", "resolved": False})
                    history["inside_reviewed"] = True
                    history["direction"] = None
            history["inside_frames"] = 0
            history["confirm_out_frames"] = 0
            history["outside_frames"] = 0
            history["outside_confirmed"] = False

        self.update_class_vote(history, class_name)

        history["last_x"] = center_x
        history["last_y"] = center_y
        history["last_seen_frame"] = self.current_frame
        previous = history["last_position"]

        # Fast crossing: same ID and recent observations only.
        if (
            previous == "OUTSIDE" and position == "INSIDE"
            and history["outside_confirmed"] and not history["counted"]
            and not self.has_pending_in(track_id)
            and not self.has_pending_out(track_id)
            and not history["identity_uncertain"]
        ):
            history["direction"] = "IN"
            history["inside_frames"] = 0

        if (
            previous == "INSIDE" and position == "OUTSIDE"
            and not self.has_pending_out(track_id)
            and not self.has_pending_in(track_id)
        ):
            if self.can_start_out(track_id, history, frame_gap, class_name):
                history["direction"] = "OUT"
                history["class_locked"] = True
                print(f"OUT_DIRECT_CROSSING | ID: {track_id}")
            elif self.get_product_count(history["class_name"]) > 0:
                history["direction"] = "UNCERTAIN_OUT"
            history["confirm_out_frames"] = 0

        if position == "OUTSIDE":
            history["inside_reviewed"] = False
            history["inside_frames"] = 0

            if history["direction"] == "OUT":
                if (
                    history["identity_uncertain"]
                    or class_name != history["class_name"]
                    or self.get_product_count(history["class_name"]) == 0
                ):
                    history["direction"] = "UNCERTAIN_OUT"

            if history["direction"] == "UNCERTAIN_OUT":
                history["confirm_out_frames"] += 1
                history["last_position"] = position


                if history["confirm_out_frames"] >= self.out_confirm_frames:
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


            if history["direction"] == "OUT":
                history["confirm_out_frames"] += 1

                if history["confirm_out_frames"] >= self.out_confirm_frames:
                    if not self.decrease_product_count(
                        history["class_name"]
                    ):
                        history["direction"] = None
                        history["confirm_out_frames"] = 0
                        history["last_position"] = position
                        return None

                    history["counted"] = False
                    history["class_locked"] = False
                    history["class_votes"] = [class_name]
                    history["class_stable"] = False                    
                    history["direction"] = None
                    history["confirm_out_frames"] = 0
                    history["outside_frames"] = self.outside_confirm_frames
                    history["outside_confirmed"] = True
                    history["last_position"] = position
                    return "OUT"

            else:
                if previous == "OUTSIDE":
                    history["outside_frames"] += 1
                else:
                    history["outside_frames"] = 1

                if history["outside_frames"] >= self.outside_confirm_frames:
                    history["outside_confirmed"] = True
                    if not history["counted"] and not self.has_pending_in(track_id) and not self.has_pending_out(track_id):
                        history["identity_uncertain"] = False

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
                    and not self.has_pending_in(track_id)
                    and not history["identity_uncertain"]
                ):
                    history["direction"] = "IN"


            
            elif previous == "INSIDE":

                if self.can_start_out(
                    track_id, history, frame_gap, class_name
                ):
                    history["direction"] = "OUT"
                    history["class_locked"] = True

                    print(
                        f"OUT_STARTED | ID: {track_id}"
                        f" | Product: {history['class_name']}"
                        f" | Previously Counted: {history['counted']}"
                    )

                elif (
                    self.get_product_count(history["class_name"]) > 0
                    and not self.has_pending_in(track_id)
                    and not self.has_pending_out(track_id)
                ):
                    history["direction"] = "UNCERTAIN_OUT"

            history["inside_frames"] = 0
            history["confirm_out_frames"] = 0

        
        
        elif position == "INSIDE":

            if self.has_pending_out(track_id):
                self.mark_pending_out_for_review(track_id)

            if history["direction"] == "IN" and not history["counted"]:
                history["inside_frames"] += 1

                if (
                    history["inside_frames"] >= self.in_confirm_frames
                    and history["class_stable"]
                    and not history["identity_uncertain"]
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
                    history["inside_frames"] = self.in_confirm_frames
                    history["outside_confirmed"] = False
                    history["outside_frames"] = 0
                    history["last_position"] = position
                    return "IN"

            elif history["direction"] in ("OUT", "UNCERTAIN_OUT"):
                history["direction"] = None
                history["confirm_out_frames"] = 0
                history["inside_frames"] = 1
                if not history["counted"]:
                    history["class_locked"] = False
                print(f"OUT_CANCELLED | ID: {track_id}")

            elif history["direction"] is None:

                if (frame_gap <= self.short_gap
                    and previous == "INSIDE"
                    and history["inside_frames"] >= 1
                    and history["class_stable"]
                    and not self.has_pending_in(track_id)
                    and not self.has_pending_out(track_id)
                    and self.get_product_count(history["class_name"]) > 0):
                    history["identity_uncertain"] = False

                if previous == "INSIDE" and frame_gap <= self.short_gap:
                    history["inside_frames"] += 1
                else:
                    history["inside_frames"] = 1

                if (
                    not history["counted"]
                    and not self.has_pending_in(track_id)
                    and not self.has_pending_out(track_id)
                    and not history.get("inside_reviewed", False)
                    and history["inside_frames"] >= self.in_confirm_frames
                    and history["class_stable"]
                ):

                    if self.get_product_count(
                        history["class_name"]
                    ) > 0:

                        history["inside_reviewed"] = True

                        print(
                            f"INSIDE_OBSERVED | ID: {track_id}"
                            f" | Product: {history['class_name']}"
                        )

                    else:

                        self.uncertain_events.append({
                            "track_id": track_id,
                            "class_name": history["class_name"],
                            "event": "IN",
                            "frame": self.current_frame,
                            "status": "PENDING",
                            "resolved": False
                        })

                        history["inside_reviewed"] = True
                        history["last_position"] = position

                        print(
                            f"DEBUG_UNCERTAIN_IN | ID: {track_id}"
                            f" | Product: {history['class_name']}"
                            f" | Previous: {previous}"
                            f" | Direction: {history['direction']}"
                            f" | Outside confirmed: {history['outside_confirmed']}"
                            f" | Inside frames: {history['inside_frames']}"
                            f" | Class stable: {history['class_stable']}"
                            f" | Identity uncertain: {history['identity_uncertain']}"
                            f" | Frame gap: {frame_gap}"
                        )
                        return "UNCERTAIN_IN"

                    
        history["last_position"] = position
        return None





    def mark_pending_out_for_review(self, track_id):
        for event in self.uncertain_events:
            if (
                event["track_id"] == track_id
                and event["event"] == "OUT"
                and not event.get("resolved", False)
            ):
                event["status"] = "NEEDS_REVIEW"
























if __name__ == "__main__":
    def feed(v, points, tid=1):
        events = []
        for x in points:
            v.advance_frame()
            if x is not None:
                e = v.update_tracking(tid, x, 240, "aqua_600ml")
                if e: events.append(e)
        return events

    v = CountingValidator()
    assert feed(v, [100]*2 + [150] + [250]*3) == ["IN"]
    assert feed(v, [250]*10) == []
    assert v.get_product_count("aqua_600ml") == 1
    assert feed(v, [150] + [100]*3) == ["OUT"]
    assert v.get_product_count("aqua_600ml") == 0
    print("Normal IN / OUT and no double count: PASS")
    v.reset_session()
    assert feed(v, [100]*2 + [250]*3) == ["IN"]
    assert feed(v, [100]*3) == ["OUT"]
    print("Fast crossing IN / OUT: PASS")
    v.reset_session()
    assert feed(v, [100]*2 + [150, 250, None, 250, 250]) == ["IN"]
    print("One missing frame: PASS")
    v.reset_session()
    assert feed(v, [250]*5) == ["UNCERTAIN_IN"]
    assert v.get_product_count("aqua_600ml") == 0
    assert not v.can_finish_packing()
    assert v.resolve_uncertain_in(0, True, "aqua_600ml")
    assert v.get_product_count("aqua_600ml") == 1
    print("Unknown inside ID requires review: PASS")
