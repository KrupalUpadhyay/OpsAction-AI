from uuid import UUID
import pytest
from fastapi import HTTPException
from app.api.dependencies import require_permission

def test_health_check(api_client):
    response = api_client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

def test_authenticated_user(api_client):
    response = api_client.get("/api/v1/me")
    assert response.status_code == 200
    data = response.json()
    assert data["user_id"]
    assert data["email"]

def test_organization_creation(api_client, unique_org):
    response = api_client.post(
        "/api/v1/organizations",
        json=unique_org,
    )

    assert response.status_code == 201, response.text
    data = response.json()
    assert "organization_id" in data
    UUID(data["organization_id"])

def test_me_requires_authentication():
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as client:
        response = client.get("/api/v1/me")

    assert response.status_code == 401

def test_organization_list_is_scoped_to_user(api_client, unique_org):
    # Create an organization first.
    create_response = api_client.post(
        "/api/v1/organizations",
        json=unique_org,
    )

    assert create_response.status_code == 201
    created_id = create_response.json()["organization_id"]

    # Retrieve organizations belonging to this user.
    list_response = api_client.get("/api/v1/organizations")
    assert list_response.status_code == 200
    organizations = list_response.json()
    organization_ids = [org["id"] for org in organizations]

    assert created_id in organization_ids

def test_user_cannot_see_another_users_organization(
    api_client,
    second_api_client,
    unique_org,
):
    # User A creates an organization.
    create_response = api_client.post(
        "/api/v1/organizations",
        json=unique_org,
    )

    assert create_response.status_code == 201, create_response.text
    organization_id = create_response.json()["organization_id"]

    # User B attempts to list organizations.
    list_response = second_api_client.get("/api/v1/organizations")

    assert list_response.status_code == 200, list_response.text

    second_user_organization_ids = {
        org["id"] for org in list_response.json()
    }

    # User B must not see User A's organization.
    assert organization_id not in second_user_organization_ids

def test_organization_access_and_role_resolution(
    api_client,
    second_api_client,
    unique_org,
):
    # User A creates an organization.
    create_response = api_client.post(
        "/api/v1/organizations",
        json=unique_org,
    )
    assert create_response.status_code == 201, create_response.text

    organization_id = create_response.json()["organization_id"]

    # User A accesses the organization and gets the admin role.
    owner_response = api_client.get(
        f"/api/v1/organizations/{organization_id}"
    )
    assert owner_response.status_code == 200, owner_response.text
    assert owner_response.json()["role"] == "admin"

    # User B must not access User A's organization.
    other_response = second_api_client.get(
        f"/api/v1/organizations/{organization_id}"
    )
    assert other_response.status_code == 404

@pytest.mark.parametrize(
    "permission,role",
    [
        ("manage_members", "admin"),
        ("manage_members", "manager"),
        ("run_investigations", "analyst"),
        ("view_reports", "viewer"),
        ("manage_settings", "admin"),
    ],
)
def test_permission_allows_authorized_roles(permission, role):
    dependency = require_permission(permission)

    context = {
        "organization": {"id": "test-org"},
        "role": role,
    }

    assert dependency(context) == context


@pytest.mark.parametrize(
    "permission,role",
    [
        ("manage_members", "analyst"),
        ("manage_members", "viewer"),
        ("run_investigations", "viewer"),
        ("manage_settings", "manager"),
        ("manage_settings", "analyst"),
        ("manage_settings", "viewer"),
    ],
)
def test_permission_rejects_unauthorized_roles(permission, role):
    dependency = require_permission(permission)

    context = {
        "organization": {"id": "test-org"},
        "role": role,
    }

    with pytest.raises(HTTPException) as exc:
        dependency(context)

    assert exc.value.status_code == 403

def create_test_organization(api_client, unique_org):
    response = api_client.post(
        "/api/v1/organizations",
        json=unique_org,
    )
    assert response.status_code == 201, response.text
    return response.json()["organization_id"]


def add_test_member(api_client, organization_id, user_id, role):
    return api_client.post(
        f"/api/v1/organizations/{organization_id}/members",
        json={
            "user_id": user_id,
            "role": role,
        },
    )


def test_admin_can_add_member(
    api_client,
    second_api_client,
    unique_org,
):
    organization_id = create_test_organization(api_client, unique_org)
    second_user_id = second_api_client.get("/api/v1/me").json()["user_id"]

    response = add_test_member(
        api_client, organization_id, second_user_id, "analyst"
    )
    assert response.status_code == 204, response.text

    membership = second_api_client.get(
        f"/api/v1/organizations/{organization_id}"
    )
    assert membership.status_code == 200
    assert membership.json()["role"] == "analyst"


