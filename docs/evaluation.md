# Evaluation Report

## 1. 300 Gold Customer Conversation Harness (`sample_conversations.jsonl`)
Command: `python services/api/tests/eval_gold_300.py`

| Action | Passed | Total | Accuracy |
| :--- | :---: | :---: | :---: |
| `reattempt` (date offset + slot + confirm) | 97 | 97 | **100.0%** |
| `address_update` (line1 + landmark + pincode + 11 invalid pincode rejections) | 55 | 55 | **100.0%** |
| `prepaid` | 31 | 31 | **100.0%** |
| `rto` (refused & not ordered) | 26 | 26 | **100.0%** |
| `no_reply` (single reminder then escalate) | 21 | 21 | **100.0%** |
| `close_politely` (abuse) | 20 | 20 | **100.0%** |
| `redirect` (off-topic) | 18 | 18 | **100.0%** |
| `no_promise` (discount/refund demands) | 17 | 17 | **100.0%** |
| `opt_out` (`STOP` & Hinglish opt-out) | 15 | 15 | **100.0%** |
| **TOTAL** | **300** | **300** | **100.00%** |

## 2. Backend Correctness Suite (`pytest services/api/tests/test_backend.py -v`)
Result: **13/13 PASSED (2.06s)** covering NDR deduplication, pagination, 429 `Retry-After`, 500 retry, sliding-window rate limiter, **lost-write-response reconciliation without duplicate POST**, IST/Sunday validation, state machine transition allow-list, PII masking, multilingual detection, invalid & unserviceable pincode flow, STOP opt-out, single reminder + escalation, human takeover mutex, and exact `/api/eval/*` contract + 404 when disabled.

## 3. Live Dellivery TMS Sandbox Verification
Verified live against `https://d2fx6o52qv8n2b.cloudfront.net`:
- Full pagination: **2,000 open NDR events** fetched across 40 pages; **3 transient HTTP 500s recovered cleanly**.
- End-to-end live write-back: Created fresh NDR `DLVS59F22890` → Hindi opening → Hinglish request `"Kal dopahar bhej do please"` → `"Haan sahi hai"` → `POST /v1/shipments/DLVS59F22890/reattempt` → confirmed via `GET /v1/shipments/DLVS59F22890` (`status: "REATTEMPT_SCHEDULED"`, `next_attempt: {"date": "2026-12-28", "slot": "afternoon"}`, skipping Sunday `2026-12-27` IST).
