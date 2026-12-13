from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
import logging
from pydantic import BaseModel, Field
from uuid import UUID, uuid4
from supabase import Client
from app.api.dependencies import (
    get_current_user,
    get_current_user_supabase,
    get_organization_context,
    require_permission,
    require_roles,
)
from app.schemas.organization import (
    OrganizationCreate,
    OrganizationResponse,
    OrganizationListItem,
    OrganizationDetail,
    OrganizationMemberCreate,
    OrganizationMemberRoleUpdate,
    OrganizationMemberResponse,
    PostgresConnectionCreate,
)
from app.analytics.kpis import get_retail_kpis
from app.core.config import settings
from app.core.supabase import get_secret_store_client
from app.core.vault import decrypt_secret, encrypt_secret
from app.data.ingestion import MAX_FILE_SIZE_BYTES
from app.data.documents import MAX_DOCUMENT_BYTES
from app.data.service import (
    import_document,
    reconcile_dataset_metadata,
    import_retail_dataset,
    seed_retail_demo_dataset,
)
from app.data.connections import (
    DatabaseConnectionError,
    ensure_allowed_postgres_host,
    list_postgres_tables,
    test_postgres_connection,
)
from app.agent.graph import invoke_investigation, resume_investigation
from app.reports.pdf import render_report_pdf
from app.reports.schemas import ReportContract
from app.actions.schemas import (
    ActionDecision,
    ActionRequestCreate,
    RevenueMonitoringCreate,
)
from app.observability.langfuse import observation

router = APIRouter()
logger = logging.getLogger(__name__)


