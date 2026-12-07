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

"""Shared pytest fixtures."""

import os

import pytest

# Qt needs a platform plugin; offscreen works on headless CI and on desktops.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    """Provide a single QApplication for all GUI tests."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture(autouse=True)
def _isolated_cache(monkeypatch, tmp_path):
    """Keep the real ~/Library cache untouched while testing."""
    monkeypatch.setenv("BBSTREAMER_CACHE_DIR", str(tmp_path / "cache"))


class _OfflineLogoFetcher(QObject):
    """Stand-in for the artwork fetcher that never touches the network."""

    logo_fetched = Signal(str, bytes)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.requested: list = []

    def fetch(self, stream_url: str) -> None:
        self.requested.append(stream_url)


@pytest.fixture(autouse=True)
def _no_logo_network(monkeypatch):
    """Keep GUI tests offline; artwork fetching is tested separately."""
    monkeypatch.setattr("radio_streamer.ui.LogoFetcher", _OfflineLogoFetcher)
