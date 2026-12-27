from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.agents.orchestrator import ConversationOrchestrator
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_operator, mask_phone_display
from app.integrations.tms_client import DelliveryTMSClient, TMSError
from app.models.entities import (
    Brand,
    Conversation,
    Outcome,
    Shipment,
    TimelineEvent,
    TMSOperation,
)
from app.services.event_bus import event_bus
from app.services.ingestion_service import sync_ndrs_from_tms, upsert_ndr_event

router = APIRouter(prefix="/api", tags=["ndr"])


class SyncRequest(BaseModel):
    max_pages: int = Field(default=2, ge=1, le=40)
    status: str = Field(default="open", pattern="^(open|closed)$")


class CreateSandboxNDRRequest(BaseModel):
    reason_code: str = Field(default="CUSTOMER_NOT_REACHABLE")
    language: str = Field(default="en")
    customer_name: str = Field(default="Pilot Test Customer")
    start_conversation: bool = Field(default=True)


@router.get("/ndrs")
def list_ndrs(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=25, ge=1, le=100),
    search: Optional[str] = None,
    reason: Optional[str] = None,
    language: Optional[str] = None,
    brand_id: Optional[str] = None,
    status: Optional[str] = None,
    outcome: Optional[str] = None,
    human_takeover: Optional[bool] = None,
    pending_writeback: Optional[bool] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    q = select(Shipment).order_by(desc(Shipment.updated_at))
    if search:
        like = f"%{search.strip()}%"
        q = q.where(or_(Shipment.awb.ilike(like), Shipment.customer_name.ilike(like), Shipment.pincode.ilike(like), Shipment.city.ilike(like)))
    if reason:
        q = q.where(Shipment.ndr_reason == reason.upper())
    if language:
        q = q.where(Shipment.language == language.lower())
    if brand_id:
        q = q.where(Shipment.brand_id == brand_id)
    if date_from:
        q = q.where(func.substr(Shipment.created_at, 1, 10) >= date_from)
    if date_to:
        q = q.where(func.substr(Shipment.created_at, 1, 10) <= date_to)

    all_ships = db.scalars(q).all()
    brands = {b.id: b.name for b in db.scalars(select(Brand)).all()}

    rows: List[Dict[str, Any]] = []
    for s in all_ships:
        latest_conv = db.scalar(
            select(Conversation).where(Conversation.shipment_id == s.id).order_by(desc(Conversation.last_message_at))
        )
        latest_out = db.scalar(
            select(Outcome).where(Outcome.shipment_id == s.id).order_by(desc(Outcome.created_at))
        )
        latest_op = db.scalar(
            select(TMSOperation).where(TMSOperation.shipment_id == s.id).order_by(desc(TMSOperation.created_at))
        )

        conv_status = latest_conv.status if latest_conv else "uncontacted"
        out_type = latest_out.outcome_type if latest_out else None
        tms_sync = latest_op.status if latest_op else (latest_out.tms_sync_status if latest_out else "none")
        is_pending = tms_sync in ("pending", "in_progress", "reconciling")

        if status and conv_status != status:
            continue
        if outcome and out_type != outcome:
            continue
        if human_takeover is not None and bool(latest_conv and latest_conv.human_takeover) != human_takeover:
            continue
        if pending_writeback is not None and is_pending != pending_writeback:
            continue

        rows.append(
            {
                "shipment_id": s.id,
                "awb": s.awb,
                "customer_name": s.customer_name,
                "customer_phone_masked": mask_phone_display(s.customer_phone_encrypted),
                "brand_id": s.brand_id,
                "brand": brands.get(s.brand_id or "", "Unknown"),
                "city": s.city,
                "pincode": s.pincode,
                "cod_amount": s.cod_amount,
                "payment_mode": s.payment_mode,
                "ndr_reason": s.ndr_reason,
                "language": latest_conv.language if latest_conv else s.language,
                "conversation_id": latest_conv.id if latest_conv else None,
                "conversation_status": conv_status,
                "current_state": latest_conv.current_state if latest_conv else "NONE",
                "human_takeover": bool(latest_conv and latest_conv.human_takeover),
                "opt_out": bool(latest_conv and latest_conv.opt_out),
                "outcome": out_type,
                "tms_sync_status": tms_sync,
                "assigned_agent_id": latest_conv.assigned_agent_id if latest_conv else None,
                "last_activity": (latest_conv.last_message_at if latest_conv else s.updated_at).isoformat(),
            }
        )

    total = len(rows)
    start = (page - 1) * per_page
    end = start + per_page
    return {
        "items": rows[start:end],
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": (total + per_page - 1) // per_page if per_page else 0,
    }


