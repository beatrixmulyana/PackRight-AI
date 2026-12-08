
import json
from pathlib import Path
from datetime import datetime


class DiagnosticLogger:

    def __init__(self, enabled=True):
        self.enabled = enabled
        self.file = None
        self.session_key = None

        self.log_dir = Path("diagnostic_logs")
        self.log_dir.mkdir(exist_ok=True)

    def start_session(self, order_id, session_id):

        if not self.enabled:
            return

        session_key = (order_id, session_id)

        if self.session_key == session_key:
            return

        self.close()

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        filename = (
            f"{order_id}_session_{session_id}"
            f"_{timestamp}.jsonl"
        )

        self.file = open(
            self.log_dir / filename,
            "a",
            encoding="utf-8",
            buffering=8192
        )

        self.session_key = session_key

        self.log("SESSION_START")

    def log(self, event, **details):

        if not self.enabled or self.file is None:
            return

        record = {
            "timestamp": datetime.now().isoformat(
                timespec="milliseconds"
            ),
            "order_id": self.session_key[0],
            "session_id": self.session_key[1],
            "event": event,
            **details
        }

        self.file.write(
            json.dumps(record, default=str) + "\n"
        )

    def close(self):

        if self.file is not None:
            self.log("SESSION_END")
            self.file.close()

        self.file = None
        self.session_key = None
