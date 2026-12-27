import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.metrics import OUTBOX_PENDING_GAUGE
from app.core.security import hash_payload
from app.core.time_utils import utcnow
from app.integrations.tms_client import (
    DelliveryTMSClient,
    TMSAmbiguousWriteError,
    TMSClientError,
    TMSRateLimitError,
)
from app.models.entities import Shipment, TimelineEvent, TMSOperation

logger = logging.getLogger(__name__)


@dataclass
class OutboxResult:
    operation: TMSOperation
    success: bool
    reconciled: bool = False
    already_completed: bool = False
    error: Optional[str] = None


def _matches_timeline_or_state(operation_type: str, payload: Dict[str, Any], shipment_data: Dict[str, Any]) -> bool:
    """Inspect live TMS shipment state + timeline to verify whether an ambiguous write landed."""
    # Support both flat shipment dict and nested {"shipment": {...}, "timeline": [...]}
    ship = shipment_data.get("shipment") if isinstance(shipment_data.get("shipment"), dict) else shipment_data
    timeline = shipment_data.get("timeline") or ship.get("timeline") or []
    status = str(ship.get("status") or ship.get("shipment_status") or "").lower()

    if operation_type == "reattempt":
        target_date = str(payload.get("date", "")).lower()
        target_slot = str(payload.get("slot", "")).lower()
        # Check live Dellivery TMS fields: `next_attempt` as well as `reattempt` / `scheduled_reattempt`
        for field in ("next_attempt", "reattempt", "scheduled_reattempt"):
            reattempt = ship.get(field)
            if isinstance(reattempt, dict):
                if str(reattempt.get("date", "")).lower() == target_date and (
                    not target_slot or str(reattempt.get("slot", "")).lower() == target_slot
                ):
                    return True
            elif isinstance(reattempt, str) and target_date and target_date in reattempt.lower():
                if not target_slot or target_slot in reattempt.lower():
                    return True
        if "reattempt" in status and target_date and target_date in str(ship).lower():
            return True
        # Inspect timeline entries: live TMS uses {at, event, detail}
        for entry in timeline:
            blob = str(entry).lower()
            if "reattempt" in blob and target_date and target_date in blob:
                if not target_slot or target_slot in blob:
                    return True
            if "reattempt_scheduled" in blob and (not target_date or target_date in blob):
                return True
        return False

    if operation_type == "address":
        line1 = str(payload.get("line1", "")).strip().lower()
        pincode = str(payload.get("pincode", "")).strip().lower()
        addr = ship.get("address") or {}
        addr_blob = str(addr).lower()
        if line1 and pincode and line1 in addr_blob and pincode in addr_blob:
            return True
        for entry in timeline:
            blob = str(entry).lower()
            if "address" in blob and (pincode and pincode in blob or (line1 and line1[:15] in blob)):
                return True
        return False

    if operation_type == "payment_mode":
        mode = str(payload.get("mode", "")).lower()
        current_mode = str(ship.get("payment_mode") or ship.get("paymentMode") or "").lower()
        if mode and current_mode == mode:
            return True
        for entry in timeline:
            blob = str(entry).lower()
            if "prepaid" in blob or "payment" in blob:
                if mode in blob:
                    return True
        return False

    if operation_type == "rto":
        if "rto" in status:
            return True
        for entry in timeline:
            blob = str(entry).lower()
            if "rto" in blob:
                return True
        return False

    if operation_type == "opt_out":
        if bool(ship.get("opt_out")) or bool(ship.get("opted_out")) or "opt_out" in status or "opt-out" in status:
            return True
        for entry in timeline:
            blob = str(entry).lower()
            if "opt_out" in blob or "opt-out" in blob or "opted out" in blob:
                return True
        return False

    return False


def _invoke_tms_write(client: DelliveryTMSClient, op: TMSOperation) -> Dict[str, Any]:
    p = op.request_payload or {}
    if op.operation_type == "reattempt":
        return client.schedule_reattempt(
            awb=op.awb,
            date=p["date"],
            slot=p["slot"],
            note=p.get("note", "Customer confirmed delivery slot"),
            idempotency_key=op.idempotency_key,
        )
    if op.operation_type == "address":
        return client.update_address(
            awb=op.awb,
            line1=p["line1"],
            landmark=p.get("landmark", ""),
            city=p["city"],
            pincode=p["pincode"],
            idempotency_key=op.idempotency_key,
        )
    if op.operation_type == "payment_mode":
        return client.update_payment_mode(
            awb=op.awb,
            mode=p.get("mode", "prepaid"),
            idempotency_key=op.idempotency_key,
        )
    if op.operation_type == "rto":
        return client.mark_rto(
            awb=op.awb,
            reason=p.get("reason", "Customer refused delivery"),
            idempotency_key=op.idempotency_key,
        )
    if op.operation_type == "opt_out":
        return client.opt_out(awb=op.awb, idempotency_key=op.idempotency_key)
    raise ValueError(f"Unsupported TMS operation type: {op.operation_type}")


