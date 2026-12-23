import common
import privacy
import worker
from app import read_status
from collector import receive
from conftest import KEY, add_member, count, make_event
from report import build_report

NOW = 1_760_000_000


def read_database_files(connection):
    """Every byte on disk, including rows that were deleted but not wiped."""
    everything = b""
    for path in common.DATABASE.parent.glob("test.db*"):
        everything = everything + path.read_bytes()
    return everything


def test_real_ids_and_extra_fields_never_reach_the_disk(connection):
    event = make_event(1, member_id="member-real-id-77", email="ada@example.com")
    broken = make_event(2, member_id="member-real-id-77", video_id="ada@example.com")
    receive(connection, [event, broken], KEY, NOW)
    worker.handle_one_batch(connection, NOW)
    on_disk = read_database_files(connection)
    assert privacy.make_code("member-real-id-77", KEY).encode() in on_disk
    assert b"member-real-id-77" not in on_disk
    assert b"ada@example.com" not in on_disk
    assert read_status(connection, NOW)["counts"]["fields_dropped"] == 1


def test_the_code_depends_on_the_secret_key():
    assert privacy.make_code("m1", b"one key") != privacy.make_code("m1", b"another key")


def test_the_key_file_is_private_and_stays_the_same(connection):
    first = privacy.load_key()
    assert privacy.load_key() == first
    assert privacy.KEY_FILE.stat().st_mode & 0o077 == 0


def test_deleting_a_person_removes_them_everywhere(connection):
    ada = add_member(connection, "ada")
    add_member(connection, "bob")
    receive(connection, [make_event(1, "ada"), make_event(2, "ada", screen=11),
                         make_event(3, "bob")], KEY, NOW)
    worker.handle_one_batch(connection, NOW)
    receive(connection, [make_event(4, "ada")], KEY, NOW)  # still waiting in the queue

    assert privacy.forget(connection, ada) == 3
    for table in ["views", "queue", "set_aside", "members"]:
        rows = connection.execute("SELECT 1 FROM " + table + " WHERE member = ?", (ada,)).fetchall()
        assert rows == []
    assert connection.execute("SELECT SUM(views) FROM hour_totals").fetchone()[0] == 1

    status = read_status(connection, NOW)
    assert status["counts"]["deleted"] == 3
    assert status["missing"] == 0


def test_deleted_rows_are_wiped_from_the_file(connection):
    ada = add_member(connection, "ada")
    receive(connection, [make_event(1, "ada", event_id="find-me-on-disk")], KEY, NOW)
    worker.handle_one_batch(connection, NOW)
    assert b"find-me-on-disk" in read_database_files(connection)
    privacy.forget(connection, ada)
    assert b"find-me-on-disk" not in read_database_files(connection)


def test_late_events_cannot_bring_a_deleted_person_back(connection):
    ada = add_member(connection, "ada")
    privacy.forget(connection, ada)
    receive(connection, [make_event(1, "ada")], KEY, NOW)
    worker.handle_one_batch(connection, NOW)
    assert count(connection, "views") == 0
    status = read_status(connection, NOW)
    assert status["counts"]["after_deletion"] == 1
    assert status["missing"] == 0


def test_deleting_someone_while_a_worker_holds_their_events(connection):
    ada = add_member(connection, "ada")
    receive(connection, [make_event(1, "ada"), make_event(2, "bob")], KEY, NOW)
    rules = common.load_rules()
    ticket, batch = worker.take_batch(connection, rules, NOW)
    privacy.forget(connection, ada)
    try:
        worker.store_batch(connection, ticket, batch, rules, NOW)
    except worker.LostBatch:
        worker.give_back(connection, ticket, batch, NOW)
    worker.handle_one_batch(connection, NOW + 60)
    stored = connection.execute("SELECT event_id FROM views").fetchall()
    assert len(stored) == 1
    assert stored[0]["event_id"] == "e2"


def test_paused_events_are_not_kept(connection):
    ada = add_member(connection, "ada")
    privacy.set_sharing(connection, ada, False)
    receive(connection, [make_event(1, "ada")], KEY, NOW)
    assert count(connection, "queue") == 0
    privacy.set_sharing(connection, ada, True)
    receive(connection, [make_event(2, "ada")], KEY, NOW)
    assert count(connection, "queue") == 1
    assert read_status(connection, NOW)["counts"]["paused"] == 1


def fill_report(connection, people_short, people_long):
    """Everyone watches a medium video. Some also watch a short one or a long one."""
    events = []
    number = 0
    for person in range(40):
        member_id = "p" + str(person)
        add_member(connection, member_id)
        lengths = [30_000]
        if person < people_short:
            lengths.append(10_000)
        if person < people_long:
            lengths.append(90_000)
        for length in lengths:
            number = number + 1
            events.append(make_event(number, member_id, video_ms=length))
    receive(connection, events, KEY, NOW)
    worker.handle_one_batch(connection, NOW)


def test_large_groups_are_shown(connection):
    fill_report(connection, 25, 30)
    row = build_report(connection, 20)[0]
    assert row["people"] == 40
    for cell in row["cells"]:
        assert cell["hidden"] is False


def test_hiding_one_small_group_hides_a_second_one(connection):
    # 5 people is too few. If only that cell were hidden, total minus the others would reveal it.
    fill_report(connection, 5, 25)
    cells = build_report(connection, 20)[0]["cells"]
    assert [cells[0]["hidden"], cells[1]["hidden"], cells[2]["hidden"]] == [True, False, True]
    assert cells[0]["views"] is None


def test_an_audience_that_is_too_small_shows_no_numbers(connection):
    fill_report(connection, 5, 5)
    row = build_report(connection, 41)[0]
    assert row["people"] is None and row["cells"] is None


def test_people_who_paused_are_left_out_of_the_report(connection):
    fill_report(connection, 40, 40)
    privacy.set_sharing(connection, privacy.make_code("p1", KEY), False)
    assert build_report(connection, 40)[0]["cells"] is None
