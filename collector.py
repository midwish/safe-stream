"""The front door. Events come in, get cleaned, and go into the queue."""
import json

from common import add_to_count, add_to_speed
from privacy import clean_event


def receive(connection, raw_events, key, now):
    """Put a list of events in the queue. When this returns, they are safely on disk."""
    cleaned = []
    fields_dropped = 0
    for raw in raw_events:
        event, dropped = clean_event(raw, key)
        cleaned.append(event)
        fields_dropped = fields_dropped + dropped

    queued = 0
    paused = 0
    after_deletion = 0
    connection.execute("BEGIN IMMEDIATE")
    try:
        for event in cleaned:
            member = event["member"]
            if is_forgotten(connection, member):
                after_deletion = after_deletion + 1
                continue
            if has_paused(connection, member):
                paused = paused + 1
                continue
            connection.execute(
                "INSERT INTO queue (member, body, ready_at) VALUES (?, ?, ?)",
                (member, json.dumps(event), now),
            )
            queued = queued + 1

        add_to_count(connection, "received", len(cleaned))
        add_to_count(connection, "paused", paused)
        add_to_count(connection, "after_deletion", after_deletion)
        add_to_count(connection, "fields_dropped", fields_dropped)
        add_to_speed(connection, now, len(cleaned), paused + after_deletion)
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise
    return queued


def is_forgotten(connection, member):
    row = connection.execute("SELECT 1 FROM forgotten WHERE member = ?", (member,)).fetchone()
    return row is not None


def has_paused(connection, member):
    row = connection.execute("SELECT sharing FROM members WHERE member = ?", (member,)).fetchone()
    return row is not None and row["sharing"] == 0


def send_again(connection, reason, now):
    """Move set-aside events back to the queue, after the cause has been fixed."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        cursor = connection.execute(
            "INSERT INTO queue (member, body, ready_at) "
            "SELECT member, body, ? FROM set_aside WHERE reason = ?",
            (now, reason),
        )
        moved = cursor.rowcount
        connection.execute("DELETE FROM set_aside WHERE reason = ?", (reason,))
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise
    return moved
