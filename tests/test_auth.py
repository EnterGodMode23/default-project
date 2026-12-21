import pytest

from app import auth, db
from app.errors import AppError


@pytest.fixture
def conn(tmp_path):
    path = tmp_path / "t.db"
    db.init_db(path)
    with db.open_db(path) as c:
        yield c


def test_create_client_stores_only_hash(conn):
    token = auth.create_client(conn, "opencode", {"memory_read": ["*"]})
    assert token.startswith("mem_")
    row = conn.execute("SELECT key_hash FROM clients WHERE name='opencode'").fetchone()
    assert row["key_hash"] == auth.hash_token(token) and token != row["key_hash"]


def test_authenticate_and_allows(conn):
    token = auth.create_client(conn, "phone", {"memory_write": ["inbox"]})
    c = auth.authenticate(conn, f"Bearer {token}")
    assert c.name == "phone" and c.allows("memory_write", "inbox")
    assert not c.allows("memory_write", "relmar") and not c.allows("memory_read", "inbox")
    assert auth.authenticate(conn, f"bearer {token}").name == "phone"
    for bad in (None, "", "Bearer nope", token, "Bearer ", "Basic abc"):
        with pytest.raises(AppError) as e:
            auth.authenticate(conn, bad)
        assert e.value.status == 401
        assert e.value.code == "unauthorized"


def test_create_client_validation_and_revoke(conn):
    auth.create_client(conn, "opencode", {"memory_read": ["*"]})
    bad_cases = [
        ("opencode", {"memory_read": ["*"]}),  # дубликат имени
        ("Bad", {"memory_read": ["*"]}),
        ("*", {"memory_read": ["*"]}),
        ("phone", {"bogus": ["*"]}),
        ("phone", {"memory_write": []}),
        ("phone", {"memory_write": ["*", "inbox"]}),
        ("phone", {"memory_write": ["Bad Area"]}),
        ("phone", {"memory_write": "inbox"}),
    ]
    for name, scopes in bad_cases:
        with pytest.raises(AppError) as e:
            auth.create_client(conn, name, scopes)
        assert e.value.status == 422, (name, scopes)

    phone_token = auth.create_client(conn, "phone", {"memory_write": ["inbox"]})
    relmar_token = auth.create_client(
        conn, "relmar-monitor", {"events_write": ["relmar"]}
    )
    assert auth.hash_token(phone_token) != auth.hash_token(relmar_token)
    listed = {c["name"]: c for c in auth.list_clients(conn)}
    assert set(listed) == {"opencode", "phone", "relmar-monitor"}
    assert listed["phone"]["scopes"] == {"memory_write": ["inbox"]}
    assert set(listed["phone"]) == {"name", "scopes", "created_at"}

    assert auth.revoke_client(conn, "phone") is True
    assert auth.revoke_client(conn, "phone") is False
    with pytest.raises(AppError) as e:
        auth.authenticate(conn, f"Bearer {phone_token}")
    assert e.value.status == 401
    assert auth.authenticate(conn, f"Bearer {relmar_token}").name == "relmar-monitor"
