"""Runtime locations shared by the editable app and frozen portable release."""
import os,sys
from pathlib import Path

VERSION='1.1.0'
FROZEN=bool(getattr(sys,'frozen',False))
DEV_ROOT=Path(__file__).resolve().parents[2]
BUNDLE=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
UI_ROOT=BUNDLE/'qt_app' if FROZEN else Path(__file__).resolve().parent
SOURCE=BUNDLE if FROZEN else DEV_ROOT/'outputs'/'TarkovLocal'
INSTALL=Path(sys.executable).resolve().parent if FROZEN else DEV_ROOT/'outputs'/'release'/'TarkovLocal'
DEFAULT_USER=Path(os.environ.get('TARKOV_DATA_DIR',str(INSTALL/'user_data' if FROZEN else DEV_ROOT/'work'/'qt-prototype-user')))
CACHE=DEFAULT_USER/'cache' if FROZEN else DEV_ROOT/'work'/'qt-prototype-assets'
REPORTS=DEFAULT_USER/'diagnostics' if FROZEN else DEV_ROOT/'work'/'qt-investigation'
