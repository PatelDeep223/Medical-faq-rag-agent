"""
Intent detection utilities for the scheduling agent.

Extracts all intent detection logic from scheduling_agent.py into standalone
pure functions. Each function takes a message string and returns a detection
result without side effects.
"""

import re
from typing import Optional


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

FAQ_KEYWORDS: dict = {
    'insurance': [
        'insurance', 'accept', 'coverage', 'blue cross', 'aetna',
        'cigna', 'medicare', 'medicaid',
    ],
    'location': [
        'location', 'address', 'where', 'directions', 'how to get',
    ],
    'hours': [
        'hours', 'open', 'close', 'when open', 'business hours', 'what time',
    ],
    'parking': [
        'parking', 'park', 'garage', 'validation',
    ],
    'cancellation': [
        'cancel', 'cancellation', 'reschedule', 'change appointment',
    ],
    'first_visit': [
        'first visit', 'new patient', 'what to bring', 'what do i bring',
        'documents',
    ],
    'contact': [
        'phone', 'call', 'contact', 'reach', 'number',
    ],
    'payment': [
        'payment', 'pay', 'cost', 'price', 'billing', 'fee', 'charge',
    ],
}

SCHEDULING_INDICATORS: list = [
    'yes', 'no', 'ok', 'okay', 'sure', 'that works', 'sounds good',
    'morning', 'afternoon', 'tomorrow', 'today', 'next week',
    '9am', '10am', '2pm', '3pm', 'monday', 'tuesday', 'wednesday',
]

REJECTION_PATTERNS: list = [
    r"don't want",
    r"doesn't work",
    r"won't work",
    r"can't do",
    r"not working",
    r"not good",
    r"not interested",
    r"no thanks",
    r"none of",
    r"not any",
    r"reject",
    r"decline",
    r"refuse",
    r"cancel",
    r"wrong",
    r"different time",
    r"other time",
    r"else",
]

CANCELLATION_KEYWORDS: list = [
    'cancel', 'cancellation', 'cancel this', 'cancel my', 'cancel the',
    'i will cancel', 'i want to cancel', 'i need to cancel',
    'cancel booking', 'cancel appointment', 'cancel my appointment',
    'remove', 'delete', "don't want", "don't want",
    'no longer need', "can't make it", "can't make it",
    "wont make it", "won't make it",
]

RESCHEDULING_KEYWORDS: list = [
    'reschedule', 're-schedule', 'change time', 'change date',
    'change appointment', 'move appointment', 'different time',
    'different date', 'new time', 'new date', 'switch time',
    'switch date', 'change my appointment', 'move my appointment',
    'i need to reschedule', 'i want to reschedule', 'can i reschedule',
    'change the time', 'change the date', 'modify appointment',
]

# Private constants used internally by helper functions.
_SCHEDULING_KEYWORDS: list = [
    'appointment', 'schedule', 'book', 'see doctor', 'see a doctor',
    'visit', 'checkup', 'need to see',
]

_AVAILABILITY_KEYWORDS: list = [
    'check availability', 'check available', 'show availability',
    'available slots', 'available times', 'what times', 'when available',
    'availability', 'available', 'when can', 'open slots',
]

_QUESTION_INDICATORS: list = [
    'what', 'where', 'when', 'how', 'do you', 'can you',
    'do they', 'is there',
]


# ---------------------------------------------------------------------------
# Intent detection functions
# ---------------------------------------------------------------------------

def is_rejection(message: str) -> bool:
    """Check if *message* is a rejection or negative response.

    Handles single-word rejections (no, nope, nah ...), two-word rejections
    (no thanks, not really ...), regex patterns (don't want, doesn't work ...)
    and short messages that start with "not".

    Args:
        message: The raw user message.

    Returns:
        ``True`` when the message expresses rejection.
    """
    message = message.strip()
    message_words = message.split()
    lower_msg = message.lower()

    # Single word rejections
    if len(message_words) == 1 and lower_msg in (
        "no", "not", "none", "nope", "nah",
    ):
        return True

    # Two word rejections
    if len(message_words) <= 2:
        if lower_msg in (
            "no thanks", "not really", "not yet", "not now",
            "no way", "not interested",
        ):
            return True
        if lower_msg.startswith("not ") and len(message_words) == 2:
            second_word = message_words[1].lower()
            if second_word in (
                "interested", "sure", "ready", "now", "yet",
                "today", "working", "good",
            ):
                return True

    # Check for rejection patterns in context
    for pattern in REJECTION_PATTERNS:
        if re.search(pattern, lower_msg, re.IGNORECASE):
            return True

    # Short messages starting with "not" (likely rejection)
    if lower_msg.startswith("not ") and len(message_words) <= 4:
        # Exclude uncertainty phrases like "not sure"
        if "sure" not in lower_msg and "certain" not in lower_msg:
            return True

    return False


