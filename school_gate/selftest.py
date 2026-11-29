"""Offline self-checks (no camera or real students needed).

Run:  python school_gate/selftest.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

if not __package__:
    # Run as `python school_gate/selftest.py ...`: put the repo root on
    # sys.path so the package can be imported absolutely.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np

from school_gate import face_engine, registry


def check(name: str, ok: bool) -> bool:
    print(("PASS  " if ok else "FAIL  ") + name)
    return bool(ok)


def main() -> int:
    ok = True
    ok &= check("haarcascade loads", face_engine.load_face_cascade() is not None)
    ok &= check("LBPH recognizer creates", face_engine.create_recognizer() is not None)

    # Synthetic LBPH train -> predict -> save -> read round trip.
    recognizer = face_engine.create_recognizer()
    rng = np.random.default_rng(42)
    faces = []
    labels = []
    for sid in range(2):
        for _ in range(5):
            faces.append(rng.integers(0, 255, face_engine.FACE_SIZE, dtype=np.uint8))
            labels.append(sid)
    recognizer.train(faces, np.asarray(labels, dtype=np.int32))
    label, confidence = recognizer.predict(faces[0])
    ok &= check("LBPH train/predict returns (label, confidence)",
                isinstance(label, int) and isinstance(confidence, float))

    # extract_face on a synthetic frame.
    frame = np.full((100, 100), 128, dtype=np.uint8)
    frame[30:70, 30:70] = 230
    face = face_engine.extract_face(frame, face_engine.FaceBox(25, 25, 50, 50))
    ok &= check("extract_face resizes crop to FACE_SIZE",
                face is not None
                and face.shape == (face_engine.FACE_SIZE[1], face_engine.FACE_SIZE[0]))

    # detect_faces on the synthetic frame (no face drawn, but must not crash).
    ok &= check("detect_faces returns a list",
                isinstance(face_engine.detect_faces(frame), list))

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        reg = registry.StudentRegistry(tmp / "students.csv")
        sid = reg.add("Test Student")
        ok &= check("StudentRegistry.add + get", reg.get(sid) == "Test Student")
        ok &= check("StudentRegistry reloads from CSV",
                    registry.StudentRegistry(tmp / "students.csv").get(sid) == "Test Student")
        log = registry.AttendanceLog(tmp / "attendance.csv")
        written = log.log(sid, "Test Student", 12.34)
        ok &= check("AttendanceLog.log writes a row", written and len(log.rows()) == 1)
        ok &= check("AttendanceLog dedupes within window",
                    not log.log(sid, "Test Student", 12.34))

    print("\nAll checks passed." if ok else "\nSome checks FAILED.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
