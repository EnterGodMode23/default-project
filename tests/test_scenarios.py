import httpx

from app import auth, db
from conftest import mcp_call

AGENT = {"memory_read": ["*"], "memory_write": ["*"], "events_read": ["*"]}
MONITOR = {"events_write": ["relmar"]}
PHONE = {"memory_write": ["inbox"]}


def make_token(db_path, name, scopes):
    with db.open_db(db_path) as conn:
        return auth.create_client(conn, name, scopes)


def http_client(base_url, token):
    return httpx.Client(base_url=base_url, headers={"Authorization": f"Bearer {token}"})


def test_scenario_1_memory_between_chats(live_server):
    base_url, db_path = live_server
    opencode = make_token(db_path, "opencode", AGENT)
    codex = make_token(db_path, "codex", AGENT)

    is_err, saved = mcp_call(
        base_url,
        opencode,
        "save_memory",
        {"text": "сервер памяти живёт на vpn-admin", "area": "infra", "type": "fact"},
    )
    assert is_err is False and saved["source"] == "opencode"

    is_err, found = mcp_call(base_url, codex, "search_memory", {"q": "сервер памяти"})
    assert is_err is False
    assert [m["id"] for m in found["items"]] == [saved["id"]]
    assert found["items"][0]["text"] == "сервер памяти живёт на vpn-admin"


def test_scenario_2_phone_note_to_inbox(live_server):
    base_url, db_path = live_server
    phone = make_token(db_path, "phone", PHONE)
    opencode = make_token(db_path, "opencode", AGENT)

    with http_client(base_url, phone) as client:
        r = client.post(
            "/v1/memories", json={"text": "идея для RELMAR", "area": "inbox", "type": "note"}
        )
        assert r.status_code == 201
        note = r.json()
        assert note["source"] == "phone" and note["area"] == "inbox" and note["type"] == "note"

        r = client.get("/v1/memories")
        assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"
        r = client.post(
            "/v1/memories", json={"text": "нельзя", "area": "relmar", "type": "fact"}
        )
        assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"

    with http_client(base_url, opencode) as client:
        r = client.patch(f"/v1/memories/{note['id']}", json={"area": "relmar", "type": "decision"})
        assert r.status_code == 200
        updated = r.json()
        assert updated["area"] == "relmar" and updated["type"] == "decision"
        r = client.get("/v1/memories", params={"q": "идея", "area": "relmar", "type": "decision"})
        assert r.status_code == 200
        assert [m["id"] for m in r.json()["items"]] == [note["id"]]


def test_scenario_3_monitoring_history(live_server):
    base_url, db_path = live_server
    monitor = make_token(db_path, "relmar-monitor", MONITOR)
    codex = make_token(db_path, "codex", AGENT)

    times = ["2026-12-15T10:00:00Z", "2026-12-17T10:00:00Z", "2026-12-19T10:00:00Z"]
    with http_client(base_url, monitor) as client:
        ids = []
        for i, occurred_at in enumerate(times):
            r = client.post(
                "/v1/events",
                json={
                    "project": "relmar",
                    "type": "price_observed",
                    "occurred_at": occurred_at,
                    "data": {"price": 100 + i},
                    "idempotency_key": f"price:{occurred_at}",
                },
            )
            assert r.status_code == 201
            ids.append(r.json()["id"])
        r = client.post(
            "/v1/events",
            json={
                "project": "relmar",
                "type": "price_observed",
                "occurred_at": times[1],
                "data": {"price": 999},
                "idempotency_key": f"price:{times[1]}",
            },
        )
        assert r.status_code == 200 and r.json()["id"] == ids[1] and r.json()["data"]["price"] == 101

        r = client.get("/v1/events", params={"project": "relmar"})
        assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"
        r = client.get("/v1/memories")
        assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"
        r = client.post(
            "/v1/events",
            json={"project": "other", "type": "price_observed", "data": {"price": 1}},
        )
        assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"

    params = {
        "project": "relmar",
        "type": "price_observed",
        "from": "2026-12-14T00:00:00Z",
        "to": "2026-12-21T00:00:00Z",
    }
    with http_client(base_url, codex) as client:
        r = client.get("/v1/events", params=params)
        assert r.status_code == 200
        items = r.json()["items"]
        assert [e["id"] for e in items] == ids
        assert [e["data"]["price"] for e in items] == [100, 101, 102]

    is_err, res = mcp_call(base_url, codex, "get_events", params)
    assert is_err is False
    assert [e["id"] for e in res["items"]] == ids
    assert [(e["occurred_at"], e["data"]["price"]) for e in res["items"]] == [
        (e["occurred_at"], e["data"]["price"]) for e in items
    ]
