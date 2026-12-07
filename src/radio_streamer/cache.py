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

"""On-disk cache for station artwork.

Artwork discovered on the network is stored below the platform cache
directory so that a restart can show the logos without touching the network.

The application domain is ``bb-zone.com``; on macOS the cache therefore lives
in ``~/Library/Caches/com.bb-zone.BBStreamer/logos``.
"""

from __future__ import annotations

import hashlib
import logging
import os
import sys
import tempfile
from pathlib import Path
from typing import Optional

from . import APP_BUNDLE_ID

LOGGER = logging.getLogger(__name__)

CACHE_DIR_ENV = "BBSTREAMER_CACHE_DIR"

_LOGO_SUFFIX = ".img"


def cache_root() -> Path:
    """Return the per-user cache directory for the application."""
    override = os.environ.get(CACHE_DIR_ENV)
    if override:
        return Path(override).expanduser()

    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Caches" / APP_BUNDLE_ID
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA")
        root = Path(base).expanduser() if base else home / "AppData" / "Local"
        return root / APP_BUNDLE_ID
    base = os.environ.get("XDG_CACHE_HOME")
    root = Path(base).expanduser() if base else home / ".cache"
    return root / "bbstreamer"


def logo_cache_dir() -> Path:
    """Return the directory holding cached station logos."""
    return cache_root() / "logos"


def _logo_path(url: str) -> Path:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:32]
    return logo_cache_dir() / f"{digest}{_LOGO_SUFFIX}"


def load_logo(url: str) -> Optional[bytes]:
    """Return cached artwork bytes for *url*, or ``None`` when not cached."""
    path = _logo_path(url)
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if not data:
        return None
    LOGGER.debug("Using cached artwork for %s", url)
    return data


def store_logo(url: str, data: bytes) -> None:
    """Cache *data* as the artwork for *url*; failures are not fatal."""
    if not data:
        return
    path = _logo_path(url)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(data)
            os.replace(tmp_name, path)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
    except OSError as exc:
        LOGGER.debug("Cannot cache artwork for %s: %s", url, exc)
        return
    LOGGER.debug("Cached artwork for %s (%d bytes)", url, len(data))

