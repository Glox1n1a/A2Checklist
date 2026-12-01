"""Persistence, business rules and the actual Qt bindings, using isolated databases."""
from datetime import UTC, datetime, timedelta, timezone
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QLockFile, QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from aion_checklist.domain.activities import MILESTONE_CHAINS
from aion_checklist.domain.validation import ValidationError
from aion_checklist.persistence.checklist import ChecklistRepository
from aion_checklist.persistence.migrations import MIGRATIONS
from aion_checklist.persistence.settings import SettingsStore
from aion_checklist.services.checklist_session import ChecklistSession
from aion_checklist.translations import Translator
from aion_checklist.ui.main_window import MainWindow
from aion_checklist.ui.theme import apply_theme


CHAIN = MILESTONE_CHAINS["transcendence"]


class DatabaseCase(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "settings.sqlite3"
        self.store = SettingsStore(self.path)
        self.addCleanup(self.store.close)
        self.now = datetime(2026, 11, 30, 17, 45, tzinfo=UTC)
        self.session = ChecklistSession(ChecklistRepository(self.store), clock=lambda: self.now)

    def reopen(self):
        self.store.close()
        self.store = SettingsStore(self.path)
        self.addCleanup(self.store.close)
        self.session = ChecklistSession(ChecklistRepository(self.store), clock=lambda: self.now)


class RealDataTests(DatabaseCase):
    def test_new_profile_has_no_demo_and_uninitialized_balances_are_not_zero(self):
        self.assertEqual(self.session.characters, [])
        character = self.session.add("Cleric")
        self.assertEqual(character.display_name, "Cleric")
        self.assertIsNone(self.session.get_value(character.id, "energy"))
        self.assertIsNone(self.session.get_value(character.id, "nightmare"))
        self.assertEqual(self.session.get_value(character.id, "reshanta"), 10800)
        self.assertEqual(self.session.get_value(character.id, "siege"), 0)
        self.reopen()
        self.assertIsNone(self.session.get_value(character.id, "energy"))
        self.assertEqual(self.session.balance_states, {})

    def test_duplicate_classes_and_names_survive_reopen_with_independent_ids(self):
        characters = [self.session.add("Ranger", "Luna") for _ in range(12)]
        for index, character in enumerate(characters):
            self.session.set_value(character.id, "energy", index)
        ids = [character.id for character in characters]
        self.reopen()
        self.assertEqual([character.id for character in self.session.characters], ids)
        self.assertEqual(len(set(ids)), 12)
        for index, character in enumerate(characters):
            self.assertEqual(self.session.get_value(character.id, "energy"), index)

    def test_all_manual_fields_and_completion_values_restore(self):
        character = self.session.add("Sorcerer", "Álvaro 月")
        values = {
            "energy": 0, "nightmare": 14, "breeze_char": True, "crafted_char": True,
            "ascencion.done": True, "reshanta": 1234, "reshanta.done": True,
            "siege": 2, "siege.done": True, "transcendence_9": True,
            "breeze_server": True, "crafted_server": True,
        }
        for field, value in values.items():
            self.session.set_value(character.id, field, value)
        self.reopen()
        self.assertEqual(self.session.characters[0].display_name, "Álvaro 月")
        for field, value in values.items():
            self.assertEqual(self.session.get_value(character.id, field), value)
        self.assertTrue(all(self.session.get_value(character.id, key) for key in CHAIN))
        self.session.set_value(character.id, "reshanta.done", False)
        self.session.set_value(character.id, "siege.done", False)
        self.assertEqual(self.session.get_value(character.id, "reshanta"), 1234)
        self.assertEqual(self.session.get_value(character.id, "siege"), 2)

    def test_per_server_states_and_daily_dungeon_are_shared_and_persisted_once(self):
        one = self.session.add("Ranger", "Same")
        two = self.session.add("Ranger", "Same")
        self.session.set_value(one.id, "breeze_server", True)
        self.assertTrue(self.session.get_value(two.id, "breeze_server"))
        self.assertFalse(self.session.get_value(two.id, "crafted_server"))
        self.session.set_value(two.id, "crafted_server", True)
        self.session.set_value(one.id, "breeze_char", True)
        self.session.set_value(one.id, "crafted_char", True)
        self.session.set_value(one.id, "ascencion.done", True)
        self.reopen()
        for key in ("breeze_char", "crafted_char", "ascencion"):
            self.assertTrue(self.session.get_value(one.id, key))
            self.assertFalse(self.session.get_value(two.id, key))
        self.assertTrue(self.session.get_value(one.id, "crafted_server"))
        self.session.set_value(two.id, "breeze_server", False)
        self.assertFalse(self.session.get_value(one.id, "breeze_server"))
        self.assertEqual(self.store.connection.execute("SELECT count(*) FROM shared_values").fetchone()[0], 5)
        self.assertEqual(self.store.connection.execute(
            "SELECT count(*) FROM character_values WHERE field_id IN ('breeze_server','crafted_server')"
        ).fetchone()[0], 0)
        three = self.session.add("Brawler")
        self.assertTrue(self.session.get_value(three.id, "crafted_server"))

    def test_all_milestone_transitions_are_cumulative(self):
        one = self.session.add("Chanter")
        two = self.session.add("Chanter")
        cases = (
            ("transcendence_6", True, (True, True, False)),
            ("transcendence_9", True, (True, True, True)),
            ("transcendence_9", False, (True, True, False)),
            ("transcendence_9", True, (True, True, True)),
            ("transcendence_6", False, (True, False, False)),
            ("transcendence_9", True, (True, True, True)),
            ("transcendence_3", False, (False, False, False)),
            ("transcendence_3", True, (True, False, False)),
        )
        for field, value, expected in cases:
            self.session.set_value(one.id, field, value)
            self.assertEqual(tuple(self.session.get_value(one.id, key) for key in CHAIN), expected)
            self.assertEqual(tuple(self.session.get_value(two.id, key) for key in CHAIN), (False, False, False))
            with closing(sqlite3.connect(self.path)) as reader:
                saved = dict(reader.execute("SELECT field_id, value FROM character_values WHERE character_id=?", (one.id,)))
                self.assertEqual(tuple(bool(saved[key]) for key in CHAIN), expected)

    def test_milestone_save_is_atomic_when_a_middle_write_fails(self):
        character = self.session.add("Templar")
        self.store.connection.execute("""CREATE TRIGGER fail_middle BEFORE UPDATE ON character_values
            WHEN NEW.field_id = 'transcendence_6' BEGIN SELECT RAISE(ABORT, 'simulated failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.session.set_value(character.id, "transcendence_9", True)
        self.assertFalse(any(self.session.get_value(character.id, key) for key in CHAIN))
        self.reopen()
        self.assertFalse(any(self.session.get_value(character.id, key) for key in CHAIN))

    def test_invalid_values_cannot_reach_database(self):
        character = self.session.add("Assassin")
        cases = {
            "energy": (-1, 841, 3.5, True, "500", None),
            "nightmare": (-1, 15, False, 2.0),
            "siege": (-1, 4, True),
            "reshanta": (-1, 10801, "03:00:00", 60.0),
            "ascencion": (-1, 4, True, "yes", None),
            "reshanta.done": (0, 1, "false"),
            "breeze_server": (2, None),
            "account": (100,),
            "ascencion.done": (0, 1, None),
        }
        before = list(self.store.connection.execute("SELECT * FROM character_values"))
        for field, invalid_values in cases.items():
            for value in invalid_values:
                with self.subTest(field=field, value=value), self.assertRaises(ValidationError):
                    self.session.set_value(character.id, field, value)
        self.assertEqual(list(self.store.connection.execute("SELECT * FROM character_values")), before)

    def test_invalid_character_does_not_create_a_record(self):
        for class_name, name in (("Wizard", "Name"), ("Sorcerer", "bad\nname"), ("Sorcerer", "bad\x00name")):
            with self.assertRaises(ValidationError):
                self.session.add(class_name, name)
        self.assertEqual(self.session.characters, [])
        self.assertEqual(self.store.connection.execute("SELECT count(*) FROM characters").fetchone()[0], 0)

    def test_rename_uses_same_id_and_empty_name_restores_class_label(self):
        character = self.session.add("Brawler", "One")
        self.session.set_value(character.id, "nightmare", 5)
        self.session.rename(character.id, "  Novo nome  ")
        self.reopen()
        self.assertEqual(self.session.characters[0].display_name, "Novo nome")
        self.session.rename(character.id, "   ")
        self.reopen()
        self.assertEqual(self.session.characters[0].display_name, "Brawler")
        self.assertEqual(self.session.characters[0].id, character.id)
        self.assertEqual(self.session.get_value(character.id, "nightmare"), 5)

    def test_delete_cascades_only_individual_progress_and_keeps_shared_state(self):
        one = self.session.add("Spiritmaster")
        two = self.session.add("Spiritmaster")
        self.session.set_value(one.id, "breeze_server", True)
        self.session.set_value(one.id, "energy", 700)
        self.session.set_value(two.id, "energy", 345)
        self.session.remove(one.id)
        self.reopen()
        self.assertEqual([character.id for character in self.session.characters], [two.id])
        self.assertEqual(self.session.get_value(two.id, "energy"), 345)
        for table in ("character_values", "balance_state"):
            self.assertEqual(self.store.connection.execute(f"SELECT count(*) FROM {table} WHERE character_id=?", (one.id,)).fetchone()[0], 0)
        self.session.remove(two.id)
        self.reopen()
        newcomer = self.session.add("Cleric")
        self.assertTrue(self.session.get_value(newcomer.id, "breeze_server"))
        self.assertIsNone(self.session.get_value(newcomer.id, "energy"))

    def test_manual_balance_metadata_is_utc_and_persists_pause_flag(self):
        character = self.session.add("Gladiator")
        self.session.set_value(character.id, "energy", 840)
        state = self.session.balance_states[(character.id, "energy")]
        self.assertTrue(state["recovery_paused"])
        self.assertEqual(datetime.fromisoformat(state["manual_updated_at"]), self.now)
        self.now = (self.now + timedelta(minutes=5)).astimezone(timezone(timedelta(hours=9)))
        self.session.set_value(character.id, "energy", 840)
        self.reopen()
        self.assertTrue(self.session.balance_states[(character.id, "energy")]["recovery_paused"])
        self.assertEqual(self.session.balance_states[(character.id, "energy")]["manual_updated_at"], self.now.astimezone(UTC).isoformat(timespec="microseconds"))
        self.session.set_value(character.id, "energy", 839)
        self.session.set_value(character.id, "nightmare", 14)
        self.reopen()
        self.assertFalse(self.session.balance_states[(character.id, "energy")]["recovery_paused"])
        self.assertFalse(self.session.balance_states[(character.id, "nightmare")]["recovery_paused"])
        # MVP 3 now recovers the balance after the offline interval.
        self.now += timedelta(days=20)
        self.reopen()
        self.assertEqual(self.session.get_value(character.id, "energy"), 840)
        self.assertEqual(self.session.get_value(character.id, "nightmare"), 14)

    def test_storage_failure_preserves_in_memory_and_persisted_values(self):
        character = self.session.add("Sorcerer")
        self.session.set_value(character.id, "energy", 200)
        previous = dict(self.session.balance_states[(character.id, "energy")])
        self.store.connection.execute("PRAGMA query_only=ON")
        with self.assertRaises(sqlite3.OperationalError):
            self.session.set_value(character.id, "energy", 840)
        self.assertEqual(self.session.get_value(character.id, "energy"), 200)
        self.assertEqual(self.session.balance_states[(character.id, "energy")], previous)
        self.reopen()
        self.assertEqual(self.session.get_value(character.id, "energy"), 200)

    def test_committed_changes_survive_abrupt_process_exit(self):
        other_path = Path(self.directory.name) / "crash.sqlite3"
        script = """import os, sys
from datetime import datetime
from pathlib import Path
from aion_checklist.persistence.settings import SettingsStore
from aion_checklist.persistence.checklist import ChecklistRepository
from aion_checklist.services.checklist_session import ChecklistSession
store = SettingsStore(Path(sys.argv[1]))
session = ChecklistSession(ChecklistRepository(store), clock=lambda: datetime.fromisoformat(sys.argv[2]))
character = session.add('Ranger', 'Durable')
session.set_value(character.id, 'energy', 777)
session.set_value(character.id, 'breeze_server', True)
session.set_value(character.id, 'transcendence_9', True)
os._exit(0)
"""
        result = subprocess.run([sys.executable, "-c", script, str(other_path), self.now.isoformat()], env=os.environ | {"PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        with SettingsStore(other_path) as store:
            session = ChecklistSession(ChecklistRepository(store), clock=lambda: self.now)
            character = session.characters[0]
            self.assertEqual(character.display_name, "Durable")
            self.assertEqual(session.get_value(character.id, "energy"), 777)
            self.assertTrue(session.get_value(character.id, "breeze_server"))
            self.assertTrue(all(session.get_value(character.id, key) for key in CHAIN))

    def test_version_one_upgrade_preserves_language_and_imports_no_examples(self):
        legacy_path = Path(self.directory.name) / "legacy.sqlite3"
        with closing(sqlite3.connect(legacy_path)) as connection:
            connection.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            connection.execute("INSERT INTO settings VALUES ('language', 'en')")
            connection.execute("PRAGMA user_version=1")
            connection.commit()
        with SettingsStore(legacy_path) as upgraded:
            self.assertEqual(upgraded.get("language"), "en")
            self.assertEqual(upgraded.connection.execute("PRAGMA user_version").fetchone()[0], 5)
            self.assertEqual(ChecklistSession(ChecklistRepository(upgraded)).characters, [])

    def test_failed_migration_rolls_back_schema_and_preserves_progress(self):
        character = self.session.add("Templar", "Kept")
        self.session.set_value(character.id, "energy", 456)
        self.store.close()
        with patch("aion_checklist.persistence.migrations.MIGRATIONS", MIGRATIONS + ((6, ("CREATE TABLE partial_upgrade (id INTEGER)", "THIS IS NOT SQL")),)):
            with self.assertRaises(sqlite3.OperationalError):
                SettingsStore(self.path)
        self.reopen()
        self.assertEqual(self.session.get_value(character.id, "energy"), 456)
        self.assertEqual(self.store.connection.execute("PRAGMA user_version").fetchone()[0], 5)
        self.assertIsNone(self.store.connection.execute("SELECT name FROM sqlite_master WHERE name='partial_upgrade'").fetchone())

    def test_second_instance_is_blocked_using_saved_language(self):
        self.store.set("language", "en")
        lock = QLockFile(str(Path(self.directory.name) / "checklist.lock"))
        self.assertTrue(lock.tryLock(0))
        try:
            script = """import sys
from PySide6.QtWidgets import QMessageBox
from aion_checklist.app import main
QMessageBox.information = lambda parent, title, text: print(text)
raise SystemExit(main(['--settings-dir', sys.argv[1]]))
"""
            result = subprocess.run([sys.executable, "-c", script, self.directory.name], env=os.environ | {"PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("This profile is already open", result.stdout)
            self.assertEqual(self.store.get("language"), "en")
        finally:
            lock.unlock()


class RealUiTests(DatabaseCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        apply_theme(cls.app)

    def setUp(self):
        super().setUp()
        self.one = self.session.add("Ranger", "Same")
        self.two = self.session.add("Ranger", "Same")
        self.window = MainWindow(self.session, self.store, Translator("pt_BR"))
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(self.window.close)

    def test_ui_shared_checkboxes_sync_both_directions(self):
        board = self.window.dashboard
        board.expanded["breeze"] = True
        board.apply_expansion()
        board.cells[(self.one.id, "breeze_server")].checkbox.click()
        self.assertTrue(board.cells[(self.two.id, "breeze_server")].checkbox.isChecked())
        self.assertEqual(board.summaries[(self.two.id, "breeze")].text(), "1 / 2")
        board.cells[(self.two.id, "breeze_server")].checkbox.click()
        self.assertFalse(board.cells[(self.one.id, "breeze_server")].checkbox.isChecked())
        board.cells[(self.one.id, "breeze_char")].checkbox.click()
        self.assertFalse(board.cells[(self.two.id, "breeze_char")].checkbox.isChecked())

    def test_ui_milestones_keep_group_open_without_changing_other_character(self):
        board = self.window.dashboard
        board.expanded["transcendence"] = True
        board.apply_expansion()
        board.cells[(self.two.id, CHAIN[0])].checkbox.click()
        board.cells[(self.one.id, CHAIN[-1])].checkbox.click()
        self.assertTrue(board.expanded["transcendence"])
        self.assertTrue(all(board.cells[(self.one.id, key)].checkbox.isChecked() for key in CHAIN))
        self.assertEqual([board.cells[(self.two.id, key)].checkbox.isChecked() for key in CHAIN], [True, False, False])
        board.toggle_group("transcendence")
        self.assertFalse(board.expanded["transcendence"])
        board.toggle_group("transcendence")
        self.assertTrue(board.expanded["transcendence"])
        board.cells[(self.one.id, CHAIN[0])].checkbox.click()
        self.assertFalse(any(board.cells[(self.one.id, key)].checkbox.isChecked() for key in CHAIN))
        self.assertTrue(self.session.get_value(self.two.id, CHAIN[0]))

    def test_valid_keyboard_edit_autosaves_without_leaving_field(self):
        editor = self.window.dashboard.cells[(self.one.id, "energy")].editor
        editor.setFocus()
        QTest.keyClicks(editor, "615")
        QTest.qWait(550)
        self.assertEqual(self.session.get_value(self.one.id, "energy"), 615)
        with closing(sqlite3.connect(self.path)) as reader:
            value = reader.execute("SELECT value FROM character_values WHERE character_id=? AND field_id='energy'", (self.one.id,)).fetchone()[0]
            self.assertEqual(value, 615)

    def test_invalid_keyboard_edit_preserves_balance_and_shows_localized_error(self):
        editor = self.window.dashboard.cells[(self.one.id, "nightmare")].editor
        editor.setText("8")
        editor.commit()
        editor.setFocus()
        editor.selectAll()
        QTest.keyClicks(editor, "15")
        QTest.qWait(550)
        self.assertEqual(self.session.get_value(self.one.id, "nightmare"), 8)
        self.assertEqual(editor.text(), "15")  # No disruptive restoration while typing.
        QTest.keyClick(editor, Qt.Key.Key_Return)
        self.assertEqual(editor.text(), "8")
        self.assertIn("0 a 14", self.window.status_label.text())

    def test_pending_edit_commits_when_window_closes(self):
        editor = self.window.dashboard.cells[(self.one.id, "energy")].editor
        editor.setText("321")
        self.window.close()
        with SettingsStore(self.path) as store:
            restored = ChecklistSession(ChecklistRepository(store), clock=lambda: self.now)
            self.assertEqual(restored.get_value(self.one.id, "energy"), 321)

    def test_ui_storage_failure_restores_widgets_and_session(self):
        board = self.window.dashboard
        self.store.connection.execute("PRAGMA query_only=ON")
        field = board.cells[(self.one.id, "ascencion")]
        field.checkbox.click()
        self.assertFalse(field.checkbox.isChecked())
        self.assertFalse(self.session.get_value(self.one.id, "ascencion"))
        editor = board.cells[(self.one.id, "energy")].editor
        editor.setText("700")
        editor.commit()
        self.assertIsNone(editor.value)
        self.assertEqual(editor.text(), "")
        self.assertIn("Não foi possível salvar", self.window.status_label.text())
        self.store.connection.execute("PRAGMA query_only=OFF")

    def test_real_add_rename_and_cancel_delete_flow(self):
        def add_named():
            dialog = QApplication.activeModalWidget()
            dialog.select_class("Ranger")
            dialog.name_edit.setText("Same")
            dialog.confirm()
        QTimer.singleShot(0, add_named)
        self.window.add_character()
        self.assertEqual(len(self.session.characters), 3)
        added = self.session.characters[-1]
        def rename():
            dialog = QApplication.activeModalWidget()
            dialog.name_edit.setText("")
            dialog.accept()
        QTimer.singleShot(0, rename)
        self.window.rename_character(added.id)
        self.assertEqual(added.display_name, "Ranger")
        QTimer.singleShot(0, lambda: QApplication.activeModalWidget().reject())
        self.window.delete_character(added.id)
        self.assertEqual(len(self.session.characters), 3)
        with SettingsStore(self.path) as store:
            restored = ChecklistSession(ChecklistRepository(store), clock=lambda: self.now)
            self.assertEqual([character.id for character in restored.characters], [self.one.id, self.two.id, added.id])
            self.assertEqual(restored.characters[-1].display_name, "Ranger")


if __name__ == "__main__":
    unittest.main()
