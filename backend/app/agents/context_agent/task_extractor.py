"""
Task & Schedule Derivation + Task Status Updates (Phase 2 Part 3)
================================================================

For legitimate/actionable items:
1. Detects if the inbound message is a status update for an existing task in the
   project (e.g. "done", "verified in staging", "no longer needed", "blocked")
   and updates that task's status instead of creating a duplicate.
2. Otherwise extracts discrete candidate task(s) into `tasks`.
3. Derives `schedule_items` ONLY when a concrete date/time commitment is present
   (explicit ISO date, weekday deadline, "tomorrow", "today", "EOD", or clock
   time like "10:00 AM" / "15:30"). Vague timing ("soon", "eventually") is ignored.
"""

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from psycopg2.extras import RealDictCursor

_DONE_MARKERS = (
    "is done",
    "are done",
    "marked done",
    "completed",
    "finished",
    "resolved",
    "fixed and verified",
    "verified in staging",
    "no longer needed",
    "cancel that",
    "cancelled",
)
_BLOCKED_MARKERS = ("marked blocked", "is blocked", "blocked until", "waiting on ", "stuck on ")
_IN_PROGRESS_MARKERS = ("working on it", "in progress", "started working")

_EXPLICIT_ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})(?:\s+(?:at\s+)?(\d{1,2}:\d{2}))?\b")
_MONTH_NAMES = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6,
    "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}
_MONTH_DAY_RE = re.compile(
    r"\b(" + "|".join(_MONTH_NAMES.keys()) + r")\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?\b",
    re.IGNORECASE,
)
_TZ_OFFSETS = {"utc": 0, "gmt": 0, "est": -5, "edt": -4, "cst": -6, "cdt": -5, "pst": -8, "pdt": -7, "ist": 5.5}
_TZ_RE = re.compile(r"\b(utc|gmt|est|edt|cst|cdt|pst|pdt|ist)\b", re.IGNORECASE)
_TIME_ONLY_RE = re.compile(r"\b(\d{1,2}):(\d{2})\s*(am|pm)?\b", re.IGNORECASE)
_DURATION_RE = re.compile(r"\b(\d{1,3})[- ]?(?:min|minute|minutes)\b", re.IGNORECASE)
_WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}

_TASK_SPLIT_RE = re.compile(r"(?:^|\n)\s*(?:[-*]|\d+[.)]|todo:)\s+", re.IGNORECASE)


@dataclass
class TaskScheduleResult:
    tasks_created: List[Dict[str, Any]]
    tasks_updated: List[Dict[str, Any]]
    schedule_items_created: List[Dict[str, Any]]


def _detect_status_update(text: str) -> Optional[str]:
    low = (text or "").lower()
    if any(m in low for m in _DONE_MARKERS):
        return "done"
    if any(m in low for m in _BLOCKED_MARKERS):
        return "blocked"
    if any(m in low for m in _IN_PROGRESS_MARKERS):
        return "in_progress"
    return None


