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

"""Read ICY (SHOUTcast/Icecast) metadata from an MP3 stream.

The audio itself is played by Qt; this module opens a second HTTP connection
with ``Icy-MetaData: 1`` and extracts the ``StreamTitle`` field so the UI can
show the currently playing song or show.
"""

from __future__ import annotations

import logging
import re
import threading
from typing import BinaryIO, Callable, Optional
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, Signal

LOGGER = logging.getLogger(__name__)

_USER_AGENT = "BBStreamer/1.0"
_TITLE_PATTERN = re.compile(rb"StreamTitle='(.*?)';", re.DOTALL)
_METADATA_BLOCK = 16
_RETRY_DELAY_SECONDS = 2.0


def parse_stream_title(metadata: bytes) -> Optional[str]:
    """Extract the ``StreamTitle`` value from a raw ICY metadata block.

    Returns ``None`` when the block carries no (or an empty) title.
    """
    match = _TITLE_PATTERN.search(metadata)
    if match is None:
        return None
    title = match.group(1).decode("utf-8", "replace").strip()
    return title or None


def _read_exact(stream: BinaryIO, size: int) -> Optional[bytes]:
    """Read exactly *size* bytes, or return ``None`` if the stream ends."""
    chunks = []
    remaining = size
    while remaining > 0:
        chunk = stream.read(remaining)
        if not chunk:
            return None
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def read_icy_metadata(
    stream: BinaryIO,
    metaint: int,
    on_title: Callable[[str], None],
    stop_event: Optional[threading.Event] = None,
) -> None:
    """Consume an ICY stream and report changed ``StreamTitle`` values.

    Audio blocks of *metaint* bytes are skipped; the metadata block that
    follows each one is parsed. Returns when the stream ends or *stop_event*
    is set.
    """
    if metaint <= 0:
        return

    last_title: Optional[str] = None
    while stop_event is None or not stop_event.is_set():
        if _read_exact(stream, metaint) is None:
            return

        length_byte = stream.read(1)
        if not length_byte:
            return

        metadata_size = length_byte[0] * _METADATA_BLOCK
        if metadata_size == 0:
            continue

        metadata = _read_exact(stream, metadata_size)
        if metadata is None:
            return

        title = parse_stream_title(metadata)
        if title is not None and title != last_title:
            last_title = title
            on_title(title)


class IcyMetadataReader(QObject):
    """Background reader that reports the currently playing track."""

    title_changed = Signal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._stream: Optional[BinaryIO] = None
        self._stream_lock = threading.Lock()

    def start(self, url: str) -> None:
        """Start reading metadata for *url*, replacing any previous stream."""
        self.stop()
        self._stop_event = threading.Event()
        self._thread = threading.Thread(
            target=self._run,
            args=(url, self._stop_event),
            name="icy-metadata",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop the reader and close its connection."""
        self._stop_event.set()
        with self._stream_lock:
            stream = self._stream
            self._stream = None
        if stream is not None:
            try:
                stream.close()
            except OSError:
                LOGGER.debug("Closing metadata stream failed", exc_info=True)
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _run(self, url: str, stop_event: threading.Event) -> None:
        request = Request(url, headers={"Icy-MetaData": "1", "User-Agent": _USER_AGENT})
        while not stop_event.is_set():
            try:
                with urlopen(request, timeout=20) as response:
                    metaint = response.headers.get("icy-metaint")
                    if not metaint:
                        LOGGER.info("Stream does not announce ICY metadata: %s", url)
                        return
                    with self._stream_lock:
                        self._stream = response
                    read_icy_metadata(
                        response,
                        int(metaint),
                        self.title_changed.emit,
                        stop_event,
                    )
            except Exception as exc:  # network failures are expected and retried
                if stop_event.is_set():
                    return
                LOGGER.debug("ICY metadata connection failed (%s); retrying", exc)
            finally:
                with self._stream_lock:
                    self._stream = None
            stop_event.wait(_RETRY_DELAY_SECONDS)
