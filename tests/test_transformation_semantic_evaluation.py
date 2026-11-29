from decimal import Decimal

import pytest
from test_task_transformation_boundaries import (
    BoundaryProvider,
    task_request,
    transform_request,
)

from task_transmorph import (
    SemanticEvaluation,
    SemanticEvaluationDecision,
    SemanticFinding,
    SemanticFindingCategory,
    SemanticFindingCode,
    SemanticFindingSeverity,
    TransformationSemanticCriterion,
    TransformationSemanticEvaluationRequest,
    decompose_task,
    decompose_transformation,
)
from task_transmorph.errors import SemanticEvaluatorContractError
from task_transmorph.evaluation.rubric import (
    TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC,
    TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC_VERSION,
)
from task_transmorph.providers._semantic import semantic_evaluation_prompt


class StubTransformationEvaluator:
    def __init__(self, result):
        self.result = result
        self.requests = []

    def evaluate(self, request):
        self.requests.append(request)
        return self.result


def finding(criterion, message, references=("HAA001",)):
    return SemanticFinding(
        code=SemanticFindingCode.CLARIFY_WORK_DESCRIPTION,
        category=SemanticFindingCategory.COMPLETENESS,
        severity=SemanticFindingSeverity.REPAIRABLE,
        criterion=criterion,
        affected_references=references,
        evidence="The supplied transformation records the responsibility without corresponding W1 effort.",
        message=message,
    )


def evaluation(*findings):
    return SemanticEvaluation(
        decision=(
            SemanticEvaluationDecision.REPAIR
            if findings
            else SemanticEvaluationDecision.ACCEPT
        ),
        findings=findings,
        rubric_version=TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC_VERSION,
    )


def run(result):
    provider = BoundaryProvider()
    baseline = decompose_task(task_request(), provider)
    evaluator = StubTransformationEvaluator(result)
    transformed = decompose_transformation(
        transform_request(baseline), provider, evaluator=evaluator
    )
    return transformed, evaluator.requests[0]


def test_transformation_semantic_checkpoint_preserves_separate_contexts():
    _, request = run(evaluation())

    assert request.task_context == {
        "existing_equipment": "barcode scanners are deployed"
    }
    assert request.transformation_context == {
        "requested_change": "add agent-assisted triage"
    }


@pytest.mark.parametrize(
    ("criterion", "message"),
    [
        (
            TransformationSemanticCriterion.HUMAN_RESPONSIBILITY_COMPLETENESS,
            "Invoice authorization decision effort is not represented in W1.",
        ),
        (
            TransformationSemanticCriterion.HUMAN_RESPONSIBILITY_COMPLETENESS,
            "Constraint adjustment judgment is omitted; only communication is counted.",
        ),
        (
            TransformationSemanticCriterion.DOUBLE_COUNTING,
            "The added verification duplicates retained baseline review effort.",
        ),
        (
            TransformationSemanticCriterion.ACTIVE_HUMAN_EFFORT,
            "The estimate includes passive waiting for autonomous agent execution.",
        ),
        (
            TransformationSemanticCriterion.TASK_BOUNDARY,
            "The activity includes downstream adjudication excluded by the parent contract.",
        ),
    ],
)
def test_transformation_findings_are_exposed_without_mutating_accounting(
    criterion, message
):
    transformed, request = run(evaluation(finding(criterion, message)))

    assert transformed.accounting.w0 == Decimal(100)
    assert transformed.accounting.w1 == Decimal(74)
    assert transformed.semantic_evaluation.findings[0].criterion is criterion
    assert transformed.semantic_evaluation.findings[0].message == message
    assert request.task == transformed.task_decomposition.operational_decomposition.task
    assert (
        request.task_decomposition.operational_decomposition.parent_output_contract
        == transformed.task_decomposition.operational_decomposition.parent_output_contract
    )
    assert request.accounting == transformed.accounting
    assert isinstance(request, TransformationSemanticEvaluationRequest)


def test_valid_transformation_is_evaluated_once_and_accepted():
    transformed, _ = run(evaluation())

    assert transformed.semantic_evaluation.decision is SemanticEvaluationDecision.ACCEPT
    assert transformed.semantic_evaluation.findings == ()


def test_reasonable_model_generated_occurrence_assumptions_are_not_rejected():
    transformed, request = run(evaluation())

    estimate = request.activity_effort_estimation.activity_effort_estimates[0]
    assert estimate.expected_occurrences_per_parent_output == Decimal(1)
    assert transformed.semantic_evaluation.decision is SemanticEvaluationDecision.ACCEPT


def test_transformation_prompt_is_cross_stage_only():
    _, request = run(evaluation())

    prompt = semantic_evaluation_prompt(request)

    assert "cross-stage semantic consistency" in prompt
    assert "Do not reevaluate baseline operational completeness" in prompt
    assert "Do not recommend additional automation" in prompt
    assert "Do not redesign or modify the baseline" in prompt


def test_transformation_findings_require_evidence():
    result = finding(
        TransformationSemanticCriterion.HUMAN_RESPONSIBILITY_COMPLETENESS,
        "Authorization effort is omitted from W1.",
    )
    result = result.model_copy(update={"evidence": None})

    with pytest.raises(SemanticEvaluatorContractError, match="include evidence"):
        run(evaluation(result))


def test_transformation_rubric_requires_grounded_cross_stage_findings():
    assert (
        "concrete cross-stage inconsistency"
        in TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC
    )
    assert "Do not emit generic automation recommendations" in (
        TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC
    )
    assert (
        "baseline operational completeness" in TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC
    )
    assert "INFRASTRUCTURE_ASSUMPTIONS" in TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC
    assert "OVERSIGHT_ASSUMPTIONS" in TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC
