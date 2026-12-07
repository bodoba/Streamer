"""PyInstaller entry script for the macOS application bundle."""

import sys

from radio_streamer.app import main

if __name__ == "__main__":
    sys.exit(main())
