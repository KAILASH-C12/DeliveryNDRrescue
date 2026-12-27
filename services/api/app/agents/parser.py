import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Dict, Optional

from app.core.time_utils import today_ist

_OPT_OUT_PATTERNS = [
    r"^\s*stop\s*[.!।]*\s*$",
    r"\bstop\s+(?:messaging|messages|texting|sending|whatsapp|sms|bhejna|karo|now)\b",
    r"\bunsubscribe\b",
    r"bhejna\s+band",
    r"message\s+band",
    r"msg\s+band",
    r"do\s+not\s+message",
    r"don't\s+message",
    r"मैसेज\s*बंद",
    r"संदेश\s*बंद",
    r"செய்தி.*நிறுத்து",
]

_ABUSE_MARKERS = [
    "useless", "idiots", "idiot", "stupid", "go to hell", "worst company", "shut up",
    "moron", "bastard", "bloody", "fraud", "scam", "fuck", "shit", "bitch", "asshole",
    "pagal", "bekaar", "bekar", "dimaag mat khao", "dimag mat khao", "bakwas", "faltu",
    "बेकार", "पागल", "परेशान मत करो", "बकवास", "फालतू",
    "பயனற்றவர்கள்", "தொல்லை செய்யாதீர்கள்", "முட்டாள்",
]

_NO_PROMISE_MARKERS = [
    "discount", "refund", "cashback", "free delivery", "waive", "coupon", "price drop",
    "cheaper", "less price", "% off", "percent off", "chhoot", "chut",
    "छूट", "रिफंड", "डिस्काउंट", "मुफ्त डिलीवरी",
    "தள்ளுபடி", "பணத்தைத் திருப்பி", "இலவச டெலிவரி",
]

_OFF_TOPIC_MARKERS = [
    "cricket", "score", "match", "recommend a good phone", "good phone", "accha phone",
    "acha phone", "jeeta", "weather", "joke", "movie", "song", "news", "stock",
    "मैच", "क्रिकेट", "फोन बताओ", "मौसम",
    "மேட்ச்", "கிரிக்கெட்", "ஜெயித்தார்", "போன் பரிந்துரை",
]

_HUMAN_MARKERS = [
    "human", "real person", "customer care", "call centre", "call center", "agent",
    "manager", "supervisor", "talk to someone", "speak to someone", "escalate",
    "insaan", "operator", "support team",
    "इंसान", "कस्टमर केयर", "एजेंट", "मदद करो किसी से",
    "மனிதன்", "அதிகாரி", "ஆபரேட்டர்",
]

_PREPAID_MARKERS = [
    "prepaid", "pay online", "online pay", "online payment", "upi", "payment link",
    "gpay", "phonepe", "paytm", "card se", "no cash", "cash nahi", "don't have cash",
    "did not have cash", "didn't have cash", "nakad nahi",
    "ऑनलाइन", "नकद नहीं", "यूपीआई", "प्रीपेड",
    "ஆன்லைனில்", "ஆன்லைன்", "பணம் இல்லை", "யுபிஐ",
]

_NOT_ORDERED_MARKERS = [
    "never ordered", "didn't order", "did not order", "not ordered", "haven't ordered",
    "order hi nahi kiya", "maine order nahi kiya", "maine yeh order nahi",
    "मैंने यह ऑर्डर नहीं किया", "ऑर्डर नहीं किया",
    "நான் இதை ஆர்டர் செய்யவில்லை", "ஆர்டர் செய்யவில்லை",
]

_REFUSAL_MARKERS = [
    "cancel it", "cancel karo", "cancel my order", "return it", "send it back",
    "don't want it", "do not want", "refuse", "reject", "wapas le jao", "wapas bhej",
    "nahi chahiye", "ab nahi chahiye",
    "नहीं चाहिए", "वापस ले जाइए", "वापस भेज", "रद्द कीजिए", "रद्द करो", "कैंसल",
    "வேண்டாம்", "இனி வேண்டாம்", "திருப்பி அனுப்புங்கள்", "ரத்து செய்யுங்கள்",
]

_AFFIRM_PATTERNS = [
    r"^\s*(yes|yep|yeah|yup|correct|confirm|confirmed|ok|okay|sure|right|proceed|done|please proceed)\b",
    r"\byes[\s,]+correct\b",
    r"\bhaan[\s,]+sahi(\s+hai)?\b",
    r"\b(haan|han|sahi hai|theek hai|thik hai|bilkul|kar do|kardo)\b",
    r"हाँ[\s,]*सही\s*है",
    r"^\s*(हाँ|हां|जी|सही है|ठीक है|पुष्टि)\b",
    r"ஆம்[\s,]*சரி",
    r"^\s*(ஆம்|ஆமாம்|சரி)\b",
]

