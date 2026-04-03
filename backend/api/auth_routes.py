"""
Authentication API endpoints
Login and token management
"""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from core.auth import authenticate_user, create_access_token, hash_password, AUTH_ENABLED
from core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/auth", tags=["authentication"])


class TokenRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class HashRequest(BaseModel):
    password: str


@router.post("/token", response_model=TokenResponse)
async def login(request: TokenRequest):
    """
    Authenticate and receive a JWT access token.

    Use the returned token in the Authorization header:
    Authorization: Bearer <token>
    """
    if not AUTH_ENABLED:
        # When auth is disabled, issue token for any credentials
        token = create_access_token({"sub": request.username, "role": "admin"})
        return TokenResponse(access_token=token, expires_in=3600)

    user = authenticate_user(request.username, request.password)
    if not user:
        logger.warning("Failed login attempt", extra={"username": request.username})
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(user)
    logger.info("User logged in", extra={"username": request.username})

    from core.auth import JWT_ACCESS_TOKEN_EXPIRE_MINUTES

    return TokenResponse(
        access_token=token,
        expires_in=JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/hash-password")
async def generate_hash(request: HashRequest):
    """
    Utility endpoint to generate a bcrypt hash for a password.
    Use the output as ADMIN_PASSWORD_HASH in .env.
    Only available when AUTH_ENABLED=false.
    """
    if AUTH_ENABLED:
        raise HTTPException(status_code=403, detail="Only available when AUTH_ENABLED=false")

    return {"hash": hash_password(request.password)}
