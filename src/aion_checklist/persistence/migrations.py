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
    (5, (
        # Ascension's existing ID becomes the counter; retain its original edit
        # anchor for both fields so offline resets still respect the right cycle.
        """CREATE TEMP TABLE ascencion_legacy AS
            SELECT character_id, value, updated_at
            FROM character_values WHERE field_id = 'ascencion'
            AND NOT EXISTS (SELECT 1 FROM character_values AS done
                WHERE done.character_id = character_values.character_id AND done.field_id = 'ascencion.done')""",
        """INSERT INTO character_values (character_id, field_id, value, updated_at)
            SELECT character_id, 'ascencion.done', value, updated_at FROM ascencion_legacy""",
        """UPDATE character_values SET value = CASE WHEN value = 1 THEN 3 ELSE 0 END
            WHERE field_id = 'ascencion' AND character_id IN (SELECT character_id FROM ascencion_legacy)""",
        "DROP TABLE ascencion_legacy",
        """INSERT INTO character_values (character_id, field_id, value, updated_at)
            SELECT id, 'ascencion', 0, created_at FROM characters
            WHERE NOT EXISTS (SELECT 1 FROM character_values WHERE character_id = characters.id AND field_id = 'ascencion')""",
        """INSERT INTO character_values (character_id, field_id, value, updated_at)
            SELECT id, 'ascencion.done', 0, created_at FROM characters
            WHERE NOT EXISTS (SELECT 1 FROM character_values WHERE character_id = characters.id AND field_id = 'ascencion.done')""",
        """INSERT INTO character_values (character_id, field_id, value, updated_at)
            SELECT id, 'stacked_energy', 0, created_at FROM characters
            WHERE NOT EXISTS (SELECT 1 FROM character_values WHERE character_id = characters.id AND field_id = 'stacked_energy')""",
        """INSERT INTO character_values (character_id, field_id, value, updated_at)
            SELECT id, 'ludra', 0, created_at FROM characters
            WHERE NOT EXISTS (SELECT 1 FROM character_values WHERE character_id = characters.id AND field_id = 'ludra')""",
        # The old shared table accepted booleans only. Keep those constraints
        # for existing/unknown fields and add bounds for the two new balances.
        """CREATE TABLE shared_values_next (
            field_id TEXT PRIMARY KEY,
            value INTEGER NOT NULL CHECK(typeof(value) = 'integer' AND (
                (field_id = 'daily_dungeon_tickets' AND value BETWEEN 0 AND 14) OR
                (field_id = 'daily_dungeon_bonus' AND value BETWEEN 0 AND 30) OR
                (field_id NOT IN ('daily_dungeon_tickets', 'daily_dungeon_bonus') AND value IN (0, 1)))),
            updated_at TEXT NOT NULL
        )""",
        "INSERT INTO shared_values_next SELECT * FROM shared_values",
        "DROP TABLE shared_values",
        "ALTER TABLE shared_values_next RENAME TO shared_values",
        """INSERT OR IGNORE INTO shared_values (field_id, value, updated_at) VALUES
            ('daily_dungeon_tickets', 14, COALESCE((SELECT processed_through FROM reset_state WHERE rule_id = 'weekly'), strftime('%Y-%m-%dT%H:%M:%f000+00:00', 'now'))),
            ('daily_dungeon_bonus', 0, COALESCE((SELECT processed_through FROM reset_state WHERE rule_id = 'weekly'), strftime('%Y-%m-%dT%H:%M:%f000+00:00', 'now'))),
            ('daily_dungeon_completed', 0, COALESCE((SELECT processed_through FROM reset_state WHERE rule_id = 'weekly'), strftime('%Y-%m-%dT%H:%M:%f000+00:00', 'now')))""",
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
