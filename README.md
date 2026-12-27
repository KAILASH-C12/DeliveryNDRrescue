# Dellivery — NDR Rescue Intelligence

Enterprise AI-powered logistics recovery platform that reduces failed Cash-on-Delivery (COD) deliveries and Return-to-Origin (RTO) through controlled multilingual customer conversations (`EN`, `HI`, `Hinglish`, `TA`) and **idempotent, loss-tolerant Dellivery TMS integration**.

> Built backend-correctness first, glassmorphism presentation second.

## 1. Business Problem & Pilot Impact Target
- ~18% of COD shipments fail on attempt 1 (NDR). Manual Gurugram desk calling reaches ~35% of customers after couriers mark RTO.
- Each RTO costs **₹150–₹200** in two-way freight (default **₹175**, configurable per brand).
- **2,000 real NDR events** in the supplied pack & live sandbox represent **₹18,52,500 COD value at risk** across 10 D2C brands.
- Pilot targets: reach within 30 min · RTO 31% → <24% · re-attempt success >70% · median TTR <2h · cost/rescued shipment ≤₹10.

## 2. Key Architecture & Correctness Guarantees
- **Hardened TMS Client** (`services/api/app/integrations/tms_client.py`): per-key sliding-window rate limiter (28 req/min under legacy 30/min limit), `Retry-After` handling on HTTP 429, bounded exponential backoff + jitter on read 5xx, automatic pagination until `next_page is null`.
- **Transactional Outbox & Lost-Write-Response Reconciliation** (`services/api/app/services/outbox_service.py`): deterministic UUIDv5 `Idempotency-Key` persisted **before** HTTP POST. On network timeout/dropped response/5xx, reconciles against live `GET /v1/shipments/{awb}` (`next_attempt`, `opted_out`, `timeline`) before retrying with the **same key** — never double-books a courier run.
- **Controlled 15-State AI Agent** (`services/api/app/agents/`): deterministic state machine owns transitions and TMS execution; detects `en` / `hi` / `hinglish` / `ta` on every customer reply; validates IST `[today, today+3]` non-Sunday dates and 6-digit pincode serviceability; enforces explicit customer confirmation, brand no-promise guardrail, STOP opt-out, single reminder worker, and human takeover mutex.
- **Provider-Independent LLM Adapter**: supports `deterministic` (zero-cost rule engine active when no key is set), `openai`, `anthropic`, and `gemini`, with mandatory PII masking and truthful provider attribution.
- **Exact Evaluation API Contract**: `POST /api/eval/conversations` and `POST /api/eval/conversations/{id}/messages` gated by `ENABLE_EVAL_ENDPOINTS=true` (returns `404` when disabled).

## 3. Repository Structure
```text
DeliveryNDRrescue/
├── apps/web/                 # Next.js 15 midnight-navy glassmorphism console + /chat/[id]
├── services/api/             # FastAPI + SQLAlchemy 2 + Alembic + Celery + Pytest
├── docs/                     # discovery, architecture, api, security, evaluation, IMPLEMENTATION_STATUS
├── infra/                    # Prometheus & Grafana provisioning
├── scripts/seed_from_tms.py  # Real TMS / ndr_events.jsonl ingestion script
├── docker-compose.yml        # Full stack (web, api, worker, postgres, redis, prometheus, grafana)
└── .github/workflows/ci.yml  # Automated backend + 300-convo + frontend CI
```

## 4. Verified Results
- **300/300 (100.00%)** on the supplied `sample_conversations.jsonl` gold evaluation harness.
- **13/13 PASSED** backend pytest suite (incl. lost-write-response reconciliation, rate limiter, 429/500 retry, IST Sunday ban, invalid/unserviceable pincodes, STOP, single reminder, takeover, PII masking, exact eval contract).
- **Live Dellivery TMS Sandbox Verified**: 2,000 events paginated across 40 pages (3 transient HTTP 500s recovered); live fresh NDR `DLVS59F22890` created → Hindi opening → Hinglish turn → confirmation → verified `REATTEMPT_SCHEDULED` (`2026-12-28 afternoon`) on `GET /v1/shipments/DLVS59F22890`.

## 5. Quick Start

### Docker Compose (Recommended)
```bash
cp .env.example .env
# Add your TMS_API_KEY (create via POST https://d2fx6o52qv8n2b.cloudfront.net/v1/sandbox/tenants)
docker compose up --build
```
- Operations Console: `http://localhost:3000`
- FastAPI / OpenAPI Docs: `http://localhost:8000/docs`
- Prometheus: `http://localhost:9090` · Grafana: `http://localhost:3001`

### Local Development
```bash
# Backend
cd services/api
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Ingest real NDRs (from pilot pack or live TMS)
SEED_MODE=pilot_pack SEED_LIMIT=250 python scripts/seed_from_tms.py

# Frontend
cd apps/web
npm install --legacy-peer-deps
npm run dev
```

### Testing & Evaluation
```bash
pytest services/api/tests/test_backend.py -v
python services/api/tests/eval_gold_300.py
```

## 6. Evaluation Endpoint Examples
```bash
# Start conversation
curl -X POST http://localhost:8000/api/eval/conversations \
  -H "Content-Type: application/json" \
  -d '{"awb":"DLVS59F22890","tms_api_key":"<YOUR_SANDBOX_KEY>"}'

# Send customer turn
curl -X POST http://localhost:8000/api/eval/conversations/<CONVERSATION_ID>/messages \
  -H "Content-Type: application/json" \
  -d '{"text":"Kal dopahar bhej do please"}'
```

## 7. Security & Limitations
- See [docs/security.md](docs/security.md) for PII masking, encryption at rest, log redaction, payment-secret guardrails, and RBAC.
- Re-attempt success rate requires downstream delivered-status updates beyond the sandbox's `REATTEMPT_SCHEDULED` state; displayed as `—` rather than fabricated.
- Voice calling is intentionally omitted rather than faked.
