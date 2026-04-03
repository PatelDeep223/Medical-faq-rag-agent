"""
Standalone date/time parsing utilities extracted from scheduling_agent.py.
Provides functions for parsing dates, times, and contact info from
free-form user messages in the appointment scheduling flow.
"""

import re
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta


# ---------------------------------------------------------------------------
# Compiled regex constants
# ---------------------------------------------------------------------------

DATE_PATTERNS: List[re.Pattern] = [
    # "Wednesday, December 17"
    re.compile(
        r'(monday|tuesday|wednesday|thursday|friday|saturday|sunday)'
        r'[,\s]+'
        r'(january|february|march|april|may|june|july|august|september|october|november|december)'
        r'[,\s]+(\d{1,2})',
        re.IGNORECASE,
    ),
    # "December 17"
    re.compile(
        r'(january|february|march|april|may|june|july|august|september|october|november|december)'
        r'[,\s]+(\d{1,2})',
        re.IGNORECASE,
    ),
    # "12/17" or "12/17/2024"
    re.compile(
        r'(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?',
    ),
]

# "12:00 PM", "12 PM", "12:00pm", "2:30 pm"
TIME_PATTERN: re.Pattern = re.compile(
    r'(\d{1,2}):?(\d{2})?\s*(am|pm)',
    re.IGNORECASE,
)

EMAIL_PATTERN: re.Pattern = re.compile(
    r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
    re.IGNORECASE,
)

PHONE_PATTERN: re.Pattern = re.compile(
    r'(\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}',
)

NAME_PREFIX_PATTERN: re.Pattern = re.compile(
    r'^(my name is|i am|this is|name:|i\'m|im)\s*',
    re.IGNORECASE,
)

MONTH_MAP: Dict[str, int] = {
    'january': 1,
    'february': 2,
    'march': 3,
    'april': 4,
    'may': 5,
    'june': 6,
    'july': 7,
    'august': 8,
    'september': 9,
    'october': 10,
    'november': 11,
    'december': 12,
}


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def parse_time_preference(message: str) -> dict:
    """Detect morning / afternoon / asap intent from a user message.

    Mirrors scheduling_agent ``_handle_time_preference`` lines 399-402.

    Returns:
        dict with keys ``is_morning``, ``is_afternoon``, ``is_asap`` (all bool).
    """
    lower_msg = message.lower()
    return {
        "is_morning": any(w in lower_msg for w in ['morning', 'am', 'early']),
        "is_afternoon": any(w in lower_msg for w in ['afternoon', 'evening', 'pm', 'later']),
        "is_asap": any(w in lower_msg for w in ['asap', 'soon as possible', 'urgent', 'today', 'tomorrow']),
    }


def extract_time(message: str) -> Optional[str]:
    """Extract a time like "9am" or "2:30 PM" and return normalised "HH:MM".

    Mirrors ``_handle_slot_selection`` lines 570-580.

    Returns:
        24-hour ``"HH:MM"`` string, or ``None`` if no time found.
    """
    lower_msg = message.lower()
    m = TIME_PATTERN.search(lower_msg)
    if not m:
        return None

    hour = int(m.group(1))
    minute = int(m.group(2)) if m.group(2) else 0
    period = m.group(3).upper()

    if period == "PM" and hour != 12:
        hour += 12
    elif period == "AM" and hour == 12:
        hour = 0

    return f"{hour:02d}:{minute:02d}"


def extract_date_parts(message: str) -> list:
    """Try multiple date regex patterns and return the first set of matched groups.

    Mirrors ``_handle_slot_selection`` lines 557-567.

    Returns:
        List of matched group strings (possibly containing ``None`` entries),
        or an empty list when nothing matches.
    """
    for pattern in DATE_PATTERNS:
        m = pattern.search(message)
        if m:
            return list(m.groups())
    return []


