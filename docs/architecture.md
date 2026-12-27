# Architecture — Dellivery NDR Rescue Intelligence

## 1. High-Level System Architecture

```mermaid
flowchart LR
    TMS["Dellivery TMS Sandbox\n(30 req/min, flaky 5xx)"]
    WEB["Next.js 15 Console &\nCustomer Chat UI"]
    EVAL["Automated Evaluator\n(/api/eval/*)"]
    API["FastAPI Service\n(State Machine + Outbox)"]
    DB[("PostgreSQL 16\n(SQLite in local dev)")]
    REDIS[("Redis 7\n(Broker + PubSub)")]
    WORKER["Celery Worker\n(Outbox + Reminders)"]
    PROM["Prometheus + Grafana"]
    LLM["Optional LLM Provider\n(OpenAI / Anthropic / Gemini\nwith PII Masking)"]

    EVAL --> API
    WEB -->|REST + SSE| API
    TMS -->|Webhook / Poller| API
    API --> DB
    API --> REDIS
    API -->|Rate-Limited + Idempotent| TMS
    API -.->|Optional, PII-masked| LLM
    REDIS --> WORKER
    WORKER --> DB
    WORKER -->|Retry + Reconcile| TMS
    PROM -->|/metrics| API
```

## 2. Backend Correctness Priorities (Core Advantage)
1. **Hardened TMS Client (`app/integrations/tms_client.py`):**
   - Per-API-key-hash sliding-window limiter (`28 req/min` default).
   - Bounded exponential backoff + jitter on read 5xx/network errors.
   - `Retry-After` honoring on HTTP 429.
   - Automatic pagination until `next_page is None`.
   - Write calls raise `TMSAmbiguousWriteError` on timeout/transport/5xx — never blindly assume failure.
2. **Transactional Outbox & Lost-Response Reconciliation (`app/services/outbox_service.py`):**
   - Unique logical constraint `(awb, operation_type, payload_hash)`.
   - Deterministic UUIDv5 `Idempotency-Key` persisted **before** HTTP POST.
   - Ambiguous writes transition to `reconciling` and query `GET /v1/shipments/{awb}` (inspecting `status`, `next_attempt`, `opted_out`, `payment_mode`, `address`, and `timeline: [{at, event, detail}]`) before retrying with the **exact same key**.
   - Separate guard prevents duplicate reattempts for the same confirmed conversation outcome even if `note` changes.
3. **Controlled AI Orchestrator (`app/agents/`):**
   - **PII Masker** strips phone numbers, emails, Aadhaar/card-like digits, OTPs before any external LLM call.
   - **Language Detector** classifies `en`, `hi`, `hinglish`, and `ta` (native scripts + romanized transliteration) on every customer message.
   - **Intent & Slot Extractor** handles reattempt dates/slots, corrected address/pincode/landmark, prepaid interest, refusal, not-ordered, STOP opt-out, human escalation, abuse, off-topic, multi-intent, and mind-changes.
   - **15-State Deterministic Machine** validates every transition in Python; LLM output never executes unauthorized actions or invents confirmations.
   - **Provider-Independent LLM Adapter** supports `deterministic`, `openai`, `anthropic`, and `gemini`; clearly records actual provider/model/latency/tokens in `agent_executions`. Never claims an LLM call occurred when running deterministic fallback.
4. **Human Takeover & Concurrency Control:**
   - Conversation row tracks `human_takeover`, `opt_out`, and `version` (optimistic locking).
   - When `human_takeover=true` or `opt_out=true`, automated replies and reminders are strictly blocked at the backend layer.
5. **Single Reminder Worker (`app/workers/tasks.py`):**
   - Enforces at-most-one reminder (`reminder_sent_at IS NULL`) after configurable delay; cancels automatically on customer reply, opt-out, takeover, or close.

## 3. Database Schema & Relationships
- `brands` 1──* `shipments`
- `shipments` 1──* `ndr_events` (unique `external_event_id` deduplication)
- `shipments` 1──* `conversations`
- `conversations` 1──* `messages` (optional `client_message_id` for replay safety)
- `conversations` 1──* `outcomes` (linked to `shipment_id`, tracks `validation_status` & `tms_sync_status`)
- `shipments` 1──* `tms_operations` (persistent outbox, unique `(awb, operation_type, payload_hash)`, unique `idempotency_key`)
- `shipments` 1──* `timeline_events` (with `verification_tier`: `customer_confirmed`, `agent_proposed`, `backend_validated`, `tms_confirmed`, `system`)
- `conversations` 1──* `agent_assignments`
- `conversations` 1──* `agent_executions` (provider, model, latency, tokens, errors)
- `operator_users` & `audit_logs` (RBAC + traceability)

## 4. Security Threat Assessment
| Threat | Mitigation |
| :--- | :--- |
| Prompt injection / unauthorized tool execution | Backend state machine owns transitions and TMS execution; LLM only proposes structured intent/reply. |
| PII leakage to LLM or logs | Regex PII redaction before LLM calls; structured JSON log formatter redacts Bearer tokens, phones, emails; Fernet encryption at rest for customer phones. |
| Duplicate TMS writes on network timeout | Persistent outbox + deterministic `Idempotency-Key` + `GET /v1/shipments/{awb}` timeline reconciliation. |
| Payment credential phishing | Explicit guardrails reject card numbers/CVV/UPI PINs/OTPs and never ask for them. |
| Unauthenticated ops access | Bearer JWT / `X-API-Key` RBAC guard (`AUTH_REQUIRED=true` in production; pilot mode clearly documented). |
| CORS / XSS / SQLi | Parameterized SQLAlchemy ORM, Pydantic v2 validation, strict `ALLOWED_ORIGINS`, React escaping. |
| Secret exposure | All secrets in `.env` (gitignored); `/api/eval/*` accepts sandbox key per request and never persists or logs it. |
| Unwanted automated messaging | Backend-enforced `opt_out` flag + TMS `/opt-out` call + single reminder guard. |

## 5. Five-Day Implementation Breakdown
- **Day 1:** Discovery (live TMS inspection), monorepo scaffold, DB schema, hardened TMS client, outbox + lost-response reconciler.
- **Day 2:** 15-state agent machine, multilingual EN/HI/Hinglish/TA engine, PII masking, STOP/reminder/takeover, exact `/api/eval/*` contract.
- **Day 3:** Operations API (NDR table, inbox, takeover, analytics with real DB metrics, monitoring, SSE stream, brand config, customer chat API) + Celery worker.
- **Day 4:** Premium midnight-navy glassmorphism Next.js 15 console (Overview, NDR Table, Split-View Inbox, Analytics, Agent Monitoring, Brands/Settings) + standalone WhatsApp-style customer chat UI.
- **Day 5:** Comprehensive backend, conversation, lost-response idempotency, frontend, and Playwright E2E tests; Docker Compose, Prometheus/Grafana, GitHub Actions CI, README & screenshots.
