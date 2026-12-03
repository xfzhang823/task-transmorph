"""Provider-assisted normalized transformation estimation."""

from decimal import Decimal

from task_transmorph.application._provider_stage import provider_id
from task_transmorph.application.provider_factory import resolve_provider
from task_transmorph.application.transformation_decomposition import (
    _assemble_transformation_result,
    _classify_transformation,
    _complete_transformation_stages,
)
from task_transmorph.contracts.effort import NormalizedAccountingInput
from task_transmorph.contracts.provider import (
    TransformationDecompositionRequest,
    TransformationProposalRequest,
)
from task_transmorph.contracts.stages import (
    NormalizedWorkEstimate,
    TaskDecomposition,
    TransformationDecompositionResult,
)
from task_transmorph.domain.allocation import DEFAULT_TOLERANCE
from task_transmorph.errors import (
    AccountingInvariantError,
    MissingEffortAllocationError,
    ProviderContractValidationError,
    ProviderOutputError,
)
from task_transmorph.interfaces.provider import TransformationDecompositionProvider
from task_transmorph.tracing import TraceLogger, current_tracer

NORMALIZED_BASELINE_WORK_UNITS = Decimal(100)
NORMALIZED_ESTIMATE_ASSUMPTION = (
    "Baseline work units are a relative-effort normalization for comparison, "
    "not measured hours, capacity, or productivity."
)


def normalized_accounting_from_classification(
    task_decomposition, classification
) -> tuple[NormalizedAccountingInput, tuple[NormalizedWorkEstimate, ...]]:
    """Build normalized accounting from frozen baseline weights and labels."""

    allocations = {
        item.subtask_id: item for item in task_decomposition.baseline_effort_allocations
    }
    subtasks = {
        item.subtask_id: item
        for item in task_decomposition.operational_decomposition.operational_subtasks
    }
    if not allocations or set(allocations) != {
        item.subtask_id for item in classification.classified_subtasks
    }:
        raise MissingEffortAllocationError(
            "normalized transformation estimation requires a complete task baseline allocation"
        )

    estimates = []
    retained = Decimal(0)
    removed = Decimal(0)
    for item in classification.classified_subtasks:
        allocation = allocations[item.subtask_id]
        if allocation.weight_ratio is None:
            raise MissingEffortAllocationError(
                f"subtask {item.subtask_id!r} has no relative-effort weight"
            )
        if not item.rationale or not item.rationale.strip():
            raise ProviderContractValidationError(
                f"subtask {item.subtask_id!r} has no transformation classification rationale"
            )
        baseline = allocation.weight_ratio * NORMALIZED_BASELINE_WORK_UNITS
        if item.classification.value == "retain":
            retained += allocation.weight_ratio
            retained_units, removed_units = baseline, Decimal(0)
        else:
            removed += allocation.weight_ratio
            retained_units, removed_units = Decimal(0), baseline
        estimates.append(
            NormalizedWorkEstimate(
                subtask_id=item.subtask_id,
                subtask_name=subtasks[item.subtask_id].subtask_name,
                baseline_work_units=baseline,
                retained_work_units=retained_units,
                gross_removed_work_units=removed_units,
                estimate_source="model_classification",
                assumption=NORMALIZED_ESTIMATE_ASSUMPTION,
                rationale=item.rationale,
            )
        )

    if abs(retained + removed - Decimal(1)) > DEFAULT_TOLERANCE:
        raise AccountingInvariantError(
            "task baseline relative-effort weights must sum to 1 before normalization"
        )
    return (
        NormalizedAccountingInput(
            retained_work_ratio=retained,
            gross_removed_work_ratio=removed,
        ),
        tuple(estimates),
    )


def estimate_transformation(
    task_decomposition: TaskDecomposition,
    provider: TransformationDecompositionProvider | str,
    *,
    evaluator=None,
    transformation_context: dict[str, str] | None = None,
    task_context: dict[str, str] | None = None,
    model: str | None = None,
    max_output_tokens: int | None = None,
    request_id: str | None = None,
) -> TransformationDecompositionResult:
    """Estimate and account for a transformation using normalized work units.

    This opt-in path consumes an existing frozen ``TaskDecomposition``. It
    derives retained and gross-removed work from provider RETAIN/REMOVE
    classifications, fixes ``W0`` to 1.0, estimates added human support work,
    and delegates W1 and all ratios to deterministic accounting. The 100-unit
    baseline is relative comparison effort, not measured time, capacity, or
    productivity. No retained-work or removed-work ratios are supplied by the
    caller.

    Args:
        task_decomposition: Completed baseline with a complete relative-effort
            allocation. It is consumed unchanged and is never regenerated.
        provider: A provider object or ``"openai"``, ``"gemini"``, or
            ``"deepseek"`` implementing transformation stages.
        evaluator: Optional transformation semantic evaluator. If omitted, the
            provider's evaluator capability is used after deterministic
            accounting succeeds.
        transformation_context: Description of the requested transformation.
            Defaults to an empty context.
        task_context: Host-supplied baseline facts to preserve during
            transformation analysis. Defaults to an empty context.
        model: Optional model override when ``provider`` is a provider name.
            If omitted, the provider's configured default is used.
        max_output_tokens: Optional output-token cap for provider stages.
        request_id: Optional correlation identifier for provenance and tracing.

    Returns:
        A ``TransformationDecompositionResult`` with normalized ``W0``/``W1``,
        retained and removed work, support-work estimates, classifications,
        available assumptions/rationales, provenance, and accounting ratios.

    Raises:
        MissingEffortAllocationError: If the frozen baseline lacks a complete
            allocation for every subtask.
        ProviderOutputError: If the provider lacks transformation capability.
        SemanticEvaluatorUnavailableError: If no transformation evaluator is
            available for the diagnostic checkpoint.

    This path does not accept or calculate caller-supplied accounting ratios,
    does not modify the baseline, and does not automatically repair output.
    """

    provider = resolve_provider(
        provider, model=model, max_output_tokens=max_output_tokens
    )
    if not isinstance(provider, TransformationDecompositionProvider):
        raise ProviderOutputError(
            "provider does not implement the TransformationDecompositionProvider capability"
        )
    proposal_request = TransformationProposalRequest(
        task_decomposition=task_decomposition,
        task_context=task_context or {},
        transformation_context=transformation_context or {},
        request_id=request_id,
    )
    provider_name = provider_id(provider)
    tracer = (
        current_tracer() or getattr(provider, "tracer", None) or TraceLogger.from_env()
    )
    with tracer.session(request_id):
        classification, classification_response = _classify_transformation(
            proposal_request, provider, provider_name
        )
        synthesis, activities, estimation, responses = _complete_transformation_stages(
            proposal_request, provider, provider_name, classification
        )
        responses = (classification_response, *responses)
        accounting_input, estimates = normalized_accounting_from_classification(
            task_decomposition, classification
        )
        request = TransformationDecompositionRequest(
            task_decomposition=task_decomposition,
            task_context=proposal_request.task_context,
            transformation_context=proposal_request.transformation_context,
            accounting_input=accounting_input,
            request_id=request_id,
        )
        return _assemble_transformation_result(
            request,
            provider,
            provider_name,
            classification,
            synthesis,
            activities,
            estimation,
            responses,
            evaluator=evaluator,
            normalized_work_estimates=estimates,
            estimation_assumptions=(NORMALIZED_ESTIMATE_ASSUMPTION,),
        )


__all__ = [
    "NORMALIZED_BASELINE_WORK_UNITS",
    "NORMALIZED_ESTIMATE_ASSUMPTION",
    "estimate_transformation",
    "normalized_accounting_from_classification",
]
