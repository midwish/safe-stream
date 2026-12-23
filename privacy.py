"""Everything that protects the people in the data.

1. A person's real ID is swapped for a code before anything is written to disk.
2. Fields we did not ask for are thrown away.
3. A person can pause sharing, or delete everything about them.
"""
import hashlib
import hmac
import os
import re
import secrets

from common import KEY_FILE, add_to_count

NUMBER_FIELDS = ["video_id", "started_at", "screen", "watched_ms", "video_ms"]
KNOWN_FIELDS = ["event_id", "member_id"] + NUMBER_FIELDS
EVENT_ID = re.compile(r"[A-Za-z0-9_-]{1,40}")
LARGEST_NUMBER = 2**53


def load_key():
    """Read the secret key, or make one the first time."""
    if not KEY_FILE.exists():
        # Mode 600: only your own user account can read this file.
        file_number = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(file_number, "w") as file:
            file.write(secrets.token_hex(32))
    return KEY_FILE.read_text().strip().encode()


def make_code(member_id, key):
    """Turn a real ID into a code that cannot be turned back without the key.

    A plain hash is not enough. IDs like "m1042" are easy to guess, so anyone could
    hash every possible ID and match them up. The secret key prevents that.
    """
    return hmac.new(key, member_id.encode(), hashlib.sha256).hexdigest()[:20]


def clean_event(raw, key):
    """Keep only the fields we need, in the type we expect. Returns (event, fields dropped)."""
    event = {"event_id": None, "member": None}
    for field in NUMBER_FIELDS:
        event[field] = None
    if not isinstance(raw, dict):
        return event, 0

    dropped = 0
    for field in raw:
        if field not in KNOWN_FIELDS:
            dropped = dropped + 1

    event_id = raw.get("event_id")
    if isinstance(event_id, str) and EVENT_ID.fullmatch(event_id):
        event["event_id"] = event_id

    member_id = raw.get("member_id")
    if isinstance(member_id, str) and member_id != "":
        event["member"] = make_code(member_id, key)

    # Text in a number field could be anything, even an email address, so it is not kept.
    for field in NUMBER_FIELDS:
        value = raw.get(field)
        if type(value) is int and abs(value) < LARGEST_NUMBER:
            event[field] = value
    return event, dropped


def set_sharing(connection, member, is_sharing):
    """Pause or restart sharing. While paused, new events are turned away at the door."""
    cursor = connection.execute(
        "UPDATE members SET sharing = ? WHERE member = ?", (int(is_sharing), member)
    )
    return cursor.rowcount == 1


def forget(connection, member):
    """Delete everything about one person, everywhere, in one step."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        # Take their views back out of the hourly totals first.
        rows = connection.execute(
            "SELECT started_at / 3600000 AS hour, screen, COUNT(*) AS views, "
            "SUM(long_view) AS long_views, SUM(watched_ms) AS watched_ms "
            "FROM views WHERE member = ? GROUP BY 1, 2",
            (member,),
        ).fetchall()
        for row in rows:
            connection.execute(
                "UPDATE hour_totals SET views = views - ?, long_views = long_views - ?, "
                "watched_ms = watched_ms - ? WHERE hour = ? AND screen = ?",
                (row["views"], row["long_views"], row["watched_ms"], row["hour"], row["screen"]),
            )
        connection.execute("DELETE FROM hour_totals WHERE views = 0")

        stored = connection.execute("DELETE FROM views WHERE member = ?", (member,)).rowcount
        waiting = connection.execute("DELETE FROM queue WHERE member = ?", (member,)).rowcount
        aside = connection.execute("DELETE FROM set_aside WHERE member = ?", (member,)).rowcount
        connection.execute("DELETE FROM members WHERE member = ?", (member,))
        connection.execute("INSERT OR IGNORE INTO forgotten (member) VALUES (?)", (member,))

        add_to_count(connection, "stored", -stored)
        add_to_count(connection, "deleted", stored + waiting + aside)
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise

    # The write-ahead log can still hold old copies of the rows, so empty it too.
    connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
    return stored + waiting + aside
