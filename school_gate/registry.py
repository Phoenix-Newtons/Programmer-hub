"""Student registry and attendance log: small CSV tables.

``StudentRegistry`` maps student ids to names (``data/students.csv``).
``AttendanceLog`` appends arrival records (``data/attendance.csv``).
"""

from __future__ import annotations

import csv
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional


def now_stamp() -> str:
    """Current local time as a sortable ``YYYY-MM-DD HH:MM:SS`` string."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class StudentRegistry:
    """The set of enrolled students: student_id -> name, persisted in a CSV.

    The registry is the school's list of students: every enrollment adds a
    row, and the recognizer's labels (student ids) index into it.
    """

    def __init__(self, path):
        self.path = Path(path)
        self._entries: Dict[int, str] = {}
        self._max_id = 0
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        with self.path.open(newline="") as fh:
            for row in csv.DictReader(fh):
                raw_id = (row.get("student_id") or "").strip()
                name = (row.get("name") or "").strip()
                if not raw_id:
                    continue
                try:
                    student_id = int(raw_id)
                except ValueError:
                    continue
                if name:
                    self._entries[student_id] = name
                self._max_id = max(self._max_id, student_id)

    def next_id(self) -> int:
        """The next free student id."""
        return self._max_id + 1

    def add(self, name: str, student_id: Optional[int] = None) -> int:
        """Add (or overwrite) a student and return the student id."""
        name = (name or "").strip()
        if not name:
            raise ValueError("A student name is required")
        if student_id is None:
            student_id = self.next_id()
        student_id = int(student_id)
        if student_id <= 0:
            raise ValueError("Student ids must be positive integers")
        self._entries[student_id] = name
        self._max_id = max(self._max_id, student_id)
        self._save()
        return student_id

    def remove(self, student_id) -> None:
        """Remove a student from the registry (used when an enrollment is cancelled)."""
        self._entries.pop(int(student_id), None)
        self._save()

    def get(self, student_id) -> Optional[str]:
        """The student's name, or None when the id is not in the registry."""
        return self._entries.get(int(student_id))

    def all(self) -> Dict[int, str]:
        """A copy of the registry: ``{student_id: name}`` sorted by id."""
        return {sid: self._entries[sid] for sid in sorted(self._entries)}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fieldnames = ["student_id", "name", "enrolled_at"]
        with self.path.open("w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            for student_id, name in self.all().items():
                writer.writerow({
                    "student_id": student_id,
                    "name": name,
                    "enrolled_at": now_stamp(),
                })


class AttendanceLog:
    """Append-only arrival log (``data/attendance.csv``).

    ``log()`` writes one row per recognized student and returns True when a
    row was actually written.  A short deduplication window (default 30 s)
    prevents the same student being logged repeatedly while standing at the
    gate; pass ``dedupe_seconds=0`` to disable it.
    """

    FIELDS = ["timestamp", "student_id", "name", "confidence"]

    def __init__(self, path, dedupe_seconds: float = 30.0):
        self.path = Path(path)
        self.dedupe_seconds = dedupe_seconds
        self._last_logged: Dict[int, float] = {}

    def log(self, student_id, name=None, confidence=0.0, dedupe=None) -> bool:
        """Append an arrival row.  Returns True when a row was written."""
        student_id = int(student_id)
        window = self.dedupe_seconds if dedupe is None else dedupe
        now = time.time()
        if now - self._last_logged.get(student_id, float("-inf")) < window:
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        exists = self.path.exists()
        with self.path.open("a", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=self.FIELDS)
            if not exists:
                writer.writeheader()
            writer.writerow({
                "timestamp": now_stamp(),
                "student_id": student_id,
                "name": name or "",
                "confidence": "%.2f" % float(confidence or 0.0),
            })
        self._last_logged[student_id] = now
        return True

    def rows(self) -> List[dict]:
        """All attendance rows as dicts (empty list when the log is empty)."""
        if not self.path.exists():
            return []
        with self.path.open(newline="") as fh:
            return [row for row in csv.DictReader(fh) if row.get("timestamp")]

    def print_table(self, out=None) -> None:
        """Print the attendance log as a small table."""
        out = out or sys.stdout
        rows = self.rows()
        if not rows:
            print("No attendance records yet.", file=out)
            return
        print("Timestamp            Student ID  Name                    Confidence", file=out)
        print("-" * 64, file=out)
        for row in rows:
            print(
                "%(timestamp)s  %(student_id)5s  %(name)-22s  %(confidence)8s" % row,
                file=out,
            )
