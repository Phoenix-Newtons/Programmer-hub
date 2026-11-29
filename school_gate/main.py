"""Command-line entry point for the school gate system.

Examples:
    python school_gate/main.py enroll --name "Jane Doe"
    python school_gate/main.py check
    python school_gate/main.py list
    python school_gate/main.py attendance
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if not __package__:
    # Run as `python school_gate/main.py ...`: put the repo root on sys.path
    # so the `school_gate` package can be imported absolutely.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from school_gate import enrollment, gate_check  # noqa: E402
from school_gate.face_engine import (DEFAULT_CONFIDENCE_THRESHOLD,  # noqa: E402
                                     load_recognizer)
from school_gate.registry import AttendanceLog, StudentRegistry  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
STUDENTS_DIR = DATA_DIR / "students"
REGISTRY_PATH = DATA_DIR / "students.csv"
MODEL_PATH = DATA_DIR / "recognizer.yaml"
ATTENDANCE_PATH = DATA_DIR / "attendance.csv"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="school_gate",
        description="Face-recognition gate for students: enroll them and log "
                    "their arrivals.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    enroll = sub.add_parser("enroll", help="Enroll a new student from the gate camera.")
    enroll.add_argument("--name", required=True, help="The student's full name.")
    enroll.add_argument("--id", dest="student_id", type=int, default=None,
                        help="Optional student id (default: next free id).")
    enroll.add_argument("--image", default=None,
                        help="Enroll from a still image file instead of the camera.")
    enroll.add_argument("--camera", type=int, default=0,
                        help="Camera index (default 0).")
    enroll.add_argument("--captures", type=int, default=3,
                        help="Number of face captures per enrollment (default 3).")

    check = sub.add_parser("check", help="Run the gate check: recognize faces and log arrivals.")
    check.add_argument("--camera", type=int, default=0, help="Camera index (default 0).")
    check.add_argument("--threshold", type=float, default=None,
                       help="Acceptance threshold (LBPH distance; default %.0f; "
                            "lower = stricter)." % DEFAULT_CONFIDENCE_THRESHOLD)

    sub.add_parser("list", help="List the enrolled students.")
    sub.add_parser("attendance", help="Print the attendance log.")
    return parser


def cmd_enroll(args) -> int:
    registry = StudentRegistry(REGISTRY_PATH)
    try:
        student_id = enrollment.enroll_student(
            registry,
            STUDENTS_DIR,
            MODEL_PATH,
            name=args.name,
            student_id=args.student_id,
            camera_index=args.camera,
            num_captures=args.captures,
            image_path=args.image,
        )
    except Exception as exc:
        print("Enrollment failed: %s" % exc, file=sys.stderr)
        return 1
    if student_id is None:
        print("Enrollment cancelled.")
        return 0
    print("Enrolled %s (student id %d); photos in %s"
          % (registry.get(student_id), student_id, STUDENTS_DIR))
    return 0


def cmd_check(args) -> int:
    registry = StudentRegistry(REGISTRY_PATH)
    if not registry.all():
        print("No students enrolled yet. Run: "
              "python school_gate/main.py enroll --name <name>", file=sys.stderr)
        return 1
    try:
        recognizer = load_recognizer(MODEL_PATH)
        gate_check.run_gate_check(
            registry,
            recognizer,
            AttendanceLog(ATTENDANCE_PATH),
            camera_index=args.camera,
            threshold=args.threshold
            if args.threshold is not None
            else DEFAULT_CONFIDENCE_THRESHOLD,
        )
    except Exception as exc:
        print("Gate check failed: %s" % exc, file=sys.stderr)
        return 1
    return 0


def cmd_list() -> int:
    registry = StudentRegistry(REGISTRY_PATH)
    entries = registry.all()
    print("Enrolled students (%d):" % len(entries))
    for student_id, name in entries.items():
        print("  %4d  %s" % (student_id, name))
    if not entries:
        print("  (none)")
    return 0


def cmd_attendance() -> int:
    AttendanceLog(ATTENDANCE_PATH).print_table()
    return 0


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "enroll":
        return cmd_enroll(args)
    if args.command == "check":
        return cmd_check(args)
    if args.command == "list":
        return cmd_list()
    if args.command == "attendance":
        return cmd_attendance()
    return 2


if __name__ == "__main__":
    sys.exit(main())
