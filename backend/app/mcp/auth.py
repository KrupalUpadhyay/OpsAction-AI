"""Shared authorization boundary for MCP tools."""

from __future__ import annotations

import os
from uuid import UUID

from fastapi import HTTPException
from supabase import Client

from app.core.security import verify_access_token
from app.core.supabase import get_secret_store_client, get_user_supabase_client
from app.core.vault import decrypt_secret
from app.data.connections import ensure_allowed_postgres_host

VIEW_ROLES = {"admin", "manager", "analyst", "viewer"}


def authorize_organization(organization_id: str) -> tuple[Client, str, str]:
    """Verify the host-provided user token and resolve a current membership."""
    token = os.environ.get("OPS_ACTION_ACCESS_TOKEN", "")
    if not token:
        raise ValueError("MCP server has no authenticated user session")
    try:
        organization_uuid = str(UUID(organization_id))
        user = verify_access_token(token)
        client = get_user_supabase_client(token)
        membership = (
            client.table("organization_memberships")
            .select("role")
            .eq("organization_id", organization_uuid)
            .eq("user_id", user["sub"])
            .limit(1)
            .execute()
            .data
        )
    except Exception as exc:
        raise ValueError("Could not authorize access to this organization") from exc

    if not membership or membership[0]["role"] not in VIEW_ROLES:
        raise ValueError("Organization access denied")
    return client, organization_uuid, membership[0]["role"]


def load_authorized_postgres_connection(
    client: Client,
    organization_id: str,
    connection_id: str,
) -> dict:
    """Load a connection secret only after the user's RLS-scoped lookup."""
    visible = (
        client.table("data_connections")
        .select("id, status, allowed_tables")
        .eq("organization_id", organization_id)
        .eq("id", connection_id)
        .limit(1)
        .execute()
        .data
    )
    if not visible:
        raise ValueError("Database connection not found")
    if visible[0]["status"] != "verified":
        raise ValueError("Database connection is not verified")

    secret = (
        get_secret_store_client()
        .table("data_connections")
        .select("host, port, database_name, username, encrypted_password, sslmode")
        .eq("organization_id", organization_id)
        .eq("id", connection_id)
        .limit(1)
        .execute()
        .data
    )
    if not secret:
        raise ValueError("Database connection not found")
    connection = dict(secret[0])
    connection["password"] = decrypt_secret(connection.pop("encrypted_password"))
    connection["allowed_tables"] = visible[0]["allowed_tables"]
    ensure_allowed_postgres_host(connection["host"])
    return connection
