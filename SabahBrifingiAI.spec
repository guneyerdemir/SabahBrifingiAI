# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import sys

block_cipher = None
ROOT_DIR = Path.cwd()

datas = [
    (str(ROOT_DIR / "data" / "sample"), "data/sample"),
    (str(ROOT_DIR / "data" / "storage" / "sabah_brifingi.db"), "data/storage"),
]

hiddenimports = [
    "sqlalchemy.sql.default_comparator",
    "sqlalchemy.dialects.sqlite",
    "sqlalchemy.ext.baked",
    "openpyxl",
    "openpyxl.cell._writer",
    "pandas",
    "reportlab",
    "reportlab.platypus",
    "reportlab.lib",
    "reportlab.lib.styles",
    "reportlab.lib.colors",
    "reportlab.pdfgen.canvas",
    "PySide6.QtCharts",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "pydantic",
    "pydantic_settings",
    "backend",
    "backend.app",
    "backend.app.core",
    "backend.app.core.config",
    "backend.app.core.licensing",
    "backend.app.models",
    "backend.app.models.base",
    "backend.app.models.production",
    "backend.app.models.report",
    "backend.app.models.settings",
    "backend.app.adapters",
    "backend.app.adapters.excel_adapter",
    "backend.app.analytics",
    "backend.app.analytics.kpi_engine",
    "backend.app.analytics.rules_engine",
    "backend.app.analytics.network_watcher",
    "backend.app.reporting",
    "backend.app.reporting.briefing_generator",
    "backend.app.reporting.pdf_exporter",
    "desktop",
    "desktop.theme",
    "desktop.data_service",
    "desktop.main_window",
    "desktop.widgets",
    "desktop.views",
    "desktop.dialogs",
    "desktop.dialogs.license_dialog",
]

a = Analysis(
    ['desktop/app.py'],
    pathex=[str(ROOT_DIR)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    excludes=[
        'tkinter', 'matplotlib', 'unittest', 'IPython', 'notebook', 'pytest',
        'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineQuick',
        'PySide6.QtPdf', 'PySide6.QtPdfWidgets',
        'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtQuick3D', 'PySide6.QtQuickWidgets',
        'PySide6.Qt3DCore', 'PySide6.Qt3DRender', 'PySide6.Qt3DInput', 'PySide6.Qt3DLogic', 'PySide6.Qt3DAnimation', 'PySide6.Qt3DExtras',
        'PySide6.QtSensors', 'PySide6.QtPositioning', 'PySide6.QtLocation',
        'PySide6.QtBluetooth', 'PySide6.QtNfc', 'PySide6.QtSpatialAudio',
        'PySide6.QtMultimedia', 'PySide6.QtMultimediaWidgets',
        'PySide6.QtDesigner', 'PySide6.QtHelp', 'PySide6.QtTest',
        'PySide6.QtRemoteObjects', 'PySide6.QtScxml', 'PySide6.QtSerialPort',
        'PySide6.QtSql',
    ],
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SabahBrifingiAI',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False, # Windows masaüstü arayüzü (Konsol penceresi açılmaz)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='SabahBrifingiAI',
)
