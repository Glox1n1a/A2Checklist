from pathlib import Path
from contextlib import closing
import sqlite3

from aion_checklist.persistence.migrations import migrate


def read_language(path: Path):
    """Read the saved locale even when another instance owns the profile lock."""
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)) as connection:
            result = connection.execute("SELECT value FROM settings WHERE key='language'").fetchone()
            return result[0] if result else None
    except (sqlite3.Error, OSError):
        return None


class SettingsStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.connection = sqlite3.connect(path, timeout=5)
        try:
            self.connection.execute("PRAGMA foreign_keys = ON")
            migrate(self.connection)
        except Exception:
            self.connection.close()
            raise

    def get(self, key: str) -> str | None:
        result = self.connection.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return result[0] if result else None

    def set(self, key: str, value: str):
        with self.connection:
            self.connection.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value)
            )

    def close(self):
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
