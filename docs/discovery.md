# Dellivery NDR Rescue Intelligence — Discovery Document

**Date:** 2026-12-27 (IST)  
**Data source transparency:** Separate `pilot-pack/` files (client brief, kickoff transcript, and 300 sample customer conversations) were not supplied in the workspace. All dataset metrics below are computed directly from the **live Dellivery TMS sandbox tenant `t8705139d`** (`https://d2fx6o52qv8n2b.cloudfront.net`, 2,000 open NDR events ingested via 40 paginated requests on 2026-12-27). No conversation-dataset statistics are fabricated.

## 1. Business Problem
Failed Cash-on-Delivery (COD) deliveries drive avoidable Return-to-Origin (RTO) freight charges (assumed baseline **₹150–₹200/shipment**, default **₹175** configurable), inventory lock-up, and poor buyer retention across Indian D2C brands. In the inspected live sandbox snapshot alone, **2,000 open COD NDRs** represent **₹18,52,500** in order value at risk (average COD ticket **₹926.25**, range **₹199–₹1,649**).

## 2. Stakeholders & Users
- **Operations Leadership:** Track rescue rate, RTO cost avoided, reason/language trends, and agent SLA health.
- **NDR Ops Agents:** Manage exceptions, review transcripts, take over escalated conversations, pause/resume AI, and verify TMS write-backs.
- **D2C Brand Managers (10 observed brands):** Configure tone, allowed actions, supported languages, reminder delays, and RTO cost assumptions.
- **End Customers:** Resolve failed deliveries quickly in their preferred language (English, Hindi, Hinglish, Tamil) via a WhatsApp-style interface.
- **Automated Evaluator:** Exercises `/api/eval/conversations` and `/api/eval/conversations/{id}/messages` with a fresh TMS sandbox key.

## 3. Current Manual Workflow vs. Proposed AI-Assisted Workflow
- **Current (Manual):** Courier logs NDR → ops team exports spreadsheets → delayed daytime calling in English/Hindi → missed callbacks, manual address edits without pincode checks, unlogged refusals → duplicate reattempts or premature RTO.
- **Proposed (AI-Assisted):** TMS NDR ingested (`GET /v1/ndr` paginated or `POST /v1/webhooks`) → deduplicated by `ndr_id` → contextual multilingual opening message → deterministic state-machine conversation (LLM understands language/intent; backend enforces rules, date/pincode validation, PII masking, STOP opt-out, single reminder) → explicit customer confirmation → persistent outbox with `Idempotency-Key` + lost-response reconciliation → verified TMS write-back → complete chronological timeline and real-data dashboard.

## 4. Real Live Dataset Analysis (2,000 Open NDR Events — Tenant `t8705139d`)

| Dimension | Real Observed Breakdown |
| :--- | :--- |
| **Total open NDRs / Unique AWBs** | `2,000` events / `2,000` unique AWBs (`0` closed) across `2026-12-22` to `2026-12-27` |
| **Payment mode** | `COD`: `2,000` (100%) — avg ₹926.25, min ₹199, max ₹1,649, total ₹18,52,500 |
| **Attempt number** | Attempt 2: `1,015` (50.75%), Attempt 1: `985` (49.25%) |
| **Reason codes & courier remarks** | `CUSTOMER_NOT_REACHABLE`: `757` (37.85%, *"Phone switched off, no answer at door"*) · `ADDRESS_ISSUE`: `462` (23.10%, missing house no., landmark needed, pincode mismatch) · `FUTURE_DELIVERY_REQUESTED`: `270` (13.50%, *"Customer asked to come later"*) · `CUSTOMER_REFUSED`: `266` (13.30%, *"Refused at door"*, *"Customer says not ordered"*) · `COD_NOT_READY`: `245` (12.25%, *"Customer did not have cash"*) |
| **Preferred language** | `hi`: `675` (33.75%) · `null` (must detect dynamically!): `613` (30.65%) · `en`: `452` (22.60%) · `ta`: `260` (13.00%) |
| **Brands (10)** | The Souled Store (232), Bombay Shaving Co (215), boAt (201), Lenskart Lite (201), Sugar Cosmetics (200), Snitch (199), Wakefit (198), Bewakoof (196), Plum (194), Mamaearth (164) |
| **Cities (10)** | Hyderabad (218), Delhi (211), Bengaluru (209), Pune (209), Lucknow (205), Patna (204), Mumbai (198), Chennai (196), Coimbatore (185), Jaipur (165) |
| **Observed API reliability** | **3 transient HTTP 500s** (`{"error":{"code":"INTERNAL","message":"Upstream timeout"}}`) in 40 read pages (**7.5%** read failure rate) — all recovered cleanly via retry. |

## 5. Success Metrics (Backend-Computed, Zero Fabrication)
- **Contact rate:** Unique shipments with ≥1 outbound message ÷ eligible unique NDR shipments.
- **Resolution rate:** Resolved conversations ÷ contacted conversations.
- **Rescue rate:** TMS-verified rescued shipments (`reattempt`, `address`, or `prepaid` confirmed/reconciled) ÷ eligible NDR shipments. Never counted from customer reply alone.
- **Reattempt success:** Reattempted shipments later marked delivered ÷ shipments with confirmed reattempts.
- **Time to resolve:** `closed_at - started_at`.
- **Estimated RTO cost avoided:** Verified rescued shipments × configurable RTO cost (default **₹175**, range ₹150–₹200, clearly labeled as estimated).

## 6. Scope, Non-Scope & Technical Dependencies
- **In scope (5-day pilot):** Real TMS integration with rate limiting/retry/outbox/reconciliation, exact eval API contract, 15-state deterministic agent machine, EN/HI/Hinglish/TA support, STOP opt-out, single reminder worker, human takeover, operations console + WhatsApp-style customer chat, Prometheus/Grafana/Docker Compose, automated backend/conversation/E2E tests.
- **Out of scope:** Live WhatsApp Business BSP templates, payment gateway checkout/card/OTP collection, fake voice calling (architecture documented only), carrier pickup webhooks beyond `/v1/webhooks`.
- **Dependencies:** Live TMS sandbox (`https://d2fx6o52qv8n2b.cloudfront.net`), PostgreSQL 16 (SQLite supported for zero-infra local tests), Redis 7, Celery worker, optional LLM provider API key (deterministic engine active when unset).

## 7. Operational Risks & Unresolved Assumptions
- **Risk — Lost write responses & flaky 5xx:** Solved via persistent `tms_operations` outbox, stable `Idempotency-Key`, and `GET /v1/shipments/{awb}` reconciliation before retrying.
- **Risk — 30 req/min rate limit:** Solved via process-wide sliding-window limiter (default 28 req/min/key hash) + honoring `Retry-After` on 429.
- **Risk — IST Sunday delivery ban:** Today (`2026-12-27`) is **Sunday**; backend rejects Sundays and dates outside `[today, today+3]` IST before calling TMS.
- **Risk — Null preferred language (30.65% of live NDRs):** Language is re-detected from every customer message with native-script and transliteration support (Hindi, Hinglish, Tamil, English).
- **Assumption / Open Item:** The 300 sample conversations, client brief, and kickoff transcript were not included in the workspace; evaluation harness runs against synthetic/multi-turn conversation test suites covering all PRD edge cases and can ingest a 300-conversation JSONL file once provided.
