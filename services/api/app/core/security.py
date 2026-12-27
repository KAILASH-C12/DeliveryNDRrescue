import base64
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import Depends, Header, HTTPException, status

from app.core.config import get_settings

try:
    from cryptography.fernet import Fernet, InvalidToken
except ImportError:  # pragma: no cover
    Fernet = None  # type: ignore
    InvalidToken = Exception  # type: ignore


def _get_fernet() -> Optional["Fernet"]:
    if Fernet is None:
        return None
    settings = get_settings()
    raw = settings.pii_encryption_key.strip()
    if not raw:
        # Derive a deterministic key from SECRET_KEY only for local dev so restarts can decrypt.
        digest = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
        key = base64.urlsafe_b64encode(digest)
    else:
        key = raw.encode("utf-8")
    return Fernet(key)


def encrypt_pii(value: Optional[str]) -> Optional[str]:
    if not value:
        return value
    f = _get_fernet()
    if f is None:
        # Transparently fallback to reversible obfuscated prefix if cryptography missing
        return "b64:" + base64.urlsafe_b64encode(value.encode("utf-8")).decode("ascii")
    return "enc:" + f.encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_pii(value: Optional[str]) -> Optional[str]:
    if not value:
        return value
    if value.startswith("enc:"):
        f = _get_fernet()
        if f is None:
            return "[ENCRYPTED]"
        try:
            return f.decrypt(value[4:].encode("ascii")).decode("utf-8")
        except InvalidToken:
            return "[DECRYPTION_ERROR]"
    if value.startswith("b64:"):
        try:
            return base64.urlsafe_b64decode(value[4:].encode("ascii")).decode("utf-8")
        except Exception:
            return "[DECRYPTION_ERROR]"
    return value


def mask_phone_display(phone: Optional[str]) -> Optional[str]:
    plain = decrypt_pii(phone)
    if not plain:
        return plain
    digits = "".join(ch for ch in plain if ch.isdigit())
    if len(digits) >= 4:
        return "******" + digits[-4:]
    return "****"


def hash_payload(payload: Dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_val = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt_val}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt_val, expected_hex = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        actual = hash_password(password, salt_val).split("$", 2)[2]
        return hmac.compare_digest(actual, expected_hex)
    except Exception:
        return False


def create_access_token(subject: str, role: str = "operator", expires_minutes: int = 480) -> str:
    """Create a signed HS256 JWT-like token using stdlib HMAC (zero external failure)."""
    settings = get_settings()
    header = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()).rstrip(b"=")
    exp = int((datetime.now(timezone.utc) + timedelta(minutes=expires_minutes)).timestamp())
    body_obj = {"sub": subject, "role": role, "exp": exp}
    body = base64.urlsafe_b64encode(json.dumps(body_obj).encode()).rstrip(b"=")
    signing_input = header + b"." + body
    sig = hmac.new(settings.secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=")
    return (signing_input + b"." + sig_b64).decode("ascii")


def decode_access_token(token: str) -> Optional[Dict[str, Any]]:
    settings = get_settings()
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        signing_input = (parts[0] + "." + parts[1]).encode("ascii")
        expected_sig = hmac.new(settings.secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
        actual_sig = base64.urlsafe_b64decode(parts[2] + "=" * (-len(parts[2]) % 4))
        if not hmac.compare_digest(expected_sig, actual_sig):
            return None
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
        if int(payload.get("exp", 0)) < int(datetime.now(timezone.utc).timestamp()):
            return None
        return payload
    except Exception:
        return None


def get_current_operator(
    authorization: Optional[str] = Header(default=None),
    x_api_key: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    """RBAC guard. When AUTH_REQUIRED=false (pilot demo), falls back to demo operator role."""
    settings = get_settings()
    if x_api_key and settings.operations_api_key and hmac.compare_digest(x_api_key, settings.operations_api_key):
        return {"sub": "api-key-operator", "role": "admin"}

    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        payload = decode_access_token(token)
        if payload:
            return payload
        if settings.auth_required:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    if settings.auth_required:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    return {"sub": "pilot-operator", "role": "admin"}
