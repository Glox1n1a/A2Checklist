"""Release branding must not move existing data or introduce a console launcher."""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QMessageBox
from aion_checklist import __version__
from aion_checklist.persistence.settings import SettingsStore
from aion_checklist.persistence.checklist import ChecklistRepository
from aion_checklist.services.checklist_session import ChecklistSession
from aion_checklist.services.demo_session import DemoSession
from aion_checklist.translations import Translator
from aion_checklist.ui.main_window import MainWindow
from aion_checklist.ui.theme import apply_theme


class DistributionTests(unittest.TestCase):
    def test_product_name_does_not_change_legacy_profile_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            with SettingsStore(Path(directory) / 'settings.sqlite3') as store:
                store.set('language', 'en')
            script = '''import json,sys
from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication
import aion_checklist.app as application
class Window:
    def __init__(self,*args): pass
    def show(self):
        app=QApplication.instance()
        print(json.dumps({'organization':app.organizationName(),'application':app.applicationName(),
            'display':app.applicationDisplayName(),'version':app.applicationVersion(),
            'icon':not app.windowIcon().isNull(),
            'path':QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)}))
application.MainWindow=Window
QApplication.exec=lambda self:0
raise SystemExit(application.main(['--settings-dir',sys.argv[1]]))
'''
            result = subprocess.run([sys.executable, '-X', 'utf8', '-c', script, directory],
                                    capture_output=True, text=True, timeout=15,
                                    env=os.environ | {'PYTHONPATH': str(ROOT / 'src')})
            self.assertEqual(result.returncode, 0, result.stderr)
            identity = json.loads(result.stdout)
            self.assertEqual(identity['organization'], 'Glox')
            self.assertEqual(identity['application'], 'Aion2Checklist')
            self.assertEqual(identity['display'], 'A2Checklist')
            self.assertEqual(identity['version'], __version__)
            self.assertTrue(identity['icon'])
            self.assertTrue(identity['path'].replace('\\', '/').endswith('/Glox/Aion2Checklist'))

    def test_all_main_window_titles_use_final_name_and_butterfly_icon(self):
        app = QApplication.instance() or QApplication([])
        apply_theme(app)
        with tempfile.TemporaryDirectory() as directory, SettingsStore(Path(directory) / 'settings.sqlite3') as store:
            for language in ('pt_BR', 'en'):
                for session in (DemoSession(), ChecklistSession(ChecklistRepository(store))):
                    window = MainWindow(session, store, Translator(language))
                    self.assertTrue(window.windowTitle().startswith('A2Checklist'))
                    self.assertNotIn('MVP', window.windowTitle())
                    self.assertNotIn('preview', window.windowTitle().lower())
                    self.assertNotIn('prévia', window.windowTitle().lower())
                    if not session.is_demo:
                        self.assertEqual(window.windowTitle(), 'A2Checklist')
                        titles = []
                        with patch.object(QMessageBox, 'exec', lambda dialog: titles.append(dialog.windowTitle()) or 0):
                            window.about_demo()
                        self.assertIn(__version__, titles[0])
                    self.assertFalse(window.windowIcon().isNull())
                    self.assertEqual({s.width() for s in window.windowIcon().availableSizes()}, {16,24,32,48,64,128,256})
                    window.close()
                    window.deleteLater()
            app.processEvents()

    def test_ico_contains_transparent_images_at_all_required_sizes(self):
        data = (ROOT / 'src/aion_checklist/assets/app.ico').read_bytes()
        self.assertEqual(struct.unpack_from('<HHH', data), (0, 1, 7))
        dimensions = set()
        for index in range(7):
            width,height,_,_,planes,bits,length,offset = struct.unpack_from('<BBBBHHII', data, 6 + index * 16)
            width, height = width or 256, height or 256
            dimensions.add(width)
            self.assertEqual((planes,bits), (1,32))
            image = QImage.fromData(data[offset:offset+length], 'PNG')
            self.assertEqual((image.width(),image.height()), (width,height))
            self.assertTrue(image.hasAlphaChannel())
            self.assertEqual(image.pixelColor(0,0).alpha(), 0)
            self.assertGreater(image.pixelColor(width//2,height//2).alpha(), 128)
        self.assertEqual(dimensions, {16,24,32,48,64,128,256})
