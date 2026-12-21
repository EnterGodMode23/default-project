import base64
import hashlib
import json
import re
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone

from app.errors import AppError

PERMISSIONS = ("memory_read", "memory_write", "events_read", "events_write")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
TOKEN_PREFIX = "mem_"


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _invalid(message: str) -> AppError:
    return AppError(422, "validation_error", message)


def validate_slug(value, field: str) -> str:
    if not isinstance(value, str) or not SLUG_RE.fullmatch(value):
        raise _invalid(f"{field} must match [a-z0-9][a-z0-9_-]{{0,63}}")
    return value


def validate_scopes(scopes) -> dict[str, list[str]]:
    if not isinstance(scopes, dict):
        raise _invalid("scopes must be a JSON object")
    for permission, targets in scopes.items():
        if permission not in PERMISSIONS:
            raise _invalid(f"unknown permission: {permission}")
        if not isinstance(targets, list) or not targets:
            raise _invalid(f"scopes.{permission} must be a non-empty list")
        if targets == ["*"]:
            continue
        for target in targets:
            if not isinstance(target, str) or target == "*" or not SLUG_RE.fullmatch(target):
                raise _invalid(f"scopes.{permission} must be ['*'] or a list of slugs")
    return {key: list(value) for key, value in scopes.items()}


@dataclass
class Client:
    id: int
    name: str
    scopes: dict[str, list[str]]

    def allows(self, permission: str, target: str) -> bool:
        targets = self.scopes.get(permission) or []
        return "*" in targets or target in targets


def generate_token() -> str:
    raw = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    return TOKEN_PREFIX + raw


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_client(conn, name: str, scopes: dict) -> str:
    validate_slug(name, "name")
    clean_scopes = validate_scopes(scopes)
    token = generate_token()
    try:
        conn.execute(
            "INSERT INTO clients(name, key_hash, scopes, created_at) VALUES (?, ?, ?, ?)",
            (name, hash_token(token), json.dumps(clean_scopes, ensure_ascii=False), _now_utc()),
        )
    except sqlite3.IntegrityError as e:
        raise _invalid(f"client {name!r} already exists") from e
    return token


def list_clients(conn) -> list[dict]:
    rows = conn.execute("SELECT name, scopes, created_at FROM clients ORDER BY name").fetchall()
    return [
        {"name": row["name"], "scopes": json.loads(row["scopes"]), "created_at": row["created_at"]}
        for row in rows
    ]


def revoke_client(conn, name: str) -> bool:
    return conn.execute("DELETE FROM clients WHERE name = ?", (name,)).rowcount > 0


def authenticate(conn, authorization: str | None) -> Client:
    unauthorized = AppError(401, "unauthorized", "missing or invalid bearer token")
    if not isinstance(authorization, str):
        raise unauthorized
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise unauthorized
    row = conn.execute(
        "SELECT id, name, scopes FROM clients WHERE key_hash = ?", (hash_token(parts[1].strip()),)
    ).fetchone()
    if row is None:
        raise unauthorized
    return Client(id=row["id"], name=row["name"], scopes=json.loads(row["scopes"]))
