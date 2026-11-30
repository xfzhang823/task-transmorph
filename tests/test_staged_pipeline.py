from decimal import Decimal

import pytest

from task_transmorph import (
    AbsoluteEffortInput,
    AccountingInvariantError,
    ActivityEffortEstimate,
    ActivityEffortEstimation,
    AgenticTask,
    AgenticTaskSynthesis,
    BaselineEffortAllocation,
    BaselineSubtaskEffortEstimate,
    ClassifiedSubtask,
    EffortQuantity,
    EffortUnit,
    HumanAgentActivity,
    HumanAgentActivityCategory,
    HumanAgentActivityModel,
    NormalizedAccountingInput,
    OperationalDecomposition,
    OperationalSubtask,
    RetainRemoveClassification,
    SupportWorkInput,
    SupportWorkInputs,
    TaskDecomposition,
    TaskOutputContract,
    TaskReference,
    TimeBasis,
    TransformationClassification,
    TransformationProposalRequest,
    recompute_transformation,
)
from task_transmorph.application.staged_pipeline import _run_staged_pipeline

TASK = TaskReference(
    task_id="task-1",
    task_name="Process account update",
    task_description="Process a customer account update request.",
)
UNIT = EffortUnit.EFFORT
PER_OPERATION = TimeBasis.PER_OPERATION


def absolute_amount(value):
    return SupportWorkInput(
        value=value,
        basis="absolute_effort",
        unit=UNIT,
        time_basis=PER_OPERATION,
    )


def normalized_amount(value):
    return SupportWorkInput(value=value, basis="normalized_contribution")


def make_operational():
    return OperationalDecomposition(
        task=TASK,
        task_output_contract=TaskOutputContract(
            output_unit="One account update processed",
            completion_boundary="The account record is updated.",
            source="provider_inferred",
        ),
        operational_subtasks=(
            OperationalSubtask(
                sequence_index=1,
                subtask_id="sub-1",
                subtask_name="Receive account request",
                description="Log the incoming customer request.",
                baseline_effort=BaselineSubtaskEffortEstimate(
                    expected_occurrences_per_task_output=1,
                    active_effort_per_occurrence=EffortQuantity(
                        value=30, unit=UNIT, time_basis=PER_OPERATION
                    ),
                    rationale="Usually occurs once.",
                ),
            ),
            OperationalSubtask(
                sequence_index=2,
                subtask_id="sub-2",
                subtask_name="Verify requester identity",
                description="Confirm the requester is authorized.",
                baseline_effort=BaselineSubtaskEffortEstimate(
                    expected_occurrences_per_task_output=1,
                    active_effort_per_occurrence=EffortQuantity(
                        value=40, unit=UNIT, time_basis=PER_OPERATION
                    ),
                    rationale="Usually occurs once.",
                ),
                depends_on=("sub-1",),
            ),
            OperationalSubtask(
                sequence_index=3,
                subtask_id="sub-3",
                subtask_name="Update account record",
                description="Apply the approved account change.",
                baseline_effort=BaselineSubtaskEffortEstimate(
                    expected_occurrences_per_task_output=1,
                    active_effort_per_occurrence=EffortQuantity(
                        value=30, unit=UNIT, time_basis=PER_OPERATION
                    ),
                    rationale="Usually occurs once.",
                ),
                depends_on=("sub-2",),
            ),
        ),
    )


def make_absolute_accounting():
    return AbsoluteEffortInput(
        baseline_human_effort=EffortQuantity(
            value=100, unit=UNIT, time_basis=PER_OPERATION
        ),
        retained_human_work=EffortQuantity(
            value=60, unit=UNIT, time_basis=PER_OPERATION
        ),
        gross_removed_work=EffortQuantity(
            value=40, unit=UNIT, time_basis=PER_OPERATION
        ),
    )


def make_normalized_accounting():
    return NormalizedAccountingInput(
        retained_work_ratio=Decimal("0.60"),
        gross_removed_work_ratio=Decimal("0.40"),
    )


def make_agentic():
    return AgenticTaskSynthesis(
        task=TASK,
        agentic_tasks=(
            AgenticTask(
                agentic_task_id="AGT001",
                agentic_task_name="Prepare account assessment",
                description="Assess the account update request.",
                source_subtask_ids=("sub-2",),
                required_inputs=("account request",),
                expected_outputs=("assessment",),
            ),
        ),
    )


