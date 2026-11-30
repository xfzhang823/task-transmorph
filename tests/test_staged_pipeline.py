from decimal import Decimal

import pytest
from pydantic import ValidationError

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
    IncompatibleEffortUnitError,
    NormalizedAccountingInput,
    OperationalDecomposition,
    OperationalSubtask,
    ProvenanceRef,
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


def make_operational(*, unit=UNIT, time_basis=PER_OPERATION):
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
                        value=30, unit=unit, time_basis=time_basis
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
                        value=40, unit=unit, time_basis=time_basis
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
                        value=30, unit=unit, time_basis=time_basis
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


def make_activity_effort(value=5, *, unit=UNIT, time_basis=PER_OPERATION):
    return ActivityEffortEstimation(
        task=TASK,
        activity_effort_estimates=(
            ActivityEffortEstimate(
                activity_id="HAA001",
                expected_occurrences_per_task_output=1,
                active_effort_per_occurrence=EffortQuantity(
                    value=value, unit=unit, time_basis=time_basis
                ),
                rationale="One verification per completed output.",
            ),
        ),
    )


def make_task_decomposition(*, unit=UNIT, time_basis=PER_OPERATION):
    return TaskDecomposition(
        operational_decomposition=make_operational(unit=unit, time_basis=time_basis),
        baseline_effort_allocations=(
            BaselineEffortAllocation(subtask_id="sub-1", weight_ratio=Decimal("0.3")),
            BaselineEffortAllocation(subtask_id="sub-2", weight_ratio=Decimal("0.4")),
            BaselineEffortAllocation(subtask_id="sub-3", weight_ratio=Decimal("0.3")),
        ),
    )


