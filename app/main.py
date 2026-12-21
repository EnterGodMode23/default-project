import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app import api, db
from app.errors import AppError

MAX_BODY_BYTES = 1_000_000


def _error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def create_app(db_path: str | None = None) -> FastAPI:
    path = db_path or os.environ.get("MEMORY_DB") or db.DEFAULT_DB_PATH
    db.init_db(path)

    app = FastAPI(title="memory")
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
    return app
