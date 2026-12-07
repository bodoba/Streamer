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

"""Tests for the on-disk artwork cache."""

import base64
import time
from pathlib import Path

from radio_streamer import artwork, cache

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAE"
    "hQGAhKmMIQAAAABJRU5ErkJggg=="
)

URL = "https://ice1.example.com/stream-128-mp3"


def _wait_for(qapp, predicate, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    qapp.processEvents()


def test_macos_cache_path_uses_library(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv(cache.CACHE_DIR_ENV, raising=False)
    monkeypatch.setattr(cache.sys, "platform", "darwin")
    monkeypatch.setenv("HOME", str(tmp_path))

    assert cache.logo_cache_dir() == (
        tmp_path / "Library" / "Caches" / "com.bb-zone.BBStreamer" / "logos"
    )


def test_linux_cache_path_uses_xdg(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv(cache.CACHE_DIR_ENV, raising=False)
    monkeypatch.setattr(cache.sys, "platform", "linux")
    monkeypatch.setattr(cache.os, "name", "posix")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))

    assert cache.logo_cache_dir() == tmp_path / "bbstreamer" / "logos"


def test_store_and_load_roundtrip() -> None:
    assert cache.load_logo(URL) is None

    cache.store_logo(URL, PNG_1X1)

    assert cache.load_logo(URL) == PNG_1X1
    assert len(list(cache.logo_cache_dir().iterdir())) == 1


def test_unknown_url_is_not_cached() -> None:
    cache.store_logo(URL, PNG_1X1)

    assert cache.load_logo("https://other.example.com/stream") is None


def test_empty_file_is_a_miss() -> None:
    cache.store_logo(URL, PNG_1X1)
    for path in cache.logo_cache_dir().iterdir():
        path.write_bytes(b"")

    assert cache.load_logo(URL) is None


def test_store_keeps_no_temporary_files() -> None:
    cache.store_logo(URL, PNG_1X1)

    assert [path.suffix for path in cache.logo_cache_dir().iterdir()] == [".img"]


def test_fetcher_serves_second_request_from_cache(qapp, monkeypatch) -> None:
    calls = []

    def fake_fetch(stream_url, timeout=8.0):
        calls.append(stream_url)
        return PNG_1X1

    monkeypatch.setattr(artwork, "fetch_station_logo", fake_fetch)

    first = artwork.LogoFetcher()
    results = []
    first.logo_fetched.connect(lambda url, data: results.append((url, data)))
    first.fetch(URL)

    # The worker thread stores the artwork after fetching it.
    _wait_for(qapp, lambda: results)
    first._worker.join(timeout=5)
    assert calls == [URL]
    assert results == [(URL, PNG_1X1)]

    second = artwork.LogoFetcher()
    cached = []
    second.logo_fetched.connect(lambda url, data: cached.append((url, data)))
    second.fetch(URL)
    _wait_for(qapp, lambda: cached)

    assert calls == [URL], "cached artwork must not hit the network"
    assert cached == [(URL, PNG_1X1)]
    assert second._worker is None
