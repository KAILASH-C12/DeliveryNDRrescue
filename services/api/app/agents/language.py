import re

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")

# High-precision Hinglish lexical markers (Roman script Hindi)
_HINGLISH_WORDS = {
    "haan", "han", "nahi", "nhi", "na", "kal", "parso", "aaj", "subah", "dopahar",
    "shaam", "sham", "raat", "ghar", "pata", "galat", "sahi", "theek", "thik",
    "bhej", "bhejo", "bhejna", "band", "karo", "kardo", "kar", "do", "hoon", "hun",
    "hai", "hain", "tha", "thi", "mera", "meri", "mere", "aap", "tum", "log",
    "kya", "kyun", "kyu", "kab", "kaha", "kaun", "jeeta", "chahiye", "wapas", "le",
    "jao", "paas", "ke", "pe", "pehle", "phir", "toh", "mat", "khao", "pagal",
    "bekaar", "bekar", "dimaag", "accha", "acha", "batao", "paisa", "paise", "abhi",
    "karta", "sakta", "chhoot", "chut", "dena", "dunga", "lunga", "maine", "kiya",
    "rakh", "dukan", "mandi", "baar", "maaf",
}

SUPPORTED_LANGUAGES = ("en", "hi", "hinglish", "ta")


def normalize_language(lang: str | None) -> str:
    if not lang:
        return "en"
    raw = lang.strip().lower()
    if raw in ("hi", "hindi", "hi-in"):
        return "hi"
    if raw in ("hinglish", "hi-latn", "hi-en"):
        return "hinglish"
    if raw in ("ta", "tamil", "ta-in"):
        return "ta"
    return "en"


def detect_language(text: str, fallback: str = "en") -> str:
    """Detect en / hi / hinglish / ta from the actual customer message (native script + transliteration)."""
    if not text or not text.strip():
        return normalize_language(fallback)

    # Native script takes absolute precedence
    if _TAMIL_RE.search(text):
        return "ta"
    if _DEVANAGARI_RE.search(text):
        return "hi"

    tokens = re.findall(r"[a-zA-Z]+", text.lower())
    if not tokens:
        return normalize_language(fallback)

    # Short pure "STOP" should preserve fallback language if known
    if len(tokens) == 1 and tokens[0] == "stop":
        return normalize_language(fallback)

    hinglish_hits = sum(1 for t in tokens if t in _HINGLISH_WORDS)
    if hinglish_hits >= 1:
        # Avoid falsely tagging single stray English-adjacent words like "do" or "na" unless paired
        if hinglish_hits == 1:
            strong = {t for t in tokens if t in _HINGLISH_WORDS and t not in {"do", "na", "le", "pin", "pe"}}
            if not strong:
                return normalize_language(fallback) if len(tokens) <= 2 else "en"
        return "hinglish"

    # Explicit English confirmation/text switches cleanly to English if message is clearly English prose
    en_markers = {
        "the", "is", "are", "was", "please", "deliver", "tomorrow", "morning",
        "afternoon", "evening", "wrong", "address", "yes", "correct", "cancel",
        "return", "never", "ordered", "online", "cash", "discount", "refund",
        "cricket", "match", "phone", "idiots", "worst", "sorry", "missed",
    }
    if any(t in en_markers for t in tokens):
        return "en"

    return normalize_language(fallback)
