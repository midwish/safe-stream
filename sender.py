"""Plays the part of the phone app: reads real events and sends them over the network.

It causes the same trouble a real app would: events sent twice, out of order, broken,
or with extra fields, and replies that get lost on the way back.
"""
import argparse
import csv
import gzip
import json
import random
import time
import urllib.error
import urllib.request

from common import PROJECT

SEND_AT_ONCE = 200
MOST_TRIES = 12


def read_events(path):
    """Yield one event at a time, so a file of any size fits in memory."""
    with gzip.open(path, "rt") as file:
        for row in csv.DictReader(file):
            yield {
                "event_id": row["event_id"],
                "member_id": row["member_id"],
                "video_id": int(row["video_id"]),
                "started_at": int(row["started_at"]),
                "screen": int(row["screen"]),
                "watched_ms": int(row["watched_ms"]),
                "video_ms": int(row["video_ms"]),
            }


def make_broken(event, dice, number):
    """Copy an event, then break it. It gets its own ID, so we know it should never be stored."""
    broken = dict(event)
    broken["event_id"] = "broken-" + str(number)
    kind = dice.randrange(4)
    if kind == 0:
        del broken["video_id"]
    elif kind == 1:
        broken["watched_ms"] = -500
    elif kind == 2:
        broken["started_at"] = 4_000_000_000_000
    else:
        broken["video_id"] = "someone@example.com"
    return broken


def add_trouble(events, dice, sent):
    """Yield the events with duplicates, broken copies, extra fields and a mixed-up order."""
    waiting = []
    for event in events:
        sent["real"] = sent["real"] + 1
        if dice.random() < 0.002:
            event["email"] = "someone@example.com"
            sent["extra_fields"] = sent["extra_fields"] + 1
        waiting.append(event)
        if dice.random() < 0.01:
            waiting.append(dict(event))
            sent["twice"] = sent["twice"] + 1
        if dice.random() < 0.003:
            sent["broken"] = sent["broken"] + 1
            waiting.append(make_broken(event, dice, sent["broken"]))

        # Hold back a crowd of events and let them out in random order.
        while len(waiting) > 1000:
            place = dice.randrange(len(waiting))
            waiting[place], waiting[-1] = waiting[-1], waiting[place]
            yield waiting.pop()
    dice.shuffle(waiting)
    for event in waiting:
        yield event


def post(address, events):
    body = json.dumps(events).encode()
    request = urllib.request.Request(address, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as reply:
        reply.read()


def send_until_accepted(address, events, dice, sent, lose_replies):
    """Keep trying until the collector says yes. Wait longer after every failure."""
    wait = 0.1
    for attempt in range(MOST_TRIES):
        try:
            post(address, events)
            sent["delivered"] = sent["delivered"] + len(events)
            if lose_replies and dice.random() < 0.02:
                # The events arrived, but the app never heard back. So it sends them again.
                sent["lost_replies"] = sent["lost_replies"] + 1
                continue
            return
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            time.sleep(wait + dice.random() * wait)
            wait = min(wait * 2, 5)
    raise SystemExit("The collector did not answer. Is app.py running?")


def send_all(path, address, trouble=True, per_second=None, seed=7):
    dice = random.Random(seed)
    sent = {"real": 0, "twice": 0, "broken": 0, "extra_fields": 0, "lost_replies": 0, "delivered": 0}
    events = read_events(path)
    if trouble:
        events = add_trouble(events, dice, sent)

    started = time.time()
    total = 0
    batch = []
    for event in events:
        batch.append(event)
        if len(batch) == SEND_AT_ONCE:
            send_until_accepted(address, batch, dice, sent, trouble)
            total = total + len(batch)
            batch = []
            if per_second is not None:
                ahead = total / per_second - (time.time() - started)
                if ahead > 0:
                    time.sleep(ahead)
    if len(batch) > 0:
        send_until_accepted(address, batch, dice, sent, trouble)
    return sent


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default=PROJECT / "data" / "events.csv.gz")
    parser.add_argument("--address", default="http://127.0.0.1:5054/api/events")
    parser.add_argument("--per-second", type=float, default=1000)
    parser.add_argument("--no-trouble", action="store_true")
    options = parser.parse_args()
    try:
        print("Finished sending:", send_all(
            options.file, options.address, not options.no_trouble, options.per_second))
    except KeyboardInterrupt:
        pass
