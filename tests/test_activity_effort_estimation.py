from decimal import Decimal

import pytest
from test_staged_pipeline import TASK

from task_transmorph import (
    ActivityEffortEstimate,
    ActivityEffortEstimation,
    EffortQuantity,
    EffortUnit,
    HumanAgentActivity,
    HumanAgentActivityCategory,
    HumanAgentActivityModel,
    StageValidationError,
    TaskOutputContract,
    TimeBasis,
)
from task_transmorph.validation.stages import validate_activity_effort_estimation


def quantity(value, *, unit=EffortUnit.EFFORT, time_basis=TimeBasis.PER_OPERATION):
    return EffortQuantity(value=value, unit=unit, time_basis=time_basis)


def activity(activity_id, category):
    return HumanAgentActivity(
        activity_id=activity_id,
        activity_name="Review output",
        category=category,
        description="Review the result.",
        agentic_task_ids=("AGT001",),
        trigger="The agent completes the task.",
        expected_action="Accept or correct the result.",
    )


def test_activity_operands_are_canonicalized_without_stored_products():
    model = HumanAgentActivityModel(
        task=TASK,
        activities=(activity("HAA001", HumanAgentActivityCategory.AI_INTERACTION),),
    )
    value = ActivityEffortEstimation(
        task=TASK,
        activity_effort_estimates=(
            ActivityEffortEstimate(
                activity_id="HAA001",
                expected_occurrences_per_task_output=Decimal("0.2"),
                active_effort_per_occurrence=quantity(5),
                rationale="Conditional interaction.",
            ),
        ),
    )
    canonical = validate_activity_effort_estimation(
        operational=type(
            "Operational",
            (),
            {
                "task": TASK,
                "task_output_contract": TaskOutputContract(
                    output_unit="one task", completion_boundary="done"
                ),
            },
        )(),
        activities=model,
        value=value,
    )
    estimate = canonical.activity_effort_estimates[0]
    assert estimate.expected_occurrences_per_task_output == Decimal("0.2")
    assert not hasattr(estimate, "expected_effort_per_task_output")


def test_activity_effort_requires_per_operation():
    model = HumanAgentActivityModel(
        task=TASK,
        activities=(activity("HAA001", HumanAgentActivityCategory.AI_INTERACTION),),
    )
    value = ActivityEffortEstimation(
        task=TASK,
        activity_effort_estimates=(
            ActivityEffortEstimate(
                activity_id="HAA001",
                expected_occurrences_per_task_output=1,
                active_effort_per_occurrence=quantity(5, time_basis=TimeBasis.PER_DAY),
                rationale="Invalid basis.",
            ),
        ),
    )
    with pytest.raises(StageValidationError, match="per_operation"):
        validate_activity_effort_estimation(
            operational=type(
                "Operational",
                (),
                {
                    "task": TASK,
                    "task_output_contract": TaskOutputContract(
                        output_unit="one task", completion_boundary="done"
                    ),
                },
            )(),
            activities=model,
            value=value,
        )
