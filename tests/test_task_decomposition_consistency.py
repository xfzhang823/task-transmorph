from decimal import Decimal

import pytest

from task_transmorph import (
    BaselineEffortAllocation,
    BaselineSubtaskEffortEstimate,
    EffortQuantity,
    EffortUnit,
    OperationalDecomposition,
    OperationalSubtask,
    StageValidationError,
    TaskDecomposition,
    TaskOutputContract,
    TaskReference,
    TimeBasis,
    validate_task_decomposition_consistency,
)


def make_decomposition(*, zero=False):
    unit = EffortUnit.MINUTES
    basis = TimeBasis.PER_OPERATION
    values = (Decimal(0), Decimal(0)) if zero else (Decimal("0.1"), Decimal("0.2"))
    subtasks = tuple(
        OperationalSubtask(
            sequence_index=index,
            subtask_id=f"sub-{index}",
            subtask_name=f"Subtask {index}",
            baseline_effort=BaselineSubtaskEffortEstimate(
                expected_occurrences_per_task_output=(
                    Decimal("1.5") if index == 1 and not zero else Decimal(1)
                ),
                active_effort_per_occurrence=EffortQuantity(
                    value=value, unit=unit, time_basis=basis
                ),
                rationale="Planning estimate.",
            ),
        )
        for index, value in enumerate(values, start=1)
    )
    operational = OperationalDecomposition(
        task=TaskReference(task_name="Example task"),
        operational_subtasks=subtasks,
        task_output_contract=TaskOutputContract(
            output_unit="One completed example task",
            completion_boundary="The example task is complete.",
            source="application_inferred",
        ),
    )
    total = Decimal(0) if zero else Decimal("0.35")
    allocations = (
        ()
        if zero
        else tuple(
            BaselineEffortAllocation(
                subtask_id=subtask.subtask_id,
                weight_ratio=(
                    subtask.baseline_effort.expected_occurrences_per_task_output
                    * subtask.baseline_effort.active_effort_per_occurrence.value
                    / total
                ),
                allocation_source="estimated",
            )
            for subtask in subtasks
        )
    )
    return TaskDecomposition(
        operational_decomposition=operational,
        baseline_effort_allocations=allocations,
    )


def test_consistency_accepts_nested_operands_and_allocations():
    assert validate_task_decomposition_consistency(make_decomposition())


def test_consistency_rejects_allocation_ratio_mismatch():
    decomposition = make_decomposition()
    bad = decomposition.baseline_effort_allocations[0].model_copy(
        update={"weight_ratio": Decimal("0.1")}
    )
    with pytest.raises(StageValidationError, match="baseline allocation weight"):
        validate_task_decomposition_consistency(
            decomposition.model_copy(
                update={
                    "baseline_effort_allocations": (bad,)
                    + decomposition.baseline_effort_allocations[1:]
                }
            )
        )


def test_zero_nested_total_does_not_fabricate_allocations():
    assert validate_task_decomposition_consistency(make_decomposition(zero=True))
