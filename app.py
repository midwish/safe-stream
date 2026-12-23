"""The web server: takes in events, and answers the dashboard's questions."""
import csv
import json
import os
import time

from flask import Flask, jsonify, request, send_from_directory

import collector
import privacy
from common import PROJECT, connect, create_tables, load_rules
from report import build_report

MOST_EVENTS = 500
WEB_FOLDER = PROJECT / "web" / "dist"

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024


def load_members(connection, key):
    """Add the people in data/members.csv, unless they are known or asked to be deleted."""
    connection.execute("BEGIN IMMEDIATE")
    with open(PROJECT / "data" / "members.csv") as file:
        for row in csv.DictReader(file):
            member = privacy.make_code(row["member_id"], key)
            if not collector.is_forgotten(connection, member):
                connection.execute(
                    "INSERT OR IGNORE INTO members (member, activity) VALUES (?, ?)",
                    (member, row["activity"]),
                )
    connection.execute("COMMIT")


def prepare():
    connection = connect()
    create_tables(connection)
    app.config["KEY"] = privacy.load_key()
    load_members(connection, app.config["KEY"])
    connection.close()


@app.before_request
def only_json():
    # Other websites can make a browser send plain forms here, but not JSON.
    if request.method == "POST" and not request.is_json:
        return jsonify(error="Send JSON"), 415


@app.post("/api/events")
def post_events():
    events = request.get_json(silent=True)
    if not isinstance(events, list):
        return jsonify(error="Send a list of events"), 400
    if len(events) > MOST_EVENTS:
        return jsonify(error="Send at most " + str(MOST_EVENTS) + " events at once"), 413
    connection = connect()
    try:
        queued = collector.receive(connection, events, app.config["KEY"], time.time())
    finally:
        connection.close()
    return jsonify(queued=queued), 202


def read_status(connection, now):
    """All the numbers for the status page, read at one single moment."""
    connection.execute("BEGIN")
    counts = {"received": 0, "stored": 0, "duplicates": 0, "paused": 0,
              "after_deletion": 0, "deleted": 0, "fields_dropped": 0}
    for row in connection.execute("SELECT name, amount FROM counts"):
        counts[row["name"]] = row["amount"]
    counts["waiting"] = connection.execute("SELECT COUNT(*) FROM queue").fetchone()[0]
    counts["set_aside"] = connection.execute("SELECT COUNT(*) FROM set_aside").fetchone()[0]

    explained = 0
    for name in ["stored", "duplicates", "paused", "after_deletion", "deleted", "waiting", "set_aside"]:
        explained = explained + counts[name]

    workers = connection.execute(
        "SELECT COUNT(*) FROM workers WHERE last_seen > ?", (now - 6,)).fetchone()[0]

    by_second = {}
    for row in connection.execute("SELECT * FROM speed WHERE second >= ?", (int(now) - 60,)):
        by_second[row["second"]] = row
    speed = []
    for second in range(int(now) - 60, int(now)):
        received = 0
        handled = 0
        if second in by_second:
            received = by_second[second]["received"]
            handled = by_second[second]["handled"]
        speed.append({"second": second, "received": received, "handled": handled})
    connection.execute("COMMIT")
    return {"counts": counts, "missing": counts["received"] - explained,
            "workers": workers, "speed": speed}


@app.get("/api/status")
def get_status():
    connection = connect()
    try:
        return jsonify(read_status(connection, time.time()))
    finally:
        connection.close()


@app.get("/api/set-aside")
def get_set_aside():
    connection = connect()
    try:
        groups = []
        rows = connection.execute(
            "SELECT reason, COUNT(*) AS amount, MAX(id) AS newest "
            "FROM set_aside GROUP BY reason ORDER BY amount DESC"
        ).fetchall()
        for row in rows:
            example = connection.execute(
                "SELECT body FROM set_aside WHERE id = ?", (row["newest"],)).fetchone()
            groups.append({"reason": row["reason"], "amount": row["amount"],
                           "example": json.loads(example["body"])})
        return jsonify(groups)
    finally:
        connection.close()


@app.post("/api/set-aside/send-again")
def post_send_again():
    reason = request.get_json().get("reason")
    connection = connect()
    try:
        return jsonify(moved=collector.send_again(connection, reason, time.time()))
    finally:
        connection.close()


@app.get("/api/report")
def get_report():
    smallest_group = load_rules()["smallest_group"]
    connection = connect()
    try:
        return jsonify(smallest_group=smallest_group, rows=build_report(connection, smallest_group))
    finally:
        connection.close()


@app.get("/api/members/<member_id>")
def get_member(member_id):
    member = privacy.make_code(member_id, app.config["KEY"])
    connection = connect()
    try:
        if collector.is_forgotten(connection, member):
            return jsonify(state="deleted")
        person = connection.execute("SELECT * FROM members WHERE member = ?", (member,)).fetchone()
        if person is None:
            return jsonify(error="No member with that ID"), 404
        total = connection.execute(
            "SELECT COUNT(*) AS views, COALESCE(SUM(watched_ms), 0) AS watched_ms "
            "FROM views WHERE member = ?", (member,)).fetchone()
        latest = []
        for row in connection.execute(
            "SELECT video_id, started_at, watched_ms, video_ms FROM views "
            "WHERE member = ? ORDER BY started_at DESC LIMIT 5", (member,)
        ):
            latest.append(dict(row))
        state = "sharing"
        if person["sharing"] == 0:
            state = "paused"
        return jsonify(state=state, code=member, views=total["views"],
                       watched_ms=total["watched_ms"], latest=latest)
    finally:
        connection.close()


@app.post("/api/members/<member_id>/sharing")
def post_sharing(member_id):
    is_sharing = request.get_json().get("sharing")
    if not isinstance(is_sharing, bool):
        return jsonify(error="sharing must be true or false"), 400
    connection = connect()
    try:
        found = privacy.set_sharing(
            connection, privacy.make_code(member_id, app.config["KEY"]), is_sharing)
    finally:
        connection.close()
    if not found:
        return jsonify(error="No member with that ID"), 404
    return jsonify(sharing=is_sharing)


@app.post("/api/members/<member_id>/delete")
def post_delete(member_id):
    connection = connect()
    try:
        removed = privacy.forget(connection, privacy.make_code(member_id, app.config["KEY"]))
    finally:
        connection.close()
    return jsonify(removed=removed)


@app.get("/")
@app.get("/<path:name>")
def get_page(name="index.html"):
    if name.startswith("api/"):
        return jsonify(error="Not found"), 404
    return send_from_directory(WEB_FOLDER, name)


if __name__ == "__main__":
    prepare()
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5054)), threaded=True)