def make_human_activities():
    return HumanAgentActivityModel(
        task=TASK,
        activities=(
            HumanAgentActivity(
                activity_id="HAA001",
                activity_name="Verify assessment",
                description="Review the agent assessment.",
                category=HumanAgentActivityCategory.AI_VERIFICATION,
                agentic_task_ids=("AGT001",),
                trigger="The agent completes the assessment.",
                expected_action="Accept or correct the assessment.",
            ),
        ),
    )


def make_classification(*, with_effort=True):
    def quantity(value):
        return EffortQuantity(value=value, unit=UNIT, time_basis=PER_OPERATION)

    return RetainRemoveClassification(
        task=TASK,
        classified_subtasks=(
            ClassifiedSubtask(
                subtask_id="sub-1",
                classification=TransformationClassification.RETAIN,
                effort=quantity(30) if with_effort else None,
                baseline_effort_ratio=Decimal("0.30") if not with_effort else None,
            ),
            ClassifiedSubtask(
                subtask_id="sub-2",
                classification=TransformationClassification.REMOVE,
                effort=quantity(40) if with_effort else None,
                baseline_effort_ratio=Decimal("0.40") if not with_effort else None,
            ),
            ClassifiedSubtask(
                subtask_id="sub-3",
                classification=TransformationClassification.RETAIN,
                effort=quantity(30) if with_effort else None,
                baseline_effort_ratio=Decimal("0.30") if not with_effort else None,
            ),
        ),
    )


def make_activity_effort(value=5):
    return ActivityEffortEstimation(
        task=TASK,
        activity_effort_estimates=(
            ActivityEffortEstimate(
                activity_id="HAA001",
                expected_occurrences_per_task_output=1,
                active_effort_per_occurrence=EffortQuantity(
                    value=value, unit=UNIT, time_basis=PER_OPERATION
                ),
                rationale="One verification per completed output.",
            ),
        ),
    )


def make_task_decomposition():
    return TaskDecomposition(
        operational_decomposition=make_operational(),
        baseline_effort_allocations=(
            BaselineEffortAllocation(subtask_id="sub-1", weight_ratio=Decimal("0.3")),
            BaselineEffortAllocation(subtask_id="sub-2", weight_ratio=Decimal("0.4")),
            BaselineEffortAllocation(subtask_id="sub-3", weight_ratio=Decimal("0.3")),
        ),
    )


def make_recompute_request(task_decomposition=None):
    return TransformationProposalRequest(
        task_decomposition=task_decomposition or make_task_decomposition(),
    )


def test_recompute_transformation_regenerates_stale_allocations_without_provider():
    stale = make_task_decomposition().model_copy(
        update={
            "baseline_effort_allocations": (
                BaselineEffortAllocation(
                    subtask_id="sub-1", weight_ratio=Decimal("0.9")
                ),
                BaselineEffortAllocation(
                    subtask_id="sub-2", weight_ratio=Decimal("0.05")
                ),
                BaselineEffortAllocation(
                    subtask_id="sub-3", weight_ratio=Decimal("0.05")
                ),
            )
        }
    )
    edited = stale.model_copy(
        update={
            "operational_decomposition": stale.operational_decomposition.model_copy(
                update={
                    "operational_subtasks": tuple(
                        subtask.model_copy(
                            update={
                                "baseline_effort": subtask.baseline_effort.model_copy(
                                    update={
                                        "active_effort_per_occurrence": EffortQuantity(
                                            value=60
                                            if subtask.subtask_id == "sub-1"
                                            else subtask.baseline_effort.active_effort_per_occurrence.value,
                                            unit=UNIT,
                                            time_basis=PER_OPERATION,
                                        )
                                    }
                                )
                            }
                        )
                        for subtask in stale.operational_decomposition.operational_subtasks
                    )
                }
            )
        }
    )
    result = recompute_transformation(
        make_recompute_request(edited),
        make_classification(),
        make_agentic(),
        make_human_activities(),
        make_activity_effort(),
        accounting_mode="absolute",
        user_provided_baseline_effort=EffortQuantity(
            value=100, unit=UNIT, time_basis=PER_OPERATION
        ),
    )

    assert result.task_decomposition.baseline_effort_allocations[
        0
    ].weight_ratio == Decimal(60) / Decimal(130)
    assert result.accounting.w0 == Decimal(100)
    assert result.accounting.w1 == Decimal("74.23076923076923076923076923")


