"""Allow running the application with ``python -m radio_streamer``."""

import sys

from .app import main

if __name__ == "__main__":
    sys.exit(main())
