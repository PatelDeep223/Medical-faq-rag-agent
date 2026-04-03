"""
Tests for agent.intent_detector module
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from agent.intent_detector import (
    is_rejection,
    is_cancellation_intent,
    is_rescheduling_intent,
    is_scheduling_intent,
    is_availability_intent,
    detect_appointment_type,
    check_faq_keywords,
    is_faq_question,
)


class TestIsRejection:
    def test_single_word_no(self):
        assert is_rejection("no") is True
        assert is_rejection("nope") is True
        assert is_rejection("nah") is True

    def test_two_word_rejections(self):
        assert is_rejection("no thanks") is True
        assert is_rejection("not interested") is True
        assert is_rejection("not now") is True

    def test_pattern_rejections(self):
        assert is_rejection("I don't want that") is True
        assert is_rejection("That doesn't work for me") is True
        assert is_rejection("Can't do that time") is True
        assert is_rejection("I'd like a different time") is True

    def test_not_rejections(self):
        assert is_rejection("yes") is False
        assert is_rejection("sounds good") is False
        assert is_rejection("I'd like the 9am slot") is False
        assert is_rejection("My name is John") is False


class TestIsCancellationIntent:
    def test_cancel_keywords(self):
        assert is_cancellation_intent("I want to cancel my appointment") is True
        assert is_cancellation_intent("cancel booking") is True
        assert is_cancellation_intent("I can't make it") is True

    def test_not_cancellation(self):
        assert is_cancellation_intent("I want to book an appointment") is False
        assert is_cancellation_intent("What time is available?") is False


class TestIsReschedulingIntent:
    def test_reschedule_keywords(self):
        assert is_rescheduling_intent("I need to reschedule") is True
        assert is_rescheduling_intent("Can I change the time?") is True
        assert is_rescheduling_intent("I want a different date") is True
        assert is_rescheduling_intent("Move my appointment") is True

    def test_not_rescheduling(self):
        assert is_rescheduling_intent("I want to book an appointment") is False
        assert is_rescheduling_intent("What's the address?") is False


class TestIsSchedulingIntent:
    def test_scheduling_keywords(self):
        assert is_scheduling_intent("I want to book an appointment") is True
        assert is_scheduling_intent("I need to schedule a visit") is True
        assert is_scheduling_intent("I need to see a doctor") is True

    def test_not_scheduling(self):
        assert is_scheduling_intent("What are your hours?") is False
        assert is_scheduling_intent("Do you accept insurance?") is False


class TestIsAvailabilityIntent:
    def test_availability_keywords(self):
        assert is_availability_intent("What's available tomorrow?") is True
        assert is_availability_intent("Check availability") is True
        assert is_availability_intent("When can I come in?") is True

    def test_not_availability(self):
        assert is_availability_intent("I want to cancel") is False


class TestDetectAppointmentType:
    def test_follow_up(self):
        assert detect_appointment_type("I have a follow up") == "followup"
        assert detect_appointment_type("follow-up visit") == "followup"

    def test_physical(self):
        assert detect_appointment_type("I need a physical exam") == "physical"
        assert detect_appointment_type("annual physical") == "physical"

    def test_specialist(self):
        assert detect_appointment_type("specialist consultation") == "specialist"

    def test_default_consultation(self):
        assert detect_appointment_type("I have a headache") == "consultation"
        assert detect_appointment_type("feeling sick") == "consultation"


class TestCheckFaqKeywords:
    def test_insurance_keywords(self):
        assert check_faq_keywords("Do you accept insurance?") == "insurance"
        assert check_faq_keywords("Blue Cross coverage") == "insurance"

    def test_location_keywords(self):
        assert check_faq_keywords("Where is the clinic?") == "location"
        assert check_faq_keywords("What's the address?") == "location"

    def test_hours_keywords(self):
        assert check_faq_keywords("What are your hours?") == "hours"
        assert check_faq_keywords("When do you open?") == "hours"

    def test_parking(self):
        assert check_faq_keywords("Is there parking available?") == "parking"

    def test_no_match(self):
        assert check_faq_keywords("I want to book an appointment") is None
        assert check_faq_keywords("9am tomorrow") is None


class TestIsFaqQuestion:
    def test_questions(self):
        assert is_faq_question("What insurance do you accept?") is True
        assert is_faq_question("Where is the clinic located?") is True
        assert is_faq_question("How do I get there?") is True

    def test_not_questions(self):
        assert is_faq_question("yes") is False
        assert is_faq_question("9am") is False
        assert is_faq_question("tomorrow morning") is False
