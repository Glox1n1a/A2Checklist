from aion_checklist.demo.fixtures import example_characters, example_values
from aion_checklist.domain.activities import ACTIVITIES, BY_ID, FieldKind, Scope
from aion_checklist.domain.models import Character, CLASSES
from aion_checklist.domain.validation import ValidationError, default_values, validate_value


class DemoSession:
    """Historical in-memory preview; new activities follow their current contracts.

    UUID-keyed state deliberately permits repeated names and repeated classes.
    Original shared checks and milestones retain their legacy demo behavior.
    No progress from this object is written to the settings database.
    """

    is_demo = True

    def __init__(self):
        self.characters = example_characters()
        self.shared = {key: value for key, value in default_values(Scope.SHARED).items() if key.startswith("daily_dungeon_")}
        self.values = {}
        for index, character in enumerate(self.characters):
            self.values[character.id] = self.defaults() | example_values(index)

    @staticmethod
    def defaults():
        values = {}
        for activity in ACTIVITIES:
            if activity.kind == FieldKind.GROUP or activity.parent == "daily_dungeon":
                continue
            if activity.kind == FieldKind.CHECK:
                values[activity.id] = False
            elif activity.initial_required:
                values[activity.id] = None
            else:
                values[activity.id] = 10800 if activity.kind == FieldKind.DURATION_CHECK else activity.initial_value
            if activity.kind in (FieldKind.DURATION_CHECK, FieldKind.INTEGER_CHECK):
                values[f"{activity.id}.done"] = False
        return values

    def add(self, class_name: str, custom_name: str = "") -> Character:
        if class_name not in CLASSES:
            raise ValidationError("class_error")
        character = Character(class_name, custom_name.strip())
        self.characters.append(character)
        self.values[character.id] = self.defaults()
        return character

    def remove(self, character_id: str):
        self.characters = [c for c in self.characters if c.id != character_id]
        self.values.pop(character_id, None)

    def set_value(self, character_id: str, field_id: str, value):
        activity = BY_ID[field_id.removesuffix(".done")]
        if activity.parent == "daily_dungeon":
            validate_value(field_id, value)
            self.shared[field_id] = value
            return {field_id: value}
        if activity.id == "ascencion":
            validate_value(field_id, value)
            changes = ({"ascencion": 3 if value else 0, "ascencion.done": value}
                       if field_id.endswith(".done") else {"ascencion": value, "ascencion.done": value == 3})
            self.values[character_id].update(changes)
            return changes
        if activity.id in ("stacked_energy", "ludra"):
            validate_value(field_id, value)
        self.values[character_id][field_id] = value
        return {field_id: value}

    def rename(self, character_id, custom_name):
        next(character for character in self.characters if character.id == character_id).custom_name = custom_name.strip()

    def get_value(self, character_id: str, field_id: str):
        if field_id in self.shared:
            return self.shared[field_id]
        return self.values[character_id].get(field_id)
