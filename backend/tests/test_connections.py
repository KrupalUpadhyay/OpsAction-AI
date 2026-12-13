from cryptography.fernet import Fernet
import pytest

from app.core import vault
from app.core.config import settings
from app.data.connections import (
    READ_ONLY_CONNECT_OPTIONS,
    build_readonly_engine,
    ensure_allowed_postgres_host,
    read_postgres_table,
)
from app.schemas.organization import PostgresConnectionCreate


def test_postgres_host_requires_explicit_allowlist(monkeypatch):
    monkeypatch.setattr(settings, "POSTGRES_ALLOWED_HOSTS", "warehouse.example.com,db.internal")

    assert ensure_allowed_postgres_host("WAREHOUSE.EXAMPLE.COM") == "warehouse.example.com"
    with pytest.raises(ValueError, match="allowlist"):
        ensure_allowed_postgres_host("localhost")


def test_readonly_connection_url_escapes_credentials_and_has_timeout(monkeypatch):
    monkeypatch.setattr(settings, "POSTGRES_ALLOWED_HOSTS", "warehouse.example.com")
    engine = build_readonly_engine(
        {
            "host": "warehouse.example.com",
            "port": 5432,
            "database_name": "retail",
            "username": "ops user",
            "password": "p@ss:/word",
            "sslmode": "verify-full",
        }
    )
    try:
        assert engine.url.password == "p@ss:/word"
        assert engine.url.username == "ops user"
        assert "default_transaction_read_only=on" in READ_ONLY_CONNECT_OPTIONS
        assert "statement_timeout=5000" in READ_ONLY_CONNECT_OPTIONS
    finally:
        engine.dispose()


def test_credential_encryption_round_trip(monkeypatch):
    monkeypatch.setattr(settings, "CREDENTIAL_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
    ciphertext = vault.encrypt_secret("synthetic-password")

    assert ciphertext != "synthetic-password"
    assert vault.decrypt_secret(ciphertext) == "synthetic-password"


def test_postgres_table_reader_rejects_non_allowlisted_table_before_connecting():
    with pytest.raises(ValueError, match="read allowlist"):
        read_postgres_table(
            {"host": "unused", "username": "unused", "password": "unused", "port": 5432, "database_name": "unused"},
            "private_users",
            allowed_tables=["sales"],
        )


def test_postgres_connection_schema_requires_simple_unique_allowed_tables():
    payload = {
        "name": "Retail warehouse",
        "host": "db.example.com",
        "database_name": "retail",
        "username": "reader",
        "password": "secret",
        "allowed_tables": ["orders", "products"],
    }
    assert PostgresConnectionCreate(**payload).allowed_tables == ["orders", "products"]
    with pytest.raises(ValueError, match="unique"):
        PostgresConnectionCreate(**{**payload, "allowed_tables": ["orders", "orders"]})
    with pytest.raises(ValueError, match="identifiers"):
        PostgresConnectionCreate(**{**payload, "allowed_tables": ["orders; DROP TABLE users"]})
