"""
Medical Appointment Scheduling Agent - Main Application
FastAPI backend with Calendly integration and RAG-based FAQ system
"""

import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
import uvicorn
import json

# Structured logging (must be imported early)
from core.logging_config import get_logger
from core.redis_client import init_redis, close_redis
from core.session_store import SessionStore
from core.auth import get_current_user, AUTH_ENABLED
from core.rate_limiter import chat_rate_limiter

logger = get_logger(__name__)

# Import custom modules
from agent.scheduling_agent import SchedulingAgent
from rag.faq_rag import FAQRetriever
from api.calendly_integration import CalendlyClient
from tools.availability_tool import AvailabilityTool
from models.schemas import (
    ChatMessage, ChatRequest, ChatResponse,
    AppointmentRequest, AppointmentResponse,
    BookingRequest, BookingResponse, PatientInfo
)

# Session store (Redis-backed with in-memory fallback)
session_store = SessionStore()

# Global flag to track if database is available
db_available = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown lifecycle."""
    global db_available

    logger.info("Starting Medical Appointment Scheduling Agent")

    # Initialize Redis
    await init_redis()

    # Initialize database
    db_available = False
    try:
        try:
            from database import init_db
        except ImportError:
            try:
                from .database import init_db
            except ImportError:
                from backend.database import init_db

        db_available = init_db()
        if not db_available:
            logger.warning("Database not available, continuing in demo mode")
    except Exception as e:
        logger.error("Database initialization error", extra={"error": str(e)})
        db_available = False

    # Initialize FAQ knowledge base
    logger.info("Loading FAQ knowledge base")
    await faq_retriever.initialize()

    logger.info("System ready", extra={"db_available": db_available, "auth_enabled": AUTH_ENABLED})

    yield

    # Shutdown
    await close_redis()
    logger.info("Application shutdown complete")


# Initialize FastAPI app
app = FastAPI(
    title="Medical Appointment Scheduling Agent",
    description="AI-powered conversational agent for medical appointment scheduling",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware - restrict origins from environment
cors_origins = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:3000,http://localhost:5173"
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in cors_origins],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*", "ngrok-skip-browser-warning"],
)

# Include booking routes
try:
    from api.bookings import router as bookings_router
    app.include_router(bookings_router)
    logger.info("Booking API routes included")
except ImportError:
    try:
        from .api.bookings import router as bookings_router
        app.include_router(bookings_router)
        logger.info("Booking API routes included")
    except ImportError:
        logger.warning("Booking API routes not available")

# Include auth routes
try:
    from api.auth_routes import router as auth_router
    app.include_router(auth_router)
    logger.info("Auth API routes included")
except ImportError:
    logger.warning("Auth API routes not available")

# Initialize components
scheduling_agent = SchedulingAgent(use_llm=True)
faq_retriever = FAQRetriever()
calendly_client = CalendlyClient()
availability_tool = AvailabilityTool(calendly_client)


@app.get("/")
async def root():
    """Health check endpoint (no auth required)"""
    return {
        "status": "healthy",
        "service": "Medical Appointment Scheduling Agent",
        "version": "1.0.0",
        "auth_enabled": AUTH_ENABLED,
    }


@app.post("/api/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    _user: dict = Depends(get_current_user),
    _rate: None = Depends(chat_rate_limiter),
):
    """
    Main chat endpoint for conversational interaction.
    Requires JWT authentication when AUTH_ENABLED=true.
    Rate limited to prevent API abuse.
    """
    try:
        session_id = request.session_id
        user_message = request.message

        # Get or create session from Redis-backed store
        session = await session_store.get(session_id)

        # Update timezone if provided
        if request.timezone:
            session["timezone"] = request.timezone

        # Add user message to history
        session["conversation_history"].append({
            "role": "user",
            "content": user_message,
            "timestamp": datetime.now().isoformat()
        })

        # Process message through agent
        response = await scheduling_agent.process_message(
            message=user_message,
            session=session,
            faq_retriever=faq_retriever,
            calendly_client=calendly_client
        )

        # Add agent response to history
        session["conversation_history"].append({
            "role": "assistant",
            "content": response["message"],
            "timestamp": datetime.now().isoformat()
        })

        # Update session - preserve previous context if switching
        if "previous_context" in response:
            session["previous_context"] = response["previous_context"]

        # Update context
        new_context = response.get("context", session["context"])
        if new_context != session["context"]:
            session["previous_context"] = session["context"]
        session["context"] = new_context

        # Update other session fields
        if "appointment_type" in response:
            session["appointment_type"] = response["appointment_type"]
        if "available_slots" in response:
            session["available_slots"] = response["available_slots"]
        if "selected_slot" in response:
            session["selected_slot"] = response["selected_slot"]
        if "patient_info" in response:
            session["patient_info"] = {**session.get("patient_info", {}), **response["patient_info"]}

        if "current_system_prompt" in response:
            session["current_system_prompt"] = response.get("current_system_prompt")

        # Persist updated session
        await session_store.set(session_id, session)

        # Convert available slots to user's timezone if needed
        available_slots = response.get("available_slots")
        if available_slots and session.get("timezone"):
            try:
                try:
                    from utils.timezone_utils import convert_slot_to_timezone, DEFAULT_CLINIC_TIMEZONE
                except ImportError:
                    from backend.utils.timezone_utils import convert_slot_to_timezone, DEFAULT_CLINIC_TIMEZONE

                converted_slots = []
                for slot in available_slots:
                    date_str = slot.get("full_date")
                    if not date_str:
                        date_str = slot.get("date")
                        if date_str and not date_str.startswith("202"):
                            date_str = datetime.now().strftime("%Y-%m-%d")
                    if not date_str:
                        date_str = datetime.now().strftime("%Y-%m-%d")

                    try:
                        converted_slot = convert_slot_to_timezone(
                            slot, date_str,
                            from_tz=DEFAULT_CLINIC_TIMEZONE,
                            to_tz=session["timezone"]
                        )
                        converted_slots.append(converted_slot)
                    except Exception as slot_error:
                        logger.warning("Error converting slot timezone", extra={"error": str(slot_error)})
                        slot["timezone"] = session["timezone"]
                        converted_slots.append(slot)

                available_slots = converted_slots
            except Exception as e:
                logger.warning("Error converting slots to timezone", extra={"error": str(e)})
                for slot in available_slots:
                    slot["timezone"] = session.get("timezone")

        return ChatResponse(
            message=response["message"],
            context=session["context"],
            suggestions=response.get("suggestions", []),
            appointment_details=response.get("appointment_details"),
            available_slots=available_slots
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error in chat endpoint", extra={"error": str(e)}, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/availability")
async def get_availability(
    date: str,
    appointment_type: str = "consultation",
    time_preference: Optional[str] = None
):
    """Get available time slots for a specific date (public endpoint)."""
    try:
        availability = await availability_tool.get_available_slots(
            date=date,
            appointment_type=appointment_type,
            time_preference=time_preference
        )
        return availability
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Error in /api/availability", extra={"error": str(e)})
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/calendly/availability")
async def get_calendly_availability(
    date: str,
    appointment_type: str = "consultation"
):
    """Mock Calendly API endpoint for availability checking (public)."""
    try:
        availability = await calendly_client.get_availability(
            date=date,
            appointment_type=appointment_type
        )

        formatted_slots = []
        for slot in availability.get("available_slots", []):
            raw_time = slot.get("raw_time")
            if not raw_time:
                start_time_str = slot.get("start_time", "")
                try:
                    dt = datetime.strptime(start_time_str, "%I:%M %p")
                    raw_time = dt.strftime("%H:%M")
                except Exception:
                    raw_time = start_time_str

            end_time_str = slot.get("end_time", "")
            end_time_raw = None
            if end_time_str:
                try:
                    dt = datetime.strptime(end_time_str, "%I:%M %p")
                    end_time_raw = dt.strftime("%H:%M")
                except Exception:
                    if raw_time:
                        start_hour, start_min = map(int, raw_time.split(":"))
                        duration = calendly_client.appointment_types.get(
                            calendly_client._normalize_appointment_type(appointment_type), {}
                        ).get("duration", 30)
                        end_min = start_min + duration
                        end_hour = start_hour + (end_min // 60)
                        end_min = end_min % 60
                        end_time_raw = f"{end_hour:02d}:{end_min:02d}"
            else:
                if raw_time:
                    start_hour, start_min = map(int, raw_time.split(":"))
                    duration = calendly_client.appointment_types.get(
                        calendly_client._normalize_appointment_type(appointment_type), {}
                    ).get("duration", 30)
                    end_min = start_min + duration
                    end_hour = start_hour + (end_min // 60)
                    end_min = end_min % 60
                    end_time_raw = f"{end_hour:02d}:{end_min:02d}"

            formatted_slots.append({
                "start_time": raw_time or "09:00",
                "end_time": end_time_raw or "09:30",
                "available": slot.get("available", True)
            })

        return {
            "date": availability.get("date", date),
            "available_slots": formatted_slots
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Error in /api/calendly/availability", extra={"error": str(e)})
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/book", response_model=AppointmentResponse)
async def book_appointment(
    request: AppointmentRequest,
    _user: dict = Depends(get_current_user),
):
    """Book an appointment (requires auth)."""
    try:
        booking = await calendly_client.create_booking(
            appointment_type=request.appointment_type,
            date=request.date,
            start_time=request.start_time,
            patient_name=request.patient_name,
            patient_email=request.patient_email,
            patient_phone=request.patient_phone,
            reason=request.reason
        )
        return booking
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/appointments/{booking_id}")
async def cancel_appointment(
    booking_id: str,
    _user: dict = Depends(get_current_user),
):
    """Cancel an appointment (requires auth)."""
    try:
        result = await calendly_client.cancel_booking(booking_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/calendly/webhook")
async def calendly_webhook(request: Request):
    """
    Calendly webhook endpoint (no auth — called by Calendly).
    Receives booking events: invitee.created, invitee.canceled
    """
    try:
        client_ip = request.client.host if request.client else "unknown"

        body = await request.body()

        # Handle empty body - auto-sync pending bookings
        if not body or len(body) == 0:
            logger.info("Empty webhook payload, auto-syncing pending bookings", extra={"client_ip": client_ip})

            synced_count = 0
            try:
                try:
                    from database import get_db
                    from services.booking_service import BookingService
                    from models.booking import BookingStatus
                except ImportError:
                    try:
                        from backend.database import get_db
                        from backend.services.booking_service import BookingService
                        from backend.models.booking import BookingStatus
                    except ImportError:
                        from ..database import get_db
                        from ..services.booking_service import BookingService
                        from ..models.booking import BookingStatus

                db = next(get_db())
                booking_service = BookingService(db, calendly_client)

                pending_db_bookings = booking_service.get_all_pending_bookings(limit=20)
                logger.info("Found pending bookings to sync", extra={"count": len(pending_db_bookings)})

                for pending_booking in pending_db_bookings:
                    if pending_booking.patient_email and pending_booking.date:
                        synced = await calendly_client.sync_booking_by_email(
                            pending_booking.patient_email,
                            pending_booking.date
                        )
                        if synced:
                            synced_count += 1

                db.close()

                return {
                    "status": "auto_synced",
                    "processed": True,
                    "synced_count": synced_count,
                    "message": f"Auto-synced {synced_count} pending booking(s)."
                }
            except Exception as sync_error:
                logger.error("Auto-sync error", extra={"error": str(sync_error)})
                return {"status": "error", "error": str(sync_error)}

        # Parse JSON
        try:
            webhook_data = json.loads(body)
        except json.JSONDecodeError as e:
            logger.warning("Invalid JSON in webhook payload", extra={"error": str(e)})
            raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {str(e)}")

        logger.info(
            "Received Calendly webhook",
            extra={
                "event": webhook_data.get("event", "unknown"),
                "client_ip": client_ip,
            },
        )

        # Process webhook event
        result = await calendly_client.process_webhook_event(webhook_data)

        # Auto-sync remaining pending bookings after processing
        if result.get("processed"):
            try:
                try:
                    from database import get_db
                    from services.booking_service import BookingService
                except ImportError:
                    try:
                        from backend.database import get_db
                        from backend.services.booking_service import BookingService
                    except ImportError:
                        from ..database import get_db
                        from ..services.booking_service import BookingService

                db = next(get_db())
                booking_service = BookingService(db, calendly_client)
                pending_db_bookings = booking_service.get_all_pending_bookings(limit=10)
                if pending_db_bookings:
                    for pending_booking in pending_db_bookings:
                        if pending_booking.patient_email and pending_booking.date:
                            await calendly_client.sync_booking_by_email(
                                pending_booking.patient_email,
                                pending_booking.date
                            )
                db.close()
            except Exception as sync_error:
                logger.warning("Post-webhook auto-sync error", extra={"error": str(sync_error)})

        response_message = result.get("message", "Webhook received")
        if result.get("processed"):
            response_message = result.get("message", "Webhook processed successfully")
        elif result.get("error"):
            error_msg = result.get("error", "")
            if "404" in error_msg and "TEST" in str(webhook_data.get("payload", {})):
                response_message = "Webhook received (test mode)."
            else:
                response_message = f"Webhook processing failed: {error_msg}"

        return {
            "status": "received",
            "processed": result.get("processed", False),
            "event_type": webhook_data.get("event", ""),
            "message": response_message,
            "test_mode": result.get("test_mode", False)
        }

    except json.JSONDecodeError as e:
        logger.error("Invalid webhook JSON", extra={"error": str(e)})
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error processing webhook", extra={"error": str(e)})
        return {"status": "error", "error": str(e), "message": "Webhook received but processing failed"}


@app.get("/api/appointments/{booking_id}")
async def get_appointment(
    booking_id: str,
    _user: dict = Depends(get_current_user),
):
    """Get appointment details by booking ID (requires auth)."""
    try:
        booking = calendly_client.get_booking_by_id(booking_id)

        if booking:
            if "booking_id" not in booking:
                booking["booking_id"] = booking_id

            booking_status = booking.get("status", "unknown")
            if booking_status == "pending" and booking.get("patient_email"):
                booking["can_sync"] = True
                booking["sync_message"] = "Click 'Check Status' to verify if your booking was completed in Calendly."

            is_pending = booking_status == "pending"
            if is_pending and not calendly_client.use_mock:
                booking["status_explanation"] = (
                    "This booking is pending confirmation. "
                    "Please complete your booking by clicking the scheduling link."
                )
                if booking.get("scheduling_link"):
                    booking["action_required"] = "Click the scheduling link to complete your booking"
            elif is_pending and calendly_client.use_mock:
                booking["status"] = "confirmed"
                booking["status_explanation"] = "Booking confirmed (mock mode)"

            from fastapi.responses import JSONResponse
            return JSONResponse(
                content=booking,
                headers={"Content-Type": "application/json", "Cache-Control": "no-cache"},
            )

        # Try Calendly invitee ID lookup as fallback
        import re
        uuid_pattern = r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'

        if re.match(uuid_pattern, booking_id.lower()):
            try:
                booking = await calendly_client.get_booking_by_invitee_id(booking_id)
                if booking:
                    from fastapi.responses import JSONResponse
                    return JSONResponse(
                        content=booking,
                        headers={"Content-Type": "application/json", "Cache-Control": "no-cache"},
                    )
            except Exception as e:
                if "429" in str(e) or "rate limit" in str(e).lower():
                    logger.warning("Calendly API rate limit hit")
                else:
                    logger.warning("Error fetching from Calendly", extra={"error": str(e)})

        error_detail = {
            "error": "Booking not found",
            "booking_id": booking_id,
            "message": f"Booking '{booking_id}' not found in the system.",
            "suggestions": [
                "Verify the booking ID is correct",
                "Check if the booking was created successfully",
                "Wait for the booking to be confirmed via webhook"
            ]
        }

        error_detail["system_status"] = {
            "pending_bookings_count": len(calendly_client.pending_bookings),
            "confirmed_bookings_count": len(calendly_client.real_bookings),
            "using_mock": calendly_client.use_mock,
        }

        raise HTTPException(status_code=404, detail=error_detail)

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error getting appointment", extra={"booking_id": booking_id, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Error retrieving booking: {str(e)}")


@app.post("/api/appointments/{booking_id}/sync")
async def sync_appointment(
    booking_id: str,
    _user: dict = Depends(get_current_user),
):
    """Manually sync a pending booking with Calendly API (requires auth)."""
    try:
        logger.info("Syncing booking", extra={"booking_id": booking_id})

        booking = calendly_client.get_booking_by_id(booking_id)
        if not booking:
            raise HTTPException(status_code=404, detail=f"Booking {booking_id} not found")

        if booking.get("status") == "confirmed":
            return {"success": True, "message": "Booking is already confirmed", "booking": booking}

        patient_email = booking.get("patient_email")
        booking_date = booking.get("date")

        if not patient_email:
            raise HTTPException(status_code=400, detail="Cannot sync: patient email not found")

        synced_booking = await calendly_client.sync_booking_by_email(patient_email, booking_date)

        if synced_booking:
            if "booking_id" not in synced_booking or not synced_booking.get("booking_id"):
                synced_booking["booking_id"] = booking_id
            if "time" not in synced_booking and "start_time" in synced_booking:
                synced_booking["time"] = synced_booking.get("start_time", "")

            return {
                "success": True,
                "message": "Booking synced successfully",
                "booking": synced_booking,
                "was_pending": booking.get("status") == "pending"
            }
        else:
            return {
                "success": False,
                "message": "Booking not found in Calendly. Please complete using the scheduling link.",
                "booking": booking,
                "scheduling_link": booking.get("scheduling_link")
            }

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error syncing booking", extra={"booking_id": booking_id, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Error syncing booking: {str(e)}")


@app.get("/api/faq/search")
async def search_faq(query: str):
    """Search FAQ knowledge base (public endpoint)."""
    try:
        results = await faq_retriever.search(query, top_k=3)
        return {"results": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/calendly/test")
async def test_calendly(
    test_availability: bool = False,
    event_type: Optional[str] = None,
    date: Optional[str] = None,
    _user: dict = Depends(get_current_user),
):
    """Diagnostic endpoint to test Calendly connectivity (requires auth)."""
    try:
        result = {
            "api_key_configured": bool(calendly_client.api_key),
            "user_url_configured": bool(calendly_client.user_url),
            "using_mock": calendly_client.use_mock,
            "configured_event_types": {}
        }

        for key, config in calendly_client.appointment_types.items():
            result["configured_event_types"][key] = {
                "name": config["name"],
                "duration": config["duration"],
                "uuid": config["uuid"]
            }

        if calendly_client.api_key:
            try:
                event_types = await calendly_client.fetch_event_types()
                result["api_connection"] = "success"
                result["calendly_event_types"] = event_types
                result["calendly_event_types_count"] = len(event_types)

                actual_uuids = {et["uuid"] for et in event_types}
                configured_uuids = {config["uuid"] for config in calendly_client.appointment_types.values()}

                result["uuid_validation"] = {
                    "configured_uuids": list(configured_uuids),
                    "actual_uuids": list(actual_uuids),
                    "matches": list(configured_uuids & actual_uuids),
                    "missing_in_calendly": list(configured_uuids - actual_uuids),
                    "not_configured": list(actual_uuids - configured_uuids)
                }
            except Exception as e:
                result["api_connection"] = "failed"
                result["api_error"] = str(e)
        else:
            result["api_connection"] = "not_configured"

        if test_availability:
            if not event_type or not date:
                raise HTTPException(
                    status_code=400,
                    detail="event_type and date required when test_availability=true"
                )
            try:
                availability = await availability_tool.get_available_slots(date=date, appointment_type=event_type)
                result["availability_test"] = {
                    "success": True,
                    "slots_found": len(availability.get("available_slots", [])),
                    "response": availability,
                }
            except Exception as e:
                result["availability_test"] = {"success": False, "error": str(e)}

        return result

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/availability/test")
async def test_availability_tool(
    date: Optional[str] = None,
    appointment_type: str = "consultation",
    time_preference: Optional[str] = None,
    _user: dict = Depends(get_current_user),
):
    """Test endpoint for the AvailabilityTool (requires auth)."""
    try:
        if not date:
            tomorrow = datetime.now() + timedelta(days=1)
            date = tomorrow.strftime("%Y-%m-%d")

        result = {
            "test_date": date,
            "appointment_type": appointment_type,
            "time_preference": time_preference,
            "calendly_client_status": {
                "api_key_configured": bool(calendly_client.api_key),
                "using_mock": calendly_client.use_mock,
            }
        }

        try:
            availability = await availability_tool.get_available_slots(
                date=date, appointment_type=appointment_type, time_preference=time_preference
            )
            result["availability_check"] = {
                "success": True,
                "slots_found": len(availability.get("available_slots", [])),
                "sample_slots": availability.get("available_slots", [])[:3]
            }
        except Exception as e:
            result["availability_check"] = {"success": False, "error": str(e)}

        try:
            start_date = datetime.strptime(date, "%Y-%m-%d")
            end_date = start_date + timedelta(days=2)

            range_slots = await availability_tool.get_slots_for_date_range(
                start_date=date,
                end_date=end_date.strftime("%Y-%m-%d"),
                appointment_type=appointment_type,
                max_slots=5,
                time_preference=time_preference
            )
            result["date_range_check"] = {
                "success": True,
                "slots_found": len(range_slots),
                "sample_slots": range_slots[:3]
            }
        except Exception as e:
            result["date_range_check"] = {"success": False, "error": str(e)}

        return result

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Test failed: {str(e)}")


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("BACKEND_PORT", "8000")),
        reload=True
    )
