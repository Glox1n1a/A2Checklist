"""Canonical classes, exact user translations and lossless schema-3 compatibility."""
from contextlib import closing
from datetime import UTC, datetime
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox, QPushButton
from aion_checklist.domain.activities import ACTIVITIES, BY_ID
from aion_checklist.domain.models import Character, CLASSES, CLASS_COLORS
from aion_checklist.domain.validation import default_values, validate_character, ValidationError
from aion_checklist.persistence.checklist import ChecklistRepository, character_from_record
from aion_checklist.persistence.migrations import MIGRATIONS, migrate
from aion_checklist.persistence.settings import SettingsStore
from aion_checklist.services.checklist_session import ChecklistSession
from aion_checklist.services.demo_session import DemoSession
from aion_checklist.translations import Translator
from aion_checklist.ui.dashboard import PANEL_ROWS
from aion_checklist.ui.dialogs import CharacterDialog, LanguageDialog, RenameDialog
from aion_checklist.ui.main_window import MainWindow
from aion_checklist.ui.theme import apply_theme

NOW = datetime(2026, 11, 30, 18, 15, tzinfo=UTC)
AT = NOW.isoformat(timespec='microseconds')
CLASSES_PT = {'Ranger': 'Arqueiro', 'Gladiator': 'Gladiador', 'Templar': 'Templário',
              'Assassin': 'Assassino', 'Sorcerer': 'Mago', 'Spiritmaster': 'Espiritualista',
              'Cleric': 'Clérigo', 'Chanter': 'Encantador', 'Brawler': 'Lutador'}
ACTIVITY_NAMES = {
    'account': ('Account Odyle Energy', 'Energia Odyle da Conta'),
    'breeze': ('Breeze Merchant Odyle Energy', 'Energia do Mercado da Brisa'),
    'crafted': ('Crafted Odyle Energy', 'Energia Odyle Transmutada'),
    'nightmare': ('Nightmare Dungeon Tickets', 'Bilhetes da Masmorra Pesadelo'),
    'ascencion': ('Ascension Trial', 'Rito de Ascensão'),
    'abyss': ('Abyss List', 'Lista do Abismo'),
    'reshanta': ('Chaotic Outer Reshanta', 'Piso Exterior de Reshanta do Caos'),
    'siege': ('Abyss Siege', 'Corredores do Abismo'),
    'transcendence': ('Weekly Transcendence', 'Transcendências Semanais'),
    'breeze_server': ('Per Server', 'Por Servidor'), 'breeze_char': ('Per Char', 'Por Personagem'),
    'crafted_server': ('Per Server', 'Por Servidor'), 'crafted_char': ('Per Char', 'Por Personagem'),
}
TABLES = ('settings', 'characters', 'character_values', 'shared_values', 'balance_state', 'reset_state')


def snapshot(connection):
    return {table: sorted(connection.execute(f'SELECT rowid, * FROM {table}').fetchall()) for table in TABLES}


