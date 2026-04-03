"""
Tests for Phase 1 core modules: auth, rate_limiter, session_store, logging
"""

import sys
import os
import asyncio

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

import pytest
from unittest.mock import AsyncMock, patch

from core.auth import (
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
    authenticate_user,
)
from core.rate_limiter import RateLimiter
from core.session_store import SessionStore, DEFAULT_SESSION
from core.logging_config import get_logger, setup_logging


# --- Auth Tests ---

class TestAuth:
    def test_create_and_decode_token(self):
        token = create_access_token({"sub": "admin", "role": "admin"})
        payload = decode_token(token)
        assert payload is not None
        assert payload["sub"] == "admin"
        assert payload["role"] == "admin"
        assert payload["type"] == "access"

    def test_decode_invalid_token(self):
        assert decode_token("invalid.token.here") is None

    def test_decode_empty_token(self):
        assert decode_token("") is None

    def test_password_hashing(self):
        password = "test_password_123"
        hashed = hash_password(password)
        assert verify_password(password, hashed) is True
        assert verify_password("wrong_password", hashed) is False

    def test_hash_is_different_each_time(self):
        h1 = hash_password("same")
        h2 = hash_password("same")
        assert h1 != h2  # bcrypt uses random salt

    def test_authenticate_user_no_hash(self):
        # With no ADMIN_PASSWORD_HASH set, auth should return None
        with patch("core.auth.ADMIN_PASSWORD_HASH", ""):
            assert authenticate_user("admin", "test") is None


# --- Rate Limiter Tests ---

class TestRateLimiter:
    def test_memory_fallback_allows_requests(self):
        limiter = RateLimiter(max_requests=5, window_seconds=60)
        # Should allow 5 requests
        for _ in range(5):
            assert limiter._check_memory("test_user") is True
        # 6th should be blocked
        assert limiter._check_memory("test_user") is False

    def test_different_identifiers(self):
        limiter = RateLimiter(max_requests=2, window_seconds=60)
        assert limiter._check_memory("user1") is True
        assert limiter._check_memory("user1") is True
        assert limiter._check_memory("user1") is False
        # Different user should still be allowed
        assert limiter._check_memory("user2") is True


# --- Session Store Tests ---

class TestSessionStore:
    @pytest.fixture
    def store(self):
        return SessionStore()

    @pytest.mark.asyncio
    async def test_get_creates_new_session(self, store):
        session = await store.get("new_session")
        assert session["context"] == "greeting"
        assert session["conversation_history"] == []
        assert session["appointment_type"] is None

    @pytest.mark.asyncio
    async def test_set_and_get(self, store):
        session = await store.get("test1")
        session["context"] = "collecting_reason"
        session["appointment_type"] = "consultation"
        await store.set("test1", session)

        retrieved = await store.get("test1")
        assert retrieved["context"] == "collecting_reason"
        assert retrieved["appointment_type"] == "consultation"

    @pytest.mark.asyncio
    async def test_delete(self, store):
        await store.set("to_delete", {"context": "greeting", "conversation_history": []})
        await store.delete("to_delete")
        # Should get fresh session
        session = await store.get("to_delete")
        assert session["context"] == "greeting"

    @pytest.mark.asyncio
    async def test_exists(self, store):
        assert await store.exists("nonexistent") is False
        await store.set("exists_test", {"context": "greeting", "conversation_history": []})
        assert await store.exists("exists_test") is True

    @pytest.mark.asyncio
    async def test_history_cap(self, store):
        session = await store.get("cap_test")
        # Add 60 messages (cap is 50)
        for i in range(60):
            session["conversation_history"].append({"role": "user", "content": f"msg {i}"})
        await store.set("cap_test", session)

        retrieved = await store.get("cap_test")
        assert len(retrieved["conversation_history"]) == 50
        # Should keep the latest 50
        assert retrieved["conversation_history"][0]["content"] == "msg 10"


# --- Logging Tests ---

class TestLogging:
    def test_get_logger(self):
        logger = get_logger("test_module")
        assert logger.name == "test_module"

    def test_setup_logging_no_error(self):
        # Should not raise
        setup_logging()
