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

"""Load and validate the radio station configuration.

The configuration is a small YAML file:

.. code-block:: yaml

    stations:
      - name: Radio Paradise
        url: https://stream.radioparadise.com/mp3-192
        logo: logos/radioparadise.png   # optional

The per-user file lives in the platform configuration hierarchy; on macOS that
is ``~/Library/Application Support/com.bb-zone.BBStreamer/radio.yaml``. A
``.radio.yaml`` in the current working directory takes precedence. Frozen
application bundles ship a default configuration that is copied to the per-user
location on first start.
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse

import yaml

from . import APP_BUNDLE_ID

LOGGER = logging.getLogger(__name__)

#: File name inside the per-user configuration directory.
CONFIG_FILENAME = "radio.yaml"
#: Working-directory override, useful for testing alternative station lists.
LOCAL_CONFIG_FILENAME = ".radio.yaml"
#: Pre-1.0 location (``~/.radio.yaml``), migrated on first start.
LEGACY_CONFIG_FILENAME = ".radio.yaml"
DEFAULT_CONFIG_FILENAME = "radio.example.yaml"

CONFIG_DIR_ENV = "BBSTREAMER_CONFIG_DIR"
_SUPPORTED_SCHEMES = ("http", "https")


class ConfigError(ValueError):
    """Raised when the configuration file is missing or invalid."""


@dataclass(frozen=True)
class Station:
    """A single internet radio station."""

    name: str
    url: str
    logo: Optional[Path] = None


def config_root(home: Optional[Path] = None) -> Path:
    """Return the per-user configuration directory for the application."""
    override = os.environ.get(CONFIG_DIR_ENV)
    if override:
        return Path(override).expanduser()

    home = Path.home() if home is None else Path(home)
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / APP_BUNDLE_ID
    if os.name == "nt":
        base = os.environ.get("APPDATA")
        root = Path(base).expanduser() if base else home / "AppData" / "Roaming"
        return root / APP_BUNDLE_ID
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base).expanduser() if base else home / ".config"
    return root / "bbstreamer"


def user_config_path(home: Optional[Path] = None) -> Path:
    """Return the per-user configuration file (whether it exists or not)."""
    return config_root(home) / CONFIG_FILENAME


def config_path(cwd: Optional[Path] = None, home: Optional[Path] = None) -> Path:
    """Return the configuration file that should be used.

    ``.radio.yaml`` in *cwd* wins; otherwise the per-user file is returned,
    even if it does not exist yet (the caller reports the missing file).
    """
    cwd = Path.cwd() if cwd is None else Path(cwd)
    local = cwd / LOCAL_CONFIG_FILENAME
    if local.is_file():
        return local
    return user_config_path(home)


def bundled_config_path() -> Optional[Path]:
    """Return the default configuration shipped with the application, if any.

    Looks next to the package (source checkout) and in the resources of a
    frozen macOS application bundle.
    """
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / DEFAULT_CONFIG_FILENAME)
    if getattr(sys, "frozen", False):
        # Contents/MacOS/BBStreamer -> Contents/Resources
        candidates.append(
            Path(sys.executable).resolve().parent.parent
            / "Resources"
            / DEFAULT_CONFIG_FILENAME
        )
    candidates.append(Path(__file__).resolve().parents[2] / DEFAULT_CONFIG_FILENAME)

    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def ensure_user_config(
    cwd: Optional[Path] = None,
    home: Optional[Path] = None,
) -> Path:
    """Return the configuration to use, creating it from the bundled default.

    ``.radio.yaml`` in *cwd* wins. Otherwise the per-user file is used. When it
    does not exist yet it is created from ``~/.radio.yaml`` (the pre-1.0
    location) or, failing that, from the default configuration shipped with the
    application, so the settings dialog always has a writable file.
    """
    cwd = Path.cwd() if cwd is None else Path(cwd)
    home = Path.home() if home is None else Path(home)

    local = cwd / LOCAL_CONFIG_FILENAME
    if local.is_file():
        return local

    user = user_config_path(home)
    if user.is_file():
        return user

    legacy = home / LEGACY_CONFIG_FILENAME
    source = legacy if legacy.is_file() else bundled_config_path()
    if source is None:
        return user

    try:
        user.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, user)
    except OSError as exc:
        LOGGER.warning("Cannot create %s from %s: %s", user, source, exc)
        return source
    if source == legacy:
        LOGGER.info("Migrated %s to %s", legacy, user)
    else:
        LOGGER.info("Created %s from the bundled default configuration", user)
    return user


def load_config(
    path: Optional[Path] = None,
    *,
    cwd: Optional[Path] = None,
    home: Optional[Path] = None,
) -> List[Station]:
    """Load the station list from *path* or the default location.

    :param path: Explicit configuration file. Defaults to :func:`config_path`.
    :param cwd: Directory checked first for ``.radio.yaml``.
    :param home: Directory used as fallback for ``.radio.yaml``.
    :raises ConfigError: If the file is missing, unreadable, or invalid.
    """
    config_file = Path(path).expanduser() if path is not None else config_path(cwd, home)
    if not config_file.is_file():
        raise ConfigError(
            f"Configuration file not found: {config_file}\n"
            f"Create {LOCAL_CONFIG_FILENAME} in the current directory or let the "
            f"application write {user_config_path()}."
        )

    try:
        raw = yaml.safe_load(config_file.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"Cannot read {config_file}: {exc}") from exc

    stations = _parse_stations(raw, config_file)
    LOGGER.info("Loaded %d station(s) from %s", len(stations), config_file)
    return stations


def _parse_stations(raw: object, config_file: Path) -> List[Station]:
    if not isinstance(raw, dict) or "stations" not in raw:
        raise ConfigError(f"{config_file}: expected a top-level 'stations' list.")

    entries = raw["stations"]
    if not isinstance(entries, list) or not entries:
        raise ConfigError(f"{config_file}: 'stations' must be a non-empty list.")

    base_dir = config_file.parent
    stations = []
    for index, entry in enumerate(entries, start=1):
        stations.append(_parse_station(entry, index, base_dir, config_file))
    return stations


def _parse_station(
    entry: object,
    index: int,
    base_dir: Path,
    config_file: Path,
) -> Station:
    location = f"{config_file}: station #{index}"
    if not isinstance(entry, dict):
        raise ConfigError(f"{location} must be a mapping with 'name' and 'url'.")

    logo = entry.get("logo")
    logo_path: Optional[Path] = None
    if logo is not None:
        if not isinstance(logo, str) or not logo.strip():
            raise ConfigError(f"{location}: 'logo' must be a file path when present.")
        logo_path = Path(logo).expanduser()
        if not logo_path.is_absolute():
            logo_path = base_dir / logo_path

    try:
        return make_station(entry.get("name"), entry.get("url"), logo_path)
    except ConfigError as exc:
        raise ConfigError(f"{location}: {exc}") from exc


def make_station(
    name: object,
    url: object,
    logo: Optional[Path] = None,
) -> Station:
    """Validate raw values and build a :class:`Station`.

    Shared by the YAML loader and the settings dialog so both enforce the
    same rules.

    :raises ConfigError: If name or URL is missing or malformed.
    """
    if not isinstance(name, str) or not name.strip():
        raise ConfigError("'name' must be a non-empty string.")

    if not isinstance(url, str) or not url.strip():
        raise ConfigError("'url' must be a non-empty string.")
    parsed = urlparse(url.strip())
    if parsed.scheme not in _SUPPORTED_SCHEMES or not parsed.netloc:
        raise ConfigError("'url' must be an http:// or https:// URL.")

    return Station(name=name.strip(), url=url.strip(), logo=logo)


def load_audio_output(path: Path) -> Optional[str]:
    """Return the saved audio output device key from *path*, if any."""
    path = Path(path).expanduser()
    if not path.is_file():
        return None
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        LOGGER.debug("Cannot read audio output setting from %s: %s", path, exc)
        return None
    if not isinstance(raw, dict):
        return None
    value = raw.get("audio_output")
    return value if isinstance(value, str) and value.strip() else None


def save_config(
    path: Path,
    stations: List[Station],
    audio_output: Optional[str] = None,
) -> None:
    """Write *stations* and the selected output device to the YAML file.

    Other top-level keys in an existing file are preserved. Logo paths are
    stored relative to the configuration file when possible. The write is
    atomic so a failed save cannot truncate a working configuration.

    :param audio_output: Device key to persist; ``None`` removes the setting.
    :raises OSError: If the file cannot be written.
    """
    path = Path(path).expanduser()
    document: dict = {}
    if path.is_file():
        try:
            existing = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            LOGGER.warning("Replacing unreadable config %s: %s", path, exc)
            existing = None
        if isinstance(existing, dict):
            document = existing

    document["stations"] = [_station_to_mapping(station, path.parent) for station in stations]
    if audio_output:
        document["audio_output"] = audio_output
    else:
        document.pop("audio_output", None)

    text = yaml.safe_dump(document, sort_keys=False, allow_unicode=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)
    LOGGER.info("Saved %d station(s) to %s", len(stations), path)


def _station_to_mapping(station: Station, base_dir: Path) -> dict:
    entry = {"name": station.name, "url": station.url}
    if station.logo is not None:
        logo = station.logo
        try:
            logo = logo.relative_to(base_dir)
        except ValueError:
            logo = logo.expanduser()
        entry["logo"] = str(logo)
    return entry
