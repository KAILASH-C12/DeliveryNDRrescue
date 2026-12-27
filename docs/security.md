# Security & Privacy Controls

1. **PII Masking Before External AI Calls:** `app/agents/pii_masker.py` strips Indian mobile numbers, emails, Aadhaar numbers, card numbers, and OTP/CVV/PIN values before sending prompts to OpenAI, Anthropic, or Gemini.
2. **Encryption at Rest:** Customer phone numbers are encrypted using Fernet symmetric encryption (`PII_ENCRYPTION_KEY`) in `shipments.customer_phone_encrypted`. API responses expose masked phone displays only (e.g. `******3210`).
3. **Structured Log Redaction:** `app/core/logging.py` redacts Bearer tokens, phone numbers, emails, and secret field names in JSON logs.
4. **Ephemeral Evaluation Key Handling:** `tms_api_key` passed to `/api/eval/conversations` is held only in a TTL-bounded in-memory map and never persisted to PostgreSQL or logged.
5. **Payment Credential Guardrails:** The agent never requests card details, CVV, UPI PINs, passwords, or OTPs and actively warns customers if they accidentally paste them.
6. **Backend-Enforced Authorization & State Integrity:** LLM output never executes TMS writes or bypasses the 15-state transition allow-list.
7. **Brand Promise Guardrail:** Explicit refusal of discount, refund, and free-delivery demands (verified 17/17 on `sample_conversations.jsonl`).
8. **STOP Opt-Out & Single Reminder:** Backend immediately sets `opt_out=true`, invokes `POST /v1/shipments/{awb}/opt-out`, and blocks all future automated and manual outbound sends.
9. **Auth & Transport Hardening:** Bearer HS256 JWT + `X-API-Key` RBAC guard (`AUTH_REQUIRED=true` in production), CORS origin allow-list, HTTP rate limiting, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`.
