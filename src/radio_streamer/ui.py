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

"""Main window for the radio streaming client."""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QEvent, QPointF, QSize, Qt
from PySide6.QtGui import (
    QAction,
    QColor,
    QIcon,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPalette,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QMessageBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QSlider,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME
from .about import AboutDialog
from .artwork import LogoFetcher
from .cache import load_logo
from .config import Station, load_audio_output, save_config
from .icy import IcyMetadataReader
from .player import PAUSED, PLAYING, STOPPED, RadioPlayer, find_output_device
from .settings import SettingsDialog

LOGGER = logging.getLogger(__name__)

_LOGO_SIZE = 240
_ICON_SIZE = QSize(28, 28)


def _gear_path(size: float) -> QPainterPath:
    """Build a gear outline scaled into a ``size`` x ``size`` box."""
    center = size / 2.0
    outer = size * 0.48
    root = size * 0.34
    hole = size * 0.17
    teeth = 8
    per_tooth = 48
    ramp = 0.10

    def smooth(t: float) -> float:
        return t * t * (3.0 - 2.0 * t)

    def blend_at(phase: float) -> float:
        if phase < ramp:
            return smooth(phase / ramp)
        if phase < 0.5 - ramp:
            return 1.0
        if phase < 0.5:
            return 1.0 - smooth((phase - (0.5 - ramp)) / ramp)
        return 0.0

    path = QPainterPath()
    path.setFillRule(Qt.FillRule.OddEvenFill)
    steps = teeth * per_tooth
    for i in range(steps):
        angle = 2.0 * math.pi * i / steps
        phase = (i % per_tooth) / per_tooth
        radius = root + (outer - root) * blend_at(phase)
        x = center + radius * math.sin(angle)
        y = center - radius * math.cos(angle)
        if i == 0:
            path.moveTo(x, y)
        else:
            path.lineTo(x, y)
    path.closeSubpath()
    path.addEllipse(QPointF(center, center), hole, hole)
    return path


def gear_icon(color: Optional[QColor] = None) -> QIcon:
    """Render a gear icon in code, independent of installed fonts."""
    color = QColor(color) if color is not None else QColor(128, 128, 128)
    icon = QIcon()
    for px in (16, 22, 32, 48, 64, 128):
        pixmap = QPixmap(px, px)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawPath(_gear_path(float(px)))
        painter.end()
        icon.addPixmap(pixmap)
    return icon


class MainWindow(QMainWindow):
    """Show the station list, playback controls and the current station."""

    def __init__(
        self,
        stations: List[Station],
        config_file: Path,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._stations = list(stations)
        self._config_file = Path(config_file)
        self._selected_index = -1
        self._playing_index: Optional[int] = None
        self._now_playing = ""
        self._logo_cache: Dict[int, Optional[QPixmap]] = {}
        self._fetched_logos: Dict[str, QPixmap] = {}
        self._logo_requests: set = set()

        self._player = RadioPlayer(self)
        self._player.state_changed.connect(self._on_state_changed)
        self._player.error_occurred.connect(self._on_error)
        self._player.stream_info_changed.connect(self._on_stream_info_changed)

        self._metadata_reader = IcyMetadataReader(self)
        self._metadata_reader.title_changed.connect(self._on_title_changed)

        self._logo_fetcher = LogoFetcher(self)
        self._logo_fetcher.logo_fetched.connect(self._on_logo_fetched)

        self._about_action = QAction(f"About {APP_NAME}", self)
        self._about_action.setMenuRole(QAction.MenuRole.AboutRole)
        self._about_action.triggered.connect(self._show_about)

        self._settings_action = QAction(self._settings_icon(), "&Settings…", self)
        self._settings_action.setShortcut(QKeySequence.StandardKey.Preferences)
        self._settings_action.setMenuRole(QAction.MenuRole.PreferencesRole)
        self._settings_action.setToolTip("Settings (Cmd+,)")
        self._settings_action.triggered.connect(self._open_settings)

        self._restore_output_device()

        self.setWindowTitle(APP_NAME)
        self.resize(760, 560)
        self._build_ui()
        self._build_menu()
        self._prime_logo_cache()
        self._populate_station_list()

        if self._stations:
            self._station_list.setCurrentRow(0)
            for index in range(len(self._stations)):
                self._maybe_fetch_logo(index)

    # ------------------------------------------------------------------ UI
    def _settings_icon(self) -> QIcon:
        """Return the gear icon, drawn in code so it never depends on fonts."""
        return gear_icon(self.palette().color(QPalette.ColorRole.WindowText))

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 (Qt naming)
        if event.type() == QEvent.Type.PaletteChange and hasattr(
            self, "_settings_action"
        ):
            self._settings_action.setIcon(self._settings_icon())
        super().changeEvent(event)

    def _build_ui(self) -> None:
        central = QWidget(self)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(16, 12, 16, 16)
        outer.setSpacing(12)

        body = QHBoxLayout()
        body.setSpacing(20)
        body.addWidget(self._build_station_panel(), 0)
        body.addWidget(self._build_detail_panel(), 1)
        outer.addLayout(body, 1)
        outer.addLayout(self._build_controls())

        self.setCentralWidget(central)

    def _build_station_panel(self) -> QWidget:
        panel = QWidget(self)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        caption = QLabel("Stations", panel)
        caption.setStyleSheet("font-weight: 600;")
        layout.addWidget(caption)

        self._station_list = QListWidget(panel)
        self._station_list.setIconSize(_ICON_SIZE)
        self._station_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._station_list.setMinimumWidth(240)
        self._station_list.currentRowChanged.connect(self._on_station_selected)
        self._station_list.itemDoubleClicked.connect(self._on_station_activated)
        layout.addWidget(self._station_list, 1)
        return panel

    def _build_detail_panel(self) -> QWidget:
        panel = QWidget(self)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self._logo_label = QLabel(panel)
        self._logo_label.setFixedSize(_LOGO_SIZE, _LOGO_SIZE)
        self._logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._logo_label.setStyleSheet(
            "background-color: palette(base);"
            "border: 1px solid palette(mid);"
            "border-radius: 12px;"
        )
        layout.addWidget(self._logo_label, 0, Qt.AlignmentFlag.AlignHCenter)

        self._name_label = QLabel(panel)
        self._name_label.setStyleSheet("font-size: 22px; font-weight: 600;")
        self._name_label.setWordWrap(True)
        layout.addWidget(self._name_label)

        now_playing_caption = QLabel("NOW PLAYING", panel)
        now_playing_caption.setStyleSheet(
            "font-size: 10px; font-weight: 600; color: palette(placeholder-text);"
        )
        layout.addWidget(now_playing_caption)

        self._now_playing_label = QLabel(panel)
        self._now_playing_label.setStyleSheet("font-size: 15px;")
        self._now_playing_label.setWordWrap(True)
        self._now_playing_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        layout.addWidget(self._now_playing_label)

        self._stream_info_label = QLabel(panel)
        self._stream_info_label.setStyleSheet("font-size: 11px; color: palette(placeholder-text);")
        layout.addWidget(self._stream_info_label)

        self._url_label = QLabel(panel)
        self._url_label.setStyleSheet("font-size: 10px; color: palette(placeholder-text);")
        self._url_label.setWordWrap(True)
        self._url_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self._url_label)

        layout.addStretch(1)

        self._status_label = QLabel(panel)
        self._status_label.setStyleSheet("font-size: 11px; color: palette(placeholder-text);")
        layout.addWidget(self._status_label)
        return panel

    def _build_controls(self) -> QHBoxLayout:
        controls = QHBoxLayout()
        controls.setSpacing(8)

        style = self.style()
        self._play_button = QPushButton("Play", self)
        self._play_button.setIcon(style.standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self._play_button.clicked.connect(self._on_play)

        self._pause_button = QPushButton("Pause", self)
        self._pause_button.setIcon(style.standardIcon(QStyle.StandardPixmap.SP_MediaPause))
        self._pause_button.clicked.connect(self._on_pause)

        self._stop_button = QPushButton("Stop", self)
        self._stop_button.setIcon(style.standardIcon(QStyle.StandardPixmap.SP_MediaStop))
        self._stop_button.clicked.connect(self._on_stop)

        for button in (self._play_button, self._pause_button, self._stop_button):
            button.setMinimumWidth(96)
            controls.addWidget(button)

        controls.addStretch(1)

        volume_caption = QLabel("Volume", self)
        volume_caption.setStyleSheet("font-size: 11px; color: palette(placeholder-text);")
        controls.addWidget(volume_caption)

        self._volume_slider = QSlider(Qt.Orientation.Horizontal, self)
        self._volume_slider.setRange(0, 100)
        self._volume_slider.setValue(80)
        self._volume_slider.setFixedWidth(140)
        self._volume_slider.valueChanged.connect(
            lambda value: self._player.set_volume(value / 100.0)
        )
        controls.addWidget(self._volume_slider)

        self._mute_button = QPushButton(self)
        self._mute_button.setCheckable(True)
        self._mute_button.setFixedWidth(36)
        self._mute_button.setToolTip("Mute output")
        self._mute_button.setIcon(style.standardIcon(QStyle.StandardPixmap.SP_MediaVolume))
        self._mute_button.toggled.connect(self._on_mute_toggled)
        controls.addWidget(self._mute_button)

        self._settings_button = QToolButton(self)
        self._settings_button.setObjectName("settingsButton")
        self._settings_button.setDefaultAction(self._settings_action)
        self._settings_button.setAutoRaise(True)
        self._settings_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self._settings_button.setIconSize(QSize(20, 20))
        self._settings_button.setFixedSize(36, 28)
        self._settings_button.setToolTip("Settings (Cmd+,)")
        controls.addWidget(self._settings_button)

        self._set_controls_enabled(STOPPED)
        return controls

    def _on_mute_toggled(self, muted: bool) -> None:
        self._player.set_muted(muted)
        icon = QStyle.StandardPixmap.SP_MediaVolumeMuted if muted else QStyle.StandardPixmap.SP_MediaVolume
        self._mute_button.setIcon(self.style().standardIcon(icon))
        self._mute_button.setToolTip("Unmute output" if muted else "Mute output")

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction(self._about_action)
        file_menu.addSeparator()
        file_menu.addAction(self._settings_action)
        file_menu.addSeparator()

        quit_action = QAction("&Quit", self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        playback_menu = self.menuBar().addMenu("&Playback")

        play_action = QAction("&Play", self)
        play_action.setShortcut(QKeySequence("Space"))
        play_action.triggered.connect(self._on_play)
        playback_menu.addAction(play_action)

        pause_action = QAction("Pa&use", self)
        pause_action.setShortcut(QKeySequence("Shift+Space"))
        pause_action.triggered.connect(self._on_pause)
        playback_menu.addAction(pause_action)

        stop_action = QAction("&Stop", self)
        stop_action.setShortcut(QKeySequence("Ctrl+."))
        stop_action.triggered.connect(self._on_stop)
        playback_menu.addAction(stop_action)

    def _show_about(self) -> None:
        AboutDialog(self, self.windowIcon()).exec()

    # -------------------------------------------------------------- settings
    def _populate_station_list(self) -> None:
        """Rebuild the station list from :attr:`_stations`."""
        self._station_list.blockSignals(True)
        self._station_list.clear()
        for index, station in enumerate(self._stations):
            item = QListWidgetItem(station.name)
            logo = self._logo_pixmap(index)
            if logo is not None:
                item.setIcon(QIcon(logo))
            item.setToolTip(station.url)
            self._station_list.addItem(item)
        self._station_list.blockSignals(False)

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self._stations, self._player, self._config_file, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        stations = dialog.stations()
        try:
            save_config(self._config_file, stations, dialog.audio_output())
        except OSError as exc:
            QMessageBox.critical(
                self,
                "Cannot Save Settings",
                f"Could not write {self._config_file}:\n{exc}",
            )
            return

        self._apply_stations(stations)

    def _restore_output_device(self) -> None:
        """Apply the output device saved in the configuration file."""
        key = load_audio_output(self._config_file)
        if not key:
            return
        device = find_output_device(key, self._player.output_devices())
        if device is None:
            LOGGER.warning("Saved audio output %r is not available", key)
            return
        self._player.set_output_device(device)

    def _apply_stations(self, stations: List[Station]) -> None:
        """Replace the station list, keeping playback when possible."""
        selected = self._selected_index
        playing_url = None
        if self._playing_index is not None and 0 <= self._playing_index < len(self._stations):
            playing_url = self._stations[self._playing_index].url

        self._stations = list(stations)
        self._logo_cache.clear()
        self._populate_station_list()

        if self._stations:
            row = min(max(selected, 0), len(self._stations) - 1)
            self._station_list.setCurrentRow(row)
        else:
            self._selected_index = -1
            self._update_detail()

        if playing_url is not None:
            new_playing = next(
                (index for index, station in enumerate(self._stations) if station.url == playing_url),
                None,
            )
            if new_playing is None:
                self._on_stop()
            else:
                self._playing_index = new_playing
                self._update_detail()
        else:
            self._playing_index = None

        self._set_controls_enabled(self._player.state)
        for index in range(len(self._stations)):
            self._maybe_fetch_logo(index)

    # ------------------------------------------------------------- playback
    def _on_play(self) -> None:
        index = self._selected_index
        if index < 0:
            return

        station = self._stations[index]
        if self._playing_index != index:
            self._start_station(index)
        else:
            self._player.play()
            self._metadata_reader.start(station.url)
            self._status_label.setText("Connecting…")

    def _on_pause(self) -> None:
        if self._player.state == PLAYING:
            self._player.pause()
            self._metadata_reader.stop()

    def _on_stop(self) -> None:
        self._metadata_reader.stop()
        self._player.stop()
        self._playing_index = None
        self._now_playing = ""
        self._stream_info_label.clear()
        self._update_detail()
        self._status_label.setText("Stopped")

    def _start_station(self, index: int) -> None:
        station = self._stations[index]
        self._playing_index = index
        self._now_playing = ""
        self._stream_info_label.clear()
        self._player.play(station.url)
        self._metadata_reader.start(station.url)
        self._status_label.setText("Connecting…")
        self._update_detail()

    def _on_station_activated(self, item: QListWidgetItem) -> None:
        index = self._station_list.row(item)
        if index >= 0:
            self._station_list.setCurrentRow(index)
            self._start_station(index)

    # -------------------------------------------------------------- signals
    def _on_station_selected(self, index: int) -> None:
        self._selected_index = index
        self._update_detail()
        self._set_controls_enabled(self._player.state)

    def _on_state_changed(self, state: str) -> None:
        self._set_controls_enabled(state)
        labels = {PLAYING: "Playing", PAUSED: "Paused", STOPPED: "Stopped"}
        self._status_label.setText(labels.get(state, "Stopped"))
        if state == PLAYING and self._playing_index == self._selected_index:
            self._update_detail()

    def _on_error(self, message: str) -> None:
        self._metadata_reader.stop()
        self._playing_index = None
        self._now_playing = ""
        self._status_label.setText(f"Playback error: {message}")
        self._update_detail()

    def _on_title_changed(self, title: str) -> None:
        self._now_playing = title
        if self._playing_index is not None and self._playing_index == self._selected_index:
            self._now_playing_label.setText(title)

    def _on_stream_info_changed(self, info: str) -> None:
        if self._playing_index is not None and self._playing_index == self._selected_index:
            self._stream_info_label.setText(info)

    # --------------------------------------------------------------- helpers
    def _update_detail(self) -> None:
        index = self._selected_index
        if index < 0 or index >= len(self._stations):
            self._name_label.clear()
            self._url_label.clear()
            self._now_playing_label.clear()
            self._stream_info_label.clear()
            self._logo_label.clear()
            return

        station = self._stations[index]
        self._name_label.setText(station.name)
        self._url_label.setText(station.url)
        self._maybe_fetch_logo(index)
        self._show_logo(index)

        if index == self._playing_index:
            self._now_playing_label.setText(self._now_playing or "Waiting for track information…")
        else:
            self._now_playing_label.setText("Not playing")
            self._stream_info_label.clear()

    def _show_logo(self, index: int) -> None:
        pixmap = self._logo_pixmap(index)
        if pixmap is None:
            self._logo_label.clear()
            self._logo_label.setText("♫")
            self._logo_label.setStyleSheet(
                "background-color: palette(base);"
                "border: 1px solid palette(mid);"
                "border-radius: 12px;"
                "font-size: 72px;"
                "color: palette(placeholder-text);"
            )
            return

        self._logo_label.setText("")
        self._logo_label.setStyleSheet(
            "background-color: palette(base);"
            "border: 1px solid palette(mid);"
            "border-radius: 12px;"
        )
        self._logo_label.setPixmap(
            pixmap.scaled(
                _LOGO_SIZE - 20,
                _LOGO_SIZE - 20,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _logo_pixmap(self, index: int) -> Optional[QPixmap]:
        station = self._stations[index]
        if station.logo is not None:
            if index not in self._logo_cache:
                pixmap = QPixmap(str(station.logo))
                if pixmap.isNull():
                    LOGGER.warning("Cannot load logo for %s: %s", station.name, station.logo)
                    pixmap = None
                self._logo_cache[index] = pixmap
            return self._logo_cache[index]
        return self._fetched_logos.get(station.url)

    def _prime_logo_cache(self) -> None:
        """Load previously cached artwork so startup needs no network."""
        for station in self._stations:
            if station.logo is not None or station.url in self._fetched_logos:
                continue
            data = load_logo(station.url)
            if data is None:
                continue
            pixmap = QPixmap()
            if pixmap.loadFromData(data):
                self._fetched_logos[station.url] = pixmap

    def _maybe_fetch_logo(self, index: int) -> None:
        """Look up artwork from the stream if the config has no logo."""
        station = self._stations[index]
        if station.logo is not None:
            return
        if station.url in self._fetched_logos or station.url in self._logo_requests:
            return
        self._logo_requests.add(station.url)
        LOGGER.debug("Requesting stream artwork for %s", station.name)
        self._logo_fetcher.fetch(station.url)

    def _on_logo_fetched(self, stream_url: str, data: bytes) -> None:
        self._logo_requests.discard(stream_url)
        pixmap = QPixmap()
        if not pixmap.loadFromData(data):
            LOGGER.warning("Fetched artwork for %s is not a readable image", stream_url)
            return

        self._fetched_logos[stream_url] = pixmap
        for index, station in enumerate(self._stations):
            if station.url != stream_url or station.logo is not None:
                continue
            item = self._station_list.item(index)
            if item is not None:
                item.setIcon(QIcon(pixmap))
            if index == self._selected_index:
                self._show_logo(index)

    def _set_controls_enabled(self, state: str) -> None:
        has_selection = self._selected_index >= 0
        self._play_button.setEnabled(has_selection)
        self._pause_button.setEnabled(has_selection and state == PLAYING)
        self._stop_button.setEnabled(has_selection and state != STOPPED)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._metadata_reader.stop()
        self._player.stop()
        super().closeEvent(event)
