"""
Tests for api.mock_client and api.webhook_handler modules
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from datetime import datetime, timedelta

from api.mock_client import CalendlyMockClient
from api.webhook_handler import WebhookHandler
from api.calendly_integration import CalendlyClient


# --- Mock Client Tests ---

class TestCalendlyMockClient:
    @pytest.fixture
    def mock_client(self):
        appointment_types = {
            "consultation": {"name": "General Consultation", "duration": 30, "uuid": "test-uuid-1"},
            "followup": {"name": "Follow-up", "duration": 15, "uuid": "test-uuid-2"},
        }
        business_hours = {
            "monday": {"start": "08:00", "end": "18:00"},
            "tuesday": {"start": "08:00", "end": "18:00"},
            "wednesday": {"start": "08:00", "end": "18:00"},
            "thursday": {"start": "08:00", "end": "18:00"},
            "friday": {"start": "08:00", "end": "18:00"},
            "saturday": {"start": "09:00", "end": "14:00"},
            "sunday": None,
        }

        def normalize(apt_type):
            key = apt_type.lower().replace(" ", "").replace("-", "")
            for k in appointment_types:
                if k in key or key in k:
                    return k
            return "consultation"

        return CalendlyMockClient(
            appointment_types=appointment_types,
            business_hours=business_hours,
            mock_bookings={},
            normalize_appointment_type_fn=normalize,
        )

    @pytest.mark.asyncio
    async def test_get_availability_weekday(self, mock_client):
        # Find next Monday
        today = datetime.now()
        days_ahead = (0 - today.weekday()) % 7 or 7
        next_monday = today + timedelta(days=days_ahead)
        date_str = next_monday.strftime("%Y-%m-%d")

        result = await mock_client._mock_get_availability(date_str, "consultation")
        assert "date" in result
        assert "available_slots" in result
        assert len(result["available_slots"]) > 0

    @pytest.mark.asyncio
    async def test_get_availability_sunday(self, mock_client):
        # Find next Sunday
        today = datetime.now()
        days_ahead = (6 - today.weekday()) % 7 or 7
        next_sunday = today + timedelta(days=days_ahead)
        date_str = next_sunday.strftime("%Y-%m-%d")

        result = await mock_client._mock_get_availability(date_str, "consultation")
        assert len(result["available_slots"]) == 0

    @pytest.mark.asyncio
    async def test_create_booking(self, mock_client):
        result = await mock_client._mock_create_booking(
            appointment_type="consultation",
            date="2026-04-15",
            start_time="09:00",
            patient_name="John Doe",
            patient_email="john@example.com",
            patient_phone="555-123-4567",
            reason="Checkup",
        )
        assert result["status"] == "confirmed"
        assert result["patient_name"] == "John Doe"
        assert "booking_id" in result
        assert "confirmation_code" in result

    @pytest.mark.asyncio
    async def test_cancel_booking(self, mock_client):
        # Create then cancel
        booking = await mock_client._mock_create_booking(
            appointment_type="consultation",
            date="2026-04-15",
            start_time="10:00",
            patient_name="Jane Doe",
            patient_email="jane@example.com",
            patient_phone="555-000-0000",
            reason="Test",
        )
        booking_id = booking["booking_id"]

        result = await mock_client._mock_cancel_booking(booking_id)
        assert result["status"] == "cancelled"

    @pytest.mark.asyncio
    async def test_cancel_nonexistent_booking(self, mock_client):
        result = await mock_client._mock_cancel_booking("nonexistent-id")
        assert "error" in result or result.get("status") != "cancelled"


# --- Webhook Handler Tests ---

class TestWebhookHandler:
    @pytest.fixture
    def handler(self):
        return WebhookHandler(
            api_key=None,
            base_url="https://api.calendly.com",
            pending_bookings={},
            real_bookings={},
        )

    @pytest.mark.asyncio
    async def test_process_unknown_event(self, handler):
        result = await handler.process_webhook_event({"event": "unknown.event", "payload": {}})
        assert result.get("processed") is False or result.get("error")

    def test_webhook_logs_empty(self, handler):
        logs = handler.get_webhook_logs(limit=10)
        assert isinstance(logs, list)

    def test_webhook_status(self, handler):
        status = handler.get_webhook_status()
        assert "total_events_received" in status
        assert status["total_events_received"] == 0


# --- CalendlyClient Integration Tests ---

class TestCalendlyClientIntegration:
    @pytest.fixture
    def client(self):
        """Create a CalendlyClient that forces mock mode"""
        os.environ["CALENDLY_API_KEY"] = ""
        c = CalendlyClient()
        c.use_mock = True
        return c

    def test_normalize_appointment_type(self, client):
        assert client._normalize_appointment_type("consultation") == "consultation"
        assert client._normalize_appointment_type("General Consultation") == "consultation"
        assert client._normalize_appointment_type("follow-up") == "followup"
        assert client._normalize_appointment_type("unknown_type") == "consultation"

    @pytest.mark.asyncio
    async def test_get_availability_delegates_to_mock(self, client):
        today = datetime.now()
        tomorrow = today + timedelta(days=1)
        if tomorrow.weekday() == 6:  # Sunday
            tomorrow += timedelta(days=1)
        date_str = tomorrow.strftime("%Y-%m-%d")

        result = await client.get_availability(date=date_str, appointment_type="consultation")
        assert "available_slots" in result

    @pytest.mark.asyncio
    async def test_create_and_cancel_booking_mock(self, client):
        booking = await client.create_booking(
            appointment_type="consultation",
            date="2026-04-15",
            start_time="09:00",
            patient_name="Test Patient",
            patient_email="test@example.com",
            patient_phone="555-000-0000",
            reason="Test",
        )
        assert "booking_id" in booking

        cancel_result = await client.cancel_booking(booking["booking_id"])
        assert cancel_result["status"] == "cancelled"

    def test_webhook_status_delegated(self, client):
        status = client.get_webhook_status()
        assert "total_events_received" in status
