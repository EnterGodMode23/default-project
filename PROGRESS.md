# PROGRESS — сервер персональной памяти

Обновлено: 2026-12-22. Ветка `feature/personal-memory`.

## Что реализовано

- Task 1–4: каркас, SQLite-схема (FTS5 trigram), ключи/scopes (`app/auth.py`), сервис памяти и событий (`app/service.py`), HTTP API `/v1/*` + `/healthz` (`app/api.py`, `app/main.py`, `app/schemas.py`).
- Task 5 (коммит `9498cd3`): MCP Streamable HTTP `/mcp` (`app/mcp_server.py`) с пятью инструментами; HTTP-middleware на `/mcp` проверяет Bearer и отдаёт 401 в общем конверте ошибок; DNS-rebinding защита выключена для работы за Caddy.
- Task 6 (коммит `6a81822`): CLI `python -m app.cli` — `create-key`, `list-keys`, `revoke-key`, `backup` (копия через `sqlite3.backup`, хранение 7 дней, env `MEMORY_DB`/`MEMORY_BACKUP_DIR`).
- Task 7 (коммиты `622036c`, `98a9df1`): `tests/test_scenarios.py` — три сквозных сценария приёмки (память между чатами через MCP, голосовая заметка phone → inbox → перенос в relmar, история мониторинга relmar с идемпотентностью). Попутно исправлены два бага HTTP-слоя: явный `conn.commit()` до ответа (yield-зависимость закрывается после ответа) и `check_same_thread=False` для SQLite-соединения (sync-зависимости и обработчики в разных потоках threadpool).
- Task 8 (коммит `631a6fd`): `Dockerfile` (python:3.12-slim, `uvicorn app.main:create_app --factory` на 8000), `.dockerignore`, `docker-compose.yml` (сервис `memory`, сеть `remnawave-network` внешняя, тома `/opt/memory/{data,backups}`, healthcheck), `README.md`.
- Ревью ветки субагентом и исправления (коммит после `631a6fd`):
  - лимит тела 1 МБ теперь считает реальные байты (ASGI middleware `BodyLimitMiddleware`), chunked-запрос >1 МБ → 413; есть тест;
  - `add_event` ловит `sqlite3.IntegrityError` при гонке одинакового `idempotency_key` и возвращает первое событие; тест с потоками;
  - `Dockerfile` ставит зависимости по `uv.lock` (`uv sync --frozen --no-dev`);
  - граничные значения: `offset` > 2^63−1 → 422, огромный `id` → 404, переполнение даты → 422; явный `null` в PATCH → 422; `/docs`, `/redoc`, `/openapi.json` отключены.

## Принятые решения

- `get_events` в MCP принимает алиас `from`; ошибки инструментов — `ToolError("<code>: <message>")`.
- `add_event` через MCP возвращает само событие без флага `created` (как HTTP-тело).
- В CLI ошибки (`AppError`, `ValueError`, `sqlite3.Error`, `OSError`) печатаются как `error: ...` в stderr с кодом возврата 1; `backup` не создаёт БД, если её нет.
- HTTP-обработчики записи коммитят явно до ответа (`conn.commit()`), потому что FastAPI закрывает yield-зависимости после отправки ответа.
- В глобальный `~/.config/opencode/opencode.json` добавлен сервер `memory` (`type: remote`, `url: https://memory.demyanovskiy.ru/mcp`, `oauth: false`, `Authorization: Bearer {env:MEMORY_TOKEN}`).
- Gateway MCP в OpenCode подвисает на синхронных job-вызовах; для деплоя используется временный локальный HTTP-клиент к `https://trygateway.sh/mcp` (в temp, не в репозитории): `execute_command` с `wait_seconds: 0` + опрос `get_job`.
- Подробный ledger и ruling'и: `.superpowers/sdd/2026-12-21-personal-memory/progress.md` (вне git).

## Проверки

- `uv run pytest -q`: 28 passed (Tasks 1–7 + тесты на находки ревью).
- `tests/test_scenarios.py` прогнан 15 раз подряд после фиксов — 0 падений.

## Что осталось

- Task 9 (в процессе, подтверждение пользователя получено):
  1. загрузка релиза в `/opt/memory` и распаковка — выполняется;
  2. `docker compose build && docker compose up -d`, `docker ps`, healthz из Caddy;
  3. бэкап `/opt/remnawave/caddy/Caddyfile`, блок `memory.demyanovskiy.ru` (+ `request_body { max_size 1MB }`), validate + reload, `https://memory.demyanovskiy.ru/healthz`;
  4. ключи `opencode`/`codex`/`phone`/`relmar-monitor` в `/opt/memory/keys.env` (chmod 600, не печатать), `list-keys`;
  5. `/etc/cron.d/memory-backup` (`0 4 * * * root docker exec memory python -m app.cli backup`), ручной бэкап, проверка файла и данных;
  6. живая приёмка HTTP (curl) и MCP по HTTPS; локально — `MEMORY_TOKEN` в окружении пользователя (без вывода токена) и `opencode mcp list` → connected;
  7. `task-done` для Task 9, финальный `uv run pytest -v`, чистый `git status`.
- `finishing-a-development-branch` (слияние ветки).
- Локальный Docker недоступен — сборка образа проверяется только на `vpn-admin`.

## С какого места продолжать

Task 9, шаг 2: проверить результат фоновой загрузки `/opt/memory/release.tar.gz`, затем `cd /opt/memory && docker compose build && docker compose up -d`. Временные помощники: `C:\Users\Савелий\AppData\Local\Temp\opencode\gw_exec.py` (JSON на stdin: `server`, `command`, опционально `upload_local`/`remote_path`), архив `C:\Users\Public\oc-release.tar.gz`. Скрипты плана: `C:/Users/Савелий/.cache/opencode/npm/git-superpowers-0958a5557860/1797858972216/node_modules/superpowers/skills/executing-plans/scripts` (`task-start`, `task-done`), bash — `C:\Program Files\Git\bin\bash.exe`.
