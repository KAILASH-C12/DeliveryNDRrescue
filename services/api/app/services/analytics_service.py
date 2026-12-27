from collections import Counter, defaultdict
from datetime import datetime
from statistics import median
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import (
    AgentExecution,
    Brand,
    Conversation,
    Message,
    NDREvent,
    Outcome,
    Shipment,
    TMSOperation,
)

RESCUED_OUTCOMES = {"REATTEMPT_SCHEDULED", "ADDRESS_UPDATED", "PREPAID_SELECTED"}


def compute_overview_metrics(
    db: Session,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    brand_id: Optional[str] = None,
) -> Dict[str, Any]:
    settings = get_settings()
    rto_cost = settings.default_rto_cost_inr

    ship_q = select(Shipment)
    if brand_id:
        ship_q = ship_q.where(Shipment.brand_id == brand_id)
    if start_date:
        ship_q = ship_q.where(Shipment.created_at >= start_date)
    if end_date:
        ship_q = ship_q.where(Shipment.created_at <= end_date)
    shipments = db.scalars(ship_q).all()
    ship_ids = {s.id for s in shipments}

    ndr_q = select(NDREvent)
    if start_date:
        ndr_q = ndr_q.where(NDREvent.occurred_at >= start_date)
    if end_date:
        ndr_q = ndr_q.where(NDREvent.occurred_at <= end_date)
    ndr_events = [e for e in db.scalars(ndr_q).all() if (not brand_id or e.shipment_id in ship_ids)]

    convs = [c for c in db.scalars(select(Conversation)).all() if (not brand_id or c.shipment_id in ship_ids)]
    if start_date:
        convs = [c for c in convs if c.started_at >= start_date]
    if end_date:
        convs = [c for c in convs if c.started_at <= end_date]
    conv_ids = {c.id for c in convs}

    outbound_conv_ids = set(
        db.scalars(
            select(Message.conversation_id).where(Message.sender_type.in_(["ai", "human"]))
        ).all()
    )
    contacted_convs = [c for c in convs if c.id in outbound_conv_ids]
    contacted_ship_ids = {c.shipment_id for c in contacted_convs}

    eligible_ship_ids = {e.shipment_id for e in ndr_events} or ship_ids
    active_convs = [c for c in convs if c.status == "active"]
    resolved_convs = [c for c in convs if c.status in ("resolved", "rto_confirmed", "opted_out", "closed")]
    handoffs = [c for c in convs if c.human_takeover or c.status == "handoff"]

    outcomes = [
        o for o in db.scalars(select(Outcome)).all()
        if (not conv_ids or o.conversation_id in conv_ids) and (not brand_id or o.shipment_id in ship_ids)
    ]

    # CRITICAL PRD rule: ONLY TMS-confirmed or reconciled writes count as rescued!
    verified_rescued_ship_ids = {
        o.shipment_id
        for o in outcomes
        if o.outcome_type in RESCUED_OUTCOMES and o.tms_sync_status in ("confirmed", "reconciled")
    }
    rto_confirmed_ship_ids = {
        o.shipment_id
        for o in outcomes
        if o.outcome_type == "RTO_CONFIRMED" and o.tms_sync_status in ("confirmed", "reconciled")
    }
    reattempted_ship_ids = {
        o.shipment_id
        for o in outcomes
        if o.outcome_type == "REATTEMPT_SCHEDULED" and o.tms_sync_status in ("confirmed", "reconciled")
    }
    delivered_after_reattempt = {
        s.id for s in shipments if s.id in reattempted_ship_ids and s.shipment_status == "delivered"
    }
    failed_after_reattempt = {
        s.id for s in shipments if s.id in reattempted_ship_ids and s.shipment_status in ("rto", "rto_initiated", "delivery_failed")
    }
    terminal_reattempt_count = len(delivered_after_reattempt) + len(failed_after_reattempt)

    pending_ops = db.scalar(
        select(func.count(TMSOperation.id)).where(
            TMSOperation.status.in_(["pending", "in_progress", "reconciling"])
        )
    ) or 0

    ttr_minutes: List[float] = []
    for c in resolved_convs:
        if c.closed_at and c.started_at:
            diff = (c.closed_at.replace(tzinfo=None) - c.started_at.replace(tzinfo=None)).total_seconds() / 60.0
            if diff >= 0:
                ttr_minutes.append(diff)

    n_eligible = len(eligible_ship_ids)
    n_contacted = len(contacted_ship_ids)
    n_rescued = len(verified_rescued_ship_ids)

    # Cost per rescued shipment estimate (using honest disclosed assumptions)
    executions = db.scalars(select(AgentExecution)).all()
    total_tokens = sum(e.prompt_tokens + e.completion_tokens for e in executions)
    est_llm_cost_inr = (total_tokens / 1000.0) * 0.05  # ~₹0.05/1K blended small-model tokens
    est_msg_cost_inr = len(contacted_convs) * 0.40     # ~₹0.40 assumed session cost
    total_est_cost_inr = est_llm_cost_inr + est_msg_cost_inr

    return {
        "total_ndr_events": len(ndr_events),
        "eligible_shipments": n_eligible,
        "customers_contacted": n_contacted,
        "active_conversations": len(active_convs),
        "resolved_conversations": len(resolved_convs),
        "rescued_shipments": n_rescued,
        "rto_confirmed": len(rto_confirmed_ship_ids),
        "pending_tms_writes": int(pending_ops),
        "human_handoffs": len(handoffs),
        "contact_rate_pct": round((n_contacted / n_eligible) * 100, 1) if n_eligible else 0.0,
        "resolution_rate_pct": round((len(resolved_convs) / len(contacted_convs)) * 100, 1) if contacted_convs else 0.0,
        "rescue_rate_pct": round((n_rescued / n_eligible) * 100, 1) if n_eligible else 0.0,
        "reattempt_success_pct": (
            round((len(delivered_after_reattempt) / terminal_reattempt_count) * 100, 1)
            if terminal_reattempt_count
            else None
        ),
        "avg_time_to_resolve_min": round(sum(ttr_minutes) / len(ttr_minutes), 1) if ttr_minutes else None,
        "median_time_to_resolve_min": round(median(ttr_minutes), 1) if ttr_minutes else None,
        "assumed_rto_cost_inr": rto_cost,
        "estimated_rto_cost_avoided_inr": round(n_rescued * rto_cost, 2),
        "estimated_cost_per_rescued_inr": round(total_est_cost_inr / n_rescued, 2) if n_rescued else None,
        "cod_value_at_risk_inr": round(sum(s.cod_amount or 0 for s in shipments), 2),
    }