def test_analyst_cannot_add_member(
    api_client,
    second_api_client,
    unique_org,
):
    organization_id = create_test_organization(api_client, unique_org)
    second_user_id = second_api_client.get("/api/v1/me").json()["user_id"]

    add_response = add_test_member(
        api_client, organization_id, second_user_id, "analyst"
    )
    assert add_response.status_code == 204, add_response.text

    owner_id = api_client.get("/api/v1/me").json()["user_id"]

    response = add_test_member(
        second_api_client, organization_id, owner_id, "viewer"
    )
    assert response.status_code == 403


def test_manager_cannot_modify_admin_role(
    api_client,
    second_api_client,
    unique_org,
):
    organization_id = create_test_organization(api_client, unique_org)
    second_user_id = second_api_client.get("/api/v1/me").json()["user_id"]

    add_response = add_test_member(
        api_client, organization_id, second_user_id, "manager"
    )
    assert add_response.status_code == 204, add_response.text

    owner_id = api_client.get("/api/v1/me").json()["user_id"]

    response = second_api_client.patch(
        f"/api/v1/organizations/{organization_id}/members/{owner_id}",
        json={"role": "viewer"},
    )
    assert response.status_code == 403, response.text


def test_organization_cannot_lose_its_last_admin(
    api_client,
    unique_org,
):
    organization_id = create_test_organization(api_client, unique_org)
    owner_id = api_client.get("/api/v1/me").json()["user_id"]

    response = api_client.patch(
        f"/api/v1/organizations/{organization_id}/members/{owner_id}",
        json={"role": "viewer"},
    )

    assert response.status_code == 409, response.text

    # The original admin role must remain unchanged.
    detail = api_client.get(
        f"/api/v1/organizations/{organization_id}"
    )
    assert detail.status_code == 200
    assert detail.json()["role"] == "admin"


def test_admin_can_remove_member(
    api_client,
    second_api_client,
    unique_org,
):
    organization_id = create_test_organization(api_client, unique_org)
    second_user_id = second_api_client.get("/api/v1/me").json()["user_id"]

    add_response = add_test_member(
        api_client, organization_id, second_user_id, "viewer"
    )
    assert add_response.status_code == 204, add_response.text

    response = api_client.delete(
        f"/api/v1/organizations/{organization_id}/members/{second_user_id}"
    )
    assert response.status_code == 204, response.text

    # Removed member must lose access.
    access_response = second_api_client.get(
        f"/api/v1/organizations/{organization_id}"
    )
    assert access_response.status_code == 404


def test_report_review_versions_and_pdf_are_persisted(api_client, unique_org):
    organization_id = create_test_organization(api_client, unique_org)
    dataset_response = api_client.post(
        f"/api/v1/organizations/{organization_id}/datasets/demo"
    )
    assert dataset_response.status_code == 201, dataset_response.text
    dataset_id = dataset_response.json()["id"]

    investigation = api_client.post(
        f"/api/v1/organizations/{organization_id}/investigations",
        json={
            "question": "What changed in net revenue?",
        },
    )
    assert investigation.status_code == 201, investigation.text
    started = investigation.json()
    assert started["review_required"] is True
    report_id = started["report_id"]

    initial_versions = api_client.get(
        f"/api/v1/organizations/{organization_id}/reports/{report_id}/versions"
    )
    assert initial_versions.status_code == 200, initial_versions.text
    assert [version["status"] for version in initial_versions.json()] == ["draft"]

    review = api_client.post(
        f"/api/v1/organizations/{organization_id}/investigations/"
        f"{started['investigation_id']}/review",
        json={"approved": True},
    )
    assert review.status_code == 200, review.text
    assert review.json()["status"] == "complete"

    versions = api_client.get(
        f"/api/v1/organizations/{organization_id}/reports/{report_id}/versions"
    )
    assert versions.status_code == 200, versions.text
    assert [version["status"] for version in versions.json()] == ["draft", "final"]

    exported = api_client.get(
        f"/api/v1/organizations/{organization_id}/reports/{report_id}/pdf"
    )
    assert exported.status_code == 200, exported.text
    assert exported.headers["content-type"] == "application/pdf"
    assert exported.content.startswith(b"%PDF-")


