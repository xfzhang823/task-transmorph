"""Provider-independent semantic review capability."""

from typing import Protocol, runtime_checkable

from task_transmorph.evaluation.contracts import (
    SemanticEvaluation,
    SemanticEvaluationRequest,
    TransformationSemanticEvaluationRequest,
)


@runtime_checkable
class SemanticEvaluator(Protocol):
    """Review a complete decomposition without owning orchestration or accounting."""

    def evaluate(
        self,
        request: SemanticEvaluationRequest | TransformationSemanticEvaluationRequest,
    ) -> SemanticEvaluation:
        """Return a validated semantic decision for a complete decomposition."""
        ...


__all__ = ["SemanticEvaluator"]
