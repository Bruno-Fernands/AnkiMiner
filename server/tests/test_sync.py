import threading
from datetime import UTC, datetime, timedelta

import pytest

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def at(minutes: int) -> str:
    return (T0 + timedelta(minutes=minutes)).isoformat()


@pytest.fixture
def login(client, invite):
    """Returns auth headers for a fresh account."""
    def make(username="bruno"):
        r = client.post("/auth/register", json={"invite": invite(), "username": username, "password": "password123"})
        return {"Authorization": f"Bearer {r.json()['access_token']}"}
    return make


def push(client, headers, *changes):
    r = client.post("/sync/push", json={"changes": list(changes)}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def pull(client, headers, since=0, **params):
    r = client.get("/sync/pull", params={"since": since, **params}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def word(w, status, minute, deleted=False):
    change = {"collection": "word_status", "key": w, "updated_at": at(minute), "deleted": deleted}
    if not deleted:
        change["data"] = {"status": status}
    return change


def test_push_then_pull_on_another_pc(client, login):
    h = login()
    push(client, h, word("觉得", "known", 0),
         {"collection": "card", "key": "c1", "updated_at": at(0),
          "data": {"created_at": at(0), "word": "觉得", "anki_note_id": 42}},
         {"collection": "setting", "key": "theme", "updated_at": at(0), "data": {"value": "papel"}})
    got = pull(client, h)
    assert [(c["collection"], c["key"]) for c in got["changes"]] == [("word_status", "觉得"), ("card", "c1"), ("setting", "theme")]
    assert got["changes"][1]["data"]["anki_note_id"] == 42
    assert got["next"] == got["server_seq"] == 3 and not got["more"]
    assert pull(client, h, since=got["next"])["changes"] == []


def test_newest_edit_wins_regardless_of_arrival(client, login):
    h = login()
    push(client, h, word("太", "known", 10))
    assert push(client, h, word("太", "unknown", 5))["accepted"] == 0  # older edit arriving late loses
    assert push(client, h, word("太", "learning", 10))["accepted"] == 0  # same time: first one stays
    assert push(client, h, word("太", "ignored", 20))["accepted"] == 1
    assert [c["data"] for c in pull(client, h)["changes"]] == [{"status": "ignored"}]


def test_retried_push_is_a_no_op(client, login):
    h = login()
    change = word("你", "known", 0)
    assert push(client, h, change)["accepted"] == 1
    assert push(client, h, change)["accepted"] == 0
    assert len(pull(client, h)["changes"]) == 1


def test_delete_reaches_other_pcs(client, login):
    h = login()
    push(client, h, word("我", "known", 0))
    cursor = pull(client, h)["next"]
    push(client, h, word("我", None, 1, deleted=True))
    [change] = pull(client, h, since=cursor)["changes"]
    assert change["deleted"] and change["data"] is None


def test_pagination(client, login):
    h = login()
    push(client, h, *[word(f"w{i}", "known", i) for i in range(5)])
    keys, since = [], 0
    while True:
        page = pull(client, h, since=since, limit=2)
        keys += [c["key"] for c in page["changes"]]
        since = page["next"]
        if not page["more"]:
            break
    assert keys == [f"w{i}" for i in range(5)]


def test_users_only_see_their_own(client, login):
    a, b = login("ana"), login("bia")
    push(client, a, word("好", "known", 0))
    assert pull(client, b)["changes"] == []


@pytest.mark.parametrize("bad", [
    {"collection": "word_status", "key": "x", "updated_at": at(0), "data": {"status": "great"}},
    {"collection": "word_status", "key": "x", "updated_at": at(0)},  # data missing
    {"collection": "passwords", "key": "x", "updated_at": at(0), "data": {}},
    {"collection": "word_status", "key": "x", "updated_at": "2026-12-01T12:00:00", "data": {"status": "known"}},  # no zone
    {"collection": "word_status", "key": "x", "data": {"status": "known"},
     "updated_at": (datetime.now(UTC) + timedelta(days=3)).isoformat()},  # clock far ahead
    {"collection": "watch_session", "key": "s", "updated_at": at(0), "data": {"started_at": at(0), "seconds": -5}},
    {"collection": "setting", "key": "big", "updated_at": at(0), "data": {"value": "x" * 70_000}},
    {"collection": "word_status", "key": "x" * 513, "updated_at": at(0), "data": {"status": "known"}},
])
def test_rejects_bad_changes(client, login, bad):
    r = client.post("/sync/push", json={"changes": [bad]}, headers=login())
    assert r.status_code == 422


def test_extra_fields_are_dropped(client, login):
    h = login()
    push(client, h, {"collection": "word_status", "key": "x", "updated_at": at(0),
                     "data": {"status": "known", "evil": "x" * 1000}})
    assert pull(client, h)["changes"][0]["data"] == {"status": "known"}


def test_requires_login(client):
    assert client.get("/sync/pull").status_code == 401
    assert client.post("/sync/push", json={"changes": []}).status_code == 401


def test_concurrent_pushes_get_distinct_ordered_seqs(client, login):
    h = login()
    def worker(n):
        push(client, h, *[word(f"t{n}-{i}", "known", i) for i in range(20)])
    threads = [threading.Thread(target=worker, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    changes = pull(client, h)["changes"]
    seqs = [c["seq"] for c in changes]
    assert len(changes) == 80 and seqs == sorted(set(seqs)) == list(range(1, 81))
    # each push's 20 changes got consecutive seqs: pushes ran one after another, not interleaved
    for block in range(4):
        assert len({c["key"].split("-")[0] for c in changes[block * 20:(block + 1) * 20]}) == 1
