import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.pipeline.usage import column_usage


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Dataset(Base):
    __tablename__ = "datasets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(512), nullable=False)
    cleaned_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    niches: Mapped[list[str]] = mapped_column(ARRAY(String(50)), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    col_count: Mapped[int] = mapped_column(Integer, nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class DatasetProfile(Base):
    __tablename__ = "dataset_profiles"

    dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("datasets.id", ondelete="CASCADE"), primary_key=True
    )
    columns: Mapped[dict] = mapped_column(JSONB, nullable=False)
    role_overrides: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    capabilities: Mapped[dict] = mapped_column(JSONB, nullable=False)


def effective_columns(profile: DatasetProfile) -> dict:
    """Profile columns with user role overrides applied. The only place overrides take effect."""
    result = {}
    for name, info in profile.columns.items():
        overrides = profile.role_overrides or {}
        col = (
            {**info, "role": overrides[name], "confidence": 1.0, "source": "user"}
            if name in overrides
            else dict(info)
        )
        col["usage"] = column_usage(col["type"], col["role"])  # derived, so profiles stored without it still work
        result[name] = col
    return result
