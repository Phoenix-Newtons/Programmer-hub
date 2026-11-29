"""Student enrollment: capture faces from the gate camera and add the student
to the school's student registry, then retrain the recognizer.

Two modes:

* Camera mode (default): the user sees a window and presses SPACE to capture
  faces, or 'q' to cancel.
* Headless/test mode (``image_path`` set): faces are captured from one still
  image file, so enrollment can be exercised without a camera.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import List, Optional

import cv2
import numpy as np

from .face_engine import (FACE_SIZE, create_recognizer, detect_faces,
                          extract_face, load_face_cascade, to_gray,
                          train_recognizer)
from .registry import StudentRegistry
from .ui import LINE_TYPE, can_show_gui, draw_face_box


def _safe_extract(gray, box, face_size):
    """``extract_face`` that returns None instead of raising on a bad crop."""
    try:
        return extract_face(gray, box, face_size)
    except ValueError:
        return None


def _capture_from_camera(camera, cascade, num_captures: int, face_size,
                         gui: bool) -> Optional[List[np.ndarray]]:
    """Capture faces from a camera.

    With a GUI: SPACE captures, 'q' cancels (returns None).  Without a GUI the
    first detected face is captured automatically.

    Returns the list of captured faces (possibly empty); None on cancel.
    """
    captured: List[np.ndarray] = []
    if gui:
        cv2.namedWindow("Enroll student", cv2.WINDOW_NORMAL)
        cv2.resizeWindow("Enroll student", 640, 480)
        print("Press SPACE to capture a face, 'q' to cancel.", flush=True)
    while len(captured) < num_captures:
        ok, frame = camera.read()
        if not ok or frame is None:
            time.sleep(0.02)
            continue
        boxes = detect_faces(frame, cascade)
        if gui:
            gray = to_gray(frame)
            if boxes:
                draw_face_box(frame, boxes[0], "%d/%d" % (len(captured) + 1, num_captures), True)
            cv2.putText(frame, "Press SPACE to capture, 'q' to cancel", (10, 25),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, LINE_TYPE)
            cv2.imshow("Enroll student", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord(" "):
                if boxes:
                    face = _safe_extract(gray, boxes[0], face_size)
                    if face is not None:
                        captured.append(face)
                        print("Captured %d/%d" % (len(captured), num_captures), flush=True)
                else:
                    print("No face detected; try again.", flush=True)
            elif key == ord("q"):
                return None
        else:
            gray = to_gray(frame)
            if gray is None:
                time.sleep(0.05)
                continue
            if boxes:
                face = _safe_extract(gray, boxes[0], face_size)
                if face is not None:
                    captured.append(face)
                    break
            time.sleep(0.05)
    return captured


def enroll_student(registry: StudentRegistry, students_dir, model_path, *,
                   name: str, student_id: Optional[int] = None,
                   camera_index: int = 0, num_captures: int = 3,
                   image_path: Optional[str] = None,
                   face_size=FACE_SIZE) -> Optional[int]:
    """Enroll one student.

    Returns the student id used, or None when the user cancelled interactively.
    Raises RuntimeError when no face could be captured; ValueError on bad
    arguments.
    """
    name = (name or "").strip()
    if not name:
        raise ValueError("A student name is required")
    if num_captures < 1:
        num_captures = 1
    cascade = load_face_cascade()

    # Register the student up front; rolled back if enrollment is cancelled
    # or fails before any photo is saved.
    student_id = registry.add(name, student_id)

    try:
        if image_path:
            frame = cv2.imread(str(image_path))
            if frame is None:
                raise RuntimeError("Could not read image file: %s" % image_path)
            boxes = detect_faces(frame, cascade)
            if not boxes:
                raise RuntimeError("No face detected in %s" % image_path)
            gray = to_gray(frame)
            if gray is None:
                raise RuntimeError("Could not convert image %s to grayscale" % image_path)
            captured = [extract_face(gray, boxes[0], face_size)]
        else:
            camera = cv2.VideoCapture(camera_index)
            if not camera.isOpened():
                raise RuntimeError(
                    "Could not open camera %d. Check the webcam is connected, or "
                    "pass --image to enroll from a still image file." % camera_index
                )
            try:
                captured = _capture_from_camera(
                    camera, cascade, num_captures, face_size, can_show_gui()
                )
            finally:
                camera.release()
                cv2.destroyAllWindows()
    except Exception:
        registry.remove(student_id)
        raise

    if captured is None:
        registry.remove(student_id)
        return None
    if not captured:
        registry.remove(student_id)
        raise RuntimeError(
            "No face was captured. Make sure you are clearly visible to the "
            "camera and try again."
        )

    students_dir = Path(students_dir)
    students_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, face in enumerate(captured, start=1):
        path = students_dir / ("%d_%03d.jpg" % (int(student_id), i))
        cv2.imwrite(str(path), face)
        paths.append(path)

    recognizer = create_recognizer()
    n_trained = train_recognizer(recognizer, students_dir, registry, model_path)
    print("Enrolled %s (student id %d): saved %d photo(s) to %s"
          % (name, student_id, len(paths), students_dir))
    return int(student_id)
