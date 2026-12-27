import hashlib
import logging
import random
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

import httpx

from app.core.config import get_settings
from app.core.logging import correlation_id_var
from app.core.metrics import TMS_RATE_LIMIT_WAIT_SECONDS, TMS_REQUESTS_TOTAL, TMS_RETRIES_TOTAL
from app.core.rate_limiter import RateLimitExceeded, SlidingWindowRateLimiter

logger = logging.getLogger(__name__)


class TMSError(Exception):
    def __init__(self, message: str, status_code: Optional[int] = None, response_body: Any = None):
        self.status_code = status_code
        self.response_body = response_body
        super().__init__(message)


class TMSClientError(TMSError):
    """Definitive 4xx error (validation / auth / not found). Do not blindly retry."""


class TMSRateLimitError(TMSError):
    """429 Too Many Requests after retries or local limiter timeout."""

    def __init__(self, message: str, retry_after: float = 2.0):
        self.retry_after = retry_after
        super().__init__(message, status_code=429)


class TMSTransientError(TMSError):
    """Transient 5xx or network error on a safe/read request."""


class TMSAmbiguousWriteError(TMSError):
    """Raised when a write timed out, dropped, or returned 5xx — TMS may have committed it."""


@dataclass
class TMSResponse:
    status_code: int
    data: Dict[str, Any]
    correlation_id: str
    attempts: int


# Process-wide per-key limiter (28/min leaves headroom under TMS 30/min cap)
_default_rate_limiter = SlidingWindowRateLimiter(max_requests=28, window_seconds=60.0)


