import app as web
import worker
from conftest import make_event


def open_site(connection):
    web.prepare()
    return web.app.test_client()


def test_an_event_travels_from_the_door_to_the_member_page(connection):
    site = open_site(connection)
    lines = (web.PROJECT / "data" / "members.csv").read_text().splitlines()
    person = lines[1].split(",")[0]
    assert site.post("/api/events", json=[make_event(1, person)]).status_code == 202
    worker.handle_one_batch(connection)
    page = site.get("/api/members/" + person).get_json()
    assert page["state"] == "sharing"
    assert page["views"] == 1
    assert site.get("/api/status").get_json()["counts"]["stored"] == 1


def test_pause_then_delete(connection):
    site = open_site(connection)
    lines = (web.PROJECT / "data" / "members.csv").read_text().splitlines()
    address = "/api/members/" + lines[1].split(",")[0]
    assert site.post(address + "/sharing", json={"sharing": False}).status_code == 200
    assert site.get(address).get_json()["state"] == "paused"
    assert site.post(address + "/delete", json={}).status_code == 200
    assert site.get(address).get_json()["state"] == "deleted"
    web.prepare()  # restarting the server must not bring them back
    assert site.get(address).get_json()["state"] == "deleted"


def test_bad_requests_get_a_clear_answer(connection):
    site = open_site(connection)
    assert site.post("/api/events", data="a=1").status_code == 415
    assert site.post("/api/events", json={"not": "a list"}).status_code == 400
    assert site.post("/api/events", json=[{}] * 501).status_code == 413
    assert site.get("/api/members/nobody").status_code == 404
    assert site.post("/api/members/nobody/sharing", json={"sharing": "yes"}).status_code == 400
