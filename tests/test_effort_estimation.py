from decimal import Decimal

import pytest
from pydantic import ValidationError
from test_staged_pipeline import TASK, make_operational

from task_transmorph import (
    EffortQuantity,
    EffortUnit,
    ProviderContractValidationError,
    ProviderProvenance,
    ProviderStage,
    ProviderStageResponse,
    SemanticEvaluation,
    SemanticEvaluationDecision,
    TaskDecompositionRequest,
    TaskOutputContract,
    TimeBasis,
    decompose_task,
)
from task_transmorph.evaluation.rubric import SEMANTIC_EVALUATION_RUBRIC_VERSION


class BaselineProvider:
    provider_id = "baseline-provider"

    def __init__(self, operational):
        self.operational = operational

    def generate_operational_decomposition(self, request):
        return ProviderStageResponse(
            stage=ProviderStage.OPERATIONAL_DECOMPOSITION,
            payload=self.operational,
            provenance=ProviderProvenance(
                provider_id=self.provider_id,
                stage=ProviderStage.OPERATIONAL_DECOMPOSITION,
            ),
        )

    def evaluate(self, request):
        return SemanticEvaluation(
            decision=SemanticEvaluationDecision.ACCEPT,
            rubric_version=SEMANTIC_EVALUATION_RUBRIC_VERSION,
        )


def request():
    return TaskDecompositionRequest(task=TASK)


def test_bottom_up_operands_calculate_allocation_without_summary_contract():
    result = decompose_task(request(), BaselineProvider(make_operational()))
    assert (
        result.operational_decomposition.task_output_contract.source
        == "provider_inferred"
    )
    assert [row.weight_ratio for row in result.baseline_effort_allocations] == [
        Decimal("0.3"),
        Decimal("0.4"),
        Decimal("0.3"),
    ]
    assert not hasattr(result, "baseline_effort_estimation")


def test_host_task_output_contract_is_authoritative_and_frozen():
    contract = TaskOutputContract(
        output_unit="One account update processed",
        completion_boundary="The account record is updated.",
        source="supplied",
    )
    result = decompose_task(
        request().model_copy(update={"task_output_contract": contract}),
        BaselineProvider(make_operational()),
    )
    assert result.operational_decomposition.task_output_contract == contract
    with pytest.raises(ValidationError):
        result.operational_decomposition.task_output_contract.output_unit = "changed"


def test_per_operation_is_enforced_on_nested_baseline_operands():
    operational = make_operational()
    bad = operational.operational_subtasks[0].model_copy(
        update={
            "baseline_effort": operational.operational_subtasks[
                0
            ].baseline_effort.model_copy(
                update={
                    "active_effort_per_occurrence": EffortQuantity(
                        value=1, unit=EffortUnit.EFFORT, time_basis=TimeBasis.PER_DAY
                    )
                }
            )
        }
    )
    with pytest.raises(ProviderContractValidationError, match="per_operation"):
        decompose_task(
            request(),
            BaselineProvider(
                operational.model_copy(
                    update={
                        "operational_subtasks": (bad,)
                        + operational.operational_subtasks[1:]
                    }
                )
            ),
        )
