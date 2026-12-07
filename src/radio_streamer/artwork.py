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

"""Find station artwork when the configuration does not provide a logo.

Two sources are used, in order:

1. An ``icy-logo`` header, if the stream advertises one (non-standard but
   used by some servers).
2. The station website advertised in the stream's ``icy-url`` header. The
   page is scanned for ``og:image``, ``twitter:image``, app icons and a
   favicon, and the first image that decodes as a bitmap is returned.

Artwork that was found once is cached on disk (see :mod:`radio_streamer.cache`),
so subsequent starts show the logos without any network access.

All network access happens on a background thread and never blocks the GUI.
"""

from __future__ import annotations

import logging
import queue
import threading
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, Signal

from .cache import load_logo, store_logo

LOGGER = logging.getLogger(__name__)

_USER_AGENT = "BBStreamer/1.0"
_TIMEOUT_SECONDS = 8.0
_MAX_IMAGE_BYTES = 5 * 1024 * 1024
_MAX_CANDIDATES = 6

_IMAGE_SIGNATURES = (
    b"\x89PNG\r\n\x1a\n",
    b"\xff\xd8\xff",
    b"GIF87a",
    b"GIF89a",
    b"BM",
    b"\x00\x00\x01\x00",
)


class _ImageLinkParser(HTMLParser):
    """Collect image URLs advertised by an HTML page."""

    def __init__(self) -> None:
        super().__init__()
        self.og_images: List[str] = []
        self.icons: List[Tuple[int, str]] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        values = {key.lower(): (value or "") for key, value in attrs}

        if tag == "meta":
            key = (values.get("property") or values.get("name") or "").lower()
            content = values.get("content")
            if content and key in ("og:image", "og:image:url", "twitter:image"):
                self.og_images.append(content)

        elif tag == "link":
            rel = values.get("rel").lower()
            href = values.get("href")
            if href and "icon" in rel:
                self.icons.append((_icon_size(values.get("sizes") or ""), href))


def _icon_size(sizes: str) -> int:
    """Return the largest pixel size in a ``sizes`` attribute, or 0."""
    largest = 0
    for token in sizes.lower().split():
        width, _, height = token.partition("x")
        if width.isdigit() and height.isdigit():
            largest = max(largest, int(width), int(height))
    return largest


def discover_image_urls(html: str, base_url: str) -> List[str]:
    """Return candidate logo image URLs found in *html*, best first."""
    parser = _ImageLinkParser()
    parser.feed(html)

    icons = sorted(parser.icons, key=lambda item: item[0], reverse=True)
    candidates = [urljoin(base_url, url) for url in parser.og_images]
    candidates.extend(urljoin(base_url, url) for _, url in icons)

    parsed = urlparse(base_url)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        candidates.append(f"{parsed.scheme}://{parsed.netloc}/favicon.ico")

    return _deduplicate(candidates)


def _deduplicate(urls: List[str]) -> List[str]:
    seen = set()
    unique = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            unique.append(url)
    return unique


def _looks_like_image(data: bytes) -> bool:
    return any(data.startswith(signature) for signature in _IMAGE_SIGNATURES)


def _open(request: Request, timeout: float):
    return urlopen(request, timeout=timeout)


def fetch_stream_headers(stream_url: str, timeout: float = _TIMEOUT_SECONDS) -> Dict[str, str]:
    """Return the response headers of *stream_url* without reading audio."""
    request = Request(
        stream_url,
        headers={"User-Agent": _USER_AGENT, "Icy-MetaData": "1"},
    )
    with _open(request, timeout) as response:
        return {key.lower(): value for key, value in response.headers.items()}


def _fetch_page(url: str, timeout: float) -> Optional[str]:
    if urlparse(url).scheme not in ("http", "https"):
        return None
    try:
        request = Request(url, headers={"User-Agent": _USER_AGENT})
        with _open(request, timeout) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read(1_000_000).decode(charset, "replace")
    except Exception as exc:  # a broken station site must not break playback
        LOGGER.debug("Cannot read station page %s: %s", url, exc)
        return None


def download_image(url: str, timeout: float = _TIMEOUT_SECONDS) -> Optional[bytes]:
    """Download *url* if it is a bitmap image, otherwise return ``None``."""
    if urlparse(url).scheme not in ("http", "https"):
        return None
    try:
        request = Request(url, headers={"User-Agent": _USER_AGENT})
        with _open(request, timeout) as response:
            content_type = response.headers.get_content_type()
            data = response.read(_MAX_IMAGE_BYTES + 1)
    except Exception as exc:
        LOGGER.debug("Cannot download image %s: %s", url, exc)
        return None

    if len(data) > _MAX_IMAGE_BYTES:
        LOGGER.debug("Image too large, skipping: %s", url)
        return None
    if content_type == "image/svg+xml" or not _looks_like_image(data):
        LOGGER.debug("Not a supported bitmap image: %s (%s)", url, content_type)
        return None
    return data


def fetch_station_logo(
    stream_url: str,
    timeout: float = _TIMEOUT_SECONDS,
) -> Optional[bytes]:
    """Return raw image bytes for *stream_url*, or ``None`` if none is found."""
    try:
        headers = fetch_stream_headers(stream_url, timeout)
    except Exception as exc:
        LOGGER.debug("Cannot read stream headers for %s: %s", stream_url, exc)
        return None

    site_url = headers.get("icy-url") or _origin(stream_url)
    candidates: List[str] = []

    logo_header = headers.get("icy-logo")
    if logo_header:
        candidates.append(urljoin(site_url, logo_header))

    page = _fetch_page(site_url, timeout)
    if page:
        candidates.extend(discover_image_urls(page, site_url))
    else:
        candidates.append(urljoin(site_url, "/favicon.ico"))

    for candidate in _deduplicate(candidates)[:_MAX_CANDIDATES]:
        data = download_image(candidate, timeout)
        if data is not None:
            LOGGER.info("Using stream artwork %s for %s", candidate, stream_url)
            return data

    LOGGER.info("No artwork found for %s", stream_url)
    return None


def _origin(url: str) -> str:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return url
    return f"{parsed.scheme}://{parsed.netloc}"


class LogoFetcher(QObject):
    """Fetch station artwork in the background, one stream at a time.

    Cached artwork is emitted immediately, without contacting the network.
    """

    logo_fetched = Signal(str, bytes)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._queue: "queue.Queue[str]" = queue.Queue()
        self._worker: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def fetch(self, stream_url: str) -> None:
        """Emit cached artwork for *stream_url* or queue a lookup."""
        cached = load_logo(stream_url)
        if cached is not None:
            self.logo_fetched.emit(stream_url, cached)
            return

        self._queue.put(stream_url)
        with self._lock:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(
                    target=self._process_queue,
                    name="logo-fetcher",
                    daemon=True,
                )
                self._worker.start()

    def _process_queue(self) -> None:
        while True:
            try:
                stream_url = self._queue.get_nowait()
            except queue.Empty:
                return
            data = fetch_station_logo(stream_url)
            if data is not None:
                store_logo(stream_url, data)
                self.logo_fetched.emit(stream_url, data)
