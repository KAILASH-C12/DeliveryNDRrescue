import logging
import threading
import time
from typing import Dict, List, Tuple

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.orchestrator import ConversationOrchestrator
from app.core.config import get_settings
from app.core.database import get_db
from app.integrations.tms_client import DelliveryTMSClient, TMSClientError, TMSError
from app.models.entities import Conversation, Shipment
from app.services.event_bus import event_bus
from app.services.ingestion_service import upsert_ndr_event

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/eval", tags=["evaluation"])

# Volatile, in-memory-only map of conversation_id -> (tms_api_key, expires_at).
# NEVER persisted to DB, NEVER logged, NEVER returned in any API response.
_eval_key_lock = threading.Lock()
_eval_key_store: Dict[str, Tuple[str, float]] = {}
_EVAL_KEY_TTL_SECONDS = 3600.0


def _store_eval_key(conv_id: str, api_key: str) -> None:
    now = time.monotonic()
    with _eval_key_lock:
        # Evict expired entries
        expired = [k for k, (_, exp) in _eval_key_store.items() if exp < now]
        for k in expired:
            _eval_key_store.pop(k, None)
        _eval_key_store[conv_id] = (api_key, now + _EVAL_KEY_TTL_SECONDS)


def _get_eval_key(conv_id: str) -> str:
    with _eval_key_lock:
        entry = _eval_key_store.get(conv_id)
        if not entry:
            return get_settings().tms_api_key
        key, exp = entry
        if exp < time.monotonic():
            _eval_key_store.pop(conv_id, None)
            return get_settings().tms_api_key
        return key


def _ensure_eval_enabled() -> None:
    if not get_settings().enable_eval_endpoints:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation endpoints are disabled.")


class StartEvalConversationRequest(BaseModel):
    awb: str = Field(..., min_length=1, max_length=64)
    tms_api_key: str = Field(..., min_length=1)


class EvalMessageItem(BaseModel):
    text: str


class StartEvalConversationResponse(BaseModel):
    conversation_id: str
    messages: List[EvalMessageItem]


class SendEvalMessageRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)


class SendEvalMessageResponse(BaseModel):
    messages: List[EvalMessageItem]


@router.post("/conversations", response_model=StartEvalConversationResponse)
def start_eval_conversation(
    body: StartEvalConversationRequest,
    db: Session = Depends(get_db),
) -> StartEvalConversationResponse:
    """EXACT EVALUATION CONTRACT: Fetch real NDR + shipment from TMS using provided key, create conversation, return opening reply."""
    _ensure_eval_enabled()
    client = DelliveryTMSClient(api_key=body.tms_api_key)

    try:
        ndr_resp = client.get_ndr_by_awb(body.awb)
    except TMSClientError as exc:
        raise HTTPException(status_code=exc.status_code or 400, detail=f"TMS NDR lookup failed: {exc}") from exc
    except TMSError as exc:
        raise HTTPException(status_code=502, detail=f"TMS unavailable during NDR lookup: {exc}") from exc

    items = ndr_resp.get("data") or ndr_resp.get("items") or ([] if not ndr_resp.get("awb") else [ndr_resp])
    ndr_item = next((i for i in items if str(i.get("awb", "")).upper() == body.awb.upper()), None)
    if ndr_item is None and items:
        ndr_item = items[0]
    if ndr_item is None:
        raise HTTPException(status_code=404, detail=f"No NDR found in TMS for AWB {body.awb}")

    try:
        ship_resp = client.get_shipment(body.awb)
    except TMSError:
        ship_resp = None

    shipment, _, _ = upsert_ndr_event(db, ndr_item, shipment_payload=ship_resp)
    db.commit()

    conv = db.scalar(
        select(Conversation)
        .where(Conversation.shipment_id == shipment.id)
        .order_by(Conversation.started_at.desc())
    )
    if conv is None:
        conv = Conversation(
            shipment_id=shipment.id,
            status="active",
            language=shipment.language or "en",
            current_state="INITIATED",
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)

    _store_eval_key(conv.id, body.tms_api_key)

    orchestrator = ConversationOrchestrator()
    if not conv.messages:
        opening = orchestrator.start_conversation(db, shipment, conv)
    else:
        opening = [m.message_text for m in conv.messages if m.sender_type == "ai"][:1]

    event_bus.publish_nowait("conversation.started", {"conversation_id": conv.id, "awb": shipment.awb})
    return StartEvalConversationResponse(
        conversation_id=conv.id,
        messages=[EvalMessageItem(text=t) for t in opening],
    )


@router.post("/conversations/{conversation_id}/messages", response_model=SendEvalMessageResponse)
def send_eval_message(
    conversation_id: str,
    body: SendEvalMessageRequest,
    db: Session = Depends(get_db),
) -> SendEvalMessageResponse:
    """EXACT EVALUATION CONTRACT: Advance conversation, validate, execute+reconcile TMS write before returning."""
    _ensure_eval_enabled()
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail=f"Conversation {conversation_id} not found")
    shipment = db.get(Shipment, conv.shipment_id)
    if shipment is None:
        raise HTTPException(status_code=404, detail="Associated shipment not found")

    api_key = _get_eval_key(conv.id)
    client = DelliveryTMSClient(api_key=api_key) if api_key else None

    orchestrator = ConversationOrchestrator()
    replies = orchestrator.handle_customer_message(
        db=db,
        shipment=shipment,
        conv=conv,
        text=body.text,
        tms_client=client,
    )
    event_bus.publish_nowait(
        "conversation.updated",
        {"conversation_id": conv.id, "awb": shipment.awb, "state": conv.current_state},
    )
    return SendEvalMessageResponse(messages=[EvalMessageItem(text=t) for t in replies])
