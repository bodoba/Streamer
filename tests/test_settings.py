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

"""Tests for the settings and station dialogs."""

from pathlib import Path

import pytest

from radio_streamer.config import Station
from radio_streamer.player import RadioPlayer
from radio_streamer.settings import SettingsDialog, StationDialog


@pytest.fixture
def stations() -> list:
    return [
        Station(name="One", url="http://example.com/one.mp3"),
        Station(name="Two", url="http://example.com/two.mp3"),
    ]


def test_settings_dialog_lists_stations(qapp, tmp_path: Path, stations: list) -> None:
    player = RadioPlayer()
    dialog = SettingsDialog(stations, player, tmp_path / ".radio.yaml")

    assert dialog._list.count() == 2
    assert dialog._list.currentRow() == 0
    assert dialog._edit_button.isEnabled()
    assert dialog._remove_button.isEnabled()

    devices = player.output_devices()
    assert dialog._device_combo.count() == len(devices)
    assert dialog._device_combo.isEnabled() == bool(devices)

    dialog.close()


def test_settings_dialog_remove_station(
    qapp, tmp_path: Path, stations: list, monkeypatch
) -> None:
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )
    dialog = SettingsDialog(stations, RadioPlayer(), tmp_path / ".radio.yaml")

    dialog._remove_station()

    assert [station.name for station in dialog.stations()] == ["Two"]
    assert dialog._list.count() == 1

    dialog.close()


def test_settings_dialog_rejects_empty_list(
    qapp, tmp_path: Path, stations: list, monkeypatch
) -> None:
    from PySide6.QtWidgets import QMessageBox

    warnings = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *args, **kwargs: warnings.append(args[2]),
    )
    dialog = SettingsDialog(stations, RadioPlayer(), tmp_path / ".radio.yaml")
    dialog._stations.clear()

    dialog._on_accept()

    assert warnings and "at least one station" in warnings[0]
    assert dialog.result() != dialog.DialogCode.Accepted

    dialog.close()


def test_station_dialog_accepts_valid_values(qapp) -> None:
    dialog = StationDialog()
    dialog._name_edit.setText("  New Radio  ")
    dialog._url_edit.setText("https://example.com/live.mp3")

    dialog._on_accept()

    station = dialog.station()
    assert station is not None
    assert station.name == "New Radio"
    assert station.url == "https://example.com/live.mp3"
    assert station.logo is None


def test_station_dialog_rejects_invalid_url(qapp, monkeypatch) -> None:
    from PySide6.QtWidgets import QMessageBox

    warnings = []
    monkeypatch.setattr(
        QMessageBox, "warning", lambda *args, **kwargs: warnings.append(args[2])
    )
    dialog = StationDialog()
    dialog._name_edit.setText("New Radio")
    dialog._url_edit.setText("ftp://example.com/live")

    dialog._on_accept()

    assert dialog.station() is None
    assert warnings and "http" in warnings[0]


def test_station_dialog_prefills_existing_station(qapp, tmp_path: Path) -> None:
    logo = tmp_path / "logo.png"
    logo.write_bytes(b"\x89PNG\r\n\x1a\n")
    station = Station(name="One", url="http://example.com/one.mp3", logo=logo)

    dialog = StationDialog(station)

    assert dialog._name_edit.text() == "One"
    assert dialog._url_edit.text() == "http://example.com/one.mp3"
    assert dialog._logo_edit.text() == str(logo)

    dialog.close()


def test_settings_dialog_reports_selected_device(
    qapp, tmp_path: Path, stations: list
) -> None:
    from radio_streamer.player import output_device_key

    dialog = SettingsDialog(stations, RadioPlayer(), tmp_path / ".radio.yaml")
    devices = dialog._player.output_devices()

    if not devices:
        assert dialog.audio_output() is None
    else:
        assert dialog.audio_output() == output_device_key(devices[0])

    dialog.close()


@pytest.fixture
def three_stations() -> list:
    return [
        Station(name="One", url="http://example.com/one.mp3"),
        Station(name="Two", url="http://example.com/two.mp3"),
        Station(name="Three", url="http://example.com/three.mp3"),
    ]


def _names(dialog: SettingsDialog) -> list:
    return [station.name for station in dialog.stations()]


def test_settings_dialog_moves_station_up_and_down(
    qapp, tmp_path: Path, three_stations: list
) -> None:
    dialog = SettingsDialog(three_stations, RadioPlayer(), tmp_path / ".radio.yaml")
    dialog._list.setCurrentRow(2)

    dialog._up_button.click()
    assert _names(dialog) == ["One", "Three", "Two"]
    assert dialog._list.currentRow() == 1

    dialog._down_button.click()
    assert _names(dialog) == ["One", "Two", "Three"]
    assert dialog._list.currentRow() == 2

    dialog.close()


def test_settings_dialog_moves_station_to_top_and_bottom(
    qapp, tmp_path: Path, three_stations: list
) -> None:
    dialog = SettingsDialog(three_stations, RadioPlayer(), tmp_path / ".radio.yaml")

    dialog._list.setCurrentRow(2)
    dialog._top_button.click()
    assert _names(dialog) == ["Three", "One", "Two"]
    assert dialog._list.currentRow() == 0

    dialog._bottom_button.click()
    assert _names(dialog) == ["One", "Two", "Three"]
    assert dialog._list.currentRow() == 2

    dialog.close()


def test_settings_dialog_order_buttons_follow_selection(
    qapp, tmp_path: Path, three_stations: list
) -> None:
    dialog = SettingsDialog(three_stations, RadioPlayer(), tmp_path / ".radio.yaml")

    dialog._list.setCurrentRow(0)
    assert not dialog._top_button.isEnabled()
    assert not dialog._up_button.isEnabled()
    assert dialog._down_button.isEnabled()
    assert dialog._bottom_button.isEnabled()

    dialog._list.setCurrentRow(1)
    assert dialog._top_button.isEnabled()
    assert dialog._bottom_button.isEnabled()

    dialog._list.setCurrentRow(2)
    assert dialog._top_button.isEnabled()
    assert dialog._up_button.isEnabled()
    assert not dialog._down_button.isEnabled()
    assert not dialog._bottom_button.isEnabled()

    dialog._list.clearSelection()
    dialog._list.setCurrentRow(-1)
    assert not dialog._up_button.isEnabled()
    assert not dialog._bottom_button.isEnabled()

    dialog.close()


def test_settings_dialog_saves_station_order(
    qapp, tmp_path: Path, three_stations: list
) -> None:
    from radio_streamer.config import load_config, save_config

    config_file = tmp_path / "radio.yaml"
    dialog = SettingsDialog(three_stations, RadioPlayer(), config_file)

    dialog._list.setCurrentRow(2)
    dialog._top_button.click()
    save_config(config_file, dialog.stations(), dialog.audio_output())

    assert [station.name for station in load_config(config_file)] == [
        "Three",
        "One",
        "Two",
    ]

    dialog.close()
