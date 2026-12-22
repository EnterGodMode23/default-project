import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from mcp.server.transport_security import TransportSecuritySettings

from app import api, auth, db
from app.errors import AppError
from app.mcp_server import build_mcp

MAX_BODY_BYTES = 1_000_000


def _error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def create_app(db_path: str | None = None) -> FastAPI:
    path = db_path or os.environ.get("MEMORY_DB") or db.DEFAULT_DB_PATH
    db.init_db(path)
    mcp = build_mcp(path)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with mcp.session_manager.run():
            yield

    app = FastAPI(title="memory", lifespan=lifespan)
    app.state.db_path = path

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        return _error_response(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        errors = exc.errors()
        first = errors[0] if errors else {}
        loc = ".".join(str(part) for part in first.get("loc", ()))
        message = str(first.get("msg", "invalid request"))
        if loc:
            message = f"{loc}: {message}"
        return _error_response(422, "validation_error", message)

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception):
        return _error_response(500, "internal_error", "internal server error")

    @app.middleware("http")
    async def require_mcp_auth(request: Request, call_next):
        if request.url.path == "/mcp":
            try:
                with db.open_db(path) as conn:
                    auth.authenticate(conn, request.headers.get("authorization"))
            except AppError as e:
                return _error_response(e.status, e.code, e.message)
        return await call_next(request)

    @app.middleware("http")
    async def limit_body_size(request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                too_big = int(content_length) > MAX_BODY_BYTES
            except ValueError:
                too_big = False
            if too_big:
                return _error_response(
                    413,
                    "payload_too_large",
                    f"request body must be at most {MAX_BODY_BYTES} bytes",
                )
        return await call_next(request)

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    app.include_router(api.router)
    # DNS-rebinding protection is off on purpose: auth is Bearer-only and Caddy terminates TLS;
    # the protection rejects the public Host header with 421.
    app.mount(
        "/",
        mcp.streamable_http_app(
            streamable_http_path="/mcp",
            stateless_http=True,
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        ),
    )
    return app
