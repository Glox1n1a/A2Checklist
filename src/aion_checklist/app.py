import argparse
from pathlib import Path
import sqlite3
import sys

from PySide6.QtCore import QLockFile, QStandardPaths
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from aion_checklist import __version__
from aion_checklist.domain.validation import ValidationError
from aion_checklist.persistence.checklist import ChecklistRepository
from aion_checklist.persistence.settings import SettingsStore, read_language
from aion_checklist.services.checklist_session import ChecklistSession
from aion_checklist.services.demo_session import DemoSession
from aion_checklist.translations import LANGUAGES, Translator
from aion_checklist.ui.dialogs import LanguageDialog
from aion_checklist.ui.main_window import MainWindow
from aion_checklist.ui.theme import apply_theme


def main(argv=None):
    parser = argparse.ArgumentParser(description="A2Checklist")
    parser.add_argument("--settings-dir", type=Path, help="Use an isolated settings directory (for UI testing).")
    parser.add_argument("--demo", action="store_true", help="Open the isolated, ephemeral legacy demonstration.")
    options = parser.parse_args(argv)
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Glox.A2Checklist")
    app = QApplication(sys.argv[:1])
    # These internal names deliberately remain stable: renaming the product
    # must not move the existing LocalAppData profile.
    app.setApplicationName("Aion2Checklist")
    app.setOrganizationName("Glox")
    app.setApplicationDisplayName("A2Checklist")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "assets/app.ico")))
    apply_theme(app)
    # AppLocalDataLocation resolves under LocalAppData, outside source or PyInstaller extraction.
    directory = options.settings_dir or Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    if options.demo:
        directory = directory / "demo"
    tr = Translator("pt_BR")
    settings = None
    profile_lock = None
    try:
        directory.mkdir(parents=True, exist_ok=True)
        saved_language = read_language(directory / "settings.sqlite3")
        if saved_language in LANGUAGES:
            tr.set_language(saved_language)
        profile_lock = QLockFile(str(directory / "checklist.lock"))
        if not profile_lock.tryLock(0):
            message = "already_open" if profile_lock.error() == QLockFile.LockError.LockFailedError else "startup_error"
            QMessageBox.information(None, tr("error_title"), tr(message))
            return 0
        settings = SettingsStore(directory / "settings.sqlite3")
        saved_language = settings.get("language")
        tr = Translator(saved_language if saved_language in LANGUAGES else "pt_BR")
        if saved_language not in LANGUAGES:
            dialog = LanguageDialog(tr, first_run=True)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return 0
            tr.set_language(dialog.selected_language)
            settings.set("language", tr.language)
        session = DemoSession() if options.demo else ChecklistSession(ChecklistRepository(settings))
        window = MainWindow(session, settings, tr)
        window.show()
        return app.exec()
    except ValidationError as error:
        QMessageBox.critical(None, tr("error_title"), tr(error.key, **error.values))
        return 1
    except (sqlite3.Error, OSError, RuntimeError):
        QMessageBox.critical(None, tr("error_title"), tr("startup_error"))
        return 1
    finally:
        if settings is not None:
            settings.close()
        if profile_lock is not None and profile_lock.isLocked():
            profile_lock.unlock()


if __name__ == "__main__":
    raise SystemExit(main())
