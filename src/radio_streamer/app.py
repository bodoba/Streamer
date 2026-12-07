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

"""Application entry point."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Optional, Sequence

from PySide6.QtWidgets import QApplication, QMessageBox

from . import APP_BUNDLE_ID, APP_DOMAIN, APP_NAME, __version__
from .cache import logo_cache_dir
from .config import ConfigError, ensure_user_config, load_config
from .icon import app_icon
from .ui import MainWindow

LOGGER = logging.getLogger(__name__)


def _parse_args(argv: Optional[Sequence[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="bbstreamer",
        description=f"{APP_NAME} - desktop client for MP3 internet radio streams.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        metavar="FILE",
        help="station configuration file (default: ./.radio.yaml, then ~/.radio.yaml)",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="logging verbosity (default: INFO)",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the GUI and return the process exit code."""
    args = _parse_args(argv)
    # A windowed .app bundle has no console; keep logging from failing.
    if sys.stdout is None or sys.stderr is None:
        devnull = open(os.devnull, "w", encoding="utf-8")
        sys.stdout = sys.stdout or devnull
        sys.stderr = sys.stderr or devnull
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(levelname)s %(name)s: %(message)s",
    )

    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(APP_BUNDLE_ID)
    app.setOrganizationDomain(APP_DOMAIN)
    app.setWindowIcon(app_icon())

    LOGGER.debug("Logo cache: %s", logo_cache_dir())

    config_file = (
        args.config.expanduser() if args.config else ensure_user_config()
    )
    try:
        stations = load_config(config_file)
    except ConfigError as exc:
        LOGGER.error("%s", exc)
        QMessageBox.critical(None, APP_NAME, str(exc))
        return 1

    window = MainWindow(stations, config_file)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