def extract_date_iso(message: str) -> Optional[str]:
    """Parse natural-language or numeric date references into ``YYYY-MM-DD``.

    Handles: ``"today"``, ``"tomorrow"``, ``"next week"``, ``"next monday"``
    (and other day names), explicit dates like ``"January 15"``, ``"1/15"``,
    ``"2024-01-15"``.

    Mirrors ``_handle_rescheduling_booking`` lines 1638-1663 **and**
    ``_handle_checking_specific_date`` lines 2470-2516.

    Returns:
        ``"YYYY-MM-DD"`` string or ``None``.
    """
    lower_msg = message.lower().strip()
    today = datetime.now()

    # Relative keywords ------------------------------------------------
    if "today" in lower_msg:
        return today.strftime("%Y-%m-%d")
    if "tomorrow" in lower_msg:
        return (today + timedelta(days=1)).strftime("%Y-%m-%d")
    if "next week" in lower_msg:
        return (today + timedelta(days=7)).strftime("%Y-%m-%d")

    # Day-of-week names ("next monday", "friday", etc.) ----------------
    day_names = [
        'monday', 'tuesday', 'wednesday', 'thursday',
        'friday', 'saturday', 'sunday',
    ]
    if any(day in lower_msg for day in day_names):
        for i in range(1, 14):
            check_date = today + timedelta(days=i)
            if check_date.strftime("%A").lower() in lower_msg:
                return check_date.strftime("%Y-%m-%d")

    # Numeric patterns -------------------------------------------------
    # YYYY-MM-DD
    m = re.search(r'(\d{4})[/-](\d{1,2})[/-](\d{1,2})', message)
    if m:
        try:
            parsed = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            return parsed.strftime("%Y-%m-%d")
        except ValueError:
            pass

    # MM/DD or MM/DD/YYYY
    m = re.search(r'(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?', message)
    if m:
        month = int(m.group(1))
        day = int(m.group(2))
        year = int(m.group(3)) if m.group(3) else today.year
        if year < 100:
            year += 2000 if year < 50 else 1900
        try:
            target = datetime(year, month, day)
            return target.strftime("%Y-%m-%d")
        except ValueError:
            pass

    # Month name + day  ("January 15", "december 3") ------------------
    for month_name, month_num in MONTH_MAP.items():
        if month_name in lower_msg:
            day_match = re.search(r'\b(\d{1,2})\b', message)
            if day_match:
                day = int(day_match.group(1))
                year = today.year
                try:
                    target = datetime(year, month_num, day)
                    if target < today:
                        target = datetime(year + 1, month_num, day)
                    return target.strftime("%Y-%m-%d")
                except ValueError:
                    pass
            break

    return None


def extract_hour(time_str: str) -> int:
    """Parse ``"09:00 AM"`` or ``"14:30"`` and return the hour (0-23).

    Mirrors ``_handle_time_preference`` lines 428-442.

    Returns:
        Integer hour in 0-23 range.  Falls back to ``12`` if parsing fails.
    """
    try:
        upper = time_str.upper().strip()
        if "AM" in upper or "PM" in upper:
            time_obj = datetime.strptime(upper, "%I:%M %p")
            return time_obj.hour
        else:
            hour_part = time_str.split(":")[0]
            return int(hour_part) % 24
    except Exception:
        m = re.search(r'(\d{1,2})', time_str)
        return int(m.group(1)) % 24 if m else 12


def match_slot_to_message(
    message: str,
    available_slots: list,
) -> Optional[dict]:
    """Run the full slot-matching algorithm against *available_slots*.

    Tries (in order):
    1. Exact ``display_text`` match inside the message.
    2. Date + time combined match.
    3. Partial / relaxed match.
    4. Time-only match (last resort).

    Mirrors ``_handle_slot_selection`` lines 582-658.

    Returns:
        The matched slot ``dict``, or ``None``.
    """
    lower_msg = message.lower()

    # Pre-extract date parts and time from the user message
    user_date_parts = extract_date_parts(message)
    user_time = extract_time(message)

    # --- 1. Exact display_text match -----------------------------------
    for slot in available_slots:
        slot_display = slot.get("display_text", "").lower()
        if slot_display and slot_display in lower_msg:
            return slot

    # --- 2. Date + time combined match ---------------------------------
    if user_date_parts and user_time:
        for slot in available_slots:
            slot_date = slot.get("date", "").lower()
            slot_raw_time = slot.get("raw_time", "")
            slot_time = slot.get("start_time", "").lower()

            # Check date
            date_matches = False
            if slot_date:
                match_count = sum(
                    1 for part in user_date_parts
                    if part and part.lower() in slot_date
                )
                if match_count >= 2:
                    date_matches = True

            # Check time
            time_matches = False
            if slot_raw_time and user_time:
                time_matches = (slot_raw_time == user_time)
            elif slot_time and user_time:
                hour_str = str(int(user_time.split(":")[0]))
                period = "pm" if int(user_time.split(":")[0]) >= 12 else "am"
                if hour_str in slot_time and period in slot_time:
                    time_matches = True

            if date_matches and time_matches:
                return slot

    # --- 3. Partial / relaxed match ------------------------------------
    for slot in available_slots:
        slot_display = slot.get("display_text", "").lower()
        slot_time = slot.get("start_time", "").lower()
        slot_date = slot.get("date", "").lower()

        has_date_match = slot_date and any(
            part.lower() in slot_date for part in user_date_parts if part
        )
        has_time_match = slot_time and user_time and (
            user_time.split(":")[0] in slot_time
            or slot_time in lower_msg
        )

        if user_date_parts and user_time:
            if has_date_match and has_time_match:
                return slot
        elif (
            slot_time in lower_msg
            or slot_date in lower_msg
            or slot_display in lower_msg
            or lower_msg in slot_display
        ):
            return slot

    # --- 4. Time-only match (last resort) ------------------------------
    if available_slots and user_time:
        for slot in available_slots:
            slot_raw_time = slot.get("raw_time", "")
            slot_time = slot.get("start_time", "").lower()
            if (
                slot_raw_time == user_time
                or (slot_time and user_time.split(":")[0] in slot_time)
            ):
                return slot

    return None


