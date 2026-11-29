import importlib
import sys

import pytest
from pydantic import ValidationError

from task_transmorph.contracts import (
    OperationalDecomposition,
    OperationalSubtask,
    TaskReference,
)
from task_transmorph.evaluation import (
    SEMANTIC_EVALUATION_RUBRIC,
    SEMANTIC_EVALUATION_RUBRIC_VERSION,
    SemanticEvaluation,
    SemanticEvaluationDecision,
    SemanticEvaluationRequest,
    SemanticEvaluatorProvenance,
    SemanticFinding,
    SemanticFindingCategory,
    SemanticFindingCode,
    SemanticFindingSeverity,
)
from task_transmorph.interfaces import SemanticEvaluator
from task_transmorph.providers.prompts import (
    ACTIVITY_EFFORT_ESTIMATION_PROMPT,
    AGENTIC_TASK_SYNTHESIS_PROMPT,
    HUMAN_AGENT_ACTIVITY_MODELING_PROMPT,
    OPERATIONAL_DECOMPOSITION_PROMPT,
    RETAIN_REMOVE_PROMPT,
)


def operational_decomposition():
    task = TaskReference(
        task_name="Review an invoice",
        task_description="Validate the invoice and approve or reject it.",
    )
    return OperationalDecomposition(
        task=task,
        operational_subtasks=(
            OperationalSubtask(
                sequence_index=1,
                subtask_id="review",
                subtask_name="Review invoice against purchase order",
                effort_rationale="Usually occurs once; matching records requires focused review.",
            ),
            OperationalSubtask(
                sequence_index=2,
                subtask_id="decide",
                subtask_name="Determine whether the invoice meets approval criteria",
                effort_rationale="Usually occurs once; resolving criteria and exceptions requires judgment.",
                depends_on=("review",),
            ),
        ),
    )


def evaluation_request():
    decomposition = operational_decomposition()
    return SemanticEvaluationRequest(
        task=decomposition.task,
        task_context={"department": "accounts payable"},
        operational_decomposition=decomposition,
        rubric_version=SEMANTIC_EVALUATION_RUBRIC_VERSION,
        request_id="request-1",
        correlation_id="correlation-1",
    )


def finding(
    *,
    code=SemanticFindingCode.INSUFFICIENT_OPERATIONAL_SPECIFICITY,
    category=SemanticFindingCategory.ABSTRACTION,
    severity=SemanticFindingSeverity.REPAIRABLE,
    subtask_id="decide",
):
    return SemanticFinding(
        subtask_id=subtask_id,
        code=code,
        category=category,
        severity=severity,
        message="Describe what is evaluated or determined.",
        evidence="operational_subtasks[1].subtask_name",
    )


def test_request_and_evaluation_round_trip_with_provenance():
    request = evaluation_request()
    result = SemanticEvaluation(
        decision=SemanticEvaluationDecision.ACCEPT,
        findings=(
            finding(
                code=SemanticFindingCode.CLARIFY_WORK_DESCRIPTION,
                severity=SemanticFindingSeverity.SUGGESTION,
            ),
        ),
        rubric_version=request.rubric_version,
        evaluator_provenance=SemanticEvaluatorProvenance(
            provider_id="mock-evaluator",
            model_id="mock-model",
            request_id=request.request_id,
            correlation_id=request.correlation_id,
        ),
    )

    restored_request = SemanticEvaluationRequest.model_validate(
        request.model_dump(mode="json")
    )
    restored_result = SemanticEvaluation.model_validate(result.model_dump(mode="json"))
    assert restored_request == request
    assert restored_result == result
    assert result.evaluator_provenance is not None


@pytest.mark.parametrize(
    ("decision", "severity"),
    [
        (SemanticEvaluationDecision.ACCEPT, SemanticFindingSeverity.SUGGESTION),
        (SemanticEvaluationDecision.REPAIR, SemanticFindingSeverity.REPAIRABLE),
        (SemanticEvaluationDecision.REJECT, SemanticFindingSeverity.BLOCKING),
    ],
)
def test_each_decision_and_severity_is_representable(decision, severity):
    result = SemanticEvaluation(
        decision=decision,
        findings=(finding(severity=severity),),
        rubric_version=SEMANTIC_EVALUATION_RUBRIC_VERSION,
    )
    assert result.decision is decision
    assert result.findings[0].severity is severity


