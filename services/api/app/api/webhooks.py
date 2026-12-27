import hashlib
import hmac
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.services.event_bus import event_bus
from app.services.ingestion_service import upsert_ndr_event

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@router.post("/tms")
async def receive_tms_webhook(
    request: Request,
    x_webhook_signature: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Receive ndr.created webhook events from Dellivery TMS (always paired with polling)."""
    raw_body = await request.body()
    settings = get_settings()
    if settings.webhook_secret:
        expected = hmac.new(settings.webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        if not x_webhook_signature or not hmac.compare_digest(expected, x_webhook_signature.strip()):
            raise HTTPException(status_code=401, detail="Invalid webhook signature")

    payload = await request.json()
    event_data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    try:
        shipment, ev, is_new = upsert_ndr_event(db, event_data)
        db.commit()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if is_new:
        event_bus.publish_nowait("ndr.created", {"awb": shipment.awb, "ndr_id": ev.external_event_id})
    return {"accepted": True, "deduplicated": not is_new, "awb": shipment.awb, "ndr_id": ev.external_event_id}
