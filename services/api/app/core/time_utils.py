from datetime import date, datetime, timedelta, timezone
from typing import List, Optional, Tuple
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def today_ist(now: Optional[datetime] = None) -> date:
    ref = now.astimezone(IST) if now is not None else datetime.now(IST)
    return ref.date()


def valid_reattempt_dates(now: Optional[datetime] = None) -> List[date]:
    """Return allowed reattempt dates: today to +3 days in IST, excluding Sundays."""
    base = today_ist(now)
    out: List[date] = []
    for offset in range(0, 4):
        d = base + timedelta(days=offset)
        if d.weekday() != 6:  # Sunday == 6
            out.append(d)
    return out


def validate_reattempt_date(date_str: str, now: Optional[datetime] = None) -> Tuple[bool, Optional[date], str]:
    """Validate YYYY-MM-DD against IST window [today, today+3] and non-Sunday rule."""
    try:
        parsed = date.fromisoformat(date_str.strip())
    except (ValueError, AttributeError):
        return False, None, "Date must be in YYYY-MM-DD format."

    base = today_ist(now)
    max_date = base + timedelta(days=3)

    if parsed < base:
        return False, parsed, f"Date {parsed.isoformat()} is in the past (IST today is {base.isoformat()})."
    if parsed > max_date:
        return (
            False,
            parsed,
            f"Date {parsed.isoformat()} is outside the allowed 3-day IST window ({base.isoformat()} to {max_date.isoformat()}).",
        )
    if parsed.weekday() == 6:
        return False, parsed, f"Date {parsed.isoformat()} is a Sunday; deliveries are not scheduled on Sundays."
    return True, parsed, ""


def next_valid_reattempt_date(offset_from_tomorrow: int = 0, now: Optional[datetime] = None) -> Optional[date]:
    base = today_ist(now)
    candidates = valid_reattempt_dates(now)
    future = [d for d in candidates if d > base]
    if offset_from_tomorrow < len(future):
        return future[offset_from_tomorrow]
    return candidates[0] if candidates else None
