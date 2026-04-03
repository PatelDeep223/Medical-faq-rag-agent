"""
Response generation module for the scheduling agent.
Extracts LLM response generation logic into a dedicated class,
providing natural conversational responses with graceful fallback.
"""

import logging
from typing import Any, Dict, List, Optional

from agent.prompts import RESPONSE_TEMPLATES, SYSTEM_PROMPTS
from agent.llm_service import LLMService

logger = logging.getLogger(__name__)


class ResponseGenerator:
    """
    Generates conversational responses using the LLM service.
    Falls back gracefully when the LLM is unavailable.
    """

    def __init__(self, use_llm: bool = True):
        self.use_llm = use_llm
        self.llm_service: Optional[LLMService] = None

        if use_llm:
            try:
                self.llm_service = LLMService()
            except Exception as e:
                logger.warning(
                    "LLM service not available: %s. Falling back to rule-based responses.",
                    e,
                )
                self.use_llm = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate(
        self,
        user_message: str,
        session: Dict[str, Any],
        context_data: Dict[str, Any] = None,
    ) -> Optional[str]:
        """
        Generate a conversational response using the LLM.

        Wraps the original ``_generate_llm_response`` logic: builds a system
        prompt, assembles conversation history, calls the LLM, and returns the
        response text.  Returns ``None`` when the LLM is unavailable or an
        error occurs so that callers can fall back to rule-based responses.

        Args:
            user_message: The current message from the user.
            session: Current session data (context, history, patient info, etc.).
            context_data: Optional extra context to pass to the LLM.  When not
                supplied a default payload is built from the session.

        Returns:
            The generated response string, or ``None`` on failure.
        """
        if not self.use_llm or not self.llm_service:
            return None

        try:
            system_prompt = self.get_system_prompt(session, user_message)
            conversation_history = session.get("conversation_history", [])

            if not context_data:
                context_data = {
                    "context": session.get("context", "greeting"),
                    "appointment_type": session.get("appointment_type"),
                    "available_slots": session.get("available_slots"),
                    "patient_info": session.get("patient_info", {}),
                }

            response = await self.llm_service.generate_response(
                system_prompt=system_prompt,
                conversation_history=conversation_history,
                user_message=user_message,
                context_data=context_data,
            )

            return response
        except Exception as e:
            logger.warning("LLM generation error: %s", e)
            return None

    def get_system_prompt(self, session: Dict[str, Any], message: str = "") -> str:
        """
        Return the appropriate system prompt for the current conversation.

        Defaults to the ``smooth_conversation`` prompt for natural, flowing
        interactions.  Falls back to ``main_agent`` if the smooth variant is
        not defined.

        Args:
            session: Current session data.
            message: Current user message (optional, reserved for future
                prompt-selection heuristics).

        Returns:
            The system prompt string.
        """
        return SYSTEM_PROMPTS.get("smooth_conversation", SYSTEM_PROMPTS["main_agent"])

    def format_slot_list(self, slots: List[dict]) -> str:
        """
        Format a list of available time-slots as a bullet list for display.

        Each slot dict is expected to contain at least a ``"display"`` key with
        a human-readable description.  If ``"display"`` is absent the method
        falls back to ``"start_time"`` or the string representation of the
        slot.

        Args:
            slots: A list of slot dictionaries.

        Returns:
            A newline-separated bullet list string.
        """
        if not slots:
            return "No available slots."

        lines: List[str] = []
        for idx, slot in enumerate(slots, start=1):
            label = (
                slot.get("display")
                or slot.get("start_time")
                or str(slot)
            )
            lines.append(f"  {idx}. {label}")

        return "\n".join(lines)

    def format_booking_confirmation(self, booking: Dict[str, Any]) -> str:
        """
        Format confirmed booking details for display to the user.

        Uses the ``confirm_booking`` response template when possible, falling
        back to a simple key-value summary.

        Args:
            booking: A dictionary containing booking details such as *date*,
                *time*, *appointment_type*, *duration*, *confirmation_code*,
                and *email*.

        Returns:
            A formatted confirmation string.
        """
        template = RESPONSE_TEMPLATES.get("confirm_booking")
        if template:
            try:
                return template.format(
                    date=booking.get("date", "N/A"),
                    time=booking.get("time", "N/A"),
                    appointment_type=booking.get("appointment_type", "N/A"),
                    duration=booking.get("duration", "N/A"),
                    confirmation_code=booking.get("confirmation_code", "N/A"),
                    email=booking.get("email", "your email"),
                )
            except KeyError:
                pass

        # Fallback: simple key-value formatting
        parts = [
            "Your appointment is confirmed:",
            f"  Date: {booking.get('date', 'N/A')}",
            f"  Time: {booking.get('time', 'N/A')}",
            f"  Type: {booking.get('appointment_type', 'N/A')}",
            f"  Duration: {booking.get('duration', 'N/A')} minutes",
            f"  Confirmation Code: {booking.get('confirmation_code', 'N/A')}",
        ]
        return "\n".join(parts)


# ------------------------------------------------------------------
# Standalone helpers
# ------------------------------------------------------------------


def get_context_continuation(session: Dict[str, Any]) -> str:
    """
    Return an appropriate continuation message based on the session context.

    Used after answering an FAQ during a booking flow to smoothly resume the
    previous conversation step.

    Args:
        session: Current session data.  The function inspects ``"context"``
            first, then ``"previous_context"``, defaulting to ``"greeting"``.

    Returns:
        A short continuation prompt string.
    """
    context = session.get("context") or session.get("previous_context", "greeting")

    continuations = {
        "collecting_reason": "What brings you in today?",
        "collecting_time_preference": "When would you like your appointment?",
        "selecting_slot": "Which time slot works best for you?",
        "collecting_patient_info": "Could you provide your contact information?",
    }

    return continuations.get(context, "How can I help you?")
