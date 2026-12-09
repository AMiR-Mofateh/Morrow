# PyInstaller spec for Morrow (one-folder build for fast startup).
#   .venv\Scripts\pyinstaller.exe packaging\morrow.spec --noconfirm --clean
# -*- mode: python ; coding: utf-8 -*-
import os
import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
sys.path.insert(0, str(ROOT))
from morrow import __version__, CREATOR  # noqa: E402

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,  # noqa: E402
                                                 VarFileInfo, VarStruct, VSVersionInfo)

parts = [int(x) for x in re.findall(r"\d+", __version__)[:3]] + [0]
ver = tuple((parts + [0, 0, 0, 0])[:4])
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=ver, prodvers=ver, mask=0x3F, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0,
                      date=(0, 0)),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("CompanyName", "Morrow"),
            StringStruct("FileDescription", "Morrow — focus, tasks, habits and goals"),
            StringStruct("FileVersion", __version__),
            StringStruct("InternalName", "Morrow"),
            StringStruct("LegalCopyright", f"© 2026 {CREATOR}"),
            StringStruct("OriginalFilename", "Morrow.exe"),
            StringStruct("ProductName", "Morrow"),
            StringStruct("ProductVersion", __version__),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
    ],
)

EXCLUDED_MODULES = [
    "tkinter", "unittest", "pydoc", "doctest", "lib2to3", "pytest", "PIL", "numpy",
    "_ssl", "ssl", "_hashlib", "xmlrpc", "ftplib", "smtplib",
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets",
    "PySide6.QtPdf", "PySide6.QtSvg", "PySide6.QtSvgWidgets", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtXml",
    "PySide6.QtPrintSupport", "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtConcurrent", "PySide6.QtDBus",
]

a = Analysis(
    [str(ROOT / "run_morrow.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[(str(ROOT / "morrow" / "assets"), "morrow/assets")],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=EXCLUDED_MODULES,
    noarchive=False,
    optimize=1,
)

# Trim Qt files Morrow never loads (keeps the install small and startup fast).
DROP = re.compile(
    r"(opengl32sw\.dll|d3dcompiler_\d+\.dll|Qt6(Quick|Qml|Pdf|Svg|OpenGL|VirtualKeyboard|Designer)[^\\/]*\.dll"
    r"|[\\/]translations[\\/]|[\\/]plugins[\\/](tls|networkinformation|generic|iconengines|qmltooling"
    r"|sqldrivers|vectorimageformats)[\\/]"
    r"|[\\/]imageformats[\\/](?!qico)[^\\/]+$"
    r"|[\\/]platforms[\\/](qdirect2d|qminimal|qoffscreen)\.dll$"
    r"|libssl-[^\\/]*\.dll$|libcrypto-[^\\/]*\.dll$)",
    re.IGNORECASE,
)


def keep(entry):
    dest = entry[0].replace("/", os.sep)
    return not DROP.search(os.sep + dest)


before = len(a.binaries) + len(a.datas)
a.binaries = [b for b in a.binaries if keep(b)]
a.datas = [d for d in a.datas if keep(d)]
print(f"[morrow.spec] trimmed {before - len(a.binaries) - len(a.datas)} Qt files")

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Morrow",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(ROOT / "morrow" / "assets" / "morrow.ico"),
    version=version_info,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Morrow",
)
