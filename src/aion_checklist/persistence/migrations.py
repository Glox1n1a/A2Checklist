"""Transactional schema upgrades. Existing profiles keep their data and language."""
import sqlite3

MIGRATIONS = (
    (1, (
        "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    )),
    (2, (
        """CREATE TABLE characters (
            id TEXT PRIMARY KEY,
            class_name TEXT NOT NULL CHECK(class_name IN (
                'Ranger','Chanter','Cleric','Gladiator','Templar',
                'Spiritmaster','Mage','Assassin','Brawler')),
            custom_name TEXT NOT NULL DEFAULT '',
            sort_index INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )""",
        """CREATE TABLE character_values (
            character_id TEXT NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
            field_id TEXT NOT NULL,
            value INTEGER CHECK(value IS NULL OR typeof(value) = 'integer'),
            updated_at TEXT NOT NULL,
            PRIMARY KEY (character_id, field_id)
        )""",
        """CREATE TABLE shared_values (
            field_id TEXT PRIMARY KEY,
            value INTEGER NOT NULL CHECK(value IN (0, 1)),
            updated_at TEXT NOT NULL
        )""",
        """CREATE TABLE balance_state (
            character_id TEXT NOT NULL REFERENCES characters(id) ON DELETE CASCADE,
            field_id TEXT NOT NULL,
            manual_updated_at TEXT NOT NULL,
            recovery_paused INTEGER NOT NULL CHECK(recovery_paused IN (0, 1)),
            PRIMARY KEY (character_id, field_id)
        )""",
    )),
    (3, (
        "ALTER TABLE balance_state ADD COLUMN processed_through TEXT",
        "UPDATE balance_state SET processed_through = manual_updated_at",
        """CREATE TABLE reset_state (
            rule_id TEXT PRIMARY KEY,
            processed_through TEXT NOT NULL
        )""",
    )),
    (4, (
        # Rebuild the parent table to replace its legacy class CHECK constraint.
        # Copy rowid too: it breaks ties in the existing character ordering.
        """CREATE TABLE characters_next (
            id TEXT PRIMARY KEY,
            class_name TEXT NOT NULL CHECK(class_name IN (
                'Ranger','Chanter','Cleric','Gladiator','Templar',
                'Spiritmaster','Sorcerer','Assassin','Brawler')),
            custom_name TEXT NOT NULL DEFAULT '',
            sort_index INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )""",
        """INSERT INTO characters_next (rowid, id, class_name, custom_name, sort_index, created_at)
            SELECT rowid, id,
                CASE WHEN class_name = 'Mage' THEN 'Sorcerer' ELSE class_name END,
                custom_name, sort_index, created_at FROM characters""",
        "DROP TABLE characters",
        "ALTER TABLE characters_next RENAME TO characters",
    )),
)


def migrate(connection):
    current = connection.execute("PRAGMA user_version").fetchone()[0]
    if current > MIGRATIONS[-1][0]:
        raise RuntimeError("Settings database was created by a newer version.")
    # SQLite requires foreign_keys to be changed before BEGIN. Otherwise dropping
    # the old parent table would cascade into progress and balance metadata.
    foreign_keys = connection.execute("PRAGMA foreign_keys").fetchone()[0]
    rebuilding = current < 4 <= MIGRATIONS[-1][0]
    if rebuilding:
        connection.execute("PRAGMA foreign_keys=OFF")
    try:
        connection.execute("BEGIN IMMEDIATE")
        for version, statements in MIGRATIONS:
            if current < version:
                for statement in statements:
                    connection.execute(statement)
                connection.execute(f"PRAGMA user_version = {version}")
        if rebuilding and connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise sqlite3.IntegrityError("Foreign key check failed during class migration.")
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        if rebuilding:
            connection.execute(f"PRAGMA foreign_keys={foreign_keys}")
