"""OpenCV-based face detection and recognition for the school gate system.

Detection uses the classic Haar Cascade classifier
(``haarcascade_frontalface_default.xml``), which ships inside the
``opencv-python`` / ``opencv-contrib-python`` packages.  Recognition uses LBPH
(Local Binary Patterns Histogram) from ``opencv-contrib-python``: a classical,
colour-invariant face recognizer that needs no GPU, no internet and works well
with a small number of training photos.

Version notes:

* ``create_recognizer()`` supports OpenCV 5.x (``LBPHFaceRecognizer.create()``)
  and OpenCV 4.x (``LBPHFaceRecognizer_Impl.create()`` / legacy
  ``LBPHFaceRecognizer_create()``).
* Loading a saved model uses ``read()`` (OpenCV 5) with a fallback to
  ``load()`` (older OpenCV).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np


# Canonical size of a face crop, used for training and comparing faces.
FACE_SIZE = (64, 64)

# Default confidence threshold for LBPH.  LBPH reports a *distance*: the
# smaller the value, the closer the match, so a real match is usually far
# below this value.  See README.md for how to tune it.
DEFAULT_CONFIDENCE_THRESHOLD = 60.0

# Margin added around the detected box when cropping the face, as a fraction
# of the box size.
CROP_MARGIN = 0.12


@dataclass(frozen=True)
class FaceBox:
    """A detected face: (x, y, w, h) in the frame's pixel coordinates."""

    x: int
    y: int
    w: int
    h: int

    @property
    def area(self) -> int:
        return self.w * self.h

    @property
    def top_left(self) -> Tuple[int, int]:
        return (self.x, self.y)

    @property
    def bottom_right(self) -> Tuple[int, int]:
        return (self.x + self.w, self.y + self.h)


def load_face_cascade() -> cv2.CascadeClassifier:
    """Load the bundled front-face Haar cascade.

    Raises RuntimeError (with an actionable message) if the XML file is
    missing or fails to load.
    """
    path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    cascade = cv2.CascadeClassifier(path)
    if cascade.empty():
        raise RuntimeError(
            "Could not load the face Haar cascade at %r. Make sure a recent "
            "version of opencv-python / opencv-contrib-python is installed."
            % path
        )
    return cascade


def create_recognizer():
    """Create an LBPH face recognizer (OpenCV 5.x and 4.x spellings)."""
    if getattr(cv2, "face", None) is None:
        raise RuntimeError(
            "The `cv2.face` module is missing: install `opencv-contrib-python` "
            "(the plain `opencv-python` package does not include the face module)."
        )
    for factory in (
        lambda: cv2.face.LBPHFaceRecognizer.create(),       # OpenCV 5.x
        lambda: cv2.face.LBPHFaceRecognizer_Impl.create(),  # OpenCV 4.5+
        lambda: cv2.face.LBPHFaceRecognizer_create(),       # legacy
    ):
        try:
            recognizer = factory()
        except (AttributeError, TypeError):
            continue
        if recognizer is not None:
            return recognizer
    raise RuntimeError(
        "Could not create an LBPH face recognizer. Please install "
        "opencv-contrib-python."
    )


def load_recognizer(model_path: Path):
    """Create a recognizer and load the trained model saved at `model_path`."""
    model_path = Path(model_path)
    if not model_path.exists():
        raise RuntimeError(
            "No trained recognition model found at %s. Enroll students first: "
            "`python school_gate/main.py enroll --name <name>`." % model_path
        )
    recognizer = create_recognizer()
    loaded = False
    for method in ("read", "load"):  # OpenCV 5 renamed load() to read()
        if hasattr(recognizer, method):
            getattr(recognizer, method)(str(model_path))
            loaded = True
            break
    if not loaded:
        raise RuntimeError(
            "The recognizer does not support reading a model file; please "
            "update opencv-contrib-python."
        )
    return recognizer


def to_gray(frame) -> Optional[np.ndarray]:
    """A 2-D grayscale view of `frame` (accepts BGR or grayscale frames).

    Returns None when the frame is empty or missing.
    """
    if frame is None or frame.size == 0:
        return None
    if frame.ndim == 2:
        return frame
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


