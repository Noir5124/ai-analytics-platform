from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StatusOut(BaseModel):
    configured: bool
    provider: str | None = None
    model: str | None = None
    reason: str | None = None


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    provider: str
    created_at: datetime


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class CitationOut(BaseModel):
    id: str
    label: str
    tab: str


class MessageOut(BaseModel):
    id: UUID
    role: str
    content: str
    citations: list[CitationOut]
    unverified: list[str]
    created_at: datetime

    @classmethod
    def from_row(cls, row) -> "MessageOut":
        return cls(
            id=row.id, role=row.role, content=row.content, created_at=row.created_at,
            citations=row.citations or [], unverified=(row.verification or {}).get("unverified", []),
        )
