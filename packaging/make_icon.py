# *********************************************************************************** #
#                                                                                     #
#  Copyright (c) 2026 by Bodo Bauer <bb@bb-zone.com>                                  #
#                                                                                     #
#  This program is free software: you can redistribute it and/or modify               #
#  it under the terms of the GNU General Public License as published by               #
#  the Free Software Foundation, either version 3 of the License, or                  #
#  (at your option) any later version.                                                #
#                                                                                     #
#  This program is distributed in the hope that it will be useful,                    #
#  but WITHOUT ANY WARRANTY; without even the implied warranty of                     #
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the                      #
#  GNU General Public License for more details.                                       #
#                                                                                     #
#  You should have received a copy of the GNU General Public License                  #
#  along with this program.  If not, see <http://www.gnu.org/licenses/>.              #
# *********************************************************************************** #

"""Generate the macOS application icon (``packaging/AppIcon.icns``).

The icon is drawn with Qt so it stays sharp at every size and needs no binary
assets in the repository. Run with the project virtualenv:

    .venv/bin/python packaging/make_icon.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication  # noqa: E402

PACKAGING_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PACKAGING_DIR.parent / "src"))

from radio_streamer.icon import render_icon  # noqa: E402

ICONSET_NAME = "AppIcon.iconset"

# (file name, pixel size)
ICONSET_ENTRIES = (
    ("icon_16x16.png", 16),
    ("icon_16x16@2x.png", 32),
    ("icon_32x32.png", 32),
    ("icon_32x32@2x.png", 64),
    ("icon_128x128.png", 128),
    ("icon_128x128@2x.png", 256),
    ("icon_256x256.png", 256),
    ("icon_256x256@2x.png", 512),
    ("icon_512x512.png", 512),
    ("icon_512x512@2x.png", 1024),
)


def build_iconset(destination: Path) -> None:
    """Write every iconset PNG below *destination*."""
    destination.mkdir(parents=True, exist_ok=True)
    for name, size in ICONSET_ENTRIES:
        if not render_icon(size).save(str(destination / name), "PNG"):
            raise SystemExit(f"Cannot write {destination / name}")


def main() -> int:
    """Create ``packaging/AppIcon.icns`` and return the exit code."""
    app = QGuiApplication(sys.argv[:1])  # noqa: F841 - needed for image painting
    icns = PACKAGING_DIR / "AppIcon.icns"
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / ICONSET_NAME
        build_iconset(iconset)
        result = subprocess.run(
            ["iconutil", "--convert", "icns", str(iconset), "-o", str(icns)],
            check=False,
        )
    if result.returncode != 0:
        raise SystemExit("iconutil failed")
    print(f"Wrote {icns}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
