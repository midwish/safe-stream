"""Build the event files in data/ from the KuaiRand-Pure dataset.

You only need this to rebuild the sample or to use more people:
    python make_data.py PATH_TO/KuaiRand-Pure/data --people 1000
"""
import argparse
import csv
import gzip
import random
from pathlib import Path

from common import PROJECT

LOG_FILES = [
    "log_standard_4_08_to_4_21_pure.csv",
    "log_standard_4_22_to_5_08_pure.csv",
    "log_random_4_22_to_5_08_pure.csv",
]

ACTIVITY_NAMES = {
    "full_active": "Most active",
    "high_active": "Very active",
    "middle_active": "Somewhat active",
    "low_active": "Rarely active",
    "single_low_active": "Rarely active",
    "2_14_day_new": "New",
    "day_new": "New",
    "30day_retention": "New",
}


def choose_people(source, how_many):
    """Pick people at random. The same number always gives the same people."""
    activity = {}
    with open(source / "user_features_pure.csv") as file:
        for row in csv.DictReader(file):
            activity[row["user_id"]] = ACTIVITY_NAMES.get(row["user_active_degree"], "Unknown")
    people = sorted(activity)
    if how_many < len(people):
        people = random.Random(7).sample(people, how_many)
    chosen = {}
    for person in people:
        chosen[person] = activity[person]
    return chosen


def read_events(source, chosen):
    events = []
    for name in LOG_FILES:
        with open(source / name) as file:
            for row in csv.DictReader(file):
                if row["user_id"] in chosen:
                    events.append((int(row["time_ms"]), int(row["user_id"]), int(row["video_id"]),
                                   int(row["tab"]), int(row["play_time_ms"]), int(row["duration_ms"])))
    events.sort()
    return events


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("--people", type=int, default=1000)
    parser.add_argument("--out", type=Path, default=PROJECT / "data")
    options = parser.parse_args()
    options.out.mkdir(exist_ok=True)

    chosen = choose_people(options.source, options.people)
    events = read_events(options.source, chosen)

    with open(options.out / "members.csv", "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["member_id", "activity"])
        for person in sorted(chosen, key=int):
            writer.writerow(["m" + person, chosen[person]])

    # mtime=0 and no file name keep the zip identical every time it is built.
    with open(options.out / "events.csv.gz", "wb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as zipped:
            zipped.write(b"event_id,member_id,video_id,started_at,screen,watched_ms,video_ms\n")
            number = 0
            for event in events:
                number = number + 1
                line = "e%07d,m%d,%d,%d,%d,%d,%d\n" % (
                    number, event[1], event[2], event[0], event[3], event[4], event[5])
                zipped.write(line.encode())
    print("Wrote", len(events), "events from", len(chosen), "people")


if __name__ == "__main__":
    main()
