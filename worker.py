"""Takes events from the queue in batches, checks them, and stores them.

You can run several workers at once, and any of them can die at any moment.
"""
import json
import os
import sys
import time
import uuid

from common import add_to_count, add_to_speed, connect, create_tables, load_rules

LONG_VIEW_MS = 18_000
ONE_DAY_MS = 24 * 60 * 60 * 1000
ONE_HOUR_MS = 60 * 60 * 1000


class LostBatch(Exception):
    """This worker took too long, so its events were given to someone else."""


def take_batch(connection, rules, now):
    """Borrow the next events. If we die, they become free again after the lease ends."""
    ticket = uuid.uuid4().hex
    batch = []
    connection.execute("BEGIN IMMEDIATE")
    try:
        rows = connection.execute(
            "SELECT id, member, body, tries FROM queue WHERE ready_at <= ? ORDER BY id LIMIT ?",
            (now, rules["batch_size"]),
        ).fetchall()

        for row in rows:
            if row["tries"] >= rules["max_tries"]:
                reason = "Failed " + str(rules["max_tries"]) + " times"
                put_aside(connection, row["member"], reason, row["body"])
                connection.execute("DELETE FROM queue WHERE id = ?", (row["id"],))
                add_to_speed(connection, now, 0, 1)
                continue
            # An event that failed twice goes alone, so it cannot take 499 good ones with it.
            if row["tries"] >= 2 and len(batch) > 0:
                break
            batch.append(row)
            if row["tries"] >= 2:
                break

        for row in batch:
            connection.execute(
                "UPDATE queue SET ready_at = ?, tries = tries + 1, taken_by = ? WHERE id = ?",
                (now + rules["lease_seconds"], ticket, row["id"]),
            )
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise
    return ticket, batch


def find_problem(event, rules, now):
    """Return the reason an event cannot be stored, or None if it is fine."""
    for field in ["event_id", "member", "video_id", "started_at", "screen", "watched_ms", "video_ms"]:
        if event[field] is None:
            return "Missing or wrong type: " + field
    if event["started_at"] > now * 1000 + ONE_DAY_MS:
        return "Time is in the future"
    if event["watched_ms"] < 0 or event["video_ms"] < 0:
        return "Negative time"
    if event["watched_ms"] > rules["longest_watch_minutes"] * 60 * 1000:
        return "Watched for too long"
    if event["screen"] not in rules["known_screens"]:
        return "Unknown screen: " + str(event["screen"])
    return None


def is_long_view(event):
    """Watched for 18 seconds, or to the end if the video is shorter than that."""
    enough = min(LONG_VIEW_MS, event["video_ms"])
    return event["watched_ms"] > 0 and event["watched_ms"] >= enough


def store_batch(connection, ticket, batch, rules, now):
    """Store a batch. Either all of it counts, or none of it does."""
    stored = 0
    duplicates = 0
    totals = {}

    connection.execute("BEGIN IMMEDIATE")
    try:
        for row in batch:
            event = json.loads(row["body"])
            problem = find_problem(event, rules, now)
            if problem is not None:
                put_aside(connection, row["member"], problem, row["body"])
                continue

            long_view = int(is_long_view(event))
            cursor = connection.execute(
                "INSERT OR IGNORE INTO views VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (event["event_id"], event["member"], event["video_id"], event["started_at"],
                 event["screen"], event["watched_ms"], event["video_ms"], long_view),
            )
            if cursor.rowcount == 0:
                duplicates = duplicates + 1
                continue

            stored = stored + 1
            hour = event["started_at"] // ONE_HOUR_MS
            place = (hour, event["screen"])
            if place not in totals:
                totals[place] = [0, 0, 0]
            totals[place][0] = totals[place][0] + 1
            totals[place][1] = totals[place][1] + long_view
            totals[place][2] = totals[place][2] + event["watched_ms"]

        for place in totals:
            connection.execute(
                "INSERT INTO hour_totals VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT (hour, screen) DO UPDATE SET views = views + excluded.views, "
                "long_views = long_views + excluded.long_views, "
                "watched_ms = watched_ms + excluded.watched_ms",
                (place[0], place[1], totals[place][0], totals[place][1], totals[place][2]),
            )
        add_to_count(connection, "stored", stored)
        add_to_count(connection, "duplicates", duplicates)
        add_to_speed(connection, now, 0, len(batch))

        # Remove the events from the queue, but only if they are all still ours.
        removed = 0
        for row in batch:
            cursor = connection.execute(
                "DELETE FROM queue WHERE id = ? AND taken_by = ?", (row["id"], ticket)
            )
            removed = removed + cursor.rowcount
        if removed != len(batch):
            raise LostBatch()
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise


def put_aside(connection, member, reason, body):
    connection.execute(
        "INSERT INTO set_aside (member, reason, body) VALUES (?, ?, ?)", (member, reason, body)
    )


def give_back(connection, ticket, batch, now):
    """Return a failed batch to the queue. Each failure waits twice as long: 2, 4, 8 seconds."""
    connection.execute("BEGIN IMMEDIATE")
    for row in batch:
        wait = 2 ** (row["tries"] + 1)
        connection.execute(
            "UPDATE queue SET ready_at = ?, taken_by = NULL WHERE id = ? AND taken_by = ?",
            (now + wait, row["id"], ticket),
        )
    connection.execute("COMMIT")


def handle_one_batch(connection, now=None):
    """Take one batch and store it. Returns how many events it held."""
    if now is None:
        now = time.time()
    rules = load_rules()
    ticket, batch = take_batch(connection, rules, now)
    if len(batch) == 0:
        return 0
    try:
        store_batch(connection, ticket, batch, rules, now)
    except Exception as error:
        give_back(connection, ticket, batch, now)
        print("Batch failed and will be tried again:", type(error).__name__, file=sys.stderr)
    return len(batch)


def main():
    name = "worker-" + str(os.getpid())
    connection = connect()
    create_tables(connection)
    last_hello = 0
    while True:
        if time.time() - last_hello > 2:
            last_hello = time.time()
            connection.execute("INSERT OR REPLACE INTO workers VALUES (?, ?)", (name, last_hello))
        if handle_one_batch(connection) == 0:
            time.sleep(0.2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
