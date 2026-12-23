import json

import pytest

import common
import worker
from app import read_status
from collector import receive, send_again
from conftest import KEY, count, make_event

NOW = 1_760_000_000


def test_same_event_twice_is_stored_once(connection):
    receive(connection, [make_event(1), make_event(1), make_event(2)], KEY, NOW)
    worker.handle_one_batch(connection, NOW)
    assert count(connection, "views") == 2
    assert connection.execute("SELECT SUM(views) FROM hour_totals").fetchone()[0] == 2
    assert read_status(connection, NOW)["counts"]["duplicates"] == 1


@pytest.mark.parametrize("changes, reason", [
    ({"video_id": None}, "Missing or wrong type: video_id"),
    ({"video_id": "12"}, "Missing or wrong type: video_id"),
    ({"watched_ms": True}, "Missing or wrong type: watched_ms"),
    ({"member_id": ""}, "Missing or wrong type: member"),
    ({"event_id": "x" * 41}, "Missing or wrong type: event_id"),
    ({"started_at": 4_000_000_000_000}, "Time is in the future"),
    ({"watched_ms": -1}, "Negative time"),
    ({"watched_ms": 90 * 60 * 1000}, "Watched for too long"),
    ({"screen": 11}, "Unknown screen: 11"),
])
def test_broken_event_is_kept_with_a_reason(connection, changes, reason):
    receive(connection, [make_event(1, **changes), make_event(2)], KEY, NOW)
    worker.handle_one_batch(connection, NOW)
    row = connection.execute("SELECT reason FROM set_aside").fetchone()
    assert row["reason"] == reason
    assert count(connection, "views") == 1


def test_things_that_are_not_events_do_not_crash_it(connection):
    receive(connection, ["hello", 5, None, [], {}], KEY, NOW)
    worker.handle_one_batch(connection, NOW)
    assert count(connection, "set_aside") == 5


def test_fixing_a_rule_saves_the_events_that_were_set_aside(connection):
    receive(connection, [make_event(1, screen=11)], KEY, NOW)
    worker.handle_one_batch(connection, NOW)
    assert count(connection, "views") == 0

    rules = json.loads(common.RULES_FILE.read_text())
    rules["known_screens"].append(11)
    common.RULES_FILE.write_text(json.dumps(rules))
    assert send_again(connection, "Unknown screen: 11", NOW) == 1
    worker.handle_one_batch(connection, NOW)
    assert count(connection, "views") == 1
    assert read_status(connection, NOW)["missing"] == 0


def test_a_dead_workers_events_go_to_the_next_worker(connection):
    receive(connection, [make_event(1)], KEY, NOW)
    rules = common.load_rules()
    worker.take_batch(connection, rules, NOW)  # this worker now dies

    assert worker.handle_one_batch(connection, NOW + 1) == 0
    assert worker.handle_one_batch(connection, NOW + rules["lease_seconds"] + 1) == 1
    assert count(connection, "views") == 1


def test_a_slow_worker_cannot_store_events_it_no_longer_holds(connection):
    receive(connection, [make_event(1)], KEY, NOW)
    rules = common.load_rules()
    old_ticket, old_batch = worker.take_batch(connection, rules, NOW)
    later = NOW + rules["lease_seconds"] + 1
    worker.take_batch(connection, rules, later)  # a second worker takes over

    with pytest.raises(worker.LostBatch):
        worker.store_batch(connection, old_ticket, old_batch, rules, later)
    assert count(connection, "views") == 0
    assert count(connection, "queue") == 1


def test_a_failed_batch_leaves_nothing_behind_and_waits_longer_each_time(connection, monkeypatch):
    receive(connection, [make_event(1), make_event(2)], KEY, NOW)

    def break_down(event):
        raise RuntimeError("the disk is full")
    monkeypatch.setattr(worker, "is_long_view", break_down)

    worker.handle_one_batch(connection, NOW)
    row = connection.execute("SELECT * FROM queue").fetchone()
    assert (row["tries"], row["ready_at"]) == (1, NOW + 2)
    worker.handle_one_batch(connection, NOW + 2)
    row = connection.execute("SELECT * FROM queue").fetchone()
    assert (row["tries"], row["ready_at"]) == (2, NOW + 2 + 4)
    assert count(connection, "views") == 0
    assert count(connection, "hour_totals") == 0


def test_one_event_that_always_fails_does_not_take_the_others_with_it(connection, monkeypatch):
    events = []
    for number in range(10):
        events.append(make_event(number))
    receive(connection, events, KEY, NOW)

    real_check = worker.is_long_view

    def fail_on_one(event):
        if event["event_id"] == "e4":
            raise RuntimeError("something nobody expected")
        return real_check(event)
    monkeypatch.setattr(worker, "is_long_view", fail_on_one)

    now = NOW
    for step in range(300):
        now = now + 1
        worker.handle_one_batch(connection, now)
    assert count(connection, "views") == 9
    assert count(connection, "queue") == 0
    assert connection.execute("SELECT reason FROM set_aside").fetchone()[0] == "Failed 5 times"
    assert read_status(connection, now)["missing"] == 0


def test_hourly_totals_match_the_stored_views(connection):
    events = []
    for number in range(50):
        events.append(make_event(number, started_at=1_650_000_000_000 + number * 600_000,
                                 screen=number % 3, watched_ms=number * 1000))
    receive(connection, events, KEY, NOW)
    worker.handle_one_batch(connection, NOW)
    kept = connection.execute("SELECT * FROM hour_totals ORDER BY hour, screen").fetchall()
    counted = connection.execute(
        "SELECT started_at / 3600000, screen, COUNT(*), SUM(long_view), SUM(watched_ms) "
        "FROM views GROUP BY 1, 2 ORDER BY 1, 2").fetchall()
    assert len(kept) == len(counted)
    for place in range(len(kept)):
        assert tuple(kept[place]) == tuple(counted[place])
