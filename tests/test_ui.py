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

"""Smoke tests for the main window."""

from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QPixmap

from radio_streamer.config import Station
from radio_streamer.player import RadioPlayer
from radio_streamer.ui import MainWindow


def _stations(tmp_path: Path) -> List[Station]:
    logo = tmp_path / "logo.png"
    pixmap = QPixmap(64, 64)
    pixmap.fill(QColor("orange"))
    assert pixmap.save(str(logo))

    return [
        Station(name="Station One", url="http://example.com/one.mp3"),
        Station(name="Station Two", url="http://example.com/two.mp3", logo=logo),
    ]


def _window(tmp_path: Path, stations: Optional[List[Station]] = None) -> MainWindow:
    return MainWindow(stations or _stations(tmp_path), tmp_path / ".radio.yaml")


def test_window_lists_stations_and_initial_controls(qapp, tmp_path: Path) -> None:
    window = _window(tmp_path)

    assert window._station_list.count() == 2
    assert window._station_list.currentRow() == 0
    assert window._name_label.text() == "Station One"
    assert window._play_button.isEnabled()
    assert not window._pause_button.isEnabled()
    assert not window._stop_button.isEnabled()

    window.close()


def test_selecting_station_shows_logo(qapp, tmp_path: Path) -> None:
    window = _window(tmp_path)
    window._station_list.setCurrentRow(1)

    assert window._name_label.text() == "Station Two"
    assert window._logo_label.pixmap() is not None
    assert not window._logo_label.pixmap().isNull()
    assert window._now_playing_label.text() == "Not playing"

    window.close()


def test_stop_resets_now_playing(qapp, tmp_path: Path) -> None:
    window = _window(tmp_path)
    window._playing_index = 0
    window._now_playing = "Some Song"
    window._update_detail()
    assert window._now_playing_label.text() == "Some Song"

    window._on_stop()

    assert window._playing_index is None
    assert window._now_playing_label.text() == "Not playing"

    window.close()


def test_mute_button_toggles_player(qapp, tmp_path: Path) -> None:
    window = _window(tmp_path)

    window._mute_button.setChecked(True)
    assert window._player.is_muted
    assert "Unmute" in window._mute_button.toolTip()

    window._mute_button.setChecked(False)
    assert not window._player.is_muted
    assert "Mute" in window._mute_button.toolTip()

    window.close()


def test_stream_artwork_used_when_no_configured_logo(qapp, tmp_path: Path) -> None:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    window = _window(tmp_path)
    station_url = window._stations[0].url
    assert station_url in window._logo_requests

    image = QPixmap(32, 32)
    image.fill(QColor("teal"))
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buffer, "PNG")
    buffer.close()

    window._logo_fetcher.logo_fetched.emit(station_url, bytes(data.data()))

    assert station_url in window._fetched_logos
    assert window._logo_label.pixmap() is not None
    assert not window._logo_label.pixmap().isNull()
    assert not window._station_list.item(0).icon().isNull()

    window.close()


def test_apply_stations_keeps_selection_and_stops_removed_stream(
    qapp, tmp_path: Path
) -> None:
    window = _window(tmp_path)
    window._playing_index = 0
    window._station_list.setCurrentRow(1)

    window._apply_stations([window._stations[1]])

    assert window._station_list.count() == 1
    assert window._station_list.currentRow() == 0
    assert window._playing_index is None
    assert window._status_label.text() == "Stopped"

    window.close()


def test_apply_stations_keeps_playing_stream(qapp, tmp_path: Path) -> None:
    window = _window(tmp_path)
    window._playing_index = 1

    window._apply_stations(list(reversed(window._stations)))

    assert window._playing_index == 0
    assert window._stations[0].name == "Station Two"

    window.close()


def test_station_list_follows_configured_order(qapp, tmp_path: Path) -> None:
    window = _window(tmp_path)

    window._apply_stations(list(reversed(window._stations)))

    shown = [window._station_list.item(row).text() for row in range(window._station_list.count())]
    assert shown == [station.name for station in window._stations]

    window.close()


def test_settings_dialog_result_is_saved_and_applied(
    qapp, tmp_path: Path, monkeypatch
) -> None:
    import radio_streamer.ui as ui

    config_file = tmp_path / ".radio.yaml"
    window = MainWindow(_stations(tmp_path), config_file)
    new_station = Station(name="New Station", url="https://example.com/new.mp3")

    class FakeDialog:
        def __init__(self, stations, player, config, parent=None):
            self._stations = [new_station]

        def exec(self):
            return ui.QDialog.DialogCode.Accepted

        def stations(self):
            return self._stations

        def audio_output(self):
            return "Saved Device"

    monkeypatch.setattr(ui, "SettingsDialog", FakeDialog)

    window._open_settings()

    assert window._station_list.count() == 1
    assert window._station_list.item(0).text() == "New Station"
    assert config_file.is_file()
    content = config_file.read_text(encoding="utf-8")
    assert "New Station" in content
    assert "audio_output: Saved Device" in content

    window.close()


def test_settings_gear_button_visible(qapp, tmp_path: Path) -> None:
    window = _window(tmp_path)
    window.show()

    button = window._settings_button
    assert button.isVisible()
    assert button.defaultAction() is window._settings_action
    assert not button.icon().isNull()
    # Lower right corner, directly next to the mute button.
    assert button.geometry().top() > window._station_list.geometry().bottom()
    assert button.geometry().left() > window._mute_button.geometry().left()
    assert button.geometry().left() - window._mute_button.geometry().right() <= 12

    # The gear must be drawn by us, not resolved from a (possibly empty) theme icon.
    pixmap = button.icon().pixmap(QSize(22, 22))
    assert not pixmap.isNull()
    image = pixmap.toImage()
    visible = sum(
        1
        for x in range(image.width())
        for y in range(image.height())
        if image.pixelColor(x, y).alpha() > 0
    )
    assert visible > 40, "gear icon renders no visible pixels"

    window.close()


def test_saved_output_device_restored(qapp, tmp_path: Path) -> None:
    from radio_streamer.player import output_device_key

    devices = RadioPlayer().output_devices()
    if not devices:
        return

    device = devices[0]
    config_file = tmp_path / ".radio.yaml"
    config_file.write_text(
        "audio_output: "
        + output_device_key(device)
        + "\nstations:\n  - name: One\n    url: http://example.com/one.mp3\n",
        encoding="utf-8",
    )

    window = MainWindow(
        [Station(name="One", url="http://example.com/one.mp3")], config_file
    )

    assert window._player.current_output_device_id() == device.id()

    window.close()


def test_cached_logo_shown_without_network(qapp, tmp_path: Path) -> None:
    from radio_streamer import cache

    stations = [Station(name="Station One", url="http://example.com/one.mp3")]
    pixmap = QPixmap(32, 32)
    pixmap.fill(QColor("teal"))
    data = tmp_path / "logo.png"
    assert pixmap.save(str(data))
    cache.store_logo(stations[0].url, data.read_bytes())

    window = _window(tmp_path, stations)

    assert window._fetched_logos[stations[0].url] is not None
    assert window._station_list.item(0).icon().isNull() is False
    assert window._logo_fetcher.requested == [], "cache hit must not fetch"
    assert not window._logo_label.pixmap().isNull()

    window.close()


def test_uncached_logo_is_requested(qapp, tmp_path: Path) -> None:
    stations = [Station(name="Station One", url="http://example.com/one.mp3")]

    window = _window(tmp_path, stations)

    assert window._logo_fetcher.requested == [stations[0].url]

    window.close()