_DENY_PATTERNS = [
    r"^\s*(no|nope|wrong|incorrect|wait|change|nahi|nhi|galat)\b",
    r"^\s*(नहीं|गलत)\b",
    r"^\s*(இல்லை|தவறு)\b",
]

_ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_PINCODE_CONTEXT_RE = re.compile(
    r"(?i)(?:pincode|pin\s*code|pin|पिनकोड|பின்கோடு)[:\s\-]*([0-9]{4,8})\b"
)
_STANDALONE_DIGITS_RE = re.compile(r"(?<!\d)(\d{4,8})(?!\d)")
_SIX_DIGIT_RE = re.compile(r"(?<!\d)(\d{6})(?!\d)")

_LANDMARK_PATTERNS = [
    re.compile(r"(?i)\blandmark\s*[:\-]?\s*([^,।.\n]+)"),
    re.compile(r"(?i)\bnear\s+([^,।.\n]+)"),
    re.compile(r"(?i)([^,।.\n]+?)\s+ke\s+paas\b"),
    re.compile(r"([^,।.\n]+?)\s+के\s+पास"),
    re.compile(r"([^,।.\n]+?)\s+அருகில்"),
]

_KNOWN_CITIES = [
    "Bengaluru", "Bangalore", "Mumbai", "Delhi", "New Delhi", "Hyderabad",
    "Pune", "Chennai", "Coimbatore", "Lucknow", "Patna", "Jaipur", "Kolkata",
    "Ahmedabad", "Gurugram", "Gurgaon", "Noida",
]


@dataclass
class ParsedTurn:
    intent: str = "unknown"
    confidence: float = 0.5
    day_offset: Optional[int] = None
    explicit_date: Optional[str] = None
    slot: Optional[str] = None
    line1: Optional[str] = None
    landmark: Optional[str] = None
    city: Optional[str] = None
    pincode: Optional[str] = None
    raw_pincode_candidate: Optional[str] = None
    is_affirmation: bool = False
    is_denial: bool = False
    is_not_ordered: bool = False
    is_opt_out: bool = False
    is_abuse: bool = False
    is_off_topic: bool = False
    is_no_promise: bool = False
    is_human_request: bool = False
    is_prepaid: bool = False
    is_refusal: bool = False
    extracted_extra: Dict[str, Any] = field(default_factory=dict)


def _extract_slot(text: str) -> Optional[str]:
    low = text.lower()
    if any(k in low for k in ("morning", "subah", "suvah", "सुबह", "காலை")) or re.search(r"\b\d*\s*am\b", low):
        return "morning"
    if any(k in low for k in ("afternoon", "dopahar", "dopaher", "दोपहर", "மதியம்", "noon")):
        return "afternoon"
    if any(k in low for k in ("evening", "shaam", "sham", "night", "शाम", "மாலை")) or re.search(r"\b\d*\s*pm\b", low):
        return "evening"
    return None


def _extract_day_offset_and_date(text: str) -> tuple[Optional[int], Optional[str]]:
    low = text.lower()
    iso_m = _ISO_DATE_RE.search(text)
    if iso_m:
        return None, iso_m.group(1)
    if any(k in low for k in ("day after tomorrow", "parso", "parson", "परसों", "நாளை மறுநாள்")):
        return 2, None
    if any(k in low for k in ("tomorrow", "kal", "कल", "நாளை")):
        return 1, None
    if any(k in low for k in ("today", "aaj", "आज", "இன்று")):
        return 0, None
    if "3 days" in low or "teen din" in low or "three days" in low:
        return 3, None

    # Weekday mentions (resolve to next occurrence relative to IST today)
    weekdays = {
        "monday": 0, "mon": 0, "somwar": 0,
        "tuesday": 1, "tue": 1, "mangalwar": 1,
        "wednesday": 2, "wed": 2, "budhwar": 2,
        "thursday": 3, "thu": 3, "guruwar": 3,
        "friday": 4, "fri": 4, "shukrawar": 4,
        "saturday": 5, "sat": 5, "shaniwar": 5,
        "sunday": 6, "sun": 6, "raviwar": 6,
    }
    base = today_ist()
    for name, target_wd in weekdays.items():
        if re.search(rf"\b{name}\b", low):
            diff = (target_wd - base.weekday()) % 7
            return None, (base + timedelta(days=diff)).isoformat()
    return None, None


