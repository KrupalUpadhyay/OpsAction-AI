from supabase import Client, create_client
from fastapi import HTTPException, status
from app.core.config import settings

# Shared client for explicit JWT verification
supabase: Client = create_client(
    settings.SUPABASE_URL,
    settings.SUPABASE_PUBLISHABLE_KEY,
)

# Isolated client for each authenticated user's DB request
def get_user_supabase_client(access_token: str) -> Client:

    client = create_client(
        settings.SUPABASE_URL,
        settings.SUPABASE_PUBLISHABLE_KEY,
    )

    client.postgrest.auth(access_token)
    return client


def get_secret_store_client() -> Client:
    """Return a privileged client only for narrowly scoped secret reads."""
    if not settings.SUPABASE_SECRET_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Secure connection retrieval is not configured",
        )
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_SECRET_KEY)
