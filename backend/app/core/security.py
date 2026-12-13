import logging

from fastapi import HTTPException, status
from app.core.supabase import supabase

logger = logging.getLogger(__name__)

def verify_access_token(token: str) -> dict:
    try:
        response = supabase.auth.get_claims(token)
        claims = response["claims"]

        if not claims.get("sub"):
            raise ValueError("Missing user ID")

        if claims.get("role") != "authenticated":
            raise ValueError("Invalid token role")

        return claims

    except Exception as exc:
        # Keep the bearer token and provider response out of logs while retaining a useful diagnosis.
        logger.warning(
            "Supabase access-token verification failed (%s, status=%s, code=%s)",
            type(exc).__name__,
            getattr(exc, "status", None),
            getattr(exc, "code", None),
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )
