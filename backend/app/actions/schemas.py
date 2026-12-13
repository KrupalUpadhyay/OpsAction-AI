from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class ActionRequestCreate(BaseModel):
    action_type: Literal["create_follow_up_task"] = "create_follow_up_task"
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=4000)
    report_id: UUID | None = None

    @field_validator("title", "description")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank")
        return value


class ActionDecision(BaseModel):
    approved: bool


class RevenueMonitoringCreate(BaseModel):
    dataset_id: UUID
    baseline_month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    comparison_month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    action_id: UUID | None = None

    @field_validator("comparison_month")
    @classmethod
    def months_must_differ(cls, value: str, info):
        if info.data.get("baseline_month") == value:
            raise ValueError("Choose two different months")
        return value