def legacy_database(path):
    connection = sqlite3.connect(path)
    connection.execute('PRAGMA foreign_keys=ON')
    with patch('aion_checklist.persistence.migrations.MIGRATIONS', MIGRATIONS[:3]):
        migrate(connection)
    # Non-sequential rowids and tied sort indices exercise the existing tie-break.
    rows = [(50, '11111111-1111-4111-8111-111111111111', 'Mage', 'Mage Lord 月', 2, '2026-01-01T00:00:00+00:00'),
            (10, '22222222-2222-4222-8222-222222222222', 'Mage', '', 0, '2026-02-01T00:00:00+00:00'),
            (31, '33333333-3333-4333-8333-333333333333', 'Ranger', 'Mage', 2, '2026-03-01T00:00:00+00:00')]
    with connection:
        connection.execute("INSERT INTO settings VALUES ('language','en')")
        connection.execute("INSERT INTO settings VALUES ('review_note','Mage is a custom note')")
        connection.executemany('INSERT INTO characters(rowid,id,class_name,custom_name,sort_index,created_at) VALUES (?,?,?,?,?,?)', rows)
        for index, row in enumerate(rows):
            values = default_values() | {'energy': 223 if index == 0 else 840 if index == 1 else None,
                'nightmare': 7 if index == 0 else 14 if index == 1 else None,
                'reshanta': 4321, 'reshanta.done': True, 'siege': 2, 'siege.done': False,
                'ascencion': True, 'transcendence_3': True, 'transcendence_6': True}
            connection.executemany('INSERT INTO character_values VALUES (?,?,?,?)',
                                   [(row[1], key, value, AT) for key, value in values.items()])
            if index < 2:
                connection.executemany('INSERT INTO balance_state VALUES (?,?,?,?,?)',
                    [(row[1], key, AT, index == 1 and key == 'energy', AT) for key in ('energy', 'nightmare')])
        connection.executemany('INSERT INTO shared_values VALUES (?,?,?)', [('breeze_server', 1, AT), ('crafted_server', 0, AT)])
        connection.executemany('INSERT INTO reset_state VALUES (?,?)', [('weekly', AT), ('siege', AT)])
    return connection


class CanonicalTranslationTests(unittest.TestCase):
    def test_class_catalog_and_validation_use_only_canonical_identifiers(self):
        self.assertEqual(set(CLASSES), set(CLASSES_PT))
        self.assertEqual(set(CLASS_COLORS), set(CLASSES))
        self.assertEqual(CLASS_COLORS['Sorcerer'], '#b7a0f4')
        self.assertEqual(validate_character('Sorcerer', '  Mage Lord  '), 'Mage Lord')
        for invalid in ('Mage', 'Mago', 'Wizard'):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                validate_character(invalid, '')
        with self.assertRaises(ValidationError):
            DemoSession().add('Mage')

    def test_exact_class_names_in_both_languages(self):
        for language in ('en', 'pt_BR'):
            tr = Translator(language)
            for identifier, portuguese in CLASSES_PT.items():
                self.assertEqual(tr.class_name(identifier), identifier if language == 'en' else portuguese)

    def test_exact_activity_and_subactivity_mappings(self):
        for language, position in (('en', 0), ('pt_BR', 1)):
            tr = Translator(language)
            for identifier, names in ACTIVITY_NAMES.items():
                self.assertEqual(tr.activity_name(BY_ID[identifier]), names[position])
            for activity in ACTIVITIES:
                self.assertTrue(tr.activity_name(activity))
            for marker in (3, 6, 9):
                self.assertEqual(tr.activity_name(BY_ID[f'transcendence_{marker}']), f'{marker}x')
        self.assertEqual([a.id for a in ACTIVITIES][10], 'ascencion')

    def test_custom_names_are_never_translated_and_blank_name_uses_class(self):
        for language, fallback in (('en', 'Sorcerer'), ('pt_BR', 'Mago')):
            tr = Translator(language)
            self.assertEqual(tr.character_name(Character('Sorcerer')), fallback)
            for name in ('Mage', 'Mage Lord', 'ArchMage 月', 'Sorcerer', 'Mago'):
                self.assertEqual(tr.character_name(Character('Sorcerer', name)), name)

    def test_catalogs_match_and_obsolete_spellings_are_not_displayed(self):
        en, pt = Translator('en'), Translator('pt_BR')
        self.assertEqual(set(en.strings), set(pt.strings))
        for tr in (en, pt):
            for text in tr.strings.values():
                self.assertNotIn('Ascencion Trial', text)
                self.assertNotIn('Weekly Trasncendece', text)
        self.assertNotIn('Per Server', '\n'.join(pt.strings.values()))
        self.assertNotIn('Abyss Siege', pt('stage_details'))

    def test_legacy_record_boundary_normalizes_only_the_class_column(self):
        character = character_from_record('preserved-id', 'Mage', 'Mage Sorcerer 月')
        self.assertEqual((character.id, character.class_name, character.custom_name),
                         ('preserved-id', 'Sorcerer', 'Mage Sorcerer 月'))
        self.assertEqual(character_from_record('id', 'Ranger', 'Mage').class_name, 'Ranger')
        with self.assertRaises(KeyError):
            Translator('en').class_name('Mage')


