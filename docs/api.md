# API Reference — Dellivery NDR Rescue Intelligence

## Mandatory Evaluation Contract (`ENABLE_EVAL_ENDPOINTS=true`)

### `POST /api/eval/conversations`
Request:
```json
{
  "awb": "DLVS59F22890",
  "tms_api_key": "your-sandbox-key"
}
```
Response:
```json
{
  "conversation_id": "uuid",
  "messages": [{ "text": "Hi ... how would you like to proceed?" }]
}
```

### `POST /api/eval/conversations/{conversation_id}/messages`
Request:
```json
{
  "text": "Deliver tomorrow afternoon please"
}
```
Response:
```json
{
  "messages": [{ "text": "Just to confirm: should I schedule a re-attempt on 2026-12-28 in the afternoon slot?" }]
}
```
Returns `404` when `ENABLE_EVAL_ENDPOINTS=false`. Write-backs complete and reconcile before returning confirmation.

## Operations & Customer Chat Endpoints
- `GET /health`, `GET /ready`, `GET /metrics`
- `POST /api/auth/login`, `GET /api/auth/me`
- `GET /api/overview?start_date=&end_date=&brand_id=`
- `GET /api/analytics`
- `GET /api/monitoring`
- `GET /api/ndrs?page=1&per_page=20&search=&reason=&language=&status=&outcome=&human_takeover=&pending_writeback=`
- `GET /api/shipments/{awb}`
- `POST /api/tms/sync`
- `POST /api/tms/sandbox-ndr`
- `POST /api/webhooks/tms`
- `GET /api/conversations`, `POST /api/conversations`, `GET /api/conversations/{id}`
- `POST /api/conversations/{id}/takeover`, `/resume`, `/reply`, `/close`
- `GET /api/chat/{id}`, `POST /api/chat/{id}/messages`
- `GET /api/brands`, `PATCH /api/brands/{id}`
- `GET /api/stream` (SSE real-time events)
