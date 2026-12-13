import pytest
from contextlib import nullcontext
from pydantic import ValidationError

from app.actions.schemas import ActionRequestCreate, RevenueMonitoringCreate
from app.agent.evaluations import evaluate_report_evidence
from app.core.config import settings
from app.observability.langfuse import observation


def test_action_request_trims_text_and_restricts_action_type():
    request = ActionRequestCreate(
        title="  Review low stock  ",
        description="  Check the top-selling items before the next order.  ",
    )

    assert request.title == "Review low stock"
    assert request.description.startswith("Check")
    with pytest.raises(ValidationError):
        ActionRequestCreate(
            action_type="send_email",
            title="Send update",
            description="This action is not enabled.",
        )


def test_monitoring_schema_requires_different_months():
    with pytest.raises(ValidationError):
        RevenueMonitoringCreate(
            dataset_id="1a41d971-3c9e-4e10-a3e1-3a733c6203ad",
            baseline_month="2025-09",
            comparison_month="2025-09",
        )


def test_report_evidence_evaluation_detects_missing_citations():
    complete = {
        "findings": [{"label": "fact", "evidence_source_ids": ["source-1"]}],
        "evidence": [{"source_id": "source-1"}],
        "chart_series": [{"points": [{"evidence_source_id": "source-1"}]}],
    }
    missing = {
        "findings": [{"label": "fact", "evidence_source_ids": []}],
        "evidence": [{"source_id": "source-1"}],
        "chart_series": [{"points": [{"evidence_source_id": "not-listed"}]}],
    }

    assert evaluate_report_evidence(complete) == {
        "evidence_coverage": 1.0,
        "citations_valid": True,
    }
    assert evaluate_report_evidence(missing) == {
        "evidence_coverage": 0.0,
        "citations_valid": False,
    }


def test_langfuse_observation_is_noop_when_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "LANGFUSE_PUBLIC_KEY", None)
    monkeypatch.setattr(settings, "LANGFUSE_SECRET_KEY", None)

    with observation(
        "unit.test",
        input={"workflow": "test"},
    ) as span:
        assert span is None


def test_langfuse_observation_uses_sdk_when_configured(monkeypatch):
    import langfuse

    captured = {}

    class FakeSpan:
        def update(self, **values):
            captured["span_update"] = values

    fake_span = FakeSpan()

    class FakeClient:
        def start_as_current_observation(self, **options):
            captured.update(options)
            return nullcontext(fake_span)

    monkeypatch.setattr(settings, "LANGFUSE_PUBLIC_KEY", "public-test")
    monkeypatch.setattr(settings, "LANGFUSE_SECRET_KEY", "secret-test")
    monkeypatch.setattr(langfuse, "get_client", lambda: FakeClient())

    with observation(
        "unit.test",
        as_type="generation",
        model="test-model",
        input={"task": "classify", "question_length": 12},
    ) as span:
        assert span is not None
        span.update(output={"status": "ok"})

    assert captured["as_type"] == "generation"
    assert captured["model"] == "test-model"
    assert "question_length" in captured["input"]
    assert "question" not in captured["input"]
    assert captured["span_update"] == {"output": {"status": "ok"}}
