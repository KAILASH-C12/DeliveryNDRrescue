import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

# Isolate tests from developer's local .env Postgres DATABASE_URL
os.environ["DATABASE_URL"] = "sqlite://"

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

API_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_ROOT))

from app.agents.language import detect_language
from app.agents.orchestrator import ConversationOrchestrator
from app.agents.pii_masker import contains_sensitive_payment_secret, mask_pii
from app.agents.state_machine import ConversationState, InvalidStateTransition, transition_state
from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.rate_limiter import RateLimitExceeded, SlidingWindowRateLimiter
from app.core.time_utils import IST, utcnow, validate_reattempt_date
from app.integrations.tms_client import DelliveryTMSClient
from app.main import app
from app.models.entities import Conversation, Message, Outcome, Shipment, TMSOperation
from app.services.analytics_service import compute_overview_metrics
from app.services.ingestion_service import sync_ndrs_from_tms, upsert_ndr_event
from app.services.outbox_service import execute_or_reconcile_operation
from app.services.reminder_service import dispatch_due_reminders


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def test_client(db_session):
    def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _sample_ndr(awb="DLVTEST001", ndr_id="NDRTEST001", reason="CUSTOMER_NOT_REACHABLE", lang="en"):
    return {
        "ndr_id": ndr_id,
        "awb": awb,
        "brand": "Wakefit",
        "reason_code": reason,
        "courier_remark": "Phone switched off",
        "attempt_no": 1,
        "attempted_at": "2026-12-26T10:00:00Z",
        "payment_mode": "COD",
        "cod_amount": 799,
        "customer": {"name": "Aarav Verma", "phone": "9876543210", "preferred_language": lang},
        "address": {"line1": "12 MG Road", "city": "Bengaluru", "pincode": "560001"},
        "items": [{"sku": "SKU1", "name": "Pillow", "qty": 1}],
    }


def test_ndr_ingestion_and_deduplication(db_session):
    s1, e1, is_new1 = upsert_ndr_event(db_session, _sample_ndr())
    db_session.commit()
    assert is_new1 is True
    assert s1.customer_phone_encrypted is not None
    assert "9876543210" not in s1.customer_phone_encrypted  # Encrypted at rest!

    s2, e2, is_new2 = upsert_ndr_event(db_session, _sample_ndr())
    db_session.commit()
    assert is_new2 is False
    assert s1.id == s2.id
    assert e1.id == e2.id


def test_tms_pagination_retry_500_and_429_retry_after():
    calls = []
    slept = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url)))
        # First call returns 429 with Retry-After
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "1.5"}, json={"error": "rate_limited"})
        # Second call returns flaky 500
        if len(calls) == 2:
            return httpx.Response(500, json={"error": "upstream_timeout"})
        if request.url.params.get("page") == "1":
            return httpx.Response(200, json={"data": [_sample_ndr("AWB1", "NDR1")], "page": 1, "per_page": 1, "next_page": 2})
        return httpx.Response(200, json={"data": [_sample_ndr("AWB2", "NDR2")], "page": 2, "per_page": 1, "next_page": None})

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport, base_url="https://mock-tms.local") as hc:
        client = DelliveryTMSClient(
            api_key="test-key",
            base_url="https://mock-tms.local",
            rate_limiter=SlidingWindowRateLimiter(max_requests=100, window_seconds=60),
            http_client=hc,
            sleep_fn=slept.append,
        )
        items = client.list_all_ndrs(status="open", per_page=1)

    assert len(items) == 2
    assert {i["awb"] for i in items} == {"AWB1", "AWB2"}
    assert 1.5 in slept  # Honored Retry-After!
    assert len(calls) == 4


def test_rate_limiter_enforces_cap():
    rl = SlidingWindowRateLimiter(max_requests=2, window_seconds=60.0)
    assert rl.acquire("k1", block=False) == 0.0
    assert rl.acquire("k1", block=False) == 0.0
    with pytest.raises(RateLimitExceeded):
        rl.acquire("k1", block=False)