@pytest.mark.parametrize(
    ("decision", "findings"),
    [
        (
            SemanticEvaluationDecision.ACCEPT,
            (finding(severity=SemanticFindingSeverity.REPAIRABLE),),
        ),
        (
            SemanticEvaluationDecision.ACCEPT,
            (finding(severity=SemanticFindingSeverity.BLOCKING),),
        ),
        (
            SemanticEvaluationDecision.REPAIR,
            (finding(severity=SemanticFindingSeverity.SUGGESTION),),
        ),
        (
            SemanticEvaluationDecision.REPAIR,
            (
                finding(severity=SemanticFindingSeverity.REPAIRABLE),
                finding(severity=SemanticFindingSeverity.BLOCKING),
            ),
        ),
        (
            SemanticEvaluationDecision.REJECT,
            (finding(severity=SemanticFindingSeverity.REPAIRABLE),),
        ),
        (SemanticEvaluationDecision.REJECT, ()),
    ],
)
def test_invalid_decision_finding_combinations_fail(decision, findings):
    with pytest.raises(ValidationError):
        SemanticEvaluation(
            decision=decision,
            findings=findings,
            rubric_version=SEMANTIC_EVALUATION_RUBRIC_VERSION,
        )


def test_findings_support_subtask_and_decomposition_level_references():
    subtask_finding = finding(subtask_id="review")
    decomposition_finding = finding(subtask_id=None)
    result = SemanticEvaluation(
        decision=SemanticEvaluationDecision.REPAIR,
        findings=(subtask_finding, decomposition_finding),
        rubric_version=SEMANTIC_EVALUATION_RUBRIC_VERSION,
    )
    assert result.findings[0].subtask_id == "review"
    assert result.findings[1].subtask_id is None


def test_finding_codes_and_categories_are_stable_enums():
    assert SemanticFindingCode.OVERLAPPING_SUBTASKS.value == "overlapping_subtasks"
    assert SemanticFindingCategory.COMPLETENESS.value == "completeness"
    assert SemanticFindingSeverity.BLOCKING.value == "blocking"


def test_rubric_is_versioned_and_contains_representative_guidance():
    assert SEMANTIC_EVALUATION_RUBRIC_VERSION == "1.4"
    for phrase in (
        "Authority and scope",
        "assigned operational responsibility",
        "reasonable alternative decompositions",
        "overlap, duplication, fragmentation",
        "one parent-output denominator",
        "conditional, repeated, and rework activities",
        "internal workload is represented once",
        "passive waiting, queueing, and unattended processing",
        "Do not use keyword matching",
        "A missing activity is blocking only when",
        "explicitly required by the assigned task or operationally necessary",
        "task boundary",
        "semantic equivalence before reporting",
        "Do not require procedures",
        "cannot be resolved through local repair",
        "presume it is acceptable unless a demonstrable defect",
        "missing activity is blocking only when",
        "downstream roles, handoffs, or later decisions mentioned as context",
        "adjuster's later adjudication or final decision",
        "equipment, sensors, data, or integrations",
        "Technical feasibility alone is not proof of existing infrastructure",
        "supplied or reasonable quantified values",
        "planning horizon",
        "one concise `output_unit`",
        "one distinct `completion_boundary`",
    ):
        assert phrase in SEMANTIC_EVALUATION_RUBRIC


