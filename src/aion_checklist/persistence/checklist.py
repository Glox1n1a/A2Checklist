"""Transactional SQLite repository. Scheduling is planned outside the database."""
from aion_checklist.domain.models import Character


def character_from_record(character_id, class_name, custom_name):
    """Legacy record/import boundary; normal application inputs are canonical."""
    canonical_class = "Sorcerer" if class_name == "Mage" else class_name
    return Character(class_name=canonical_class, custom_name=custom_name, id=character_id)


class ChecklistRepository:
    def __init__(self, store):
        self.connection = store.connection

    def load(self):
        characters = [character_from_record(*row) for row in self.connection.execute(
            "SELECT id, class_name, custom_name FROM characters ORDER BY sort_index, rowid"
        )]
        values = list(self.connection.execute("SELECT character_id, field_id, value FROM character_values"))
        shared = list(self.connection.execute("SELECT field_id, value FROM shared_values"))
        balances = list(self.connection.execute(
            "SELECT character_id, field_id, manual_updated_at, recovery_paused, processed_through FROM balance_state"
        ))
        return characters, values, shared, balances

    def load_temporal(self):
        updated = {(cid, key): at for cid, key, at in self.connection.execute(
            "SELECT character_id, field_id, updated_at FROM character_values"
        )}
        updated.update({(None, key): at for key, at in self.connection.execute("SELECT field_id, updated_at FROM shared_values")})
        resets = dict(self.connection.execute("SELECT rule_id, processed_through FROM reset_state"))
        return updated, resets

    def add(self, character, defaults, timestamp):
        with self.connection:
            index = self.connection.execute("SELECT COALESCE(MAX(sort_index), -1) + 1 FROM characters").fetchone()[0]
            self.connection.execute(
                "INSERT INTO characters (id, class_name, custom_name, sort_index, created_at) VALUES (?, ?, ?, ?, ?)",
                (character.id, character.class_name, character.custom_name, index, timestamp),
            )
            self.connection.executemany(
                "INSERT INTO character_values (character_id, field_id, value, updated_at) VALUES (?, ?, ?, ?)",
                [(character.id, key, value, timestamp) for key, value in defaults.items()],
            )

    def rename(self, character_id, name):
        with self.connection:
            result = self.connection.execute("UPDATE characters SET custom_name = ? WHERE id = ?", (name, character_id))
            if result.rowcount != 1:
                raise LookupError(character_id)

    def remove(self, character_id):
        with self.connection:
            result = self.connection.execute("DELETE FROM characters WHERE id = ?", (character_id,))
            if result.rowcount != 1:
                raise LookupError(character_id)

    def save_fields(self, character_id, changes, timestamp, *, shared=False, balance=None):
        # Milestone dependencies and balance metadata commit in the same transaction.
        with self.connection:
            if shared:
                self.connection.executemany(
                    "INSERT INTO shared_values (field_id, value, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(field_id) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                    [(key, value, timestamp) for key, value in changes.items()],
                )
            else:
                self.connection.executemany(
                    "INSERT INTO character_values (character_id, field_id, value, updated_at) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(character_id, field_id) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                    [(character_id, key, value, timestamp) for key, value in changes.items()],
                )
            if balance is not None:
                field_id, paused = balance
                self.connection.execute(
                    "INSERT INTO balance_state (character_id, field_id, manual_updated_at, recovery_paused, processed_through) VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(character_id, field_id) DO UPDATE SET manual_updated_at=excluded.manual_updated_at, "
                    "recovery_paused=excluded.recovery_paused, processed_through=excluded.processed_through",
                    (character_id, field_id, timestamp, paused, timestamp),
                )

    def save_temporal(self, plan):
        with self.connection:
            for cid, changes in plan.individual.items():
                self.connection.executemany(
                    "INSERT INTO character_values (character_id, field_id, value, updated_at) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(character_id, field_id) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                    [(cid, key, update.value, update.at) for key, update in changes.items()],
                )
            self.connection.executemany(
                "INSERT INTO shared_values (field_id, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(field_id) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                [(key, update.value, update.at) for key, update in plan.shared.items()],
            )
            self.connection.executemany(
                "INSERT INTO balance_state (character_id, field_id, manual_updated_at, recovery_paused, processed_through) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(character_id, field_id) DO UPDATE SET recovery_paused=excluded.recovery_paused, processed_through=excluded.processed_through",
                [(cid, key, state["manual_updated_at"], state["recovery_paused"], state["processed_through"]) for (cid, key), state in plan.balances.items()],
            )
            self.connection.executemany(
                "INSERT INTO reset_state (rule_id, processed_through) VALUES (?, ?) "
                "ON CONFLICT(rule_id) DO UPDATE SET processed_through=excluded.processed_through",
                list(plan.resets.items()),
            )
