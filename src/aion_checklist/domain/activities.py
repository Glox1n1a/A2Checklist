"""Stable activity, scope, field and scheduling definitions."""
from dataclasses import dataclass
from enum import StrEnum

from aion_checklist.domain.schedules import RuleMode, Schedule, TemporalRule


class Scope(StrEnum):
    CHARACTER = "character"
    SHARED = "shared"


class FieldKind(StrEnum):
    GROUP = "group"
    CHECK = "check"
    INTEGER = "integer"
    DURATION_CHECK = "duration_check"
    INTEGER_CHECK = "integer_check"


@dataclass(frozen=True)
class Activity:
    id: str
    title: str  # Kept for the existing metadata shape; display uses label_key.
    kind: FieldKind
    label_key: str = ""
    scope: Scope = Scope.CHARACTER
    parent: str | None = None
    maximum: int | None = None
    minimum: int = 0
    rule: str = ""
    hint_key: str = ""
    initial_required: bool = False
    initial_value: int = 0


ACTIVITIES = (
    Activity("account", "", FieldKind.GROUP, label_key="activity_account", hint_key="individual"),
    Activity("energy", "", FieldKind.INTEGER, label_key="current_energy", parent="account",
             maximum=840, rule="energy_grid", hint_key="energy_range", initial_required=True),
    Activity("stacked_energy", "", FieldKind.INTEGER, label_key="stacked_energy", parent="account",
             maximum=2000, hint_key="manual_only"),
    Activity("breeze", "", FieldKind.GROUP, label_key="activity_breeze", hint_key="weekly"),
    Activity("breeze_server", "", FieldKind.CHECK, label_key="per_server", scope=Scope.SHARED,
             parent="breeze", rule="weekly", hint_key="shared"),
    Activity("breeze_char", "", FieldKind.CHECK, label_key="per_char", parent="breeze", rule="weekly", hint_key="individual"),
    Activity("crafted", "", FieldKind.GROUP, label_key="activity_crafted", hint_key="weekly"),
    Activity("crafted_server", "", FieldKind.CHECK, label_key="per_server", scope=Scope.SHARED,
             parent="crafted", rule="weekly", hint_key="shared"),
    Activity("crafted_char", "", FieldKind.CHECK, label_key="per_char", parent="crafted", rule="weekly", hint_key="individual"),
    Activity("nightmare", "", FieldKind.INTEGER, label_key="activity_nightmare", maximum=14,
             rule="daily_tickets", hint_key="tickets_range", initial_required=True),
    Activity("ascencion", "", FieldKind.INTEGER_CHECK, label_key="activity_ascension", maximum=3, rule="weekly", hint_key="weekly"),
    Activity("abyss", "", FieldKind.GROUP, label_key="activity_abyss", hint_key="two_activities"),
    Activity("reshanta", "", FieldKind.DURATION_CHECK, label_key="activity_reshanta",
             parent="abyss", maximum=10800, rule="weekly", hint_key="manual_duration"),
    Activity("siege", "", FieldKind.INTEGER_CHECK, label_key="activity_siege", parent="abyss",
             maximum=3, rule="siege", hint_key="participations"),
    Activity("transcendence", "", FieldKind.GROUP, label_key="activity_transcendence", hint_key="sync_total"),
    Activity("transcendence_3", "", FieldKind.CHECK, label_key="milestone_3x", parent="transcendence", rule="weekly", hint_key="milestone_1"),
    Activity("transcendence_6", "", FieldKind.CHECK, label_key="milestone_6x", parent="transcendence", rule="weekly", hint_key="milestone_2"),
    Activity("transcendence_9", "", FieldKind.CHECK, label_key="milestone_9x", parent="transcendence", rule="weekly", hint_key="milestone_3"),
    Activity("ludra", "", FieldKind.CHECK, label_key="activity_ludra", rule="weekly", hint_key="weekly"),
    Activity("daily_dungeon", "", FieldKind.GROUP, label_key="activity_daily_dungeon", rule="weekly", hint_key="weekly"),
    Activity("daily_dungeon_tickets", "", FieldKind.INTEGER, label_key="daily_dungeon_tickets",
             scope=Scope.SHARED, parent="daily_dungeon", maximum=14, initial_value=14, rule="weekly", hint_key="shared"),
    Activity("daily_dungeon_bonus", "", FieldKind.INTEGER, label_key="daily_dungeon_bonus",
             scope=Scope.SHARED, parent="daily_dungeon", maximum=30, hint_key="manual_only"),
    Activity("daily_dungeon_completed", "", FieldKind.CHECK, label_key="done",
             scope=Scope.SHARED, parent="daily_dungeon", rule="weekly", hint_key="shared"),
)
BY_ID = {activity.id: activity for activity in ACTIVITIES}
GROUPS = tuple(activity.id for activity in ACTIVITIES if activity.kind == FieldKind.GROUP)

# Ordered dependencies; UI and persistence use the same stable field identifiers.
MILESTONE_CHAINS = {
    "transcendence": ("transcendence_3", "transcendence_6", "transcendence_9"),
}

TEMPORAL_RULES = {
    "energy_grid": TemporalRule(Schedule((1, 4, 7, 10, 13, 16, 19, 22)), RuleMode.CREDIT, credit=15, cap=840, pause_at_cap=True),
    "daily_tickets": TemporalRule(Schedule((4,)), RuleMode.CREDIT, credit=2, cap=14),
    "weekly": TemporalRule(Schedule((4,), weekdays=(2,)), RuleMode.RESET),
    "siege": TemporalRule(Schedule((22,), weekdays=(3, 5)), RuleMode.RESET),
}
