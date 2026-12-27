from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_operator
from app.models.entities import AuditLog, Brand

router = APIRouter(prefix="/api/brands", tags=["brands"])


class BrandUpdateBody(BaseModel):
    communication_tone: Optional[str] = Field(default=None, max_length=50)
    supported_languages: Optional[List[str]] = None
    allowed_actions: Optional[List[str]] = None
    reminder_delay_minutes: Optional[int] = Field(default=None, ge=5, le=1440)
    rto_cost_inr: Optional[float] = Field(default=None, ge=50, le=1000)
    escalation_rules: Optional[Dict[str, Any]] = None


@router.get("")
def list_brands(
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    brands = db.scalars(select(Brand).order_by(Brand.name.asc())).all()
    return {
        "items": [
            {
                "id": b.id,
                "name": b.name,
                "communication_tone": b.communication_tone,
                "supported_languages": b.supported_languages,
                "allowed_actions": b.allowed_actions,
                "reminder_delay_minutes": b.reminder_delay_minutes,
                "rto_cost_inr": b.rto_cost_inr,
                "escalation_rules": b.escalation_rules,
                "created_at": b.created_at.isoformat(),
            }
            for b in brands
        ]
    }


@router.patch("/{brand_id}")
def update_brand(
    brand_id: str,
    body: BrandUpdateBody,
    db: Session = Depends(get_db),
    op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    b = db.get(Brand, brand_id)
    if not b:
        raise HTTPException(status_code=404, detail="Brand not found")
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(b, k, v)
    db.add(
        AuditLog(
            actor=str(op.get("sub", "operator")),
            action="brand.updated",
            target_type="brand",
            target_id=b.id,
            details=changes,
        )
    )
    db.commit()
    db.refresh(b)
    return {
        "id": b.id,
        "name": b.name,
        "communication_tone": b.communication_tone,
        "supported_languages": b.supported_languages,
        "allowed_actions": b.allowed_actions,
        "reminder_delay_minutes": b.reminder_delay_minutes,
        "rto_cost_inr": b.rto_cost_inr,
        "escalation_rules": b.escalation_rules,
    }