class ClassMigrationTests(unittest.TestCase):
    def setUp(self):
        # Keep these historical v3 -> v4 contracts focused on the class change.
        migration_patch = patch('aion_checklist.persistence.migrations.MIGRATIONS', MIGRATIONS[:4])
        migration_patch.start()
        self.addCleanup(migration_patch.stop)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'legacy.sqlite3'

    def test_schema_three_migration_preserves_all_data_and_metadata(self):
        with closing(legacy_database(self.path)) as legacy:
            before = snapshot(legacy)
        with SettingsStore(self.path) as store:
            after = snapshot(store.connection)
            expected = dict(before)
            expected['characters'] = [row[:2] + ('Sorcerer' if row[2] == 'Mage' else row[2],) + row[3:] for row in before['characters']]
            self.assertEqual(after, expected)
            self.assertEqual(store.connection.execute('PRAGMA user_version').fetchone()[0], 4)
            self.assertEqual(store.connection.execute('PRAGMA foreign_keys').fetchone()[0], 1)
            self.assertEqual(store.connection.execute('PRAGMA foreign_key_check').fetchall(), [])
            sql = store.connection.execute("SELECT sql FROM sqlite_master WHERE name='characters'").fetchone()[0]
            self.assertIn("'Sorcerer'", sql)
            self.assertNotIn("'Mage'", sql)
            characters = ChecklistRepository(store).load()[0]
            self.assertEqual([c.custom_name for c in characters], ['', 'Mage', 'Mage Lord 月'])
            self.assertEqual([c.class_name for c in characters], ['Sorcerer', 'Ranger', 'Sorcerer'])
        with SettingsStore(self.path) as reopened:
            self.assertEqual(snapshot(reopened.connection), expected)

    def test_migrated_characters_work_in_session_and_new_characters_store_sorcerer(self):
        with closing(legacy_database(self.path)) as legacy:
            old_ids = {row[0] for row in legacy.execute('SELECT id FROM characters')}
        with SettingsStore(self.path) as store:
            session = ChecklistSession(ChecklistRepository(store), clock=lambda: NOW)
            self.assertEqual({c.id for c in session.characters}, old_ids)
            migrated = next(c for c in session.characters if c.custom_name == 'Mage Lord 月')
            self.assertEqual(migrated.class_name, 'Sorcerer')
            self.assertEqual(session.get_value(migrated.id, 'energy'), 223)
            self.assertEqual(session.get_value(migrated.id, 'reshanta'), 4321)
            added = session.add('Sorcerer', 'Mage Apprentice')
            self.assertNotIn(added.id, old_ids)
            self.assertEqual(store.connection.execute('SELECT class_name,custom_name FROM characters WHERE id=?', (added.id,)).fetchone(), ('Sorcerer', 'Mage Apprentice'))
            with self.assertRaises(ValidationError):
                session.add('Mage')

    def test_current_check_constraint_rejects_legacy_or_localized_identifiers(self):
        with SettingsStore(self.path) as store:
            for invalid in ('Mage', 'Mago'):
                with self.subTest(invalid=invalid), self.assertRaises(sqlite3.IntegrityError), store.connection:
                    store.connection.execute('INSERT INTO characters VALUES (?,?,?,?,?)', ('invalid-' + invalid, invalid, 'Mage', 0, AT))
            repository = ChecklistRepository(store)
            for identifier in CLASSES:
                repository.add(Character(identifier), default_values(), AT)
            self.assertEqual(store.connection.execute('SELECT count(*) FROM characters').fetchone()[0], 9)

    def test_failure_during_parent_rebuild_rolls_back_then_retry_succeeds(self):
        with closing(legacy_database(self.path)) as connection:
            before = snapshot(connection)
            original_schema = connection.execute("SELECT sql FROM sqlite_master WHERE name='characters'").fetchone()[0]
            for prefix in (3, 4):
                broken = MIGRATIONS[:3] + ((4, MIGRATIONS[3][1][:prefix] + ('THIS IS NOT SQL',)),)
                with self.subTest(prefix=prefix), patch('aion_checklist.persistence.migrations.MIGRATIONS', broken):
                    with self.assertRaises(sqlite3.OperationalError):
                        migrate(connection)
                self.assertEqual(snapshot(connection), before)
                self.assertEqual(connection.execute('PRAGMA user_version').fetchone()[0], 3)
                self.assertEqual(connection.execute('PRAGMA foreign_keys').fetchone()[0], 1)
                self.assertEqual(connection.execute("SELECT sql FROM sqlite_master WHERE name='characters'").fetchone()[0], original_schema)
                self.assertIsNone(connection.execute("SELECT name FROM sqlite_master WHERE name='characters_next'").fetchone())
            migrate(connection)
            self.assertEqual(connection.execute('PRAGMA user_version').fetchone()[0], 4)
            self.assertEqual(connection.execute('SELECT count(*) FROM character_values').fetchone()[0], len(before['character_values']))

    def test_foreign_key_check_failure_preserves_original_database(self):
        with closing(legacy_database(self.path)) as connection:
            connection.execute('PRAGMA foreign_keys=OFF')
            with connection:
                connection.execute('INSERT INTO character_values VALUES (?,?,?,?)', ('missing-id', 'energy', 100, AT))
            connection.execute('PRAGMA foreign_keys=ON')
            before = snapshot(connection)
            with self.assertRaises(sqlite3.IntegrityError):
                migrate(connection)
            self.assertEqual(snapshot(connection), before)
            self.assertEqual(connection.execute('PRAGMA user_version').fetchone()[0], 3)
            self.assertEqual(connection.execute('PRAGMA foreign_keys').fetchone()[0], 1)

    def test_repository_legacy_read_boundary_returns_canonical_characters(self):
        with closing(legacy_database(self.path)) as connection:
            characters = ChecklistRepository(SimpleNamespace(connection=connection)).load()[0]
            self.assertEqual([c.class_name for c in characters], ['Sorcerer', 'Ranger', 'Sorcerer'])
            self.assertEqual(characters[2].custom_name, 'Mage Lord 月')


class TranslationUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        apply_theme(cls.app)

    def setUp(self):
        self.widgets = []
        self.directory = tempfile.TemporaryDirectory()
        self.store = SettingsStore(Path(self.directory.name) / 'settings.sqlite3')
        self.session = ChecklistSession(ChecklistRepository(self.store), clock=lambda: NOW)
        self.tr = Translator('pt_BR')

    def tearDown(self):
        for widget in reversed(self.widgets):
            widget.close()
            widget.deleteLater()
        self.app.processEvents()
        self.store.close()
        self.directory.cleanup()

    def keep(self, widget):
        self.widgets.append(widget)
        return widget

    def test_class_selection_uses_translated_names_and_canonical_object_ids(self):
        for language in ('pt_BR', 'en'):
            self.tr.set_language(language)
            dialog = self.keep(CharacterDialog(self.tr))
            for identifier in CLASSES:
                self.assertEqual(dialog.findChild(QPushButton, 'class_' + identifier).text(), self.tr.class_name(identifier))
            self.assertIsNone(dialog.findChild(QPushButton, 'class_Mage'))
            dialog.select_class('Sorcerer')
            self.assertEqual(dialog.class_name, 'Sorcerer')
            self.assertEqual(dialog.class_label.text(), 'Mago' if language == 'pt_BR' else 'Sorcerer')
            dialog.skip()
            self.assertEqual(self.session.add(dialog.class_name, dialog.custom_name).class_name, 'Sorcerer')

    def test_language_switch_preserves_edits_progress_ids_order_names_and_groups(self):
        one = self.session.add('Sorcerer')
        two = self.session.add('Sorcerer', 'Mage Lord')
        self.session.set_value(one.id, 'energy', 100)
        self.session.set_value(one.id, 'breeze_server', True)
        self.session.set_value(two.id, 'transcendence_6', True)
        window = self.keep(MainWindow(self.session, self.store, self.tr))
        window.show()
        self.app.processEvents()
        window.dashboard.expand_all(True)
        window.dashboard.toggle_group('crafted')
        expanded = window.dashboard.expanded.copy()
        window.dashboard.cells[(one.id, 'energy')].editor.setText('222')
        before_order = [c.id for c in self.session.characters]
        for language, expected_name in (('en', 'Sorcerer'), ('pt_BR', 'Mago')):
            def accept(dialog):
                dialog.selected_language = language
                return QDialog.DialogCode.Accepted
            with patch.object(LanguageDialog, 'exec', accept):
                window.change_language()
            self.app.processEvents()
            self.assertEqual(self.session.get_value(one.id, 'energy'), 222)
            self.assertEqual(window.dashboard.expanded, expanded)
            self.assertEqual([c.id for c in self.session.characters], before_order)
            self.assertEqual(two.custom_name, 'Mage Lord')
            self.assertEqual(window.dashboard.table.horizontalHeaderItem(0).text(), expected_name)
            self.assertEqual(window.dashboard.table.horizontalHeaderItem(1).text(), 'Mage Lord')
            self.assertIn(expected_name, window.dashboard.table.horizontalHeaderItem(1).toolTip())
            self.assertTrue(self.session.get_value(two.id, 'transcendence_3'))
            self.assertTrue(self.session.get_value(two.id, 'transcendence_6'))
            self.assertTrue(self.session.get_value(one.id, 'breeze_server'))
            self.assertEqual(self.store.get('language'), language)

    def test_activity_labels_arrows_and_accessibility_follow_current_language(self):
        character = self.session.add('Sorcerer')
        window = self.keep(MainWindow(self.session, self.store, self.tr))
        for language in ('pt_BR', 'en'):
            self.tr.set_language(language)
            window.build_ui()
            board = window.dashboard
            for activity in PANEL_ROWS:
                if activity.id in ('nightmare', 'ascencion', 'ludra'):
                    continue  # Their title is in the existing wrapper header.
                texts = [label.text() for label in board.activity_labels[activity.id].findChildren(QLabel)]
                self.assertIn(self.tr.activity_name(activity), texts)
            self.assertIn(self.tr('activity_ascension'), board.arrows['ascencion_group'].accessibleName())
            self.assertIn(self.tr.class_name('Sorcerer'), board.cells[(character.id, 'energy')].editor.accessibleName())

    def test_rename_badge_and_delete_confirmation_translate_class_not_custom_name(self):
        character = self.session.add('Sorcerer', 'Mage Lord')
        window = self.keep(MainWindow(self.session, self.store, self.tr))
        for language, class_label in (('pt_BR', 'Mago'), ('en', 'Sorcerer')):
            self.tr.set_language(language)
            dialog = self.keep(RenameDialog(character, self.tr))
            self.assertIn(class_label, [label.text() for label in dialog.findChildren(QLabel)])
            self.assertEqual(dialog.name_edit.text(), 'Mage Lord')
            messages = []
            def cancel(message):
                messages.append(message.text())
                return QDialog.DialogCode.Rejected
            with patch.object(QMessageBox, 'exec', cancel):
                window.delete_character(character.id)
            self.assertEqual(messages, [self.tr('delete_question', name='Mage Lord', class_name=class_label)])
            self.assertEqual(len(self.session.characters), 1)


if __name__ == '__main__':
    unittest.main()
