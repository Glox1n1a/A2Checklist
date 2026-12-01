from dataclasses import dataclass, field
from uuid import uuid4


CLASSES = (
    "Ranger", "Chanter", "Cleric", "Gladiator", "Templar",
    "Spiritmaster", "Sorcerer", "Assassin", "Brawler",
)

CLASS_COLORS = {
    "Ranger": "#a3ce99", "Chanter": "#e5bd7d", "Cleric": "#9fcbe4",
    "Gladiator": "#dc9bab", "Templar": "#bac2e0", "Spiritmaster": "#c09ce3",
    "Sorcerer": "#b7a0f4", "Assassin": "#a5a3dc", "Brawler": "#d7ac85",
}


@dataclass
class Character:
    class_name: str
    custom_name: str = ""
    id: str = field(default_factory=lambda: str(uuid4()))

    @property
    def display_name(self) -> str:
        return self.custom_name or self.class_name
