import re
from typing import Dict, Tuple

_PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\s\-]?)?[6-9]\d{9}(?!\d)")
_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
_CARD_RE = re.compile(r"(?<!\d)(?:\d[ \-]?){13,19}(?!\d)")
_AADHAAR_RE = re.compile(r"(?<!\d)\d{4}[\s\-]\d{4}[\s\-]\d{4}(?!\d)")
_OTP_RE = re.compile(r"(?i)\b(otp|pin|cvv|password|passcode)\s*(?:is|:|=)?\s*(\d{3,8})\b")


def mask_pii(text: str) -> Tuple[str, Dict[str, int]]:
    """Mask phone numbers, emails, card numbers, Aadhaar numbers, and OTP/CVV/PIN values before LLM calls or logs."""
    if not text:
        return text, {}
    counts: Dict[str, int] = {}

    def _sub(pattern: re.Pattern[str], repl: str, key: str, value: str) -> str:
        new_val, n = pattern.subn(repl, value)
        if n:
            counts[key] = counts.get(key, 0) + n
        return new_val

    masked = text
    masked = _sub(_PHONE_RE, "[PHONE_MASKED]", "phone", masked)
    masked = _sub(_EMAIL_RE, "[EMAIL_MASKED]", "email", masked)
    masked = _sub(_AADHAAR_RE, "[ID_MASKED]", "aadhaar", masked)
    masked = _sub(_CARD_RE, "[CARD_MASKED]", "card", masked)
    masked = _OTP_RE.sub(lambda m: f"{m.group(1)} [SECRET_MASKED]", masked)
    if "[SECRET_MASKED]" in masked:
        counts["secret"] = masked.count("[SECRET_MASKED]")
    return masked, counts


def contains_sensitive_payment_secret(text: str) -> bool:
    """Detect whether a customer accidentally sent a card number, CVV, OTP, or UPI PIN."""
    if not text:
        return False
    if _CARD_RE.search(text):
        return True
    if _OTP_RE.search(text):
        return True
    lowered = text.lower()
    if any(k in lowered for k in ("upi pin", "my pin is", "my otp is", "cvv is")):
        return True
    return False
