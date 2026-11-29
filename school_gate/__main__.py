"""Allow running the system with ``python -m school_gate``."""

import sys

from .main import main

if __name__ == "__main__":
    sys.exit(main())
