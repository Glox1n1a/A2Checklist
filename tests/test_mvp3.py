"""Temporal acceptance tests. All passage of time uses FakeClock, never Windows."""
from contextlib import closing
import ctypes
from ctypes import wintypes
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from aion_checklist.domain.activities import MILESTONE_CHAINS, TEMPORAL_RULES
from aion_checklist.domain.models import Character
from aion_checklist.domain.schedules import BRASILIA, Schedule, as_utc, stamp
from aion_checklist.domain.validation import default_values
from aion_checklist.persistence.checklist import ChecklistRepository
from aion_checklist.persistence.migrations import MIGRATIONS
from aion_checklist.persistence.settings import SettingsStore
from aion_checklist.services.checklist_session import ChecklistSession
from aion_checklist.translations import Translator
from aion_checklist.ui.main_window import MainWindow
from aion_checklist.ui.system_events import needs_time_refresh
from aion_checklist.ui.time_display import TimeDisplay, system_local_datetime
from aion_checklist.ui.theme import apply_theme


SP = ZoneInfo(BRASILIA)
CHAIN = MILESTONE_CHAINS["transcendence"]


def brasilia(text):
    return datetime.fromisoformat(text).replace(tzinfo=SP).astimezone(UTC)


class FakeClock:
    def __init__(self, text="2026-11-30T12:30:00"):
        self.set(text)

    def set(self, text):
        self.instant = brasilia(text)

    def __call__(self):
        return self.instant


