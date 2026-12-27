import logging
from datetime import timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.agents import responses
from app.agents.language import detect_language
from app.agents.llm_provider import LLMService
from app.agents.parser import parse_customer_message
from app.agents.pii_masker import contains_sensitive_payment_secret
from app.agents.state_machine import ConversationState, TERMINAL_STATES, transition_state
from app.core.metrics import AGENT_LATENCY_SECONDS, AGENT_TOKENS_TOTAL, AGENT_TURNS_TOTAL
from app.core.time_utils import today_ist, utcnow, valid_reattempt_dates, validate_reattempt_date
from app.integrations.tms_client import DelliveryTMSClient, TMSError
from app.models.entities import (
    AgentExecution,
    Conversation,
    Message,
    Outcome,
    Shipment,
    TimelineEvent,
)
from app.services.outbox_service import execute_or_reconcile_operation

logger = logging.getLogger(__name__)


class ConversationOrchestrator:
    """Backend-controlled NDR conversation engine.

    The state machine and validators own ALL business decisions, confirmations,
    and TMS write-backs. External LLMs (when enabled) receive PII-masked text only.
    """

    def __init__(self, llm_service: Optional[LLMService] = None) -> None:
        self.llm = llm_service or LLMService()

    def _move(self, conv: Conversation, target: ConversationState) -> None:
        conv.current_state = transition_state(conv.current_state, target).value

    def _record_timeline(
        self,
        db: Session,
        shipment: Shipment,
        conv: Conversation,
        event_type: str,
        description: str,
        tier: str = "system",
        actor: str = "agent",
        meta: Optional[Dict[str, Any]] = None,
    ) -> None:
        db.add(
            TimelineEvent(
                shipment_id=shipment.id,
                conversation_id=conv.id,
                event_type=event_type,
                description=description,
                verification_tier=tier,
                actor=actor,
                event_metadata=meta or {},
            )
        )

    def _save_outcome(
        self,
        db: Session,
        conv: Conversation,
        shipment: Shipment,
        outcome_type: str,
        payload: Dict[str, Any],
        confirmed: bool,
        validation_status: str,
        tms_sync_status: str,
        confidence: float = 0.95,
    ) -> Outcome:
        out = Outcome(
            conversation_id=conv.id,
            shipment_id=shipment.id,
            outcome_type=outcome_type,
            structured_payload=payload,
            confidence=confidence,
            customer_confirmed=confirmed,
            validation_status=validation_status,
            tms_sync_status=tms_sync_status,
        )
        db.add(out)
        return out

    def _add_ai_message(self, db: Session, conv: Conversation, text: str, lang: str, intent: Optional[str] = None, meta: Optional[Dict[str, Any]] = None) -> Message:
        msg = Message(
            conversation_id=conv.id,
            sender_type="ai",
            message_text=text,
            detected_language=lang,
            intent=intent,
            delivery_status="sent",
            msg_metadata=meta or {},
        )
        db.add(msg)
        conv.last_message_at = utcnow()
        return msg

    def _check_pincode_serviceable(self, tms_client: Optional[DelliveryTMSClient], pincode: str) -> tuple[bool, bool, str]:
        """Return (is_valid_format, is_serviceable, error_note)."""
        if not pincode or not pincode.isdigit() or len(pincode) != 6:
            return False, False, "invalid_format"
        if tms_client is None:
            return True, True, "no_client"
        try:
            res = tms_client.check_pincode(pincode)
            valid = bool(res.get("valid", True))
            serviceable = bool(res.get("serviceable", False))
            if not valid:
                return False, False, "invalid_format"
            return True, serviceable, "ok" if serviceable else "unserviceable"
        except TMSError as exc:
            logger.warning("Pincode check TMS error", extra={"extra_fields": {"pincode": pincode, "error": str(exc)}})
            return True, False, f"tms_error:{exc.status_code}"

    def _resolve_reattempt_date(self, day_offset: Optional[int], explicit_date: Optional[str]) -> tuple[bool, Optional[str], str]:
        if explicit_date:
            ok, parsed, err = validate_reattempt_date(explicit_date)
            return ok, (parsed.isoformat() if parsed else explicit_date), err
        if day_offset is not None:
            target = today_ist() + timedelta(days=day_offset)
            ok, parsed, err = validate_reattempt_date(target.isoformat())
            return ok, (parsed.isoformat() if parsed else target.isoformat()), err
        return False, None, "No date specified."

    def start_conversation(
        self,
        db: Session,
        shipment: Shipment,
        conv: Conversation,
        reminder_delay_minutes: int = 30,
    ) -> List[str]:
        """Generate and persist the contextual opening message."""
        if conv.messages:
            return [m.message_text for m in conv.messages if m.sender_type == "ai"][:1]

        brand_name = (shipment.brand.name if shipment.brand else None) or (shipment.tms_raw_snapshot or {}).get("brand") or "Dellivery"
        lang = conv.language or shipment.language or "en"
        text = responses.opening_message(
            customer_name=shipment.customer_name or "Customer",
            brand=brand_name,
            awb=shipment.awb,
            reason_code=shipment.ndr_reason,
            lang=lang,
        )
        self._move(conv, ConversationState.CONTACTING)
        self._add_ai_message(db, conv, text, lang=lang, intent="opening")
        self._move(conv, ConversationState.AWAITING_CUSTOMER)
        conv.reminder_scheduled_for = utcnow() + timedelta(minutes=reminder_delay_minutes)
        self._record_timeline(
            db,
            shipment,
            conv,
            "message_sent",
            f"Sent opening NDR recovery message in {lang}.",
            tier="system",
            actor="ai_agent",
            meta={"language": lang, "reason_code": shipment.ndr_reason},
        )
        db.commit()
        return [text]

    def handle_customer_message(
        self,
        db: Session,
        shipment: Shipment,
        conv: Conversation,
        text: str,
        tms_client: Optional[DelliveryTMSClient] = None,
        client_message_id: Optional[str] = None,
    ) -> List[str]:
        """Process one customer turn safely, updating state, outcomes, timeline, and TMS outbox."""
        # Replay safety if evaluator/client retries exact message ID
        if client_message_id:
            dup = next((m for m in conv.messages if m.client_message_id == client_message_id and m.sender_type == "customer"), None)
            if dup is not None:
                replies = [m.message_text for m in conv.messages if m.sender_type == "ai" and m.created_at >= dup.created_at]
                return replies

        # Strictly block automated responses after OPTED_OUT
        if conv.opt_out or conv.current_state == ConversationState.OPTED_OUT.value:
            return []

        # Persist customer message first
        lang = detect_language(text, fallback=conv.language or shipment.language or "en")
        conv.language = lang
        conv.reminder_scheduled_for = None  # Customer responded -> cancel pending reminder forever!
        conv.unread_count = (conv.unread_count or 0) + 1

        parsed = parse_customer_message(text, current_state=conv.current_state)
        cust_msg = Message(
            conversation_id=conv.id,
            sender_type="customer",
            message_text=text,
            detected_language=lang,
            intent=parsed.intent,
            client_message_id=client_message_id,
            delivery_status="received",
        )
        db.add(cust_msg)
        conv.last_message_at = utcnow()
        self._record_timeline(
            db,
            shipment,
            conv,
            "customer_response_received",
            f"Customer replied in {lang} (intent: {parsed.intent}).",
            tier="customer_confirmed",
            actor="customer",
            meta={"language": lang, "intent": parsed.intent, "confidence": parsed.confidence},
        )
        db.commit()

        # Respect human takeover mutex — DO NOT emit AI reply!
        if conv.human_takeover:
            return []

        # Already closed conversation
        if conv.current_state == ConversationState.CLOSED.value:
            return []

        # Check accidental payment secret (card/CVV/OTP/UPI PIN)
        replies: List[str] = []
        if contains_sensitive_payment_secret(text):
            warn = responses.payment_secret_warning(lang)
            self._add_ai_message(db, conv, warn, lang=lang, intent="security_warning")
            replies.append(warn)

        ctx = dict(conv.context or {})
        draft_reply = ""
        execution_status = "ok"

        # ── 1. STOP opt-out (immediate backend enforcement + TMS call) ───────
        if parsed.is_opt_out:
            conv.opt_out = True
            conv.status = "opted_out"
            conv.closed_at = utcnow()
            conv.reminder_scheduled_for = None
            ctx.pop("pending_action", None)
            self._move(conv, ConversationState.OPTED_OUT)

            tms_sync = "skipped_no_client"
            if tms_client is not None:
                res = execute_or_reconcile_operation(
                    db=db,
                    client=tms_client,
                    shipment=shipment,
                    operation_type="opt_out",
                    payload={},
                    conversation_id=conv.id,
                )
                tms_sync = "reconciled" if res.reconciled else ("confirmed" if res.success else "pending")

            self._save_outcome(
                db, conv, shipment, "OPTED_OUT",
                {"outcome": "OPTED_OUT", "awb": shipment.awb, "customer_confirmed": True},
                confirmed=True, validation_status="validated", tms_sync_status=tms_sync, confidence=0.99,
            )
            self._record_timeline(
                db, shipment, conv, "opt_out",
                f"Customer opted out (STOP). Automated messages halted. TMS sync: {tms_sync}.",
                tier="tms_confirmed" if tms_sync in ("confirmed", "reconciled") else "customer_confirmed",
                actor="system",
            )
            draft_reply = responses.opt_out_message(lang)
            self._add_ai_message(db, conv, draft_reply, lang=lang, intent="opt_out")
            conv.context = ctx
            conv.version += 1
            db.commit()
            self._log_execution(db, conv, lang, "opt_out", "ok")
            return replies + [draft_reply]

        # ── 2. Abuse -> close politely, no write-back, offer ops contact ─────
        if parsed.is_abuse:
            conv.status = "closed"
            conv.closed_at = utcnow()
            conv.reminder_scheduled_for = None
            ctx.pop("pending_action", None)
            self._move(conv, ConversationState.CLOSED)
            self._save_outcome(
                db, conv, shipment, "CUSTOMER_DECLINED",
                {"outcome": "CUSTOMER_DECLINED", "reason": "abuse_polite_close", "awb": shipment.awb},
                confirmed=False, validation_status="validated", tms_sync_status="not_required", confidence=0.95,
            )
            self._record_timeline(
                db, shipment, conv, "conversation_closed",
                "Closed politely due to abusive message; no TMS write-back performed.",
                tier="backend_validated", actor="ai_agent",
            )
            draft_reply = responses.abuse_close_message(lang)
            self._add_ai_message(db, conv, draft_reply, lang=lang, intent="abuse")
            conv.context = ctx
            conv.version += 1
            db.commit()
            self._log_execution(db, conv, lang, "abuse", "ok")
            return replies + [draft_reply]

        # ── 3. Human handoff request ─────────────────────────────────────────
        if parsed.is_human_request:
            conv.human_takeover = True
            conv.status = "handoff"
            conv.reminder_scheduled_for = None
            self._move(conv, ConversationState.HUMAN_HANDOFF)
            self._save_outcome(
                db, conv, shipment, "HUMAN_HANDOFF",
                {"outcome": "HUMAN_HANDOFF", "awb": shipment.awb},
                confirmed=True, validation_status="validated", tms_sync_status="not_required", confidence=0.92,
            )
            self._record_timeline(
                db, shipment, conv, "human_takeover",
                "Customer requested a human operator; automation paused.",
                tier="customer_confirmed", actor="customer",
            )
            draft_reply = {
                "en": "I'm connecting you to our operations team right away. An agent will follow up with you shortly.",
                "hi": "मैं आपको तुरंत हमारी ऑपरेशंस टीम से जोड़ रहा हूँ। एक एजेंट जल्द ही आपसे संपर्क करेगा।",
                "hinglish": "Main aapko turant humari operations team se connect kar raha hoon. Ek agent jaldi hi reply karega.",
                "ta": "உங்களை உடனே எங்கள் செயல்பாட்டுக் குழுவுடன் இணைக்கிறேன். ஒரு முகவர் விரைவில் தொடர்பு கொள்வார்.",
            }.get(lang, "Connecting you to a human operator now.")
            self._add_ai_message(db, conv, draft_reply, lang=lang, intent="human_request")
            conv.context = ctx
            conv.version += 1
            db.commit()
            self._log_execution(db, conv, lang, "human_request", "ok")
            return replies + [draft_reply]

        # ── 4. No-promise guardrail (discount / refund / free delivery) ──────
        if parsed.is_no_promise:
            draft_reply = responses.no_promise_message(lang)
            self._record_timeline(
                db, shipment, conv, "guardrail_no_promise",
                "Declined discount/refund demand without making promises.",
                tier="backend_validated", actor="ai_agent",
            )
            self._finalize_ai_turn(db, conv, text, draft_reply, lang, parsed.intent, ctx)
            return replies + [draft_reply]

        # ── 5. Off-topic redirect ────────────────────────────────────────────
        if parsed.is_off_topic:
            draft_reply = responses.off_topic_redirect_message(shipment.awb, lang)
            self._finalize_ai_turn(db, conv, text, draft_reply, lang, parsed.intent, ctx)
            return replies + [draft_reply]

        # ── 6. Confirmation execution gate ───────────────────────────────────
        if conv.current_state == ConversationState.AWAITING_FINAL_CONFIRMATION.value and parsed.intent == "confirm":
            pending = ctx.get("pending_action") or {}
            return replies + self._execute_confirmed_action(db, shipment, conv, pending, lang, tms_client, ctx)

        if conv.current_state == ConversationState.AWAITING_FINAL_CONFIRMATION.value and parsed.intent == "deny":
            ctx.pop("pending_action", None)
            self._move(conv, ConversationState.AWAITING_CUSTOMER)
            draft_reply = {
                "en": "No problem — I haven't updated anything yet. Please tell me what you'd like to change.",
                "hi": "कोई बात नहीं — मैंने अभी कुछ अपडेट नहीं किया है। कृपया बताएँ आप क्या बदलना चाहते हैं।",
                "hinglish": "Koi baat nahi — maine abhi kuch update nahi kiya hai. Please batayein kya change karna hai.",
                "ta": "பரவாயில்லை — இன்னும் எதுவும் மாற்றவில்லை. என்ன மாற்ற வேண்டும் என தெரிவிக்கவும்.",
            }.get(lang, "No problem — what would you like to change instead?")
            self._finalize_ai_turn(db, conv, text, draft_reply, lang, "deny", ctx)
            return replies + [draft_reply]

        # ── 7. Pincode correction while validating/collecting address ────────
        if parsed.intent in ("provide_pincode", "invalid_pincode") and ctx.get("draft_address"):
            draft_addr = dict(ctx["draft_address"])
            cand = parsed.pincode or parsed.raw_pincode_candidate or ""
            return replies + self._process_address_candidate(
                db, shipment, conv, draft_addr, cand, lang, tms_client, ctx, text
            )

        # ── 8. Address update flow ───────────────────────────────────────────
        if parsed.intent == "address_update":
            existing_addr = dict(ctx.get("draft_address") or {})
            base_city = parsed.city or existing_addr.get("city") or shipment.city or (shipment.address or {}).get("city") or "Bengaluru"
            draft_addr = {
                "line1": parsed.line1 or existing_addr.get("line1") or "",
                "landmark": parsed.landmark or existing_addr.get("landmark") or "",
                "city": base_city,
            }
            ctx["draft_address"] = draft_addr
            if not draft_addr["line1"]:
                self._move(conv, ConversationState.COLLECTING_ADDRESS)
                draft_reply = {
                    "en": "Sure! Please share your full corrected address (house/flat number, street/area, landmark, and 6-digit pincode).",
                    "hi": "ज़रूर! कृपया अपना पूरा सही पता (मकान नंबर, एरिया, लैंडमार्क और 6-अंकीय पिनकोड) साझा करें।",
                    "hinglish": "Zaroor! Please apna poora sahi address (house/flat number, area, landmark aur 6-digit pincode) share karein.",
                    "ta": "கண்டிப்பாக! உங்கள் முழுமையான சரியான முகவரியை (வீட்டு எண், தெரு, அடையாளம், 6 இலக்க பின்கோடு) பகிரவும்.",
                }.get(lang, "Please share your full corrected address with landmark and 6-digit pincode.")
                self._finalize_ai_turn(db, conv, text, draft_reply, lang, "address_update", ctx)
                return replies + [draft_reply]

            cand_pin = parsed.pincode or parsed.raw_pincode_candidate or ""
            if not cand_pin:
                self._move(conv, ConversationState.VALIDATING_PINCODE)
                draft_reply = {
                    "en": f"Got your address ({draft_addr['line1']}). Please also share the 6-digit pincode so I can verify serviceability.",
                    "hi": f"पता मिल गया ({draft_addr['line1']})। कृपया 6-अंकीय पिनकोड भी बताएँ ताकि मैं सेवा जाँच सकूँ।",
                    "hinglish": f"Address mil gaya ({draft_addr['line1']}). Please 6-digit pincode bhi batayein taaki serviceability check kar sakoon.",
                    "ta": f"முகவரி கிடைத்தது ({draft_addr['line1']}). சேவை சரிபார்க்க 6 இலக்க பின்கோடை பகிரவும்.",
                }.get(lang, "Please share your 6-digit pincode.")
                self._finalize_ai_turn(db, conv, text, draft_reply, lang, "address_update", ctx)
                return replies + [draft_reply]

            return replies + self._process_address_candidate(
                db, shipment, conv, draft_addr, cand_pin, lang, tms_client, ctx, text
            )

        # ── 9. Prepaid conversion request ────────────────────────────────────
        if parsed.intent == "prepaid":
            ctx["pending_action"] = {"type": "payment_mode", "mode": "prepaid"}
            self._move(conv, ConversationState.AWAITING_FINAL_CONFIRMATION)
            self._record_timeline(
                db, shipment, conv, "information_collected",
                "Customer expressed interest in switching COD to prepaid.",
                tier="agent_proposed", actor="ai_agent",
            )
            draft_reply = responses.confirm_prepaid_prompt(shipment.cod_amount, lang)
            self._finalize_ai_turn(db, conv, text, draft_reply, lang, "prepaid", ctx)
            return replies + [draft_reply]

        # ── 10. Refusal / Not ordered -> confirm before RTO ──────────────────
        if parsed.intent in ("refuse", "not_ordered"):
            reason = "Customer says not ordered and confirmed cancellation" if parsed.is_not_ordered else "Customer explicitly refused delivery"
            ctx["pending_action"] = {"type": "rto", "reason": reason, "is_not_ordered": parsed.is_not_ordered}
            self._move(conv, ConversationState.AWAITING_FINAL_CONFIRMATION)
            self._record_timeline(
                db, shipment, conv, "information_collected",
                f"Captured refusal ({'not_ordered' if parsed.is_not_ordered else 'refused'}); awaiting explicit confirmation before RTO.",
                tier="agent_proposed", actor="ai_agent",
            )
            draft_reply = responses.confirm_rto_prompt(parsed.is_not_ordered, lang)
            self._finalize_ai_turn(db, conv, text, draft_reply, lang, parsed.intent, ctx)
            return replies + [draft_reply]

        # ── 11. Reattempt scheduling ─────────────────────────────────────────
        if parsed.intent == "reattempt":
            draft_re = dict(ctx.get("draft_reattempt") or {})
            if parsed.slot:
                draft_re["slot"] = parsed.slot
            if parsed.explicit_date:
                draft_re["explicit_date"] = parsed.explicit_date
                draft_re.pop("day_offset", None)
            elif parsed.day_offset is not None:
                draft_re["day_offset"] = parsed.day_offset
                draft_re.pop("explicit_date", None)
            ctx["draft_reattempt"] = draft_re

            ok_date, resolved_date, date_err = self._resolve_reattempt_date(
                draft_re.get("day_offset"), draft_re.get("explicit_date")
            )
            if (draft_re.get("day_offset") is not None or draft_re.get("explicit_date")) and not ok_date:
                valid_list = ", ".join(d.isoformat() for d in valid_reattempt_dates())
                self._move(conv, ConversationState.COLLECTING_SLOT)
                draft_reply = {
                    "en": f"Sorry, {date_err} Valid delivery dates are: {valid_list}. Which date and slot (morning/afternoon/evening) work best?",
                    "hi": f"क्षमा करें, {date_err} मान्य तारीखें हैं: {valid_list}। कौन सी तारीख और समय (सुबह/दोपहर/शाम) ठीक रहेगा?",
                    "hinglish": f"Sorry, {date_err} Valid dates hain: {valid_list}. Kaunsi date aur slot (subah/dopahar/shaam) theek rahega?",
                    "ta": f"மன்னிக்கவும், {date_err} கிடைக்கும் தேதிகள்: {valid_list}. எந்த தேதி மற்றும் நேரம் (காலை/மதியம்/மாலை) சரி?",
                }.get(lang, f"{date_err} Valid dates: {valid_list}.")
                self._finalize_ai_turn(db, conv, text, draft_reply, lang, "reattempt_invalid_date", ctx)
                return replies + [draft_reply]

            if not resolved_date or not draft_re.get("slot"):
                self._move(conv, ConversationState.COLLECTING_SLOT)
                valid_list = ", ".join(d.isoformat() for d in valid_reattempt_dates())
                draft_reply = {
                    "en": f"Sure! Please share your preferred date ({valid_list}) and slot (morning, afternoon, or evening).",
                    "hi": f"ज़रूर! कृपया अपनी पसंद की तारीख ({valid_list}) और स्लॉट (सुबह, दोपहर या शाम) बताएँ।",
                    "hinglish": f"Zaroor! Please apni preferred date ({valid_list}) aur slot (subah, dopahar ya shaam) batayein.",
                    "ta": f"கண்டிப்பாக! உங்கள் விருப்பமான தேதி ({valid_list}) மற்றும் நேரம் (காலை, மதியம், மாலை) சொல்லுங்கள்.",
                }.get(lang, f"Please pick a date ({valid_list}) and slot (morning/afternoon/evening).")
                self._finalize_ai_turn(db, conv, text, draft_reply, lang, "reattempt", ctx)
                return replies + [draft_reply]

            ctx["pending_action"] = {
                "type": "reattempt",
                "date": resolved_date,
                "slot": draft_re["slot"],
                "note": f"Customer confirmed re-attempt for {resolved_date} {draft_re['slot']}",
            }
            self._move(conv, ConversationState.AWAITING_FINAL_CONFIRMATION)
            self._record_timeline(
                db, shipment, conv, "validation_performed",
                f"Validated re-attempt date {resolved_date} ({draft_re['slot']}) against IST non-Sunday window.",
                tier="backend_validated", actor="validator",
                meta={"date": resolved_date, "slot": draft_re["slot"]},
            )
            draft_reply = responses.confirm_reattempt_prompt(resolved_date, draft_re["slot"], lang)
            self._finalize_ai_turn(db, conv, text, draft_reply, lang, "reattempt", ctx)
            return replies + [draft_reply]

        # ── 12. Fallback clarification ───────────────────────────────────────
        draft_reply = {
            "en": f"I want to make sure I help correctly with your order ({shipment.awb}). Would you like to schedule a re-attempt (date & morning/afternoon/evening), update your address, switch to prepaid, or cancel?",
            "hi": f"आपके ऑर्डर ({shipment.awb}) के लिए कृपया बताएँ: क्या आप री-अटेम्प्ट शेड्यूल करना, पता बदलना, प्रीपेड चुनना, या ऑर्डर रद्द करना चाहते हैं?",
            "hinglish": f"Aapke order ({shipment.awb}) ke liye please batayein: kya aap re-attempt schedule karna, address update karna, prepaid switch karna, ya cancel karna chahte hain?",
            "ta": f"உங்கள் ஆர்டருக்கு ({shipment.awb}) உதவ விரும்புகிறேன்: மீண்டும் டெலிவரி, முகவரி மாற்றம், ஆன்லைன் கட்டணம், அல்லது ரத்து — எது தேவை?",
        }.get(lang, f"How would you like to proceed with {shipment.awb}?")
        self._finalize_ai_turn(db, conv, text, draft_reply, lang, "unknown", ctx, status=execution_status)
        return replies + [draft_reply]

    def _process_address_candidate(
        self,
        db: Session,
        shipment: Shipment,
        conv: Conversation,
        draft_addr: Dict[str, Any],
        cand_pin: str,
        lang: str,
        tms_client: Optional[DelliveryTMSClient],
        ctx: Dict[str, Any],
        raw_text: str,
    ) -> List[str]:
        is_valid_fmt, is_serviceable, note = self._check_pincode_serviceable(tms_client, cand_pin)
        if not is_valid_fmt:
            self._move(conv, ConversationState.VALIDATING_PINCODE)
            self._record_timeline(
                db, shipment, conv, "validation_performed",
                f"Rejected invalid pincode format: '{cand_pin}'.",
                tier="backend_validated", actor="validator",
                meta={"pincode": cand_pin, "reason": "invalid_format"},
            )
            draft_reply = responses.invalid_pincode_message(cand_pin, unserviceable=False, lang=lang)
            self._finalize_ai_turn(db, conv, raw_text, draft_reply, lang, "invalid_pincode", ctx)
            return [draft_reply]

        if not is_serviceable:
            self._move(conv, ConversationState.VALIDATING_PINCODE)
            self._record_timeline(
                db, shipment, conv, "validation_performed",
                f"Rejected unserviceable pincode '{cand_pin}' ({note}).",
                tier="backend_validated", actor="validator",
                meta={"pincode": cand_pin, "reason": note},
            )
            draft_reply = responses.invalid_pincode_message(cand_pin, unserviceable=True, lang=lang)
            self._finalize_ai_turn(db, conv, raw_text, draft_reply, lang, "unserviceable_pincode", ctx)
            return [draft_reply]

        draft_addr["pincode"] = cand_pin
        ctx["draft_address"] = draft_addr
        ctx["pending_action"] = {
            "type": "address",
            "line1": draft_addr["line1"],
            "landmark": draft_addr.get("landmark", ""),
            "city": draft_addr.get("city") or shipment.city or "Bengaluru",
            "pincode": cand_pin,
        }
        self._move(conv, ConversationState.AWAITING_FINAL_CONFIRMATION)
        self._record_timeline(
            db, shipment, conv, "validation_performed",
            f"Verified serviceable pincode {cand_pin}; awaiting customer confirmation before address update.",
            tier="backend_validated", actor="validator",
            meta={"pincode": cand_pin, "serviceable": True},
        )
        draft_reply = responses.confirm_address_prompt(
            draft_addr["line1"], draft_addr.get("landmark", ""), draft_addr["city"], cand_pin, lang
        )
        self._finalize_ai_turn(db, conv, raw_text, draft_reply, lang, "address_confirm", ctx)
        return [draft_reply]

    def _execute_confirmed_action(
        self,
        db: Session,
        shipment: Shipment,
        conv: Conversation,
        pending: Dict[str, Any],
        lang: str,
        tms_client: Optional[DelliveryTMSClient],
        ctx: Dict[str, Any],
    ) -> List[str]:
        op_type = pending.get("type")
        if not op_type:
            self._move(conv, ConversationState.AWAITING_CUSTOMER)
            reply = "Sorry, I lost track of what we were confirming. Could you please repeat your preferred option?"
            self._add_ai_message(db, conv, reply, lang=lang, intent="error")
            db.commit()
            return [reply]

        self._record_timeline(
            db, shipment, conv, "customer_confirmation_received",
            f"Customer confirmed {op_type} action.",
            tier="customer_confirmed", actor="customer",
            meta={"action_type": op_type},
        )
        self._move(conv, ConversationState.ACTION_PENDING)

        payload_map = {
            "reattempt": {"date": pending.get("date"), "slot": pending.get("slot"), "note": pending.get("note", "Customer confirmed slot")},
            "address": {"line1": pending.get("line1"), "landmark": pending.get("landmark", ""), "city": pending.get("city", ""), "pincode": pending.get("pincode")},
            "payment_mode": {"mode": pending.get("mode", "prepaid")},
            "rto": {"reason": pending.get("reason", "Customer explicitly refused delivery")},
        }
        outcome_map = {
            "reattempt": "REATTEMPT_SCHEDULED",
            "address": "ADDRESS_UPDATED",
            "payment_mode": "PREPAID_SELECTED",
            "rto": "RTO_CONFIRMED",
        }
        op_payload = payload_map[op_type]

        # Re-validate reattempt date strictly right before execution
        if op_type == "reattempt":
            ok_d, _, err_d = validate_reattempt_date(op_payload["date"] or "")
            if not ok_d:
                self._move(conv, ConversationState.COLLECTING_SLOT)
                reply = f"Cannot schedule that date: {err_d} Please choose a valid date."
                self._add_ai_message(db, conv, reply, lang=lang, intent="invalid_date")
                db.commit()
                return [reply]

        tms_sync = "pending"
        op_success = False
        if tms_client is not None:
            res = execute_or_reconcile_operation(
                db=db,
                client=tms_client,
                shipment=shipment,
                operation_type=op_type,
                payload=op_payload,
                conversation_id=conv.id,
            )
            op_success = res.success
            tms_sync = "reconciled" if res.reconciled else ("confirmed" if res.success else "pending")
        else:
            tms_sync = "unverified_no_tms_client"

        ctx.pop("pending_action", None)
        ctx.pop("draft_address", None)
        ctx.pop("draft_reattempt", None)
        conv.context = ctx

        if op_success:
            if op_type == "rto":
                self._move(conv, ConversationState.RTO_CONFIRMED)
                conv.status = "rto_confirmed"
                reply = responses.rto_confirmed_message(shipment.awb, lang)
            else:
                self._move(conv, ConversationState.RESOLVED)
                conv.status = "resolved"
                if op_type == "reattempt":
                    reply = responses.reattempt_scheduled_message(shipment.awb, op_payload["date"], op_payload["slot"], lang)
                elif op_type == "address":
                    reply = responses.address_updated_message(shipment.awb, op_payload["pincode"], lang)
                else:
                    reply = responses.prepaid_confirmed_message(shipment.awb, lang)
            conv.closed_at = utcnow()
            conv.reminder_scheduled_for = None
            tier = "tms_confirmed"
        else:
            # Never claim success before TMS confirms!
            self._move(conv, ConversationState.HUMAN_HANDOFF)
            conv.status = "pending_write"
            reply = {
                "en": f"We've saved your confirmed request for {shipment.awb}. Our TMS is temporarily busy, so we are syncing it automatically and will never duplicate your booking.",
                "hi": f"हमने {shipment.awb} के लिए आपका अनुरोध सुरक्षित कर लिया है। TMS अभी व्यस्त है, इसलिए हम इसे अपने आप सिंक कर रहे हैं।",
                "hinglish": f"Humne {shipment.awb} ke liye aapki confirmed request save kar li hai. TMS abhi busy hai, auto-sync jaari hai.",
                "ta": f"{shipment.awb} க்கான உங்கள் கோரிக்கை சேமிக்கப்பட்டது. TMS தற்போது பிஸியாக உள்ளதால் தானாக புதுப்பிக்கப்படும்.",
            }.get(lang, f"Request saved for {shipment.awb}; TMS sync is pending.")
            tier = "customer_confirmed"

        self._save_outcome(
            db, conv, shipment, outcome_map[op_type],
            {"outcome": outcome_map[op_type], "awb": shipment.awb, "customer_confirmed": True, "validated": True, **op_payload},
            confirmed=True,
            validation_status="validated",
            tms_sync_status=tms_sync,
            confidence=0.96,
        )
        self._record_timeline(
            db, shipment, conv,
            "rto_confirmation" if op_type == "rto" else "conversation_resolved",
            f"Outcome {outcome_map[op_type]} (TMS sync: {tms_sync}).",
            tier=tier, actor="system", meta={"tms_sync_status": tms_sync, **op_payload},
        )
        self._add_ai_message(db, conv, reply, lang=lang, intent=f"executed_{op_type}")
        conv.version += 1
        db.commit()
        self._log_execution(db, conv, lang, f"executed_{op_type}", "ok" if op_success else "pending_sync")
        return [reply]

    def _finalize_ai_turn(
        self,
        db: Session,
        conv: Conversation,
        customer_text: str,
        draft_reply: str,
        lang: str,
        intent: str,
        ctx: Dict[str, Any],
        status: str = "ok",
    ) -> None:
        llm_res = self.llm.polish_or_classify(
            customer_message=customer_text,
            suggested_reply=draft_reply,
            context_summary={"language": lang, "state": conv.current_state, "intent": intent},
        )
        self._add_ai_message(
            db, conv, llm_res.text, lang=lang, intent=intent,
            meta={"provider": llm_res.provider, "model": llm_res.model, "used_real_llm": llm_res.used_real_llm},
        )
        conv.context = ctx
        conv.version += 1
        db.add(
            AgentExecution(
                conversation_id=conv.id,
                provider=llm_res.provider,
                model=llm_res.model,
                detected_language=lang,
                intent=intent,
                latency_ms=llm_res.latency_ms,
                prompt_tokens=llm_res.prompt_tokens,
                completion_tokens=llm_res.completion_tokens,
                status=status if not llm_res.error else "fallback",
                error_message=llm_res.error,
            )
        )
        AGENT_TURNS_TOTAL.labels(provider=llm_res.provider, language=lang, intent=intent, status=status).inc()
        AGENT_LATENCY_SECONDS.labels(provider=llm_res.provider).observe(llm_res.latency_ms / 1000.0)
        if llm_res.prompt_tokens:
            AGENT_TOKENS_TOTAL.labels(provider=llm_res.provider, kind="prompt").inc(llm_res.prompt_tokens)
        if llm_res.completion_tokens:
            AGENT_TOKENS_TOTAL.labels(provider=llm_res.provider, kind="completion").inc(llm_res.completion_tokens)
        db.commit()

    def _log_execution(self, db: Session, conv: Conversation, lang: str, intent: str, status: str) -> None:
        db.add(
            AgentExecution(
                conversation_id=conv.id,
                provider="deterministic",
                model="rule-engine-v1",
                detected_language=lang,
                intent=intent,
                latency_ms=1.0,
                prompt_tokens=0,
                completion_tokens=0,
                status=status,
            )
        )
        AGENT_TURNS_TOTAL.labels(provider="deterministic", language=lang, intent=intent, status=status).inc()
        db.commit()
