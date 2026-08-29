# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['C:/Python38-32/client.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=['flask', 'pandas', 'openpyxl', 'sqlite3', 'threading', 'time', 'logging', 'functools', 'datetime', 'io', 'os', 'requests', 'psutil', 'win32gui', 'win32process', 'json'],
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
    name='Antivirus',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
