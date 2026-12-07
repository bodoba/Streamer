#!/usr/bin/env bash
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

# Build "BBStreamer.app" and a distributable DMG.
#
# Usage: packaging/build_macos.sh [--no-dmg]
set -euo pipefail

cd "$(dirname "$0")/.."
VENV="${VENV:-.venv}"
PYTHON="$VENV/bin/python"
DIST="dist"
APP="$DIST/BBStreamer.app"

if [ ! -x "$PYTHON" ]; then
    echo "error: $PYTHON not found - create the virtualenv first" >&2
    exit 1
fi

if ! "$PYTHON" -c "import PyInstaller" 2>/dev/null; then
    echo "error: PyInstaller missing - run '$VENV/bin/pip install pyinstaller'" >&2
    exit 1
fi

VERSION="$("$PYTHON" -c 'import sys; sys.path.insert(0, "src"); from radio_streamer import __version__; print(__version__)')"

echo "==> Rendering application icon"
"$PYTHON" packaging/make_icon.py

BUILD_DATE="${BBSTREAMER_BUILD_DATE:-$(date '+%Y-%m-%d %H:%M %Z')}"
export BBSTREAMER_BUILD_DATE="$BUILD_DATE"

echo "==> Building $APP (version $VERSION, build $BUILD_DATE)"
rm -rf "$DIST" build
"$VENV/bin/pyinstaller" --noconfirm --clean \
    --distpath "$DIST" --workpath build \
    packaging/bbstreamer.spec >/dev/null

echo "==> Signing (ad-hoc)"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

if [ "${1:-}" != "--no-dmg" ]; then
    echo "==> Creating DMG"
    STAGE="$(mktemp -d)"
    trap 'rm -rf "$STAGE"' EXIT
    cp -R "$APP" "$STAGE/"
    ln -s /Applications "$STAGE/Applications"
    DMG="$DIST/BBStreamer-$VERSION.dmg"
    rm -f "$DMG"
    hdiutil create -quiet -volname "BBStreamer" -srcfolder "$STAGE" \
        -ov -format UDZO "$DMG"
    echo "==> $DMG"
fi

echo "==> Done: $APP"
