# BBStreamer

A small desktop client for MP3 internet radio streams. It shows the configured
stations, plays, pauses and stops a stream, displays the station logo and the
current track from the stream's ICY (SHOUTcast/Icecast) metadata.

The GUI is built with PySide6 (Qt 6) and is optimized for macOS. The Python
package itself is cross-platform.

## Requirements

- Python 3.9 or newer
- PySide6 and PyYAML (installed with the package)

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Install on Mac

Download the BBStreamer .dmg from the releases folder, mount the image and drag the BBStreamer.app into your applications folder.

## Configure stations

The client reads its station list from:

1. `--config PATH`, if given;
2. `.radio.yaml` in the current working directory, if present;
3. otherwise the per-user file, which lives in the platform configuration
   hierarchy (macOS: `~/Library/Application Support/com.bb-zone.BBStreamer/radio.yaml`).

| Platform | Configuration file |
| --- | --- |
| macOS | `~/Library/Application Support/com.bb-zone.BBStreamer/radio.yaml` |
| Windows | `%APPDATA%\com.bb-zone.BBStreamer\radio.yaml` |
| Linux | `$XDG_CONFIG_HOME/bbstreamer/radio.yaml` (or `~/.config/...`) |

On first start the per-user file is created from the default configuration
that ships with the application (or from a pre-1.0 `~/.radio.yaml`, which is
migrated). `BBSTREAMER_CONFIG_DIR` overrides the directory. Edit the file
directly or use the settings dialog:

```bash
cp radio.example.yaml ~/Library/Application\ Support/com.bb-zone.BBStreamer/radio.yaml
```

```yaml
stations:
  - name: Deutschlandfunk
    url: https://st01.sslstream.dlf.de/dlf/01/128/mp3/stream.mp3
  - name: 1LIVE
    url: https://wdr-1live-live.icecastssl.wdr.de/wdr/1live/live/mp3/128/stream.mp3
  - name: rbbKultur
    url: https://dispatcher.rndfnk.com/rbb/rbbkultur/live/mp3/high
    logo: logos/rbbkultur.png      # optional PNG, relative to the YAML file
```

The shipped default list contains all public MP3 streams of Deutschlandradio
(Deutschlandfunk, Deutschlandfunk Kultur, Deutschlandfunk Nova), WDR
(including the regional WDR 2/WDR 4 variants and the web channels), rbb and BR.

`name` and `url` (an `http://` or `https://` MP3 stream) are required. `logo`
is optional; relative paths are resolved against the directory that contains
the YAML file. Missing or unreadable logos fall back to a placeholder.

### Automatic artwork

When `logo` is omitted, the client retrieves an image from the stream:

1. an `icy-logo` header, if the server advertises one;
2. otherwise the station website from the stream's `icy-url` header, scanning
   for `og:image`, `twitter:image`, app icons and the favicon.

Lookups run in the background (sequentially, without blocking playback), and
the result is used both for the station list icon and the large detail image.
If nothing suitable is found, a placeholder is shown.

### Logo cache

Every logo found this way is cached on disk, so later starts show the artwork
immediately and never contact the station for it. The cache lives in the
platform cache directory, using the `bb-zone.com` application domain:

| Platform | Location |
| --- | --- |
| macOS | `~/Library/Caches/com.bb-zone.BBStreamer/logos` |
| Windows | `%LOCALAPPDATA%\com.bb-zone.BBStreamer\logos` |
| Linux | `$XDG_CACHE_HOME/bbstreamer/logos` (or `~/.cache/...`) |

Each file is named after a hash of the stream URL. Logos referenced by a local
path in the configuration are read from that path and not cached. To refresh
artwork, quit the app and delete the directory; `BBSTREAMER_CACHE_DIR`
overrides the location.

## Run

```bash
bbstreamer
# or
python -m radio_streamer
```

Use `--config PATH` to load a specific configuration file:

```bash
bbstreamer --config ~/stations.yaml
```

Changes made in the settings dialog are saved back to that same file.

## Controls

- **Play** — start the selected station, or resume a paused stream. Double-click
  a station to start it immediately.
- **Pause** — pause the current stream.
- **Stop** — stop playback and clear the current track information.
- **Mute** — the speaker button next to the volume slider mutes/unmutes output
  without losing the volume level.
- **Space** — play/pause, **Shift+Space** — pause, **Cmd+.** — stop.

## Settings

Click the gear button at the lower right of the window, next to the mute
button (or use
**File → Settings…**, **Cmd+,**). The dialog lets you:

- add, edit and remove stations (name, stream URL, optional logo file);
- reorder the station list with **Top**, **↑**, **↓** and **Bottom**. The new
  order is written to the configuration file and used for the list in the main
  window;
- choose the **Audio Output** device (Mac mini speakers, USB interface, monitor
  speakers, …). Switching devices while playing re-routes the stream without
  interrupting it; cancelling the dialog restores the previous device.

Saving writes the station list and the selected output device back to the
configuration file that was loaded at startup (the `--config` path,
`./.radio.yaml` or `~/Library/Application Support/com.bb-zone.BBStreamer/radio.yaml`). The device is stored as a top-level
`audio_output` key and restored on the next start; if that device is no longer
available, the system default is used. The write is atomic and other top-level
keys are preserved. YAML comments in the file are not preserved by the
round-trip.

While a station is playing the detail panel shows its logo, the current
`StreamTitle`, and codec/bitrate information reported by the stream.

## About dialog

**File → About BBStreamer** opens a macOS-style panel with the app icon, the
name, the version (from `radio_streamer.__version__`), the build date and the
runtime components (Python, PySide6, Qt, PyYAML, Qt Multimedia backend and the
operating system). The values are selectable so they can be copied into a bug
report.

The build date comes from the `BBSTREAMER_BUILD_DATE` environment variable,
which `packaging/build_macos.sh` sets automatically. A packaged app reads the
value that the spec file wrote to `Contents/Resources/build-info.txt`; when
running from a source checkout the modification time of `__init__.py` is used.

## macOS application bundle

`packaging/build_macos.sh` builds `dist/BBStreamer.app` and a distributable
disk image `dist/BBStreamer-<version>.dmg`:

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
packaging/build_macos.sh            # add --no-dmg to skip the disk image
```

The script renders the icon with `packaging/make_icon.py`, runs PyInstaller
with `packaging/bbstreamer.spec`, then ad-hoc signs the bundle
(`codesign --sign -`). Because the signature is ad-hoc, a build you download
from elsewhere must be allowed once via *System Settings → Privacy & Security →
Open Anyway*; a build on your own machine starts normally.

Install by opening the DMG and dragging **BBStreamer** onto the
**Applications** shortcut, or copy the bundle directly:

```bash
cp -R "dist/BBStreamer.app" /Applications/
open -a BBStreamer
```

The bundle identifier is `com.bb-zone.BBStreamer` and the app is a regular
double-clickable `.app` (no terminal window, Dock icon, own menu).

### Default configuration in the bundle

`radio.example.yaml` is embedded in `BBStreamer.app/Contents/Resources`. On
first start, when neither `./.radio.yaml` nor the per-user file exists, the
bundled default is copied to
`~/Library/Application Support/com.bb-zone.BBStreamer/radio.yaml` and used, so
the app has a working station list immediately and the settings dialog has a
writable file. A `.radio.yaml` in the current directory still wins, and
`--config` overrides everything. If the copy fails (e.g. a read-only home directory), the bundled
file is used directly.

## Development

```bash
pip install -e ".[dev]"
pytest
```

GUI tests run with Qt's `offscreen` platform plugin, so they work on headless
CI runners.