def compute_analytics_breakdowns(db: Session) -> Dict[str, Any]:
    shipments = {s.id: s for s in db.scalars(select(Shipment)).all()}
    brands = {b.id: b.name for b in db.scalars(select(Brand)).all()}
    convs = db.scalars(select(Conversation)).all()
    outcomes = db.scalars(select(Outcome)).all()
    ndrs = db.scalars(select(NDREvent)).all()

    rescued_ship_ids = {
        o.shipment_id
        for o in outcomes
        if o.outcome_type in RESCUED_OUTCOMES and o.tms_sync_status in ("confirmed", "reconciled")
    }
    rto_ship_ids = {
        o.shipment_id for o in outcomes if o.outcome_type == "RTO_CONFIRMED"
    }

    reason_counts = Counter(s.ndr_reason for s in shipments.values())
    reason_rescued = Counter(s.ndr_reason for sid, s in shipments.items() if sid in rescued_ship_ids)
    ndr_by_reason = [
        {
            "reason": r,
            "total": cnt,
            "rescued": reason_rescued[r],
            "rescue_rate_pct": round((reason_rescued[r] / cnt) * 100, 1) if cnt else 0.0,
        }
        for r, cnt in reason_counts.most_common()
    ]

    lang_counts = Counter(c.language for c in convs)
    lang_resolved = Counter(c.language for c in convs if c.status in ("resolved", "rto_confirmed", "opted_out", "closed"))
    resolution_by_language = [
        {
            "language": lang,
            "total": cnt,
            "resolved": lang_resolved[lang],
            "resolution_rate_pct": round((lang_resolved[lang] / cnt) * 100, 1) if cnt else 0.0,
        }
        for lang, cnt in lang_counts.most_common()
    ]

    daily_map: Dict[str, Dict[str, int]] = defaultdict(lambda: {"ndrs": 0, "conversations": 0, "rescued": 0, "rto": 0})
    for ev in ndrs:
        day = ev.occurred_at.strftime("%Y-%m-%d")
        daily_map[day]["ndrs"] += 1
    for c in convs:
        day = c.started_at.strftime("%Y-%m-%d")
        daily_map[day]["conversations"] += 1
    for o in outcomes:
        day = o.created_at.strftime("%Y-%m-%d")
        if o.outcome_type in RESCUED_OUTCOMES and o.tms_sync_status in ("confirmed", "reconciled"):
            daily_map[day]["rescued"] += 1
        elif o.outcome_type == "RTO_CONFIRMED":
            daily_map[day]["rto"] += 1
    daily_volume = [{"date": d, **vals} for d, vals in sorted(daily_map.items())]

    action_breakdown = [
        {"outcome": k, "count": v} for k, v in Counter(o.outcome_type for o in outcomes).most_common()
    ]

    brand_counts = Counter(brands.get(s.brand_id or "", "Unknown") for s in shipments.values())
    brand_rescued = Counter(brands.get(s.brand_id or "", "Unknown") for sid, s in shipments.items() if sid in rescued_ship_ids)
    by_brand = [
        {
            "brand": b,
            "total": cnt,
            "rescued": brand_rescued[b],
            "rescue_rate_pct": round((brand_rescued[b] / cnt) * 100, 1) if cnt else 0.0,
        }
        for b, cnt in brand_counts.most_common()
    ]

    return {
        "ndr_by_reason": ndr_by_reason,
        "resolution_by_language": resolution_by_language,
        "daily_volume": daily_volume,
        "action_breakdown": action_breakdown,
        "by_brand": by_brand,
        "total_rto_confirmed": len(rto_ship_ids),
    }


