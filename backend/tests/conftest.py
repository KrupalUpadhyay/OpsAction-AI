import os
import uuid
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from supabase import create_client

# Load backend/.env before importing application settings.
load_dotenv()

from app.core.config import settings
from app.main import app


@pytest.fixture(scope="session")
def disposable_test_project():
    """Prevent tests that create tenant data from silently targeting production."""
    test_url = os.getenv("TEST_SUPABASE_URL", "").rstrip("/")
    confirmation = os.getenv("TEST_PROJECT_IS_DISPOSABLE", "").strip().lower()
    if not test_url or confirmation != "yes":
        pytest.skip(
            "Supabase API tests write organizations and records. Configure "
            "TEST_SUPABASE_URL and set TEST_PROJECT_IS_DISPOSABLE=yes for a disposable project."
        )
    if test_url != settings.SUPABASE_URL.rstrip("/"):
        pytest.fail("TEST_SUPABASE_URL must match the SUPABASE_URL used by the API")
    if settings.ENVIRONMENT.strip().lower() == "production":
        pytest.fail("Mutating Supabase tests are disabled when ENVIRONMENT=production")


@pytest.fixture(scope="session")
def access_token(disposable_test_project):
    email = os.getenv("TEST_USER_EMAIL")
    password = os.getenv("TEST_USER_PASSWORD")

    if not email or not password:
        pytest.fail("TEST_USER_EMAIL or TEST_USER_PASSWORD missing in .env")

    auth_client = create_client(
        settings.SUPABASE_URL,
        settings.SUPABASE_PUBLISHABLE_KEY,
    )

    result = auth_client.auth.sign_in_with_password({
        "email": email,
        "password": password,
    })

    if not result.session:
        pytest.fail("Supabase test-user login failed")

    return result.session.access_token

@pytest.fixture
def api_client(access_token):
    with TestClient(app) as client:
        client.headers.update({
            "Authorization": f"Bearer {access_token}"
        })
        yield client

@pytest.fixture
def unique_org():
    suffix = uuid.uuid4().hex[:12]

    return {
        "name": f"OpsAction Test {suffix}",
        "slug": f"opsaction-test-{suffix}",
    }

@pytest.fixture(scope="session")
def second_access_token(disposable_test_project):
    email = os.getenv("TEST_USER_2_EMAIL")
    password = os.getenv("TEST_USER_2_PASSWORD")

    if not email or not password:
        pytest.fail(
            "TEST_USER_2_EMAIL or TEST_USER_2_PASSWORD missing in .env"
        )

    auth_client = create_client(
        settings.SUPABASE_URL,
        settings.SUPABASE_PUBLISHABLE_KEY,
    )

    result = auth_client.auth.sign_in_with_password({
        "email": email,
        "password": password,
    })

    if not result.session:
        pytest.fail("Supabase second test-user login failed")

    return result.session.access_token

@pytest.fixture
def second_api_client(second_access_token):
    with TestClient(app) as client:
        client.headers.update({
            "Authorization": f"Bearer {second_access_token}"
        })
        yield client