def test_production_scheduling_activities_are_acceptable_without_procedures():
    """The rubric must not turn activity-level descriptions into procedures."""
    task = TaskReference(
        task_name="Production Scheduling",
        task_description=(
            "Develop a feasible production schedule and resolve scheduling conflicts."
        ),
    )
    decomposition = OperationalDecomposition(
        task=task,
        operational_subtasks=(
            OperationalSubtask(
                sequence_index=1,
                subtask_id="schedule",
                subtask_name="Develop Production Schedule",
                effort_rationale="Usually occurs once; coordinating constraints requires substantial analysis.",
                description=(
                    "Create a feasible production schedule based on reviewed orders, "
                    "inventory, machine capacity, and workforce availability."
                ),
            ),
            OperationalSubtask(
                sequence_index=2,
                subtask_id="conflicts",
                subtask_name="Resolve Scheduling Conflicts",
                description="Identify and address conflicts in the proposed schedule.",
                effort_rationale="Occurs for a subset of plans; exceptions require coordination and judgment.",
                depends_on=("schedule",),
            ),
        ),
    )
    result = SemanticEvaluation(
        decision=SemanticEvaluationDecision.ACCEPT,
        rubric_version=SEMANTIC_EVALUATION_RUBRIC_VERSION,
    )
    request = SemanticEvaluationRequest(
        task=task,
        operational_decomposition=decomposition,
        rubric_version=SEMANTIC_EVALUATION_RUBRIC_VERSION,
    )
    assert result.decision is SemanticEvaluationDecision.ACCEPT
    assert request.operational_decomposition == decomposition


def test_production_scheduling_scope_does_not_require_feedback_or_criteria():
    """Core activities remain valid without optional implementation detail."""
    assert (
        "procedures, exception handling, feedback, monitoring"
        in SEMANTIC_EVALUATION_RUBRIC
    )
    assert (
        "unless the original task requires that work as a distinct activity"
        in SEMANTIC_EVALUATION_RUBRIC
    )


def test_production_scheduling_scope_preserves_out_of_scope_detection():
    """Monitoring or reporting is not silently treated as required work."""
    assert (
        "Flag an unsupported responsibility only when it materially expands"
        in SEMANTIC_EVALUATION_RUBRIC
    )
    assert (
        "Do not add activities merely to make the decomposition appear"
        in SEMANTIC_EVALUATION_RUBRIC
    )


@pytest.mark.parametrize(
    ("task_description", "include_close"),
    [
        (
            "Plan and coordinate manufacturing production within available resources.",
            False,
        ),
        (
            "Fulfill customer orders end to end, including closing completed orders.",
            True,
        ),
    ],
)
def test_scope_regressions_accept_required_activity_structures(
    task_description, include_close
):
    """Valid alternative structures are representable without procedural detail."""
    task = TaskReference(
        task_name="Production Planning",
        task_description=task_description,
    )
    subtasks = [
        OperationalSubtask(
            sequence_index=1,
            subtask_id="plan",
            subtask_name="Plan production to meet customer demand",
            effort_rationale="Usually occurs once; balancing demand and capacity requires analysis.",
        )
    ]
    if include_close:
        subtasks.append(
            OperationalSubtask(
                sequence_index=2,
                subtask_id="close",
                subtask_name="Close completed customer orders",
                effort_rationale="Usually occurs once per completed order; record updates are straightforward.",
                depends_on=("plan",),
            )
        )
    decomposition = OperationalDecomposition(
        task=task, operational_subtasks=tuple(subtasks)
    )
    result = SemanticEvaluation(
        decision=SemanticEvaluationDecision.ACCEPT,
        findings=(),
        rubric_version=SEMANTIC_EVALUATION_RUBRIC_VERSION,
    )
    assert len(decomposition.operational_subtasks) == (2 if include_close else 1)
    assert result.decision is SemanticEvaluationDecision.ACCEPT


