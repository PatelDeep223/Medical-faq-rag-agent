"""
Session storage abstraction
Redis-backed with in-memory fallback for development
"""

import json
import os
from typing import Dict, Any, Optional
from datetime import datetime

from core.logging_config import get_logger
from core.redis_client import get_redis, is_redis_available

logger = get_logger(__name__)

DEFAULT_SESSION = {
    "context": "greeting",
    "previous_context": None,
    "appointment_type": None,
    "patient_info": {},
    "available_slots": [],
    "selected_slot": None,
    "conversation_history": [],
    "timezone": None,
}

SESSION_TTL = int(os.getenv("SESSION_TTL_SECONDS", "86400"))  # 24 hours
SESSION_PREFIX = "session:"
MAX_HISTORY = 50


class SessionStore:
    """Session store with Redis backend and in-memory fallback."""

    def __init__(self):
        self._memory: Dict[str, Dict[str, Any]] = {}

    async def get(self, session_id: str) -> Dict[str, Any]:
        """Get session data. Creates a new session if not found."""
        redis = await get_redis()

        if redis:
            try:
                data = await redis.get(f"{SESSION_PREFIX}{session_id}")
                if data:
                    return json.loads(data)
            except Exception as e:
                logger.warning("Redis get failed, falling back to memory", extra={"error": str(e)})

        # In-memory fallback
        if session_id in self._memory:
            return self._memory[session_id]

        # New session
        session = {**DEFAULT_SESSION, "conversation_history": []}
        await self.set(session_id, session)
        return session

    async def set(self, session_id: str, data: Dict[str, Any]):
        """Persist session data."""
        # Cap conversation history
        history = data.get("conversation_history", [])
        if len(history) > MAX_HISTORY:
            data["conversation_history"] = history[-MAX_HISTORY:]

        redis = await get_redis()
        if redis:
            try:
                await redis.setex(
                    f"{SESSION_PREFIX}{session_id}",
                    SESSION_TTL,
                    json.dumps(data, default=str),
                )
                return
            except Exception as e:
                logger.warning("Redis set failed, falling back to memory", extra={"error": str(e)})

        # In-memory fallback
        self._memory[session_id] = data

    async def delete(self, session_id: str):
        """Delete a session."""
        redis = await get_redis()
        if redis:
            try:
                await redis.delete(f"{SESSION_PREFIX}{session_id}")
            except Exception:
                pass

        self._memory.pop(session_id, None)

    async def exists(self, session_id: str) -> bool:
        """Check if a session exists."""
        redis = await get_redis()
        if redis:
            try:
                return await redis.exists(f"{SESSION_PREFIX}{session_id}") > 0
            except Exception:
                pass

        return session_id in self._memory
