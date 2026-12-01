from aion_checklist.demo.fixtures import example_characters, example_values
from aion_checklist.domain.activities import ACTIVITIES, FieldKind
from aion_checklist.domain.models import Character, CLASSES
from aion_checklist.domain.validation import ValidationError


class DemoSession:
    """In-memory preview. Shared checks and milestone dependencies start in MVP 2.

    UUID-keyed state deliberately permits repeated names and repeated classes.
    No progress from this object is written to the settings database.
    """

    is_demo = True

    def __init__(self):
        self.characters = example_characters()
        self.values = {}
        for index, character in enumerate(self.characters):
            self.values[character.id] = self.defaults() | example_values(index)

    @staticmethod
    def defaults():
        values = {}
        for activity in ACTIVITIES:
            if activity.kind == FieldKind.GROUP:
                continue
            if activity.kind == FieldKind.CHECK:
                values[activity.id] = False
            elif activity.initial_required:
                values[activity.id] = None
            else:
                values[activity.id] = 10800 if activity.kind == FieldKind.DURATION_CHECK else 0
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
        self.values[character_id][field_id] = value
        return {field_id: value}

    def rename(self, character_id, custom_name):
        next(character for character in self.characters if character.id == character_id).custom_name = custom_name.strip()

    def get_value(self, character_id: str, field_id: str):
        return self.values[character_id].get(field_id)