def test_recompute_transformation_reflects_classification_edit():
    edited = make_classification().model_copy(
        update={
            "classified_subtasks": tuple(
                item.model_copy(
                    update={"classification": TransformationClassification.REMOVE}
                )
                if item.subtask_id == "sub-1"
                else item
                for item in make_classification().classified_subtasks
            )
        }
    )
    synthesis = make_agentic().model_copy(
        update={
            "agentic_tasks": (
                make_agentic()
                .agentic_tasks[0]
                .model_copy(update={"source_subtask_ids": ("sub-1", "sub-2")}),
            )
        }
    )
    result = recompute_transformation(
        make_recompute_request(),
        edited,
        synthesis,
        make_human_activities(),
        make_activity_effort(),
        accounting_mode="absolute",
        user_provided_baseline_effort=EffortQuantity(
            value=100, unit=UNIT, time_basis=PER_OPERATION
        ),
    )

    assert result.accounting.retained_human_work.value == Decimal(30)
    assert result.accounting.w1 == Decimal(35)


def test_recompute_transformation_reflects_activity_effort_edit():
    result = recompute_transformation(
        make_recompute_request(),
        make_classification(),
        make_agentic(),
        make_human_activities(),
        make_activity_effort(value=9),
        accounting_mode="absolute",
        user_provided_baseline_effort=EffortQuantity(
            value=100, unit=UNIT, time_basis=PER_OPERATION
        ),
    )

    assert result.accounting.added_human_work.value == Decimal(9)
    assert result.accounting.w1 == Decimal(69)


def test_recompute_transformation_supports_normalized_accounting():
    result = recompute_transformation(
        make_recompute_request(),
        make_classification(with_effort=False),
        make_agentic(),
        make_human_activities(),
        make_activity_effort(),
        accounting_mode="normalized",
    )

    assert result.accounting.w0 == Decimal(1)
    assert result.accounting.w1 == Decimal("0.65")


def test_recompute_transformation_rejects_zero_bottom_up_denominator():
    zero = make_task_decomposition().model_copy(
        update={
            "operational_decomposition": make_operational().model_copy(
                update={
                    "operational_subtasks": tuple(
                        subtask.model_copy(
                            update={
                                "baseline_effort": subtask.baseline_effort.model_copy(
                                    update={
                                        "active_effort_per_occurrence": EffortQuantity(
                                            value=0, unit=UNIT, time_basis=PER_OPERATION
                                        )
                                    }
                                )
                            }
                        )
                        for subtask in make_operational().operational_subtasks
                    )
                }
            )
        }
    )
    with pytest.raises(AccountingInvariantError):
        recompute_transformation(
            make_recompute_request(zero),
            make_classification(with_effort=False),
            make_agentic(),
            make_human_activities(),
            make_activity_effort(),
            accounting_mode="normalized",
        )


def test_recompute_transformation_rejects_invalid_activity_reference():
    invalid = make_activity_effort().model_copy(
        update={
            "activity_effort_estimates": (
                make_activity_effort()
                .activity_effort_estimates[0]
                .model_copy(update={"activity_id": "unknown"}),
            )
        }
    )
    with pytest.raises(Exception, match="unknown activities"):
        recompute_transformation(
            make_recompute_request(),
            make_classification(),
            make_agentic(),
            make_human_activities(),
            invalid,
            accounting_mode="absolute",
            user_provided_baseline_effort=EffortQuantity(
                value=100, unit=UNIT, time_basis=PER_OPERATION
            ),
        )


def test_staged_pipeline_preserves_canonical_absolute_accounting():
    result = _run_staged_pipeline(
        make_operational(),
        make_classification(),
        make_absolute_accounting(),
        support_work=SupportWorkInputs(
            ai_interaction=absolute_amount(8),
            ai_verification=absolute_amount(6),
        ),
    )
    assert result.w0 == Decimal(100)
    assert result.w1 == Decimal(74)


def test_staged_pipeline_preserves_canonical_normalized_accounting():
    result = _run_staged_pipeline(
        make_operational(),
        make_classification(with_effort=False),
        make_normalized_accounting(),
        support_work=SupportWorkInputs(
            ai_interaction=normalized_amount("0.08"),
            ai_verification=normalized_amount("0.06"),
        ),
    )
    assert result.w0 == Decimal(1)
    assert result.w1 == Decimal("0.74")


