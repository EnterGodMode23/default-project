# PROGRESS — сервер персональной памяти

Обновлено: 2026-12-22. Ветка `feature/personal-memory`.

## Что реализовано

- Task 1–4: каркас, SQLite-схема (FTS5 trigram), ключи/scopes (`app/auth.py`), сервис памяти и событий (`app/service.py`), HTTP API `/v1/*` + `/healthz` (`app/api.py`, `app/main.py`, `app/schemas.py`).
- Task 5 (коммит `9498cd3`): MCP Streamable HTTP `/mcp` (`app/mcp_server.py`) с пятью инструментами; HTTP-middleware на `/mcp` проверяет Bearer и отдаёт 401 в общем конверте ошибок; DNS-rebinding защита выключена для работы за Caddy.
- Task 6 (коммит `6a81822`): CLI `python -m app.cli` — `create-key`, `list-keys`, `revoke-key`, `backup` (копия через `sqlite3.backup`, хранение 7 дней, env `MEMORY_DB`/`MEMORY_BACKUP_DIR`).

## Принятые решения

- `get_events` в MCP принимает алиас `from`; ошибки инструментов — `ToolError("<code>: <message>")`.
- `add_event` через MCP возвращает само событие без флага `created` (как HTTP-тело).
- В CLI ошибки (`AppError`, `ValueError`, `sqlite3.Error`, `OSError`) печатаются как `error: ...` в stderr с кодом возврата 1; `backup` не создаёт БД, если её нет.
- Подробный ledger и ruling'и: `.superpowers/sdd/2026-12-21-personal-memory/progress.md` (вне git).

## Проверки

- `uv run pytest -q`: 22 passed (Tasks 1–6, включая `tests/test_mcp.py`, `tests/test_cli.py`).

## Что осталось

- Task 7: `tests/test_scenarios.py` — три сквозных сценария приёмки.
- Task 8: `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `README.md`.
- Task 9: живой деплой на `vpn-admin` (только с подтверждения пользователя): `/opt/memory`, сборка образа, Caddy для `memory.demyanovskiy.ru`, ключи в `/opt/memory/keys.env` (600, без вывода в чат), cron бэкапа, живая приёмка, настройка MCP в OpenCode.
- Финальное ревью ветки субагентом и `finishing-a-development-branch`.

## С какого места продолжать

Следующий шаг — Task 7: `bash "$scripts/task-start" 'docs/superpowers/plans/2026-12-21-personal-memory.md' 7`, затем `tests/test_scenarios.py`. Скрипты: `C:/Users/Савелий/.cache/opencode/npm/git-superpowers-0958a5557860/1797858972216/node_modules/superpowers/skills/executing-plans/scripts` (`task-start`, `task-done`), bash — `C:\Program Files\Git\bin\bash.exe`.
