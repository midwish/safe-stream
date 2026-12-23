"""Break the pipeline on purpose, then check every number against the original file.

While real events are streaming in, this kills workers mid-batch, restarts the web server,
sends events twice, breaks some, and loses replies. At the end it counts the original file
with a plain loop and compares. If one event is lost or counted twice, the test fails.
"""
import argparse
import csv
import gzip
import json
import os
import random
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

PROJECT = Path(__file__).parent
KILL_EVERY_SECONDS = 1.0


def find_free_port():
    with socket.socket() as finder:
        finder.bind(("127.0.0.1", 0))
        return finder.getsockname()[1]


def start(script, folder, port):
    settings = dict(os.environ)
    settings["SAFE_STREAM_FOLDER"] = str(folder)
    settings["PORT"] = str(port)
    return subprocess.Popen([sys.executable, str(PROJECT / script)], env=settings,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def wait_for_port(port):
    for attempt in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return
        except OSError:
            time.sleep(0.1)
    raise SystemExit("The web server did not start")


def count_original(path):
    """Work out the right answer straight from the file, sharing no code with the pipeline."""
    answer = {}
    with gzip.open(path, "rt") as file:
        for row in csv.DictReader(file):
            watched = int(row["watched_ms"])
            length = int(row["video_ms"])
            long_view = 0
            if watched >= 18000 or (length < 18000 and watched >= length and watched > 0):
                long_view = 1
            place = (int(row["started_at"]) // 3600000, int(row["screen"]))
            if place not in answer:
                answer[place] = [0, 0, 0]
            answer[place][0] = answer[place][0] + 1
            answer[place][1] = answer[place][1] + long_view
            answer[place][2] = answer[place][2] + watched
    return answer


def count_stored(connection, sql):
    answer = {}
    for row in connection.execute(sql):
        answer[(row[0], row[1])] = [row[2], row[3], row[4]]
    return answer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default=PROJECT / "data" / "events.csv.gz")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--no-kills", action="store_true", help="measure speed instead")
    parser.add_argument("--save", help="write the result to this file")
    options = parser.parse_args()

    folder = Path(tempfile.mkdtemp(prefix="safe-stream-"))
    rules = json.loads((PROJECT / "rules.json").read_text())
    rules["lease_seconds"] = 2
    (folder / "rules.json").write_text(json.dumps(rules))
    os.environ["SAFE_STREAM_FOLDER"] = str(folder)

    import sender
    from app import read_status
    from collector import send_again
    from common import connect

    port = find_free_port()
    server = start("app.py", folder, port)
    wait_for_port(port)
    workers = []
    for number in range(options.workers):
        workers.append(start("worker.py", folder, port))

    sent = {}
    def send():
        address = "http://127.0.0.1:" + str(port) + "/api/events"
        sent.update(sender.send_all(options.file, address, trouble=not options.no_kills))

    started = time.time()
    sending = threading.Thread(target=send)
    sending.start()

    dice = random.Random(3)
    kills = 0
    server_kills = 0
    connection = connect()
    last_kill = time.time()
    while True:
        time.sleep(0.05)
        waiting = connection.execute("SELECT COUNT(*) FROM queue").fetchone()[0]
        if not sending.is_alive() and waiting == 0:
            break
        if options.no_kills or time.time() - last_kill < KILL_EVERY_SECONDS:
            continue
        last_kill = time.time()
        # kill -9: the program gets no chance to clean up.
        victim = dice.randrange(options.workers)
        workers[victim].send_signal(signal.SIGKILL)
        workers[victim].wait()
        workers[victim] = start("worker.py", folder, port)
        kills = kills + 1
        if kills % 5 == 0 and sending.is_alive():
            server.send_signal(signal.SIGKILL)
            server.wait()
            server = start("app.py", folder, port)
            server_kills = server_kills + 1
    seconds = time.time() - started

    # Screen 11 is missing from the rules on purpose. Fix the rule and send those events again.
    rules["known_screens"].append(11)
    (folder / "rules.json").write_text(json.dumps(rules))
    late_fix = send_again(connection, "Unknown screen: 11", time.time())
    while connection.execute("SELECT COUNT(*) FROM queue").fetchone()[0] > 0:
        time.sleep(0.05)

    for program in workers + [server]:
        program.kill()
        program.wait()

    right = count_original(options.file)
    from_totals = count_stored(connection, "SELECT hour, screen, views, long_views, watched_ms FROM hour_totals")
    from_views = count_stored(connection,
        "SELECT started_at / 3600000, screen, COUNT(*), SUM(long_view), SUM(watched_ms) "
        "FROM views GROUP BY 1, 2")
    status = read_status(connection, time.time())
    connection.close()
    shutil.rmtree(folder)

    real_events = 0
    for place in right:
        real_events = real_events + right[place][0]

    result = {
        "real_events": real_events,
        "events_received": status["counts"]["received"],
        "workers_killed": kills,
        "server_kills": server_kills,
        "replies_lost": sent["lost_replies"],
        "duplicates_ignored": status["counts"]["duplicates"],
        "broken_set_aside": status["counts"]["set_aside"],
        "fixed_and_sent_again": late_fix,
        "seconds": round(seconds, 1),
        "events_per_second": round(status["counts"]["received"] / seconds),
        "stored_views_match_file": from_views == right,
        "hourly_totals_match_file": from_totals == right,
        "events_unaccounted_for": status["missing"],
    }
    for name in result:
        print(name.replace("_", " ") + ":", result[name])
    if options.save:
        Path(options.save).write_text(json.dumps(result, indent=2) + "\n")

    if not result["stored_views_match_file"] or not result["hourly_totals_match_file"] or status["missing"] != 0:
        raise SystemExit("FAILED: something was lost or counted twice")
    print("PASSED: nothing lost, nothing counted twice")


if __name__ == "__main__":
    main()