def update_pending_outbox_gauge(db: Session) -> None:
    try:
        count = len(
            db.scalars(
                select(TMSOperation.id).where(TMSOperation.status.in_(["pending", "in_progress", "reconciling"]))
            ).all()
        )
        OUTBOX_PENDING_GAUGE.set(count)
    except Exception:
        pass


def get_or_create_operation(
    db: Session,
    shipment: Shipment,
    operation_type: str,
    payload: Dict[str, Any],
    conversation_id: Optional[str] = None,
) -> TMSOperation:
    """Create or retrieve the persistent outbox record for a logical TMS write."""
    p_hash = hash_payload(payload)
    existing = db.scalar(
        select(TMSOperation).where(
            TMSOperation.awb == shipment.awb,
            TMSOperation.operation_type == operation_type,
            TMSOperation.payload_hash == p_hash,
        )
    )
    if existing:
        return existing

    # Prevent duplicate reattempts for the same confirmed conversation outcome even if `note` changed.
    if operation_type == "reattempt" and conversation_id:
        same_conv = db.scalar(
            select(TMSOperation).where(
                TMSOperation.awb == shipment.awb,
                TMSOperation.operation_type == "reattempt",
                TMSOperation.conversation_id == conversation_id,
                TMSOperation.status.in_(["pending", "in_progress", "reconciling", "completed", "reconciled"]),
            )
        )
        if same_conv:
            same_req = same_conv.request_payload or {}
            if same_req.get("date") == payload.get("date") and same_req.get("slot") == payload.get("slot"):
                return same_conv

    # Deterministic idempotency key derived from logical operation identity.
    idem_key = f"dlv-{operation_type}-{uuid.uuid5(uuid.NAMESPACE_URL, f'{shipment.awb}:{operation_type}:{p_hash}')}"
    op = TMSOperation(
        shipment_id=shipment.id,
        conversation_id=conversation_id,
        awb=shipment.awb,
        operation_type=operation_type,
        idempotency_key=idem_key,
        payload_hash=p_hash,
        request_payload=payload,
        status="pending",
        attempts=0,
    )
    db.add(op)
    db.flush()

    db.add(
        TimelineEvent(
            shipment_id=shipment.id,
            conversation_id=conversation_id,
            event_type="tms_operation_initiated",
            description=f"Queued TMS {operation_type} operation ({op.idempotency_key[:18]}...)",
            verification_tier="backend_validated",
            actor="outbox",
            event_metadata={"operation_id": op.id, "operation_type": operation_type, "idempotency_key": op.idempotency_key},
        )
    )
    db.commit()
    db.refresh(op)
    update_pending_outbox_gauge(db)
    return op


def execute_or_reconcile_operation(
    db: Session,
    client: DelliveryTMSClient,
    shipment: Shipment,
    operation_type: str,
    payload: Dict[str, Any],
    conversation_id: Optional[str] = None,
    max_inline_attempts: int = 3,
) -> OutboxResult:
    """Execute a TMS write with strict outbox durability, idempotency reuse, and lost-response reconciliation."""
    op = get_or_create_operation(db, shipment, operation_type, payload, conversation_id=conversation_id)

    if op.status in ("completed", "reconciled"):
        return OutboxResult(operation=op, success=True, reconciled=(op.status == "reconciled"), already_completed=True)

    # If a previous attempt left status reconciling, check TMS shipment timeline FIRST before retrying!
    if op.status == "reconciling":
        if _try_reconcile(db, client, op):
            update_pending_outbox_gauge(db)
            return OutboxResult(operation=op, success=True, reconciled=True)

    for _ in range(max_inline_attempts):
        if op.attempts >= op.max_attempts:
            break

        op.status = "in_progress"
        op.attempts += 1
        db.commit()

        try:
            resp = _invoke_tms_write(client, op)
            op.status = "completed"
            op.response_payload = resp
            op.last_error = None
            op.completed_at = utcnow()
            op.next_retry_at = None
            _apply_local_shipment_update(shipment, op)
            db.add(
                TimelineEvent(
                    shipment_id=shipment.id,
                    conversation_id=op.conversation_id,
                    event_type="tms_operation_completed",
                    description=f"TMS confirmed {op.operation_type} write-back for {op.awb}.",
                    verification_tier="tms_confirmed",
                    actor="tms_client",
                    event_metadata={
                        "operation_id": op.id,
                        "operation_type": op.operation_type,
                        "idempotency_key": op.idempotency_key,
                        "attempts": op.attempts,
                    },
                )
            )
            db.commit()
            update_pending_outbox_gauge(db)
            return OutboxResult(operation=op, success=True)

        except TMSAmbiguousWriteError as exc:
            # CRITICAL: Lost response / timeout / 5xx on write.
            # NEVER generate a new idempotency key; ALWAYS reconcile against GET /v1/shipments/{awb}.
            op.status = "reconciling"
            op.last_error = str(exc)
            db.commit()
            logger.warning(
                "Ambiguous TMS write response; attempting timeline reconciliation",
                extra={"extra_fields": {"awb": op.awb, "op_id": op.id, "op_type": op.operation_type}},
            )
            if _try_reconcile(db, client, op):
                _apply_local_shipment_update(shipment, op)
                db.commit()
                update_pending_outbox_gauge(db)
                return OutboxResult(operation=op, success=True, reconciled=True)
            # Not confirmed yet -> loop will retry with the EXACT SAME idempotency_key.
            continue

        except TMSRateLimitError as exc:
            op.status = "pending"
            op.last_error = str(exc)
            op.next_retry_at = utcnow() + timedelta(seconds=max(5.0, exc.retry_after))
            db.commit()
            update_pending_outbox_gauge(db)
            return OutboxResult(operation=op, success=False, error=str(exc))

        except TMSClientError as exc:
            op.status = "failed"
            op.last_error = f"{exc} | {exc.response_body}"
            op.next_retry_at = None
            db.add(
                TimelineEvent(
                    shipment_id=shipment.id,
                    conversation_id=op.conversation_id,
                    event_type="tms_operation_failed",
                    description=f"TMS rejected {op.operation_type}: HTTP {exc.status_code}",
                    verification_tier="system",
                    actor="tms_client",
                    event_metadata={"operation_id": op.id, "status_code": exc.status_code},
                )
            )
            db.commit()
            update_pending_outbox_gauge(db)
            return OutboxResult(operation=op, success=False, error=op.last_error)

    # Exhausted inline retries — leave durable outbox record for background worker retry/reconciliation.
    op.status = "reconciling" if op.status == "reconciling" else "pending"
    op.next_retry_at = utcnow() + timedelta(seconds=30 * max(1, op.attempts))
    db.commit()
    update_pending_outbox_gauge(db)
    return OutboxResult(operation=op, success=False, error=op.last_error or "Pending reconciliation/retry")


