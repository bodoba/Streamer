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

"""Qt-based audio playback for MP3 radio streams."""

from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import QByteArray, QObject, QUrl, Signal
from PySide6.QtMultimedia import (
    QAudioDevice,
    QAudioOutput,
    QMediaDevices,
    QMediaMetaData,
    QMediaPlayer,
)

LOGGER = logging.getLogger(__name__)

PLAYING = "playing"
PAUSED = "paused"
STOPPED = "stopped"

_STATE_NAMES = {
    QMediaPlayer.PlaybackState.PlayingState: PLAYING,
    QMediaPlayer.PlaybackState.PausedState: PAUSED,
    QMediaPlayer.PlaybackState.StoppedState: STOPPED,
}


def output_device_key(device: QAudioDevice) -> str:
    """Return a stable, human-readable key for *device*.

    The device id is used when it is printable text (the common case on
    macOS); otherwise the description is used as a fallback.
    """
    try:
        key = bytes(device.id()).decode("utf-8")
    except UnicodeDecodeError:
        key = ""
    if key and key.isprintable():
        return key
    return device.description()


def find_output_device(key: str, devices: list) -> Optional[QAudioDevice]:
    """Find the device matching a saved *key*, or ``None``."""
    for device in devices:
        if output_device_key(device) == key:
            return device
    for device in devices:
        if device.description() == key:
            return device
    return None


class RadioPlayer(QObject):
    """Thin wrapper around :class:`QMediaPlayer` for a single radio stream."""

    state_changed = Signal(str)
    error_occurred = Signal(str)
    stream_info_changed = Signal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._current_url: Optional[str] = None

        self._audio_output = QAudioOutput(self)
        self._audio_output.setVolume(0.8)
        self._player = QMediaPlayer(self)
        self._player.setAudioOutput(self._audio_output)

        self._player.playbackStateChanged.connect(self._on_playback_state)
        self._player.errorOccurred.connect(self._on_error)
        self._player.metaDataChanged.connect(self._on_metadata)

    @property
    def state(self) -> str:
        """Current playback state: ``playing``, ``paused`` or ``stopped``."""
        return _STATE_NAMES.get(self._player.playbackState(), STOPPED)

    def play(self, url: Optional[str] = None) -> None:
        """Start *url*, or resume the current stream when *url* is ``None``."""
        if url is not None and url != self._current_url:
            self._current_url = url
            self._player.setSource(QUrl(url))
        self._player.play()

    def pause(self) -> None:
        """Pause playback, keeping the buffered stream open."""
        self._player.pause()

    def stop(self) -> None:
        """Stop playback and release the stream."""
        self._player.stop()

    def set_volume(self, volume: float) -> None:
        """Set the output volume in the range 0.0 to 1.0."""
        self._audio_output.setVolume(max(0.0, min(1.0, volume)))

    def set_muted(self, muted: bool) -> None:
        """Mute or unmute the output without changing the volume level."""
        self._audio_output.setMuted(muted)

    @property
    def is_muted(self) -> bool:
        """Whether the audio output is currently muted."""
        return self._audio_output.isMuted()

    def output_devices(self) -> list:
        """Return the audio output devices currently available."""
        return QMediaDevices.audioOutputs()

    def set_output_device(self, device: QAudioDevice) -> None:
        """Route audio to *device*.

        Qt re-routes an active stream, so this can be called while playing.
        """
        if device.isNull():
            LOGGER.warning("Ignoring null audio output device")
            return
        self._audio_output.setDevice(device)
        LOGGER.info("Audio output set to %s", device.description())

    def current_output_device_id(self) -> Optional[QByteArray]:
        """Return the id of the active output device, if any."""
        device = self._audio_output.device()
        return None if device.isNull() else device.id()

    def _on_playback_state(self, state: QMediaPlayer.PlaybackState) -> None:
        self.state_changed.emit(_STATE_NAMES.get(state, STOPPED))

    def _on_error(self, error: QMediaPlayer.Error, message: str) -> None:
        if error == QMediaPlayer.Error.NoError:
            return
        LOGGER.warning("Playback error: %s", message or error)
        self.error_occurred.emit(message or str(error))

    def _on_metadata(self) -> None:
        metadata = self._player.metaData()
        details = []

        try:
            bitrate = metadata.value(QMediaMetaData.Key.AudioBitRate)
            if isinstance(bitrate, int) and bitrate > 0:
                details.append(f"{bitrate // 1000} kbps")

            codec = metadata.stringValue(QMediaMetaData.Key.AudioCodec)
            if codec:
                details.append(codec)
        except RuntimeError:
            # Some Qt versions cannot convert every metadata value to Python.
            LOGGER.debug("Could not read stream metadata", exc_info=True)

        self.stream_info_changed.emit(" · ".join(details))