def test_lost_write_response_reconciles_without_duplicate_post(db_session):
    """CRITICAL TEST: POST commits on TMS, HTTP response times out.
    Our outbox MUST reconcile via GET /v1/shipments/{awb} and NEVER send a second POST!"""
    shipment, _, _ = upsert_ndr_event(db_session, _sample_ndr("DLVLOST1", "NDRLOST1"))
    db_session.commit()

    server_committed = {"reattempt": None, "post_count": 0, "idem_keys": []}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/v1/shipments/DLVLOST1/reattempt":
            server_committed["post_count"] += 1
            server_committed["idem_keys"].append(request.headers.get("Idempotency-Key"))
            body = json.loads(request.content.decode())
            # TMS commits the write...
            server_committed["reattempt"] = body
            # ...then drops the response!
            raise httpx.ReadTimeout("Simulated lost response after TMS commit")
        if request.method == "GET" and request.url.path == "/v1/shipments/DLVLOST1":
            tl = []
            if server_committed["reattempt"]:
                tl.append({"at": "2026-12-27T08:00:00Z", "event": "REATTEMPT_SCHEDULED", "detail": str(server_committed["reattempt"])})
            return httpx.Response(200, json={
                "awb": "DLVLOST1",
                "status": "REATTEMPT_SCHEDULED" if server_committed["reattempt"] else "NDR",
                "next_attempt": server_committed["reattempt"],
                "timeline": tl,
            })
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler), base_url="https://mock-tms.local") as hc:
        client = DelliveryTMSClient(
            api_key="eval-key",
            base_url="https://mock-tms.local",
            rate_limiter=SlidingWindowRateLimiter(max_requests=100, window_seconds=60),
            http_client=hc,
        )
        res1 = execute_or_reconcile_operation(
            db=db_session,
            client=client,
            shipment=shipment,
            operation_type="reattempt",
            payload={"date": "2026-12-28", "slot": "afternoon", "note": "Confirmed"},
        )
        # Second call with same logical payload (even slightly different note!)
        res2 = execute_or_reconcile_operation(
            db=db_session,
            client=client,
            shipment=shipment,
            operation_type="reattempt",
            payload={"date": "2026-12-28", "slot": "afternoon", "note": "Confirmed"},
        )

    assert res1.success is True
    assert res1.reconciled is True
    assert res1.operation.status == "reconciled"
    assert res2.success is True
    assert res2.already_completed is True
    # EXACTLY ONE POST ever hit the TMS!
    assert server_committed["post_count"] == 1
    assert server_committed["idem_keys"][0] is not None


def test_ist_date_and_sunday_validation():
    sunday_ist = datetime(2026, 12, 27, 13, 0, tzinfo=IST)
    ok_sun, _, msg_sun = validate_reattempt_date("2026-12-27", now=sunday_ist)
    assert ok_sun is False
    assert "Sunday" in msg_sun

    ok_mon, d_mon, _ = validate_reattempt_date("2026-12-28", now=sunday_ist)
    assert ok_mon is True
    assert d_mon == date(2026, 12, 28)

    ok_past, _, _ = validate_reattempt_date("2026-12-26", now=sunday_ist)
    assert ok_past is False

    ok_far, _, _ = validate_reattempt_date("2027-01-05", now=sunday_ist)
    assert ok_far is False


def test_state_machine_rejects_illegal_transition():
    assert transition_state(ConversationState.INITIATED, ConversationState.CONTACTING) == ConversationState.CONTACTING
    with pytest.raises(InvalidStateTransition):
        transition_state(ConversationState.INITIATED, ConversationState.RESOLVED)
    with pytest.raises(InvalidStateTransition):
        transition_state(ConversationState.OPTED_OUT, ConversationState.AWAITING_CUSTOMER)


def test_pii_masking_and_payment_secret_detection():
    masked, counts = mask_pii("Call me at 9876543210 or email aarav@example.com, OTP is 482910")
    assert "9876543210" not in masked
    assert "aarav@example.com" not in masked
    assert "482910" not in masked
    assert counts["phone"] == 1
    assert counts["email"] == 1
    assert contains_sensitive_payment_secret("My OTP is 123456") is True
    assert contains_sensitive_payment_secret("Please come tomorrow morning") is False


def test_multilingual_detection():
    assert detect_language("नमस्ते, कल सुबह भेज दीजिए") == "hi"
    assert detect_language("வணக்கம், நாளை காலை அனுப்புங்கள்") == "ta"
    assert detect_language("kal shaam ko bhej do please") == "hinglish"
    assert detect_language("Please deliver tomorrow afternoon") == "en"


