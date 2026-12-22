# PROGRESS — сервер персональной памяти

Обновлено: 2026-12-22. Ветка `feature/personal-memory`.

## Что реализовано

- Task 1–4: каркас, SQLite-схема (FTS5 trigram), ключи/scopes (`app/auth.py`), сервис памяти и событий (`app/service.py`), HTTP API `/v1/*` + `/healthz` (`app/api.py`, `app/main.py`, `app/schemas.py`).
- Task 5 (коммит `9498cd3`): MCP Streamable HTTP `/mcp` (`app/mcp_server.py`) с пятью инструментами; HTTP-middleware на `/mcp` проверяет Bearer и отдаёт 401 в общем конверте ошибок; DNS-rebinding защита выключена для работы за Caddy.
- Task 6 (коммит `6a81822`): CLI `python -m app.cli` — `create-key`, `list-keys`, `revoke-key`, `backup` (копия через `sqlite3.backup`, хранение 7 дней, env `MEMORY_DB`/`MEMORY_BACKUP_DIR`).
- Task 8 (коммит `631a6fd`): `Dockerfile` (python:3.12-slim, `uvicorn app.main:create_app --factory` на 8000), `.dockerignore`, `docker-compose.yml` (сервис `memory`, сеть `remnawave-network` внешняя, тома `/opt/memory/{data,backups}`, healthcheck), `README.md` (локальный запуск, деплой, Caddy, ключи, cron/восстановление, HTTP API, MCP, OpenCode/Codex).
- Task 7 (коммиты `622036c`, `98a9df1`): `tests/test_scenarios.py` — три сквозных сценария приёмки (память между чатами через MCP, голосовая заметка phone → inbox → перенос в relmar, история мониторинга relmar с идемпотентностью). Попутно исправлены два бага HTTP-слоя: явный `conn.commit()` до ответа (yield-зависимость закрывается после ответа) и `check_same_thread=False` для SQLite-соединения (sync-зависимости и обработчики в разных потоках threadpool).

## Принятые решения

- `get_events` в MCP принимает алиас `from`; ошибки инструментов — `ToolError("<code>: <message>")`.
- `add_event` через MCP возвращает само событие без флага `created` (как HTTP-тело).
- В CLI ошибки (`AppError`, `ValueError`, `sqlite3.Error`, `OSError`) печатаются как `error: ...` в stderr с кодом возврата 1; `backup` не создаёт БД, если её нет.
- Подробный ledger и ruling'и: `.superpowers/sdd/2026-12-21-personal-memory/progress.md` (вне git).

## Проверки

- `uv run pytest -q`: 25 passed (Tasks 1–7, включая `tests/test_mcp.py`, `tests/test_cli.py`, `tests/test_scenarios.py`).
- `tests/test_scenarios.py` прогнан 15 раз подряд после фиксов — 0 падений.

## Что осталось

- Task 9: живой деплой на `vpn-admin` (требует явного подтверждения пользователя): `/opt/memory`, доставка кода, `docker compose build && up -d`, блок Caddy для `memory.demyanovskiy.ru` + reload, ключи `opencode`/`codex`/`phone`/`relmar-monitor` в `/opt/memory/keys.env` (chmod 600, без вывода в чат), cron бэкапа 04:00 + ручной бэкап, живая приёмка HTTP и MCP по HTTPS, настройка MCP `memory` в глобальном `opencode.jsonc` (через `{env:MEMORY_TOKEN}`).
- Финальное ревью ветки субагентом и `finishing-a-development-branch`.
- Локальный Docker недоступен — сборка образа и compose не проверены локально (проверятся при деплое).

## С какого места продолжать

Следующий шаг — Task 9 после подтверждения пользователя: `task-start 9`, сборка `release.tar.gz` (app/, pyproject.toml, Dockerfile, .dockerignore, docker-compose.yml, README.md), доставка через Gateway. Скрипты: `C:/Users/Савелий/.cache/opencode/npm/git-superpowers-0958a5557860/1797858972216/node_modules/superpowers/skills/executing-plans/scripts` (`task-start`, `task-done`), bash — `C:\Program Files\Git\bin\bash.exe`.
