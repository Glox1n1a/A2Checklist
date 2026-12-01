"""Meaningful MVP 1 checks. Temporal and shared checklist rules are deferred."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from aion_checklist.domain.activities import ACTIVITIES, BY_ID, Scope
from aion_checklist.domain.models import CLASSES
from aion_checklist.persistence.settings import SettingsStore
from aion_checklist.services.demo_session import DemoSession
from aion_checklist.translations import Translator
from aion_checklist.ui.components import CompletionField, DurationEditor, IntegerEditor
from aion_checklist.ui.dashboard import Dashboard
from aion_checklist.ui.dialogs import CharacterDialog
from aion_checklist.ui.main_window import MainWindow
from aion_checklist.ui.theme import apply_theme


class Mvp1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        apply_theme(cls.app)

    def setUp(self):
        self.tr = Translator("pt_BR")
        self.widgets = []

    def tearDown(self):
        for widget in reversed(self.widgets):
            widget.close()
            widget.deleteLater()
        self.app.processEvents()

    def keep(self, widget):
        self.widgets.append(widget)
        return widget

    def test_repeated_names_and_classes_have_independent_identity(self):
        session = DemoSession()
        one = session.add("Ranger", "Luna")
        two = session.add("Ranger", "Luna")
        self.assertNotEqual(one.id, two.id)
        session.set_value(one.id, "energy", 300)
        self.assertIsNone(session.get_value(two.id, "energy"))
        for _ in range(15):
            session.add("Ranger")
        self.assertGreater(len(session.characters), 9)

    def test_definitions_have_five_shared_fields(self):
        self.assertEqual({a.id for a in ACTIVITIES if a.scope == Scope.SHARED}, {"breeze_server", "crafted_server", "daily_dungeon_tickets", "daily_dungeon_bonus", "daily_dungeon_completed"})
        self.assertEqual(len({a.id for a in ACTIVITIES}), len(ACTIVITIES))
        self.assertEqual(len(CLASSES), 9)

    def test_demo_is_not_restored_as_real_progress(self):
        first = DemoSession()
        first.add("Brawler", "Temporary")
        first.set_value(first.characters[0].id, "energy", 123)
        second = DemoSession()
        self.assertEqual(len(second.characters), 4)
        self.assertEqual(second.get_value(second.characters[0].id, "energy"), 615)

    def test_language_setting_survives_reopen_and_migration_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.sqlite3"
            store = SettingsStore(path)
            store.set("language", "en")
            store.close()
            store = SettingsStore(path)
            self.assertEqual(store.get("language"), "en")
            self.assertEqual(store.connection.execute("PRAGMA user_version").fetchone()[0], 5)
            self.assertEqual(store.connection.execute("SELECT count(*) FROM settings").fetchone()[0], 1)
            tables = {row[0] for row in store.connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            self.assertIn("settings", tables)
            self.assertEqual(store.connection.execute("SELECT count(*) FROM characters").fetchone()[0], 0)
            store.close()

    def test_translations_have_matching_keys(self):
        pt = Translator("pt_BR")
        en = Translator("en")
        self.assertEqual(set(pt.strings), set(en.strings))
        self.assertEqual(en("name_placeholder"), "Character name (optional)")

    def test_class_selection_opens_name_step_and_skip_uses_class(self):
        dialog = self.keep(CharacterDialog(self.tr))
        self.assertEqual(len([b for b in dialog.findChildren(QPushButton) if b.objectName().startswith("class_")]), 9)
        dialog.select_class("Assassin")
        self.assertEqual(dialog.stack.currentIndex(), 1)
        dialog.name_edit.setText("Ignored")
        dialog.skip()
        session = DemoSession()
        character = session.add(dialog.class_name, dialog.custom_name)
        self.assertEqual(character.display_name, "Assassin")

    def test_character_name_confirm_allows_unicode_and_blank(self):
        dialog = self.keep(CharacterDialog(self.tr))
        dialog.select_class("Sorcerer")
        dialog.name_edit.setText("  Álvaro 月  ")
        dialog.confirm()
        self.assertEqual(dialog.custom_name, "Álvaro 月")

    def test_integer_input_rejects_out_of_range_and_non_integer(self):
        editor = self.keep(IntegerEditor(BY_ID["energy"], 615, self.tr))
        errors = []
        editor.invalid_input.connect(errors.append)
        for text in ("841", "-1", "3.5", "abc", ""):
            editor.setText(text)
            editor.commit()
            self.assertEqual(editor.value, 615)
            self.assertEqual(editor.text(), "615")
        self.assertEqual(len(errors), 5)
        for value in (0, 840):
            editor.setText(str(value))
            editor.commit()
            self.assertEqual(editor.value, value)

    def test_uninitialized_counter_is_blank_and_not_zero(self):
        editor = self.keep(IntegerEditor(BY_ID["nightmare"], None, self.tr))
        self.assertEqual(editor.text(), "")
        editor.commit()
        self.assertIsNone(editor.value)
        editor.setText("15")
        editor.commit()
        self.assertIsNone(editor.value)
        editor.setText("0")
        editor.commit()
        self.assertEqual(editor.value, 0)

    def test_duration_mask_and_bounds_preserve_last_value(self):
        editor = self.keep(DurationEditor(7200, self.tr))
        errors = []
        editor.invalid_input.connect(errors.append)
        self.assertEqual(editor.inputMask(), "99:99:99;_")
        for text in ("03:00:01", "02:60:00", "04:00:00", "01:00:"):
            editor.setText(text)
            editor.commit()
            self.assertEqual(editor.value, 7200)
            self.assertEqual(editor.text(), "02:00:00")
        self.assertEqual(len(errors), 4)
        editor.setText("03:00:00")
        editor.commit()
        self.assertEqual(editor.value, 10800)

    def test_completion_hides_and_restores_both_field_types(self):
        for activity_id, original in (("reshanta", 7199), ("siege", 2)):
            field = self.keep(CompletionField(BY_ID[activity_id], original, False, self.tr))
            field.show()
            self.app.processEvents()
            field.checkbox.setChecked(True)
            self.assertTrue(field.editor.isHidden())
            self.assertEqual(field.editor.value, original)
            field.checkbox.setChecked(False)
            self.assertFalse(field.editor.isHidden())
            self.assertEqual(field.editor.value, original)

    def test_collapse_preserves_every_character_value_and_row_alignment(self):
        session = DemoSession()
        board = self.keep(Dashboard(session, self.tr))
        board.resize(850, 550)
        board.show()
        before = {key: dict(value) for key, value in session.values.items()}
        for _ in range(2):
            board.toggle_group("abyss")
        self.assertEqual(before, session.values)
        for row in range(len(ACTIVITIES)):
            self.assertEqual(board.labels_table.rowHeight(row), board.table.rowHeight(row))
            self.assertEqual(board.labels_table.isRowHidden(row), board.table.isRowHidden(row))
        board.expand_all(True)
        self.app.processEvents()
        board.table.verticalScrollBar().setValue(120)
        self.assertEqual(board.table.verticalScrollBar().value(), board.labels_table.verticalScrollBar().value())
        board.table.horizontalScrollBar().setValue(120)
        self.assertEqual(board.labels_table.horizontalScrollBar().value(), 0)
        self.assertEqual(board.table.horizontalHeader().height(), board.labels_table.horizontalHeader().height())

    def test_duplicate_column_edits_are_independent(self):
        session = DemoSession()
        board = self.keep(Dashboard(session, self.tr))
        first, second = session.characters[1], session.characters[3]
        field = board.cells[(first.id, "nightmare")]
        field.editor.setText("5")
        field.editor.commit()
        self.assertEqual(session.get_value(first.id, "nightmare"), 5)
        self.assertEqual(session.get_value(second.id, "nightmare"), 4)

    def test_delete_confirmation_cancel_and_accept(self):
        with tempfile.TemporaryDirectory() as directory, SettingsStore(Path(directory) / "settings.sqlite3") as store:
            window = self.keep(MainWindow(DemoSession(), store, self.tr))
            cid = window.session.characters[0].id
            def reject_delete():
                dialog = QApplication.activeModalWidget()
                self.assertIsInstance(dialog, QMessageBox)
                dialog.reject()
            QTimer.singleShot(0, reject_delete)
            window.delete_character(cid)
            self.assertEqual(len(window.session.characters), 4)
            def accept_delete():
                dialog = QApplication.activeModalWidget()
                for choice in dialog.buttons():
                    if dialog.buttonRole(choice) == QMessageBox.ButtonRole.DestructiveRole:
                        choice.click()
                        return
            QTimer.singleShot(0, accept_delete)
            window.delete_character(cid)
            self.assertEqual(len(window.session.characters), 3)
            self.assertNotIn(cid, window.session.values)
            store.close()

    def test_language_switch_keeps_session_and_expanded_groups(self):
        with tempfile.TemporaryDirectory() as directory, SettingsStore(Path(directory) / "settings.sqlite3") as store:
            window = self.keep(MainWindow(DemoSession(), store, self.tr))
            cid = window.session.characters[0].id
            window.session.set_value(cid, "energy", 321)
            window.dashboard.expanded["crafted"] = True
            def choose_english():
                dialog = QApplication.activeModalWidget()
                dialog.options.button(1).setChecked(True)
                dialog.confirm()
            QTimer.singleShot(0, choose_english)
            window.change_language()
            self.assertEqual(window.tr.language, "en")
            self.assertEqual(store.get("language"), "en")
            self.assertEqual(window.session.get_value(cid, "energy"), 321)
            self.assertTrue(window.dashboard.expanded["crafted"])
            self.assertIn("Demo", window.windowTitle())
            store.close()

    def test_empty_state_and_add_after_deleting_all(self):
        session = DemoSession()
        for character in list(session.characters):
            session.remove(character.id)
        board = self.keep(Dashboard(session, self.tr))
        self.assertEqual(board.stack.currentWidget(), board.empty)
        session.add("Brawler")
        board.rebuild()
        self.assertEqual(board.stack.currentWidget(), board.matrix)
        self.assertEqual(board.table.columnCount(), 1)


if __name__ == "__main__":
    unittest.main()
