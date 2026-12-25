"""
Deterministic Candidate Slot Computation (Spec 02 §13.2)
=========================================================

Ported from legacy Master Meeting Controller n8n node "3-Day Probe".
Calculates candidate meeting slots against Google Calendar busy intervals.
Pure, deterministic, timezone-aware function.
"""

from datetime import datetime, date, time, timedelta, timezone
from zoneinfo import ZoneInfo
from typing import List, Dict, Any, Optional, Union


def _parse_iso(dt_val: Union[str, datetime], default_tz: ZoneInfo) -> datetime:
    """Parse ISO string into a timezone-aware datetime."""
    if isinstance(dt_val, datetime):
        if dt_val.tzinfo is None:
            return dt_val.replace(tzinfo=default_tz)
        return dt_val
    # Strip trailing Z if present and parse
    clean = dt_val.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(clean)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=default_tz)
    return parsed


def compute_candidate_slots(
    busy_intervals: List[Dict[str, Any]],
    window_days: int = 3,
    duration_minutes: int = 30,
    buffer_minutes: int = 0,
    start_hour: int = 9,
    end_hour: int = 18,
    timezone_name: str = "UTC",
    now: Optional[datetime] = None,
    max_slots: int = 5
) -> List[Dict[str, Any]]:
    """
    Compute candidate meeting slots across a multi-day window avoiding busy intervals.

    Parameters:
    - busy_intervals: list of dicts with 'start' and 'end' keys (ISO string or datetime)
    - window_days: number of consecutive days to inspect (default 3)
    - duration_minutes: length of meeting slot (default 30)
    - buffer_minutes: required buffer before/after each meeting (default 0)
    - start_hour: start of working hours (e.g. 9 for 09:00)
    - end_hour: end of working hours (e.g. 18 for 18:00)
    - timezone_name: IANA timezone string (e.g. "Asia/Kolkata", "America/New_York", "UTC")
    - now: reference time (defaults to datetime.now in target timezone)
    - max_slots: maximum number of candidate slots to return (default 5)
    """
    tz = ZoneInfo(timezone_name)
    current_time = now.astimezone(tz) if now else datetime.now(tz)

    # Normalize busy intervals into (start, end) datetimes with buffer applied
    parsed_busy = []
    for item in busy_intervals:
        raw_start = item.get("start")
        raw_end = item.get("end")
        if not raw_start or not raw_end:
            continue
        b_start = _parse_iso(raw_start, tz).astimezone(tz)
        b_end = _parse_iso(raw_end, tz).astimezone(tz)
        # Apply buffer if specified
        if buffer_minutes > 0:
            b_start -= timedelta(minutes=buffer_minutes)
            b_end += timedelta(minutes=buffer_minutes)
        parsed_busy.append((b_start, b_end))

    def is_busy(slot_start: datetime, slot_end: datetime) -> bool:
        for b_start, b_end in parsed_busy:
            # Overlap occurs if slot_start < b_end and slot_end > b_start
            if slot_start < b_end and slot_end > b_start:
                return True
        return False

    slots = []
    slot_delta = timedelta(minutes=duration_minutes)

    # Iterate over window days starting from current_time's date
    base_date = current_time.date()

    for d in range(window_days):
        target_date = base_date + timedelta(days=d)
        # Working hours boundary for target day
        day_start = datetime.combine(target_date, time(hour=start_hour, minute=0), tzinfo=tz)
        day_end = datetime.combine(target_date, time(hour=end_hour, minute=0), tzinfo=tz)

        current_candidate = day_start
        while current_candidate + slot_delta <= day_end:
            candidate_end = current_candidate + slot_delta

            # Candidate must be strictly in the future
            if current_candidate > current_time:
                if not is_busy(current_candidate, candidate_end):
                    slots.append({
                        "start": current_candidate.isoformat(),
                        "end": candidate_end.isoformat(),
                        "formatted": current_candidate.strftime("%A, %b %d at %I:%M %p")
                    })
                    if len(slots) >= max_slots:
                        return slots

            current_candidate += slot_delta

        if len(slots) >= max_slots:
            break

    return slots