def _parse_concrete_datetime(text: str, ref_dt: Optional[datetime] = None) -> Tuple[Optional[datetime], Optional[int]]:
    """
    Extract a concrete scheduled_for timestamp only when an explicit date,
    weekday, 'tomorrow', 'today'/'EOD', or clock time is stated.
    Vague phrases ('soon', 'eventually') return (None, None).
    """
    now = ref_dt or datetime.now(timezone.utc)
    low = (text or "").lower()

    dur_match = _DURATION_RE.search(text or "")
    duration = int(dur_match.group(1)) if dur_match else None

    # 1. Explicit YYYY-MM-DD [at HH:MM]
    m_iso = _EXPLICIT_ISO_DATE_RE.search(text or "")
    if m_iso:
        date_part = m_iso.group(1)
        time_part = m_iso.group(2) or "09:00"
        try:
            dt = datetime.strptime(f"{date_part} {time_part}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
            return dt, duration
        except ValueError:
            pass

    # Helper to parse optional clock time + timezone abbreviation
    def _apply_time(base_dt: datetime) -> datetime:
        tm = _TIME_ONLY_RE.search(text or "")
        if tm:
            hh = int(tm.group(1))
            mm = int(tm.group(2))
            ampm = (tm.group(3) or "").lower()
            if ampm == "pm" and hh < 12:
                hh += 12
            elif ampm == "am" and hh == 12:
                hh = 0
            if 0 <= hh <= 23 and 0 <= mm <= 59:
                dt_local = base_dt.replace(hour=hh, minute=mm, second=0, microsecond=0)
                tz_m = _TZ_RE.search(text or "")
                if tz_m:
                    offset_hrs = _TZ_OFFSETS[tz_m.group(1).lower()]
                    return (dt_local - timedelta(hours=offset_hrs)).replace(tzinfo=timezone.utc)
                return dt_local
        return base_dt.replace(hour=17, minute=0, second=0, microsecond=0)

    # 1b. Natural-language month-day ("December 28", "Dec 28, 2026 at 10:00 AM EST")
    m_mon = _MONTH_DAY_RE.search(text or "")
    if m_mon:
        month_num = _MONTH_NAMES[m_mon.group(1).lower()]
        day_num = int(m_mon.group(2))
        year_num = int(m_mon.group(3)) if m_mon.group(3) else now.year
        try:
            base = datetime(year_num, month_num, day_num, tzinfo=timezone.utc)
            if not m_mon.group(3) and base.date() < now.date():
                base = datetime(year_num + 1, month_num, day_num, tzinfo=timezone.utc)
            return _apply_time(base), duration
        except ValueError:
            pass

    # 2. Relative day: tomorrow / today / EOD
    if "tomorrow" in low:
        return _apply_time(now + timedelta(days=1)), duration
    if "by eod" in low or "today" in low or "at " in low and _TIME_ONLY_RE.search(text or ""):
        return _apply_time(now), duration

    # 3. Weekday reference ("by friday", "until tuesday", "next monday")
    for name, idx in _WEEKDAYS.items():
        if re.search(rf"\b(?:by|on|until|next)\s+{name}\b", low):
            days_ahead = (idx - now.weekday()) % 7
            if days_ahead == 0:
                days_ahead = 7
            return _apply_time(now + timedelta(days=days_ahead)), duration

    return None, None


def _extract_task_titles(subject: str, body: str) -> List[str]:
    """Extract discrete candidate task titles from an actionable message."""
    chunks = [c.strip(" .-\n\r\t") for c in _TASK_SPLIT_RE.split(body or "") if c.strip()]
    if len(chunks) > 1:
        return [c[:160] for c in chunks[:5] if len(c) >= 5]

    clean_subj = re.sub(r"^(?:(?:re|fwd|fw|urgent|action required)\s*:\s*)+", "", (subject or "").strip(), flags=re.IGNORECASE)
    if clean_subj:
        return [clean_subj[:160]]
    first_line = (body or "").strip().splitlines()[0] if (body or "").strip() else "Follow up"
    return [first_line[:160]]


def extract_and_apply_tasks_and_schedule(
    conn,
    org_id: str,
    project_id: str,
    item: Dict[str, Any],
    source_type: str = "email",
) -> TaskScheduleResult:
    """
    Create or update `tasks` and create `schedule_items` for a mapped
    legitimate/actionable item.
    """
    subject = str(item.get("subject") or "").strip()
    body = str(item.get("body") or "").strip()
    external_id = item.get("message_id") or item.get("external_id") or item.get("id")
    thread_id = item.get("thread_id")
    is_reply = bool(
        item.get("is_reply")
        or re.match(r"^(?:\[[^\]]+\]\s*)?(?:re|fwd):", subject, re.IGNORECASE)
    )
    combined = f"{subject}\n{body}"

    cur = conn.cursor(cursor_factory=RealDictCursor)
    tasks_created: List[Dict[str, Any]] = []
    tasks_updated: List[Dict[str, Any]] = []
    schedule_items_created: List[Dict[str, Any]] = []

    new_status = _detect_status_update(combined)
    due_dt, duration = _parse_concrete_datetime(combined)

    # 1. Check for task status update on existing open task in this project
    if is_reply and new_status:
        cur.execute(
            """
            SELECT id, title, status, source_reference
              FROM tasks
             WHERE organization_id = %s
               AND project_id = %s
               AND status <> 'done'
             ORDER BY created_at DESC
             LIMIT 20
            """,
            (org_id, project_id),
        )
        open_tasks = cur.fetchall()
        existing_task = None
        if open_tasks:
            # Prefer thread_id match, then highest keyword overlap with task title, else most recent
            reply_words = set(re.findall(r"[a-z0-9]{3,}", combined.lower()))
            best_score = -1
            for cand in open_tasks:
                score = 0
                ref = cand.get("source_reference") or {}
                if thread_id and ref.get("thread_id") == str(thread_id):
                    score += 100
                title_words = set(re.findall(r"[a-z0-9]{3,}", (cand["title"] or "").lower()))
                score += len(reply_words & title_words)
                if score > best_score:
                    best_score = score
                    existing_task = cand
        if existing_task:
            cur.execute(
                """
                UPDATE tasks
                   SET status = %s, updated_at = now()
                 WHERE id = %s AND organization_id = %s
                RETURNING id, title, status
                """,
                (new_status, str(existing_task["id"]), org_id),
            )
            upd = cur.fetchone()
            tasks_updated.append({"id": str(upd["id"]), "title": upd["title"], "status": upd["status"]})
            return TaskScheduleResult(
                tasks_created=tasks_created,
                tasks_updated=tasks_updated,
                schedule_items_created=schedule_items_created,
            )

    # 2. Extract discrete candidate tasks
    source_ref = json.dumps({
        "external_id": str(external_id) if external_id is not None else None,
        "thread_id": str(thread_id) if thread_id is not None else None,
        "subject": subject[:160],
    })
    titles = _extract_task_titles(subject, body)
    primary_task_id: Optional[str] = None

    for title in titles:
        cur.execute(
            """
            INSERT INTO tasks (
                organization_id, project_id, title, description, status, due_date,
                source_type, source_reference
            )
            VALUES (%s, %s, %s, %s, 'todo', %s, %s, %s::jsonb)
            RETURNING id, title, status
            """,
            (org_id, project_id, title, body[:500] or None, due_dt, source_type, source_ref),
        )
        row = cur.fetchone()
        if primary_task_id is None:
            primary_task_id = str(row["id"])
        tasks_created.append({"id": str(row["id"]), "title": row["title"], "status": row["status"]})

    # 3. Schedule derivation (only when a concrete date/time was parsed)
    if due_dt is not None:
        sched_title = titles[0] if titles else (subject[:160] or "Scheduled item")
        cur.execute(
            """
            INSERT INTO schedule_items (
                organization_id, project_id, task_id, title, scheduled_for, duration_minutes
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id, title, scheduled_for, duration_minutes
            """,
            (org_id, project_id, primary_task_id, sched_title, due_dt, duration),
        )
        srow = cur.fetchone()
        schedule_items_created.append({
            "id": str(srow["id"]),
            "title": srow["title"],
            "scheduled_for": srow["scheduled_for"].isoformat(),
            "duration_minutes": srow["duration_minutes"],
        })

    return TaskScheduleResult(
        tasks_created=tasks_created,
        tasks_updated=tasks_updated,
        schedule_items_created=schedule_items_created,
    )
