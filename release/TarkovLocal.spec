# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH).resolve().parent
SOURCE = ROOT / 'outputs' / 'TarkovLocal'
QT = ROOT / 'prototypes' / 'qt-map'
standard = ROOT / 'standards' / 'map-data' / 'v0.1'

datas = [(str(SOURCE / 'icons' / '*.svg'), 'icons')]
datas += [(str(standard / name), '.') for name in [
    'map-package.schema.json', 'builtin-categories.json', 'builtin-modes.json'
]]
datas.append((str(standard.parent / 'v0.2' / 'builtin-maps.json'), '.'))
datas += collect_data_files('jsonschema_specifications')

ui = [
    'MapPrototype.qml', 'MapViewport.qml', 'PoiSidebar.qml', 'TacticalBezel.qml',
    'SettingsWindow.qml', 'TaskBook.qml', 'TaskGraph.qml', 'PointDetail.qml',
    'ImageGallery.qml', 'TeamRoom.qml', 'PhotoEditor.qml', 'personal_pin.svg',
    'app_icon.ico', 'app_icon.svg', 'BusySweep.frag.qsb'
]
ui += [path.name for path in QT.glob('Ui*.qml')]
datas += [(str(QT / name), 'qt_app') for name in ui]

excluded = [
    'tkinter', '_tkinter', 'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets',
    'PySide6.QtWebEngineQuick', 'PySide6.Qt3DCore', 'PySide6.Qt3DRender',
    'PySide6.Qt3DExtras', 'PySide6.Qt3DAnimation'
]
a = Analysis(
    [str(QT / 'launch.py')], pathex=[str(QT), str(SOURCE), str(standard)],
    binaries=[], datas=datas,
    hiddenimports=['PySide6.QtQuickControls2', 'PySide6.QtQuickWidgets'],
    hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=excluded,
    noarchive=False, optimize=0
)
# Use the Windows ICU that Qt expects. A foreign DLL with version-suffixed
# exports cannot replace the Windows API.
a.binaries = [
    item for item in a.binaries
    if Path(item[0]).name.lower() != 'icuuc.dll'
    and not Path(item[0]).name.lower().startswith('icudt')
]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name='TarkovLocal', icon=str(QT / 'app_icon.ico'),
    debug=False, bootloader_ignore_signals=False, strip=False, upx=True, console=False,
    disable_windowed_traceback=False
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=True, upx_exclude=[], name='TarkovLocal')
