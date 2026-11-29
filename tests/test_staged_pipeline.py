from decimal import Decimal

from task_transmorph import (
    AbsoluteEffortInput,
    AgenticTask,
    AgenticTaskSynthesis,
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
    TaskOutputContract,
    RetainRemoveClassification,
    SupportWorkInput,
    SupportWorkInputs,
    TaskReference,
    TimeBasis,
    TransformationClassification,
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
                    active_effort_per_occurrence=EffortQuantity(value=30, unit=UNIT, time_basis=PER_OPERATION),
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
                    active_effort_per_occurrence=EffortQuantity(value=40, unit=UNIT, time_basis=PER_OPERATION),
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
                    active_effort_per_occurrence=EffortQuantity(value=30, unit=UNIT, time_basis=PER_OPERATION),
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
    assert result.retained_human_work.value + result.gross_removed_work.value == result.w0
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
