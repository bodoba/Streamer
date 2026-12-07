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
