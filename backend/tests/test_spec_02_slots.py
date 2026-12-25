"""
Unit Tests for Spec 02 §13.2: Deterministic Slot Computation
============================================================
"""

import pytest
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from app.scheduling.slots import compute_candidate_slots


def test_empty_calendar():
    # Morning reference: 9:00 AM UTC
    ref_now = datetime(2026, 11, 18, 9, 0, 0, tzinfo=timezone.utc)
    slots = compute_candidate_slots(
        busy_intervals=[],
        window_days=1,
        duration_minutes=30,
        start_hour=9,
        end_hour=18,
        timezone_name="UTC",
        now=ref_now,
        max_slots=5
    )
    assert len(slots) == 5
    # First slot starts after ref_now (at 9:30 AM)
    assert "2026-11-18T09:30:00+00:00" in slots[0]["start"]


def test_fully_busy_day():
    ref_now = datetime(2026, 11, 18, 8, 0, 0, tzinfo=timezone.utc)
    # Busy whole day on day 1 (9am to 6pm)
    busy = [
        {
            "start": "2026-11-18T09:00:00Z",
            "end": "2026-11-18T18:00:00Z"
        }
    ]
    slots = compute_candidate_slots(
        busy_intervals=busy,
        window_days=2,
        duration_minutes=30,
        start_hour=9,
        end_hour=18,
        timezone_name="UTC",
        now=ref_now,
        max_slots=3
    )
    # Day 1 is completely busy; all returned slots must be from Day 2 (Nov 19)
    assert len(slots) == 3
    assert all("2026-11-19" in s["start"] for s in slots)


def test_overlapping_busy_blocks():
    ref_now = datetime(2026, 11, 18, 8, 0, 0, tzinfo=timezone.utc)
    # Multiple overlapping busy blocks: 10:00-11:30 and 11:00-12:30
    busy = [
        {"start": "2026-11-18T10:00:00Z", "end": "2026-11-18T11:30:00Z"},
        {"start": "2026-11-18T11:00:00Z", "end": "2026-11-18T12:30:00Z"},
    ]
    slots = compute_candidate_slots(
        busy_intervals=busy,
        window_days=1,
        duration_minutes=30,
        start_hour=9,
        end_hour=18,
        timezone_name="UTC",
        now=ref_now,
        max_slots=5
    )
    # First slot: 9:00 - 9:30
    assert "09:00:00" in slots[0]["start"]
    # Second slot: 9:30 - 10:00
    assert "09:30:00" in slots[1]["start"]
    # 10:00 to 12:30 is busy; next available slot must be 12:30:00
    assert "12:30:00" in slots[2]["start"]


def test_working_hours_boundaries_and_now_in_middle():
    # Reference now is 13:45 (1:45 PM) in middle of day
    tz = "America/New_York"
    ref_now = datetime(2026, 11, 18, 13, 45, 0, tzinfo=ZoneInfo(tz))

    slots = compute_candidate_slots(
        busy_intervals=[],
        window_days=1,
        duration_minutes=30,
        start_hour=9,
        end_hour=18,
        timezone_name=tz,
        now=ref_now,
        max_slots=10
    )
    # All slots on day 1 must start AFTER 13:45
    for s in slots:
        start_dt = datetime.fromisoformat(s["start"])
        assert start_dt > ref_now
        # Must finish before or at 18:00
        end_dt = datetime.fromisoformat(s["end"])
        assert end_dt.hour <= 18


def test_timezone_conversion():
    # Test Asia/Kolkata (IST = UTC + 5:30)
    ref_now = datetime(2026, 11, 18, 8, 0, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    busy = [
        {"start": "2026-11-18T04:30:00Z", "end": "2026-11-18T05:30:00Z"}  # 10:00 - 11:00 IST
    ]
    slots = compute_candidate_slots(
        busy_intervals=busy,
        window_days=1,
        duration_minutes=30,
        start_hour=9,
        end_hour=18,
        timezone_name="Asia/Kolkata",
        now=ref_now,
        max_slots=4
    )
    assert len(slots) == 4
    # Slot 1: 09:00 - 09:30 IST
    assert "09:00:00" in slots[0]["start"]
    # Slot 2: 09:30 - 10:00 IST
    assert "09:30:00" in slots[1]["start"]
    # 10:00 - 11:00 IST is busy; slot 3: 11:00 - 11:30 IST
    assert "11:00:00" in slots[2]["start"]
