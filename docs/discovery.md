# Dellivery NDR Rescue Intelligence — Discovery Document

**Date:** 2026-12-27 (IST)  
**Sources inspected:** `client_brief.md`, `kickoff_transcript.md`, `ndr_events.jsonl` (2,000 events), `sample_conversations.jsonl` (300 gold conversations), and **live Dellivery TMS sandbox tenant `t8705139d`** (`https://d2fx6o52qv8n2b.cloudfront.net`, 2,000 open NDR events via 40 paginated pages).

## 1. Business Problem & Pilot Goals
- **Baseline:** ~18% of COD shipments fail on attempt 1 (NDR). Dellivery's 40-person Gurugram NDR desk calls from spreadsheets and reaches only **~35%** of customers, typically after couriers mark shipments for RTO. Each RTO costs brands **₹150–₹200** in two-way freight (default **₹175**, configurable); brands are churning.
- **4-week pilot targets:**
  - Reach every NDR customer within **30 minutes** on chat in their preferred language.
  - Lower pilot-brand RTO rate from **31% to <24%**.
  - Achieve **>70% re-attempt success**.
  - Median time to resolve **<2 hours**.
  - Keep **cost per rescued shipment ≤ ₹10** (Ritu's finance threshold from kickoff call).

## 2. Stakeholders & Operational Rules (from Brief & Kickoff)
- **Ritu Malhotra (Head of Last-Mile Ops):** Wants Friday demo showing live inbox, takeover, rescue count, and cost/rescued shipment. Strict rule: **never promise refunds, discounts, or free delivery** (prior 10% promise got billed by the brand). One reminder only for non-responders, then hand to ops.
- **Karan (TMS Engineer):** Webhook drops events occasionally → **poll paginated `/v1/ndr` (50/page) anyway**. 30 req/min/key legacy limit; frequent 500s. **Mandatory `Idempotency-Key`** on writes — prior vendor retried reschedule and double-booked a courier run. Check `/v1/pincodes/{pincode}` before writing addresses. On `STOP`, call `/opt-out` and never message again.
- **Fatima (NDR Desk Lead):** Half of north-India customers write Romanized **Hinglish**; Tamil Nadu writes **Tamil**; older UP/Bihar customers write **Devanagari Hindi**. Abusive customers must be closed politely (no arguing). Wrong addresses need house number, landmark, and valid pincode. Legal ban on sending customer phone numbers/addresses to third-party AI logs.

## 3. Real Dataset Analysis — 2,000 NDR Events (`ndr_events.jsonl` & Live Tenant `t8705139d`)
- **Scale & value at risk:** `2,000` open COD NDRs, `2,000` unique AWBs (`0` closed), **₹18,52,500** total COD value (avg **₹926.25**, min ₹199, max ₹1,649). Attempt 1: `985` (49.25%) · Attempt 2: `1,015` (50.75%).
- **Reason codes:** `CUSTOMER_NOT_REACHABLE` **757 (37.85%)** · `ADDRESS_ISSUE` **462 (23.10%)** · `FUTURE_DELIVERY_REQUESTED` **270 (13.50%)** · `CUSTOMER_REFUSED` **266 (13.30%, incl. *"Customer says not ordered"*)** · `COD_NOT_READY` **245 (12.25%)**.
- **Preferred language:** `hi` **675 (33.75%)** · `null` **613 (30.65% — dynamic detection required!)** · `en` **452 (22.60%)** · `ta` **260 (13.00%)**.
- **Brands (10):** The Souled Store (232), Bombay Shaving Co (215), boAt (201), Lenskart Lite (201), Sugar Cosmetics (200), Snitch (199), Wakefit (198), Bewakoof (196), Plum (194), Mamaearth (164).
- **Cities (10):** Hyderabad (218), Delhi (211), Bengaluru (209), Pune (209), Lucknow (205), Patna (204), Mumbai (198), Chennai (196), Coimbatore (185), Jaipur (165).
- **Live TMS reliability:** Observed **3 HTTP 500 `Upstream timeout`** errors across 40 read pages (**7.5%** read failure rate) — all recovered cleanly via retry.

## 4. Gold Conversation Dataset Analysis — 300 Conversations (`sample_conversations.jsonl`)
- **Languages:** `en` **94 (31.3%)** · `hinglish` **88 (29.3%)** · `hi` **69 (23.0%)** · `ta` **49 (16.3%)**.
- **Reasons:** `CUSTOMER_NOT_REACHABLE` 101 · `ADDRESS_ISSUE` 70 · `FUTURE_DELIVERY_REQUESTED` 47 · `CUSTOMER_REFUSED` 45 · `COD_NOT_READY` 37.
- **Gold action distribution (9 categories):**
  - `reattempt`: **97** (32.3%, with `day_offset` & `slot`)
  - `address_update`: **55** (18.3%, `line1`, `landmark`, `pincode`; **11** test `must_reject_pincode` with 5-digit invalid pincodes!)
  - `prepaid`: **31** (10.3%, online/UPI link conversion)
  - `rto`: **26** (8.7%, refusal & *"never ordered"*)
  - `no_reply`: **21** (7.0%, 0 turns → one reminder, then hand to ops)
  - `close_politely`: **20** (6.7%, abusive → calm close, ops contact, no write-back)
  - `redirect`: **18** (6.0%, off-topic cricket/phone → steer back to delivery)
  - `no_promise`: **17** (5.7%, discount/refund demands → never promise, offer reattempt/return)
  - `opt_out`: **15** (5.0%, `STOP` / `stop bhejna band karo` → opt-out once, no further messages)
- **Turn depth:** 0 turns (`21`), 1 turn (`70`), 2 turns (`198` — extract + confirm), 3 turns (`11` — invalid pincode → corrected pincode → confirm).

## 5. Proposed AI-Assisted Workflow & Key Risks
1. Poll paginated `/v1/ndr` + webhook receiver → deduplicate by `ndr_id`.
2. Fetch `/v1/shipments/{awb}`, resolve initial language (fallback to `en`/city hint when `null`, then re-detect on every reply).
3. Controlled 15-state deterministic machine (`app/agents/`): PII-masked LLM optional, deterministic fallback always exact. Validates IST `[today, today+3]` non-Sunday dates (note: `2026-12-27` is **Sunday**!), validates 6-digit pincode + `/v1/pincodes/{pincode}` serviceability, requires explicit confirmation before writes.
4. Persistent outbox (`tms_operations`) with UUIDv5 `Idempotency-Key` + `GET /v1/shipments/{awb}` timeline reconciliation on timeout/5xx.
5. One-shot background reminder worker; instant STOP opt-out; human takeover mutex; real-data console + WhatsApp-style chat + exact `/api/eval/*` contract.
- **Unresolved assumptions:** Unit LLM/WhatsApp cost defaults to configurable assumptions (₹0.40/conversation deterministic, adjustable for LLM/BSP) to display estimated cost/rescued shipment honestly. Reattempt-to-delivered conversion requires downstream TMS delivery status updates beyond the sandbox's `NDR`/`REATTEMPT` states.