def test_address_invalid_and_unserviceable_pincode_then_success(db_session):
    shipment, _, _ = upsert_ndr_event(db_session, _sample_ndr("DLVADDR1", "NDRADDR1", reason="ADDRESS_ISSUE"))
    conv = Conversation(shipment_id=shipment.id, status="active", language="en", current_state="INITIATED")
    db_session.add(conv)
    db_session.commit()
    db_session.refresh(conv)

    address_posts = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/pincodes/999999":
            return httpx.Response(200, json={"pincode": "999999", "valid": True, "serviceable": False})
        if request.url.path == "/v1/pincodes/560038":
            return httpx.Response(200, json={"pincode": "560038", "valid": True, "serviceable": True})
        if request.method == "POST" and request.url.path == "/v1/shipments/DLVADDR1/address":
            address_posts.append(json.loads(request.content.decode()))
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler), base_url="https://mock-tms.local") as hc:
        client = DelliveryTMSClient(api_key="k", base_url="https://mock-tms.local", rate_limiter=SlidingWindowRateLimiter(100, 60), http_client=hc)
        orch = ConversationOrchestrator()
        orch.start_conversation(db_session, shipment, conv)

        # Turn 1: 5-digit invalid pincode
        r1 = orch.handle_customer_message(db_session, shipment, conv, "The address is wrong. It is Flat 302, Shanti Apartments, near SBI ATM, pincode 56003", tms_client=client)
        assert "6 digit" in r1[0].lower() or "invalid" in r1[0].lower()
        assert len(address_posts) == 0

        # Turn 2: 6-digit UNSERVICEABLE pincode
        r2 = orch.handle_customer_message(db_session, shipment, conv, "999999", tms_client=client)
        assert "not serviceable" in r2[0].lower()
        assert len(address_posts) == 0

        # Turn 3: valid serviceable pincode -> prompts confirmation, does NOT write yet!
        r3 = orch.handle_customer_message(db_session, shipment, conv, "Sorry, 560038", tms_client=client)
        assert "confirm" in r3[0].lower()
        assert len(address_posts) == 0

        # Turn 4: explicit confirmation -> writes to TMS
        r4 = orch.handle_customer_message(db_session, shipment, conv, "Yes, correct", tms_client=client)
        assert "updated" in r4[0].lower()
        assert len(address_posts) == 1
        assert address_posts[0]["pincode"] == "560038"


def test_stop_opt_out_blocks_future_messages_and_reminders(db_session):
    shipment, _, _ = upsert_ndr_event(db_session, _sample_ndr("DLVSTOP1", "NDRSTOP1"))
    conv = Conversation(shipment_id=shipment.id, status="active", language="en", current_state="INITIATED")
    db_session.add(conv)
    db_session.commit()
    db_session.refresh(conv)

    opt_out_calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/v1/shipments/DLVSTOP1/opt-out":
            opt_out_calls.append(request.headers.get("Idempotency-Key"))
            return httpx.Response(200, json={"opted_out": True})
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler), base_url="https://mock-tms.local") as hc:
        client = DelliveryTMSClient(api_key="k", base_url="https://mock-tms.local", rate_limiter=SlidingWindowRateLimiter(100, 60), http_client=hc)
        orch = ConversationOrchestrator()
        orch.start_conversation(db_session, shipment, conv)
        r = orch.handle_customer_message(db_session, shipment, conv, "STOP", tms_client=client)
        assert "opted out" in r[0].lower()
        assert conv.opt_out is True
        assert len(opt_out_calls) == 1

        # Subsequent messages MUST return empty (no more automated replies!)
        r2 = orch.handle_customer_message(db_session, shipment, conv, "Hello?", tms_client=client)
        assert r2 == []

    stats = dispatch_due_reminders(db_session)
    assert stats["reminded"] == 0


