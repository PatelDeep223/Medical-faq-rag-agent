"""
Tests for agent.date_parser module
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from datetime import datetime, timedelta
from agent.date_parser import (
    parse_time_preference,
    extract_time,
    extract_date_parts,
    extract_date_iso,
    extract_hour,
    match_slot_to_message,
    format_date_display,
    parse_display_date_to_iso,
    parse_display_time_to_24h,
    extract_contact_info,
)


class TestParseTimePreference:
    def test_morning(self):
        result = parse_time_preference("I prefer morning appointments")
        assert result["is_morning"] is True
        assert result["is_afternoon"] is False

    def test_afternoon(self):
        result = parse_time_preference("Afternoon works better")
        assert result["is_afternoon"] is True
        assert result["is_morning"] is False

    def test_asap(self):
        result = parse_time_preference("As soon as possible please")
        assert result["is_asap"] is True

    def test_no_preference(self):
        result = parse_time_preference("Any time is fine")
        assert result["is_morning"] is False
        assert result["is_afternoon"] is False
        assert result["is_asap"] is False


class TestExtractTime:
    def test_12h_with_minutes(self):
        assert extract_time("2:30 PM") == "14:30"
        assert extract_time("9:00 AM") == "09:00"

    def test_12h_without_minutes(self):
        assert extract_time("2 PM") == "14:00"
        assert extract_time("9 AM") == "09:00"

    def test_noon_midnight(self):
        assert extract_time("12 PM") == "12:00"
        assert extract_time("12 AM") == "00:00"

    def test_no_time(self):
        assert extract_time("tomorrow please") is None
        assert extract_time("I want an appointment") is None


class TestExtractDateIso:
    def test_today(self):
        result = extract_date_iso("I want an appointment today")
        expected = datetime.now().strftime("%Y-%m-%d")
        assert result == expected

    def test_tomorrow(self):
        result = extract_date_iso("How about tomorrow?")
        expected = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        assert result == expected

    def test_iso_format(self):
        assert extract_date_iso("2026-04-15 works") == "2026-04-15"

    def test_no_date(self):
        assert extract_date_iso("I feel sick") is None


class TestExtractHour:
    def test_12h_format(self):
        assert extract_hour("09:00 AM") == 9
        assert extract_hour("02:30 PM") == 14

    def test_24h_format(self):
        assert extract_hour("14:30") == 14
        assert extract_hour("09:00") == 9

    def test_fallback(self):
        # Should return some reasonable default
        result = extract_hour("invalid")
        assert isinstance(result, int)


class TestMatchSlotToMessage:
    def setup_method(self):
        self.slots = [
            {
                "date": "Monday, April 7",
                "full_date": "2026-04-07",
                "start_time": "09:00 AM",
                "end_time": "09:30 AM",
                "raw_time": "09:00",
                "display_text": "Monday, April 7 at 09:00 AM",
                "available": True,
            },
            {
                "date": "Monday, April 7",
                "full_date": "2026-04-07",
                "start_time": "02:00 PM",
                "end_time": "02:30 PM",
                "raw_time": "14:00",
                "display_text": "Monday, April 7 at 02:00 PM",
                "available": True,
            },
        ]

    def test_display_text_match(self):
        result = match_slot_to_message("Monday, April 7 at 09:00 AM", self.slots)
        assert result is not None
        assert result["raw_time"] == "09:00"

    def test_time_only_match(self):
        result = match_slot_to_message("2 PM please", self.slots)
        assert result is not None
        assert result["raw_time"] == "14:00"

    def test_no_match(self):
        result = match_slot_to_message("5 PM", self.slots)
        assert result is None

    def test_empty_slots(self):
        result = match_slot_to_message("9 AM", [])
        assert result is None


class TestFormatDateDisplay:
    def test_formats_correctly(self):
        dt = datetime(2026, 4, 7)
        result = format_date_display(dt)
        assert "Tuesday" in result
        assert "April" in result
        assert "07" in result or "7" in result


class TestParseDisplayDateToIso:
    def test_parses_display_date(self):
        result = parse_display_date_to_iso("Monday, April 07")
        assert result is not None
        assert "04" in result and "07" in result

    def test_returns_none_for_invalid(self):
        result = parse_display_date_to_iso("not a date")
        assert result is None


class TestParseDisplayTimeTo24h:
    def test_pm(self):
        assert parse_display_time_to_24h("2:00 PM") == "14:00"
        assert parse_display_time_to_24h("12:30 PM") == "12:30"

    def test_am(self):
        assert parse_display_time_to_24h("9:00 AM") == "09:00"
        assert parse_display_time_to_24h("12:00 AM") == "00:00"

    def test_invalid(self):
        # Function returns input as-is when it can't parse
        result = parse_display_time_to_24h("invalid")
        assert result is None or result == "invalid"


class TestExtractContactInfo:
    def test_email(self):
        result = extract_contact_info("My email is john@example.com")
        assert result["email"] == "john@example.com"

    def test_phone(self):
        result = extract_contact_info("Call me at 555-123-4567")
        assert result["phone"] is not None
        assert "555" in result["phone"]

    def test_name(self):
        result = extract_contact_info("My name is John Smith")
        assert result["name"] is not None
        assert "John" in result["name"]

    def test_combined(self):
        result = extract_contact_info("I'm Jane Doe, jane@email.com, 555-987-6543")
        assert result["email"] == "jane@email.com"
        assert result["phone"] is not None

    def test_no_info(self):
        result = extract_contact_info("I want an appointment")
        assert result["email"] is None
        assert result["phone"] is None
