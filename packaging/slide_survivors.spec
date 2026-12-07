# -*- mode: python ; coding: utf-8 -*-
"""Cross-platform PyInstaller recipe for Slide Survivors.

Windows and Linux produce a single-file executable; macOS produces a signed-ad-hoc .app
bundle (onedir layout, avoiding deprecated windowed-onefile bundles).
"""

import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
sys.path.insert(0, str(ROOT))

from app_version import APP_NAME, __version__

ICON = ROOT / "packaging" / "icon.png"
IS_MACOS = sys.platform == "darwin"
IS_WINDOWS = sys.platform == "win32"


def numeric_version(value):
    numbers = [int(part) for part in re.findall(r"\d+", value)[:4]]
    return tuple((numbers + [0, 0, 0, 0])[:4])


windows_version = None
if IS_WINDOWS:
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo,
        StringFileInfo,
        StringStruct,
        StringTable,
        VarFileInfo,
        VarStruct,
        VSVersionInfo,
    )

    numbers = numeric_version(__version__)
    windows_version = VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            StringFileInfo([
                StringTable("040904B0", [
                    StringStruct("CompanyName", "dimasbotyara"),
                    StringStruct("FileDescription", APP_NAME),
                    StringStruct("FileVersion", __version__),
                    StringStruct("InternalName", "SlideSurvivors"),
                    StringStruct("OriginalFilename", "SlideSurvivors.exe"),
                    StringStruct("ProductName", APP_NAME),
                    StringStruct("ProductVersion", __version__),
                    StringStruct("LegalCopyright", "Copyright (c) 2026 dimasbotyara (MIT)"),
                ])
            ]),
            VarFileInfo([VarStruct("Translation", [1033, 1200])]),
        ],
    )


a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        # All bundled fonts (including [wght] filenames), OFL licenses and banners.
        (str(ROOT / "assets"), "assets"),
        (str(ROOT / "LICENSE"), "."),
        (str(ROOT / "README.md"), "."),
        (str(ROOT / "README.ru.md"), "."),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Pillow is build-only (used by PyInstaller to convert icon.png to .ico/.icns).
    excludes=["PIL"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

common_exe = dict(
    name="SlideSurvivors",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)

if IS_MACOS:
    exe = EXE(
        pyz,
        a.scripts,
        exclude_binaries=True,
        icon=str(ICON),
        **common_exe,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="SlideSurvivors",
    )
    short_version = ".".join(str(part) for part in numeric_version(__version__)[:3])
    app = BUNDLE(
        coll,
        name="SlideSurvivors.app",
        icon=str(ICON),
        bundle_identifier="io.github.dimasbotyara.slide-survivors",
        version=__version__ if "-" not in __version__ else short_version,
        info_plist={
            "CFBundleName": APP_NAME,
            "CFBundleDisplayName": APP_NAME,
            "CFBundleShortVersionString": __version__,
            "CFBundleVersion": short_version,
            "NSHighResolutionCapable": True,
        },
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        icon=str(ICON) if IS_WINDOWS else None,
        version=windows_version,
        **common_exe,
    )