@router.get("/shipments/{awb}")
def get_shipment_detail(
    awb: str,
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    s = db.scalar(select(Shipment).where(Shipment.awb == awb))
    if not s:
        raise HTTPException(status_code=404, detail=f"Shipment {awb} not found")
    brand = db.get(Brand, s.brand_id) if s.brand_id else None
    timeline = db.scalars(
        select(TimelineEvent).where(TimelineEvent.shipment_id == s.id).order_by(TimelineEvent.timestamp.asc())
    ).all()
    ops = db.scalars(
        select(TMSOperation).where(TMSOperation.shipment_id == s.id).order_by(desc(TMSOperation.created_at))
    ).all()
    outs = db.scalars(
        select(Outcome).where(Outcome.shipment_id == s.id).order_by(desc(Outcome.created_at))
    ).all()
    return {
        "id": s.id,
        "awb": s.awb,
        "brand": brand.name if brand else "Unknown",
        "customer_name": s.customer_name,
        "customer_phone_masked": mask_phone_display(s.customer_phone_encrypted),
        "address": s.address,
        "city": s.city,
        "pincode": s.pincode,
        "shipment_status": s.shipment_status,
        "payment_mode": s.payment_mode,
        "cod_amount": s.cod_amount,
        "product_summary": s.product_summary,
        "ndr_reason": s.ndr_reason,
        "language": s.language,
        "timeline": [
            {
                "id": t.id,
                "event_type": t.event_type,
                "description": t.description,
                "verification_tier": t.verification_tier,
                "actor": t.actor,
                "metadata": t.event_metadata,
                "timestamp": t.timestamp.isoformat(),
            }
            for t in timeline
        ],
        "tms_operations": [
            {
                "id": o.id,
                "operation_type": o.operation_type,
                "idempotency_key": o.idempotency_key,
                "status": o.status,
                "attempts": o.attempts,
                "request_payload": o.request_payload,
                "last_error": o.last_error,
                "created_at": o.created_at.isoformat(),
                "completed_at": o.completed_at.isoformat() if o.completed_at else None,
            }
            for o in ops
        ],
        "outcomes": [
            {
                "id": o.id,
                "outcome_type": o.outcome_type,
                "structured_payload": o.structured_payload,
                "customer_confirmed": o.customer_confirmed,
                "validation_status": o.validation_status,
                "tms_sync_status": o.tms_sync_status,
                "created_at": o.created_at.isoformat(),
            }
            for o in outs
        ],
    }


@router.post("/tms/sync")
def trigger_tms_sync(
    body: SyncRequest,
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    settings = get_settings()
    if not settings.tms_api_key:
        raise HTTPException(status_code=400, detail="TMS_API_KEY is not configured in environment.")
    client = DelliveryTMSClient(api_key=settings.tms_api_key)
    try:
        result = sync_ndrs_from_tms(db, client, status=body.status, max_pages=body.max_pages)
    except TMSError as exc:
        raise HTTPException(status_code=502, detail=f"TMS sync failed: {exc}") from exc
    event_bus.publish_nowait("tms.synced", result)
    return result


@router.post("/tms/sandbox-ndr")
def create_live_sandbox_ndr(
    body: CreateSandboxNDRRequest,
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    settings = get_settings()
    if not settings.tms_api_key:
        raise HTTPException(status_code=400, detail="TMS_API_KEY is not configured in environment.")
    client = DelliveryTMSClient(api_key=settings.tms_api_key)
    try:
        created = client.create_sandbox_ndr(
            reason_code=body.reason_code,
            language=body.language,
            customer_name=body.customer_name,
        )
    except TMSError as exc:
        raise HTTPException(status_code=502, detail=f"Failed to create sandbox NDR: {exc}") from exc

    awb = created.get("awb")
    ship_data = None
    if awb:
        try:
            ship_data = client.get_shipment(awb)
        except TMSError:
            pass
    shipment, _, _ = upsert_ndr_event(db, created, shipment_payload=ship_data)
    db.commit()

    conv_id = None
    if body.start_conversation:
        conv = Conversation(
            shipment_id=shipment.id,
            status="active",
            language=shipment.language or body.language or "en",
            current_state="INITIATED",
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
        ConversationOrchestrator().start_conversation(db, shipment, conv)
        conv_id = conv.id

    event_bus.publish_nowait("ndr.created", {"awb": shipment.awb, "conversation_id": conv_id})
    return {"awb": shipment.awb, "shipment_id": shipment.id, "conversation_id": conv_id, "tms_event": created}
