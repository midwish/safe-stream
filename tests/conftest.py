import json
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT))

import common
import privacy

KEY = b"a-test-key"


@pytest.fixture
def connection(tmp_path, monkeypatch):
    """A fresh, empty database for every test."""
    rules = json.loads((PROJECT / "rules.json").read_text())
    (tmp_path / "rules.json").write_text(json.dumps(rules))
    monkeypatch.setattr(common, "DATABASE", tmp_path / "test.db")
    monkeypatch.setattr(common, "RULES_FILE", tmp_path / "rules.json")
    monkeypatch.setattr(privacy, "KEY_FILE", tmp_path / "secret.key")
    connection = common.connect()
    common.create_tables(connection)
    yield connection
    connection.close()


def make_event(number, member_id="m1", **changes):
    event = {
        "event_id": "e" + str(number),
        "member_id": member_id,
        "video_id": 100 + number,
        "started_at": 1_650_000_000_000 + number * 1000,
        "screen": 1,
        "watched_ms": 20_000,
        "video_ms": 30_000,
    }
    event.update(changes)
    return event


def count(connection, table):
    return connection.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]


def add_member(connection, member_id, activity="Most active"):
    code = privacy.make_code(member_id, KEY)
    connection.execute("INSERT INTO members (member, activity) VALUES (?, ?)", (code, activity))
    return code