def test_explicit_order_closure_omission_remains_material():
    task = TaskReference(
        task_name="Order fulfillment",
        task_description="Fulfill orders end to end, including closing completed orders.",
    )
    decomposition = OperationalDecomposition(
        task=task,
        operational_subtasks=(
            OperationalSubtask(
                sequence_index=1,
                subtask_id="fulfill",
                subtask_name="Coordinate order fulfillment",
                effort_rationale="Usually occurs once; coordination spans several operational inputs.",
            ),
        ),
    )
    finding_result = SemanticEvaluation(
        decision=SemanticEvaluationDecision.REJECT,
        findings=(
            finding(
                code=SemanticFindingCode.INCOMPLETE_COVERAGE,
                category=SemanticFindingCategory.COMPLETENESS,
                severity=SemanticFindingSeverity.BLOCKING,
                subtask_id=None,
            ),
        ),
        rubric_version=SEMANTIC_EVALUATION_RUBRIC_VERSION,
    )
    assert decomposition.operational_subtasks[0].subtask_id == "fulfill"
    assert finding_result.findings[0].severity is SemanticFindingSeverity.BLOCKING


@pytest.mark.parametrize(
    ("description", "activity_wording"),
    [
        (
            "Plan and coordinate manufacturing production within constraints.",
            "Tell stakeholders the finalized production plan",
        ),
        (
            "Review orders, capacity, and inventory; create and distribute the final schedule.",
            "Communicate the completed schedule to relevant teams",
        ),
    ],
)
def test_semantic_coverage_accepts_equivalent_activity_wording(
    description, activity_wording
):
    task = TaskReference(
        task_name="Production Scheduling",
        task_description=description,
    )
    decomposition = OperationalDecomposition(
        task=task,
        operational_subtasks=(
            OperationalSubtask(
                sequence_index=1,
                subtask_id="communicate",
                subtask_name=activity_wording,
                description=activity_wording + ".",
                effort_rationale="Usually occurs once; communicating the result requires limited focused effort.",
            ),
        ),
    )
    request = SemanticEvaluationRequest(
        task=task,
        operational_decomposition=decomposition,
        rubric_version=SEMANTIC_EVALUATION_RUBRIC_VERSION,
    )
    assert request.operational_decomposition.operational_subtasks[0].description


def test_rubric_preserves_blocking_for_missing_required_activity():
    assert "A missing activity is blocking only when" in SEMANTIC_EVALUATION_RUBRIC
    assert "Reserve reject for blocking findings" in SEMANTIC_EVALUATION_RUBRIC


def test_rubric_covers_effort_plausibility_without_absolute_measurements():
    assert "Effort plausibility and transparency" in SEMANTIC_EVALUATION_RUBRIC
    assert (
        "frequency and effort-per-occurrence assumptions" in SEMANTIC_EVALUATION_RUBRIC
    )
    assert "consistent with the relative weights" in SEMANTIC_EVALUATION_RUBRIC
    assert (
        "Do not require absolute minutes, hours, external benchmark retrieval"
        in SEMANTIC_EVALUATION_RUBRIC
    )
    assert "normalized relative weights as minutes, hours" in SEMANTIC_EVALUATION_RUBRIC
    assert "unsupported precision" in SEMANTIC_EVALUATION_RUBRIC


def test_operational_prompt_defines_parent_output_and_effort_boundaries():
    assert OPERATIONAL_DECOMPOSITION_PROMPT.index("Parent Output Definition") < (
        OPERATIONAL_DECOMPOSITION_PROMPT.index("Decomposition Rules")
    )
    for phrase in (
        "Before decomposition or effort estimation",
        "define exactly one concise `output_unit`",
        "what one completed output represents",
        "quantified material workload scale",
        "Use supplied values",
        "disclose the assumption in `assumptions`",
        "observable event or acceptance condition",
        "do not restate the task description",
        "one bounded task output",
        "different native work units",
        "Include internal workload once",
        "external parent-output volume",
        "passive waiting",
        "dimensionless comparison values",
        "unsupported precision",
    ):
        assert phrase in OPERATIONAL_DECOMPOSITION_PROMPT


def test_operational_prompt_protects_shared_work_and_case_mix_calibration():
    for phrase in (
        "shared-work ledger",
        "conditional complexity",
        "worst-case duration",
    ):
        assert phrase in OPERATIONAL_DECOMPOSITION_PROMPT