class TemporalCase(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "settings.sqlite3"
        self.clock = FakeClock()
        self.store = SettingsStore(self.path)
        self.addCleanup(self.store.close)
        self.session = ChecklistSession(ChecklistRepository(self.store), self.clock)

    def character(self, energy=None, tickets=None):
        character = self.session.add("Ranger", "Same")
        if energy is not None:
            self.session.set_value(character.id, "energy", energy)
        if tickets is not None:
            self.session.set_value(character.id, "nightmare", tickets)
        return character.id

    def advance(self, text):
        self.clock.set(text)
        return self.session.process_due()

    def reopen(self):
        self.store.close()
        self.store = SettingsStore(self.path)
        self.addCleanup(self.store.close)
        self.session = ChecklistSession(ChecklistRepository(self.store), self.clock)

    def value(self, cid, key):
        return self.session.get_value(cid, key)


class EnergyTests(TemporalCase):
    def test_all_eight_grid_boundaries_are_fixed_and_inclusive(self):
        self.clock.set("2026-11-30T00:59:59")
        cid = self.character(100)
        for index, hour in enumerate((1, 4, 7, 10, 13, 16, 19, 22)):
            self.advance(f"2026-11-30T{hour:02}:00:00")
            self.assertEqual(self.value(cid, "energy"), 100 + (index + 1) * 15)
            self.session.process_due()
            self.assertEqual(self.value(cid, "energy"), 100 + (index + 1) * 15)
        self.assertEqual(self.session.next_credit(cid, "energy"), brasilia("2026-12-01T01:00:00"))

    def test_initialization_between_slots_waits_for_fixed_next_slot(self):
        self.clock.set("2026-11-30T13:01:00")
        cid = self.character(100)
        self.assertEqual(self.session.next_credit(cid, "energy"), brasilia("2026-11-30T16:00:00"))
        self.advance("2026-11-30T15:59:59.999999")
        self.assertEqual(self.value(cid, "energy"), 100)
        self.advance("2026-11-30T16:00:00")
        self.assertEqual(self.value(cid, "energy"), 115)

    def test_initialization_exactly_on_grid_does_not_receive_that_credit(self):
        self.clock.set("2026-11-30T13:00:00")
        cid = self.character(100)
        self.session.process_due()
        self.assertEqual(self.value(cid, "energy"), 100)
        self.assertEqual(self.session.next_credit(cid, "energy"), brasilia("2026-11-30T16:00:00"))

    def test_offline_recovery_restores_once_and_persists_each_cursor(self):
        self.clock.set("2026-11-30T13:30:00")
        cid = self.character(100)
        self.clock.set("2026-12-01T12:59:59")
        self.reopen()
        self.assertEqual(self.value(cid, "energy"), 205)  # 16, 19, 22, 01, 04, 07, 10.
        self.assertEqual(self.session.balance_states[(cid, "energy")]["processed_through"], stamp(brasilia("2026-12-01T10:00:00")))
        self.session.process_due()
        self.reopen()
        self.assertEqual(self.value(cid, "energy"), 205)

    def test_cap_pauses_without_banking_and_manual_correction_restarts_grid(self):
        self.clock.set("2026-11-30T13:30:00")
        cid = self.character(830)
        self.advance("2026-11-30T16:00:00")
        self.assertEqual(self.value(cid, "energy"), 840)
        self.assertTrue(self.session.balance_states[(cid, "energy")]["recovery_paused"])
        paused_cursor = self.session.balance_states[(cid, "energy")]["processed_through"]
        self.advance("2026-12-20T16:10:00")
        self.assertEqual(self.session.balance_states[(cid, "energy")]["processed_through"], paused_cursor)
        self.assertIsNone(self.session.next_credit(cid, "energy"))
        self.session.set_value(cid, "energy", 840)
        self.assertIsNone(self.session.next_credit(cid, "energy"))
        self.session.set_value(cid, "energy", 830)
        self.assertEqual(self.session.next_credit(cid, "energy"), brasilia("2026-12-20T19:00:00"))
        self.advance("2026-12-20T18:59:59")
        self.assertEqual(self.value(cid, "energy"), 830)
        self.advance("2026-12-20T19:00:00")
        self.assertEqual(self.value(cid, "energy"), 840)

    def test_uninitialized_zero_and_paused_characters_are_independent(self):
        one, two, three = self.character(0), self.character(), self.character(840)
        self.advance("2026-11-30T13:00:00")
        self.assertEqual(self.value(one, "energy"), 15)
        self.assertIsNone(self.value(two, "energy"))
        self.assertEqual(self.value(three, "energy"), 840)
        self.assertNotIn((two, "energy"), self.session.balance_states)

    def test_manual_correction_supersedes_old_due_credit(self):
        cid = self.character(100)
        self.clock.set("2026-11-30T13:01:00")
        self.session.set_value(cid, "energy", 200)
        self.assertEqual(self.value(cid, "energy"), 200)
        self.advance("2026-11-30T16:00:00")
        self.assertEqual(self.value(cid, "energy"), 215)

    def test_multi_year_offline_stops_at_the_first_cap_event(self):
        self.clock.set("2026-11-30T00:00:00")
        cid = self.character(0, 0)
        self.advance("2046-11-30T12:00:00")
        self.assertEqual(self.value(cid, "energy"), 840)
        self.assertEqual(self.value(cid, "nightmare"), 14)
        self.assertEqual(self.session.balance_states[(cid, "energy")]["processed_through"], stamp(brasilia("2026-12-06T22:00:00")))
        self.assertEqual(self.session.balance_states[(cid, "nightmare")]["processed_through"], stamp(brasilia("2046-11-30T04:00:00")))

    def test_clock_rollback_does_not_duplicate_processed_credits(self):
        cid = self.character(100)
        self.advance("2026-11-30T13:00:00")
        self.advance("2026-11-30T12:00:00")
        self.advance("2026-11-30T13:00:00")
        self.assertEqual(self.value(cid, "energy"), 115)
        self.advance("2026-11-30T16:00:00")
        self.assertEqual(self.value(cid, "energy"), 130)


class TicketTests(TemporalCase):
    def test_daily_credit_adds_two_instead_of_replacing_or_zeroing(self):
        self.clock.set("2026-12-01T03:59:59")
        cid = self.character(tickets=5)
        self.advance("2026-12-01T04:00:00")
        self.assertEqual(self.value(cid, "nightmare"), 7)
        self.session.process_due()
        self.assertEqual(self.value(cid, "nightmare"), 7)

    def test_wednesday_has_only_one_normal_daily_credit(self):
        self.clock.set("2026-12-01T05:00:00")
        cid = self.character(tickets=3)
        self.advance("2026-12-02T04:00:00")
        self.assertEqual(self.value(cid, "nightmare"), 5)
        self.reopen()
        self.assertEqual(self.value(cid, "nightmare"), 5)

    def test_offline_daily_credits_cap_at_fourteen_and_do_not_bank_excess(self):
        self.clock.set("2026-11-30T05:00:00")
        cid = self.character(tickets=13)
        self.advance("2026-12-02T05:00:00")
        self.assertEqual(self.value(cid, "nightmare"), 14)
        self.assertEqual(self.session.balance_states[(cid, "nightmare")]["processed_through"], stamp(brasilia("2026-12-02T04:00:00")))
        self.session.set_value(cid, "nightmare", 0)
        self.advance("2026-12-04T04:00:00")
        self.assertEqual(self.value(cid, "nightmare"), 4)
        self.reopen()
        self.assertEqual(self.value(cid, "nightmare"), 4)

    def test_manual_update_at_four_waits_until_the_following_day(self):
        self.clock.set("2026-12-01T04:00:00")
        cid = self.character(tickets=7)
        self.assertEqual(self.session.next_credit(cid, "nightmare"), brasilia("2026-12-02T04:00:00"))
        self.advance("2026-12-02T03:59:59")
        self.assertEqual(self.value(cid, "nightmare"), 7)
        self.advance("2026-12-02T04:00:00")
        self.assertEqual(self.value(cid, "nightmare"), 9)

    def test_uninitialized_ticket_balance_stays_unknown_offline(self):
        cid = self.character()
        self.advance("2027-03-01T12:00:00")
        self.assertIsNone(self.value(cid, "nightmare"))
        self.assertIsNone(self.session.next_credit(cid, "nightmare"))


class ResetTests(TemporalCase):
    def fill(self, cid):
        for field in ("breeze_server", "crafted_server", "breeze_char", "crafted_char", "ascencion.done", "transcendence_9"):
            self.session.set_value(cid, field, True)
        for field, value in (("reshanta", 3723), ("reshanta.done", True), ("siege", 2), ("siege.done", True)):
            self.session.set_value(cid, field, value)

    def test_wednesday_reset_restores_all_weekly_fields_and_only_normal_credits(self):
        self.clock.set("2026-12-01T20:00:00")
        cid, other = self.character(200, 5), self.character()
        self.fill(cid)
        self.session.set_value(other, "ascencion.done", True)
        self.advance("2026-12-02T03:59:59")
        self.assertTrue(self.value(cid, "ascencion"))
        self.advance("2026-12-02T04:00:00")
        for field in ("breeze_server", "crafted_server", "breeze_char", "crafted_char", "ascencion", "reshanta.done", *CHAIN):
            self.assertFalse(self.value(cid, field), field)
        self.assertFalse(self.value(other, "breeze_server"))
        self.assertFalse(self.value(other, "ascencion"))
        self.assertEqual(self.value(cid, "reshanta"), 10800)
        self.assertEqual(self.value(cid, "energy"), 245)
        self.assertEqual(self.value(cid, "nightmare"), 7)
        self.assertEqual(self.value(cid, "siege"), 2)
        self.assertTrue(self.value(cid, "siege.done"))

    def test_siege_resets_thursday_and_saturday_at_twenty_two_only(self):
        self.clock.set("2026-12-03T21:59:59")
        cid = self.character()
        self.session.set_value(cid, "siege", 3)
        self.session.set_value(cid, "siege.done", True)
        self.advance("2026-12-03T22:00:00")
        self.assertEqual(self.value(cid, "siege"), 0)
        self.assertFalse(self.value(cid, "siege.done"))
        self.clock.set("2026-12-04T21:00:00")
        self.session.set_value(cid, "siege", 2)
        self.session.set_value(cid, "siege.done", True)
        self.advance("2026-12-04T22:00:00")
        self.assertEqual(self.value(cid, "siege"), 2)
        self.advance("2026-12-05T21:59:59")
        self.assertTrue(self.value(cid, "siege.done"))
        self.advance("2026-12-05T22:00:00")
        self.assertEqual(self.value(cid, "siege"), 0)
        self.assertFalse(self.value(cid, "siege.done"))

    def test_multiple_offline_resets_show_current_cycle_without_duplication(self):
        self.clock.set("2026-12-01T20:00:00")
        cid = self.character(10, 1)
        self.fill(cid)
        self.clock.set("2026-12-21T12:00:00")
        self.reopen()
        self.assertFalse(self.value(cid, "breeze_server"))
        self.assertFalse(any(self.value(cid, field) for field in CHAIN))
        self.assertEqual(self.value(cid, "reshanta"), 10800)
        self.assertEqual(self.value(cid, "siege"), 0)
        self.assertEqual(self.session.reset_marks["weekly"], stamp(brasilia("2026-12-16T04:00:00")))
        self.assertEqual(self.session.reset_marks["siege"], stamp(brasilia("2026-12-19T22:00:00")))
        self.session.set_value(cid, "ascencion.done", True)
        self.session.set_value(cid, "siege", 1)
        self.reopen()
        self.assertTrue(self.value(cid, "ascencion"))
        self.assertEqual(self.value(cid, "siege"), 1)

    def test_manual_edit_exactly_at_reset_belongs_to_new_cycle(self):
        self.clock.set("2026-12-02T03:59:59")
        cid = self.character()
        self.session.set_value(cid, "ascencion.done", True)
        self.clock.set("2026-12-02T04:00:00")
        self.session.set_value(cid, "ascencion.done", True)
        self.session.set_value(cid, "transcendence_9", True)
        self.reopen()
        self.assertTrue(self.value(cid, "ascencion"))
        self.assertTrue(all(self.value(cid, key) for key in CHAIN))

    def test_manual_duration_never_decreases_between_resets(self):
        cid = self.character()
        self.session.set_value(cid, "reshanta", 6500)
        self.advance("2026-12-01T23:59:59")
        self.assertEqual(self.value(cid, "reshanta"), 6500)

    def test_failed_temporal_transaction_can_retry_without_partial_or_duplicate_events(self):
        self.clock.set("2026-12-02T03:59:59")
        cid = self.character(100, 4)
        self.session.set_value(cid, "ascencion.done", True)
        previous = dict(self.session.reset_marks)
        self.store.connection.execute("""CREATE TRIGGER fail_cursor BEFORE UPDATE ON balance_state
            WHEN NEW.field_id='energy' BEGIN SELECT RAISE(ABORT, 'simulated cursor failure'); END""")
        self.clock.set("2026-12-02T04:00:00")
        with self.assertRaises(sqlite3.IntegrityError):
            self.session.process_due()
        self.assertEqual(self.value(cid, "energy"), 100)
        self.assertEqual(self.value(cid, "nightmare"), 4)
        self.assertTrue(self.value(cid, "ascencion"))
        self.assertEqual(self.session.reset_marks, previous)
        with closing(sqlite3.connect(self.path)) as reader:
            self.assertEqual(reader.execute("SELECT value FROM character_values WHERE character_id=? AND field_id='energy'", (cid,)).fetchone()[0], 100)
        self.store.connection.execute("DROP TRIGGER fail_cursor")
        self.session.process_due()
        self.assertEqual(self.value(cid, "energy"), 115)
        self.assertEqual(self.value(cid, "nightmare"), 6)
        self.assertFalse(self.value(cid, "ascencion"))
        self.reopen()
        self.assertEqual(self.value(cid, "energy"), 115)
        self.assertEqual(self.value(cid, "nightmare"), 6)

    def test_version_two_upgrade_uses_manual_anchors_and_preserves_new_cycle_edits(self):
        legacy_path = Path(self.directory.name) / "mvp2.sqlite3"
        old = stamp(brasilia("2026-12-01T14:00:00"))
        current_cycle = stamp(brasilia("2026-12-02T04:30:00"))
        with patch("aion_checklist.persistence.migrations.MIGRATIONS", MIGRATIONS[:2]), SettingsStore(legacy_path) as legacy:
            legacy.set("language", "en")
            repository = ChecklistRepository(legacy)
            one, two = Character("Sorcerer", "Old"), Character("Sorcerer", "New")
            # Only this historical SQL fixture writes the legacy identifier.
            with legacy.connection:
                for index, (character, at) in enumerate(((one, old), (two, current_cycle))):
                    legacy.connection.execute(
                        "INSERT INTO characters VALUES (?, 'Mage', ?, ?, ?)",
                        (character.id, character.custom_name, index, at),
                    )
                    legacy.connection.executemany(
                        "INSERT INTO character_values VALUES (?, ?, ?, ?)",
                        [(character.id, key, value, at) for key, value in default_values().items()],
                    )
            repository.save_fields(one.id, {"energy": 100, "nightmare": 4, "ascencion": True, "reshanta": 100, "reshanta.done": True}, old)
            repository.save_fields(two.id, {"ascencion": True}, current_cycle)
            repository.save_fields(one.id, {"breeze_server": True}, old, shared=True)
            with legacy.connection:
                legacy.connection.executemany(
                    "INSERT INTO balance_state (character_id, field_id, manual_updated_at, recovery_paused) VALUES (?, ?, ?, 0)",
                    [(one.id, "energy", old), (one.id, "nightmare", old)],
                )
        self.clock.set("2026-12-02T05:00:00")
        with SettingsStore(legacy_path) as upgraded:
            restored = ChecklistSession(ChecklistRepository(upgraded), self.clock)
            self.assertEqual(upgraded.get("language"), "en")
            self.assertEqual(restored.get_value(one.id, "energy"), 175)
            self.assertEqual(restored.get_value(one.id, "nightmare"), 6)
            self.assertFalse(restored.get_value(one.id, "ascencion"))
            self.assertTrue(restored.get_value(two.id, "ascencion"))
            self.assertFalse(restored.get_value(two.id, "breeze_server"))
            self.assertEqual(restored.get_value(one.id, "reshanta"), 10800)
            self.assertFalse(restored.get_value(one.id, "reshanta.done"))
            restored = ChecklistSession(ChecklistRepository(upgraded), self.clock)
            self.assertEqual(restored.get_value(one.id, "energy"), 175)


class TimezoneTests(unittest.TestCase):
    def test_naive_instants_are_rejected(self):
        with self.assertRaises(ValueError):
            Schedule((4,)).next_after(datetime(2026, 12, 1))

    def test_weekly_conversion_changes_both_date_and_weekday(self):
        event = brasilia("2026-12-02T04:00:00")
        display = TimeDisplay(Translator("pt_BR"), lambda instant: instant.astimezone(ZoneInfo("Pacific/Honolulu")))
        self.assertEqual(display.event(event), "ter 01/12/2026 21:00")
        self.assertEqual(event, brasilia("2026-12-02T04:00:00"))

    def test_siege_conversion_to_next_day_and_timezone_switch_leave_instant_unchanged(self):
        event = brasilia("2026-12-03T22:00:00")
        target = ["America/New_York"]
        display = TimeDisplay(Translator("en"), lambda instant: instant.astimezone(ZoneInfo(target[0])))
        self.assertEqual(display.event(event), "Thu 2026-12-03 20:00")
        target[0] = "Pacific/Kiritimati"
        self.assertEqual(display.event(event), "Fri 2026-12-04 15:00")
        schedule = TEMPORAL_RULES["siege"].schedule
        self.assertEqual(schedule.next_after(brasilia("2026-12-03T21:00:00")), event)

    def test_local_dst_changes_display_but_not_brasilia_event(self):
        schedule = TEMPORAL_RULES["weekly"].schedule
        before = schedule.next_after(brasilia("2026-03-03T12:00:00"))
        after = schedule.next_after(before)
        display = TimeDisplay(Translator("en"), lambda instant: instant.astimezone(ZoneInfo("America/New_York")))
        self.assertTrue(display.event(before).endswith("02:00"))
        self.assertTrue(display.event(after).endswith("03:00"))
        self.assertEqual((after - before).total_seconds(), 7 * 24 * 3600)

    def test_full_energy_grid_is_converted_and_ordered_across_midnight(self):
        events = TEMPORAL_RULES["energy_grid"].schedule.next_occurrences(brasilia("2026-11-30T12:00:00"), 8)
        display = TimeDisplay(Translator("en"), lambda instant: instant.astimezone(ZoneInfo("Asia/Tokyo")))
        self.assertEqual(display.event(events[0]), "Tue 2026-12-01 01:00")
        self.assertEqual(len(set(events)), 8)
        self.assertTrue(all((two - one).total_seconds() == 10800 for one, two in zip(events, events[1:])))

    def test_native_local_conversion_keeps_aware_instant(self):
        event = brasilia("2026-12-03T22:00:00")
        local = system_local_datetime(event)
        self.assertIsNotNone(local.utcoffset())
        self.assertEqual(as_utc(local), event)

    def test_windows_resume_and_time_change_messages_are_recognized(self):
        for wparam in (0x0006, 0x0007, 0x0012):
            self.assertTrue(needs_time_refresh(0x0218, wparam))
        self.assertFalse(needs_time_refresh(0x0218, 0x0004))
        self.assertTrue(needs_time_refresh(0x001E))
        self.assertTrue(needs_time_refresh(0x001A))
        self.assertFalse(needs_time_refresh(0x000F))


class TemporalUiTests(TemporalCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        apply_theme(cls.app)

    def setUp(self):
        super().setUp()
        self.clock.set("2026-12-02T03:59:59")
        self.cid = self.character(100, 4)
        self.window = MainWindow(self.session, self.store, Translator("pt_BR"))
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(self.window.close)

    def test_live_timer_recovers_even_when_energy_menu_is_collapsed(self):
        board = self.window.dashboard
        board.expanded["account"] = False
        board.apply_expansion()
        self.clock.set("2026-12-02T04:00:00")
        QTest.qWait(1150)
        self.assertEqual(self.value(self.cid, "energy"), 115)
        self.assertEqual(board.summaries[(self.cid, "account")].text(), "115 / 840")
        self.assertIn("03:00:00", board.cells[(self.cid, "energy")].note.text())

    def test_resume_notification_catches_entire_sleep_interval_and_updates_widgets(self):
        self.session.set_value(self.cid, "ascencion.done", True)
        self.clock.set("2026-12-02T10:00:00")
        self.window.system_events.request_refresh()
        self.app.processEvents()
        self.assertEqual(self.value(self.cid, "energy"), 145)
        self.assertEqual(self.window.dashboard.cells[(self.cid, "energy")].editor.text(), "145")
        self.assertEqual(self.value(self.cid, "nightmare"), 6)
        self.assertFalse(self.window.dashboard.cells[(self.cid, "ascencion")].checkbox.isChecked())

    @unittest.skipUnless(sys.platform == "win32", "Windows MSG routing")
    def test_native_resume_filter_routes_own_message_without_suspending_windows(self):
        self.clock.set("2026-12-02T07:00:00")
        message = wintypes.MSG()
        message.message, message.wParam = 0x0218, 0x0012
        self.assertEqual(self.window.system_events.nativeEventFilter(QByteArray(b"windows_generic_MSG"), ctypes.addressof(message)), (False, 0))
        self.app.processEvents()
        self.assertEqual(self.value(self.cid, "energy"), 130)

    def test_automatic_update_preserves_valid_draft_then_manual_edit_sets_new_anchor(self):
        editor = self.window.dashboard.cells[(self.cid, "energy")].editor
        editor.setText("20")
        editor.setModified(True)
        self.clock.set("2026-12-02T04:00:00")
        self.window.refresh_time()
        self.assertEqual(self.value(self.cid, "energy"), 115)
        self.assertEqual(editor.text(), "20")
        editor.commit()
        self.assertEqual(self.value(self.cid, "energy"), 20)
        self.clock.set("2026-12-02T07:00:00")
        self.window.refresh_time()
        self.assertEqual(self.value(self.cid, "energy"), 35)

    def test_invalid_draft_restores_latest_automatically_recovered_balance(self):
        editor = self.window.dashboard.cells[(self.cid, "energy")].editor
        editor.setText("9999")
        editor.setModified(True)
        self.clock.set("2026-12-02T04:00:00")
        self.window.refresh_time()
        self.assertEqual(editor.text(), "9999")
        editor.commit()
        self.assertEqual(editor.text(), "115")
        self.assertEqual(self.value(self.cid, "energy"), 115)
        self.assertIn("0 a 840", self.window.status_label.text())

    def test_timezone_change_refreshes_visible_local_schedule_without_changing_data(self):
        target = ["Pacific/Honolulu"]
        self.window.time_display.converter = lambda instant: instant.astimezone(ZoneInfo(target[0]))
        self.window.refresh_time()
        hint = self.window.dashboard.hint_labels["breeze"].text()
        self.assertIn("ter 01/12 21:00", hint)
        target[0] = "Asia/Tokyo"
        self.window.refresh_time()
        self.assertIn("qua 02/12 16:00", self.window.dashboard.hint_labels["breeze"].text())
        self.assertEqual(self.value(self.cid, "energy"), 100)
        self.assertIn("GMT+09:00", self.window.profile_description.text())


if __name__ == "__main__":
    unittest.main()
