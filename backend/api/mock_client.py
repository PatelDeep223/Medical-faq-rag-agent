"""
Calendly Mock Client
Provides mock implementations for development/testing when no real Calendly API key is available.
"""

import logging
import random
import string
from typing import Dict, Any
from datetime import datetime, timedelta
from urllib.parse import quote

logger = logging.getLogger(__name__)


class CalendlyMockClient:
    """
    Mock Calendly client for development and testing.
    Provides fake availability, booking creation, and cancellation.
    """

    def __init__(
        self,
        appointment_types: Dict[str, Dict],
        business_hours: Dict[str, Any],
        mock_bookings: Dict[str, Dict],
        user_url: str = None,
        normalize_appointment_type_fn=None,
    ):
        """
        Args:
            appointment_types: Dict of appointment type configs (key -> {name, duration, uuid}).
            business_hours: Dict of day name -> {start, end} or None.
            mock_bookings: Shared mutable dict for storing mock bookings.
            user_url: Optional Calendly user URL (for generating scheduling links).
            normalize_appointment_type_fn: Callable to normalize appointment type strings.
        """
        self.appointment_types = appointment_types
        self.business_hours = business_hours
        self.mock_bookings = mock_bookings
        self.user_url = user_url
        self._normalize_appointment_type = normalize_appointment_type_fn

    async def _mock_get_availability(
        self,
        date: str,
        appointment_type: str
    ) -> Dict[str, Any]:
        """Mock implementation of availability checking"""

        # Normalize appointment type to ensure we have a valid key
        normalized_type = self._normalize_appointment_type(appointment_type)

        # Parse date
        target_date = datetime.strptime(date, "%Y-%m-%d")
        day_name = target_date.strftime("%A").lower()

        # Check if clinic is open
        hours = self.business_hours.get(day_name)
        if not hours:
            return {
                "date": date,
                "appointment_type": self.appointment_types[normalized_type]["name"],
                "available_slots": [],
                "message": "Clinic is closed on this day"
            }

        # Generate time slots
        appt_duration = self.appointment_types[normalized_type]["duration"]
        start_time = datetime.strptime(hours["start"], "%H:%M").time()
        end_time = datetime.strptime(hours["end"], "%H:%M").time()

        slots = []
        current = datetime.combine(target_date.date(), start_time)
        end_datetime = datetime.combine(target_date.date(), end_time)

        while current + timedelta(minutes=appt_duration) <= end_datetime:
            slot_time = current.strftime("%I:%M %p")

            # Randomly mark some slots as unavailable (simulate bookings)
            is_available = random.random() > 0.3  # 70% availability

            # Check if slot conflicts with existing bookings
            booking_key = f"{date}_{current.strftime('%H:%M')}"
            if booking_key in self.mock_bookings:
                is_available = False

            slots.append({
                "start_time": slot_time,
                "end_time": (current + timedelta(minutes=appt_duration)).strftime("%I:%M %p"),
                "available": is_available,
                "raw_time": current.strftime("%H:%M")
            })

            current += timedelta(minutes=30)  # 30-minute intervals

        return {
            "date": date,
            "appointment_type": self.appointment_types[normalized_type]["name"],
            "available_slots": slots
        }

    async def _mock_create_booking(
        self,
        appointment_type: str,
        date: str,
        start_time: str,
        patient_name: str,
        patient_email: str,
        patient_phone: str,
        reason: str
    ) -> Dict[str, Any]:
        """Mock implementation of booking creation"""

        # Normalize appointment type to ensure we have a valid key
        normalized_type = self._normalize_appointment_type(appointment_type)

        # Generate booking ID and confirmation code
        booking_id = f"APPT-{datetime.now().strftime('%Y%m%d')}-{''.join(random.choices(string.digits, k=3))}"
        confirmation_code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))

        # Calculate end time
        duration = self.appointment_types[normalized_type]["duration"]
        start_datetime = datetime.strptime(f"{date} {start_time}", "%Y-%m-%d %H:%M")
        end_datetime = start_datetime + timedelta(minutes=duration)

        # Generate a mock Calendly scheduling link (for demo purposes)
        mock_calendly_username = self.user_url.replace("https://calendly.com/", "").replace("http://calendly.com/", "").split("/")[0] if self.user_url else "demo-clinic"
        event_slug = normalized_type  # Use appointment type as slug
        scheduling_link = f"https://calendly.com/{mock_calendly_username}/{event_slug}?name={quote(patient_name)}&email={quote(patient_email)}&a1={quote(patient_phone)}"

        # Store booking
        booking_key = f"{date}_{start_time}"
        booking = {
            "booking_id": booking_id,
            "confirmation_code": confirmation_code,
            "appointment_type": self.appointment_types[normalized_type]["name"],
            "date": date,
            "start_time": start_time,
            "end_time": end_datetime.strftime("%H:%M"),
            "duration": duration,
            "patient_name": patient_name,
            "patient_email": patient_email,
            "patient_phone": patient_phone,
            "reason": reason,
            "status": "confirmed",
            "scheduling_link": scheduling_link,
            "created_at": datetime.now().isoformat(),
            "clinic_info": {
                "name": "HealthCare Plus Clinic",
                "address": "123 Health Street, Medical District, NY 10001",
                "phone": "+1-555-123-4567",
                "email": "info@healthcareplus.com"
            }
        }

        self.mock_bookings[booking_key] = booking

        logger.info("Mock booking created: %s", booking_id)
        logger.info("Mock scheduling link: %s", scheduling_link)

        return booking

    async def _mock_cancel_booking(self, booking_id: str) -> Dict[str, Any]:
        """Mock implementation of booking cancellation"""

        # Find and remove booking
        for key, booking in list(self.mock_bookings.items()):
            if booking["booking_id"] == booking_id:
                del self.mock_bookings[key]
                logger.info("Mock booking cancelled: %s", booking_id)
                return {
                    "booking_id": booking_id,
                    "status": "cancelled",
                    "message": "Appointment cancelled successfully"
                }

        return {
            "error": "Booking not found",
            "booking_id": booking_id
        }
