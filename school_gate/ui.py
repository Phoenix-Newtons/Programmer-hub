"""Small GUI helpers shared by the enrollment and gate-check windows."""

from __future__ import annotations

import cv2

from .face_engine import FaceBox

LINE_TYPE = cv2.LINE_AA if hasattr(cv2, "LINE_AA") else cv2.LINE_8


def can_show_gui() -> bool:
    """True when OpenCV can open windows in this environment.

    Headless machines (and sandboxes without X/Wayland) return False; the
    enrollment and gate-check loops then run without a display.
    """
    try:
        name = "school_gate_probe"
        cv2.namedWindow(name, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(name, 160, 120)
        cv2.destroyWindow(name)
        return True
    except Exception:
        return False


def draw_face_box(frame, box: FaceBox, label: str, matched: bool) -> None:
    """Draw a face box and label on `frame` (in place)."""
    color = (0, 255, 0) if matched else (0, 0, 255)
    cv2.rectangle(frame, box.top_left, box.bottom_right, color, 2)
    text_y = box.y - 6
    if text_y < 12:
        text_y = box.y + box.h + 20
    cv2.putText(frame, label, (box.x, text_y), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                color, 2, LINE_TYPE)
