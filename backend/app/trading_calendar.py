"""Official NSE/BSE Equity Trading Holiday Calendar & Day Arithmetic.

Inspired by OpenAlgo's ``utils/trading_calendar.py`` pattern:
- Keeps equity market status accurate on NSE holidays (not just weekends).
- Supports special sessions (e.g., Diwali Muhurat Trading) that override weekends.
- Falls back gracefully to Mon-Fri if a future year is outside the built-in table.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, Optional

# Official NSE Capital Market trading holidays (equity segment)
# Dates in ISO format YYYY-MM-DD -> human-readable holiday name
NSE_TRADING_HOLIDAYS: Dict[str, str] = {
    # 2025
    "2025-02-26": "Mahashivratri",
    "2025-03-14": "Holi",
    "2025-03-31": "Id-Ul-Fitr (Ramadan Eid)",
    "2025-04-10": "Shri Mahavir Jayanti",
    "2025-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
    "2025-04-18": "Good Friday",
    "2025-05-01": "Maharashtra Day",
    "2025-08-15": "Independence Day",
    "2025-08-27": "Ganesh Chaturthi",
    "2025-10-02": "Mahatma Gandhi Jayanti / Dussehra",
    "2025-10-21": "Diwali Laxmi Pujan",
    "2025-10-22": "Diwali Balipratipada",
    "2025-11-05": "Prakash Gurpurb Sri Guru Nanak Dev",
    "2025-12-25": "Christmas",
    # 2026
    "2026-01-26": "Republic Day",
    "2026-03-03": "Holi",
    "2026-03-26": "Shri Ram Navami",
    "2026-03-31": "Shri Mahavir Jayanti",
    "2026-04-03": "Good Friday",
    "2026-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
    "2026-05-01": "Maharashtra Day",
    "2026-05-28": "Bakri Id",
    "2026-06-26": "Muharram",
    "2026-09-14": "Ganesh Chaturthi",
    "2026-10-02": "Mahatma Gandhi Jayanti",
    "2026-10-20": "Dussehra",
    "2026-11-10": "Diwali Balipratipada",
    "2026-11-24": "Prakash Gurpurb Sri Guru Nanak Dev",
    "2026-12-25": "Christmas",
    # 2027 (provisional major fixed/recurring NSE holidays)
    "2027-01-26": "Republic Day",
    "2027-03-22": "Holi",
    "2027-03-26": "Good Friday",
    "2027-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
    "2027-05-01": "Maharashtra Day",
    "2027-08-15": "Independence Day",
    "2027-10-02": "Mahatma Gandhi Jayanti",
    "2027-12-25": "Christmas",
}

# Special weekend sessions (e.g., Diwali Muhurat trading)
SPECIAL_SESSIONS: Dict[str, str] = {
    "2026-11-08": "Diwali Muhurat Trading (Special Session)",
}


def holiday_name(day: date) -> Optional[str]:
    """Return NSE holiday name if ``day`` is a trading holiday, else None."""
    return NSE_TRADING_HOLIDAYS.get(day.isoformat())


def special_session_name(day: date) -> Optional[str]:
    """Return special session label if ``day`` hosts an extraordinary session."""
    return SPECIAL_SESSIONS.get(day.isoformat())


def is_trading_day(day: date) -> bool:
    """Whether NSE equity cash market trades on ``day``."""
    iso = day.isoformat()
    if iso in SPECIAL_SESSIONS:
        return True
    if iso in NSE_TRADING_HOLIDAYS:
        return False
    return day.weekday() < 5


def prev_trading_day(day: date) -> date:
    """Most recent trading day strictly before ``day``."""
    cursor = day - timedelta(days=1)
    for _ in range(30):
        if is_trading_day(cursor):
            return cursor
        cursor -= timedelta(days=1)
    return cursor


def next_trading_day(day: date) -> date:
    """Next trading day strictly after ``day``."""
    cursor = day + timedelta(days=1)
    for _ in range(30):
        if is_trading_day(cursor):
            return cursor
        cursor += timedelta(days=1)
    return cursor
