"""The gate check loop: recognize faces and register students inside the
school (appending arrivals to the attendance log).

The loop runs on the gate camera.  Recognized students are appended to the
attendance log (see README.md for the confidence threshold semantics) and,
when a window is shown, a welcome message is drawn on the frame.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import List, Optional

import cv2

from .face_engine import (DEFAULT_CONFIDENCE_THRESHOLD, FaceBox,
                          detect_faces, extract_face, load_face_cascade,
                          predict_face, to_gray)
from .registry import AttendanceLog, StudentRegistry
from .ui import LINE_TYPE, can_show_gui, draw_face_box


@dataclass(frozen=True)
class GateDetection:
    """One face recognized in a gate frame."""

    box: FaceBox
    student_id: int
    name: Optional[str]
    confidence: float

    @property
    def matched(self) -> bool:
        """True when the recognizer identified the student."""
        return self.student_id >= 0 and self.name is not None


def process_frame(frame, registry: StudentRegistry, recognizer,
                  cascade=None) -> List[GateDetection]:
    """Detect and recognize every face in `frame` (BGR or grayscale)."""
    if frame is None or frame.size == 0:
        return []
    detections: List[GateDetection] = []
    gray = to_gray(frame)
    if gray is None:
        return []
    for box in detect_faces(frame, cascade):
        try:
            face = extract_face(gray, box)
        except ValueError:
            continue
        label, confidence = predict_face(recognizer, face)
        name = registry.get(label) if label >= 0 else None
        detections.append(GateDetection(box=box, student_id=label,
                                         name=name, confidence=confidence))
    return detections


def run_gate_check(registry: StudentRegistry, recognizer,
                   attendance: AttendanceLog, camera_index: int = 0,
                   show: bool = True,
                   threshold: float = DEFAULT_CONFIDENCE_THRESHOLD) -> None:
    """Run the gate loop until the user quits (press 'q' when shown).

    Recognized students are appended to the attendance log; the confidence
    threshold is the maximum accepted LBPH distance (lower = stricter).
    """
    camera = cv2.VideoCapture(camera_index)
    if not camera.isOpened():
        camera.release()
        raise RuntimeError(
            "Could not open camera %d. Check the webcam is connected and try again."
            % camera_index
        )
    gui = False
    try:
        cascade = load_face_cascade()
        gui = show and can_show_gui()
        if gui:
            cv2.namedWindow("School gate", cv2.WINDOW_NORMAL)
            cv2.resizeWindow("School gate", 640, 480)
        print("Gate check running. Press 'q' to quit.", flush=True)
        while True:
            ok, frame = camera.read()
            if not ok or frame is None:
                time.sleep(0.05)
                continue
            for det in process_frame(frame, registry, recognizer, cascade):
                if det.matched and det.confidence <= threshold:
                    label = "Welcome, %s" % det.name
                    if attendance.log(det.student_id, det.name, det.confidence):
                        print("[gate] registered %s (id=%d) at gate"
                              % (det.name, det.student_id), flush=True)
                elif det.matched:
                    label = "Uncertain: %s (%.0f/%.0f)" % (det.name, det.confidence, threshold)
                else:
                    label = "Unknown face"
                if gui:
                    draw_face_box(frame, det.box, label, det.matched)
            if gui:
                cv2.putText(frame, "School gate - press q to quit", (10, 25),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, LINE_TYPE)
                cv2.imshow("School gate", frame)
                if (cv2.waitKey(1) & 0xFF) == ord("q"):
                    break
            else:
                time.sleep(0.05)
    finally:
        camera.release()
        if gui:
            cv2.destroyAllWindows()
