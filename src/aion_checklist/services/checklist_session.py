"""Persistent checklist with clock-based recovery, reset and manual corrections."""
from datetime import UTC, datetime

from aion_checklist.domain.activities import BY_ID, MILESTONE_CHAINS, TEMPORAL_RULES, Scope
from aion_checklist.domain.schedules import as_utc, parse_stamp, stamp
from aion_checklist.domain.models import Character
from aion_checklist.domain.validation import (
    ValidationError, default_values, field_definition, is_boolean, validate_character, validate_value,
)
from aion_checklist.services.temporal import build_plan


class ChecklistSession:
    is_demo = False

    def __init__(self, repository, clock=None):
        self.repository = repository
        self.clock = clock or (lambda: datetime.now(UTC))
        self.characters, saved_values, saved_shared, saved_balances = repository.load()
        self.values = {character.id: default_values() for character in self.characters}
        self.shared = default_values(Scope.SHARED)
        self.balance_states = {}
        self.updated_at, self.reset_marks = repository.load_temporal()
        self._temporal_changes = {}
        for character in self.characters:
            validate_character(character.class_name, character.custom_name)
        for cid, key, value in saved_values:
            if key.removesuffix(".done") not in BY_ID:
                continue  # Preserve unknown future fields in the DB.
            activity = field_definition(key)
            if activity.scope != Scope.CHARACTER:
                raise ValidationError("data_error")
            self.values[cid][key] = self.loaded_value(key, value)
        for key, value in saved_shared:
            if key not in BY_ID:
                continue
            if field_definition(key).scope != Scope.SHARED:
                raise ValidationError("data_error")
            self.shared[key] = self.loaded_value(key, value)
        for cid, key, timestamp, paused, processed in saved_balances:
            self.balance_states[(cid, key)] = {"manual_updated_at": timestamp, "recovery_paused": bool(paused), "processed_through": processed or timestamp}
        for values in self.values.values():
            for chain in MILESTONE_CHAINS.values():
                state = [values[key] for key in chain]
                if any(state[index] and not all(state[:index]) for index in range(len(chain))):
                    raise ValidationError("data_error")
        try:
            for timestamp in list(self.updated_at.values()) + list(self.reset_marks.values()):
                parse_stamp(timestamp)
            for state in self.balance_states.values():
                parse_stamp(state["manual_updated_at"])
                parse_stamp(state["processed_through"])
        except (ValueError, TypeError):
            raise ValidationError("data_error") from None
        self.process_due()

    @staticmethod
    def loaded_value(key, value):
        if is_boolean(key):
            if value not in (0, 1):
                raise ValidationError("data_error")
            value = bool(value)
        validate_value(key, value, allow_uninitialized=True)
        return value

    def now(self):
        return as_utc(self.clock())

    def timestamp(self):
        return stamp(self.now())

    def process_due(self, now=None):
        now = self.now() if now is None else as_utc(now)
        plan = build_plan(now, self.values, self.shared, self.balance_states, self.updated_at, self.reset_marks)
        if not plan.has_work:
            return {}
        self.repository.save_temporal(plan)
        changes = {}
        for cid, fields in plan.individual.items():
            for key, update in fields.items():
                self.values[cid][key] = update.value
                self.updated_at[(cid, key)] = update.at
                changes[(cid, key)] = update.value
        for key, update in plan.shared.items():
            self.shared[key] = update.value
            self.updated_at[(None, key)] = update.at
            changes[(None, key)] = update.value
        self.balance_states.update(plan.balances)
        self.reset_marks.update(plan.resets)
        self._temporal_changes.update(changes)
        return changes

    def take_temporal_changes(self):
        changes, self._temporal_changes = self._temporal_changes, {}
        return changes

    def next_credit(self, character_id, field_id, now=None):
        value = self.get_value(character_id, field_id)
        if value is None:
            return None
        state = self.balance_states.get((character_id, field_id))
        if state and state["recovery_paused"]:
            return None
        now = self.now() if now is None else as_utc(now)
        anchor = max(now, parse_stamp(state["processed_through"])) if state else now
        return TEMPORAL_RULES[field_definition(field_id).rule].schedule.next_after(anchor)

    def character(self, character_id):
        for character in self.characters:
            if character.id == character_id:
                return character
        raise ValidationError("character_missing")

    def add(self, class_name, custom_name=""):
        name = validate_character(class_name, custom_name)
        self.process_due()
        character = Character(class_name, name)
        defaults = default_values()
        timestamp = self.timestamp()
        self.repository.add(character, defaults, timestamp)
        self.characters.append(character)
        self.values[character.id] = defaults
        self.updated_at.update({(character.id, key): timestamp for key in defaults})
        return character

    def rename(self, character_id, custom_name):
        character = self.character(character_id)
        name = validate_character(character.class_name, custom_name)
        self.repository.rename(character_id, name)
        character.custom_name = name

    def remove(self, character_id):
        self.character(character_id)
        self.repository.remove(character_id)
        self.characters = [character for character in self.characters if character.id != character_id]
        self.values.pop(character_id)
        self.balance_states = {key: value for key, value in self.balance_states.items() if key[0] != character_id}
        self.updated_at = {key: value for key, value in self.updated_at.items() if key[0] != character_id}

    def get_value(self, character_id, field_id):
        self.character(character_id)
        activity = field_definition(field_id)
        return self.shared[field_id] if activity.scope == Scope.SHARED else self.values[character_id][field_id]

    def set_value(self, character_id, field_id, value):
        self.character(character_id)
        activity = field_definition(field_id)
        validate_value(field_id, value)
        now = self.now()
        self.process_due(now)
        changes = {field_id: value}
        if activity.id == "ascencion":
            changes = ({"ascencion": 3 if value else 0, "ascencion.done": value}
                       if field_id.endswith(".done") else {"ascencion": value, "ascencion.done": value == 3})
        for chain in MILESTONE_CHAINS.values():
            if field_id in chain:
                index = chain.index(field_id)
                affected = chain[:index + 1] if value else chain[index:]
                changes = dict.fromkeys(affected, value)
        timestamp = stamp(now)
        balance = None
        if activity.initial_required:
            rule = TEMPORAL_RULES[activity.rule]
            balance = (field_id, rule.pause_at_cap and value == rule.cap)
        shared = activity.scope == Scope.SHARED
        self.repository.save_fields(character_id, changes, timestamp, shared=shared, balance=balance)
        if shared:
            self.shared.update(changes)
        else:
            self.values[character_id].update(changes)
        self.updated_at.update({(None if shared else character_id, key): timestamp for key in changes})
        if balance is not None:
            self.balance_states[(character_id, field_id)] = {
                "manual_updated_at": timestamp, "recovery_paused": balance[1], "processed_through": timestamp,
            }
        return changes
