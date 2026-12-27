from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.agents.orchestrator import ConversationOrchestrator
from app.agents.state_machine import ConversationState
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_operator, mask_phone_display
from app.core.time_utils import utcnow
from app.integrations.tms_client import DelliveryTMSClient
from app.models.entities import (
    AgentAssignment,
    Brand,
    Conversation,
    Message,
    Outcome,
    Shipment,
    TimelineEvent,
    TMSOperation,
)
from app.services.event_bus import event_bus

router = APIRouter(prefix="/api", tags=["conversations"])


class StartConversationBody(BaseModel):
    awb: str = Field(..., min_length=1)


class TakeoverBody(BaseModel):
    agent_id: str = Field(default="ops-agent-1")
    agent_name: str = Field(default="Gurugram Ops Lead")


class ManualMessageBody(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    operator_name: str = Field(default="Gurugram Ops Lead")


class CustomerChatMessageBody(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    client_message_id: Optional[str] = None


def _serialize_conversation_summary(db: Session, c: Conversation) -> Dict[str, Any]:
    s = db.get(Shipment, c.shipment_id)
    brand_name = "Unknown"
    if s and s.brand_id:
        b = db.get(Brand, s.brand_id)
        brand_name = b.name if b else "Unknown"
    last_msg = c.messages[-1].message_text if c.messages else ""
    return {
        "id": c.id,
        "shipment_id": c.shipment_id,
        "awb": s.awb if s else "",
        "customer_name": s.customer_name if s else "Customer",
        "brand": brand_name,
        "ndr_reason": s.ndr_reason if s else "",
        "language": c.language,
        "status": c.status,
        "current_state": c.current_state,
        "human_takeover": c.human_takeover,
        "opt_out": c.opt_out,
        "unread_count": c.unread_count,
        "assigned_agent_id": c.assigned_agent_id,
        "last_message_preview": last_msg[:120],
        "last_message_at": c.last_message_at.isoformat(),
        "started_at": c.started_at.isoformat(),
        "closed_at": c.closed_at.isoformat() if c.closed_at else None,
    }


def _serialize_conversation_detail(db: Session, c: Conversation) -> Dict[str, Any]:
    s = db.get(Shipment, c.shipment_id)
    brand_name = "Unknown"
    if s and s.brand_id:
        b = db.get(Brand, s.brand_id)
        brand_name = b.name if b else "Unknown"
    outcomes = db.scalars(
        select(Outcome).where(Outcome.conversation_id == c.id).order_by(desc(Outcome.created_at))
    ).all()
    ops = db.scalars(
        select(TMSOperation).where(TMSOperation.shipment_id == c.shipment_id).order_by(desc(TMSOperation.created_at))
    ).all()
    timeline = db.scalars(
        select(TimelineEvent).where(TimelineEvent.shipment_id == c.shipment_id).order_by(TimelineEvent.timestamp.asc())
    ).all()

    return {
        **_serialize_conversation_summary(db, c),
        "reminder_sent_at": c.reminder_sent_at.isoformat() if c.reminder_sent_at else None,
        "shipment": {
            "id": s.id,
            "awb": s.awb,
            "brand": brand_name,
            "customer_name": s.customer_name,
            "customer_phone_masked": mask_phone_display(s.customer_phone_encrypted),
            "address": s.address,
            "city": s.city,
            "pincode": s.pincode,
            "payment_mode": s.payment_mode,
            "cod_amount": s.cod_amount,
            "product_summary": s.product_summary,
            "shipment_status": s.shipment_status,
            "ndr_reason": s.ndr_reason,
        } if s else None,
        "messages": [
            {
                "id": m.id,
                "sender_type": m.sender_type,
                "message_text": m.message_text,
                "detected_language": m.detected_language,
                "intent": m.intent,
                "delivery_status": m.delivery_status,
                "metadata": m.msg_metadata,
                "created_at": m.created_at.isoformat(),
            }
            for m in c.messages
        ],
        "outcomes": [
            {
                "id": o.id,
                "outcome_type": o.outcome_type,
                "structured_payload": o.structured_payload,
                "customer_confirmed": o.customer_confirmed,
                "validation_status": o.validation_status,
                "tms_sync_status": o.tms_sync_status,
                "confidence": o.confidence,
                "created_at": o.created_at.isoformat(),
            }
            for o in outcomes
        ],
        "tms_operations": [
            {
                "id": o.id,
                "operation_type": o.operation_type,
                "idempotency_key": o.idempotency_key,
                "status": o.status,
                "attempts": o.attempts,
                "last_error": o.last_error,
                "created_at": o.created_at.isoformat(),
                "completed_at": o.completed_at.isoformat() if o.completed_at else None,
            }
            for o in ops
        ],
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
    }


@router.get("/conversations")
def list_conversations(
    status: Optional[str] = None,
    language: Optional[str] = None,
    human_takeover: Optional[bool] = None,
    search: Optional[str] = None,
    limit: int = Query(default=60, ge=1, le=200),
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    q = select(Conversation).order_by(desc(Conversation.last_message_at)).limit(limit)
    if status:
        q = q.where(Conversation.status == status)
    if language:
        q = q.where(Conversation.language == language)
    if human_takeover is not None:
        q = q.where(Conversation.human_takeover.is_(human_takeover))
    convs = db.scalars(q).all()
    items = [_serialize_conversation_summary(db, c) for c in convs]
    if search:
        s_low = search.strip().lower()
        items = [i for i in items if s_low in i["awb"].lower() or s_low in i["customer_name"].lower() or s_low in i["brand"].lower()]
    return {"items": items, "total": len(items)}


@router.post("/conversations")
def create_or_open_conversation(
    body: StartConversationBody,
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    shipment = db.scalar(select(Shipment).where(Shipment.awb == body.awb))
    if not shipment:
        raise HTTPException(status_code=404, detail=f"Shipment {body.awb} not found")
    conv = db.scalar(
        select(Conversation).where(Conversation.shipment_id == shipment.id).order_by(desc(Conversation.started_at))
    )
    if not conv:
        conv = Conversation(
            shipment_id=shipment.id,
            status="active",
            language=shipment.language or "en",
            current_state=ConversationState.INITIATED.value,
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
        ConversationOrchestrator().start_conversation(db, shipment, conv)
    event_bus.publish_nowait("conversation.started", {"conversation_id": conv.id, "awb": shipment.awb})
    return _serialize_conversation_detail(db, conv)


@router.get("/conversations/{conversation_id}")
def get_conversation_detail(
    conversation_id: str,
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    c = db.get(Conversation, conversation_id)
    if not c:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if c.unread_count:
        c.unread_count = 0
        db.commit()
    return _serialize_conversation_detail(db, c)


@router.post("/conversations/{conversation_id}/takeover")
def takeover_conversation(
    conversation_id: str,
    body: TakeoverBody,
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    c = db.get(Conversation, conversation_id)
    if not c:
        raise HTTPException(status_code=404, detail="Conversation not found")
    c.human_takeover = True
    c.assigned_agent_id = body.agent_id
    if c.status == "active":
        c.status = "handoff"
    if c.current_state not in (ConversationState.OPTED_OUT.value, ConversationState.CLOSED.value):
        c.current_state = ConversationState.HUMAN_HANDOFF.value
    c.reminder_scheduled_for = None
    c.version += 1
    db.add(AgentAssignment(conversation_id=c.id, agent_id=body.agent_id, agent_name=body.agent_name))
    db.add(
        TimelineEvent(
            shipment_id=c.shipment_id,
            conversation_id=c.id,
            event_type="human_takeover",
            description=f"{body.agent_name} took over the conversation. AI automation paused.",
            verification_tier="backend_validated",
            actor=body.agent_id,
        )
    )
    db.commit()
    event_bus.publish_nowait("conversation.takeover", {"conversation_id": c.id, "agent_id": body.agent_id})
    return _serialize_conversation_detail(db, c)


@router.post("/conversations/{conversation_id}/resume")
def resume_automation(
    conversation_id: str,
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    c = db.get(Conversation, conversation_id)
    if not c:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if c.opt_out or c.current_state == ConversationState.OPTED_OUT.value:
        raise HTTPException(status_code=400, detail="Cannot resume automation for an opted-out customer.")
    c.human_takeover = False
    c.status = "active"
    c.current_state = ConversationState.AWAITING_CUSTOMER.value
    c.version += 1
    db.add(
        TimelineEvent(
            shipment_id=c.shipment_id,
            conversation_id=c.id,
            event_type="automation_resumed",
            description="Operator resumed AI automation.",
            verification_tier="backend_validated",
            actor="operator",
        )
    )
    db.commit()
    event_bus.publish_nowait("conversation.resumed", {"conversation_id": c.id})
    return _serialize_conversation_detail(db, c)


@router.post("/conversations/{conversation_id}/reply")
def send_manual_reply(
    conversation_id: str,
    body: ManualMessageBody,
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    c = db.get(Conversation, conversation_id)
    if not c:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if c.opt_out:
        raise HTTPException(status_code=400, detail="Customer opted out (STOP); messaging blocked.")
    c.human_takeover = True
    c.reminder_scheduled_for = None
    c.last_message_at = utcnow()
    c.version += 1
    db.add(
        Message(
            conversation_id=c.id,
            sender_type="human",
            message_text=body.text,
            detected_language=c.language,
            intent="manual_reply",
            delivery_status="sent",
            msg_metadata={"operator_name": body.operator_name},
        )
    )
    db.add(
        TimelineEvent(
            shipment_id=c.shipment_id,
            conversation_id=c.id,
            event_type="message_sent",
            description=f"Operator ({body.operator_name}) sent a manual reply.",
            verification_tier="system",
            actor=body.operator_name,
        )
    )
    db.commit()
    event_bus.publish_nowait("conversation.updated", {"conversation_id": c.id})
    return _serialize_conversation_detail(db, c)


@router.post("/conversations/{conversation_id}/close")
def close_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    _op: Dict[str, Any] = Depends(get_current_operator),
) -> Dict[str, Any]:
    c = db.get(Conversation, conversation_id)
    if not c:
        raise HTTPException(status_code=404, detail="Conversation not found")
    c.status = "closed"
    c.current_state = ConversationState.CLOSED.value
    c.closed_at = utcnow()
    c.reminder_scheduled_for = None
    c.version += 1
    db.add(
        TimelineEvent(
            shipment_id=c.shipment_id,
            conversation_id=c.id,
            event_type="conversation_closed",
            description="Conversation closed by operator.",
            verification_tier="backend_validated",
            actor="operator",
        )
    )
    db.commit()
    event_bus.publish_nowait("conversation.closed", {"conversation_id": c.id})
    return _serialize_conversation_detail(db, c)


# ── Public customer-facing WhatsApp-style web chat endpoints ─────────────────
@router.get("/chat/{conversation_id}")
def get_public_chat(conversation_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    c = db.get(Conversation, conversation_id)
    if not c:
        raise HTTPException(status_code=404, detail="Chat session not found")
    s = db.get(Shipment, c.shipment_id)
    brand_name = "Dellivery"
    if s and s.brand_id:
        b = db.get(Brand, s.brand_id)
        brand_name = b.name if b else "Dellivery"
    return {
        "conversation_id": c.id,
        "brand": brand_name,
        "awb": s.awb if s else "",
        "customer_name": s.customer_name if s else "Customer",
        "ndr_reason": s.ndr_reason if s else "",
        "language": c.language,
        "status": c.status,
        "current_state": c.current_state,
        "opt_out": c.opt_out,
        "human_takeover": c.human_takeover,
        "messages": [
            {
                "id": m.id,
                "sender_type": m.sender_type,
                "message_text": m.message_text,
                "delivery_status": m.delivery_status,
                "created_at": m.created_at.isoformat(),
            }
            for m in c.messages
        ],
    }


@router.post("/chat/{conversation_id}/messages")
def send_public_chat_message(
    conversation_id: str,
    body: CustomerChatMessageBody,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    c = db.get(Conversation, conversation_id)
    if not c:
        raise HTTPException(status_code=404, detail="Chat session not found")
    s = db.get(Shipment, c.shipment_id)
    if not s:
        raise HTTPException(status_code=404, detail="Shipment not found")

    settings = get_settings()
    client = DelliveryTMSClient(api_key=settings.tms_api_key) if settings.tms_api_key else None
    replies = ConversationOrchestrator().handle_customer_message(
        db=db,
        shipment=s,
        conv=c,
        text=body.text,
        tms_client=client,
        client_message_id=body.client_message_id,
    )
    event_bus.publish_nowait("conversation.updated", {"conversation_id": c.id, "awb": s.awb})
    return {
        "conversation_id": c.id,
        "replies": [{"text": r} for r in replies],
        "status": c.status,
        "current_state": c.current_state,
        "opt_out": c.opt_out,
        "human_takeover": c.human_takeover,
    }
