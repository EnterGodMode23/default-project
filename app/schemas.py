from pydantic import BaseModel, ConfigDict


class MemoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    area: str
    type: str
    source: str | None = None


class MemoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str | None = None
    area: str | None = None
    type: str | None = None


class EventCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: str
    type: str
    data: dict
    occurred_at: str | None = None
    idempotency_key: str | None = None
