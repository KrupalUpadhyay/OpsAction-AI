"""Read-only MCP tools for allowlisted tenant PostgreSQL connections."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from mcp.server import MCPServer

from app.data.connections import list_postgres_tables, read_postgres_table
from app.mcp.auth import authorize_organization, load_authorized_postgres_connection

server = MCPServer(
    "OpsAction Database",
    version="0.1.0",
    instructions="List tables and read a small sample from an explicitly connected, allowlisted PostgreSQL database. No write or arbitrary SQL tools are available.",
)


def _json_safe(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, bytes):
        return "[binary value omitted]"
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


@server.tool()
def list_connected_postgres_tables(
    organization_id: str,
    connection_id: str,
) -> list[str]:
    """List public tables in a verified, tenant-authorized PostgreSQL source."""
    client, organization_id, role = authorize_organization(organization_id)
    if role == "viewer":
        raise ValueError("This role cannot inspect connected database tables")
    connection = load_authorized_postgres_connection(client, organization_id, connection_id)
    return list_postgres_tables(connection, connection["allowed_tables"])


@server.tool()
def read_connected_postgres_table(
    organization_id: str,
    connection_id: str,
    table_name: str,
    limit: int = 25,
) -> dict:
    """Read at most 100 rows from a named table; SQL is read-only and time-limited."""
    client, organization_id, role = authorize_organization(organization_id)
    if role == "viewer":
        raise ValueError("This role cannot read connected database tables")
    connection = load_authorized_postgres_connection(client, organization_id, connection_id)
    result = read_postgres_table(
        connection,
        table_name,
        allowed_tables=connection["allowed_tables"],
        limit=limit,
    )
    return _json_safe(result)


if __name__ == "__main__":
    server.run(transport="stdio")