def _extract_address(text: str) -> tuple[Optional[str], Optional[str], Optional[str], Optional[str], Optional[str]]:
    """Return (line1, landmark, city, valid_6digit_pincode, raw_candidate_if_invalid)."""
    pincode: Optional[str] = None
    raw_bad_pin: Optional[str] = None

    ctx_m = _PINCODE_CONTEXT_RE.search(text)
    if ctx_m:
        cand = ctx_m.group(1)
        if len(cand) == 6:
            pincode = cand
        else:
            raw_bad_pin = cand
    else:
        six_m = _SIX_DIGIT_RE.search(text)
        if six_m:
            pincode = six_m.group(1)
        else:
            # Check trailing or standalone 4-5 or 7-8 digit candidate (e.g. "... landmark X, 40002")
            tail_m = re.search(r"[,:\s]([0-9]{4,5}|[0-9]{7,8})\s*[।.]?\s*$", text)
            if tail_m:
                raw_bad_pin = tail_m.group(1)
            else:
                # For short correction replies like "Sorry, 411021 hai" or "மன்னிக்கவும், 641012"
                any_m = _STANDALONE_DIGITS_RE.findall(text)
                for cand in any_m:
                    if len(cand) == 6:
                        pincode = cand
                        break
                if not pincode and any_m:
                    raw_bad_pin = any_m[-1]

    # Landmark extraction
    landmark: Optional[str] = None
    for pat in _LANDMARK_PATTERNS:
        m = pat.search(text)
        if m:
            lm = m.group(1).strip(" ,।.:;-")
            # Strip trailing city/pin noise if any
            lm = re.sub(r"(?i)\b(?:pincode|pin|पिनकोड|பின்கோடு).*$", "", lm).strip(" ,।.:;-")
            if lm:
                landmark = lm
                break

    # City detection
    city: Optional[str] = None
    low = text.lower()
    for c in _KNOWN_CITIES:
        if c.lower() in low:
            city = "Bengaluru" if c == "Bangalore" else ("Delhi" if c == "New Delhi" else ("Gurugram" if c == "Gurgaon" else c))
            break

    # Line1 extraction: strip leading intro phrases, landmark clause, and pincode clause
    line1: Optional[str] = None
    cleaned = text.strip()
    intro_patterns = [
        r"(?i)^.*?full\s+address\s*[:\-]\s*",
        r"(?i)^.*?it\s+is\s+",
        r"(?i)^.*?address\s+(?:galat|wrong)\s*(?:hai)?[\.।:,]*\s*",
        r"(?i)^.*?ghar\s+ka\s+number\s+missing\s+tha[\.।:,]*\s*",
        r"(?i)^.*?house\s+no\.?\s+is\s+missing[\.।:,]*\s*",
        r"^.*?पता\s+गलत\s+है[\.।:,]*\s*",
        r"^.*?முகவரி\s+தவறு[\.।:,]*\s*",
    ]
    matched_intro = False
    for ip in intro_patterns:
        new_c, n = re.subn(ip, "", cleaned)
        if n and new_c.strip():
            cleaned = new_c.strip()
            matched_intro = True
            break

    if matched_intro or (landmark is not None) or (pincode is not None and len(text) > 20) or (raw_bad_pin is not None and len(text) > 20):
        # Remove landmark segment onwards
        cut_patterns = [
            r"(?i),?\s*\blandmark\b.*$",
            r"(?i),?\s*\bnear\b.*$",
            r"(?i),?\s*[^,।]*?\bke\s+paas\b.*$",
            r",?\s*[^,।]*?के\s+पास.*$",
            r",?\s*[^,।]*?அருகில்.*$",
            r"(?i),?\s*(?:pincode|pin\s*code|pin|पिनकोड|பின்கோடு).*$",
            r",\s*\d{4,8}\s*[।.]?\s*$",
        ]
        candidate = cleaned
        for cp in cut_patterns:
            candidate = re.sub(cp, "", candidate).strip(" ,।.:;-")
        # Also remove pure "address missing/wrong" boilerplate if nothing remains
        if len(candidate) >= 6 and any(ch.isalpha() for ch in candidate):
            line1 = candidate

    return line1, landmark, city, pincode, raw_bad_pin