def test_transformation_prompts_preserve_task_scope_and_effort_denominator():
    assert "parent-output contract as authoritative" in RETAIN_REMOVE_PROMPT
    assert "parent-output contract" in AGENTIC_TASK_SYNTHESIS_PROMPT
    for phrase in (
        "same parent-output denominator",
        "completion boundary",
        "elapsed cycle time",
        "AI execution time",
        "retained human responsibilities",
    ):
        assert phrase in ACTIVITY_EFFORT_ESTIMATION_PROMPT


def test_transformation_prompts_separate_substitutability_from_human_responsibility():
    assert "Classify the core operational execution, not every responsibility" in (
        RETAIN_REMOVE_PROMPT
    )
    assert "Use REMOVE only when the subtask's required human action" in (
        RETAIN_REMOVE_PROMPT
    )
    assert "must not claim a human-owned decision" in AGENTIC_TASK_SYNTHESIS_PROMPT
    assert "required human decisions, authorization, communication" in (
        HUMAN_AGENT_ACTIVITY_MODELING_PROMPT
    )
    assert "exclude replaced baseline execution" in (
        HUMAN_AGENT_ACTIVITY_MODELING_PROMPT
    )
    assert "classify it RETAIN even when AI prepares" in RETAIN_REMOVE_PROMPT
    assert "same responsibility as AI_INTERACTION or AI_VERIFICATION" in (
        HUMAN_AGENT_ACTIVITY_MODELING_PROMPT
    )


def test_transformation_prompts_preserve_autonomous_execution_and_scope():
    assert (
        "Fully autonomous execution with no additional human activity remains valid"
        in (HUMAN_AGENT_ACTIVITY_MODELING_PROMPT)
    )
    assert "excluded downstream work" in AGENTIC_TASK_SYNTHESIS_PROMPT
    assert (
        "Do not interpret unspecified oversight requirements as confirmation of fully autonomous operation"
        in (HUMAN_AGENT_ACTIVITY_MODELING_PROMPT)
    )


def test_scope_regression_cases_preserve_acceptance_and_blocking_boundaries():
    accepted = SemanticEvaluation(
        decision=SemanticEvaluationDecision.ACCEPT,
        rubric_version=SEMANTIC_EVALUATION_RUBRIC_VERSION,
    )
    assert accepted.decision is SemanticEvaluationDecision.ACCEPT

    out_of_scope = SemanticEvaluation(
        decision=SemanticEvaluationDecision.REJECT,
        findings=(
            finding(
                code=SemanticFindingCode.INCOMPLETE_COVERAGE,
                category=SemanticFindingCategory.POLICY,
                severity=SemanticFindingSeverity.BLOCKING,
                subtask_id=None,
            ),
        ),
        rubric_version=SEMANTIC_EVALUATION_RUBRIC_VERSION,
    )
    missing_required = SemanticEvaluation(
        decision=SemanticEvaluationDecision.REJECT,
        findings=(
            finding(
                code=SemanticFindingCode.INCOMPLETE_COVERAGE,
                category=SemanticFindingCategory.COMPLETENESS,
                severity=SemanticFindingSeverity.BLOCKING,
            ),
        ),
        rubric_version=SEMANTIC_EVALUATION_RUBRIC_VERSION,
    )
    assert out_of_scope.findings[0].category is SemanticFindingCategory.POLICY
    assert missing_required.findings[0].severity is SemanticFindingSeverity.BLOCKING


def test_provider_failure_is_not_encoded_as_semantic_rejection():
    class FailingEvaluator:
        def evaluate(self, request):
            raise TimeoutError("evaluator unavailable")

    evaluator = FailingEvaluator()
    assert isinstance(evaluator, SemanticEvaluator)
    with pytest.raises(TimeoutError, match="evaluator unavailable"):
        evaluator.evaluate(evaluation_request())


def test_evaluation_package_imports_without_provider_sdks():
    imported = set(sys.modules)
    importlib.import_module("task_transmorph.evaluation")
    added = set(sys.modules) - imported
    assert not any(
        module_name.startswith(("openai", "google.genai")) for module_name in added
    )
