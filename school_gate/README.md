# School gate — student face recognition & registration

A Python/OpenCV system that watches the school entrance: it detects faces,
recognizes students with OpenCV's **LBPH** face recognizer, and registers them
inside the school by appending an arrival to the attendance log
(`data/attendance.csv`). Enrollment adds a student to the school registry
(`data/students.csv`).

* **`enroll`** — capture one or more photos of a student at the gate camera and
  add them to the school's student registry.
* **`check`** — run the gate: when a face is recognized, the student is
  registered in `data/attendance.csv` (with a timestamp); the screen shows
  a welcome message.

## Requirements

- Python 3.8+
- `pip install -r requirements.txt` (installs `opencv-contrib-python-headless` + `numpy`)
- A camera (USB webcam or laptop camera) pointed at the gate entrance

## Quick start

1. Enroll a student:

   ```
   python school_gate/main.py enroll --name "Jane Doe"
   ```

   Open the enrollment window: you should see your face. Press **SPACE** to
   capture a photo (press SPACE up to `--captures` times), then **q** to
   proceed. The recognizer is retrained automatically after enrollment.

2. Run the gate check:

   ```
   python school_gate/main.py check
   ```

   The camera starts; walk up to it. When a face is recognized you'll see
   "Welcome, Jane Doe" and a line is appended to `data/attendance.csv`.
   Press **q** to quit.

3. Inspect:

   ```
   python school_gate/main.py list          # enrolled students
   python school_gate/main.py attendance    # the arrival log
   ```

## Commands

| Command | Description |
| --- | --- |
| `enroll --name NAME [--id ID] [--image file.jpg] [--camera N] [--captures N]` | Add a student and capture their face(s). `--image` enrolls from a still photo instead of the camera (great for testing). |
| `check [--camera N] [--threshold X]` | Run the gate loop until `q` is pressed. `--threshold` sets the acceptance confidence (LBPH distance; default 60). |
| `list` | Print the student registry. |
| `attendance` | Print the attendance log. |

All commands also run as `python -m school_gate <command>`.

## Offline self-checks

```
python school_gate/selftest.py
```

runs recognizer/registry/attendance round trips without a camera or real
students.

## How it works

- **Detection** — `cv2.CascadeClassifier` with the Haar Cascade
  `haarcascade_frontalface_default.xml` that ships with OpenCV.
- **Recognition** — LBPH (Local Binary Patterns Histogram), the classical
  OpenCV face-recognition algorithm from `opencv-contrib`. Colour-invariant,
  works with a handful of training photos, needs no GPU or internet.
- **Model** — the trained model is saved to `data/recognizer.yaml`; every
  enrollment retrains it from the photos in `data/students/`.
- **Data** —
  - `data/students/` — cropped, resized, contrast-equalized face photos named
    `<student_id>_001.jpg`, `<student_id>_002.jpg`, ... (one per capture).
  - `data/students.csv` — the school registry: `student_id, name, enrolled_at`.
  - `data/recognizer.yaml` — the trained LBPH model.
  - `data/attendance.csv` — arrivals: `timestamp, student_id, name, confidence`.

## Tuning recognition

LBPH reports a **distance**: the smaller the number, the closer the match.
A `--threshold` of 60 (default) accepts matches below that value:

- **Raise the threshold** (`--threshold 90`) → stricter: only very close
  matches are accepted.
- **Lower the threshold** (`--threshold 30`) → looser: accept more matches,
  but also more false positives.

Improve recognition itself by enrolling with clear, frontal, well-lit photos
and using `--captures 3` (more training images = more robust matches).

## Limitations & privacy (please read)

- **It's software, not a human gate.** A student should still sign in with the
  school's official process. Treat the attendance log as a register of
  *automatic recognitions* and use manual sign-in when policy requires it.
- **Accuracy depends on conditions.** Poor lighting, backlight or a face at a
  sharp angle can reduce recognition. Always treat "Unknown face" as the
  correct outcome for ambiguous people.
- **Student data is sensitive.** Biometric photos and an arrival log are
  personal data; follow your school's consent, privacy, data-retention and
  security policies (FERPA/GDPR/local equivalents). Store photos and logs on a
  locked machine; consider encryption at rest and deleting data after the
  retention period. Collect consent before enrolling minors.
- **Headless machines.** Without a display the enrollment and gate loops run
  in console mode: they print recognized students instead of drawing windows.
