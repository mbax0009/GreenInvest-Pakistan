from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules


root = Path(SPECPATH)
datas = [
    (str(root / 'data'), 'data'),
    (str(root / 'frontend' / 'out'), 'frontend/out'),
    (str(root / 'assets' / 'brand'), 'assets/brand'),
]
hiddenimports = [
    'greeninvest.api.main',
    'PySide6.QtWebEngineCore',
    'PySide6.QtWebEngineWidgets',
    *collect_submodules('uvicorn'),
]

# The desktop shell uses Qt Widgets + Qt WebEngine only. PySide's umbrella
# package can otherwise make PyInstaller discover every optional Addons module
# and its complete QML tree (3D, Charts, Graphs, PDF, multimedia, and tooling).
qt_module_excludes = [
    'PySide6.Qt3DAnimation',
    'PySide6.Qt3DCore',
    'PySide6.Qt3DExtras',
    'PySide6.Qt3DInput',
    'PySide6.Qt3DLogic',
    'PySide6.Qt3DRender',
    'PySide6.QtBluetooth',
    'PySide6.QtCharts',
    'PySide6.QtDataVisualization',
    'PySide6.QtGraphs',
    'PySide6.QtGraphsWidgets',
    'PySide6.QtLocation',
    'PySide6.QtMultimedia',
    'PySide6.QtMultimediaWidgets',
    'PySide6.QtNfc',
    'PySide6.QtPdf',
    'PySide6.QtPdfWidgets',
    'PySide6.QtPositioning',
    'PySide6.QtQml',
    'PySide6.QtQuick',
    'PySide6.QtQuick3D',
    'PySide6.QtQuickControls2',
    'PySide6.QtQuickWidgets',
    'PySide6.QtRemoteObjects',
    'PySide6.QtScxml',
    'PySide6.QtSensors',
    'PySide6.QtSerialBus',
    'PySide6.QtSerialPort',
    'PySide6.QtSpatialAudio',
    'PySide6.QtStateMachine',
    'PySide6.QtTextToSpeech',
    'PySide6.QtVirtualKeyboard',
    'PySide6.QtWebEngineQuick',
    'PySide6.QtWebSockets',
]

a = Analysis(
    ['greeninvest/desktop.py'],
    pathex=[str(root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'playwright',
        'plotly',
        'pyarrow',
        'pytest',
        'streamlit',
        *qt_module_excludes,
    ],
    noarchive=False,
)


def keep_release_qt_file(entry):
    """Keep only the Qt runtime used by the English WebEngine widget shell."""

    destination = entry[0].replace('\\', '/').lower()
    if destination.startswith('pyside6/qml/'):
        return False
    if '/resources/' in destination and (
        '.debug.' in destination or 'devtools' in destination
    ):
        return False
    locale_prefix = 'pyside6/translations/qtwebengine_locales/'
    if destination.startswith(locale_prefix):
        return destination.rsplit('/', 1)[-1] in {'en-gb.pak', 'en-us.pak'}
    if destination.startswith('pyside6/translations/') and destination.endswith('.qm'):
        return False
    return True


a.binaries = [entry for entry in a.binaries if keep_release_qt_file(entry)]
a.datas = [entry for entry in a.datas if keep_release_qt_file(entry)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='GreenInvest',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=str(root / 'assets' / 'brand' / 'greeninvest.ico'),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    name='GreenInvest',
)
