"""
Main scheduling agent with intelligent conversation flow
Handles context switching between scheduling and FAQ answering
Uses LLM for natural conversational responses
"""

import logging
import re
import traceback
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

from .prompts import SYSTEM_PROMPTS, RESPONSE_TEMPLATES
from .response_generator import ResponseGenerator, get_context_continuation
from .intent_detector import (
    is_rejection,
    is_cancellation_intent,
    is_rescheduling_intent,
    is_scheduling_intent,
    is_availability_intent,
    detect_appointment_type,
    check_faq_keywords,
    is_faq_question,
)
from .date_parser import (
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
from rag.faq_rag import FAQRetriever
from api.calendly_integration import CalendlyClient
from tools.booking_tool import BookingTool

logger = logging.getLogger(__name__)


class SchedulingAgent:
    """
    Intelligent conversational agent for appointment scheduling
    Manages conversation flow, context switching, and booking logic
    """

    def __init__(self, use_llm: bool = True):
        self.appointment_types = {
            "consultation": {"duration": 30, "name": "General Consultation"},
            "followup": {"duration": 15, "name": "Follow-up"},
            "physical": {"duration": 45, "name": "Physical Exam"},
            "specialist": {"duration": 60, "name": "Specialist Consultation"}
        }

        # Initialize response generator (wraps LLM service)
        self.response_gen = ResponseGenerator(use_llm=use_llm)

        self.context_handlers = {
            "greeting": self._handle_greeting,
            "collecting_reason": self._handle_collecting_reason,
            "collecting_time_preference": self._handle_time_preference,
            "selecting_slot": self._handle_slot_selection,
            "confirming_slot": self._handle_slot_confirmation,
            "collecting_patient_info": self._handle_patient_info,
            "confirming": self._handle_confirmation,
            "faq": self._handle_faq,
            "faq_during_booking": self._handle_faq_during_booking,
            "checking_availability": self._handle_checking_availability,
            "checking_specific_date": self._handle_checking_specific_date,
            "waitlist": self._handle_waitlist,
            "cancelling_booking": self._handle_cancellation_confirmation,
            "rescheduling_booking": self._handle_rescheduling_booking
        }

    async def process_message(
        self,
        message: str,
        session: Dict[str, Any],
        faq_retriever: FAQRetriever,
        calendly_client: CalendlyClient
    ) -> Dict[str, Any]:
        """
        Main message processing logic with LLM-powered conversational responses

        Args:
            message: User's message
            session: Current session data
            faq_retriever: FAQ retrieval system
            calendly_client: Calendly API client

        Returns:
            Response dictionary with message and updated context (NO suggestions)
        """
        lower_msg = message.lower().strip()

        # Get system prompt (always smooth conversation by default)
        system_prompt = self.response_gen.get_system_prompt(session, message)
        session["current_system_prompt"] = system_prompt

        # First, check if this is an FAQ question
        faq_response = await self._check_faq(message, faq_retriever)

        if faq_response:
            # Store previous context if we're in the middle of booking
            previous_context = session.get("context", "greeting")

            # If we're in the middle of booking, preserve all context
            if previous_context not in ["greeting", "faq", "confirmed", "error"]:
                session["previous_context"] = previous_context
                session["faq_answered"] = True

                # Use LLM to generate smooth transition
                llm_response = await self.response_gen.generate(
                    f"User asked: {message}. FAQ answer: {faq_response}. Now transition back to scheduling appointment. Context: {previous_context}",
                    session,
                    {"faq_answer": faq_response, "previous_context": previous_context}
                )

                if llm_response:
                    transition_msg = llm_response
                else:
                    # Fallback
                    continuation = get_context_continuation(session)
                    transition_msg = f"{faq_response}\n\nGreat question! Now, let's get back to scheduling your appointment. {continuation}"

                response = {
                    "message": transition_msg,
                    "context": previous_context,
                    "previous_context": previous_context
                }

                # Preserve slots if available
                if session.get("available_slots"):
                    response["available_slots"] = session["available_slots"]

                return response
            else:
                # Standalone FAQ - use LLM for natural response
                llm_response = await self.response_gen.generate(
                    f"User asked: {message}. FAQ answer: {faq_response}",
                    session,
                    {"faq_answer": faq_response}
                )

                if llm_response:
                    response_msg = llm_response
                else:
                    # Fallback
                    scheduling_intent = any(word in lower_msg for word in ['book', 'schedule', 'appointment', 'yes', 'sure', 'okay'])
                    if scheduling_intent:
                        response_msg = f"{faq_response}\n\nGreat! I'd be happy to help you schedule an appointment. What brings you in today?"
                        session["context"] = "collecting_reason"
                    else:
                        response_msg = f"{faq_response}\n\nIs there anything else I can help you with?"
                        session["context"] = "faq"

                return {
                    "message": response_msg,
                    "context": session.get("context", "faq")
                }

        # Check for cancellation intent if there's an existing booking
        appointment_details = session.get("appointment_details")
        booking_id = None
        if appointment_details:
            booking_id = appointment_details.get("booking_id")

        # Also check if there's a booking_id directly in session
        if not booking_id:
            booking_id = session.get("booking_id")

        # If there's a booking and user wants to cancel, handle cancellation
        if booking_id and is_cancellation_intent(lower_msg):
            return await self._handle_booking_cancellation(
                message=message,
                session=session,
                booking_id=booking_id,
                calendly_client=calendly_client
            )

        # If there's a booking and user wants to reschedule, handle rescheduling
        if booking_id and is_rescheduling_intent(lower_msg):
            return await self._handle_booking_rescheduling(
                message=message,
                session=session,
                booking_id=booking_id,
                calendly_client=calendly_client
            )

        # Process based on current context (handlers will use LLM)
        current_context = session.get("context", "greeting")
        handler = self.context_handlers.get(
            current_context,
            self._handle_greeting
        )

        return await handler(
            message=message,
            session=session,
            calendly_client=calendly_client,
            faq_retriever=faq_retriever
        )

    async def _check_faq(
        self,
        message: str,
        faq_retriever: FAQRetriever
    ) -> Optional[str]:
        """
        Check if message is an FAQ query using both keyword matching and semantic search

        Returns:
            FAQ answer if found, None otherwise
        """
        # Fast keyword check via intent_detector
        category = check_faq_keywords(message)
        if category:
            answer = await faq_retriever.get_answer(category)
            if answer and len(answer) > 20:
                return answer

        # If no keyword match but message looks like a question, try semantic search
        if is_faq_question(message):
            try:
                answer = await faq_retriever.get_contextual_answer(message)
                if answer and len(answer) > 30 and "don't have" not in answer.lower():
                    return answer
            except Exception as e:
                logger.error("Error in contextual FAQ search: %s", e)

        return None

    async def _handle_greeting(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Handle initial greeting with LLM-powered natural responses"""
        lower_msg = message.lower().strip()

        # Check for scheduling intent
        if is_scheduling_intent(lower_msg):
            session["context"] = "collecting_reason"
            # Use LLM for natural response
            llm_response = await self.response_gen.generate(
                f"User wants to schedule an appointment. Greet them warmly and ask what brings them in today.",
                session
            )
            return {
                "message": llm_response or RESPONSE_TEMPLATES["ask_reason"],
                "context": "collecting_reason"
            }

        # Check for availability check intent
        if is_availability_intent(lower_msg):
            return await self._handle_check_availability(session, calendly_client, faq_retriever)

        # Use LLM for natural greeting response
        llm_response = await self.response_gen.generate(
            f"User said: {message}. Greet them warmly and offer to help with scheduling or answering questions.",
            session
        )

        return {
            "message": llm_response or RESPONSE_TEMPLATES["greeting"],
            "context": "greeting"
        }

    async def _handle_collecting_reason(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Determine appointment type and use LLM for natural response"""
        # Determine appointment type via intent_detector
        appointment_type = detect_appointment_type(message)

        appt_info = self.appointment_types[appointment_type]
        session["appointment_type"] = appointment_type

        # Use LLM to generate natural response
        llm_response = await self.response_gen.generate(
            f"User said: {message}. Recommend a {appt_info['name']} ({appt_info['duration']} minutes) appointment. Then naturally ask when they'd like to come in, asking about morning or afternoon preference.",
            session,
            {"appointment_type": appointment_type, "appointment_name": appt_info['name'], "duration": appt_info['duration']}
        )

        if llm_response:
            response_msg = llm_response
        else:
            # Fallback
            response_msg = f"I recommend a {appt_info['name']} ({appt_info['duration']} minutes) where the doctor can assess your symptoms. When would you like to come in? Do you have a preference for morning or afternoon appointments?"

        return {
            "message": response_msg,
            "context": "collecting_time_preference",
            "appointment_type": appointment_type
        }

    async def _handle_time_preference(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Handle time preference and show available slots"""
        # Parse time preference via date_parser
        time_pref = parse_time_preference(message)
        is_morning = time_pref["is_morning"]
        is_afternoon = time_pref["is_afternoon"]
        is_asap = time_pref["is_asap"]

        # Get available slots
        appointment_type = session.get("appointment_type", "consultation")

        try:
            # Fetch from Calendly
            # Calendly API requires future dates, so start from tomorrow
            today = datetime.now()
            available_slots = []

            # Start from tomorrow (day_offset=1) since Calendly requires future dates
            for day_offset in range(1, 8):  # Check next 7 days (starting from tomorrow)
                check_date = today + timedelta(days=day_offset)
                date_str = check_date.strftime("%Y-%m-%d")

                slots = await calendly_client.get_availability(
                    date=date_str,
                    appointment_type=appointment_type
                )

                # Filter by time preference
                for slot in slots.get("available_slots", []):
                    if not slot["available"]:
                        continue

                    # Extract hour via date_parser
                    time_str = slot.get("start_time", "")
                    hour = extract_hour(time_str)

                    if is_morning and hour >= 12:
                        continue
                    if is_afternoon and hour < 12:
                        continue

                    slot["date"] = format_date_display(check_date)
                    slot["full_date"] = date_str
                    available_slots.append(slot)

                    if len(available_slots) >= 4:
                        break

                if len(available_slots) >= 4:
                    break

            if not available_slots:
                return {
                    "message": RESPONSE_TEMPLATES["no_slots_available"],
                    "context": "collecting_time_preference",
                }

            # Format slots for display
            slot_list = "\n".join([
                f"\u2022 {slot['date']} at {slot['start_time']}"
                for slot in available_slots[:5]
            ])

            # Generate explanation for slot recommendations
            time_pref_label = "afternoon" if is_afternoon else "morning" if is_morning else ""
            date_pref = "this week" if is_asap else ""

            # Build explanation using LLM for natural reasoning
            explanation_prompt = f"User requested {message}. I found {len(available_slots)} available slots"
            if time_pref_label:
                explanation_prompt += f" for {time_pref_label} appointments"
            if date_pref:
                explanation_prompt += f" {date_pref}"
            explanation_prompt += ". Explain why these slots are good options in a natural, friendly way (1-2 sentences)."

            explanation = await self.response_gen.generate(
                explanation_prompt,
                session,
                {"time_preference": time_pref_label, "slots_count": len(available_slots)}
            )

            if explanation:
                response = f"{explanation}\n\nHere are the available options:\n\n{slot_list}\n\nWhich works best for you?"
            else:
                # Fallback with built-in explanation
                if time_pref_label:
                    response = f"I found these {time_pref_label} options because you mentioned preferring {time_pref_label} appointments, and these are the earliest available this week:\n\n{slot_list}\n\nWhich works best for you?"
                else:
                    response = f"Great! I found these available times that match your preferences:\n\n{slot_list}\n\nWhich works best for you?"

            # Store slots in session
            session["available_slots"] = available_slots

            # Prepare structured slot data for frontend (clickable buttons)
            structured_slots = []
            for slot in available_slots[:5]:
                structured_slots.append({
                    "date": slot.get("date", ""),
                    "full_date": slot.get("full_date", ""),
                    "start_time": slot.get("start_time", ""),
                    "end_time": slot.get("end_time", ""),
                    "raw_time": slot.get("raw_time", slot.get("start_time", "")),
                    "display_text": f"{slot.get('date', '')} at {slot.get('start_time', '')}",
                    "available": True
                })

            return {
                "message": response,
                "context": "selecting_slot",
                "available_slots": structured_slots  # Structured data for UI
            }

        except Exception as e:
            logger.error("Error fetching availability: %s", e)
            # Improved error message with helpful options
            error_msg = await self.response_gen.generate(
                "I encountered an error accessing the schedule. Apologize warmly and offer helpful alternatives: call back option, try again, or check specific date.",
                session
            )
            return {
                "message": error_msg or "I'm having trouble accessing our schedule right now. Would you like me to:\n\n\u2022 Have someone from our office call you back\n\u2022 Try again in a moment\n\u2022 Check availability for a specific date\n\nWhat would work best for you?",
                "context": "error"
            }

    async def _handle_slot_selection(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Handle slot selection - supports both text input and structured slot selection"""
        lower_msg = message.lower()

        # Check if user is rejecting all slots
        if is_rejection(lower_msg) or any(phrase in lower_msg for phrase in ["none", "don't work", "doesn't work", "not work", "different", "other"]):
            return await self._handle_slot_rejection(session, calendly_client, faq_retriever)

        # Try to match with available slots via date_parser
        available_slots = session.get("available_slots", [])
        selected_slot = match_slot_to_message(message, available_slots)

        if not selected_slot:
            # Show available slots again with clearer format
            slot_list = "\n".join([
                f"\u2022 {slot.get('display_text', slot.get('date', '') + ' at ' + slot.get('start_time', ''))}"
                for slot in available_slots[:5]
            ])
            return {
                "message": f"I didn't catch which time you'd prefer. Here are the available options again:\n\n{slot_list}\n\nCould you specify one of these times, or let me know if none of these work for you?",
                "context": "selecting_slot",
                "available_slots": available_slots  # Preserve structured slots
            }

        # Check if we're rescheduling
        rescheduling_info = session.get("rescheduling")
        if rescheduling_info:
            # Handle rescheduling - cancel old booking and create new one
            return await self._complete_rescheduling(
                selected_slot=selected_slot,
                session=session,
                calendly_client=calendly_client
            )

        # Store selection
        session["selected_slot"] = selected_slot

        # Get display text for confirmation
        display_text = selected_slot.get("display_text",
            f"{selected_slot.get('date', '')} at {selected_slot.get('start_time', '')}")

        appt_name = self.appointment_types[session['appointment_type']]['name']
        appt_duration = self.appointment_types[session['appointment_type']]['duration']

        # Add confirmation step before collecting info
        confirmation_msg = f"Perfect! Just to confirm: {display_text} for a {appt_name} ({appt_duration} minutes). Is this correct?"

        # Use LLM for natural confirmation
        llm_confirmation = await self.response_gen.generate(
            f"User selected {display_text} for {appt_name}. Ask for confirmation in a warm, natural way before collecting their information.",
            session,
            {"selected_slot": display_text, "appointment_type": appt_name, "duration": appt_duration}
        )

        if llm_confirmation:
            confirmation_msg = llm_confirmation

        # Store that we're waiting for confirmation
        session["awaiting_confirmation"] = True
        session["confirmation_asked"] = False  # Reset confirmation asked flag

        return {
            "message": confirmation_msg,
            "context": "confirming_slot",
            "available_slots": None
        }

    async def _handle_patient_info(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Collect and validate patient information - handles multiple formats"""

        # Get existing patient info from session (preserve what was already collected)
        patient_info = session.get("patient_info", {})

        logger.info("Current patient_info in session: %s", patient_info)

        # Check if user is saying "done" or indicating completion
        lower_msg = message.lower().strip()
        completion_signals = ['done', 'that\'s all', 'that\'s it', 'finished', 'complete', 'all set', 'ready', 'ok', 'okay', 'yes', 'sure', 'go ahead', 'proceed']
        is_completion = any(signal in lower_msg for signal in completion_signals)

        if is_completion:
            logger.info("User sent completion signal: '%s'", message)

        # If user says "done" and we have all info, proceed to booking
        if is_completion:
            required_fields = ["name", "email", "phone"]
            missing_fields = [f for f in required_fields if f not in patient_info or not patient_info[f]]

            if not missing_fields:
                # All info collected, proceed to book
                selected_slot = session.get("selected_slot")
                if selected_slot:
                    appointment_type = session.get("appointment_type", "consultation")

                    try:
                        # Book appointment
                        api_start_time = selected_slot.get("raw_time")
                        if not api_start_time:
                            time_str = selected_slot["start_time"]
                            converted = parse_display_time_to_24h(time_str)
                            api_start_time = converted if converted else "10:00"

                        booking = await calendly_client.create_booking(
                            appointment_type=appointment_type,
                            date=selected_slot["full_date"],
                            start_time=api_start_time,
                            patient_name=patient_info["name"],
                            patient_email=patient_info["email"],
                            patient_phone=patient_info["phone"],
                            reason=session.get("reason", "General consultation")
                        )

                        # Return booking response
                        appt_info = self.appointment_types[appointment_type]
                        scheduling_link = booking.get('scheduling_link')
                        booking_status = booking.get('status', 'confirmed')
                        booking_id = booking.get('booking_id', '')

                        response = f"Perfect! I've got everything I need. "

                        if booking_status == 'pending':
                            response += f"I've prepared your appointment booking. "
                            if scheduling_link:
                                response += f"Please click the link below to complete your booking in Calendly. Your information is already pre-filled!\n\n"
                        else:
                            response += f"Your appointment is confirmed! "

                        response += f"\n\U0001f4cb Appointment Details:\n"
                        response += f"\u2022 Type: {appt_info['name']} ({appt_info['duration']} minutes)\n"
                        response += f"\u2022 Date: {selected_slot.get('date', '')}\n"
                        response += f"\u2022 Time: {selected_slot.get('start_time', '')}\n"
                        response += f"\u2022 Patient: {patient_info['name']}\n"
                        response += f"\u2022 Email: {patient_info['email']}\n"
                        if patient_info.get('phone'):
                            response += f"\u2022 Phone: {patient_info['phone']}\n"

                        if booking.get('confirmation_code'):
                            response += f"\u2022 Confirmation Code: {booking['confirmation_code']}\n"

                        if booking_status == 'pending' and scheduling_link:
                            response += f"\n\U0001f517 Complete your booking: {scheduling_link}\n\n"
                            response += f"Once you complete the booking, you'll receive a confirmation email at {patient_info['email']}."
                        else:
                            response += f"\nYou'll receive a confirmation email at {patient_info['email']} with all the details.\n\n"

                        return {
                            "message": response,
                            "context": "confirmed",
                            "appointment_details": {
                                "booking_id": booking_id,
                                "confirmation_code": booking.get('confirmation_code', ''),
                                "date": selected_slot.get('date', ''),
                                "time": selected_slot.get('start_time', ''),
                                "appointment_type": appt_info['name'],
                                "scheduling_link": scheduling_link,
                                "status": booking_status,
                                "patient_name": patient_info.get('name'),
                                "patient_email": patient_info.get('email'),
                                "patient_phone": patient_info.get('phone'),
                                "full_date": selected_slot.get('full_date', '')
                            }
                        }
                    except Exception as e:
                        error_msg = f"I encountered an error while booking your appointment: {str(e)}"
                        logger.error("Booking error: %s", e)
                        return {
                            "message": error_msg,
                            "context": "error"
                        }

        # Extract information via date_parser
        contact = extract_contact_info(message)

        # Only update if not already in session (preserve existing data)
        if contact["email"]:
            if not patient_info.get("email"):
                patient_info["email"] = contact["email"]
                logger.info("Extracted and saved email: %s", contact["email"])
            else:
                logger.info("Email already in session: %s, ignoring new: %s", patient_info.get('email'), contact["email"])

        if contact["phone"]:
            if not patient_info.get("phone"):
                patient_info["phone"] = contact["phone"]
                logger.info("Extracted and saved phone: %s", contact["phone"])
            else:
                logger.info("Phone already in session: %s, ignoring new: %s", patient_info.get('phone'), contact["phone"])

        if contact["name"]:
            if not patient_info.get("name"):
                patient_info["name"] = contact["name"]

        session["patient_info"] = patient_info

        # Check if we have all required info FIRST (before checking completion signals)
        required_fields = ["name", "email", "phone"]
        missing_fields = [f for f in required_fields if f not in patient_info or not patient_info[f]]

        # If all info is collected, proceed to booking automatically
        if not missing_fields:
            # All info collected! Proceed to booking
            selected_slot = session.get("selected_slot")
            if selected_slot:
                # Check if user explicitly said to proceed (confirm, done, etc.)
                completion_keywords = ['confirm', 'done', 'ok', 'okay', 'yes', 'sure', 'go ahead', 'proceed', 'finalize', 'complete', 'book', 'schedule', 'finalize', 'all set']
                user_wants_to_proceed = is_completion or any(keyword in lower_msg for keyword in completion_keywords)

                # Also check if user just provided the last piece of info (email, phone, or name)
                just_provided_info = contact["email"] or contact["phone"] or (contact["name"] and len(contact["name"].strip()) > 1)

                # Proceed if user said confirm/done OR if they just provided the last piece of info
                if user_wants_to_proceed or just_provided_info:
                    # Proceed to booking
                    appointment_type = session.get("appointment_type", "consultation")

                    try:
                        # Book appointment
                        api_start_time = selected_slot.get("raw_time")
                        if not api_start_time:
                            time_str = selected_slot["start_time"]
                            converted = parse_display_time_to_24h(time_str)
                            api_start_time = converted if converted else "10:00"

                        booking = await calendly_client.create_booking(
                            appointment_type=appointment_type,
                            date=selected_slot["full_date"],
                            start_time=api_start_time,
                            patient_name=patient_info["name"],
                            patient_email=patient_info["email"],
                            patient_phone=patient_info["phone"],
                            reason=session.get("reason", "General consultation")
                        )

                        appt_info = self.appointment_types[appointment_type]
                        scheduling_link = booking.get('scheduling_link')
                        booking_status = booking.get('status', 'confirmed')
                        booking_id = booking.get('booking_id', '')

                        response = f"Perfect! I've got everything I need. "

                        if booking_status == 'pending':
                            response += f"I've prepared your appointment booking. "
                            if scheduling_link:
                                response += f"Please click the link below to complete your booking in Calendly. Your information is already pre-filled!\n\n"
                        else:
                            response += f"Your appointment is confirmed! "

                        response += f"\n\U0001f4cb Appointment Details:\n"
                        response += f"\u2022 Type: {appt_info['name']} ({appt_info['duration']} minutes)\n"
                        response += f"\u2022 Date: {selected_slot.get('date', '')}\n"
                        response += f"\u2022 Time: {selected_slot.get('start_time', '')}\n"
                        response += f"\u2022 Patient: {patient_info['name']}\n"
                        response += f"\u2022 Email: {patient_info['email']}\n"
                        if patient_info.get('phone'):
                            response += f"\u2022 Phone: {patient_info['phone']}\n"

                        if booking.get('confirmation_code'):
                            response += f"\u2022 Confirmation Code: {booking['confirmation_code']}\n"

                        if booking_status == 'pending' and scheduling_link:
                            response += f"\n\U0001f517 Complete your booking: {scheduling_link}\n\n"
                            response += f"Once you complete the booking, you'll receive a confirmation email at {patient_info['email']}."
                        else:
                            response += f"\nYou'll receive a confirmation email at {patient_info['email']} with all the details.\n\n"

                        return {
                            "message": response,
                            "context": "confirmed",
                            "appointment_details": {
                                "booking_id": booking_id,
                                "confirmation_code": booking.get('confirmation_code', ''),
                                "date": selected_slot.get('date', ''),
                                "time": selected_slot.get('start_time', ''),
                                "appointment_type": appt_info['name'],
                                "scheduling_link": scheduling_link,
                                "status": booking_status,
                                "patient_name": patient_info.get('name'),
                                "patient_email": patient_info.get('email'),
                                "patient_phone": patient_info.get('phone'),
                                "full_date": selected_slot.get('full_date', '')
                            }
                        }
                    except Exception as e:
                        error_msg = f"I encountered an error while booking your appointment: {str(e)}"
                        logger.error("Booking error: %s", e)
                        traceback.print_exc()
                        return {
                            "message": error_msg,
                            "context": "error"
                        }

        # Check if we're in rescheduling mode
        rescheduling_info = session.get("rescheduling")
        if rescheduling_info and rescheduling_info.get("selected_slot"):
            # We have a selected slot and are collecting info for rescheduling
            # Check if we have all required info
            required_fields = ["name", "email", "phone"]
            missing_fields = [f for f in required_fields if f not in patient_info or not patient_info[f]]

            if missing_fields:
                # Still missing info
                if len(missing_fields) == 3:
                    missing_str = "your name, phone number, and email address"
                elif len(missing_fields) == 2:
                    missing_str = "your " + " and ".join(missing_fields)
                else:
                    missing_str = f"your {missing_fields[0]}"

                llm_msg = await self.response_gen.generate(
                    f"User provided some info for rescheduling but still missing {missing_str}. Ask for remaining information.",
                    session,
                    {"missing_fields": missing_fields}
                )

                return {
                    "message": llm_msg or f"I still need {missing_str} to complete the rescheduling.",
                    "context": "rescheduling_booking",
                    "appointment_details": session.get("appointment_details")
                }

            # All info collected - complete rescheduling
            selected_slot = rescheduling_info.get("selected_slot")
            return await self._complete_rescheduling(
                selected_slot=selected_slot,
                session=session,
                calendly_client=calendly_client
            )

        # Still missing some info
        if missing_fields:
            # Show what we already have
            collected_info = []
            if patient_info.get("name"):
                collected_info.append(f"\u2713 Name: {patient_info['name']}")
            if patient_info.get("email"):
                collected_info.append(f"\u2713 Email: {patient_info['email']}")
            if patient_info.get("phone"):
                collected_info.append(f"\u2713 Phone: {patient_info['phone']}")

            # Create friendly message
            if len(missing_fields) == 3:
                missing_str = "your name, phone number, and email address"
            elif len(missing_fields) == 2:
                missing_str = "your " + " and ".join(missing_fields)
            else:
                missing_str = f"your {missing_fields[0]}"

            # Build message acknowledging what we have
            context_for_llm = f"User has already provided: {', '.join([f.replace(chr(0x2713) + ' ', '') for f in collected_info]) if collected_info else 'nothing'}. Still missing: {missing_str}."

            # Use LLM for natural message that acknowledges what we have
            llm_msg = await self.response_gen.generate(
                f"{context_for_llm} Acknowledge what information we already have, then ask for the remaining information in a warm, helpful way.",
                session,
                {"missing_fields": missing_fields, "collected_info": collected_info, "patient_info": patient_info}
            )

            # Build fallback message
            if collected_info:
                fallback_msg = f"Great! I have:\n" + "\n".join(collected_info) + f"\n\nI still need {missing_str} to complete your booking. You can provide it now, or let me know if you'd like to proceed with what we have."
            else:
                fallback_msg = f"I need {missing_str} to complete your booking. You can provide them all at once, or one at a time - whatever's easiest for you."

            return {
                "message": llm_msg or fallback_msg,
                "context": "collecting_patient_info"
            }

        # All info collected, proceed to book
        selected_slot = session["selected_slot"]
        appointment_type = session["appointment_type"]

        try:
            # Book appointment - need to convert time format for API
            api_start_time = selected_slot.get("raw_time")
            if not api_start_time:
                time_str = selected_slot["start_time"]
                converted = parse_display_time_to_24h(time_str)
                api_start_time = converted if converted else "10:00"

            booking = await calendly_client.create_booking(
                appointment_type=appointment_type,
                date=selected_slot["full_date"],
                start_time=api_start_time,
                patient_name=patient_info["name"],
                patient_email=patient_info["email"],
                patient_phone=patient_info["phone"],
                reason=session.get("reason", "General consultation")
            )

            appt_info = self.appointment_types[appointment_type]

            # Check if this is a pending booking (with scheduling link) or confirmed
            scheduling_link = booking.get('scheduling_link')
            booking_status = booking.get('status', 'confirmed')
            booking_id = booking.get('booking_id', '')

            # For pending bookings, try to complete them immediately if possible
            if scheduling_link and booking_status == 'pending':
                response = f"Perfect! Your appointment is ready! \U0001f389\n\n"
                response += f"\u2705 Appointment Details:\n"
                response += f"\u2022 Date & Time: {selected_slot['date']} at {selected_slot['start_time']}\n"
                response += f"\u2022 Type: {appt_info['name']}\n"
                response += f"\u2022 Duration: {appt_info['duration']} minutes\n"
                response += f"\u2022 Confirmation Code: {booking['confirmation_code']}\n"
                response += f"\u2022 Patient: {patient_info['name']}\n"
                response += f"\u2022 Email: {patient_info['email']}\n\n"
                response += f"\U0001f4c5 Finalize Your Booking:\n"
                response += f"Your information is already pre-filled! Just click the link below to complete your booking in Calendly:\n\n"
                response += f"{scheduling_link}\n\n"
                response += f"Once you complete the booking, you'll receive a confirmation email at {patient_info['email']}.\n"
                response += f"Your appointment will be automatically confirmed in our system.\n\n"

                # Update booking status to "ready" in our system (pending in Calendly)
                booking_status = "ready"  # Custom status meaning "ready to finalize"
            else:
                response = f"Perfect! All set! \U0001f389\n\n"
                response += f"Your appointment is confirmed:\n"
                response += f"\u2022 Date & Time: {selected_slot['date']} at {selected_slot['start_time']}\n"
                response += f"\u2022 Type: {appt_info['name']}\n"
                response += f"\u2022 Duration: {appt_info['duration']} minutes\n"
                response += f"\u2022 Confirmation Code: {booking['confirmation_code']}\n\n"
                if scheduling_link:
                    response += f"\U0001f4c5 View/Manage Your Appointment:\n{scheduling_link}\n\n"
                response += f"You'll receive a confirmation email at {patient_info['email']} with all the details.\n\n"

            response += "Is there anything else you'd like to know about your visit?"

            # Build appointment_details with all relevant information
            appointment_details = {
                "booking_id": booking.get('booking_id'),
                "appointment_type": appt_info['name'],
                "date": selected_slot['date'],
                "time": selected_slot['start_time'],
                "duration_minutes": appt_info['duration'],
                "confirmation_code": booking['confirmation_code'],
                "status": booking_status,
                "patient_name": patient_info.get('name'),
                "patient_email": patient_info.get('email'),
                "patient_phone": patient_info.get('phone'),
                "full_date": selected_slot.get('full_date', '')
            }

            # Add scheduling link if available
            if scheduling_link:
                appointment_details["scheduling_link"] = scheduling_link

            return {
                "message": response,
                "context": "confirmed",
                "appointment_details": appointment_details,
                "suggestions": [
                    "What should I bring?",
                    "Where are you located?",
                    "What's your cancellation policy?"
                ]
            }

        except Exception as e:
            logger.error("Error booking appointment: %s", e)
            # Improved error message with helpful guidance
            error_msg = await self.response_gen.generate(
                "I encountered an issue while booking the appointment. Apologize warmly, explain the situation, and offer helpful alternatives: call office, try different time, or waitlist.",
                session
            )
            return {
                "message": error_msg or "I'm sorry, but I encountered an issue while booking your appointment. This sometimes happens if the time slot was just taken. Would you like me to:\n\n\u2022 Show you other available times\n\u2022 Have someone from our office call you at +1-555-123-4567 to complete the booking\n\u2022 Put you on a waitlist for this time slot\n\nWhat would work best for you?",
                "context": "error"
            }

    async def _handle_slot_confirmation(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Handle slot confirmation before collecting patient info"""
        lower_msg = message.lower().strip()

        # Check if user is providing patient info (email, phone, name) - skip confirmation
        contact = extract_contact_info(message)

        # If user provides email or phone, they're giving patient info - proceed to collection
        if contact["email"] or contact["phone"] or (len(message.split()) <= 3 and any(char.isdigit() for char in message)):
            session["awaiting_confirmation"] = False
            # Switch to patient info collection
            return await self._handle_patient_info(message, session, calendly_client, faq_retriever)

        # Check if user is providing a date/time - might be selecting different slot
        user_date_parts = extract_date_parts(message)
        user_time = extract_time(message)

        # If user provided both date and time, try to match with available slots
        if user_date_parts and user_time:
            available_slots = session.get("available_slots", [])
            matched_slot = match_slot_to_message(message, available_slots)

            if matched_slot:
                # User selected a different slot
                session["selected_slot"] = matched_slot
                session["awaiting_confirmation"] = False
                display_text = matched_slot.get("display_text", f"{matched_slot.get('date', '')} at {matched_slot.get('start_time', '')}")
                appt_name = self.appointment_types[session['appointment_type']]['name']
                return {
                    "message": f"Perfect! {display_text} for a {appt_name}. Before I confirm, I'll need a few details:\n\n\u2022 Your full name\n\u2022 Best phone number to reach you\n\u2022 Email address for confirmation\n\nYou can provide these all at once, or one at a time - whatever's easiest for you.",
                    "context": "collecting_patient_info",
                    "available_slots": None
                }
        # If only time provided (no date), try to match by time only (less reliable)
        elif user_time and not user_date_parts:
            time_pattern = re.search(r'\d{1,2}:?\d{0,2}\s*(am|pm)', lower_msg, re.IGNORECASE)
            if time_pattern:
                # User might want a different time - check if it matches available slots
                available_slots = session.get("available_slots", [])
                for slot in available_slots:
                    slot_raw_time = slot.get("raw_time", "")
                    slot_time = slot.get("start_time", "").lower()
                    if slot_raw_time == user_time or (slot_time and time_pattern.group(0).lower() in slot_time):
                        # User selected a different slot (by time only)
                        session["selected_slot"] = slot
                        session["awaiting_confirmation"] = False
                        display_text = slot.get("display_text", f"{slot.get('date', '')} at {slot.get('start_time', '')}")
                        appt_name = self.appointment_types[session['appointment_type']]['name']
                        return {
                            "message": f"Perfect! {display_text} for a {appt_name}. Before I confirm, I'll need a few details:\n\n\u2022 Your full name\n\u2022 Best phone number to reach you\n\u2022 Email address for confirmation\n\nYou can provide these all at once, or one at a time - whatever's easiest for you.",
                            "context": "collecting_patient_info",
                            "available_slots": None
                        }

        # Check if user confirms
        confirm_keywords = ['yes', 'correct', 'right', 'that works', 'sounds good', 'ok', 'okay', 'sure', 'yep', 'yeah']
        reject_keywords = ['no', 'wrong', 'incorrect', 'change', 'different', 'not', "don't"]

        if any(keyword in lower_msg for keyword in confirm_keywords):
            # User confirmed, proceed to collect patient info
            session["awaiting_confirmation"] = False
            selected_slot = session.get("selected_slot")
            display_text = selected_slot.get("display_text",
                f"{selected_slot.get('date', '')} at {selected_slot.get('start_time', '')}")
            appt_name = self.appointment_types[session['appointment_type']]['name']

            # Use LLM for natural transition
            llm_response = await self.response_gen.generate(
                f"User confirmed {display_text} for {appt_name}. Now ask for their contact information (name, phone, email) in a warm, natural way.",
                session
            )

            if llm_response:
                response_msg = llm_response
            else:
                response_msg = f"Excellent! {display_text} for a {appt_name}.\n\nBefore I confirm, I'll need a few details:\n"
                response_msg += "\u2022 Your full name\n"
                response_msg += "\u2022 Best phone number to reach you\n"
                response_msg += "\u2022 Email address for confirmation\n\n"
                response_msg += "You can provide these all at once, or one at a time - whatever's easiest for you."

            return {
                "message": response_msg,
                "context": "collecting_patient_info",
                "available_slots": None
            }
        elif any(keyword in lower_msg for keyword in reject_keywords):
            # User wants to change selection
            session["awaiting_confirmation"] = False
            session["selected_slot"] = None

            # Use LLM for natural response
            llm_response = await self.response_gen.generate(
                "User wants to change their slot selection. Acknowledge warmly and ask which time they'd prefer instead.",
                session
            )

            return {
                "message": llm_response or "No problem at all! Which time would you prefer instead?",
                "context": "selecting_slot",
                "available_slots": session.get("available_slots", [])
            }
        else:
            # Check if message looks like patient info even if regex didn't catch it
            has_email_pattern = '@' in message or '.com' in message.lower() or '.net' in message.lower() or '.org' in message.lower()
            has_phone_pattern = len([c for c in message if c.isdigit()]) >= 7
            is_short_numeric = len(message.strip()) <= 15 and any(char.isdigit() for char in message) and len([c for c in message if c.isdigit()]) >= 7

            if has_email_pattern or has_phone_pattern or is_short_numeric:
                # User is providing patient info - skip confirmation and collect info
                session["awaiting_confirmation"] = False
                return await self._handle_patient_info(message, session, calendly_client, faq_retriever)

            # If we've already asked for confirmation once, don't repeat - assume they're confirming
            if session.get("awaiting_confirmation", False) and session.get("confirmation_asked", False):
                session["awaiting_confirmation"] = False
                session["confirmation_asked"] = False
                # Assume confirmation and proceed to collect info
                return await self._handle_patient_info(message, session, calendly_client, faq_retriever)

            # Mark that we've asked for confirmation
            session["confirmation_asked"] = True

            # First time asking - ask for clarification
            return {
                "message": "I want to make sure I have this right. Is this time slot correct, or would you like to choose a different one?",
                "context": "confirming_slot"
            }

    async def _handle_confirmation(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Handle final confirmation after booking"""
        # This is handled in patient_info collection
        pass

    async def _handle_faq(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Handle FAQ questions"""
        lower_msg = message.lower()

        # Check for availability check intent
        if is_availability_intent(lower_msg):
            return await self._handle_check_availability(session, calendly_client, faq_retriever)

        # Check if user wants to schedule after FAQ
        if is_scheduling_intent(lower_msg) or any(word in lower_msg for word in ['yes', 'sure', 'okay', 'ok']):
            return {
                "message": RESPONSE_TEMPLATES["ask_reason"],
                "context": "collecting_reason",
                "suggestions": [
                    "I have a headache",
                    "Annual checkup",
                    "Follow-up visit"
                ]
            }

        return {
            "message": "How can I help you?",
            "context": "faq",
        }

    async def _handle_booking_rescheduling(
        self,
        message: str,
        session: Dict[str, Any],
        booking_id: str,
        calendly_client: CalendlyClient
    ) -> Dict[str, Any]:
        """
        Handle rescheduling of an existing booking
        """
        # Get booking details for context
        appointment_details = session.get("appointment_details", {})
        booking_date = appointment_details.get("date", "your appointment")
        booking_time = appointment_details.get("time") or appointment_details.get("start_time", "")
        appointment_type = appointment_details.get("appointment_type", "consultation")

        # Use LLM to generate natural response
        llm_response = await self.response_gen.generate(
            f"User wants to reschedule their booking. Current booking: {booking_date} at {booking_time}. "
            "Acknowledge warmly and ask when they'd like to reschedule to (ask about date and time preference).",
            session,
            {
                "booking_date": booking_date,
                "booking_time": booking_time,
                "booking_id": booking_id,
                "appointment_type": appointment_type
            }
        )

        if llm_response:
            response_msg = llm_response
        else:
            # Fallback
            response_msg = f"I'd be happy to help you reschedule your appointment on {booking_date}"
            if booking_time:
                response_msg += f" at {booking_time}"
            response_msg += ". When would you like to reschedule to? Do you have a preferred date or time?"

        # Store rescheduling context
        session["rescheduling"] = {
            "booking_id": booking_id,
            "original_date": booking_date,
            "original_time": booking_time,
            "appointment_type": appointment_type
        }

        return {
            "message": response_msg,
            "context": "rescheduling_booking",
            "appointment_details": appointment_details
        }

    async def _handle_rescheduling_booking(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """
        Handle the rescheduling flow - collect new date/time and complete rescheduling
        """
        rescheduling_info = session.get("rescheduling", {})
        booking_id = rescheduling_info.get("booking_id")
        appointment_type = rescheduling_info.get("appointment_type", "consultation")

        if not booking_id:
            return {
                "message": "I'm sorry, I couldn't find the booking to reschedule. How can I help you today?",
                "context": "greeting"
            }

        # Use availability tool to get slots based on user's message
        from tools.availability_tool import AvailabilityTool
        availability_tool = AvailabilityTool(calendly_client)

        # Parse user message for date/time preferences via date_parser
        lower_msg = message.lower().strip()
        date_str = extract_date_iso(message)

        # Check for time preferences via date_parser
        time_pref = parse_time_preference(message)
        time_preference = None
        if time_pref["is_morning"]:
            time_preference = "morning"
        elif time_pref["is_afternoon"]:
            time_preference = "afternoon"
        elif any(word in lower_msg for word in ["evening", "night"]):
            time_preference = "evening"

        # If no specific date, default to checking next few days
        today = datetime.now()
        if not date_str:
            date_str = (today + timedelta(days=1)).strftime("%Y-%m-%d")

        try:
            # Get available slots
            availability = await availability_tool.get_available_slots(
                date=date_str,
                appointment_type=appointment_type,
                time_preference=time_preference
            )

            available_slots = availability.get("available_slots", [])

            if not available_slots:
                # Try a few more days
                for day_offset in range(2, 8):
                    check_date = (today + timedelta(days=day_offset)).strftime("%Y-%m-%d")
                    availability = await availability_tool.get_available_slots(
                        date=check_date,
                        appointment_type=appointment_type,
                        time_preference=time_preference
                    )
                    available_slots = availability.get("available_slots", [])
                    if available_slots:
                        date_str = check_date
                        break

            if not available_slots:
                # No slots available
                llm_response = await self.response_gen.generate(
                    f"User wants to reschedule but no slots available. Apologize and offer alternatives like checking specific dates or waitlist.",
                    session
                )

                return {
                    "message": llm_response or "I'm sorry, I don't have any available slots for that time. Would you like me to check a specific date, or would you prefer to be added to our waitlist?",
                    "context": "rescheduling_booking",
                    "appointment_details": session.get("appointment_details")
                }

            # Format slots for display
            slot_list = "\n".join([
                f"\u2022 {slot.get('date', date_str)} at {slot.get('start_time', 'N/A')}"
                for slot in available_slots[:5]
            ])

            # Store slots in session
            session["available_slots"] = available_slots
            session["rescheduling"]["available_slots"] = available_slots

            llm_response = await self.response_gen.generate(
                f"User wants to reschedule. Show these available slots: {slot_list}. Ask which time they prefer.",
                session
            )

            return {
                "message": llm_response or f"Great! I found these available times:\n\n{slot_list}\n\nWhich time would work best for you?",
                "context": "rescheduling_booking",
                "available_slots": available_slots,
                "appointment_details": session.get("appointment_details")
            }

        except Exception as e:
            logger.error("Error getting availability for rescheduling: %s", e)

            llm_response = await self.response_gen.generate(
                f"Error getting availability: {str(e)}. Apologize and ask user to specify a date.",
                session
            )

            return {
                "message": llm_response or "I'm sorry, I had trouble checking availability. Could you please tell me a specific date you'd like to reschedule to?",
                "context": "rescheduling_booking",
                "appointment_details": session.get("appointment_details")
            }

    async def _handle_booking_cancellation(
        self,
        message: str,
        session: Dict[str, Any],
        booking_id: str,
        calendly_client: CalendlyClient
    ) -> Dict[str, Any]:
        """
        Handle cancellation of an existing booking
        """
        # Use BookingTool to cancel
        booking_tool = BookingTool(calendly_client)

        # Check if user is confirming cancellation
        lower_msg = message.lower().strip()
        confirmation_keywords = ['yes', 'confirm', 'sure', 'ok', 'okay', 'proceed', 'do it']
        is_confirmation = any(keyword in lower_msg for keyword in confirmation_keywords)

        # If not confirmed yet, ask for confirmation
        if not is_confirmation and not is_cancellation_intent(lower_msg):
            # This shouldn't happen, but handle it
            pass

        # Get booking details for context
        appointment_details = session.get("appointment_details", {})
        booking_date = appointment_details.get("date", "your appointment")
        booking_time = appointment_details.get("start_time") or appointment_details.get("time", "")

        # If user hasn't explicitly confirmed, ask for confirmation
        if not is_confirmation:
            # Use LLM to generate natural confirmation request
            llm_response = await self.response_gen.generate(
                f"User wants to cancel their booking. Booking details: {booking_date} at {booking_time}. "
                "Ask them to confirm the cancellation in a warm, understanding way.",
                session,
                {"booking_date": booking_date, "booking_time": booking_time, "booking_id": booking_id}
            )

            if llm_response:
                response_msg = llm_response
            else:
                # Fallback
                response_msg = f"I understand you'd like to cancel your appointment on {booking_date}"
                if booking_time:
                    response_msg += f" at {booking_time}"
                response_msg += ". Are you sure you'd like to cancel this appointment?"

            # Store cancellation intent in session
            session["pending_cancellation"] = {
                "booking_id": booking_id,
                "confirmed": False
            }

            return {
                "message": response_msg,
                "context": "cancelling_booking",
                "appointment_details": appointment_details
            }

        # User confirmed - proceed with cancellation
        try:
            cancel_result = await booking_tool.cancel_booking(booking_id)

            if cancel_result.get("success"):
                # Clear booking from session
                session.pop("appointment_details", None)
                session.pop("booking_id", None)
                session.pop("selected_slot", None)
                session.pop("pending_cancellation", None)

                # Use LLM to generate natural cancellation confirmation
                llm_response = await self.response_gen.generate(
                    f"User confirmed cancellation. Booking on {booking_date} at {booking_time} has been cancelled. "
                    "Confirm the cancellation warmly and offer to help with anything else.",
                    session
                )

                if llm_response:
                    response_msg = llm_response
                else:
                    # Fallback
                    response_msg = f"\u2705 Your appointment on {booking_date}"
                    if booking_time:
                        response_msg += f" at {booking_time}"
                    response_msg += " has been cancelled successfully. Is there anything else I can help you with?"

                return {
                    "message": response_msg,
                    "context": "greeting",
                    "appointment_details": None
                }
            else:
                # Cancellation failed
                error_msg = cancel_result.get("error", "Unknown error")

                llm_response = await self.response_gen.generate(
                    f"Cancellation failed with error: {error_msg}. Apologize and offer alternatives.",
                    session
                )

                if llm_response:
                    response_msg = llm_response
                else:
                    # Fallback
                    response_msg = f"I'm sorry, I wasn't able to cancel your appointment. Error: {error_msg}. "
                    response_msg += "Please contact our office directly at +1-555-123-4567 for assistance."

                return {
                    "message": response_msg,
                    "context": session.get("context", "greeting"),
                    "appointment_details": appointment_details
                }

        except Exception as e:
            logger.error("Error cancelling booking: %s", e)

            llm_response = await self.response_gen.generate(
                f"An error occurred while cancelling: {str(e)}. Apologize and offer to help.",
                session
            )

            if llm_response:
                response_msg = llm_response
            else:
                response_msg = f"I'm sorry, there was an error cancelling your appointment. Please contact our office at +1-555-123-4567 for assistance."

            return {
                "message": response_msg,
                "context": session.get("context", "greeting"),
                "appointment_details": appointment_details
            }

    async def _complete_rescheduling(
        self,
        selected_slot: Dict[str, Any],
        session: Dict[str, Any],
        calendly_client: CalendlyClient
    ) -> Dict[str, Any]:
        """
        Complete the rescheduling process: cancel old booking and create new one
        """
        rescheduling_info = session.get("rescheduling", {})
        old_booking_id = rescheduling_info.get("booking_id")
        appointment_type = rescheduling_info.get("appointment_type", "consultation")

        if not old_booking_id:
            return {
                "message": "I'm sorry, I couldn't find the booking to reschedule. How can I help you today?",
                "context": "greeting"
            }

        # Get patient info from original booking
        appointment_details = session.get("appointment_details", {})
        patient_info = {
            "name": appointment_details.get("patient_name", ""),
            "email": appointment_details.get("patient_email", ""),
            "phone": appointment_details.get("patient_phone", "")
        }

        # If patient info is missing, we need to collect it
        if not all([patient_info.get("name"), patient_info.get("email"), patient_info.get("phone")]):
            # Store rescheduling context and collect info
            session["selected_slot"] = selected_slot
            session["rescheduling"]["selected_slot"] = selected_slot

            llm_response = await self.response_gen.generate(
                f"User selected new time for rescheduling: {selected_slot.get('display_text', '')}. "
                "Ask for their contact information (name, email, phone) to complete the rescheduling.",
                session
            )

            return {
                "message": llm_response or "Perfect! To complete the rescheduling, I'll need your contact information:\n\n\u2022 Your full name\n\u2022 Your phone number\n\u2022 Your email address\n\nYou can provide them all at once or one at a time.",
                "context": "rescheduling_booking",
                "appointment_details": appointment_details
            }

        # We have all info - proceed with rescheduling
        booking_tool = BookingTool(calendly_client)

        # Get slot details and normalise date/time via date_parser
        new_date = selected_slot.get("full_date") or selected_slot.get("date", "")
        new_time = selected_slot.get("raw_time") or selected_slot.get("start_time", "")

        # Convert date format if needed
        if not re.match(r'\d{4}-\d{2}-\d{2}', new_date):
            converted_date = parse_display_date_to_iso(new_date)
            if converted_date:
                new_date = converted_date

        # Convert time to HH:MM format if needed
        converted_time = parse_display_time_to_24h(new_time)
        if converted_time:
            new_time = converted_time

        try:
            # Cancel old booking
            cancel_result = await booking_tool.cancel_booking(old_booking_id)

            if not cancel_result.get("success"):
                llm_response = await self.response_gen.generate(
                    f"Failed to cancel old booking: {cancel_result.get('error', 'Unknown error')}. Apologize and offer alternatives.",
                    session
                )

                return {
                    "message": llm_response or f"I'm sorry, I wasn't able to cancel your original appointment. Error: {cancel_result.get('error', 'Unknown error')}. Please contact our office at +1-555-123-4567 for assistance.",
                    "context": "greeting",
                    "appointment_details": appointment_details
                }

            # Create new booking
            booking_result = await booking_tool.create_booking(
                appointment_type=appointment_type,
                date=new_date,
                start_time=new_time,
                patient_name=patient_info["name"],
                patient_email=patient_info["email"],
                patient_phone=patient_info["phone"],
                reason=appointment_details.get("reason", "Rescheduled appointment")
            )

            if booking_result.get("success"):
                new_booking = booking_result.get("booking", {})

                # Update appointment details
                new_appointment_details = {
                    "booking_id": new_booking.get("booking_id"),
                    "appointment_type": appointment_type,
                    "date": new_date,
                    "time": new_time,
                    "start_time": new_time,
                    "duration_minutes": self.appointment_types.get(appointment_type, {}).get("duration", 30),
                    "confirmation_code": new_booking.get("confirmation_code"),
                    "status": new_booking.get("status", "confirmed"),
                    "patient_name": patient_info["name"],
                    "patient_email": patient_info["email"],
                    "patient_phone": patient_info["phone"]
                }

                # Clear rescheduling context
                session.pop("rescheduling", None)
                session["appointment_details"] = new_appointment_details
                session["selected_slot"] = None

                # Generate success message
                display_text = selected_slot.get("display_text", f"{new_date} at {new_time}")

                llm_response = await self.response_gen.generate(
                    f"Successfully rescheduled appointment from {rescheduling_info.get('original_date')} at {rescheduling_info.get('original_time')} to {display_text}. "
                    "Confirm the rescheduling warmly and provide confirmation details.",
                    session
                )

                if llm_response:
                    response_msg = llm_response
                else:
                    response_msg = f"\u2705 Great! I've successfully rescheduled your appointment to {display_text}.\n\n"
                    response_msg += f"\U0001f4cb Confirmation Code: {new_booking.get('confirmation_code', 'N/A')}\n"
                    response_msg += f"You'll receive a confirmation email at {patient_info['email']}.\n\n"
                    response_msg += "Is there anything else I can help you with?"

                return {
                    "message": response_msg,
                    "context": "confirmed",
                    "appointment_details": new_appointment_details
                }
            else:
                # Booking creation failed - old booking is already cancelled
                llm_response = await self.response_gen.generate(
                    f"Old booking cancelled but new booking failed: {booking_result.get('error', 'Unknown error')}. "
                    "Apologize and offer to help book a new appointment.",
                    session
                )

                # Clear rescheduling context
                session.pop("rescheduling", None)
                session.pop("appointment_details", None)

                return {
                    "message": llm_response or f"I'm sorry, I cancelled your original appointment but wasn't able to create the new one. Error: {booking_result.get('error', 'Unknown error')}. Would you like me to help you book a new appointment?",
                    "context": "greeting"
                }

        except Exception as e:
            logger.error("Error completing rescheduling: %s", e)

            llm_response = await self.response_gen.generate(
                f"Error during rescheduling: {str(e)}. Apologize and offer help.",
                session
            )

            return {
                "message": llm_response or f"I'm sorry, there was an error while rescheduling your appointment. Please contact our office at +1-555-123-4567 for assistance.",
                "context": "greeting",
                "appointment_details": appointment_details
            }

    async def _handle_cancellation_confirmation(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """
        Handle confirmation of booking cancellation
        """
        pending_cancellation = session.get("pending_cancellation", {})
        booking_id = pending_cancellation.get("booking_id")

        if not booking_id:
            return {
                "message": "I'm sorry, I couldn't find the booking to cancel. How can I help you today?",
                "context": "greeting"
            }

        lower_msg = message.lower().strip()

        # Check if user confirmed
        confirmation_keywords = ['yes', 'confirm', 'sure', 'ok', 'okay', 'proceed', 'do it', 'cancel', 'cancel it']
        is_confirmed = any(keyword in lower_msg for keyword in confirmation_keywords)

        # Check if user declined
        decline_keywords = ['no', 'not', "don't", "dont", 'keep', 'never mind', 'forget it']
        is_declined = any(keyword in lower_msg for keyword in decline_keywords)

        if is_declined:
            # User changed their mind
            session.pop("pending_cancellation", None)

            llm_response = await self.response_gen.generate(
                "User decided not to cancel. Acknowledge warmly and ask if there's anything else you can help with.",
                session
            )

            return {
                "message": llm_response or "No problem at all! Your appointment is still confirmed. Is there anything else I can help you with?",
                "context": "greeting",
                "appointment_details": session.get("appointment_details")
            }

        if is_confirmed:
            # Proceed with cancellation
            return await self._handle_booking_cancellation(
                message=message,
                session=session,
                booking_id=booking_id,
                calendly_client=calendly_client
            )

        # Unclear response - ask for clarification
        llm_response = await self.response_gen.generate(
            "User's response is unclear. Ask them to confirm if they want to cancel the appointment (yes/no).",
            session
        )

        return {
            "message": llm_response or "I want to make sure I understand correctly. Would you like to cancel your appointment? Please say 'yes' to confirm or 'no' to keep it.",
            "context": "cancelling_booking",
            "appointment_details": session.get("appointment_details")
        }

    async def _handle_rejection(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Handle rejection/negative responses based on context"""
        context = session.get("context", "greeting")
        lower_msg = message.lower()

        # Handle rejection in slot selection
        if context == "selecting_slot":
            return await self._handle_slot_rejection(session, calendly_client, faq_retriever)

        # Handle rejection in appointment type selection
        if context == "collecting_reason":
            return {
                "message": "No problem! Could you tell me more about what you need? I can help you find the right type of appointment.",
                "context": "collecting_reason",
            }

        # Handle rejection in time preference
        if context == "collecting_time_preference":
            return {
                "message": "That's okay! When would be a good time for you? I can check availability for any day or time.",
                "context": "collecting_time_preference",
            }

        # Handle rejection in patient info collection
        if context == "collecting_patient_info":
            return {
                "message": "I understand. Could you provide your contact information so I can confirm your appointment? I need your name, phone number, and email.",
                "context": "collecting_patient_info"
            }

        # General rejection - offer to help differently
        return {
            "message": "I understand. How can I help you today? I can help you schedule an appointment or answer questions about our clinic.",
            "context": "greeting",
        }

    async def _handle_slot_rejection(
        self,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Handle when user rejects all offered time slots"""
        appointment_type = session.get("appointment_type", "consultation")
        available_slots = session.get("available_slots", [])

        # Try to get more slots from different dates
        today = datetime.now()
        new_slots = []

        # Check more days ahead
        for day_offset in range(8, 15):  # Check days 8-14
            check_date = today + timedelta(days=day_offset)
            date_str = check_date.strftime("%Y-%m-%d")

            try:
                slots = await calendly_client.get_availability(
                    date=date_str,
                    appointment_type=appointment_type
                )

                for slot in slots.get("available_slots", []):
                    if slot["available"]:
                        slot["date"] = format_date_display(check_date)
                        slot["full_date"] = date_str
                        new_slots.append(slot)

                        if len(new_slots) >= 4:
                            break

                if len(new_slots) >= 4:
                    break
            except Exception:
                continue

        if new_slots:
            slot_list = "\n".join([
                f"\u2022 {slot['date']} at {slot['start_time']}"
                for slot in new_slots[:4]
            ])

            session["available_slots"] = new_slots

            # Prepare structured slot data
            structured_slots = []
            for slot in new_slots[:4]:
                structured_slots.append({
                    "date": slot.get("date", ""),
                    "full_date": slot.get("full_date", ""),
                    "start_time": slot.get("start_time", ""),
                    "end_time": slot.get("end_time", ""),
                    "raw_time": slot.get("raw_time", slot.get("start_time", "")),
                    "display_text": f"{slot.get('date', '')} at {slot.get('start_time', '')}",
                    "available": True
                })

            return {
                "message": f"No problem! Let me show you some additional options:\n\n{slot_list}\n\nWould any of these work better for you?",
                "context": "selecting_slot",
                "available_slots": structured_slots
            }
        else:
            return {
                "message": "I understand those times don't work for you. Unfortunately, I don't have other available slots in the near future. Would you like me to:\n\n\u2022 Check availability for a specific date\n\u2022 Put you on a waitlist for cancellations\n\u2022 Have someone from our office call you to find a time that works?",
                "context": "selecting_slot",
            }

    def _get_context_suggestions(self, context: str, session: Dict[str, Any]) -> List[str]:
        """Get appropriate suggestions based on context - DISABLED for natural conversation"""
        # No suggestions - let the conversation flow naturally
        return []

    async def _handle_faq_during_booking(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Handle FAQ during booking process"""
        return {
            "message": "How can I help you with your appointment?",
            "context": session.get("context", "greeting")
        }

    async def _handle_checking_availability(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Handle responses when checking availability"""
        lower_msg = message.lower().strip()

        # Handle "Check specific date" or "Check specific date" button click
        if "check specific date" in lower_msg or "specific date" in lower_msg or lower_msg == "check specific date":
            return {
                "message": "Sure! What date would you like me to check? You can tell me:\n\n\u2022 A specific date (e.g., 'December 20' or '12/20')\n\u2022 A day of the week (e.g., 'Monday' or 'next Friday')\n\u2022 'Tomorrow' or 'next week'",
                "context": "checking_specific_date",
            }

        # Handle "Waitlist" button click
        if lower_msg == "waitlist" or "waitlist" in lower_msg:
            return {
                "message": "I've added you to our waitlist for cancellations. If an appointment becomes available, we'll contact you right away.\n\nTo complete your waitlist request, I'll need:\n\u2022 Your name\n\u2022 Your phone number\n\u2022 Your email address\n\u2022 Preferred appointment type\n\nWould you like to provide this information now?",
                "context": "waitlist",
            }

        # Handle "Call me" button click
        if "call me" in lower_msg or lower_msg == "call me":
            return {
                "message": "I'll have someone from our office call you. To help them assist you better, could you provide:\n\n\u2022 Your name\n\u2022 Your phone number\n\u2022 Best time to call you\n\nOr would you prefer to call us directly at +1-555-123-4567?",
                "context": "contact_request",
            }

        # If user provides a date, parse and check availability for that date
        if extract_date_iso(message):
            return await self._handle_checking_specific_date(message, session, calendly_client)

        # If user wants to book from shown slots, transition to slot selection
        if any(word in lower_msg for word in ['book', 'schedule', 'yes', 'that works', 'okay', 'ok']):
            # If we have slots, move to selection
            if session.get("available_slots"):
                return {
                    "message": "Great! Which time would you like to book?",
                    "context": "selecting_slot"
                }

        # Default: show availability again
        return await self._handle_check_availability(session, calendly_client, faq_retriever)

    async def _handle_check_availability(
        self,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Handle availability check request - fetch slots from Calendly"""
        try:
            # Use default appointment type or get from session
            appointment_type = session.get("appointment_type", "consultation")

            # Get available slots for the next 7 days
            today = datetime.now()
            available_slots = []

            # Start from tomorrow (day_offset=1) since Calendly requires future dates
            for day_offset in range(1, 8):  # Check next 7 days
                check_date = today + timedelta(days=day_offset)
                date_str = check_date.strftime("%Y-%m-%d")

                try:
                    slots = await calendly_client.get_availability(
                        date=date_str,
                        appointment_type=appointment_type
                    )

                    # Filter available slots
                    for slot in slots.get("available_slots", []):
                        if slot["available"]:
                            slot["date"] = format_date_display(check_date)
                            slot["full_date"] = date_str
                            available_slots.append(slot)

                            if len(available_slots) >= 5:
                                break

                    if len(available_slots) >= 5:
                        break
                except Exception as e:
                    logger.warning("Error fetching availability for %s: %s", date_str, e)
                    continue

            # Store slots in session
            session["available_slots"] = available_slots

            if not available_slots:
                return {
                    "message": "I'm sorry, but I don't see any available appointments in the next week. Would you like me to:\n\n\u2022 Check availability for a specific date\n\u2022 Put you on a waitlist for cancellations\n\u2022 Have someone from our office call you?",
                    "context": "checking_availability",
                }

            # Format slots for display
            slot_list = "\n".join([
                f"\u2022 {slot['date']} at {slot['start_time']}"
                for slot in available_slots[:5]
            ])

            appt_info = self.appointment_types.get(appointment_type, self.appointment_types["consultation"])

            response = f"Here are the available appointment times I found:\n\n{slot_list}\n\n"
            response += f"These are for {appt_info['name']} appointments ({appt_info['duration']} minutes). "
            response += "Which works best for you, or would you like to check a different date?"

            # Prepare structured slot data for frontend (clickable buttons)
            structured_slots = []
            for slot in available_slots[:5]:
                structured_slots.append({
                    "date": slot.get("date", ""),
                    "full_date": slot.get("full_date", ""),
                    "start_time": slot.get("start_time", ""),
                    "end_time": slot.get("end_time", ""),
                    "raw_time": slot.get("raw_time", slot.get("start_time", "")),
                    "display_text": f"{slot.get('date', '')} at {slot.get('start_time', '')}",
                    "available": True
                })

            return {
                "message": response,
                "context": "selecting_slot",
                "available_slots": structured_slots  # Structured data for UI
            }

        except Exception as e:
            logger.error("Error checking availability: %s", e)
            # Improved error message
            error_msg = await self.response_gen.generate(
                "I'm having trouble accessing the schedule. Apologize warmly and offer helpful alternatives.",
                session
            )
            return {
                "message": error_msg or "I'm having trouble accessing our schedule right now. This might be a temporary issue. Would you like me to:\n\n\u2022 Have someone from our office call you back\n\u2022 Try again in a moment\n\u2022 Check availability for a specific date\n\nWhat would work best for you?",
                "context": "error"
            }

    async def _handle_checking_specific_date(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Handle checking availability for a specific date"""
        today = datetime.now()

        try:
            # Parse date via date_parser
            date_iso = extract_date_iso(message)

            if not date_iso:
                return {
                    "message": "I didn't quite catch that date. Could you tell me a specific date? For example:\n\n\u2022 'December 20'\n\u2022 '12/20'\n\u2022 'Tomorrow'\n\u2022 'Next Monday'",
                    "context": "checking_specific_date",
                }

            target_date = datetime.strptime(date_iso, "%Y-%m-%d")

            # Ensure date is in the future
            if target_date.date() < today.date():
                return {
                    "message": "That date is in the past. Please choose a future date for your appointment.",
                    "context": "checking_specific_date",
                }

            # Get availability for the specific date
            appointment_type = session.get("appointment_type", "consultation")
            date_str = date_iso

            slots = await calendly_client.get_availability(
                date=date_str,
                appointment_type=appointment_type
            )

            available_slots = [slot for slot in slots.get("available_slots", []) if slot.get("available")]

            if not available_slots:
                formatted_date = target_date.strftime("%A, %B %d, %Y")
                return {
                    "message": f"I'm sorry, but there are no available appointments on {formatted_date}. Would you like me to:\n\n\u2022 Check a different date\n\u2022 Put you on a waitlist for cancellations\n\u2022 Have someone from our office call you?",
                    "context": "checking_availability",
                }

            # Format slots for display
            formatted_date = format_date_display(target_date)
            slot_list = "\n".join([
                f"\u2022 {slot.get('start_time', 'N/A')}"
                for slot in available_slots[:5]
            ])

            # Store slots in session with date info
            for slot in available_slots:
                slot["date"] = formatted_date
                slot["full_date"] = date_str

            session["available_slots"] = available_slots

            appt_info = self.appointment_types.get(appointment_type, self.appointment_types["consultation"])

            response = f"Here are the available times on {formatted_date}:\n\n{slot_list}\n\n"
            response += f"These are for {appt_info['name']} appointments ({appt_info['duration']} minutes). "
            response += "Which works best for you?"

            # Prepare structured slot data for frontend (clickable buttons)
            structured_slots = []
            for slot in available_slots[:5]:
                structured_slots.append({
                    "date": formatted_date,
                    "full_date": date_str,
                    "start_time": slot.get("start_time", ""),
                    "end_time": slot.get("end_time", ""),
                    "raw_time": slot.get("raw_time", slot.get("start_time", "")),
                    "display_text": f"{formatted_date} at {slot.get('start_time', '')}",
                    "available": True
                })

            return {
                "message": response,
                "context": "selecting_slot",
                "available_slots": structured_slots  # Structured data for UI
            }

        except Exception as e:
            logger.error("Error checking specific date: %s", e)
            # Improved error message with examples
            error_msg = await self.response_gen.generate(
                "I'm having trouble understanding that date. Apologize and provide helpful examples of date formats.",
                session
            )
            return {
                "message": error_msg or "I'm having trouble understanding that date. Could you try a different format? For example:\n\n\u2022 'December 20'\n\u2022 '12/20'\n\u2022 'Tomorrow'\n\u2022 'Next Monday'\n\nWhich format would you like to use?",
                "context": "checking_specific_date"
            }

    async def _handle_waitlist(
        self,
        message: str,
        session: Dict[str, Any],
        calendly_client: CalendlyClient,
        faq_retriever: Optional[FAQRetriever] = None
    ) -> Dict[str, Any]:
        """Handle waitlist requests"""
        lower_msg = message.lower().strip()

        # If user confirms, collect their information
        if any(word in lower_msg for word in ['yes', 'sure', 'okay', 'ok', 'add me']):
            return {
                "message": "Great! I'll add you to our waitlist. Please provide:\n\n\u2022 Your full name\n\u2022 Your phone number\n\u2022 Your email address\n\u2022 Preferred appointment type (if any)",
                "context": "collecting_waitlist_info"
            }

        # If user declines
        if any(word in lower_msg for word in ['no', 'not', "don't", 'cancel']):
            return {
                "message": "No problem! Is there anything else I can help you with?",
                "context": "greeting",
            }

        # Collect waitlist information via date_parser
        patient_info = session.get("patient_info", {})
        contact = extract_contact_info(message)

        if contact["email"]:
            patient_info["email"] = contact["email"]
        if contact["phone"]:
            patient_info["phone"] = contact["phone"]
        if contact["name"]:
            # For waitlist, require at least first and last name
            if len(contact["name"].split()) >= 2:
                patient_info["name"] = contact["name"]

        session["patient_info"] = patient_info

        # Check if we have all required info
        required = ["name", "email", "phone"]
        missing = [f for f in required if f not in patient_info or not patient_info[f]]

        if missing:
            missing_str = ", ".join(missing)
            return {
                "message": f"I still need your {missing_str}. Please provide this information.",
                "context": "collecting_waitlist_info"
            }

        # All info collected - confirm waitlist addition
        return {
            "message": f"Perfect! I've added you to our waitlist, {patient_info.get('name', 'there')}. We'll contact you at {patient_info.get('phone', 'your phone')} or {patient_info.get('email', 'your email')} if an appointment becomes available.\n\nIs there anything else I can help you with?",
            "context": "waitlist_confirmed",
        }
