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

"""About dialog: application name, version, build date and components."""

from __future__ import annotations

import os
import platform
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

from PySide6.QtCore import Qt, qVersion
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, __version__
from .icon import app_icon

#: Overrides the build date (set by the packaging script).
BUILD_DATE_ENV = "BBSTREAMER_BUILD_DATE"
#: File written into the bundle by the PyInstaller spec.
BUILD_INFO_FILENAME = "build-info.txt"


def _bundle_dir() -> Optional[Path]:
    """Return the resource directory of a frozen bundle, if we run in one."""
    if not getattr(sys, "frozen", False):
        return None
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) if base else Path(sys.executable).resolve().parent


def build_date() -> str:
    """Return the build timestamp, or the source timestamp for a dev run."""
    override = os.environ.get(BUILD_DATE_ENV)
    if override:
        return override

    base = _bundle_dir()
    if base is not None:
        try:
            text = (base / BUILD_INFO_FILENAME).read_text(encoding="utf-8").strip()
        except OSError:
            text = ""
        if text:
            return text

    source = Path(__file__).resolve().with_name("__init__.py")
    try:
        stamp = datetime.fromtimestamp(source.stat().st_mtime)
    except OSError:
        return "unknown"
    return stamp.strftime("%Y-%m-%d %H:%M")


def _module_version(module_name: str) -> Optional[str]:
    try:
        module = __import__(module_name)
    except Exception:  # pragma: no cover - depends on the environment
        return None
    return getattr(module, "__version__", None)


def _system_name() -> str:
    if sys.platform == "darwin":
        version = platform.mac_ver()[0] or platform.release()
        return f"macOS {version}"
    return f"{platform.system()} {platform.release()}"


def components() -> List[Tuple[str, str]]:
    """Return the ``(label, value)`` rows describing the used components."""
    return [
        ("Python", platform.python_version()),
        ("PySide6", _module_version("PySide6") or "not available"),
        ("Qt", qVersion()),
        ("PyYAML", _module_version("yaml") or "not available"),
        ("Qt Multimedia backend", os.environ.get("QT_MEDIA_BACKEND", "ffmpeg")),
        ("System", _system_name()),
    ]


class AboutDialog(QDialog):
    """macOS-style about panel."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        icon: Optional[QIcon] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setModal(True)
        self.setMinimumWidth(360)

        if icon is None:
            icon = QApplication.windowIcon()
        if icon is None or icon.isNull():
            icon = app_icon()

        logo = QLabel(self)
        logo.setPixmap(icon.pixmap(96, 96))
        logo.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        name_label = QLabel(APP_NAME, self)
        name_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        name_label.setStyleSheet("font-size: 22px; font-weight: 600;")

        version_label = QLabel(f"Version {__version__}", self)
        version_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        version_label.setStyleSheet("color: palette(placeholder-text);")

        build_label = QLabel(f"Build {build_date()}", self)
        build_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        build_label.setStyleSheet("color: palette(placeholder-text);")

        details = QFormLayout()
        details.setContentsMargins(0, 8, 0, 0)
        details.setHorizontalSpacing(16)
        details.setVerticalSpacing(4)
        self._value_labels: List[QLabel] = []
        for label, value in components():
            key = QLabel(label, self)
            key.setStyleSheet("color: palette(placeholder-text);")
            text = QLabel(value, self)
            text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            details.addRow(key, text)
            self._value_labels.append(text)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.Close).setDefault(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 16)
        layout.setSpacing(4)
        layout.addWidget(logo)
        layout.addSpacing(8)
        layout.addWidget(name_label)
        layout.addWidget(version_label)
        layout.addWidget(build_label)
        layout.addSpacing(8)
        layout.addLayout(details)
        layout.addSpacing(12)
        layout.addWidget(buttons)

    def details_text(self) -> str:
        """Return the component values, mostly useful for tests and logging."""
        return "\n".join(label.text() for label in self._value_labels)