def test_staged_pipeline_preserves_frozen_baseline_partition_with_support_work():
    operational = make_operational().model_copy(
        update={
            "operational_subtasks": tuple(
                subtask.model_copy(
                    update={
                        "baseline_effort": subtask.baseline_effort.model_copy(
                            update={
                                "active_effort_per_occurrence": EffortQuantity(
                                    value=value, unit=UNIT, time_basis=PER_OPERATION
                                )
                            }
                        ),
                    }
                )
                for subtask, value in zip(
                    make_operational().operational_subtasks, (40, 20, 60)
                )
            )
        }
    )
    classification = RetainRemoveClassification(
        task=TASK,
        classified_subtasks=(
            ClassifiedSubtask(
                subtask_id="sub-1",
                classification=TransformationClassification.RETAIN,
                effort=EffortQuantity(value=40, unit=UNIT, time_basis=PER_OPERATION),
            ),
            ClassifiedSubtask(
                subtask_id="sub-2",
                classification=TransformationClassification.REMOVE,
                effort=EffortQuantity(value=20, unit=UNIT, time_basis=PER_OPERATION),
            ),
            ClassifiedSubtask(
                subtask_id="sub-3",
                classification=TransformationClassification.REMOVE,
                effort=EffortQuantity(value=60, unit=UNIT, time_basis=PER_OPERATION),
            ),
        ),
    )
    accounting = AbsoluteEffortInput(
        baseline_human_effort=EffortQuantity(
            value=120, unit=UNIT, time_basis=PER_OPERATION
        ),
        retained_human_work=EffortQuantity(
            value=40, unit=UNIT, time_basis=PER_OPERATION
        ),
        gross_removed_work=EffortQuantity(
            value=80, unit=UNIT, time_basis=PER_OPERATION
        ),
    )

    result = _run_staged_pipeline(
        operational,
        classification,
        accounting,
        support_work=SupportWorkInputs(
            ai_interaction=absolute_amount(15),
            ai_verification=absolute_amount(0),
        ),
    )

    assert result.retained_human_work.value == Decimal(40)
    assert result.gross_removed_work.value == Decimal(80)
    assert result.baseline_human_effort.value == Decimal(120)
    assert result.added_human_work.value == Decimal(15)
    assert result.net_human_effort.value == Decimal(55)
    assert (
        result.retained_human_work.value + result.gross_removed_work.value == result.w0
    )
    assert result.gross_removed_work.value != result.added_human_work.value
    assert result.w1 == result.retained_human_work.value + result.added_human_work.value


def test_required_approval_remains_retained_when_ai_support_is_added():
    """Continuing approval is baseline RETAIN; AI support is incremental."""
    operational = make_operational()
    classification = RetainRemoveClassification(
        task=TASK,
        classified_subtasks=(
            ClassifiedSubtask(
                subtask_id="sub-1",
                classification=TransformationClassification.REMOVE,
                effort=EffortQuantity(value=30, unit=UNIT, time_basis=PER_OPERATION),
            ),
            ClassifiedSubtask(
                subtask_id="sub-2",
                classification=TransformationClassification.RETAIN,
                effort=EffortQuantity(value=60, unit=UNIT, time_basis=PER_OPERATION),
            ),
            ClassifiedSubtask(
                subtask_id="sub-3",
                classification=TransformationClassification.REMOVE,
                effort=EffortQuantity(value=10, unit=UNIT, time_basis=PER_OPERATION),
            ),
        ),
    )
    accounting = AbsoluteEffortInput(
        baseline_human_effort=EffortQuantity(
            value=100, unit=UNIT, time_basis=PER_OPERATION
        ),
        retained_human_work=EffortQuantity(
            value=60, unit=UNIT, time_basis=PER_OPERATION
        ),
        gross_removed_work=EffortQuantity(
            value=40, unit=UNIT, time_basis=PER_OPERATION
        ),
    )

    result = _run_staged_pipeline(
        operational,
        classification,
        accounting,
        support_work=SupportWorkInputs(
            ai_interaction=absolute_amount(0),
            ai_verification=absolute_amount(5),
        ),
    )

    assert result.retained_human_work.value == Decimal(60)
    assert result.gross_removed_work.value == Decimal(40)
    assert result.ai_verification_work.value == Decimal(5)
    assert result.added_human_work.value == Decimal(5)
    assert result.w1 == Decimal(65)