class DelliveryTMSClient:
    """Hardened client for the Dellivery TMS API with rate limiting, retries, and idempotency."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        max_retries: Optional[int] = None,
        rate_limiter: Optional[SlidingWindowRateLimiter] = None,
        http_client: Optional[httpx.Client] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ):
        settings = get_settings()
        self.base_url = (base_url or settings.tms_base_url).rstrip("/")
        self._api_key = (api_key if api_key is not None else settings.tms_api_key).strip()
        self.timeout_seconds = timeout_seconds or settings.tms_timeout_seconds
        self.max_retries = max_retries if max_retries is not None else settings.tms_max_retries
        self._rate_limiter = rate_limiter or SlidingWindowRateLimiter(
            max_requests=settings.tms_rate_limit_per_minute, window_seconds=60.0
        ) if rate_limiter is None and api_key == "isolated" else (rate_limiter or _default_rate_limiter)
        self._sleep = sleep_fn
        self._external_client = http_client

    @property
    def _key_hash(self) -> str:
        if not self._api_key:
            return "anonymous"
        return hashlib.sha256(self._api_key.encode("utf-8")).hexdigest()[:16]

    def _get_client(self) -> httpx.Client:
        if self._external_client is not None:
            return self._external_client
        return httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(connect=5.0, read=self.timeout_seconds, write=self.timeout_seconds, pool=5.0),
        )

    def _headers(self, idempotency_key: Optional[str] = None, corr_id: Optional[str] = None, auth: bool = True) -> Dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-Correlation-ID": corr_id or correlation_id_var.get("-") or str(uuid.uuid4()),
        }
        if auth and self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    def _backoff_delay(self, attempt: int) -> float:
        base = min(6.0, 0.4 * (2 ** (attempt - 1)))
        jitter = random.uniform(0.05, 0.35)
        return base + jitter

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        idempotency_key: Optional[str] = None,
        is_write: bool = False,
        auth: bool = True,
    ) -> TMSResponse:
        if auth and not self._api_key:
            raise TMSClientError("TMS_API_KEY is not configured.", status_code=401)

        corr_id = correlation_id_var.get("-")
        if corr_id in ("", "-"):
            corr_id = str(uuid.uuid4())

        # Normalize endpoint label for Prometheus cardinality safety
        metric_endpoint = path.split("?")[0]
        parts = metric_endpoint.split("/")
        if len(parts) >= 4 and parts[2] == "shipments":
            parts[3] = "{awb}"
            metric_endpoint = "/".join(parts)
        elif len(parts) >= 4 and parts[2] == "pincodes":
            parts[3] = "{pincode}"
            metric_endpoint = "/".join(parts)

        owns_client = self._external_client is None
        client = self._get_client()
        try:
            last_exc: Optional[Exception] = None
            for attempt in range(1, self.max_retries + 2):
                try:
                    waited = self._rate_limiter.acquire(self._key_hash, block=True, max_wait=20.0)
                    if waited > 0:
                        TMS_RATE_LIMIT_WAIT_SECONDS.observe(waited)
                except RateLimitExceeded as exc:
                    raise TMSRateLimitError(str(exc), retry_after=exc.retry_after) from exc

                try:
                    resp = client.request(
                        method=method,
                        url=path,
                        params=params,
                        json=json_body,
                        headers=self._headers(idempotency_key=idempotency_key, corr_id=corr_id, auth=auth),
                    )
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_exc = exc
                    TMS_REQUESTS_TOTAL.labels(method=method, endpoint=metric_endpoint, status="network_error").inc()
                    logger.warning(
                        "TMS transport/timeout error",
                        extra={"extra_fields": {"endpoint": metric_endpoint, "attempt": attempt, "is_write": is_write}},
                    )
                    if is_write:
                        # CRITICAL: never assume a timed-out write failed! Surface to reconciler.
                        raise TMSAmbiguousWriteError(
                            f"Ambiguous network failure on {method} {metric_endpoint}: {exc.__class__.__name__}"
                        ) from exc
                    if attempt <= self.max_retries:
                        TMS_RETRIES_TOTAL.labels(endpoint=metric_endpoint, reason="network_error").inc()
                        self._sleep(self._backoff_delay(attempt))
                        continue
                    raise TMSTransientError(f"TMS request failed after retries: {exc}") from exc

                status_label = str(resp.status_code)
                TMS_REQUESTS_TOTAL.labels(method=method, endpoint=metric_endpoint, status=status_label).inc()

                if resp.status_code == 429:
                    retry_after_raw = resp.headers.get("Retry-After", "2")
                    try:
                        retry_after = max(0.2, min(15.0, float(retry_after_raw)))
                    except ValueError:
                        retry_after = 2.0
                    if attempt <= self.max_retries:
                        TMS_RETRIES_TOTAL.labels(endpoint=metric_endpoint, reason="429").inc()
                        logger.warning(
                            "TMS rate limited (429), honoring Retry-After",
                            extra={"extra_fields": {"endpoint": metric_endpoint, "retry_after": retry_after, "attempt": attempt}},
                        )
                        self._sleep(retry_after)
                        continue
                    raise TMSRateLimitError(f"TMS 429 after {attempt} attempts", retry_after=retry_after)

                if 500 <= resp.status_code < 600:
                    body_text = resp.text[:300]
                    if is_write:
                        # On flaky 5xx for a write, server might have committed before crashing!
                        raise TMSAmbiguousWriteError(
                            f"TMS returned HTTP {resp.status_code} on write {metric_endpoint}: {body_text}",
                            status_code=resp.status_code,
                            response_body=body_text,
                        )
                    if attempt <= self.max_retries:
                        TMS_RETRIES_TOTAL.labels(endpoint=metric_endpoint, reason="5xx").inc()
                        logger.warning(
                            "TMS 5xx on read, retrying with backoff",
                            extra={"extra_fields": {"endpoint": metric_endpoint, "status": resp.status_code, "attempt": attempt}},
                        )
                        self._sleep(self._backoff_delay(attempt))
                        continue
                    raise TMSTransientError(
                        f"TMS returned {resp.status_code} after {attempt} attempts",
                        status_code=resp.status_code,
                        response_body=body_text,
                    )

                if 400 <= resp.status_code < 500:
                    try:
                        err_body = resp.json()
                    except Exception:
                        err_body = resp.text[:300]
                    raise TMSClientError(
                        f"TMS rejected {method} {metric_endpoint} with HTTP {resp.status_code}",
                        status_code=resp.status_code,
                        response_body=err_body,
                    )

                try:
                    data = resp.json() if resp.content else {}
                except Exception:
                    data = {"raw": resp.text}
                if not isinstance(data, dict):
                    data = {"data": data}
                return TMSResponse(status_code=resp.status_code, data=data, correlation_id=corr_id, attempts=attempt)

            raise TMSTransientError(f"Exhausted retries on {method} {metric_endpoint}: {last_exc}")
        finally:
            if owns_client:
                client.close()

    # ── Tenant / Sandbox helpers ──────────────────────────────────────────────
    def create_tenant(self, name: str = "Dellivery NDR Rescue") -> Dict[str, Any]:
        return self._request("POST", "/v1/sandbox/tenants", json_body={"name": name}, auth=False).data

    def create_sandbox_ndr(self, reason_code: str, language: str = "en", customer_name: str = "Test Customer") -> Dict[str, Any]:
        return self._request(
            "POST",
            "/v1/sandbox/ndr",
            json_body={"reason_code": reason_code, "language": language, "customer_name": customer_name},
            is_write=False,
        ).data

    # ── Read endpoints ────────────────────────────────────────────────────────
    def list_ndrs_page(self, status: str = "open", page: int = 1, per_page: int = 50) -> Dict[str, Any]:
        return self._request(
            "GET",
            "/v1/ndr",
            params={"status": status, "page": page, "per_page": per_page},
        ).data

    def list_all_ndrs(self, status: str = "open", per_page: int = 50, max_pages: int = 100) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        page: Optional[int] = 1
        pages_fetched = 0
        while page is not None and pages_fetched < max_pages:
            data = self.list_ndrs_page(status=status, page=page, per_page=per_page)
            items = data.get("items") or data.get("data") or data.get("results") or []
            if isinstance(items, list):
                results.extend(items)
            next_page = data.get("next_page")
            pages_fetched += 1
            if next_page is None or next_page == page:
                break
            page = int(next_page)
        return results

    def get_ndr_by_awb(self, awb: str) -> Dict[str, Any]:
        return self._request("GET", "/v1/ndr", params={"awb": awb}).data

    def get_shipment(self, awb: str) -> Dict[str, Any]:
        return self._request("GET", f"/v1/shipments/{awb}").data

    def check_pincode(self, pincode: str) -> Dict[str, Any]:
        return self._request("GET", f"/v1/pincodes/{pincode}").data

    # ── Write endpoints (ALWAYS pass a persistent Idempotency-Key) ────────────
    def schedule_reattempt(self, awb: str, date: str, slot: str, note: str, idempotency_key: str) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/v1/shipments/{awb}/reattempt",
            json_body={"date": date, "slot": slot, "note": note},
            idempotency_key=idempotency_key,
            is_write=True,
        ).data

    def update_address(
        self, awb: str, line1: str, landmark: str, city: str, pincode: str, idempotency_key: str
    ) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/v1/shipments/{awb}/address",
            json_body={"line1": line1, "landmark": landmark, "city": city, "pincode": pincode},
            idempotency_key=idempotency_key,
            is_write=True,
        ).data

    def update_payment_mode(self, awb: str, mode: str, idempotency_key: str) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/v1/shipments/{awb}/payment-mode",
            json_body={"mode": mode},
            idempotency_key=idempotency_key,
            is_write=True,
        ).data

    def mark_rto(self, awb: str, reason: str, idempotency_key: str) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/v1/shipments/{awb}/rto",
            json_body={"reason": reason},
            idempotency_key=idempotency_key,
            is_write=True,
        ).data

    def opt_out(self, awb: str, idempotency_key: str) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/v1/shipments/{awb}/opt-out",
            json_body={},
            idempotency_key=idempotency_key,
            is_write=True,
        ).data

    def register_webhook(self, url: str) -> Dict[str, Any]:
        return self._request("POST", "/v1/webhooks", json_body={"url": url}, is_write=False).data
