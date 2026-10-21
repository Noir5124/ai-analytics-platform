import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.core.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TrainedModel(Base):
    __tablename__ = "trained_models"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # supervised | forecast
    target: Mapped[str] = mapped_column(String(255), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(50), nullable=False)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False)
    feature_schema: Mapped[dict] = mapped_column(JSONB, nullable=False)
    model_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class WhatIfScenario(Base):
    __tablename__ = "whatif_scenarios"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    inputs: Mapped[dict] = mapped_column(JSONB, nullable=False)
    outputs: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


def save_model(
    db: Session, run_id: uuid.UUID, *, kind: str, target: str, algorithm: str, metrics: dict,
    feature_schema: dict, model_path: str | None = None,
) -> TrainedModel:
    """Record a trained model for a run (the caller commits)."""
    model = TrainedModel(
        run_id=run_id, kind=kind, target=target, algorithm=algorithm, metrics=metrics,
        feature_schema=feature_schema, model_path=model_path,
    )
    db.add(model)
    db.flush()
    return model


def get_run_model(db: Session, run_id: uuid.UUID, kind: str) -> TrainedModel | None:
    return db.scalar(
        select(TrainedModel).where(TrainedModel.run_id == run_id, TrainedModel.kind == kind)
        .order_by(TrainedModel.created_at.desc()).limit(1)
    )