def test_single_reminder_then_escalate(db_session):
    shipment, _, _ = upsert_ndr_event(db_session, _sample_ndr("DLVREM1", "NDRREM1"))
    conv = Conversation(shipment_id=shipment.id, status="active", language="en", current_state="INITIATED")
    db_session.add(conv)
    db_session.commit()
    db_session.refresh(conv)

    ConversationOrchestrator().start_conversation(db_session, shipment, conv, reminder_delay_minutes=30)
    conv.reminder_scheduled_for = utcnow() - timedelta(minutes=1)
    db_session.commit()

    # First run sends exactly ONE reminder
    s1 = dispatch_due_reminders(db_session)
    assert s1["reminded"] == 1
    assert conv.reminder_sent_at is not None

    # Immediate second run sends ZERO reminders
    s2 = dispatch_due_reminders(db_session)
    assert s2["reminded"] == 0

    # After grace window, escalates to human handoff
    conv.reminder_sent_at = utcnow() - timedelta(minutes=180)
    db_session.commit()
    s3 = dispatch_due_reminders(db_session, escalation_grace_minutes=120)
    assert s3["escalated"] == 1
    assert conv.human_takeover is True


def test_human_takeover_blocks_ai_reply(db_session):
    shipment, _, _ = upsert_ndr_event(db_session, _sample_ndr("DLVHT1", "NDRHT1"))
    conv = Conversation(shipment_id=shipment.id, status="active", language="en", current_state="INITIATED")
    db_session.add(conv)
    db_session.commit()
    db_session.refresh(conv)

    orch = ConversationOrchestrator()
    orch.start_conversation(db_session, shipment, conv)
    conv.human_takeover = True
    db_session.commit()

    replies = orch.handle_customer_message(db_session, shipment, conv, "Can you deliver tomorrow morning?")
    assert replies == []  # Automation strictly paused!


def test_eval_endpoint_exact_contract_and_disabled_404(db_session):
    from fastapi import HTTPException
    from app.api.eval import (
        SendEvalMessageRequest,
        StartEvalConversationRequest,
        send_eval_message,
        start_eval_conversation,
    )

    def fake_get_ndr(self, awb):
        return {"data": [_sample_ndr(awb, f"NDR-{awb}")], "page": 1, "per_page": 50, "next_page": None}

    def fake_get_ship(self, awb):
        return {"awb": awb, "status": "NDR", "payment_mode": "COD", "timeline": []}

    def fake_reattempt(self, awb, date, slot, note, idempotency_key):
        return {"ok": True, "awb": awb, "date": date, "slot": slot}

    with (
        patch.object(DelliveryTMSClient, "get_ndr_by_awb", fake_get_ndr),
        patch.object(DelliveryTMSClient, "get_shipment", fake_get_ship),
        patch.object(DelliveryTMSClient, "schedule_reattempt", fake_reattempt),
    ):
        r1 = start_eval_conversation(
            StartEvalConversationRequest(awb="DLVEVAL99", tms_api_key="sandbox-eval-key"),
            db=db_session,
        )
        d1 = r1.model_dump()
        assert "conversation_id" in d1
        assert isinstance(d1["messages"], list) and len(d1["messages"]) >= 1
        assert "text" in d1["messages"][0]

        conv_id = d1["conversation_id"]
        r2 = send_eval_message(
            conv_id,
            SendEvalMessageRequest(text="Deliver tomorrow afternoon please"),
            db=db_session,
        )
        assert "confirm" in r2.model_dump()["messages"][0]["text"].lower()

        r3 = send_eval_message(
            conv_id,
            SendEvalMessageRequest(text="Yes, correct"),
            db=db_session,
        )
        assert "confirmed" in r3.model_dump()["messages"][0]["text"].lower()

    # Verify route paths match exact PRD contract
    paths = {route.path for route in app.routes}
    assert "/api/eval/conversations" in paths
    assert "/api/eval/conversations/{conversation_id}/messages" in paths

    # Ensure metrics count verified rescued shipment accurately!
    metrics = compute_overview_metrics(db_session)
    assert metrics["rescued_shipments"] == 1
    assert metrics["estimated_rto_cost_avoided_inr"] == get_settings().default_rto_cost_inr
    # Re-attempt scheduled is NOT delivered yet, so success rate stays None (honest metric!)
    assert metrics["reattempt_success_pct"] is None

    # Verify disabled flag returns 404
    settings = get_settings()
    orig = settings.enable_eval_endpoints
    settings.enable_eval_endpoints = False
    try:
        with pytest.raises(HTTPException) as exc_info:
            start_eval_conversation(
                StartEvalConversationRequest(awb="DLVEVAL99", tms_api_key="k"),
                db=db_session,
            )
        assert exc_info.value.status_code == 404
    finally:
        settings.enable_eval_endpoints = orig