def is_cancellation_intent(message: str) -> bool:
    """Check if *message* indicates the user wants to cancel a booking.

    Args:
        message: The raw user message.

    Returns:
        ``True`` when cancellation intent is detected.
    """
    message_lower = message.lower().strip()

    for keyword in CANCELLATION_KEYWORDS:
        if keyword in message_lower:
            return True

    return False


def is_rescheduling_intent(message: str) -> bool:
    """Check if *message* indicates the user wants to reschedule a booking.

    Args:
        message: The raw user message.

    Returns:
        ``True`` when rescheduling intent is detected.
    """
    message_lower = message.lower().strip()

    for keyword in RESCHEDULING_KEYWORDS:
        if keyword in message_lower:
            return True

    return False


def is_scheduling_intent(message: str) -> bool:
    """Check if *message* expresses an intent to schedule an appointment.

    Keywords checked include 'book', 'schedule', 'appointment',
    'see a doctor', 'need to see', etc.

    Args:
        message: The raw user message.

    Returns:
        ``True`` when scheduling intent is detected.
    """
    lower_msg = message.lower().strip()

    for keyword in _SCHEDULING_KEYWORDS:
        if keyword in lower_msg:
            return True

    return False


def is_availability_intent(message: str) -> bool:
    """Check if *message* expresses an intent to check appointment availability.

    Keywords checked include 'availability', 'available', 'when can',
    'open slots', etc.

    Args:
        message: The raw user message.

    Returns:
        ``True`` when availability-check intent is detected.
    """
    lower_msg = message.lower().strip()

    for keyword in _AVAILABILITY_KEYWORDS:
        if keyword in lower_msg:
            return True

    return False


def detect_appointment_type(message: str) -> Optional[str]:
    """Map a user description to an appointment type key.

    Returns one of ``'consultation'``, ``'followup'``, ``'physical'``, or
    ``'specialist'`` based on keyword matching.  Falls back to
    ``'consultation'`` when no specific type is detected.

    Args:
        message: The raw user message describing why they need an appointment.

    Returns:
        The appointment type key string.
    """
    lower_msg = message.lower()

    if any(word in lower_msg for word in (
        'follow', 'followup', 'follow-up', 'check up', 'checkup',
    )):
        return 'followup'

    if any(word in lower_msg for word in (
        'physical', 'exam', 'examination',
    )):
        return 'physical'

    if any(word in lower_msg for word in (
        'specialist', 'cardio', 'derm', 'neuro',
    )):
        return 'specialist'

    # Default when no specific type matches
    return 'consultation'


def check_faq_keywords(message: str) -> Optional[str]:
    """Return the FAQ category whose keywords match *message*, or ``None``.

    This performs only the fast keyword-matching step.  It does **not** call
    the FAQ retriever (semantic search stays in the agent).

    Args:
        message: The raw user message.

    Returns:
        The FAQ category key (e.g. ``'insurance'``, ``'hours'``) if a keyword
        match is found, otherwise ``None``.
    """
    lower_msg = message.lower().strip()

    # Short scheduling-style messages are not FAQ queries
    if (
        len(message.split()) <= 3
        and any(ind in lower_msg for ind in SCHEDULING_INDICATORS)
    ):
        return None

    for category, keywords in FAQ_KEYWORDS.items():
        if any(keyword in lower_msg for keyword in keywords):
            return category

    return None


def is_faq_question(message: str) -> bool:
    """Return ``True`` if *message* looks like a general question.

    Checks for question words (what, where, when, how, do you, etc.) and
    ensures the message is longer than two words so that short scheduling
    responses are not misidentified.

    Args:
        message: The raw user message.

    Returns:
        ``True`` when the message appears to be a question and is not a
        simple scheduling response.
    """
    lower_msg = message.lower().strip()

    # Very short messages that match scheduling indicators are not questions
    if (
        len(message.split()) <= 3
        and any(ind in lower_msg for ind in SCHEDULING_INDICATORS)
    ):
        return False

    # Must contain a question indicator and be longer than two words
    if (
        any(indicator in lower_msg for indicator in _QUESTION_INDICATORS)
        and len(message.split()) > 2
    ):
        return True

    return False
