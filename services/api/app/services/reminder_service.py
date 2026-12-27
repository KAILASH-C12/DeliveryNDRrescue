from datetime import timedelta
from typing import Dict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import responses
from app.agents.state_machine import ConversationState, TERMINAL_STATES
from app.core.time_utils import utcnow
from app.models.entities import Conversation, Message, Shipment, TimelineEvent


def dispatch_due_reminders(db: Session, escalation_grace_minutes: int = 120) -> Dict[str, int]:
    """Send at most ONE reminder for unanswered active conversations; escalate after grace period."""
    now = utcnow()
    stats = {"reminded": 0, "escalated": 0, "skipped": 0}

    convs = db.scalars(
        select(Conversation).where(
            Conversation.status == "active",
            Conversation.opt_out.is_(False),
            Conversation.human_takeover.is_(False),
        )
    ).all()

    for conv in convs:
        if conv.current_state in {s.value for s in TERMINAL_STATES}:
            stats["skipped"] += 1
            continue

        # Never remind if customer already responded after the conversation opened
        has_customer_msg = any(m.sender_type == "customer" for m in conv.messages)
        if has_customer_msg:
            conv.reminder_scheduled_for = None
            stats["skipped"] += 1
            continue

        shipment = db.get(Shipment, conv.shipment_id)
        if not shipment:
            continue

        if conv.reminder_sent_at is None:
            due_at = conv.reminder_scheduled_for
            if due_at is None:
                continue
            if due_at.replace(tzinfo=now.tzinfo) <= now:
                brand_name = (shipment.brand.name if shipment.brand else None) or "Dellivery"
                text = responses.reminder_message(brand=brand_name, awb=shipment.awb, lang=conv.language or "en")
                db.add(
                    Message(
                        conversation_id=conv.id,
                        sender_type="ai",
                        message_text=text,
                        detected_language=conv.language or "en",
                        intent="reminder",
                        delivery_status="sent",
                    )
                )
                conv.reminder_sent_at = now
                conv.reminder_scheduled_for = None
                conv.last_message_at = now
                db.add(
                    TimelineEvent(
                        shipment_id=shipment.id,
                        conversation_id=conv.id,
                        event_type="reminder_sent",
                        description="Sent single automated reminder (no further reminders will be sent).",
                        verification_tier="system",
                        actor="reminder_worker",
                    )
                )
                stats["reminded"] += 1
        else:
            # Reminder already sent; escalate to ops desk after grace window if still silent
            sent_at = conv.reminder_sent_at.replace(tzinfo=now.tzinfo)
            if now >= sent_at + timedelta(minutes=escalation_grace_minutes):
                conv.human_takeover = True
                conv.status = "handoff"
                conv.current_state = ConversationState.HUMAN_HANDOFF.value
                db.add(
                    TimelineEvent(
                        shipment_id=shipment.id,
                        conversation_id=conv.id,
                        event_type="human_takeover",
                        description="Escalated to ops desk after single unanswered reminder.",
                        verification_tier="backend_validated",
                        actor="reminder_worker",
                    )
                )
                stats["escalated"] += 1

    db.commit()
    return stats
