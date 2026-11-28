# -*- mode: python ; coding: utf-8 -*-

import os
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

spec_dir = SPECPATH

datas = []
binaries = []
hiddenimports = []

for pkg in (
    "demucs",
    "audio_separator",
    "imageio_ffmpeg",
    "librosa",
    "pedalboard",
    "pylibrb",
    "sounddevice",
    "soundfile",
    "audioread",
    "_sounddevice_data",
    "_soundfile_data",
):
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass
    try:
        binaries += collect_dynamic_libs(pkg)
    except Exception:
        pass

for mod in ("demucs", "audio_separator", "audioread"):
    hiddenimports += collect_submodules(mod)

hiddenimports += [
    "pylibrb",
    "pedalboard",
    "sounddevice",
    "soundfile",
    "imageio_ffmpeg",
    "yt_dlp",
    "librosa",
]

a = Analysis(
    [os.path.join(spec_dir, "launcher.py")],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtQuick",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.Qt3DInput",
        "PySide6.Qt3DLogic",
        "PySide6.Qt3DAnimation",
        "PySide6.Qt3DExtras",
        "tkinter",
        "matplotlib",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="BackingTrackStudio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=os.path.join(spec_dir, "icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="BackingTrackStudio",
)
