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

"""Tests for stream artwork discovery."""

from radio_streamer import artwork

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"0" * 32


def test_discover_image_urls_prefers_social_images() -> None:
    html = """
    <html><head>
      <meta property="og:image" content="/img/station.png">
      <meta name="twitter:image" content="https://cdn.example.com/twitter.jpg">
      <link rel="icon" sizes="16x16" href="/favicon-16.png">
      <link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
    </head></html>
    """

    urls = artwork.discover_image_urls(html, "https://example.com/radio")

    assert urls[0] == "https://example.com/img/station.png"
    assert urls[1] == "https://cdn.example.com/twitter.jpg"
    assert urls[2] == "https://example.com/apple-touch-icon.png"
    assert urls[3] == "https://example.com/favicon-16.png"
    assert urls[-1] == "https://example.com/favicon.ico"


def test_discover_image_urls_deduplicates() -> None:
    html = """
    <meta property="og:image" content="/same.png">
    <link rel="icon" href="/same.png">
    """

    urls = artwork.discover_image_urls(html, "https://example.com")

    assert urls.count("https://example.com/same.png") == 1


def test_discover_image_urls_ignores_relative_base_without_scheme() -> None:
    urls = artwork.discover_image_urls("<html></html>", "example.com")
    assert urls == []


def test_fetch_station_logo_uses_icy_logo_header(monkeypatch) -> None:
    monkeypatch.setattr(
        artwork,
        "fetch_stream_headers",
        lambda url, timeout: {"icy-url": "https://example.com", "icy-logo": "/logo.png"},
    )
    downloaded = []

    def fake_download(url, timeout):
        downloaded.append(url)
        return PNG_BYTES

    monkeypatch.setattr(artwork, "download_image", fake_download)

    assert artwork.fetch_station_logo("https://stream.example.com/a.mp3") == PNG_BYTES
    assert downloaded == ["https://example.com/logo.png"]


def test_fetch_station_logo_falls_back_to_page_images(monkeypatch) -> None:
    monkeypatch.setattr(
        artwork,
        "fetch_stream_headers",
        lambda url, timeout: {"icy-url": "https://example.com"},
    )
    monkeypatch.setattr(
        artwork,
        "_fetch_page",
        lambda url, timeout: '<meta property="og:image" content="/art.png">',
    )

    def fake_download(url, timeout):
        return PNG_BYTES if url.endswith("art.png") else None

    monkeypatch.setattr(artwork, "download_image", fake_download)

    assert artwork.fetch_station_logo("https://stream.example.com/a.mp3") == PNG_BYTES


def test_fetch_station_logo_returns_none_when_headers_fail(monkeypatch) -> None:
    def boom(url, timeout):
        raise OSError("offline")

    monkeypatch.setattr(artwork, "fetch_stream_headers", boom)

    assert artwork.fetch_station_logo("https://stream.example.com/a.mp3") is None


def test_download_image_rejects_non_images(monkeypatch) -> None:
    class FakeResponse:
        headers = {"Content-Type": "text/html"}

        def read(self, size):
            return b"<html></html>"

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(artwork, "_open", lambda request, timeout: FakeResponse())

    assert artwork.download_image("https://example.com/page") is None
