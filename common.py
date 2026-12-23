"""Things every part of the project uses: file locations, rules and the database."""
import json
import os
import sqlite3
from pathlib import Path

PROJECT = Path(__file__).parent

# The crash test points this at a temporary folder so it never touches your data.
FOLDER = Path(os.environ.get("SAFE_STREAM_FOLDER", PROJECT))

DATABASE = FOLDER / "safe_stream.db"
KEY_FILE = FOLDER / "secret.key"
RULES_FILE = FOLDER / "rules.json"


def load_rules():
    return json.loads(RULES_FILE.read_text())


def connect():
    connection = sqlite3.connect(DATABASE, timeout=30, isolation_level=None)
    connection.row_factory = sqlite3.Row
    # WAL lets the dashboard read while the workers write.
    connection.execute("PRAGMA journal_mode = WAL")
    # An event we said we accepted must be on disk, even if the power goes out.
    connection.execute("PRAGMA synchronous = FULL")
    # Overwrite deleted rows with zeros. Without this they stay readable in the file.
    connection.execute("PRAGMA secure_delete = ON")
    return connection


def create_tables(connection):
    connection.executescript((PROJECT / "schema.sql").read_text())


def add_to_count(connection, name, amount):
    if amount == 0:
        return
    connection.execute(
        "INSERT INTO counts (name, amount) VALUES (?, ?) "
        "ON CONFLICT (name) DO UPDATE SET amount = amount + excluded.amount",
        (name, amount),
    )


def add_to_speed(connection, now, received, handled):
    """Keep one row per second so the dashboard can draw the last minute."""
    connection.execute(
        "INSERT INTO speed (second, received, handled) VALUES (?, ?, ?) "
        "ON CONFLICT (second) DO UPDATE SET "
        "received = received + excluded.received, handled = handled + excluded.handled",
        (int(now), received, handled),
    )
