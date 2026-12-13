from uuid import UUID
from typing import Literal
from pydantic import BaseModel, Field, field_validator
from pydantic import SecretStr

OrganizationRole = Literal["admin", "manager", "analyst", "viewer"]

class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=1, max_length=120)

class OrganizationResponse(BaseModel):
    organization_id: str

class OrganizationListItem(BaseModel):
    id: str
    name: str
    slug: str
    created_at: str

class OrganizationDetail(BaseModel):
    id: str
    name: str
    slug: str
    created_at: str
    role: str

class OrganizationMemberCreate(BaseModel):
    user_id: UUID
    role: OrganizationRole


class OrganizationMemberRoleUpdate(BaseModel):
    role: OrganizationRole


class OrganizationMemberResponse(BaseModel):
    organization_id: UUID
    user_id: UUID
    role: OrganizationRole
    created_at: str


class PostgresConnectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    host: str = Field(min_length=1, max_length=253)
    port: int = Field(default=5432, ge=1, le=65535)
    database_name: str = Field(min_length=1, max_length=63)
    username: str = Field(min_length=1, max_length=128)
    password: SecretStr
    sslmode: Literal["require", "verify-ca", "verify-full"] = "verify-full"
    allowed_tables: list[str] = Field(min_length=1, max_length=50)

    @field_validator("name", "host", "database_name", "username")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank")
        return value

    @field_validator("allowed_tables")
    @classmethod
    def validate_allowed_tables(cls, tables: list[str]) -> list[str]:
        import re

        if len(set(tables)) != len(tables):
            raise ValueError("Allowed table names must be unique")
        if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", table) for table in tables):
            raise ValueError("Allowed table names must be simple PostgreSQL identifiers")
        return tables


class PostgresConnectionResponse(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    host: str
    port: int
    database_name: str
    username: str
    sslmode: str
    status: Literal["unverified", "verified", "failed"]
    created_at: str | None = None
