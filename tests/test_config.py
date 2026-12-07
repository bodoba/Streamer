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

"""Tests for configuration loading."""

from pathlib import Path

import pytest

from radio_streamer.config import (
    ConfigError,
    Station,
    config_path,
    load_config,
    user_config_path,
)

VALID_CONFIG = """\
stations:
  - name: Radio One
    url: https://example.com/one.mp3
  - name: Radio Two
    url: http://example.com/two.mp3
    logo: logos/two.png
"""


def _write_config(directory: Path, content: str = VALID_CONFIG) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / ".radio.yaml"
    path.write_text(content, encoding="utf-8")
    return path


def _write_user_config(home: Path, content: str = VALID_CONFIG) -> Path:
    path = user_config_path(home=home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_cwd_config_takes_precedence(tmp_path: Path) -> None:
    home = tmp_path / "home"
    cwd = tmp_path / "cwd"
    _write_user_config(home, "stations:\n  - name: Home\n    url: http://example.com/home.mp3\n")
    local = _write_config(cwd)

    assert config_path(cwd=cwd, home=home) == local
    stations = load_config(cwd=cwd, home=home)
    assert [station.name for station in stations] == ["Radio One", "Radio Two"]


def test_falls_back_to_home_config(tmp_path: Path) -> None:
    home = tmp_path / "home"
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    home_config = _write_user_config(home)

    assert config_path(cwd=cwd, home=home) == home_config
    assert len(load_config(cwd=cwd, home=home)) == 2


def test_missing_config_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(cwd=tmp_path, home=tmp_path / "home")


def test_relative_logo_resolved_against_config_directory(tmp_path: Path) -> None:
    config = _write_config(tmp_path)
    stations = load_config(config)

    assert stations[1].logo == tmp_path / "logos" / "two.png"
    assert stations[0].logo is None


def test_absolute_logo_is_kept(tmp_path: Path) -> None:
    logo = tmp_path / "absolute.png"
    config = _write_config(
        tmp_path,
        f"stations:\n  - name: One\n    url: http://example.com\n    logo: {logo}\n",
    )

    assert load_config(config)[0].logo == logo


@pytest.mark.parametrize(
    "content",
    [
        "",
        "not: a: mapping:",
        "stations: []",
        "stations:\n  - name: Missing URL\n",
        "stations:\n  - url: http://example.com\n",
        "stations:\n  - name: Bad URL\n    url: ftp://example.com/stream\n",
        "stations:\n  - name: No Host\n    url: http://\n",
        "stations:\n  - name: Bad Logo\n    url: http://example.com\n    logo: 42\n",
        "stations:\n  - just a string\n",
    ],
)
def test_invalid_config_raises(tmp_path: Path, content: str) -> None:
    config = _write_config(tmp_path, content)
    with pytest.raises(ConfigError):
        load_config(config)


def test_save_config_round_trip(tmp_path: Path) -> None:
    config = _write_config(tmp_path)
    stations = load_config(config)
    saved = tmp_path / "saved.yaml"

    from radio_streamer.config import save_config

    save_config(saved, stations)

    assert load_config(saved) == stations
    assert "logos/two.png" in saved.read_text(encoding="utf-8")
    assert not (tmp_path / ".saved.yaml.tmp").exists()


def test_save_config_preserves_other_top_level_keys(tmp_path: Path) -> None:
    from radio_streamer.config import save_config

    config = _write_config(
        tmp_path,
        "theme: dark\nstations:\n  - name: One\n    url: http://example.com\n",
    )
    stations = load_config(config)
    save_config(config, stations)

    import yaml

    document = yaml.safe_load(config.read_text(encoding="utf-8"))
    assert document["theme"] == "dark"
    assert document["stations"][0]["name"] == "One"


def test_save_config_writes_absolute_logo_outside_config_dir(tmp_path: Path) -> None:
    from radio_streamer.config import Station, save_config

    logo = tmp_path / "elsewhere" / "logo.png"
    config = tmp_path / "config" / ".radio.yaml"
    config.parent.mkdir()

    save_config(config, [Station(name="One", url="http://example.com", logo=logo)])

    assert str(logo) in config.read_text(encoding="utf-8")


def test_save_config_replaces_broken_yaml(tmp_path: Path) -> None:
    from radio_streamer.config import Station, save_config

    config = tmp_path / ".radio.yaml"
    config.write_text("stations: [unclosed", encoding="utf-8")

    save_config(config, [Station(name="One", url="http://example.com")])

    assert load_config(config)[0].name == "One"


def test_save_and_load_audio_output(tmp_path: Path) -> None:
    from radio_streamer.config import load_audio_output, save_config

    config = tmp_path / ".radio.yaml"
    stations = [Station(name="One", url="http://example.com")]

    save_config(config, stations, audio_output="Device Key")
    assert load_audio_output(config) == "Device Key"

    save_config(config, stations, audio_output=None)
    assert load_audio_output(config) is None
    assert "audio_output" not in config.read_text(encoding="utf-8")


def test_load_audio_output_ignores_invalid_values(tmp_path: Path) -> None:
    from radio_streamer.config import load_audio_output

    config = tmp_path / ".radio.yaml"
    config.write_text("audio_output: 42\nstations: []\n", encoding="utf-8")

    assert load_audio_output(config) is None


def test_load_audio_output_missing_file(tmp_path: Path) -> None:
    from radio_streamer.config import load_audio_output

    assert load_audio_output(tmp_path / "missing.yaml") is None


def test_bundled_default_config_is_found() -> None:
    from radio_streamer.config import bundled_config_path

    path = bundled_config_path()

    assert path is not None and path.is_file()
    assert path.name == "radio.example.yaml"


def test_user_config_created_from_bundled_default(tmp_path: Path) -> None:
    from radio_streamer.config import bundled_config_path, ensure_user_config

    cwd = tmp_path / "cwd"
    home = tmp_path / "home"
    cwd.mkdir()
    home.mkdir()

    path = ensure_user_config(cwd=cwd, home=home)

    assert path == home / "Library" / "Application Support" / "com.bb-zone.BBStreamer" / "radio.yaml"
    assert path.read_text(encoding="utf-8") == bundled_config_path().read_text(
        encoding="utf-8"
    )


def test_existing_user_config_is_not_overwritten(tmp_path: Path) -> None:
    from radio_streamer.config import ensure_user_config

    cwd = tmp_path / "cwd"
    home = tmp_path / "home"
    cwd.mkdir()
    home.mkdir()
    user = (
        home / "Library" / "Application Support" / "com.bb-zone.BBStreamer" / "radio.yaml"
    )
    user.parent.mkdir(parents=True)
    user.write_text("stations:\n  - name: Mine\n    url: http://example.com/a.mp3\n", encoding="utf-8")

    assert ensure_user_config(cwd=cwd, home=home) == user
    assert "Mine" in user.read_text(encoding="utf-8")


def test_local_config_wins_over_bundled_default(tmp_path: Path) -> None:
    from radio_streamer.config import ensure_user_config

    local = tmp_path / ".radio.yaml"
    local.write_text("stations:\n  - name: Local\n    url: http://example.com/b.mp3\n", encoding="utf-8")

    assert ensure_user_config(cwd=tmp_path, home=tmp_path / "home") == local


def test_config_lives_in_library_application_support(monkeypatch, tmp_path: Path) -> None:
    from radio_streamer.config import config_root, user_config_path

    monkeypatch.delenv("BBSTREAMER_CONFIG_DIR", raising=False)
    monkeypatch.setattr("radio_streamer.config.sys.platform", "darwin")

    root = tmp_path / "Library" / "Application Support" / "com.bb-zone.BBStreamer"
    assert config_root(home=tmp_path) == root
    assert user_config_path(home=tmp_path) == root / "radio.yaml"


def test_legacy_home_config_is_migrated(tmp_path: Path) -> None:
    from radio_streamer.config import ensure_user_config

    cwd = tmp_path / "cwd"
    home = tmp_path / "home"
    cwd.mkdir()
    home.mkdir()
    legacy = home / ".radio.yaml"
    legacy.write_text(
        "stations:\n  - name: Legacy\n    url: http://example.com/old.mp3\n",
        encoding="utf-8",
    )

    path = ensure_user_config(cwd=cwd, home=home)

    assert path == home / "Library" / "Application Support" / "com.bb-zone.BBStreamer" / "radio.yaml"
    assert "Legacy" in path.read_text(encoding="utf-8")
