from aion_checklist.domain.models import Character


def example_characters() -> list[Character]:
    return [
        Character("Spiritmaster", "Glox"),
        Character("Ranger", "Luna"),
        Character("Cleric"),
        Character("Ranger", "Luna"),
    ]


def example_values(index: int) -> dict:
    samples = (
        {"energy": 615, "nightmare": 8, "reshanta": 7200, "siege": 1, "ascencion": 3, "ascencion.done": True, "transcendence_3": True},
        {"energy": 840, "nightmare": 14, "reshanta": 5400, "siege": 2, "breeze_char": True},
        {"energy": None, "nightmare": None, "reshanta": 10800, "siege": 0},
        {"energy": 285, "nightmare": 4, "reshanta": 3600, "siege": 0, "crafted_char": True},
    )
    return dict(samples[index % len(samples)])
