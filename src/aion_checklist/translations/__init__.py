import json
from pathlib import Path


LANGUAGES = {"pt_BR": "PT-BR", "en": "EN — English"}


class Translator:
    def __init__(self, language: str = "pt_BR"):
        self.set_language(language)

    def set_language(self, language: str):
        if language not in LANGUAGES:
            raise ValueError(f"Unsupported language: {language}")
        self.language = language
        with (Path(__file__).parent / f"{language}.json").open(encoding="utf-8") as file:
            self.strings = json.load(file)

    def __call__(self, key: str, **values) -> str:
        return self.strings[key].format(**values)

    def class_name(self, identifier: str) -> str:
        return self("class_" + identifier.lower())

    def character_name(self, character) -> str:
        return character.custom_name or self.class_name(character.class_name)

    def activity_name(self, activity) -> str:
        return self(activity.label_key)
