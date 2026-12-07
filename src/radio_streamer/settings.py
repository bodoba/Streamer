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

"""Settings dialog: edit stations and choose the audio output device."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional

from PySide6.QtMultimedia import QAudioDevice, QMediaDevices
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .config import ConfigError, Station, make_station
from .player import RadioPlayer, output_device_key

LOGGER = logging.getLogger(__name__)

_IMAGE_FILTER = "Images (*.png *.jpg *.jpeg *.gif *.webp *.bmp *.ico);;All files (*)"


class StationDialog(QDialog):
    """Add or edit a single station."""

    def __init__(
        self,
        station: Optional[Station] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._result: Optional[Station] = None

        self.setWindowTitle("Edit Station" if station else "Add Station")
        self.setMinimumWidth(460)

        self._name_edit = QLineEdit(self)
        self._url_edit = QLineEdit(self)
        self._url_edit.setPlaceholderText("https://example.com/stream.mp3")

        self._logo_edit = QLineEdit(self)
        self._logo_edit.setPlaceholderText("Optional image file")
        browse = QPushButton("Browse…", self)
        browse.clicked.connect(self._browse_logo)
        logo_row = QHBoxLayout()
        logo_row.setContentsMargins(0, 0, 0, 0)
        logo_row.addWidget(self._logo_edit, 1)
        logo_row.addWidget(browse)
        logo_widget = QWidget(self)
        logo_widget.setLayout(logo_row)

        form = QFormLayout()
        form.addRow("Name:", self._name_edit)
        form.addRow("Stream URL:", self._url_edit)
        form.addRow("Logo:", logo_widget)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

        if station is not None:
            self._name_edit.setText(station.name)
            self._url_edit.setText(station.url)
            if station.logo is not None:
                self._logo_edit.setText(str(station.logo))

    def station(self) -> Optional[Station]:
        """Return the edited station after the dialog was accepted."""
        return self._result

    def _browse_logo(self) -> None:
        start = self._logo_edit.text().strip()
        directory = str(Path(start).expanduser().parent) if start else ""
        filename, _ = QFileDialog.getOpenFileName(self, "Choose Logo", directory, _IMAGE_FILTER)
        if filename:
            self._logo_edit.setText(filename)

    def _on_accept(self) -> None:
        logo_text = self._logo_edit.text().strip()
        logo: Optional[Path] = Path(logo_text).expanduser() if logo_text else None
        if logo is not None and not logo.is_file():
            QMessageBox.warning(self, "Invalid Logo", f"Logo file not found:\n{logo}")
            return

        try:
            self._result = make_station(self._name_edit.text(), self._url_edit.text(), logo)
        except ConfigError as exc:
            QMessageBox.warning(self, "Invalid Station", str(exc))
            return
        self.accept()


class SettingsDialog(QDialog):
    """Manage the station list and the audio output device."""

    def __init__(
        self,
        stations: List[Station],
        player: RadioPlayer,
        config_file: Path,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._stations = list(stations)
        self._player = player
        self._config_file = config_file
        self._devices: dict = {}
        self._initial_device_id = player.current_output_device_id()

        self.setWindowTitle("Settings")
        self.resize(560, 460)

        title = QLabel(f"Stations in {config_file}", self)
        title.setStyleSheet("font-size: 11px; color: palette(placeholder-text);")
        title.setWordWrap(True)

        self._list = QListWidget(self)
        self._list.itemDoubleClicked.connect(lambda _item: self._edit_station())
        self._list.currentRowChanged.connect(self._update_buttons)

        add_button = QPushButton("Add…", self)
        add_button.clicked.connect(self._add_station)
        self._edit_button = QPushButton("Edit…", self)
        self._edit_button.clicked.connect(self._edit_station)
        self._remove_button = QPushButton("Remove", self)
        self._remove_button.clicked.connect(self._remove_station)

        self._top_button = self._order_button("Top", "Move station to the top")
        self._top_button.clicked.connect(lambda: self._move_selected_to(0))
        self._up_button = self._order_button("↑", "Move station one position up")
        self._up_button.clicked.connect(lambda: self._move_selected(-1))
        self._down_button = self._order_button("↓", "Move station one position down")
        self._down_button.clicked.connect(lambda: self._move_selected(1))
        self._bottom_button = self._order_button("Bottom", "Move station to the bottom")
        self._bottom_button.clicked.connect(
            lambda: self._move_selected_to(len(self._stations) - 1)
        )

        order_buttons = QVBoxLayout()
        order_buttons.setContentsMargins(0, 0, 0, 0)
        order_buttons.setSpacing(4)
        for button in (
            self._top_button,
            self._up_button,
            self._down_button,
            self._bottom_button,
        ):
            order_buttons.addWidget(button)
        order_buttons.addStretch(1)

        list_row = QHBoxLayout()
        list_row.setContentsMargins(0, 0, 0, 0)
        list_row.addWidget(self._list, 1)
        list_row.addLayout(order_buttons)

        station_buttons = QHBoxLayout()
        station_buttons.setContentsMargins(0, 0, 0, 0)
        station_buttons.addWidget(add_button)
        station_buttons.addWidget(self._edit_button)
        station_buttons.addWidget(self._remove_button)
        station_buttons.addStretch(1)

        output_label = QLabel("Audio Output", self)
        output_label.setStyleSheet("font-weight: 600;")
        self._device_combo = QComboBox(self)
        self._device_combo.setMinimumWidth(280)
        self._device_combo.currentIndexChanged.connect(self._on_device_changed)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self._on_reject)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addLayout(list_row, 1)
        layout.addLayout(station_buttons)
        layout.addSpacing(12)
        layout.addWidget(output_label)
        layout.addWidget(self._device_combo)
        layout.addStretch(1)
        layout.addWidget(buttons)

        self._media_devices = QMediaDevices(self)
        self._media_devices.audioOutputsChanged.connect(self._populate_devices)

        self._reload_list()
        self._populate_devices()

    def stations(self) -> List[Station]:
        """Return the edited station list."""
        return list(self._stations)

    def audio_output(self) -> Optional[str]:
        """Return the key of the selected output device, if any."""
        index = self._device_combo.currentIndex()
        if index < 0:
            return None
        device: Optional[QAudioDevice] = self._devices.get(self._device_combo.itemData(index))
        return output_device_key(device) if device is not None else None

    # ------------------------------------------------------------- stations
    def _order_button(self, text: str, tooltip: str) -> QPushButton:
        button = QPushButton(text, self)
        button.setToolTip(tooltip)
        button.setFixedWidth(64)
        return button

    def _reload_list(self) -> None:
        current = self._list.currentRow()
        self._list.clear()
        for station in self._stations:
            self._list.addItem(station.name)
        if self._stations:
            self._list.setCurrentRow(min(max(current, 0), len(self._stations) - 1))
        self._update_buttons()

    def _update_buttons(self) -> None:
        index = self._list.currentRow()
        last = len(self._stations) - 1
        has_selection = index >= 0
        self._edit_button.setEnabled(has_selection)
        self._remove_button.setEnabled(has_selection)
        self._top_button.setEnabled(has_selection and index > 0)
        self._up_button.setEnabled(has_selection and index > 0)
        self._down_button.setEnabled(has_selection and index < last)
        self._bottom_button.setEnabled(has_selection and index < last)

    def _move_selected(self, offset: int) -> None:
        """Move the selected station by ``offset`` positions."""
        index = self._list.currentRow()
        if index < 0:
            return
        self._move_station(index, index + offset)

    def _move_selected_to(self, target: int) -> None:
        """Move the selected station to ``target``, keeping it selected."""
        index = self._list.currentRow()
        if index < 0:
            return
        self._move_station(index, target)

    def _move_station(self, index: int, target: int) -> None:
        if not 0 <= index < len(self._stations):
            return
        target = min(max(target, 0), len(self._stations) - 1)
        if target == index:
            return
        station = self._stations.pop(index)
        self._stations.insert(target, station)
        self._reload_list()
        self._list.setCurrentRow(target)
        self._update_buttons()

    def _add_station(self) -> None:
        dialog = StationDialog(parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.station() is not None:
            self._stations.append(dialog.station())
            self._reload_list()
            self._list.setCurrentRow(len(self._stations) - 1)

    def _edit_station(self) -> None:
        index = self._list.currentRow()
        if index < 0:
            return
        dialog = StationDialog(self._stations[index], self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.station() is not None:
            self._stations[index] = dialog.station()
            self._reload_list()
            self._list.setCurrentRow(index)

    def _remove_station(self) -> None:
        index = self._list.currentRow()
        if index < 0:
            return
        station = self._stations[index]
        answer = QMessageBox.question(
            self,
            "Remove Station",
            f"Remove “{station.name}” from the list?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        del self._stations[index]
        self._reload_list()

    # -------------------------------------------------------------- devices
    def _populate_devices(self) -> None:
        previous_id = self._device_combo.currentData()
        if previous_id is None:
            previous_id = self._player.current_output_device_id()

        self._devices = {device.id(): device for device in self._player.output_devices()}

        self._device_combo.blockSignals(True)
        self._device_combo.clear()
        default_index = -1
        for device in self._devices.values():
            label = device.description() or "Unnamed output"
            if device.isDefault():
                label = f"{label} (Default)"
                default_index = self._device_combo.count()
            self._device_combo.addItem(label, device.id())

        target = self._device_combo.findData(previous_id) if previous_id else -1
        if target < 0:
            target = max(default_index, 0) if self._device_combo.count() else -1
        self._device_combo.setCurrentIndex(target)
        self._device_combo.blockSignals(False)
        self._device_combo.setEnabled(self._device_combo.count() > 0)

    def _on_device_changed(self, index: int) -> None:
        if index < 0:
            return
        device: Optional[QAudioDevice] = self._devices.get(self._device_combo.itemData(index))
        if device is not None:
            self._player.set_output_device(device)

    def _on_reject(self) -> None:
        """Undo a device switch made while the dialog was open."""
        if self._initial_device_id is not None:
            device = self._devices.get(self._initial_device_id)
            if device is not None:
                self._player.set_output_device(device)
        self.reject()

    # ---------------------------------------------------------------- accept
    def _on_accept(self) -> None:
        if not self._stations:
            QMessageBox.warning(
                self,
                "No Stations",
                "Add at least one station before saving.",
            )
            return
        self.accept()
