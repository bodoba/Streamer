# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for the "BBStreamer.app" bundle.

Build with ``packaging/build_macos.sh`` (or
``.venv/bin/pyinstaller --noconfirm --clean packaging/bbstreamer.spec``).
"""

import datetime
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821 - provided by PyInstaller
SRC = ROOT / "src"

sys.path.insert(0, str(SRC))
from radio_streamer import APP_BUNDLE_ID, APP_NAME, __version__  # noqa: E402

VERSION = __version__
ICON = str(ROOT / "packaging" / "AppIcon.icns")

# The about dialog shows this timestamp; "build_macos.sh" exports it so the log
# and the bundle agree.
BUILD_DATE = os.environ.get("BBSTREAMER_BUILD_DATE") or datetime.datetime.now().astimezone().strftime(
    "%Y-%m-%d %H:%M %Z"
)
BUILD_INFO = Path(tempfile.mkdtemp()) / "build-info.txt"
BUILD_INFO.write_text(BUILD_DATE + "\n", encoding="utf-8")

analysis = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "entry_point.py")],
    pathex=[str(SRC)],
    binaries=[],
    # The default station configuration and the build timestamp travel inside
    # Contents/Resources.
    datas=[
        (str(ROOT / "radio.example.yaml"), "."),
        (str(BUILD_INFO), "."),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "doctest", "pydoc", "unittest"],
    noarchive=False,
)

pyz = PYZ(analysis.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    strip=False,
    upx=False,
    console=False,
    argv_emulation=False,
    icon=ICON,
)

collection = COLLECT(  # noqa: F821
    exe,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    name=APP_NAME,
)

bundle = BUNDLE(  # noqa: F821
    collection,
    name=f"{APP_NAME}.app",
    icon=ICON,
    bundle_identifier=APP_BUNDLE_ID,
    version=VERSION,
    info_plist={
        "CFBundleDisplayName": APP_NAME,
        "CFBundleName": APP_NAME,
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "CFBundleDevelopmentRegion": "en",
        "LSMinimumSystemVersion": "11.0",
        "LSApplicationCategoryType": "public.app-category.music",
        "NSHighResolutionCapable": True,
        "NSPrincipalClass": "NSApplication",
    },
)
