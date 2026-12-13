"""Privacy-conscious, optional Langfuse instrumentation."""

from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from typing import Any, Iterator, Literal

from app.core.config import settings

logger = logging.getLogger(__name__)


class _SafeObservation:
    def __init__(self, observation: Any):
        self._observation = observation

    def update(self, **values: Any) -> None:
        try:
            self._observation.update(**values)
        except Exception as exc:
            logger.warning("Langfuse observation update failed (%s)", type(exc).__name__)


def is_langfuse_configured() -> bool:
    return bool(settings.LANGFUSE_PUBLIC_KEY and settings.LANGFUSE_SECRET_KEY)


def score_current_trace(
    *,
    name: str,
    value: float | bool,
    data_type: Literal["NUMERIC", "BOOLEAN"],
    comment: str,
) -> None:
    """Send a small deterministic quality score to the active trace."""
    if not is_langfuse_configured():
        return
    os.environ.setdefault("LANGFUSE_PUBLIC_KEY", settings.LANGFUSE_PUBLIC_KEY or "")
    os.environ.setdefault("LANGFUSE_SECRET_KEY", settings.LANGFUSE_SECRET_KEY or "")
    os.environ.setdefault("LANGFUSE_BASE_URL", settings.LANGFUSE_BASE_URL)
    try:
        from langfuse import get_client

        get_client().score_current_trace(
            name=name,
            value=value,
            data_type=data_type,
            comment=comment,
        )
    except Exception as exc:
        logger.warning("Langfuse score could not be recorded (%s)", type(exc).__name__)


@contextmanager
def observation(
    name: str,
    *,
    as_type: Literal["span", "generation"] = "span",
    model: str | None = None,
    input: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> Iterator[Any | None]:
    """Create a Langfuse span when configured; otherwise behave as a no-op.

    Callers pass workflow labels and aggregate metadata only. They must not pass
    customer rows, document content, secrets, full prompts, or report text.
    """
    if not is_langfuse_configured():
        yield None
        return

    os.environ.setdefault("LANGFUSE_PUBLIC_KEY", settings.LANGFUSE_PUBLIC_KEY or "")
    os.environ.setdefault("LANGFUSE_SECRET_KEY", settings.LANGFUSE_SECRET_KEY or "")
    os.environ.setdefault("LANGFUSE_BASE_URL", settings.LANGFUSE_BASE_URL)

    try:
        from langfuse import get_client

        client = get_client()
        options: dict[str, Any] = {"as_type": as_type, "name": name}
        if model:
            options["model"] = model
        if input is not None:
            options["input"] = input
        if metadata:
            options["metadata"] = metadata
        context = client.start_as_current_observation(**options)
    except Exception as exc:
        logger.warning("Langfuse observation could not be initialized (%s)", type(exc).__name__)
        yield None
        return

    try:
        span = context.__enter__()
    except Exception as exc:
        logger.warning("Langfuse observation could not be started (%s)", type(exc).__name__)
        yield None
        return

    try:
        yield _SafeObservation(span)
    except BaseException as exc:
        try:
            context.__exit__(type(exc), exc, exc.__traceback__)
        except Exception as close_exc:
            logger.warning("Langfuse observation could not be closed (%s)", type(close_exc).__name__)
        raise
    else:
        try:
            context.__exit__(None, None, None)
        except Exception as close_exc:
            logger.warning("Langfuse observation could not be closed (%s)", type(close_exc).__name__)
