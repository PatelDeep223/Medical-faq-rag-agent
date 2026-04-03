"""
Calendly Webhook Handler
Processes webhook events from Calendly (invitee.created, invitee.canceled).
"""

import logging
from typing import Dict, List, Any, Optional
from datetime import datetime

import httpx

logger = logging.getLogger(__name__)


class WebhookHandler:
    """
    Handles Calendly webhook events and maintains webhook logs.
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        pending_bookings: Dict[str, Dict],
        real_bookings: Dict[str, Dict],
        webhook_logs: List[Dict[str, Any]] = None,
        max_webhook_logs: int = 100,
        sync_booking_by_email_fn=None,
    ):
        """
        Args:
            api_key: Calendly API key.
            base_url: Calendly API base URL.
            pending_bookings: Shared mutable dict of pending bookings.
            real_bookings: Shared mutable dict of confirmed bookings.
            webhook_logs: Shared mutable list for webhook event logs.
            max_webhook_logs: Maximum number of webhook logs to retain.
            sync_booking_by_email_fn: Async callable to sync bookings by email.
        """
        self.api_key = api_key
        self.base_url = base_url
        self.pending_bookings = pending_bookings
        self.real_bookings = real_bookings
        self.webhook_logs = webhook_logs if webhook_logs is not None else []
        self.max_webhook_logs = max_webhook_logs
        self._sync_booking_by_email = sync_booking_by_email_fn

    async def process_webhook_event(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a Calendly webhook event

        Supported events:
        - invitee.created: When a booking is created
        - invitee.canceled: When a booking is canceled

        Args:
            event_data: Webhook payload from Calendly

        Returns:
            Processing result
        """
        event_type = event_data.get("event", "")
        event_time = event_data.get("time", datetime.now().isoformat())
        payload = event_data.get("payload", {})

        # Log webhook event
        log_entry = {
            "event_type": event_type,
            "timestamp": event_time,
            "received_at": datetime.now().isoformat(),
            "payload": payload,
            "full_event_data": event_data,
            "processed": False,
            "result": None,
            "error": None
        }

        try:
            if event_type == "invitee.created":
                result = await self._handle_invitee_created(payload)
            elif event_type == "invitee.canceled":
                result = self._handle_invitee_canceled(payload)
            else:
                logger.warning("Unhandled webhook event type: %s", event_type)
                result = {
                    "processed": False,
                    "event_type": event_type,
                    "message": f"Event type '{event_type}' is not handled"
                }

            # Update log entry with result
            log_entry["processed"] = result.get("processed", False)
            log_entry["result"] = result

        except Exception as e:
            logger.error("Error processing webhook event: %s", str(e))
            log_entry["error"] = str(e)
            result = {
                "processed": False,
                "error": str(e)
            }

        # Store log entry
        self.webhook_logs.append(log_entry)

        # Keep only last N logs
        if len(self.webhook_logs) > self.max_webhook_logs:
            del self.webhook_logs[:-self.max_webhook_logs]

        return result

    async def _handle_invitee_created(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Handle invitee.created webhook event - booking confirmed"""
        try:
            # Extract event and invitee information
            event_uri = payload.get("event", "")
            invitee_uri = payload.get("invitee", "")

            if not event_uri or not invitee_uri:
                logger.warning("Missing event or invitee URI in webhook payload")
                logger.info("Attempting automatic sync for all pending bookings...")

                # Try to auto-sync all pending bookings
                try:
                    # Get all pending bookings from database
                    try:
                        from database import get_db
                        from services.booking_service import BookingService
                        from models.booking import BookingStatus
                    except ImportError:
                        try:
                            from ..database import get_db
                            from ..services.booking_service import BookingService
                            from ..models.booking import BookingStatus
                        except ImportError:
                            from backend.database import get_db
                            from backend.services.booking_service import BookingService
                            from backend.models.booking import BookingStatus

                    db = next(get_db())
                    booking_service = BookingService(db, self)

                    # Get all pending bookings from database
                    pending_db_bookings = booking_service.get_all_pending_bookings(limit=20)
                    logger.info("Found %d pending bookings to sync", len(pending_db_bookings))

                    # Try syncing each pending booking
                    synced_count = 0
                    for pending_booking in pending_db_bookings:
                        if pending_booking.patient_email and pending_booking.date:
                            logger.info("Auto-syncing booking %s for %s...", pending_booking.id, pending_booking.patient_email)
                            if self._sync_booking_by_email:
                                synced = await self._sync_booking_by_email(
                                    pending_booking.patient_email,
                                    pending_booking.date
                                )
                                if synced:
                                    synced_count += 1
                                    logger.info("Auto-synced booking %s", pending_booking.id)

                    db.close()

                    if synced_count > 0:
                        return {
                            "processed": True,
                            "auto_synced": True,
                            "synced_count": synced_count,
                            "message": f"Auto-synced {synced_count} pending booking(s) from Calendly"
                        }
                except Exception as sync_error:
                    logger.warning("Auto-sync error: %s", sync_error)

                return {"processed": False, "error": "Missing required fields"}

            # Check if this is a test URI (for testing purposes)
            is_test_uri = "TEST" in event_uri.upper() or "TEST" in invitee_uri.upper()

            if is_test_uri:
                logger.info("Test webhook received (test URIs detected)")
                return {
                    "processed": True,
                    "test_mode": True,
                    "message": "Test webhook received successfully. Webhook endpoint is working correctly! For real bookings, Calendly will send real URIs.",
                    "event_uri": event_uri,
                    "invitee_uri": invitee_uri
                }

            # Fetch full event and invitee details from Calendly API
            if not self.api_key:
                logger.warning("Cannot fetch booking details: API key not configured")
                return {"processed": False, "error": "API key not configured"}

            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }

            try:
                async with httpx.AsyncClient() as client:
                    # Fetch event details
                    event_response = await client.get(event_uri, headers=headers)
                    event_response.raise_for_status()
                    event_data = event_response.json()
                    event_resource = event_data.get("resource", {})

                    # Fetch invitee details
                    invitee_response = await client.get(invitee_uri, headers=headers)
                    invitee_response.raise_for_status()
                    invitee_data = invitee_response.json()
                    invitee_resource = invitee_data.get("resource", {})

                    # Extract booking information
                    start_time = event_resource.get("start_time", "")
                    end_time = event_resource.get("end_time", "")
                    event_type_uri = event_resource.get("event_type", "")
                    event_type_uuid = event_type_uri.split("/")[-1] if event_type_uri else ""

                    # Parse dates
                    start_dt = datetime.fromisoformat(start_time.replace("Z", "+00:00")) if start_time else None
                    end_dt = datetime.fromisoformat(end_time.replace("Z", "+00:00")) if end_time else None

                    booking_data = {
                        "calendly_event_uri": event_uri,
                        "calendly_invitee_uri": invitee_uri,
                        "event_type_uuid": event_type_uuid,
                        "start_time": start_time,
                        "end_time": end_time,
                        "date": start_dt.strftime("%Y-%m-%d") if start_dt else "",
                        "start_time_formatted": start_dt.strftime("%H:%M") if start_dt else "",
                        "patient_name": invitee_resource.get("name", ""),
                        "patient_email": invitee_resource.get("email", ""),
                        "patient_phone": invitee_resource.get("phone_number", ""),
                        "status": "confirmed",
                        "confirmed_at": datetime.now().isoformat(),
                        "questions_and_answers": invitee_resource.get("questions_and_answers", [])
                    }

                    # Try to match with pending booking by email or confirmation code
                    matched_pending = None
                    matched_booking_id = None

                    # First, try to match by email in pending bookings (in-memory)
                    for booking_id_key, pending in list(self.pending_bookings.items()):
                        pending_email = pending.get("patient_email", "").lower().strip()
                        webhook_email = booking_data.get("patient_email", "").lower().strip()

                        if pending_email and webhook_email and pending_email == webhook_email:
                            matched_pending = pending
                            matched_booking_id = booking_id_key
                            logger.info("Matched webhook to pending booking %s by email: %s", matched_booking_id, webhook_email)
                            break

                    # If not found in memory, try database
                    if not matched_pending:
                        try:
                            try:
                                from database import get_db
                                from services.booking_service import BookingService
                                from models.booking import BookingStatus
                            except ImportError:
                                try:
                                    from ..database import get_db
                                    from ..services.booking_service import BookingService
                                    from ..models.booking import BookingStatus
                                except ImportError:
                                    from backend.database import get_db
                                    from backend.services.booking_service import BookingService
                                    from backend.models.booking import BookingStatus

                            db = next(get_db())
                            booking_service = BookingService(db, self)

                            # Find pending booking by email
                            pending_db_bookings = booking_service.get_booking_by_email(
                                booking_data.get("patient_email", ""),
                                status=BookingStatus.PENDING
                            )

                            if pending_db_bookings:
                                db_booking = pending_db_bookings[0]

                                matched_pending = {
                                    "db_booking_id": db_booking.id,
                                    "confirmation_code": db_booking.confirmation_code,
                                    "appointment_type": db_booking.appointment_type,
                                    "event_type_uuid": db_booking.event_type_uuid,
                                    "date": db_booking.date,
                                    "start_time": db_booking.start_time,
                                    "patient_name": db_booking.patient_name,
                                    "patient_email": db_booking.patient_email,
                                    "patient_phone": db_booking.patient_phone,
                                    "reason": db_booking.reason,
                                    "scheduling_link": db_booking.scheduling_url,
                                    "created_at": db_booking.created_at.isoformat() if db_booking.created_at else None
                                }

                                matched_booking_id = db_booking.id
                                logger.info("Matched webhook to database booking %s by email: %s", db_booking.id, booking_data.get('patient_email'))

                            db.close()
                        except Exception as e:
                            logger.warning("Error matching webhook in database: %s", e)

                    # Auto-match and update booking - try multiple strategies
                    db_booking_id = None
                    if matched_pending and matched_booking_id:
                        db_booking_id = matched_booking_id
                    elif not matched_pending:
                        try:
                            try:
                                from database import get_db
                                from services.booking_service import BookingService
                                from models.booking import BookingStatus
                            except ImportError:
                                try:
                                    from ..database import get_db
                                    from ..services.booking_service import BookingService
                                    from ..models.booking import BookingStatus
                                except ImportError:
                                    from backend.database import get_db
                                    from backend.services.booking_service import BookingService
                                    from backend.models.booking import BookingStatus

                            db = next(get_db())
                            booking_service = BookingService(db, self)

                            webhook_email = booking_data.get("patient_email", "")
                            webhook_date = booking_data.get("date", "")

                            if webhook_email:
                                pending_db_bookings = booking_service.get_booking_by_email(
                                    webhook_email,
                                    status=BookingStatus.PENDING
                                )

                                if pending_db_bookings:
                                    for pdb in pending_db_bookings:
                                        if not webhook_date or pdb.date == webhook_date:
                                            db_booking_id = pdb.id
                                            matched_booking_id = pdb.id
                                            logger.info("Auto-matched webhook to database booking %s by email and date", pdb.id)
                                            break

                            db.close()
                        except Exception as e:
                            logger.warning("Error auto-matching webhook: %s", e)

                    # Update database booking automatically
                    if matched_booking_id or db_booking_id:
                        booking_id_to_update = matched_booking_id or db_booking_id
                        try:
                            try:
                                from database import get_db
                                from services.booking_service import BookingService
                            except ImportError:
                                try:
                                    from ..database import get_db
                                    from ..services.booking_service import BookingService
                                except ImportError:
                                    from backend.database import get_db
                                    from backend.services.booking_service import BookingService

                            db = next(get_db())
                            booking_service = BookingService(db, self)

                            db_booking = booking_service.get_booking_by_id(booking_id_to_update)

                            if db_booking:
                                updated_booking = booking_service.update_booking_from_webhook(
                                    event_uri=event_uri,
                                    invitee_uri=invitee_uri,
                                    start_time=start_time,
                                    end_time=end_time,
                                    patient_name=booking_data.get("patient_name", ""),
                                    patient_email=booking_data.get("patient_email", ""),
                                    patient_phone=booking_data.get("patient_phone", "")
                                )

                                if updated_booking:
                                    booking_data["booking_id"] = updated_booking.id
                                    booking_data["confirmation_code"] = updated_booking.confirmation_code
                                    booking_data["appointment_type"] = updated_booking.appointment_type
                                    booking_data["date"] = updated_booking.date
                                    booking_data["time"] = updated_booking.start_time
                                    booking_data["status"] = "confirmed"
                                    logger.info("Database booking %s automatically confirmed via webhook", updated_booking.id)
                                    logger.info("Status updated to: confirmed")
                                    logger.info("Event URI: %s", event_uri)
                                    logger.info("Invitee URI: %s", invitee_uri)

                                    if updated_booking.id in self.pending_bookings:
                                        del self.pending_bookings[updated_booking.id]
                                    logger.info("Moved booking %s from pending to confirmed", updated_booking.id)
                            else:
                                updated_booking = booking_service.update_booking_from_webhook(
                                    event_uri=event_uri,
                                    invitee_uri=invitee_uri,
                                    start_time=start_time,
                                    end_time=end_time,
                                    patient_name=booking_data.get("patient_name", ""),
                                    patient_email=booking_data.get("patient_email", ""),
                                    patient_phone=booking_data.get("patient_phone", "")
                                )

                                if updated_booking:
                                    booking_data["booking_id"] = updated_booking.id
                                    booking_data["confirmation_code"] = updated_booking.confirmation_code
                                    booking_data["appointment_type"] = updated_booking.appointment_type
                                    booking_data["date"] = updated_booking.date
                                    booking_data["time"] = updated_booking.start_time
                                    booking_data["status"] = "confirmed"
                                    logger.info("Database booking %s automatically confirmed via webhook (matched by email)", updated_booking.id)

                                    if updated_booking.id in self.pending_bookings:
                                        del self.pending_bookings[updated_booking.id]

                            db.close()
                        except Exception as e:
                            logger.warning("Could not automatically update database booking: %s", e)
                            import traceback
                            traceback.print_exc()
                    else:
                        logger.warning("Webhook received but no pending booking found for email: %s", booking_data.get('patient_email'))
                        logger.info("Pending bookings: %s", list(self.pending_bookings.keys()))

                        # Try to find in database by email (might be confirmed already)
                        try:
                            try:
                                from database import get_db
                                from services.booking_service import BookingService
                            except ImportError:
                                try:
                                    from ..database import get_db
                                    from ..services.booking_service import BookingService
                                except ImportError:
                                    from backend.database import get_db
                                    from backend.services.booking_service import BookingService

                            db = next(get_db())
                            booking_service = BookingService(db, self)

                            updated_booking = booking_service.update_booking_from_webhook(
                                event_uri=event_uri,
                                invitee_uri=invitee_uri,
                                start_time=start_time,
                                end_time=end_time,
                                patient_name=booking_data.get("patient_name", ""),
                                patient_email=booking_data.get("patient_email", ""),
                                patient_phone=booking_data.get("patient_phone", "")
                            )

                            if updated_booking:
                                booking_data["db_booking_id"] = updated_booking.id
                                booking_data["booking_id"] = updated_booking.id
                                booking_data["confirmation_code"] = updated_booking.confirmation_code
                                booking_data["appointment_type"] = updated_booking.appointment_type
                                logger.info("Found and updated database booking %s via webhook", updated_booking.id)
                            else:
                                booking_data["booking_id"] = f"WEBHOOK-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
                                logger.warning("No matching booking found, created webhook-only record")

                            db.close()
                        except Exception as e:
                            logger.warning("Error checking database for webhook: %s", e)
                            booking_data["booking_id"] = f"WEBHOOK-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

                    # Store in real bookings (use event URI as key)
                    self.real_bookings[event_uri] = booking_data

                    # Ensure database is updated (if not already done above)
                    if not booking_data.get("db_booking_id"):
                        try:
                            try:
                                from database import get_db
                                from services.booking_service import BookingService
                            except ImportError:
                                try:
                                    from ..database import get_db
                                    from ..services.booking_service import BookingService
                                except ImportError:
                                    from backend.database import get_db
                                    from backend.services.booking_service import BookingService

                            db = next(get_db())
                            booking_service = BookingService(db, self)

                            updated_booking = booking_service.update_booking_from_webhook(
                                event_uri=event_uri,
                                invitee_uri=invitee_uri,
                                start_time=start_time,
                                end_time=end_time,
                                patient_name=booking_data.get("patient_name", ""),
                                patient_email=booking_data.get("patient_email", ""),
                                patient_phone=booking_data.get("patient_phone", "")
                            )

                            if updated_booking:
                                booking_data["db_booking_id"] = updated_booking.id
                                if not booking_data.get("booking_id") or booking_data.get("booking_id", "").startswith("WEBHOOK-"):
                                    booking_data["booking_id"] = updated_booking.id
                                booking_data["confirmation_code"] = updated_booking.confirmation_code
                                logger.info("Database booking %s confirmed via webhook", updated_booking.id)

                            db.close()
                        except Exception as e:
                            logger.warning("Could not update database from webhook: %s", e)

                    logger.info("Booking confirmed via webhook:")
                    logger.info("  Event URI: %s", event_uri)
                    logger.info("  Patient: %s (%s)", booking_data['patient_name'], booking_data['patient_email'])
                    logger.info("  Date: %s at %s", booking_data.get('date'), booking_data.get('start_time_formatted'))
                    if booking_data.get("db_booking_id"):
                        logger.info("  Database ID: %s", booking_data['db_booking_id'])
                    if booking_data.get("temp_booking_id"):
                        logger.info("  Temp ID: %s", booking_data['temp_booking_id'])

                    return {"processed": True, "booking": booking_data}

            except Exception as e:
                logger.error("Error fetching booking details from Calendly: %s", str(e))
                return {"processed": False, "error": str(e)}

        except Exception as e:
            logger.error("Error processing invitee.created webhook: %s", str(e))
            return {"processed": False, "error": str(e)}

    def _handle_invitee_canceled(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Handle invitee.canceled webhook event - booking canceled"""
        try:
            event_uri = payload.get("event", "")
            invitee_uri = payload.get("invitee", "")

            if not event_uri:
                return {"processed": False, "error": "Missing event URI"}

            # Update booking status to canceled
            booking_id = None
            patient_info = {}

            # Check in-memory bookings first
            if event_uri in self.real_bookings:
                self.real_bookings[event_uri]["status"] = "canceled"
                self.real_bookings[event_uri]["canceled_at"] = datetime.now().isoformat()

                booking = self.real_bookings[event_uri]
                booking_id = booking.get("temp_booking_id") or booking.get("booking_id") or booking.get("db_booking_id")
                patient_info = {
                    "patient_name": booking.get("patient_name"),
                    "patient_email": booking.get("patient_email")
                }

            # Also update database
            try:
                try:
                    from database import get_db
                    from services.booking_service import BookingService
                except ImportError:
                    try:
                        from ..database import get_db
                        from ..services.booking_service import BookingService
                    except ImportError:
                        from backend.database import get_db
                        from backend.services.booking_service import BookingService

                db = next(get_db())
                booking_service = BookingService(db, self)

                db_booking = booking_service.get_booking_by_calendly_event_uri(event_uri)

                if db_booking:
                    canceled_booking = booking_service.cancel_booking(db_booking.id, reason="Canceled via Calendly")
                    if canceled_booking:
                        booking_id = canceled_booking.id
                        patient_info = {
                            "patient_name": canceled_booking.patient_name,
                            "patient_email": canceled_booking.patient_email
                        }
                        logger.info("Database booking %s canceled via webhook", canceled_booking.id)

                db.close()
            except Exception as e:
                logger.warning("Could not update database for cancellation: %s", e)

            if booking_id or event_uri in self.real_bookings:
                logger.info("Booking canceled via webhook:")
                logger.info("  Event URI: %s", event_uri)
                if patient_info.get("patient_name"):
                    logger.info("  Patient: %s (%s)", patient_info.get('patient_name'), patient_info.get('patient_email'))

                return {
                    "processed": True,
                    "booking_id": booking_id or event_uri,
                    "status": "canceled"
                }
            else:
                logger.warning("Booking not found for event URI: %s", event_uri)
                return {"processed": False, "error": "Booking not found"}

        except Exception as e:
            logger.error("Error processing invitee.canceled webhook: %s", str(e))
            return {"processed": False, "error": str(e)}

    def get_webhook_logs(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get recent webhook event logs"""
        return self.webhook_logs[-limit:] if limit and limit < len(self.webhook_logs) else self.webhook_logs

    def get_webhook_status(self) -> Dict[str, Any]:
        """Get webhook configuration and statistics"""
        total_events = len(self.webhook_logs)
        processed_events = sum(1 for log in self.webhook_logs if log.get("processed", False))
        failed_events = total_events - processed_events

        event_types = {}
        for log in self.webhook_logs:
            event_type = log.get("event_type", "unknown")
            event_types[event_type] = event_types.get(event_type, 0) + 1

        recent_errors = [
            {
                "timestamp": log.get("received_at"),
                "event_type": log.get("event_type"),
                "error": log.get("error")
            }
            for log in self.webhook_logs[-10:]
            if log.get("error")
        ]

        return {
            "webhook_endpoint_configured": True,
            "webhook_endpoint_url": "/api/calendly/webhook",
            "total_events_received": total_events,
            "processed_events": processed_events,
            "failed_events": failed_events,
            "success_rate": round((processed_events / total_events * 100), 2) if total_events > 0 else 0,
            "event_types": event_types,
            "pending_bookings_count": len(self.pending_bookings),
            "confirmed_bookings_count": len(self.real_bookings),
            "last_event_received": self.webhook_logs[-1].get("received_at") if self.webhook_logs else None,
            "recent_errors": recent_errors
        }
