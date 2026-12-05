"""Opt-in, provider-neutral JSONL tracing for LLM-backed decomposition.

Illustrative JSONL events::

    {"event": "llm.request", "stage": "operational_decomposition", "provider": "openai"}
    {"event": "llm.response", "stage": "operational_decomposition", "result": "success"}
    {"event": "execution.summary", "result": "success"}

Tracing uses standard :mod:`logging` handlers and emits one JSON object per
line when explicitly enabled. Content is omitted unless explicitly enabled;
only known text and Pydantic contract values can be captured.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

_CURRENT_TRACE: ContextVar[tuple[TraceLogger, str] | None] = ContextVar(
    "task_transmorph_trace", default=None
)
_CURRENT_STAGE: ContextVar[str | None] = ContextVar(
    "task_transmorph_trace_stage", default=None
)
_SENSITIVE_KEY = re.compile(
    r"(api[_-]?key|authorization|credential|password|secret|token)", re.IGNORECASE
)
_SENSITIVE_VALUE = re.compile(
    r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+|"
    r"\b(?:sk|rk)-[A-Za-z0-9_-]{12,}\b|"
    r"\bAIza[0-9A-Za-z_-]{20,}\b"
)
_DIAGNOSTIC_TOKEN_KEYS = frozenset(
    {
        "max_output_tokens",
        "max_tokens",
        "input_tokens",
        "output_tokens",
        "total_tokens",
        "prompt_tokens",
        "completion_tokens",
    }
)
_TOKEN_FIELDS = _DIAGNOSTIC_TOKEN_KEYS | frozenset(
    {"prompt_token_count", "candidates_token_count", "total_token_count"}
)
_MISSING = object()


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _redact_text(value: str) -> str:
    return _SENSITIVE_VALUE.sub(r"\1[REDACTED]", value)


def _json_value(
    value: Any,
    *,
    include_content: bool,
    key: str | None = None,
) -> Any:
    """Convert known JSON-shaped values without inspecting arbitrary objects."""
    if key and _SENSITIVE_KEY.search(key) and key not in _DIAGNOSTIC_TOKEN_KEYS:
        return "[REDACTED]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return _redact_text(value)
    if isinstance(value, Mapping):
        converted = {}
        for item_key, item_value in value.items():
            item = _json_value(
                item_value,
                include_content=include_content,
                key=str(item_key),
            )
            if item is not None:
                converted[str(item_key)] = item
        return converted
    if isinstance(value, (list, tuple)):
        return [
            item
            for item in (
                _json_value(entry, include_content=include_content) for entry in value
            )
            if item is not None
        ]
    if include_content and hasattr(value, "model_dump"):
        return _json_value(value.model_dump(mode="json"), include_content=True, key=key)
    return None


def _capture_messages(messages: Any) -> list[dict[str, str]]:
    if not isinstance(messages, Sequence) or isinstance(messages, (str, bytes)):
        return []
    captured = []
    for message in messages:
        if not isinstance(message, Mapping):
            continue
        item: dict[str, str] = {}
        role = message.get("role")
        content = message.get("content")
        if isinstance(role, str):
            item["role"] = role
        if isinstance(content, str):
            item["content"] = _redact_text(content)
        if item:
            captured.append(item)
    return captured


def _known_text(value: Any) -> str | None:
    return _redact_text(value) if isinstance(value, str) else None


def _known_number(value: Any) -> int | float | None:
    return (
        value
        if isinstance(value, (int, float)) and not isinstance(value, bool)
        else None
    )


def _text_items(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (_redact_text(value),)
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return tuple(_redact_text(item) for item in value if isinstance(item, str))
    return ()


class _JsonlHandler(logging.Handler):
    """Write logging messages to a lightweight JSONL file."""

    def __init__(self, path: Path):
        super().__init__()
        self.path = path

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(record.getMessage())
                handle.write("\n")
        except OSError:
            self.handleError(record)


@dataclass(frozen=True)
class TraceInvocation:
    """Identity and timing for one provider SDK invocation."""

    correlation_id: str
    stage: str
    started_at: float


class TraceLogger:
    """Write structured events only when tracing is explicitly enabled."""

    def __init__(
        self,
        *,
        enabled: bool = False,
        directory: str | Path | None = None,
        console: bool = True,
        include_content: bool = False,
    ):
        self.enabled = enabled
        self.directory = (
            Path(directory) if directory is not None else Path("logs") / "llm"
        )
        self.console = console
        self.include_content = include_content
        self._logger: logging.Logger | None = None
        self._trace_file: Path | None = None

    @classmethod
    def from_env(cls) -> TraceLogger:
        return cls(
            enabled=_env_bool("TASK_TRANSMORPH_TRACE_ENABLED", False),
            directory=os.getenv("TASK_TRANSMORPH_TRACE_DIR", "logs/llm"),
            console=_env_bool("TASK_TRANSMORPH_TRACE_CONSOLE", True),
            include_content=_env_bool("TASK_TRANSMORPH_TRACE_INCLUDE_CONTENT", False),
        )

    @contextmanager
    def session(self, request_id: str | None = None):
        if not self.enabled:
            yield None
            return
        current = _CURRENT_TRACE.get()
        if (
            current
            and current[0] is self
            and (request_id is None or current[1] == request_id)
        ):
            yield current[1]
            return
        correlation_id = request_id or f"td-{uuid4().hex}"
        token = _CURRENT_TRACE.set((self, correlation_id))
        stage_token = _CURRENT_STAGE.set(None)
        try:
            yield correlation_id
        except BaseException as exc:
            self.summary(
                result="failure",
                stage=_CURRENT_STAGE.get(),
                error={"exception_type": type(exc).__name__, "message": str(exc)},
            )
            raise
        else:
            self.summary(result="success", stage=_CURRENT_STAGE.get())
        finally:
            _CURRENT_STAGE.reset(stage_token)
            _CURRENT_TRACE.reset(token)

    def invocation(
        self,
        *,
        provider: str,
        stage: str,
        model: str,
        parameters: dict[str, Any],
        messages: Any,
        schema: Any,
        attempt: int | None = None,
        kind: str = "generation",
        request_id: str | None = None,
    ) -> TraceInvocation:
        """Record a provider request and return its timing identity."""
        correlation_id = self.current_correlation_id(request_id)
        invocation = TraceInvocation(correlation_id, stage, time.perf_counter())
        request_data = {
            "kind": kind,
            "model": model,
            "parameters": parameters,
            "structured_output_schema": (
                schema.model_json_schema()
                if hasattr(schema, "model_json_schema")
                else schema
            ),
        }
        if self.include_content:
            request_data["messages"] = _capture_messages(messages)
        else:
            request_data["message_count"] = (
                len(messages) if isinstance(messages, (list, tuple)) else None
            )
        self.emit(
            "llm.request",
            provider=provider,
            stage=stage,
            correlation_id=correlation_id,
            attempt=attempt,
            data=request_data,
        )
        return invocation

    def response(
        self,
        invocation: TraceInvocation,
        *,
        raw: Any,
        parsed: Any = None,
        raw_output: Any = _MISSING,
        stage: str | None = None,
    ):
        """Record provider latency, status, token usage, and parsed output."""
        stage = stage or invocation.stage
        if raw_output is _MISSING:
            raw_output = _extract_raw_output(raw)
        raw_output_state = (
            "unavailable"
            if raw_output is _MISSING
            else "empty"
            if raw_output in (None, "")
            else "available"
        )
        response_metadata = _response_metadata(raw)
        response_status = response_metadata.get("status")
        incomplete_reason = response_metadata.get("incomplete_reason")
        completion_result = (
            "failure"
            if response_status == "incomplete" or incomplete_reason
            else "success"
        )
        response_data = {
            "latency_ms": round(
                (time.perf_counter() - invocation.started_at) * 1000, 3
            ),
            "result": completion_result,
            "raw_response_available": raw is not None,
            "usage": _response_usage(raw),
            "response_metadata": response_metadata,
            "completion_status": response_status,
            "incomplete_reason": incomplete_reason,
            "structured_content_produced": (
                completion_result == "success" and raw_output_state == "available"
            ),
        }
        if self.include_content:
            response_data.update(
                {
                    "raw_output": _known_text(raw_output),
                    "raw_output_available": raw_output is not _MISSING,
                    "raw_output_state": raw_output_state,
                }
            )
        self.emit(
            "llm.response",
            stage=stage,
            correlation_id=invocation.correlation_id,
            data=response_data,
        )
        if parsed is not None:
            parsed_data = {"content_included": self.include_content}
            if self.include_content:
                parsed_data["parsed_response"] = parsed
            self.emit(
                "llm.parsed",
                stage=stage,
                correlation_id=invocation.correlation_id,
                data=parsed_data,
            )

    def exception(
        self,
        invocation: TraceInvocation,
        exc: BaseException,
        *,
        diagnostics: dict[str, Any] | None = None,
    ):
        """Record a provider error without inspecting arbitrary exception state."""
        self.emit(
            "llm.exception",
            stage=invocation.stage,
            correlation_id=invocation.correlation_id,
            data={
                "result": "failure",
                "exception_type": type(exc).__name__,
                "message": _redact_text(str(exc)),
                "diagnostics": diagnostics,
            },
        )

    def validation(
        self,
        *,
        phase: str,
        stage: str,
        result: str,
        errors: Any = (),
        response: Any = None,
        attempt: int | None = None,
    ):
        """Record validation status and controlled validation diagnostics."""
        validation_data = {
            "result": result,
            "errors": _text_items(errors),
        }
        if self.include_content and response is not None:
            validation_data["response"] = response
        self.emit(
            f"validation.{phase}",
            stage=stage,
            attempt=attempt,
            data=validation_data,
        )

    def repair(
        self,
        *,
        stage: str,
        attempt: int,
        feedback: Any,
        rejected_output: Any,
        repaired_output: Any = None,
    ):
        """Record a bounded repair attempt without serializing provider objects."""
        repair_data = {
            "result": "success" if repaired_output is not None else "pending",
            "feedback": _text_items(feedback),
        }
        if self.include_content:
            repair_data.update(
                {
                    "rejected_output": rejected_output,
                    "repaired_output": repaired_output,
                }
            )
        self.emit(
            "repair.output" if repaired_output is not None else "repair.request",
            stage=stage,
            attempt=attempt,
            data=repair_data,
        )

    def emit(
        self,
        event: str,
        *,
        provider: str | None = None,
        stage: str | None = None,
        correlation_id: str | None = None,
        attempt: int | None = None,
        data: dict[str, Any] | None = None,
    ):
        if not self.enabled:
            return
        if stage:
            _CURRENT_STAGE.set(stage)
        correlation_id = correlation_id or self.current_correlation_id()
        event_data = dict(data or {})
        result = event_data.pop("result", None)
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
        }
        for key, value in (
            ("stage", stage),
            ("provider", provider),
            ("attempt", attempt),
            ("result", result),
            ("correlation_id", correlation_id),
        ):
            if value is not None:
                record[key] = value
        if event_data:
            record["data"] = _json_value(
                event_data, include_content=self.include_content
            )
        try:
            message = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
            logger = self._get_logger()
            logger.info(message, extra={"task_transmorph_event": record})
        except (OSError, TypeError, ValueError):
            # Tracing must never turn an otherwise valid provider call into a failure.
            return

    def summary(self, *, result: str, stage: str | None, error: Any = None):
        self.emit(
            "execution.summary",
            stage=stage,
            data={"result": result, "error": error},
        )

    def current_correlation_id(self, request_id: str | None = None) -> str:
        current = _CURRENT_TRACE.get()
        return current[1] if current else (request_id or f"td-{uuid4().hex}")

    def _get_logger(self) -> logging.Logger:
        if self._logger is not None:
            return self._logger
        timestamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H%M%S")
        self._trace_file = self.directory / f"task_transmorph_{timestamp}.jsonl"
        logger = logging.getLogger(f"task_transmorph.trace.{id(self)}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        logger.addHandler(_JsonlHandler(self._trace_file))
        if self.console:
            console = logging.StreamHandler()
            console.setFormatter(logging.Formatter("%(message)s"))
            logger.addHandler(console)
        self._logger = logger
        return logger


def _response_usage(raw: Any) -> dict[str, int | float]:
    usage = getattr(raw, "usage", None) or getattr(raw, "usage_metadata", None)
    if usage is None:
        return {}
    values = {}
    for name in _TOKEN_FIELDS:
        value = _known_number(getattr(usage, name, None))
        if value is not None:
            values[name] = value
    return values


def _response_metadata(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    metadata = {}
    for key in ("id", "status", "model", "created"):
        value = getattr(raw, key, None)
        if isinstance(value, (str, int, float)) and not isinstance(value, bool):
            metadata[key] = value
    incomplete_details = getattr(raw, "incomplete_details", None)
    if incomplete_details is not None:
        reason = (
            incomplete_details.get("reason")
            if isinstance(incomplete_details, Mapping)
            else getattr(incomplete_details, "reason", None)
        )
        if isinstance(reason, str):
            metadata["incomplete_reason"] = reason
    return metadata


def _extract_raw_output(raw: Any) -> Any:
    """Extract text without confusing unavailable output with an empty value."""
    if raw is None:
        return _MISSING
    for name in ("output_text", "text"):
        value = getattr(raw, name, _MISSING)
        if isinstance(value, str):
            return value
    choices = getattr(raw, "choices", None)
    if choices:
        message = getattr(choices[0], "message", None)
        content = getattr(message, "content", None)
        if isinstance(content, str):
            return content
    return _MISSING


def current_tracer() -> TraceLogger | None:
    current = _CURRENT_TRACE.get()
    return current[0] if current else None


def resolve_tracer(provider: Any = None) -> TraceLogger:
    """Return the active, injected, or environment-configured tracer."""
    return (
        current_tracer() or getattr(provider, "tracer", None) or TraceLogger.from_env()
    )


__all__ = ["TraceInvocation", "TraceLogger", "current_tracer", "resolve_tracer"]