def _try_reconcile(db: Session, client: DelliveryTMSClient, op: TMSOperation) -> bool:
    """Query live TMS shipment timeline to determine if an ambiguous write succeeded."""
    try:
        ship_data = client.get_shipment(op.awb)
    except Exception as exc:
        logger.warning("Reconciliation lookup failed", extra={"extra_fields": {"awb": op.awb, "error": str(exc)}})
        op.last_error = f"{op.last_error or ''} | reconcile_err: {exc}"
        db.commit()
        return False

    if _matches_timeline_or_state(op.operation_type, op.request_payload or {}, ship_data):
        op.status = "reconciled"
        op.response_payload = {"reconciled_from_shipment": True}
        op.completed_at = utcnow()
        op.next_retry_at = None
        db.add(
            TimelineEvent(
                shipment_id=op.shipment_id,
                conversation_id=op.conversation_id,
                event_type="tms_operation_reconciled",
                description=f"Reconciled {op.operation_type} against live TMS shipment timeline (no duplicate write).",
                verification_tier="tms_confirmed",
                actor="reconciler",
                event_metadata={
                    "operation_id": op.id,
                    "operation_type": op.operation_type,
                    "idempotency_key": op.idempotency_key,
                },
            )
        )
        db.commit()
        return True
    return False


def _apply_local_shipment_update(shipment: Shipment, op: TMSOperation) -> None:
    p = op.request_payload or {}
    if op.operation_type == "reattempt":
        shipment.shipment_status = "reattempt_scheduled"
    elif op.operation_type == "address":
        addr = dict(shipment.address or {})
        addr.update({"line1": p.get("line1"), "landmark": p.get("landmark"), "city": p.get("city"), "pincode": p.get("pincode")})
        shipment.address = addr
        shipment.pincode = p.get("pincode") or shipment.pincode
        shipment.city = p.get("city") or shipment.city
    elif op.operation_type == "payment_mode":
        shipment.payment_mode = p.get("mode", "prepaid")
    elif op.operation_type == "rto":
        shipment.shipment_status = "rto_initiated"
    elif op.operation_type == "opt_out":
        shipment.shipment_status = "opted_out"


def process_pending_outbox(db: Session, client: DelliveryTMSClient, limit: int = 20) -> Dict[str, int]:
    """Worker routine to retry/reconcile pending outbox writes."""
    now = utcnow()
    ops = db.scalars(
        select(TMSOperation)
        .where(TMSOperation.status.in_(["pending", "reconciling"]))
        .order_by(TMSOperation.created_at.asc())
        .limit(limit)
    ).all()
    stats = {"processed": 0, "completed": 0, "reconciled": 0, "failed": 0, "deferred": 0}
    for op in ops:
        if op.next_retry_at is not None and op.next_retry_at.replace(tzinfo=now.tzinfo) > now:
            stats["deferred"] += 1
            continue
        shipment = db.get(Shipment, op.shipment_id)
        if not shipment:
            continue
        stats["processed"] += 1
        res = execute_or_reconcile_operation(
            db=db,
            client=client,
            shipment=shipment,
            operation_type=op.operation_type,
            payload=op.request_payload or {},
            conversation_id=op.conversation_id,
            max_inline_attempts=1,
        )
        if res.success:
            if res.reconciled:
                stats["reconciled"] += 1
            else:
                stats["completed"] += 1
        elif op.status == "failed":
            stats["failed"] += 1
        else:
            stats["deferred"] += 1
    return stats