def test_action_approval_execution_is_idempotent_and_audited(api_client, unique_org):
    organization_id = create_test_organization(api_client, unique_org)
    dataset = api_client.post(
        f"/api/v1/organizations/{organization_id}/datasets/demo"
    )
    assert dataset.status_code == 201, dataset.text

    action_response = api_client.post(
        f"/api/v1/organizations/{organization_id}/actions",
        json={
            "action_type": "create_follow_up_task",
            "title": "Review October product mix",
            "description": "Check category-level sales before the next inventory order.",
        },
    )
    assert action_response.status_code == 201, action_response.text
    action = action_response.json()
    action_id = action["id"]
    assert action["status"] == "pending_approval"

    early_execution = api_client.post(
        f"/api/v1/organizations/{organization_id}/actions/{action_id}/execute"
    )
    assert early_execution.status_code == 409

    approval = api_client.post(
        f"/api/v1/organizations/{organization_id}/actions/{action_id}/decision",
        json={"approved": True},
    )
    assert approval.status_code == 200, approval.text
    assert approval.json()["status"] == "approved"

    first_execution = api_client.post(
        f"/api/v1/organizations/{organization_id}/actions/{action_id}/execute"
    )
    retry_execution = api_client.post(
        f"/api/v1/organizations/{organization_id}/actions/{action_id}/execute"
    )
    assert first_execution.status_code == 200, first_execution.text
    assert retry_execution.status_code == 200, retry_execution.text
    assert retry_execution.json()["id"] == first_execution.json()["id"]
    assert retry_execution.json()["task_id"] == first_execution.json()["task_id"]

    executions = api_client.get(
        f"/api/v1/organizations/{organization_id}/actions/{action_id}/executions"
    )
    tasks = api_client.get(f"/api/v1/organizations/{organization_id}/tasks")
    audit = api_client.get(f"/api/v1/organizations/{organization_id}/audit-events")
    assert executions.status_code == tasks.status_code == audit.status_code == 200
    assert len(executions.json()) == 1
    assert len([task for task in tasks.json() if task["action_request_id"] == action_id]) == 1
    event_types = {event["event_type"] for event in audit.json()}
    assert {"action.requested", "action.approved", "action.completed", "action.execution_recorded"}.issubset(event_types)

    monitoring = api_client.post(
        f"/api/v1/organizations/{organization_id}/monitoring/revenue",
        json={
            "dataset_id": dataset.json()["id"],
            "baseline_month": "2025-09",
            "comparison_month": "2025-10",
            "action_id": action_id,
        },
    )
    assert monitoring.status_code == 201, monitoring.text
    assert monitoring.json()["trend"] == "decreased"
    assert monitoring.json()["action_request_id"] == action_id

    history = api_client.get(
        f"/api/v1/organizations/{organization_id}/monitoring/revenue"
    )
    assert history.status_code == 200
    assert any(run["id"] == monitoring.json()["id"] for run in history.json())


def test_rejected_action_cannot_be_executed(api_client, unique_org):
    organization_id = create_test_organization(api_client, unique_org)
    action = api_client.post(
        f"/api/v1/organizations/{organization_id}/actions",
        json={
            "title": "Do not run",
            "description": "This action should remain rejected.",
        },
    )
    assert action.status_code == 201, action.text
    action_id = action.json()["id"]

    rejected = api_client.post(
        f"/api/v1/organizations/{organization_id}/actions/{action_id}/decision",
        json={"approved": False},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"

    execution = api_client.post(
        f"/api/v1/organizations/{organization_id}/actions/{action_id}/execute"
    )
    assert execution.status_code == 409


def test_viewer_cannot_request_or_approve_actions(
    api_client, second_api_client, unique_org
):
    organization_id = create_test_organization(api_client, unique_org)
    second_user_id = second_api_client.get("/api/v1/me").json()["user_id"]
    added = add_test_member(api_client, organization_id, second_user_id, "viewer")
    assert added.status_code == 204

    action = api_client.post(
        f"/api/v1/organizations/{organization_id}/actions",
        json={"title": "Manager check", "description": "Check a report finding."},
    )
    assert action.status_code == 201
    action_id = action.json()["id"]

    viewer_request = second_api_client.post(
        f"/api/v1/organizations/{organization_id}/actions",
        json={"title": "Viewer action", "description": "Must be denied."},
    )
    viewer_decision = second_api_client.post(
        f"/api/v1/organizations/{organization_id}/actions/{action_id}/decision",
        json={"approved": True},
    )
    assert viewer_request.status_code == 403
    assert viewer_decision.status_code == 403
