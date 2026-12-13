"""Approval-gated communication draft tools. This server never sends messages."""

from __future__ import annotations

import re
from typing import Literal
from pydantic import BaseModel, Field
from mcp.server import MCPServer

from app.mcp.auth import authorize_organization

server = MCPServer(
    "OpsAction Communications",
    version="0.1.0",
    instructions="Save notification drafts for later human approval; no delivery tool is available.",
)


class CommunicationDraft(BaseModel):
    draft_id: str
    status: str
    channel: str
    recipient_count: int


@server.tool(structured_output=True)
def create_communication_draft(
    organization_id: str,
    channel: Literal["email", "slack"],
    recipients: list[str] = Field(min_length=1, max_length=20),
    subject: str = Field(min_length=1, max_length=200),
    body: str = Field(min_length=1, max_length=10000),
    report_id: str | None = None,
) -> CommunicationDraft:
    """Save a message draft in pending_approval state; does not send it."""
    normalized_recipients = [recipient.strip() for recipient in recipients]
    if any(not recipient or len(recipient) > 254 for recipient in normalized_recipients):
        raise ValueError("Each recipient must be between 1 and 254 characters")
    if channel == "email":
        for recipient in normalized_recipients:
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", recipient):
                raise ValueError("Email recipients must be valid email addresses")
    subject = subject.strip()
    body = body.strip()
    if not subject or not body:
        raise ValueError("Subject and body cannot be blank")
    client, organization_id, role = authorize_organization(organization_id)
    if role == "viewer":
        raise ValueError("Viewers cannot create communication drafts")
    payload = {
        "organization_id": organization_id,
        "channel": channel,
        "recipients": normalized_recipients,
        "subject": subject,
        "body": body,
        "status": "pending_approval",
    }
    if report_id:
        payload["report_id"] = report_id
    result = (
        client.table("communication_drafts")
        .insert(payload)
        .select("id, status, channel, recipients")
        .single()
        .execute()
    )
    return CommunicationDraft(
        draft_id=str(result.data["id"]),
        status=result.data["status"],
        channel=result.data["channel"],
        recipient_count=len(result.data["recipients"]),
    )


if __name__ == "__main__":
    server.run(transport="stdio")
