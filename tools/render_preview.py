"""Render the application's own Qt widgets without driving other Windows apps."""
import os
from pathlib import Path
import sys
import tempfile

if "--native" not in sys.argv:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication

from aion_checklist.persistence.settings import SettingsStore
from aion_checklist.persistence.checklist import ChecklistRepository
from aion_checklist.services.checklist_session import ChecklistSession
from aion_checklist.services.demo_session import DemoSession
from aion_checklist.demo.fixtures import example_characters, example_values
from aion_checklist.translations import Translator
from aion_checklist.ui.dialogs import CharacterDialog, LanguageDialog
from aion_checklist.ui.main_window import MainWindow
from aion_checklist.ui.theme import apply_theme


def main():
    output = Path(__file__).resolve().parents[1] / "artifacts"
    output.mkdir(exist_ok=True)
    app = QApplication([])
    # Offscreen Qt does not enumerate the Windows font database. Load local fonts
    # explicitly for accurate previews; the native application uses Windows normally.
    if sys.platform == "win32" and app.platformName() == "offscreen":
        font_dir = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        for filename in ("cambria.ttc", "cambriab.ttf", "segoeui.ttf", "seguisym.ttf"):
            QFontDatabase.addApplicationFont(str(font_dir / filename))
    apply_theme(app)
    tr = Translator("pt_BR")
    with tempfile.TemporaryDirectory() as directory, SettingsStore(Path(directory) / "settings.sqlite3") as settings:
        demo = "--demo" in sys.argv
        session = DemoSession() if demo else ChecklistSession(ChecklistRepository(settings))
        prefix = "demo" if demo else "mvp3"
        window = MainWindow(session, settings, tr)
        window.show()
        app.processEvents()
        if not demo:
            window.grab().save(str(output / "mvp3_empty.png"))
            # Only the temporary preview database receives examples. The normal
            # application always starts without importing these fixtures.
            for index, sample in enumerate(example_characters()):
                character = session.add(sample.class_name, sample.custom_name)
                for field, value in example_values(index).items():
                    if value is not None:
                        session.set_value(character.id, field, value)
            session.set_value(session.characters[0].id, "breeze_server", True)
            window.refresh_characters()
            app.processEvents()
        window.grab().save(str(output / f"{prefix}_pt.png"))
        window.dashboard.expand_all(True)
        window.resize(1250, 1320)
        app.processEvents()
        window.grab().save(str(output / f"{prefix}_expanded.png"))
        tr.set_language("en")
        window.build_ui()
        window.resize(1250, 920)
        window.refresh_time()
        app.processEvents()
        window.grab().save(str(output / f"{prefix}_en.png"))
        window.close()
    tr.set_language("pt_BR")
    language = LanguageDialog(tr, first_run=True)
    language.show()
    app.processEvents()
    language.grab().save(str(output / "preview_language.png"))
    language.close()
    character = CharacterDialog(tr)
    character.show()
    app.processEvents()
    character.grab().save(str(output / "preview_classes.png"))
    character.select_class("Ranger")
    app.processEvents()
    character.grab().save(str(output / "preview_name.png"))
    character.close()
    print(f"Previews rendered in {output}")


if __name__ == "__main__":
    main()