def make_recompute_request(
    task_decomposition=None, *, unit=UNIT, time_basis=PER_OPERATION
):
    return TransformationProposalRequest(
        task_decomposition=task_decomposition
        or make_task_decomposition(unit=unit, time_basis=time_basis),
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


def test_recompute_transformation_is_idempotent_and_does_not_rescale_prior_output():
    request = make_recompute_request()
    classification = make_classification()
    synthesis = make_agentic()
    activities = make_human_activities()
    estimation = make_activity_effort()
    baseline = EffortQuantity(value=100, unit=UNIT, time_basis=PER_OPERATION)

    first = recompute_transformation(
        request,
        classification,
        synthesis,
        activities,
        estimation,
        accounting_mode="absolute",
        user_provided_baseline_effort=baseline,
    )
    repeated = recompute_transformation(
        first.task_decomposition
        and TransformationProposalRequest(task_decomposition=first.task_decomposition),
        first.retain_remove_classification,
        first.agentic_task_synthesis,
        first.human_agent_activity_modeling,
        first.activity_effort_estimation,
        accounting_mode="absolute",
        user_provided_baseline_effort=baseline,
    )

    assert repeated.accounting == first.accounting
    assert repeated.task_decomposition.baseline_effort_allocations == (
        first.task_decomposition.baseline_effort_allocations
    )
    assert all(
        item.baseline_effort is not None
        and item.baseline_effort.active_effort_per_occurrence.value
        in (Decimal(30), Decimal(40))
        for item in repeated.task_decomposition.operational_decomposition.operational_subtasks
        if item.subtask_id != "sub-3"
    )

    rescaled = recompute_transformation(
        request,
        classification,
        synthesis,
        activities,
        estimation,
        accounting_mode="absolute",
        user_provided_baseline_effort=EffortQuantity(
            value=200, unit=UNIT, time_basis=PER_OPERATION
        ),
    )
    assert rescaled.accounting.w0 == Decimal(200)
    assert rescaled.accounting.w1 == Decimal("125.0")
    assert rescaled.task_decomposition.baseline_effort_allocations[
        0
    ].effort.value == Decimal(60)


def test_recompute_transformation_converts_compatible_units_and_preserves_time_basis():
    result = recompute_transformation(
        make_recompute_request(unit=EffortUnit.MINUTES),
        make_classification(),
        make_agentic(),
        make_human_activities(),
        make_activity_effort(value=60, unit=EffortUnit.MINUTES),
        accounting_mode="absolute",
        user_provided_baseline_effort=EffortQuantity(
            value=100, unit=EffortUnit.HOURS, time_basis=PER_OPERATION
        ),
    )

    assert result.accounting.added_human_work.value == Decimal(1)
    assert result.accounting.added_human_work.unit is EffortUnit.HOURS
    assert result.accounting.added_human_work.time_basis is PER_OPERATION
    assert abs(result.accounting.w1 - Decimal(61)) < Decimal("1e-24")


def test_recompute_transformation_rejects_incompatible_time_basis():
    with pytest.raises(IncompatibleEffortUnitError, match="share a time basis"):
        recompute_transformation(
            make_recompute_request(),
            make_classification(),
            make_agentic(),
            make_human_activities(),
            make_activity_effort(),
            accounting_mode="absolute",
            user_provided_baseline_effort=EffortQuantity(
                value=100, unit=UNIT, time_basis=TimeBasis.PER_DAY
            ),
        )


@pytest.mark.parametrize("value", [0, -1])
def test_recompute_transformation_rejects_invalid_user_provided_baseline(value):
    if value < 0:
        with pytest.raises(ValidationError, match="cannot be negative"):
            EffortQuantity(value=value, unit=UNIT, time_basis=PER_OPERATION)
        return

    with pytest.raises(Exception, match="baseline W0 must be positive"):
        recompute_transformation(
            make_recompute_request(),
            make_classification(),
            make_agentic(),
            make_human_activities(),
            make_activity_effort(),
            accounting_mode="absolute",
            user_provided_baseline_effort=EffortQuantity(
                value=value, unit=UNIT, time_basis=PER_OPERATION
            ),
        )


def test_recompute_transformation_preserves_provenance_across_accounting_modes():
    absolute = recompute_transformation(
        make_recompute_request(),
        make_classification(),
        make_agentic(),
        make_human_activities(),
        make_activity_effort(),
        accounting_mode="absolute",
        user_provided_baseline_effort=EffortQuantity(
            value=100, unit=UNIT, time_basis=PER_OPERATION
        ),
    )
    normalized = recompute_transformation(
        make_recompute_request(),
        make_classification(with_effort=False),
        make_agentic(),
        make_human_activities(),
        make_activity_effort(),
        accounting_mode="normalized",
    )

    assert absolute.baseline_calibration_source == "supplied"
    assert normalized.baseline_calibration_source == "baseline_bottom_up"
    assert all(
        item.allocation_source == "estimated"
        for item in absolute.task_decomposition.baseline_effort_allocations
    )
    assert all(
        item.allocation_source == "estimated"
        for item in normalized.task_decomposition.baseline_effort_allocations
    )


def test_task_decomposition_json_round_trip_preserves_canonical_nested_contracts():
    reference = ProvenanceRef(kind="source", value="baseline-record-1")
    decomposition = make_task_decomposition().model_copy(
        update={"provenance_refs": (reference,)}
    )

    restored = TaskDecomposition.model_validate_json(decomposition.model_dump_json())

    assert restored == decomposition
    assert (
        restored.operational_decomposition.task
        == decomposition.operational_decomposition.task
    )
    assert (
        restored.operational_decomposition.operational_subtasks
        == decomposition.operational_decomposition.operational_subtasks
    )
    assert restored.operational_decomposition.operational_subtasks[
        0
    ].baseline_effort.active_effort_per_occurrence == EffortQuantity(
        value=30, unit=UNIT, time_basis=PER_OPERATION
    )
    assert (
        restored.baseline_effort_allocations
        == decomposition.baseline_effort_allocations
    )
    assert restored.provenance_refs == (reference,)


def test_transformation_result_json_round_trip_preserves_stages_provenance_and_accounting():
    task_decomposition = make_task_decomposition().model_copy(
        update={
            "provenance_refs": (
                ProvenanceRef(kind="source", value="baseline-record-1"),
            )
        }
    )
    classification = make_classification().model_copy(
        update={
            "provenance_refs": (
                ProvenanceRef(kind="source", value="classification-record-1"),
            )
        }
    )
    result = recompute_transformation(
        make_recompute_request(task_decomposition),
        classification,
        make_agentic(),
        make_human_activities(),
        make_activity_effort(),
        accounting_mode="absolute",
        user_provided_baseline_effort=EffortQuantity(
            value=100, unit=UNIT, time_basis=PER_OPERATION
        ),
    )

    restored = type(result).model_validate_json(result.model_dump_json())

    assert restored == result
    assert restored.task_decomposition.operational_decomposition.task == TASK
    assert tuple(
        item.subtask_id
        for item in restored.retain_remove_classification.classified_subtasks
    ) == ("sub-1", "sub-2", "sub-3")
    assert (
        restored.task_decomposition.baseline_effort_allocations
        == result.task_decomposition.baseline_effort_allocations
    )
    assert restored.provenance_refs == result.provenance_refs
    assert restored.accounting.model_dump(mode="json") == result.accounting.model_dump(
        mode="json"
    )
    assert restored.accounting.w0 == Decimal(100)
    assert restored.accounting.w1 == Decimal(65)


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
