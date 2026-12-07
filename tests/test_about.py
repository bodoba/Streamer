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

"""Tests for the about dialog."""

import platform
import sys
from pathlib import Path

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QLabel

from radio_streamer import APP_NAME, __version__, about
from radio_streamer.about import AboutDialog, build_date, components


def test_build_date_uses_environment_override(monkeypatch) -> None:
    monkeypatch.setenv(about.BUILD_DATE_ENV, "2026-01-02 03:04")

    assert build_date() == "2026-01-02 03:04"


def test_build_date_reads_bundle_file(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv(about.BUILD_DATE_ENV, raising=False)
    (tmp_path / about.BUILD_INFO_FILENAME).write_text(
        "2026-05-06 07:08 CET\n", encoding="utf-8"
    )
    monkeypatch.setattr(about, "_bundle_dir", lambda: tmp_path)

    assert build_date() == "2026-05-06 07:08 CET"


def test_build_date_falls_back_to_source_timestamp(monkeypatch) -> None:
    monkeypatch.delenv(about.BUILD_DATE_ENV, raising=False)
    monkeypatch.setattr(about, "_bundle_dir", lambda: None)

    value = build_date()

    assert value != "unknown"
    assert len(value.split()) == 2


def test_components_report_runtime_versions() -> None:
    rows = dict(components())

    assert rows["Python"] == platform.python_version()
    assert rows["PySide6"] != "not available"
    assert rows["Qt"]
    assert rows["PyYAML"] != "not available"
    assert rows["Qt Multimedia backend"]
    assert rows["System"]
    if sys.platform == "darwin":
        assert rows["System"].startswith("macOS ")
    else:
        assert rows["System"].startswith(platform.system())


def test_about_dialog_shows_name_version_and_components(qapp, monkeypatch) -> None:
    monkeypatch.setenv(about.BUILD_DATE_ENV, "2026-07-08 09:10")
    dialog = AboutDialog()

    texts = [label.text() for label in dialog.findChildren(QLabel)]
    assert APP_NAME in texts
    assert f"Version {__version__}" in texts
    assert "Build 2026-07-08 09:10" in texts
    assert platform.python_version() in dialog.details_text()

    dialog.close()


def test_main_window_about_action_opens_dialog(qapp, tmp_path: Path, monkeypatch) -> None:
    import radio_streamer.ui as ui

    window = ui.MainWindow(
        [ui.Station(name="One", url="http://example.com/one.mp3")],
        tmp_path / ".radio.yaml",
    )
    opened = []
    monkeypatch.setattr(ui.AboutDialog, "exec", lambda self: opened.append(self))

    assert window._about_action.menuRole() == QAction.MenuRole.AboutRole

    window._about_action.trigger()

    assert len(opened) == 1
    assert isinstance(opened[0], AboutDialog)

    window.close()
