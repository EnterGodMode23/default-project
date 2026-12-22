import json
import re
import sqlite3
from datetime import datetime, timezone

from app import auth
from app.errors import AppError

MEMORY_TYPES = ("fact", "decision", "note")
MAX_TEXT = 65536
MAX_SOURCE = 128
MAX_DATA_BYTES = 65536
IDEMPOTENCY_KEY_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
MAX_SQLITE_INT = 2**63 - 1

MEMORY_COLUMNS = "m.id, m.text, m.area, m.type, m.source, m.created_at, m.updated_at"
MEMORY_SELECT = f"SELECT {MEMORY_COLUMNS} FROM memories m"
EVENT_COLUMNS = "id, project, type, occurred_at, data, source, created_at"


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse_utc(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AppError(422, "validation_error", "timestamp must be an ISO 8601 string with timezone")
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError as e:
        raise AppError(422, "validation_error", "timestamp must be ISO 8601") from e
    if parsed.tzinfo is None:
        raise AppError(422, "validation_error", "timestamp must include a timezone offset")
    try:
        utc = parsed.astimezone(timezone.utc)
    except OverflowError as e:
        raise AppError(422, "validation_error", "timestamp is out of range") from e
    return utc.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _invalid(message: str) -> AppError:
    return AppError(422, "validation_error", message)


def _forbidden(message: str = "permission denied") -> AppError:
    return AppError(403, "forbidden", message)


def _validate_text(text) -> str:
    if not isinstance(text, str) or not text.strip():
        raise _invalid("text must be a non-empty string")
    if len(text) > MAX_TEXT:
        raise _invalid(f"text must be at most {MAX_TEXT} characters")
    return text


def _validate_memory_type(value) -> str:
    if value not in MEMORY_TYPES:
        raise _invalid("type must be one of: fact, decision, note")
    return value


def _validate_source(source, client) -> str:
    if source is None:
        return client.name
    if not isinstance(source, str) or not source.strip() or len(source) > MAX_SOURCE:
        raise _invalid(f"source must be a non-empty string up to {MAX_SOURCE} characters")
    return source


def _validate_limit_offset(limit, offset, max_limit: int) -> None:
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= max_limit:
        raise _invalid(f"limit must be an integer between 1 and {max_limit}")
    if not isinstance(offset, int) or isinstance(offset, bool) or not 0 <= offset <= MAX_SQLITE_INT:
        raise _invalid("offset must be a non-negative integer")


def save_memory(conn, client, *, text: str, area: str, type: str, source: str | None = None) -> dict:
    text = _validate_text(text)
    auth.validate_slug(area, "area")
    _validate_memory_type(type)
    source = _validate_source(source, client)
    if not client.allows("memory_write", area):
        raise _forbidden(f"no memory_write access to area {area!r}")
    now = now_utc()
    cur = conn.execute(
        "INSERT INTO memories(text, area, type, source, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
        (text, area, type, source, now, now),
    )
    row = conn.execute(MEMORY_SELECT + " WHERE m.id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


def search_memory(
    conn,
    client,
    *,
    q: str | None = None,
    area: str | None = None,
    type: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    if q is not None and not isinstance(q, str):
        raise _invalid("q must be a string")
    q = (q or "").strip() or None
    _validate_limit_offset(limit, offset, 100)
    if type is not None:
        _validate_memory_type(type)

    clauses: list[str] = []
    params: list = []
    if area is not None:
        auth.validate_slug(area, "area")
        if not client.allows("memory_read", area):
            raise _forbidden(f"no memory_read access to area {area!r}")
        clauses.append("m.area = ?")
        params.append(area)
    else:
        allowed = client.scopes.get("memory_read") or []
        if "*" in allowed:
            pass
        elif allowed:
            clauses.append(f"m.area IN ({','.join('?' for _ in allowed)})")
            params.extend(allowed)
        else:
            raise _forbidden("no memory_read access")
    if type is not None:
        clauses.append("m.type = ?")
        params.append(type)

    order = "m.updated_at DESC, m.id DESC"
    if q is not None and len(q) >= 3:
        clauses.insert(0, "memories_fts MATCH ?")
        params.insert(0, '"' + q.replace('"', '""') + '"')
        sql = (
            f"SELECT {MEMORY_COLUMNS} FROM memories m "
            "JOIN memories_fts ON memories_fts.rowid = m.id "
            f"WHERE {' AND '.join(clauses)} "
            "ORDER BY bm25(memories_fts), m.updated_at DESC, m.id DESC LIMIT ? OFFSET ?"
        )
    else:
        if q is not None:
            clauses.append("m.text LIKE ? ESCAPE '\\'")
            escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            params.append(f"%{escaped}%")
        where = f"WHERE {' AND '.join(clauses)} " if clauses else ""
        sql = (
            f"SELECT {MEMORY_COLUMNS} FROM memories m "
            f"{where}ORDER BY {order} LIMIT ? OFFSET ?"
        )
    params.extend([limit, offset])
    rows = conn.execute(sql, params).fetchall()
    return {"items": [dict(row) for row in rows], "limit": limit, "offset": offset}


def update_memory(
    conn,
    client,
    memory_id: int,
    *,
    text: str | None = None,
    area: str | None = None,
    type: str | None = None,
) -> dict:
    fields: dict[str, str] = {}
    if text is not None:
        fields["text"] = _validate_text(text)
    if area is not None:
        fields["area"] = auth.validate_slug(area, "area")
    if type is not None:
        fields["type"] = _validate_memory_type(type)
    if not fields:
        raise _invalid("at least one of text, area, type must be provided")

    row = None
    if -MAX_SQLITE_INT <= memory_id <= MAX_SQLITE_INT:
        row = conn.execute(MEMORY_SELECT + " WHERE m.id = ?", (memory_id,)).fetchone()
    if row is None:
        raise AppError(404, "not_found", f"memory {memory_id} not found")
    if not client.allows("memory_write", row["area"]):
        raise _forbidden(f"no memory_write access to area {row['area']!r}")
    if "area" in fields and fields["area"] != row["area"] and not client.allows("memory_write", fields["area"]):
        raise _forbidden(f"no memory_write access to area {fields['area']!r}")

    fields["updated_at"] = now_utc()
    assignments = ", ".join(f"{name} = ?" for name in fields)
    conn.execute(f"UPDATE memories SET {assignments} WHERE id = ?", (*fields.values(), memory_id))
    updated = conn.execute(MEMORY_SELECT + " WHERE m.id = ?", (memory_id,)).fetchone()
    return dict(updated)


def _validate_data(data) -> str:
    if not isinstance(data, dict):
        raise _invalid("data must be a JSON object")
    try:
        serialized = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as e:
        raise _invalid("data must be JSON-serializable") from e
    if len(serialized.encode("utf-8")) > MAX_DATA_BYTES:
        raise _invalid(f"data must be at most {MAX_DATA_BYTES} bytes")
    return serialized


def _event_from_row(row) -> dict:
    event = dict(row)
    event["data"] = json.loads(event["data"])
    return event


def add_event(
    conn,
    client,
    *,
    project: str,
    type: str,
    data: dict,
    occurred_at: str | None = None,
    idempotency_key: str | None = None,
) -> tuple[dict, bool]:
    auth.validate_slug(project, "project")
    auth.validate_slug(type, "type")
    serialized = _validate_data(data)
    occurred = now_utc() if occurred_at is None else parse_utc(occurred_at)
    if idempotency_key is not None and (
        not isinstance(idempotency_key, str) or not IDEMPOTENCY_KEY_RE.fullmatch(idempotency_key)
    ):
        raise _invalid("idempotency_key must match [A-Za-z0-9._:-]{1,128}")
    if not client.allows("events_write", project):
        raise _forbidden(f"no events_write access to project {project!r}")

    if idempotency_key is not None:
        row = conn.execute(
            f"SELECT {EVENT_COLUMNS} FROM events WHERE project = ? AND idempotency_key = ?",
            (project, idempotency_key),
        ).fetchone()
        if row is not None:
            return _event_from_row(row), False

    try:
        cur = conn.execute(
            "INSERT INTO events(project, type, occurred_at, data, source, created_at, idempotency_key) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (project, type, occurred, serialized, client.name, now_utc(), idempotency_key),
        )
    except sqlite3.IntegrityError:
        if idempotency_key is None:
            raise
        # concurrent request with the same key won the insert; return its event
        row = conn.execute(
            f"SELECT {EVENT_COLUMNS} FROM events WHERE project = ? AND idempotency_key = ?",
            (project, idempotency_key),
        ).fetchone()
        if row is None:
            raise
        return _event_from_row(row), False
    row = conn.execute(f"SELECT {EVENT_COLUMNS} FROM events WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _event_from_row(row), True


def get_events(
    conn,
    client,
    *,
    project: str,
    type: str | None = None,
    from_: str | None = None,
    to: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict:
    auth.validate_slug(project, "project")
    if type is not None:
        auth.validate_slug(type, "type")
    from_norm = parse_utc(from_) if from_ is not None else None
    to_norm = parse_utc(to) if to is not None else None
    _validate_limit_offset(limit, offset, 500)
    if not client.allows("events_read", project):
        raise _forbidden(f"no events_read access to project {project!r}")

    clauses = ["project = ?"]
    params: list = [project]
    if type is not None:
        clauses.append("type = ?")
        params.append(type)
    if from_norm is not None:
        clauses.append("occurred_at >= ?")
        params.append(from_norm)
    if to_norm is not None:
        clauses.append("occurred_at < ?")
        params.append(to_norm)
    params.extend([limit, offset])
    rows = conn.execute(
        f"SELECT {EVENT_COLUMNS} FROM events WHERE {' AND '.join(clauses)} "
        "ORDER BY occurred_at ASC, id ASC LIMIT ? OFFSET ?",
        params,
    ).fetchall()
    return {"items": [_event_from_row(row) for row in rows], "limit": limit, "offset": offset}