class InvestigationCreate(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class InvestigationReview(BaseModel):
    approved: bool


def _raise_action_rpc_error(exc: Exception) -> None:
    message = str(exc).lower()
    if "not found" in message:
        status_code = 404
        detail = "Action request not found"
    elif "permission" in message or "authenticated" in message:
        status_code = 403
        detail = "Insufficient organization permissions"
    elif any(term in message for term in ("pending", "approved", "already executed", "idempotency")):
        status_code = 409
        detail = "Action request is not in a valid state for this operation"
    else:
        status_code = 500
        detail = "Action operation failed"
    raise HTTPException(status_code=status_code, detail=detail) from exc


def _investigation_response(state: dict, investigation_id: str) -> dict:
    return {
        "investigation_id": investigation_id,
        "status": state.get("status", "unknown"),
        "report": state.get("report"),
        "report_id": (state.get("report") or {}).get("report_id"),
        "review_required": state.get("status") == "awaiting_review",
    }

def execute_membership_rpc(client: Client, function_name: str, params: dict):
    try:
        return client.rpc(function_name, params).execute()
    except Exception as exc:
        message = str(exc).lower()

        if "insufficient permissions" in message:
            code = 403
        elif "not found" in message:
            code = 404
        elif "already exists" in message or "duplicate key" in message:
            code = 409
        elif "must retain at least one admin" in message:
            code = 409
        elif "invalid role" in message:
            code = 422
        elif "managers cannot" in message:
            code = 403
        else:
            raise HTTPException(
                status_code=500,
                detail="Membership operation failed",
            ) from exc

        raise HTTPException(
            status_code=code,
            detail=str(exc),
        ) from exc

@router.post(
    "/organizations",
    response_model=OrganizationResponse,
    status_code=201,
)
def create_organization(
    payload: OrganizationCreate,
    client: Client = Depends(get_current_user_supabase),
):
    response = client.rpc(
        "create_organization",
        {
            "p_name": payload.name,
            "p_slug": payload.slug,
        },
    ).execute()

    return {
        "organization_id": str(response.data),
    }

@router.get("/health")
async def health_check():
    return {
        "status" : "healthy",
        "application" : "OpsAction AI"
    }

@router.get("/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    return {
        "user_id": current_user["sub"],
        "email": current_user.get("email"),
    }

@router.get(
    "/organizations",
    response_model=list[OrganizationListItem],
)
def list_organizations(
    client: Client=Depends(get_current_user_supabase),
):
    response = (
        client.table("organizations").select("id, name, slug, created_at").order("created_at", desc=True).execute()
    )

    return response.data

@router.get(
    "/organizations/{organization_id}",
    response_model=OrganizationDetail,
)
def get_organization(
    context: dict = Depends(get_organization_context),
):
    return {
        **context["organization"],
        "role": context["role"],
    }

@router.get(
    "/organizations/{organization_id}/members",
    response_model=list[OrganizationMemberResponse],
)
def list_organization_members(
    organization_id: str,
    context: dict = Depends(require_permission("view_organization")),
    client: Client = Depends(get_current_user_supabase),
):
    response = (
        client.table("organization_memberships")
        .select("organization_id, user_id, role, created_at")
        .eq("organization_id", organization_id)
        .order("created_at")
        .execute()
    )
    return response.data

@router.post(
    "/organizations/{organization_id}/members",
    status_code=204,
)
def add_organization_member(
    organization_id: str,
    payload: OrganizationMemberCreate,
    context: dict = Depends(require_permission("manage_members")),
    client: Client = Depends(get_current_user_supabase),
):
    execute_membership_rpc(
        client,
        "add_organization_member",
        {
            "p_org_id": organization_id,
            "p_user_id": str(payload.user_id),
            "p_role": payload.role,
        },
    )

@router.patch(
    "/organizations/{organization_id}/members/{user_id}",
    status_code=204,
)
def update_organization_member(
    organization_id: str,
    user_id: str,
    payload: OrganizationMemberRoleUpdate,
    context: dict = Depends(require_permission("manage_members")),
    client: Client = Depends(get_current_user_supabase),
):
    execute_membership_rpc(
        client,
        "update_organization_member_role",
        {
            "p_org_id": organization_id,
            "p_user_id": user_id,
            "p_new_role": payload.role,
        },
    )

@router.delete(
    "/organizations/{organization_id}/members/{user_id}",
    status_code=204,
)
def remove_organization_member(
    organization_id: str,
    user_id: str,
    context: dict = Depends(require_permission("manage_members")),
    client: Client = Depends(get_current_user_supabase),
):
    execute_membership_rpc(    
        client,
        "remove_organization_member",
        {
            "p_org_id": organization_id,
            "p_user_id": user_id,
        },
    )


@router.get(
    "/organizations/{organization_id}/datasets",
    dependencies=[Depends(require_permission("view_organization"))],
)
def list_datasets(
    organization_id: str,
    client: Client = Depends(get_current_user_supabase),
):
    response = (
        client.table("datasets")
        .select(
            "id, organization_id, name, source_filename, source_type, "
            "row_count, validation_summary, status, created_by, created_at, updated_at"
        )
        .eq("organization_id", organization_id)
        .order("created_at", desc=True)
        .execute()
    )
    return response.data


@router.post(
    "/organizations/{organization_id}/datasets",
    status_code=201,
)
async def upload_dataset(
    organization_id: str,
    name: str = Form(min_length=1, max_length=120),
    file: UploadFile = File(...),
    context: dict = Depends(require_permission("manage_data")),
    client: Client = Depends(get_current_user_supabase),
    current_user: dict = Depends(get_current_user),
):
    content = await file.read(MAX_FILE_SIZE_BYTES + 1)
    await file.close()
    if len(content) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds the 25 MB upload limit")

    filename = file.filename or ""
    try:
        return import_retail_dataset(
            client=client,
            organization_id=context["organization"]["id"],
            user_id=current_user["sub"],
            file_content=content,
            filename=filename,
            dataset_name=name,
            warehouse_dir=settings.WAREHOUSE_DIR,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Dataset import failed") from exc


@router.post(
    "/organizations/{organization_id}/datasets/demo",
    status_code=201,
)
def create_demo_dataset(
    organization_id: str,
    context: dict = Depends(require_permission("manage_data")),
    client: Client = Depends(get_current_user_supabase),
    current_user: dict = Depends(get_current_user),
):
    try:
        return seed_retail_demo_dataset(
            client=client,
            organization_id=context["organization"]["id"],
            user_id=current_user["sub"],
            warehouse_dir=settings.WAREHOUSE_DIR,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Demo dataset creation failed") from exc


@router.post(
    "/organizations/{organization_id}/datasets/{dataset_id}/reconcile",
)
def reconcile_dataset(
    organization_id: str,
    dataset_id: str,
    context: dict = Depends(require_permission("manage_integrations")),
    client: Client = Depends(get_current_user_supabase),
):
    try:
        return reconcile_dataset_metadata(
            client=client,
            organization_id=context["organization"]["id"],
            dataset_id=dataset_id,
            warehouse_dir=settings.WAREHOUSE_DIR,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get(
    "/organizations/{organization_id}/datasets/{dataset_id}/kpis",
)
def dataset_kpis(
    organization_id: str,
    dataset_id: str,
    context: dict = Depends(require_permission("view_reports")),
    client: Client = Depends(get_current_user_supabase),
):
    metadata = (
        client.table("datasets")
        .select("id, status")
        .eq("id", dataset_id)
        .eq("organization_id", context["organization"]["id"])
        .limit(1)
        .execute()
        .data
    )
    if not metadata:
        raise HTTPException(status_code=404, detail="Dataset not found")
    if metadata[0]["status"] != "ready":
        raise HTTPException(status_code=409, detail="Dataset is not ready for analysis")

    try:
        return get_retail_kpis(
            organization_id=context["organization"]["id"],
            dataset_id=dataset_id,
            warehouse_dir=settings.WAREHOUSE_DIR,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/organizations/{organization_id}/investigations", status_code=201)
def start_investigation(
    organization_id: str,
    payload: InvestigationCreate,
    request: Request,
    context: dict = Depends(require_permission("run_investigations")),
    client: Client = Depends(get_current_user_supabase),
):
    org_id = context["organization"]["id"]
    datasets = (
        client.table("datasets")
        .select("id, name, row_count, status")
        .eq("organization_id", org_id)
        .eq("status", "ready")
        .order("created_at", desc=True)
        .limit(50)
        .execute()
        .data
    )
    if not datasets:
        raise HTTPException(status_code=409, detail="Add at least one ready dataset before starting an investigation")
    investigation_id = str(uuid4())
    thread_id = f"{org_id}:{investigation_id}"
    authorization = request.headers.get("authorization", "")
    access_token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    try:
        state = invoke_investigation(
            {
                "organization_id": org_id,
                # The model sees only ready tenant datasets. MCP tool wrappers enforce this same allow-list.
                "datasets": [
                    {"id": row["id"], "name": row["name"], "row_count": str(row.get("row_count", "unknown"))}
                    for row in datasets
                ],
                "report_id": str(uuid4()),
                "question": payload.question,
            },
            thread_id,
            access_token=access_token,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Investigation execution failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Investigation failed") from exc
    try:
        report = ReportContract.model_validate(state["report"])
        stored_report = report.model_dump(mode="json")
        # Keep the checkpoint key with the report so authorized reviewers can resume it.
        stored_report["investigation_id"] = investigation_id
        client.table("investigation_reports").insert(
            {
                "id": str(report.report_id),
                "organization_id": org_id,
                "dataset_id": str(report.dataset_id),
                "title": report.title,
                "report": stored_report,
                "status": report.status,
            }
        ).execute()
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Investigation report could not be saved") from exc
    return _investigation_response(state, investigation_id)


@router.post("/organizations/{organization_id}/investigations/{investigation_id}/review")
def review_investigation(
    organization_id: str,
    investigation_id: UUID,
    payload: InvestigationReview,
    context: dict = Depends(require_roles("admin", "manager")),
    client: Client = Depends(get_current_user_supabase),
):
    org_id = context["organization"]["id"]
    try:
        state = resume_investigation(f"{org_id}:{investigation_id}", payload.approved)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Investigation checkpoint not found") from exc
    try:
        report = ReportContract.model_validate(state["report"])
        stored_report = report.model_dump(mode="json")
        stored_report["investigation_id"] = str(investigation_id)
        updated = (
            client.table("investigation_reports")
            .update({
                "report": stored_report,
                "status": report.status,
            })
            .eq("organization_id", org_id)
            .eq("id", str(report.report_id))
            .select("id")
            .execute()
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Report review could not be saved") from exc
    if not updated.data:
        raise HTTPException(status_code=404, detail="Report not found")
    return _investigation_response(state, str(investigation_id))


@router.get("/organizations/{organization_id}/reports")
def list_investigation_reports(
    organization_id: str,
    context: dict = Depends(require_permission("view_reports")),
    client: Client = Depends(get_current_user_supabase),
):
    return (
        client.table("investigation_reports")
        .select("id, organization_id, dataset_id, title, report, status, created_by, created_at")
        .eq("organization_id", context["organization"]["id"])
        .order("created_at", desc=True)
        .execute()
        .data
    )


@router.get("/organizations/{organization_id}/reports/{report_id}")
def get_investigation_report(
    organization_id: str,
    report_id: UUID,
    context: dict = Depends(require_permission("view_reports")),
    client: Client = Depends(get_current_user_supabase),
):
    rows = (
        client.table("investigation_reports")
        .select("id, organization_id, dataset_id, title, report, status, created_by, created_at")
        .eq("organization_id", context["organization"]["id"])
        .eq("id", str(report_id))
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Report not found")
    return rows[0]


@router.get("/organizations/{organization_id}/reports/{report_id}/versions")
def list_investigation_report_versions(
    organization_id: str,
    report_id: UUID,
    context: dict = Depends(require_permission("view_reports")),
    client: Client = Depends(get_current_user_supabase),
):
    return (
        client.table("investigation_report_versions")
        .select("id, organization_id, report_id, version_number, report, status, changed_by, created_at")
        .eq("organization_id", context["organization"]["id"])
        .eq("report_id", str(report_id))
        .order("version_number")
        .limit(100)
        .execute()
        .data
    )


@router.get("/organizations/{organization_id}/reports/{report_id}/pdf")
def export_investigation_report_pdf(
    organization_id: str,
    report_id: UUID,
    context: dict = Depends(require_permission("view_reports")),
    client: Client = Depends(get_current_user_supabase),
):
    rows = (
        client.table("investigation_reports")
        .select("report")
        .eq("organization_id", context["organization"]["id"])
        .eq("id", str(report_id))
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Report not found")
    try:
        report = ReportContract.model_validate(rows[0]["report"])
        contents = render_report_pdf(report)
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Report could not be exported") from exc
    return Response(
        content=contents,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="opsaction-report-{report_id}.pdf"'},
    )


@router.post(
    "/organizations/{organization_id}/documents",
    status_code=201,
)
async def upload_document(
    organization_id: str,
    name: str = Form(min_length=1, max_length=120),
    file: UploadFile = File(...),
    context: dict = Depends(require_permission("manage_data")),
    client: Client = Depends(get_current_user_supabase),
    current_user: dict = Depends(get_current_user),
):
    content = await file.read(MAX_DOCUMENT_BYTES + 1)
    await file.close()
    if len(content) > MAX_DOCUMENT_BYTES:
        raise HTTPException(status_code=413, detail="Document exceeds the 20 MB upload limit")
    try:
        return import_document(
            client=client,
            organization_id=context["organization"]["id"],
            user_id=current_user["sub"],
            file_content=content,
            filename=file.filename or "",
            document_name=name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Document ingestion failed") from exc


@router.get(
    "/organizations/{organization_id}/documents",
    dependencies=[Depends(require_permission("view_documents"))],
)
def list_documents(
    organization_id: str,
    client: Client = Depends(get_current_user_supabase),
):
    return (
        client.table("documents")
        .select("id, organization_id, name, source_filename, file_type, page_count, character_count, status, created_by, created_at")
        .eq("organization_id", organization_id)
        .order("created_at", desc=True)
        .execute()
        .data
    )


@router.get(
    "/organizations/{organization_id}/documents/{document_id}",
    dependencies=[Depends(require_permission("view_documents"))],
)
def get_document(
    organization_id: str,
    document_id: str,
    client: Client = Depends(get_current_user_supabase),
):
    result = (
        client.table("documents")
        .select("id, organization_id, name, source_filename, file_type, extracted_text, page_count, character_count, status, created_at")
        .eq("organization_id", organization_id)
        .eq("id", document_id)
        .limit(1)
        .execute()
    )
    if not result.data:
        raise HTTPException(status_code=404, detail="Document not found")
    return result.data[0]


@router.get(
    "/organizations/{organization_id}/connections",
    dependencies=[Depends(require_permission("manage_integrations"))],
)
def list_data_connections(
    organization_id: str,
    client: Client = Depends(get_current_user_supabase),
):
    return (
        client.table("data_connections")
        .select("id, organization_id, name, host, port, database_name, username, allowed_tables, sslmode, status, created_by, created_at, updated_at")
        .eq("organization_id", organization_id)
        .order("created_at", desc=True)
        .execute()
        .data
    )


@router.post(
    "/organizations/{organization_id}/connections",
    status_code=201,
)
def create_data_connection(
    organization_id: str,
    payload: PostgresConnectionCreate,
    context: dict = Depends(require_permission("manage_integrations")),
    current_user: dict = Depends(get_current_user),
    client: Client = Depends(get_current_user_supabase),
):
    if not settings.SUPABASE_SECRET_KEY:
        raise HTTPException(status_code=503, detail="Secure connection retrieval is not configured")

    try:
        host = ensure_allowed_postgres_host(payload.host)
        connection = {
            "host": host,
            "port": payload.port,
            "database_name": payload.database_name,
            "username": payload.username,
            "password": payload.password.get_secret_value(),
            "sslmode": payload.sslmode,
        }
        test_postgres_connection(connection)
        available_tables = set(list_postgres_tables(connection))
        if not set(payload.allowed_tables).issubset(available_tables):
            raise ValueError("Every allowed table must exist in the connected public schema")
        insert_result = (
            client.table("data_connections")
            .insert(
                {
                    "organization_id": context["organization"]["id"],
                    "name": payload.name.strip(),
                    "host": host,
                    "port": payload.port,
                    "database_name": payload.database_name,
                    "username": payload.username,
                    "encrypted_password": encrypt_secret(connection["password"]),
                    "allowed_tables": payload.allowed_tables,
                    "sslmode": payload.sslmode,
                    "status": "verified",
                    "created_by": current_user["sub"],
                }
            )
            .select("id, organization_id, name, host, port, database_name, username, allowed_tables, sslmode, status, created_at")
            .execute()
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DatabaseConnectionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Database connection could not be saved") from exc

    if not insert_result.data:
        raise HTTPException(status_code=500, detail="Database connection could not be saved")
    return insert_result.data[0]


@router.post(
    "/organizations/{organization_id}/connections/{connection_id}/test",
)
def test_saved_data_connection(
    organization_id: str,
    connection_id: str,
    context: dict = Depends(require_permission("manage_integrations")),
    client: Client = Depends(get_current_user_supabase),
):
    organization_id = context["organization"]["id"]
    visible = (
        client.table("data_connections")
        .select("id, allowed_tables")
        .eq("organization_id", organization_id)
        .eq("id", connection_id)
        .limit(1)
        .execute()
        .data
    )
    if not visible:
        raise HTTPException(status_code=404, detail="Database connection not found")
    stored = (
        get_secret_store_client()
        .table("data_connections")
        .select("host, port, database_name, username, encrypted_password, sslmode")
        .eq("organization_id", organization_id)
        .eq("id", connection_id)
        .limit(1)
        .execute()
        .data
    )
    if not stored:
        raise HTTPException(status_code=404, detail="Database connection not found")

    connection = dict(stored[0])
    connection["password"] = decrypt_secret(connection.pop("encrypted_password"))
    connection["allowed_tables"] = visible[0]["allowed_tables"]
    try:
        test_postgres_connection(connection)
    except DatabaseConnectionError as exc:
        client.table("data_connections").update({"status": "failed"}).eq(
            "id", connection_id
        ).eq("organization_id", organization_id).execute()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Database host is no longer allowed") from exc

    client.table("data_connections").update({"status": "verified"}).eq(
        "id", connection_id
    ).eq("organization_id", organization_id).execute()
    return {"id": connection_id, "status": "verified"}


@router.post("/organizations/{organization_id}/actions", status_code=201)
def create_action_request(
    organization_id: str,
    payload: ActionRequestCreate,
    context: dict = Depends(require_permission("manage_actions")),
    current_user: dict = Depends(get_current_user),
    client: Client = Depends(get_current_user_supabase),
):
    org_id = context["organization"]["id"]
    if payload.report_id:
        report = (
            client.table("investigation_reports")
            .select("id")
            .eq("organization_id", org_id)
            .eq("id", str(payload.report_id))
            .limit(1)
            .execute()
            .data
        )
        if not report:
            raise HTTPException(status_code=404, detail="Report not found")

    result = (
        client.table("action_requests")
        .insert({
            "organization_id": org_id,
            "report_id": str(payload.report_id) if payload.report_id else None,
            "action_type": payload.action_type,
            "title": payload.title,
            "description": payload.description,
            "requested_by": current_user["sub"],
        })
        .select("id, organization_id, report_id, action_type, title, description, status, requested_by, decided_by, decided_at, created_at, updated_at")
        .execute()
    )
    if not result.data:
        raise HTTPException(status_code=500, detail="Action request could not be saved")
    return result.data[0]


@router.get("/organizations/{organization_id}/actions")
def list_action_requests(
    organization_id: str,
    context: dict = Depends(require_permission("view_reports")),
    client: Client = Depends(get_current_user_supabase),
):
    return (
        client.table("action_requests")
        .select("id, organization_id, report_id, action_type, title, description, status, requested_by, decided_by, decided_at, created_at, updated_at")
        .eq("organization_id", context["organization"]["id"])
        .order("created_at", desc=True)
        .limit(100)
        .execute()
        .data
    )


@router.post("/organizations/{organization_id}/actions/{action_id}/decision")
def decide_action_request(
    organization_id: str,
    action_id: UUID,
    payload: ActionDecision,
    context: dict = Depends(require_roles("admin", "manager")),
    client: Client = Depends(get_current_user_supabase),
):
    org_id = context["organization"]["id"]
    try:
        with observation(
            "action.approval_decision",
            input={"decision": "approved" if payload.approved else "rejected"},
            metadata={"action_type": "create_follow_up_task"},
        ) as span:
            result = client.rpc("decide_action_request", {
                "p_organization_id": org_id,
                "p_action_id": str(action_id),
                "p_approved": payload.approved,
            }).execute()
            if span:
                span.update(output={"decision": "approved" if payload.approved else "rejected"})
    except Exception as exc:
        _raise_action_rpc_error(exc)
    return result.data


@router.post("/organizations/{organization_id}/actions/{action_id}/execute")
def execute_approved_action(
    organization_id: str,
    action_id: UUID,
    context: dict = Depends(require_roles("admin", "manager")),
    client: Client = Depends(get_current_user_supabase),
):
    org_id = context["organization"]["id"]
    # The server-derived key makes retries of this action return the same execution.
    idempotency_key = f"action:{org_id}:{action_id}"
    try:
        with observation(
            "action.execute",
            input={"action_type": "create_follow_up_task"},
        ) as span:
            result = client.rpc("execute_approved_action", {
                "p_organization_id": org_id,
                "p_action_id": str(action_id),
                "p_idempotency_key": idempotency_key,
            }).execute()
            if span:
                status_value = result.data.get("status") if isinstance(result.data, dict) else "completed"
                span.update(output={"status": status_value})
    except Exception as exc:
        _raise_action_rpc_error(exc)
    return result.data


@router.get("/organizations/{organization_id}/actions/{action_id}/executions")
def list_action_executions(
    organization_id: str,
    action_id: UUID,
    context: dict = Depends(require_permission("view_reports")),
    client: Client = Depends(get_current_user_supabase),
):
    return (
        client.table("action_executions")
        .select("id, organization_id, action_request_id, task_id, status, result, executed_by, created_at")
        .eq("organization_id", context["organization"]["id"])
        .eq("action_request_id", str(action_id))
        .order("created_at", desc=True)
        .execute()
        .data
    )


@router.get("/organizations/{organization_id}/tasks")
def list_follow_up_tasks(
    organization_id: str,
    context: dict = Depends(require_permission("view_reports")),
    client: Client = Depends(get_current_user_supabase),
):
    return (
        client.table("follow_up_tasks")
        .select("id, organization_id, action_request_id, title, description, status, created_by, created_at")
        .eq("organization_id", context["organization"]["id"])
        .order("created_at", desc=True)
        .limit(100)
        .execute()
        .data
    )


@router.get("/organizations/{organization_id}/audit-events")
def list_audit_events(
    organization_id: str,
    context: dict = Depends(require_permission("view_reports")),
    client: Client = Depends(get_current_user_supabase),
):
    return (
        client.table("audit_events")
        .select("id, organization_id, actor_id, entity_type, entity_id, event_type, details, occurred_at")
        .eq("organization_id", context["organization"]["id"])
        .order("occurred_at", desc=True)
        .limit(200)
        .execute()
        .data
    )


@router.post("/organizations/{organization_id}/monitoring/revenue", status_code=201)
def record_revenue_monitoring_run(
    organization_id: str,
    payload: RevenueMonitoringCreate,
    context: dict = Depends(require_permission("run_investigations")),
    current_user: dict = Depends(get_current_user),
    client: Client = Depends(get_current_user_supabase),
):
    org_id = context["organization"]["id"]
    dataset = (
        client.table("datasets")
        .select("id, status")
        .eq("organization_id", org_id)
        .eq("id", str(payload.dataset_id))
        .limit(1)
        .execute()
        .data
    )
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    if dataset[0]["status"] != "ready":
        raise HTTPException(status_code=409, detail="Dataset is not ready for analysis")

    if payload.action_id:
        action = (
            client.table("action_requests")
            .select("id, status")
            .eq("organization_id", org_id)
            .eq("id", str(payload.action_id))
            .limit(1)
            .execute()
            .data
        )
        if not action:
            raise HTTPException(status_code=404, detail="Action request not found")
        if action[0]["status"] != "completed":
            raise HTTPException(status_code=409, detail="The action must be completed before measuring its outcome")

    try:
        with observation(
            "monitoring.revenue_comparison",
            input={"metric": "monthly_net_revenue"},
        ) as span:
            kpis = get_retail_kpis(org_id, str(payload.dataset_id), settings.WAREHOUSE_DIR)
            monthly = {row["month"]: float(row["revenue"]) for row in kpis["monthly_trend"]}
            baseline = monthly.get(payload.baseline_month)
            comparison = monthly.get(payload.comparison_month)
            if baseline is None or comparison is None:
                raise HTTPException(status_code=422, detail="Dataset must contain both requested months")

            change = round(comparison - baseline, 2)
            change_percent = round(change / baseline * 100, 2) if baseline else None
            if abs(change) <= 0.01:
                trend = "unchanged"
            else:
                trend = "increased" if change > 0 else "decreased"
            result = (
                client.table("revenue_monitoring_runs")
                .insert({
                    "organization_id": org_id,
                    "dataset_id": str(payload.dataset_id),
                    "action_request_id": str(payload.action_id) if payload.action_id else None,
                    "baseline_month": payload.baseline_month,
                    "comparison_month": payload.comparison_month,
                    "baseline_revenue": baseline,
                    "comparison_revenue": comparison,
                    "change_amount": change,
                    "change_percent": change_percent,
                    "trend": trend,
                    "created_by": current_user["sub"],
                })
                .select("id, organization_id, dataset_id, action_request_id, baseline_month, comparison_month, baseline_revenue, comparison_revenue, change_amount, change_percent, trend, created_by, created_at")
                .execute()
            )
            if span:
                span.update(output={"trend": trend, "metric": "monthly_net_revenue"})
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Revenue monitoring result could not be saved") from exc
    if not result.data:
        raise HTTPException(status_code=500, detail="Revenue monitoring result could not be saved")
    return result.data[0]


@router.get("/organizations/{organization_id}/monitoring/revenue")
def list_revenue_monitoring_runs(
    organization_id: str,
    context: dict = Depends(require_permission("view_reports")),
    client: Client = Depends(get_current_user_supabase),
):
    return (
        client.table("revenue_monitoring_runs")
        .select("id, organization_id, dataset_id, action_request_id, baseline_month, comparison_month, baseline_revenue, comparison_revenue, change_amount, change_percent, trend, created_by, created_at")
        .eq("organization_id", context["organization"]["id"])
        .order("created_at", desc=True)
        .limit(100)
        .execute()
        .data
    )