def detect_faces(frame, cascade: Optional[cv2.CascadeClassifier] = None) -> List[FaceBox]:
    """Detect faces in a frame (BGR or grayscale) and return their boxes,
    largest first."""
    gray = to_gray(frame)
    if gray is None or gray.size == 0:
        return []
    if cascade is None:
        cascade = load_face_cascade()
    gray = cv2.equalizeHist(gray)
    boxes = cascade.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(40, 40),
    )
    faces = [FaceBox(int(x), int(y), int(w), int(h)) for x, y, w, h in boxes]
    faces.sort(key=lambda box: box.area, reverse=True)
    return faces


def extract_face(gray, box: FaceBox, face_size=FACE_SIZE) -> np.ndarray:
    """Crop the face in `gray` (a 2-D grayscale frame) and resize it.

    The crop is slightly larger than the detected box (for context) and
    contrast-equalized, so training and checking use identical preprocessing.
    Raises ValueError when the crop is empty or the frame is not 2-D.
    """
    if gray is None or gray.size == 0 or gray.ndim != 2:
        raise ValueError("extract_face expects a 2-D grayscale frame")
    h, w = gray.shape[:2]
    margin = max(2, int(min(box.w, box.h) * CROP_MARGIN))
    x0 = max(0, box.x - margin)
    y0 = max(0, box.y - margin)
    x1 = min(w, box.x + box.w + margin)
    y1 = min(h, box.y + box.h + margin)
    if x1 - x0 < 8 or y1 - y0 < 8:
        raise ValueError("Face box is too small or outside the frame")
    crop = gray[y0:y1, x0:x1]
    if crop.size == 0:
        raise ValueError("Empty face crop")
    face = cv2.resize(crop, tuple(face_size), interpolation=cv2.INTER_AREA)
    face = cv2.equalizeHist(face)
    return face


def predict_face(recognizer, face) -> Tuple[int, float]:
    """Ask the recognizer to identify `face` (2-D uint8 grayscale array).

    Returns ``(label, confidence)``.  LBPH reports a *distance*: smaller is
    better, and label ``-1`` means the recognizer found no confident match.
    """
    if recognizer is None:
        raise RuntimeError("No recognizer given")
    label, confidence = recognizer.predict(face)
    return int(label), float(confidence)


def build_training_set(students_dir: Path, registry: "StudentRegistry") -> Tuple[List[np.ndarray], List[int]]:
    """Collect ``(face, student_id)`` pairs for every student with saved photos.

    Photos are read from `students_dir`; each student's photos match the
    ``{student_id}_*.jpg`` pattern, so multiple captures per student are
    used for training.
    """
    students_dir = Path(students_dir)
    faces: List[np.ndarray] = []
    labels: List[int] = []
    if not students_dir.is_dir():
        return faces, labels
    for student_id, _name in registry.all().items():
        for path in sorted(students_dir.glob("%d_*.jpg" % int(student_id))):
            img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            if img is None:
                continue
            img = cv2.resize(img, tuple(FACE_SIZE), interpolation=cv2.INTER_AREA)
            img = cv2.equalizeHist(img)
            faces.append(img)
            labels.append(int(student_id))
    return faces, labels


def train_recognizer(recognizer, students_dir: Path, registry: "StudentRegistry",
                     model_path: Path) -> int:
    """Train the recognizer on all student photos and save the model.

    Returns the number of training faces used.  Raises RuntimeError when no
    student photos are available.
    """
    faces, labels = build_training_set(students_dir, registry)
    if not faces:
        raise RuntimeError(
            "No student photos found in %s. Enroll students first: "
            "`python school_gate/main.py enroll --name <name>`." % students_dir
        )
    recognizer.train(faces, np.asarray(labels, dtype=np.int32))
    model_path = Path(model_path)
    model_path.parent.mkdir(parents=True, exist_ok=True)
    recognizer.save(str(model_path))
    return len(faces)