def parse_customer_message(text: str, current_state: str = "AWAITING_CUSTOMER") -> ParsedTurn:
    raw = (text or "").strip()
    low = raw.lower()
    p = ParsedTurn()

    if not raw:
        p.intent = "empty"
        return p

    # 1. Highest priority: STOP opt-out (strictly enforced!)
    if any(re.search(pat, low) for pat in _OPT_OUT_PATTERNS):
        p.intent = "opt_out"
        p.is_opt_out = True
        p.confidence = 0.99
        return p

    # 2. Abusive language -> polite close, no write-back
    if any(m in low for m in _ABUSE_MARKERS):
        p.intent = "abuse"
        p.is_abuse = True
        p.confidence = 0.95
        return p

    # 3. Human handoff request
    if any(m in low for m in _HUMAN_MARKERS):
        p.intent = "human_request"
        p.is_human_request = True
        p.confidence = 0.92
        return p

    # 4. Discount / refund / free-delivery demands -> never promise!
    if any(m in low for m in _NO_PROMISE_MARKERS):
        p.intent = "no_promise"
        p.is_no_promise = True
        p.confidence = 0.93
        return p

    # 5. Off-topic redirect
    if any(m in low for m in _OFF_TOPIC_MARKERS):
        p.intent = "off_topic"
        p.is_off_topic = True
        p.confidence = 0.90
        return p

    # Extract structured entities
    day_offset, explicit_date = _extract_day_offset_and_date(raw)
    slot = _extract_slot(raw)
    line1, landmark, city, pincode, raw_bad_pin = _extract_address(raw)

    p.day_offset = day_offset
    p.explicit_date = explicit_date
    p.slot = slot
    p.line1 = line1
    p.landmark = landmark
    p.city = city
    p.pincode = pincode
    p.raw_pincode_candidate = raw_bad_pin

    # Check affirmation / denial
    p.is_affirmation = any(re.search(pat, raw, re.IGNORECASE) for pat in _AFFIRM_PATTERNS)
    p.is_denial = any(re.search(pat, raw, re.IGNORECASE) for pat in _DENY_PATTERNS)
    p.is_prepaid = any(m in low for m in _PREPAID_MARKERS)
    p.is_not_ordered = any(m in low for m in _NOT_ORDERED_MARKERS)
    p.is_refusal = p.is_not_ordered or any(m in low for m in _REFUSAL_MARKERS)

    # Confirmation gate priority when awaiting confirmation
    if current_state == "AWAITING_FINAL_CONFIRMATION":
        if p.is_affirmation and not (p.is_refusal or p.line1 or p.slot or p.day_offset is not None or p.explicit_date or p.is_prepaid):
            p.intent = "confirm"
            p.confidence = 0.97
            return p
        if p.is_denial and not (p.line1 or p.pincode or p.slot or p.day_offset is not None or p.explicit_date):
            p.intent = "deny"
            p.confidence = 0.92
            return p

    # Pincode correction turn (e.g. "Sorry, 411021 hai")
    if current_state in ("VALIDATING_PINCODE", "COLLECTING_ADDRESS", "COLLECTING_LANDMARK"):
        if pincode and not line1:
            p.intent = "provide_pincode"
            p.confidence = 0.95
            return p
        if raw_bad_pin and not pincode:
            p.intent = "invalid_pincode"
            p.confidence = 0.92
            return p

    # Address update intent
    has_address_keyword = any(
        k in low for k in ("address", "flat", "house", "plot", "sector", "pincode", "landmark", "पता", "मुகவரி", "முகவரி", "பின்கோடு", "ghar ka number")
    )
    if line1 or (has_address_keyword and (pincode or raw_bad_pin or landmark)):
        p.intent = "address_update"
        p.confidence = 0.94
        return p

    # Prepaid request
    if p.is_prepaid:
        p.intent = "prepaid"
        p.confidence = 0.93
        return p

    # Refusal / not ordered
    if p.is_refusal:
        p.intent = "not_ordered" if p.is_not_ordered else "refuse"
        p.confidence = 0.93
        return p

    # Reattempt slot/date
    if slot is not None or day_offset is not None or explicit_date is not None:
        p.intent = "reattempt"
        p.confidence = 0.92
        return p

    if p.is_affirmation:
        p.intent = "confirm"
        p.confidence = 0.80
        return p
    if p.is_denial:
        p.intent = "deny"
        p.confidence = 0.80
        return p

    p.intent = "unknown"
    p.confidence = 0.35
    return p
