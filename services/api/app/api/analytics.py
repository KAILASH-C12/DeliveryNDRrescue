from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_operator
from app.services.analytics_service import (
    compute_analytics_breakdowns,
    compute_monitoring_metrics,
    compute_overview_metrics,
)

router = APIRouter(prefix="/api", tags=["analytics"])


def _parse_iso(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    except ValueError:
        return None


@router.get("/overview")
def get_overview(
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    brand_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    return compute_overview_metrics(db, start_date=_parse_iso(start_date), end_date=_parse_iso(end_date), brand_id=brand_id)


@router.get("/analytics")
def get_analytics(
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    return compute_analytics_breakdowns(db)


@router.get("/monitoring")
def get_monitoring(
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    return compute_monitoring_metrics(db)