def format_date_display(date: datetime) -> str:
    """Return a human-friendly date string like ``"Monday, January 15"``.

    Args:
        date: A :class:`~datetime.datetime` (or date-like) object.

    Returns:
        Formatted string.
    """
    return date.strftime("%A, %B %d")


def parse_display_date_to_iso(display_date: str) -> Optional[str]:
    """Convert ``"Monday, December 17"`` back to ``"YYYY-MM-DD"``.

    Uses the current year.  Mirrors ``_complete_rescheduling`` lines 1953-1963.

    Returns:
        ``"YYYY-MM-DD"`` string, or ``None`` on failure.
    """
    if re.match(r'\d{4}-\d{2}-\d{2}', display_date):
        # Already ISO format
        return display_date

    try:
        parsed = datetime.strptime(display_date, "%A, %B %d")
        parsed = parsed.replace(year=datetime.now().year)
        return parsed.strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        return None


def parse_display_time_to_24h(display_time: str) -> Optional[str]:
    """Convert ``"2:00 PM"`` to ``"14:00"``.

    Mirrors ``_complete_rescheduling`` lines 1966-1972.

    Returns:
        ``"HH:MM"`` string, or ``None`` on failure.
    """
    upper = (display_time or "").upper().strip()
    if "AM" not in upper and "PM" not in upper:
        # Assume already in 24-hour format or unusable
        return display_time if display_time else None

    try:
        time_obj = datetime.strptime(upper, "%I:%M %p")
        return time_obj.strftime("%H:%M")
    except (ValueError, TypeError):
        return None


def extract_contact_info(message: str) -> Dict[str, Optional[str]]:
    """Extract email, phone, and name from a free-form message.

    Mirrors ``_handle_patient_info`` lines ~832-878.

    Returns:
        ``{"email": str|None, "phone": str|None, "name": str|None}``
    """
    result: Dict[str, Optional[str]] = {
        "email": None,
        "phone": None,
        "name": None,
    }

    email_match = EMAIL_PATTERN.search(message)
    phone_match = PHONE_PATTERN.search(message)

    if email_match:
        result["email"] = email_match.group(0).lower().strip()

    if phone_match:
        phone = phone_match.group(0).strip()
        phone = re.sub(r'[^\d+]', '', phone)
        if not phone.startswith('+') and len(phone) == 10:
            phone = f"+1{phone}"
        result["phone"] = phone

    # Extract name: everything that is not the email/phone
    name_text = message
    if email_match:
        name_text = name_text.replace(email_match.group(0), "")
    if phone_match:
        name_text = name_text.replace(phone_match.group(0), "")

    # Strip common prefixes / suffixes
    name_text = NAME_PREFIX_PATTERN.sub('', name_text)
    name_text = re.sub(r'\s*(here|thanks|thank you)', '', name_text, flags=re.IGNORECASE)

    name = name_text.strip()
    if name:
        # Keep only letters, spaces, hyphens, apostrophes
        name = re.sub(r"[^a-zA-Z\s\-']", '', name).strip()
        if name and len(name) >= 2 and re.search(r'[a-zA-Z]', name):
            name_parts = name.split()
            name = ' '.join(part.capitalize() for part in name_parts)
            result["name"] = name

    return result
