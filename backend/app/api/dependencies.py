from fastapi import Depends, HTTPException, status
from supabase import Client
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from app.core.security import verify_access_token
from app.core.supabase import get_user_supabase_client

bearer_scheme = HTTPBearer()

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> dict:
    return verify_access_token(credentials.credentials)

def get_current_user_supabase(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
):
    verify_access_token(credentials.credentials)

    return get_user_supabase_client(credentials.credentials)

def get_organization_context(
    organization_id: str,
    current_user: dict = Depends(get_current_user),
    client: Client = Depends(get_current_user_supabase),
) -> dict:
    organization_response = (
        client.table("organizations")
        .select("id, name, slug, created_at")
        .eq("id", organization_id)
        .limit(1)
        .execute()
    )

    if not organization_response.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )

    membership_response = (
        client.table("organization_memberships")
        .select("role")
        .eq("organization_id", organization_id)
        .eq("user_id", current_user["sub"])
        .limit(1)
        .execute()
    )

    if not membership_response.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )

    return {
        "organization": organization_response.data[0],
        "role": membership_response.data[0]["role"],
    }

VALID_ROLES = {"admin", "manager", "analyst", "viewer"}

ROLE_PERMISSIONS = {
    "view_organization": {"admin", "manager", "analyst", "viewer"},
    "manage_members": {"admin", "manager"},
    "manage_integrations": {"admin", "manager"},
    "manage_data": {"admin", "manager", "analyst"},
    "run_investigations": {"admin", "manager", "analyst"},
    "view_reports": {"admin", "manager", "analyst", "viewer"},
    "manage_actions": {"admin", "manager", "analyst"},
    "view_documents": {"admin", "manager", "analyst"},
    "view_documents": {"admin", "manager", "analyst"},
    "view_documents": {"admin", "manager", "analyst"},
    "manage_settings": {"admin"},
}

def require_permission(permission: str):
    allowed_roles = ROLE_PERMISSIONS.get(permission)

    if allowed_roles is None:
        raise ValueError(f"Unknown permission: {permission}")

    return require_roles(*sorted(allowed_roles))

def require_roles(*allowed_roles: str):
    if not allowed_roles or not set(allowed_roles).issubset(VALID_ROLES):
        raise ValueError("Invalid or missing organization roles")

    def role_checker(
        context: dict = Depends(get_organization_context),
    ) -> dict:
        if context["role"] not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient organization permissions",
            )

        return context

    return role_checker
