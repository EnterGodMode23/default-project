from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from app import auth, db, service
from app.errors import AppError

INSTRUCTIONS = (
    "Personal memory and project events storage. "
    "Search memory before saving to avoid duplicates, and save only when the user explicitly asks to remember something. "
    "Never store passwords, tokens or other secrets. Notes from the phone arrive in area 'inbox'."
)


def build_mcp(db_path: str) -> MCPServer:
    mcp = MCPServer("memory", instructions=INSTRUCTIONS)

    def call(ctx: Context, fn):
        headers = ctx.headers or {}
        try:
            with db.open_db(db_path) as conn:
                client = auth.authenticate(conn, headers.get("authorization"))
                return fn(conn, client)
        except AppError as e:
            raise ToolError(f"{e.code}: {e.message}") from e

    @mcp.tool()
    def save_memory(
        ctx: Context,
        text: str,
        area: str,
        type: str,
        source: str | None = None,
    ) -> dict:
        """Save a memory record (fact, decision or note) into an area."""
        return call(
            ctx,
            lambda conn, client: service.save_memory(
                conn, client, text=text, area=area, type=type, source=source
            ),
        )

    @mcp.tool()
    def search_memory(
        ctx: Context,
        q: str | None = None,
        area: str | None = None,
        type: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> dict:
        """Search memories by literal substring q, area and type; newest first when q is empty."""
        return call(
            ctx,
            lambda conn, client: service.search_memory(
                conn, client, q=q, area=area, type=type, limit=limit, offset=offset
            ),
        )

    @mcp.tool()
    def update_memory(
        ctx: Context,
        id: int,
        text: str | None = None,
        area: str | None = None,
        type: str | None = None,
    ) -> dict:
        """Update text, area or type of an existing memory record."""
        return call(
            ctx,
            lambda conn, client: service.update_memory(
                conn, client, id, text=text, area=area, type=type
            ),
        )

    @mcp.tool()
    def add_event(
        ctx: Context,
        project: str,
        type: str,
        data: dict,
        occurred_at: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict:
        """Add a project event; repeating the same idempotency_key in a project returns the first event."""
        event, _created = call(
            ctx,
            lambda conn, client: service.add_event(
                conn,
                client,
                project=project,
                type=type,
                data=data,
                occurred_at=occurred_at,
                idempotency_key=idempotency_key,
            ),
        )
        return event

    @mcp.tool()
    def get_events(
        ctx: Context,
        project: str,
        type: str | None = None,
        from_: Annotated[str | None, Field(alias="from")] = None,
        to: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> dict:
        """Get project events in chronological order; from is inclusive, to is exclusive."""
        return call(
            ctx,
            lambda conn, client: service.get_events(
                conn,
                client,
                project=project,
                type=type,
                from_=from_,
                to=to,
                limit=limit,
                offset=offset,
            ),
        )

    return mcp
