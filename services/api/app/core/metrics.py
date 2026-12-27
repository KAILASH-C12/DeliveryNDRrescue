from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS_TOTAL = Counter(
    "dellivery_http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)
HTTP_REQUEST_LATENCY = Histogram(
    "dellivery_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
)
TMS_REQUESTS_TOTAL = Counter(
    "dellivery_tms_requests_total",
    "Total requests sent to Dellivery TMS",
    ["method", "endpoint", "status"],
)
TMS_RETRIES_TOTAL = Counter(
    "dellivery_tms_retries_total",
    "Total TMS retries performed",
    ["endpoint", "reason"],
)
TMS_RATE_LIMIT_WAIT_SECONDS = Histogram(
    "dellivery_tms_rate_limit_wait_seconds",
    "Time spent waiting for per-key TMS rate limiter",
)
AGENT_TURNS_TOTAL = Counter(
    "dellivery_agent_turns_total",
    "Total AI conversation turns processed",
    ["provider", "language", "intent", "status"],
)
AGENT_LATENCY_SECONDS = Histogram(
    "dellivery_agent_latency_seconds",
    "Latency of agent turn processing",
    ["provider"],
)
AGENT_TOKENS_TOTAL = Counter(
    "dellivery_agent_tokens_total",
    "Total LLM tokens consumed",
    ["provider", "kind"],
)
OUTBOX_PENDING_GAUGE = Gauge(
    "dellivery_outbox_pending_operations",
    "Number of pending TMS operations in outbox",
)
