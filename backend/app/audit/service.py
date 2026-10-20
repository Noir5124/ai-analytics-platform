import uuid

from sqlalchemy.orm import Session

from app.audit.models import AuditLog


def record_audit(
    db: Session, action: str, user_id: uuid.UUID | None, ip: str | None, metadata: dict | None = None
) -> None:
    db.add(AuditLog(action=action, user_id=user_id, ip=ip, metadata_=metadata))
