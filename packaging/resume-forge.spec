# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building standalone single-file resume-forge binaries."""

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent

# Bundle ONLY read-only starter assets — never user data or empty workspace folders.
datas = [
    (str(ROOT / "templates" / "ats_classic.docx"), "templates"),
    (str(ROOT / "templates" / "ats_modern.docx"), "templates"),
    (str(ROOT / "data" / "master_profile.example.json"), "data"),
    (str(ROOT / ".env.example"), "."),
]

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="resume-forge",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
