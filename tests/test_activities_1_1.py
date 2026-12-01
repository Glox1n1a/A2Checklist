"""Version 1.1 contracts using isolated profiles and a simulated clock."""
from contextlib import closing
from pathlib import Path
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from PySide6.QtWidgets import QApplication
from aion_checklist.domain.activities import ACTIVITIES, BY_ID, Scope
from aion_checklist.domain.models import Character
from aion_checklist.domain.schedules import stamp
from aion_checklist.domain.validation import ValidationError
from aion_checklist.persistence.checklist import ChecklistRepository
from aion_checklist.persistence.migrations import MIGRATIONS, migrate
from aion_checklist.persistence.settings import SettingsStore
from aion_checklist.services.checklist_session import ChecklistSession
from aion_checklist.ui.dashboard import PANEL_GROUPS, PANEL_ROWS
from aion_checklist.ui.main_window import MainWindow
from aion_checklist.ui.theme import apply_theme
from aion_checklist.translations import Translator
from test_mvp3 import FakeClock, brasilia


DAILY = ('daily_dungeon_tickets', 'daily_dungeon_bonus', 'daily_dungeon_completed')


class ActivityCase(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'settings.sqlite3'
        self.clock = FakeClock('2026-12-01T20:00:00')
        self.store = SettingsStore(self.path)
        self.addCleanup(self.store.close)
        self.session = ChecklistSession(ChecklistRepository(self.store), self.clock)
        self.one = self.session.add('Sorcerer', 'Mage Lord')
        self.two = self.session.add('Ranger', 'Mage Lord')

    def value(self, key, character=None):
        return self.session.get_value((character or self.one).id, key)

    def set(self, key, value, character=None):
        return self.session.set_value((character or self.one).id, key, value)

    def reopen(self):
        self.store.close()
        self.store = SettingsStore(self.path)
        self.addCleanup(self.store.close)
        self.session = ChecklistSession(ChecklistRepository(self.store), self.clock)


class NewActivityTests(ActivityCase):
    def test_ludra_is_individual_persistent_and_resets_at_wednesday_four(self):
        self.set('ludra', True)
        self.reopen()
        self.assertTrue(self.value('ludra'))
        self.assertFalse(self.value('ludra', self.two))
        self.clock.set('2026-12-02T03:59:59')
        self.session.process_due()
        self.assertTrue(self.value('ludra'))
        self.clock.set('2026-12-02T04:00:00')
        self.session.process_due()
        self.assertFalse(self.value('ludra'))

    def test_stacked_energy_bounds_persistence_and_no_temporal_coupling(self):
        for value in (0, 2000):
            self.set('stacked_energy', value)
            self.assertEqual(self.value('stacked_energy'), value)
        for invalid in (-1, 2001, 1.5, True, '10', None):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                self.set('stacked_energy', invalid)
        self.set('energy', 100)
        self.assertEqual(self.value('stacked_energy', self.two), 0)
        self.clock.set('2027-01-15T12:00:00')
        self.reopen()
        self.assertEqual(self.value('stacked_energy'), 2000)
        self.assertEqual(self.value('energy'), 840)
        self.set('stacked_energy', 0)
        self.assertEqual(self.value('energy'), 840)

    def test_ascension_counter_checkbox_pair_and_independence(self):
        for value in (0, 1, 2, 3, 2, 1):
            self.set('ascencion', value)
            self.assertEqual(self.value('ascencion'), value)
            self.assertEqual(self.value('ascencion.done'), value == 3)
            self.assertEqual(self.value('ascencion', self.two), 0)
        self.set('ascencion.done', True)
        self.assertEqual(self.value('ascencion'), 3)
        self.set('ascencion.done', False)
        self.assertEqual(self.value('ascencion'), 0)
        for invalid in (-1, 4, 1.5, True, '2'):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                self.set('ascencion', invalid)
        self.set('ascencion', 2)
        self.reopen()
        self.assertEqual((self.value('ascencion'), self.value('ascencion.done')), (2, False))
        self.clock.set('2026-12-02T04:00:00')
        self.session.process_due()
        self.assertEqual((self.value('ascencion'), self.value('ascencion.done')), (0, False))

    def test_daily_bounds_shared_values_completion_and_character_lifecycle(self):
        self.assertEqual([self.value(key) for key in DAILY], [14, 0, False])
        for key, maximum in zip(DAILY[:2], (14, 30)):
            for valid in (0, maximum):
                self.set(key, valid)
                self.assertEqual(self.value(key, self.two), valid)
            for invalid in (-1, maximum + 1, 1.5, True, '1', None):
                with self.subTest(key=key, invalid=invalid), self.assertRaises(ValidationError):
                    self.set(key, invalid)
        self.set(DAILY[0], 5)
        self.set(DAILY[1], 23)
        self.set(DAILY[2], True)
        self.assertEqual([self.value(key, self.two) for key in DAILY], [5, 23, True])
        self.set(DAILY[2], False, self.two)
        self.assertEqual([self.value(key) for key in DAILY], [5, 23, False])
        third = self.session.add('Cleric')
        self.assertEqual([self.value(key, third) for key in DAILY], [5, 23, False])
        for character in tuple(self.session.characters):
            self.session.remove(character.id)
        self.reopen()
        replacement = self.session.add('Templar')
        self.assertEqual([self.value(key, replacement) for key in DAILY], [5, 23, False])
        rows = self.store.connection.execute("SELECT field_id, count(*) FROM shared_values GROUP BY field_id").fetchall()
        self.assertEqual(rows, sorted((key, 1) for key in DAILY))
        self.assertEqual(self.store.connection.execute("SELECT count(*) FROM character_values WHERE field_id LIKE 'daily_dungeon_%'").fetchone()[0], 0)

    def test_daily_has_no_daily_recovery_and_weekly_replaces_not_adds(self):
        self.clock.set('2026-11-30T20:00:00')
        self.set(DAILY[0], 5)
        self.set(DAILY[1], 21)
        self.set(DAILY[2], True)
        self.clock.set('2026-12-01T04:00:00')
        self.session.process_due()
        self.assertEqual([self.value(key) for key in DAILY], [5, 21, True])
        self.clock.set('2026-12-02T04:00:00')
        self.session.process_due()
        self.assertEqual([self.value(key) for key in DAILY], [14, 21, False])

    def test_offline_resets_once_and_current_cycle_edits_survive(self):
        self.set('ludra', True)
        self.set('ascencion.done', True)
        self.set(DAILY[0], 2)
        self.set(DAILY[1], 30)
        self.set(DAILY[2], True)
        self.clock.set('2026-12-16T04:00:00')
        self.reopen()
        self.assertEqual([self.value(key) for key in ('ludra', 'ascencion', 'ascencion.done', *DAILY)], [False, 0, False, 14, 30, False])
        self.set(DAILY[0], 4)  # Boundary edits belong to the new cycle.
        self.set(DAILY[2], True)
        self.set('ludra', True)
        self.set('ascencion', 2)
        before = self.store.connection.total_changes
        self.assertEqual(self.session.process_due(), {})
        self.assertEqual(self.store.connection.total_changes, before)
        self.reopen()
        self.assertEqual([self.value(key) for key in ('ludra', 'ascencion', *DAILY)], [True, 2, 4, 30, True])

    def test_shared_sql_constraints_and_failed_write_preserve_all_columns(self):
        for key, invalid in ((DAILY[0], 15), (DAILY[1], 31), (DAILY[2], 2), ('breeze_server', 2)):
            with self.subTest(key=key), self.assertRaises(sqlite3.IntegrityError), self.store.connection:
                self.store.connection.execute('INSERT OR REPLACE INTO shared_values VALUES (?,?,?)', (key, invalid, self.session.timestamp()))
        with patch.object(self.session.repository, 'save_fields', side_effect=sqlite3.OperationalError('test')):
            with self.assertRaises(sqlite3.OperationalError):
                self.set(DAILY[0], 7)
        self.assertEqual(self.value(DAILY[0], self.two), 14)


class ActivityMigrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'legacy.sqlite3'
        self.at = stamp(brasilia('2026-12-01T20:00:00'))
        with patch('aion_checklist.persistence.migrations.MIGRATIONS', MIGRATIONS[:4]), SettingsStore(self.path) as store:
            repo = ChecklistRepository(store)
            for index in range(2):
                repo.add(Character('Sorcerer', 'Mage Lord', id=f'kept-{index}'),
                         {'ascencion': bool(index), 'energy': 123, 'transcendence_3': True, 'unknown_future': 17}, self.at)
            repo.save_fields(None, {'breeze_server': True, 'crafted_server': False}, self.at, shared=True)
            store.set('language', 'en')
            with store.connection:
                store.connection.execute('INSERT INTO reset_state VALUES (?,?)', ('weekly', stamp(brasilia('2026-11-25T04:00:00'))))
                store.connection.execute('INSERT INTO balance_state VALUES (?,?,?,?,?)', ('kept-0', 'energy', self.at, 0, self.at))

    def test_v4_upgrade_preserves_metadata_and_converts_only_legacy_trial_once(self):
        with closing(sqlite3.connect(self.path)) as connection:
            kept = {table: connection.execute(f'SELECT rowid,* FROM {table}').fetchall() for table in ('characters', 'settings', 'reset_state', 'balance_state')}
            progress = connection.execute("SELECT * FROM character_values WHERE field_id != 'ascencion' ORDER BY character_id,field_id").fetchall()
        with SettingsStore(self.path) as store:
            connection = store.connection
            self.assertEqual(connection.execute('PRAGMA user_version').fetchone()[0], 5)
            for table, rows in kept.items():
                self.assertEqual(connection.execute(f'SELECT rowid,* FROM {table}').fetchall(), rows)
            self.assertEqual(connection.execute("SELECT * FROM character_values WHERE field_id NOT IN ('ascencion','ascencion.done','stacked_energy','ludra') ORDER BY character_id,field_id").fetchall(), progress)
            for index in range(2):
                values = dict(connection.execute('SELECT field_id,value FROM character_values WHERE character_id=?', (f'kept-{index}',)))
                self.assertEqual((values['ascencion'], values['ascencion.done']), (3 * index, index))
            self.assertEqual(connection.execute('PRAGMA foreign_key_check').fetchall(), [])
            connection.execute("UPDATE character_values SET value=2 WHERE character_id='kept-1' AND field_id='ascencion'")
            connection.execute("UPDATE character_values SET value=0 WHERE character_id='kept-1' AND field_id='ascencion.done'")
            connection.commit()
        with SettingsStore(self.path) as reopened:
            self.assertEqual(reopened.connection.execute("SELECT value FROM character_values WHERE character_id='kept-1' AND field_id='ascencion'").fetchone()[0], 2)

    def test_existing_counter_pair_is_not_reconverted(self):
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("UPDATE character_values SET value=2 WHERE character_id='kept-1' AND field_id='ascencion'")
            connection.execute('INSERT INTO character_values VALUES (?,?,?,?)', ('kept-1', 'ascencion.done', 0, self.at))
        with SettingsStore(self.path) as store:
            self.assertEqual(store.connection.execute("SELECT value FROM character_values WHERE character_id='kept-1' AND field_id='ascencion'").fetchone()[0], 2)

    def test_upgrade_processes_overdue_reset_and_keeps_new_cycle_edits(self):
        clock = FakeClock('2026-12-02T05:00:00')
        with SettingsStore(self.path) as store:
            session = ChecklistSession(ChecklistRepository(store), clock)
            self.assertEqual(session.get_value('kept-1', 'ascencion'), 0)
            self.assertFalse(session.get_value('kept-1', 'ascencion.done'))
            self.assertEqual(session.get_value('kept-1', DAILY[0]), 14)
            for key, value in zip((*DAILY, 'ludra', 'ascencion'), (6, 19, True, True, 2)):
                session.set_value('kept-1', key, value)
        with SettingsStore(self.path) as store:
            session = ChecklistSession(ChecklistRepository(store), clock)
            self.assertEqual([session.get_value('kept-1', key) for key in (*DAILY, 'ludra', 'ascencion')], [6, 19, True, True, 2])

    def test_migration_rolls_back_even_after_shared_table_replacement(self):
        with closing(sqlite3.connect(self.path)) as connection:
            before = tuple(connection.iterdump())
            broken = MIGRATIONS[:4] + ((5, MIGRATIONS[4][1] + ('THIS IS NOT SQL',)),)
            with patch('aion_checklist.persistence.migrations.MIGRATIONS', broken), self.assertRaises(sqlite3.OperationalError):
                migrate(connection)
            self.assertEqual(tuple(connection.iterdump()), before)
            self.assertEqual(connection.execute('PRAGMA user_version').fetchone()[0], 4)
            migrate(connection)
            self.assertEqual(connection.execute('PRAGMA user_version').fetchone()[0], 5)


class ActivityUiTests(ActivityCase):
    def setUp(self):
        super().setUp()
        self.app = QApplication.instance() or QApplication([])
        apply_theme(self.app)
        self.tr = Translator('en')
        self.window = MainWindow(self.session, self.store, self.tr)
        self.addCleanup(self.window.close)
        self.window.show()
        self.board = self.window.dashboard
        self.board.expand_all(True)
        self.app.processEvents()

    def test_trial_programmatic_uncheck_never_zeros_partial_count(self):
        cell = self.board.cells[(self.one.id, 'ascencion')]
        for value in (3, 1, 2, 3):
            with patch.object(self.session.repository, 'save_fields', wraps=self.session.repository.save_fields) as save:
                cell.editor.setText(str(value))
                cell.editor.commit()
                self.assertEqual(save.call_count, 1)
            self.assertEqual(self.value('ascencion'), value)
            self.assertEqual(cell.checkbox.isChecked(), value == 3)
            self.assertFalse(cell.editor.isHidden())
            self.assertEqual(self.board.summaries[(self.one.id, 'ascencion_group')].text(), f'{value} / 3')
        cell.checkbox.click()
        self.assertEqual(cell.editor.text(), '0')
        cell.checkbox.click()
        self.assertEqual(cell.editor.text(), '3')

    def test_daily_edits_write_once_and_completion_updates_every_column(self):
        for key, value in zip(DAILY[:2], (7, 24)):
            with patch.object(self.session.repository, 'save_fields', wraps=self.session.repository.save_fields) as save:
                editor = self.board.cells[(self.one.id, key)].editor
                editor.setText(str(value))
                editor.commit()
                self.assertEqual(save.call_count, 1)
            self.assertEqual(self.board.cells[(self.two.id, key)].editor.text(), str(value))
        with patch.object(self.session.repository, 'save_fields', wraps=self.session.repository.save_fields) as save:
            self.board.cells[(self.two.id, DAILY[2])].checkbox.click()
            self.assertEqual(save.call_count, 1)
        for character in (self.one, self.two):
            self.assertTrue(self.board.cells[(character.id, DAILY[2])].checkbox.isChecked())
            for key in DAILY[:2]:
                cell = self.board.cells[(character.id, key)]
                self.assertTrue(cell.controls.isHidden())
                self.assertFalse(cell.completed.isHidden())
                self.assertEqual(cell.completed.text(), 'Completed')
        self.assertEqual([self.value(key) for key in DAILY], [7, 24, True])
        self.board.cells[(self.one.id, DAILY[2])].checkbox.click()
        self.assertEqual([self.value(key) for key in DAILY], [7, 24, False])
        self.assertFalse(self.board.cells[(self.two.id, DAILY[0])].controls.isHidden())

    def test_reset_clears_completion_presentation_in_all_columns(self):
        self.board.cells[(self.one.id, DAILY[2])].checkbox.click()
        self.clock.set('2026-12-02T04:00:00')
        self.window.refresh_time()
        for character in (self.one, self.two):
            self.assertFalse(self.board.cells[(character.id, DAILY[2])].checkbox.isChecked())
            self.assertFalse(self.board.cells[(character.id, DAILY[0])].controls.isHidden())
            self.assertEqual(self.board.cells[(character.id, DAILY[0])].editor.text(), '14')

    def test_exact_translations_order_alignment_scroll_and_language_switch(self):
        expected = {'ludra': ('Sanctuary: Ludra', 'Santuário: Ludra'), 'daily_dungeon': ('Daily Dungeon', 'Masmorra Diária'),
                    'stacked_energy': ('Stacked Odyle Energy', 'Energia Odyle Adicionais'),
                    DAILY[0]: ('Account Daily Dungeon Tickets', 'Tickets de Masmorra Diária da Conta'),
                    DAILY[1]: ('Bonus Daily Dungeon', 'Masmorra Diária Adicionais'), DAILY[2]: ('Completed', 'Concluído')}
        self.assertEqual(PANEL_GROUPS[-2:], ('ludra_group', 'daily_dungeon'))
        self.assertEqual(BY_ID['stacked_energy'].parent, 'account')
        self.assertEqual({a.id for a in ACTIVITIES if a.scope == Scope.SHARED}, {'breeze_server', 'crafted_server', *DAILY})
        self.set(DAILY[0], 9)
        self.set(DAILY[2], True)
        for index, language in enumerate(('en', 'pt_BR')):
            self.tr.set_language(language)
            self.window.build_ui()
            board = self.window.dashboard
            board.expand_all(True)
            self.app.processEvents()
            for key, names in expected.items():
                self.assertEqual(self.tr.activity_name(BY_ID[key]), names[index])
            for row in range(len(PANEL_ROWS)):
                self.assertEqual(board.labels_table.rowHeight(row), board.table.rowHeight(row))
                self.assertEqual(board.labels_table.rowViewportPosition(row), board.table.rowViewportPosition(row))
            board.table.verticalScrollBar().setValue(150)
            self.assertEqual(board.labels_table.verticalScrollBar().value(), board.table.verticalScrollBar().value())
            self.assertEqual(board.table.horizontalHeader().height(), board.labels_table.horizontalHeader().height())
            self.assertEqual([c.custom_name for c in self.session.characters], ['Mage Lord', 'Mage Lord'])
            self.assertEqual(board.cells[(self.one.id, DAILY[0])].completed.text(), self.tr('done'))
            self.assertEqual(self.value(DAILY[0]), 9)
            board.toggle_group('daily_dungeon')
            self.assertTrue(board.table.isRowHidden(board.row_for[DAILY[0]]))


if __name__ == '__main__':
    unittest.main()