def compute_monitoring_metrics(db: Session) -> Dict[str, Any]:
    execs = db.scalars(select(AgentExecution).order_by(AgentExecution.created_at.desc()).limit(200)).all()
    ops = db.scalars(select(TMSOperation).order_by(TMSOperation.created_at.desc()).limit(200)).all()

    total_exec = len(execs)
    failed_exec = sum(1 for e in execs if e.status in ("error", "failed", "fallback"))
    avg_latency = round(sum(e.latency_ms for e in execs) / total_exec, 2) if total_exec else 0.0
    total_prompt = sum(e.prompt_tokens for e in execs)
    total_completion = sum(e.completion_tokens for e in execs)
    by_provider = dict(Counter(e.provider for e in execs))

    op_status_counts = dict(Counter(o.status for o in ops))
    total_retries = sum(max(0, o.attempts - 1) for o in ops)

    return {
        "agent_executions": total_exec,
        "successful_executions": total_exec - failed_exec,
        "failed_or_fallback_executions": failed_exec,
        "avg_llm_latency_ms": avg_latency,
        "prompt_tokens": total_prompt,
        "completion_tokens": total_completion,
        "providers": by_provider,
        "tms_operations_by_status": op_status_counts,
        "pending_operations": op_status_counts.get("pending", 0) + op_status_counts.get("reconciling", 0),
        "total_tms_retries": total_retries,
        "recent_executions": [
            {
                "id": e.id,
                "conversation_id": e.conversation_id,
                "provider": e.provider,
                "model": e.model,
                "language": e.detected_language,
                "intent": e.intent,
                "latency_ms": e.latency_ms,
                "tokens": e.prompt_tokens + e.completion_tokens,
                "status": e.status,
                "error": e.error_message,
                "created_at": e.created_at.isoformat(),
            }
            for e in execs[:30]
        ],
        "recent_operations": [
            {
                "id": o.id,
                "awb": o.awb,
                "operation_type": o.operation_type,
                "idempotency_key": o.idempotency_key,
                "status": o.status,
                "attempts": o.attempts,
                "last_error": o.last_error,
                "created_at": o.created_at.isoformat(),
                "completed_at": o.completed_at.isoformat() if o.completed_at else None,
            }
            for o in ops[:30]
        ],
    }
