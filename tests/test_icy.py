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

"""Tests for ICY metadata parsing."""

import io
import threading

from radio_streamer.icy import parse_stream_title, read_icy_metadata


class FakeStream:
    """Minimal file-like object backed by bytes."""

    def __init__(self, data: bytes) -> None:
        self._buffer = io.BytesIO(data)

    def read(self, size: int = -1) -> bytes:
        return self._buffer.read(size)


def icy_block(title: str) -> bytes:
    payload = f"StreamTitle='{title}';".encode()
    blocks = (len(payload) + 15) // 16
    return bytes([blocks]) + payload.ljust(blocks * 16, b"\x00")


def test_parse_stream_title() -> None:
    assert parse_stream_title(b"StreamTitle='Artist - Song';") == "Artist - Song"
    assert parse_stream_title(b"StreamTitle='  Spaced  ';") == "Spaced"
    assert parse_stream_title(b"StreamTitle='';") is None
    assert parse_stream_title(b"StreamUrl='http://example.com';") is None
    assert parse_stream_title(b"") is None


def test_parse_stream_title_with_apostrophe() -> None:
    assert parse_stream_title(b"StreamTitle='Guns N' Roses - Patience';") == (
        "Guns N' Roses - Patience"
    )


def test_read_metadata_reports_titles_once() -> None:
    stream = FakeStream(
        b"x" * 4
        + icy_block("First Song")
        + b"y" * 4
        + icy_block("First Song")
        + b"z" * 4
        + icy_block("Second Song")
    )
    titles = []

    read_icy_metadata(stream, 4, titles.append)

    assert titles == ["First Song", "Second Song"]


def test_read_metadata_stops_on_event() -> None:
    stop_event = threading.Event()
    stop_event.set()
    titles = []

    read_icy_metadata(FakeStream(b"x" * 4 + icy_block("Song")), 4, titles.append, stop_event)

    assert titles == []


def test_read_metadata_handles_truncated_stream() -> None:
    titles = []

    read_icy_metadata(FakeStream(b"x" * 4 + b"\x01partial"), 4, titles.append)

    assert titles == []
