import json
from types import SimpleNamespace

import pytest
from test_evaluation_contracts import evaluation_request, finding
from test_task_transformation_boundaries import (
    BoundaryProvider,
    task_request,
    transform_request,
)

from task_transmorph import decompose_task, decompose_transformation
from task_transmorph.contracts.provider import (
    ActivityEffortEstimationRequest,
    RetainRemoveClassificationRequest,
    TransformationProposalRequest,
)
from task_transmorph.errors import (
    ProviderAuthenticationError,
    ProviderExecutionError,
    ProviderOutputError,
)
from task_transmorph.evaluation import (
    SEMANTIC_EVALUATION_RUBRIC_VERSION,
    TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC_VERSION,
    SemanticEvaluation,
    SemanticEvaluationDecision,
    SemanticFindingCode,
    SemanticFindingSeverity,
    TransformationSemanticEvaluationRequest,
)
from task_transmorph.providers._shared import stage_payload
from task_transmorph.providers.deepseek import (
    DeepSeekDecompositionProvider,
    DeepSeekProviderConfig,
)
from task_transmorph.providers.gemini import (
    GeminiDecompositionProvider,
    GeminiProviderConfig,
)
from task_transmorph.providers.openai import (
    DEFAULT_OPENAI_MODEL,
    DEFAULT_TRANSFORMATION_EVALUATOR_MODEL,
    OpenAIDecompositionProvider,
    OpenAIProviderConfig,
)
from task_transmorph.tracing import TraceLogger


class FakeResponses:
    def __init__(self, output=None, error=None):
        self.output = output
        self.error = error
        self.calls = []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(output_parsed=self.output)


class FakeOpenAIClient:
    def __init__(self, output=None, error=None):
        self.responses = FakeResponses(output=output, error=error)


class FakeCompletions:
    def __init__(self, content=None, error=None):
        self.content = content
        self.error = error
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))]
        )


class FakeDeepSeekClient:
    def __init__(self, content=None, error=None):
        self.chat = SimpleNamespace(
            completions=FakeCompletions(content=content, error=error)
        )


class FakeModels:
    def __init__(self, parsed=None, text=None, error=None):
        self.parsed = parsed
        self.text = text
        self.error = error
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return SimpleNamespace(parsed=self.parsed, text=self.text)


class FakeGeminiClient:
    def __init__(self, parsed=None, text=None, error=None):
        self.models = FakeModels(parsed=parsed, text=text, error=error)


def evaluation(decision):
    if decision == SemanticEvaluationDecision.ACCEPT:
        result_finding = finding(
            code=SemanticFindingCode.CLARIFY_WORK_DESCRIPTION,
            severity=SemanticFindingSeverity.SUGGESTION,
        )
    elif decision == SemanticEvaluationDecision.REPAIR:
        result_finding = finding(severity=SemanticFindingSeverity.REPAIRABLE)
    else:
        result_finding = finding(severity=SemanticFindingSeverity.BLOCKING)
    return SemanticEvaluation(
        decision=decision,
        findings=(result_finding,),
        rubric_version=SEMANTIC_EVALUATION_RUBRIC_VERSION,
    )


def transformation_request():
    baseline = decompose_task(task_request(), BoundaryProvider())
    result = decompose_transformation(transform_request(baseline), BoundaryProvider())
    return TransformationSemanticEvaluationRequest(
        task=result.task_decomposition.operational_decomposition.task,
        task_context={"existing_equipment": "barcode scanners are deployed"},
        transformation_context={"requested_change": "add agent-assisted triage"},
        task_decomposition=result.task_decomposition,
        retain_remove_classification=result.retain_remove_classification,
        agentic_task_synthesis=result.agentic_task_synthesis,
        human_agent_activity_modeling=result.human_agent_activity_modeling,
        activity_effort_estimation=result.activity_effort_estimation,
        accounting=result.accounting,
        rubric_version=TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC_VERSION,
    )


def transformation_evaluation():
    return SemanticEvaluation(
        decision=SemanticEvaluationDecision.ACCEPT,
        rubric_version=TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC_VERSION,
    )


def provider_factory(provider_name, result, *, tracer=None, error=None):
    if provider_name == "openai":
        client = FakeOpenAIClient(output=result, error=error)
        provider = OpenAIDecompositionProvider(
            OpenAIProviderConfig(model="openai-evaluator-test"),
            client=client,
            tracer=tracer,
        )
    elif provider_name == "deepseek":
        client = FakeDeepSeekClient(
            content=result.model_dump_json() if result is not None else None,
            error=error,
        )
        provider = DeepSeekDecompositionProvider(
            DeepSeekProviderConfig(model="deepseek-evaluator-test"),
            client=client,
            tracer=tracer,
        )
    else:
        client = FakeGeminiClient(parsed=result, error=error)
        provider = GeminiDecompositionProvider(
            GeminiProviderConfig(model="gemini-evaluator-test"),
            client=client,
            tracer=tracer,
        )
    return provider, client


@pytest.mark.parametrize("provider_name", ["openai", "deepseek", "gemini"])
@pytest.mark.parametrize(
    "decision",
    [
        SemanticEvaluationDecision.ACCEPT,
        SemanticEvaluationDecision.REPAIR,
        SemanticEvaluationDecision.REJECT,
    ],
)
def test_each_provider_returns_valid_evaluation_decisions(provider_name, decision):
    provider, _ = provider_factory(provider_name, evaluation(decision))
    result = provider.evaluate(evaluation_request())
    assert result.decision is decision
    assert result.evaluator_provenance is not None
    assert result.evaluator_provenance.provider_id == provider_name


@pytest.mark.parametrize("provider_name", ["openai", "deepseek", "gemini"])
def test_evaluator_request_contains_context_and_complete_decomposition(provider_name):
    result = evaluation(SemanticEvaluationDecision.ACCEPT)
    provider, client = provider_factory(provider_name, result)
    request = evaluation_request()
    provider.evaluate(request)

    if provider_name == "openai":
        call = client.responses.calls[0]
        payload = json.loads(call["input"][1]["content"])
        assert call["text_format"] is SemanticEvaluation
    elif provider_name == "deepseek":
        call = client.chat.completions.calls[0]
        payload = json.loads(
            call["messages"][0]["content"].split("INPUT JSON:\n", 1)[1]
        )
        assert call["response_format"] == {"type": "json_object"}
        assert "OUTPUT JSON SCHEMA" in call["messages"][0]["content"]
    else:
        call = client.models.calls[0]
        payload = json.loads(call["contents"].split("INPUT JSON:\n", 1)[1])
        assert call["config"]["response_json_schema"]["title"] == "SemanticEvaluation"

    assert payload["task"]["task_name"] == "Review an invoice"
    assert payload["task_context"] == {"department": "accounts payable"}
    assert len(payload["operational_decomposition"]["operational_subtasks"]) == 2
    assert payload["rubric_version"] == SEMANTIC_EVALUATION_RUBRIC_VERSION
    assert "request_id" not in payload
    assert "correlation_id" not in payload


@pytest.mark.parametrize("provider_name", ["openai", "deepseek", "gemini"])
def test_each_provider_selects_transformation_rubric_for_transformation_request(
    provider_name,
):
    provider, client = provider_factory(provider_name, transformation_evaluation())
    provider.evaluate(transformation_request())

    if provider_name == "openai":
        prompt = client.responses.calls[0]["input"][0]["content"]
    elif provider_name == "deepseek":
        prompt = client.chat.completions.calls[0]["messages"][0]["content"]
    else:
        prompt = client.models.calls[0]["contents"]

    assert "cross-stage semantic consistency" in prompt
    assert "Do not recommend additional automation" in prompt
    assert "operational decomposition in the supplied input JSON" not in prompt


@pytest.mark.parametrize("provider_name", ["openai", "deepseek", "gemini"])
def test_transformation_evaluator_receives_baseline_and_transformation_context(
    provider_name,
):
    provider, client = provider_factory(provider_name, transformation_evaluation())
    provider.evaluate(transformation_request())

    if provider_name == "openai":
        payload = json.loads(client.responses.calls[0]["input"][1]["content"])
    elif provider_name == "deepseek":
        payload = json.loads(
            client.chat.completions.calls[0]["messages"][0]["content"].split(
                "INPUT JSON:\n", 1
            )[1]
        )
    else:
        payload = json.loads(
            client.models.calls[0]["contents"].split("INPUT JSON:\n", 1)[1]
        )

    assert payload["task_context"] == {
        "existing_equipment": "barcode scanners are deployed"
    }
    assert payload["transformation_context"] == {
        "requested_change": "add agent-assisted triage"
    }
    assert set(payload["task_decomposition"]) == {
        "operational_decomposition",
        "baseline_effort_allocations",
    }
    assert "baseline_effort_estimation" not in payload["task_decomposition"]


def test_transformation_stage_payloads_use_semantic_allowlists():
    evaluation_request = transformation_request()
    stage_request = TransformationProposalRequest(
        task_decomposition=evaluation_request.task_decomposition,
        task_context=evaluation_request.task_context,
        transformation_context=evaluation_request.transformation_context,
    )
    operational = evaluation_request.task_decomposition.operational_decomposition

    classification_payload = stage_payload(
        RetainRemoveClassificationRequest(
            request=stage_request,
            operational_decomposition=operational,
        )
    )
    activity_payload = stage_payload(
        ActivityEffortEstimationRequest(
            request=stage_request,
            operational_decomposition=operational,
            retain_remove_classification=evaluation_request.retain_remove_classification,
            agentic_task_synthesis=evaluation_request.agentic_task_synthesis,
            human_agent_activity_modeling=evaluation_request.human_agent_activity_modeling,
        )
    )

    expected_operational_fields = {
        "task",
        "parent_output_contract",
        "operational_subtasks",
    }
    assert set(classification_payload["operational_decomposition"]) == (
        expected_operational_fields
    )
    assert set(activity_payload["operational_decomposition"]) == (
        expected_operational_fields
    )
    assert "baseline_effort_estimation" not in activity_payload
    assert set(
        activity_payload["operational_decomposition"]["operational_subtasks"][0]
    ) == {
        "sequence_index",
        "subtask_id",
        "subtask_name",
        "description",
        "depends_on",
    }


def test_openai_uses_luna_only_for_default_transformation_evaluation():
    baseline_client = FakeOpenAIClient(
        output=evaluation(SemanticEvaluationDecision.ACCEPT)
    )
    baseline_provider = OpenAIDecompositionProvider(
        OpenAIProviderConfig(), client=baseline_client
    )
    baseline_provider.evaluate(evaluation_request())

    transformation_client = FakeOpenAIClient(output=transformation_evaluation())
    transformation_provider = OpenAIDecompositionProvider(
        OpenAIProviderConfig(), client=transformation_client
    )
    transformation_provider.evaluate(transformation_request())

    assert baseline_provider.config.model == DEFAULT_OPENAI_MODEL
    assert baseline_client.responses.calls[0]["model"] == DEFAULT_OPENAI_MODEL
    assert (
        transformation_client.responses.calls[0]["model"]
        == DEFAULT_TRANSFORMATION_EVALUATOR_MODEL
    )
    transformation_result = transformation_provider.evaluate(transformation_request())
    assert transformation_result.evaluator_provenance.model_id == (
        DEFAULT_TRANSFORMATION_EVALUATOR_MODEL
    )


@pytest.mark.parametrize(
    "config",
    [
        OpenAIProviderConfig(model="explicit-provider-model"),
        OpenAIProviderConfig(
            transformation_evaluator_model="explicit-transformation-model"
        ),
    ],
)
def test_openai_model_overrides_are_preserved_for_transformation_evaluation(config):
    result = transformation_evaluation()
    client = FakeOpenAIClient(output=result)
    provider = OpenAIDecompositionProvider(config, client=client)

    provider.evaluate(transformation_request())

    expected = config.transformation_evaluator_model or config.model
    assert client.responses.calls[0]["model"] == expected


def test_openai_trace_records_resolved_semantic_evaluator_model(tmp_path):
    tracer = TraceLogger(enabled=True, directory=tmp_path, console=False)
    client = FakeOpenAIClient(output=evaluation(SemanticEvaluationDecision.ACCEPT))
    provider = OpenAIDecompositionProvider(
        OpenAIProviderConfig(model="gpt-6-luna"), client=client, tracer=tracer
    )

    provider.evaluate(evaluation_request())

    trace_file = next(tmp_path.glob("task_transmorph_*.jsonl"))
    records = [json.loads(line) for line in trace_file.read_text().splitlines()]
    request = next(record for record in records if record["event"] == "llm.request")
    assert request["data"]["model"] == "gpt-6-luna"
    assert client.responses.calls[0]["model"] == "gpt-6-luna"


def test_semantic_prompt_requires_concise_actionable_findings():
    from task_transmorph.providers.prompts import SEMANTIC_EVALUATION_PROMPT

    assert "short message" in SEMANTIC_EVALUATION_PROMPT
    assert "evidence only when it clarifies" in SEMANTIC_EVALUATION_PROMPT
    assert "Treat the rubric as the authority" in SEMANTIC_EVALUATION_PROMPT
    assert (
        "Apply the rubric's accept, repair, and reject guidance exactly"
        in SEMANTIC_EVALUATION_PROMPT
    )
    assert "do not add stricter domain expectations" in SEMANTIC_EVALUATION_PROMPT


@pytest.mark.parametrize("provider_name", ["openai", "deepseek", "gemini"])
@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(
            lambda result: result.model_copy(update={"rubric_version": "0.9"}),
            id="rubric-mismatch",
        ),
        pytest.param(
            lambda result: result.model_copy(
                update={"findings": (finding(subtask_id="unknown-subtask"),)}
            ),
            id="unknown-subtask",
        ),
    ],
)
def test_provider_rejects_incompatible_evaluation_contract(provider_name, mutate):
    result = mutate(evaluation(SemanticEvaluationDecision.REPAIR))
    provider, _ = provider_factory(provider_name, result)
    with pytest.raises(ProviderOutputError):
        provider.evaluate(evaluation_request())


@pytest.mark.parametrize("provider_name", ["openai", "deepseek", "gemini"])
def test_provider_rejects_invalid_or_empty_structured_output(provider_name):
    if provider_name == "openai" or provider_name == "deepseek":
        provider, _ = provider_factory(provider_name, None)
    else:
        provider, _ = provider_factory(provider_name, None)
    with pytest.raises(ProviderOutputError):
        provider.evaluate(evaluation_request())


def test_openai_parse_validation_failure_is_output_error_not_semantic_reject():
    class InvalidJSONError(ValueError):
        pass

    provider, _ = provider_factory(
        "openai", None, error=InvalidJSONError("Invalid JSON: EOF")
    )
    with pytest.raises(ProviderOutputError, match="structured output"):
        provider.evaluate(evaluation_request())


@pytest.mark.parametrize("provider_name", ["openai", "deepseek", "gemini"])
def test_provider_api_failures_are_not_semantic_rejections(provider_name):
    provider, _ = provider_factory(
        provider_name, None, error=TimeoutError("request timed out")
    )
    with pytest.raises(ProviderExecutionError) as error:
        provider.evaluate(evaluation_request())
    assert not isinstance(error.value, ProviderOutputError)
    assert error.value.__cause__ is not None


def test_authentication_failure_remains_distinct_from_semantic_rejection():
    class AuthenticationError(Exception):
        pass

    provider, _ = provider_factory(
        "deepseek", None, error=AuthenticationError("invalid key")
    )
    with pytest.raises(ProviderAuthenticationError):
        provider.evaluate(evaluation_request())


@pytest.mark.parametrize("provider_name", ["openai", "deepseek", "gemini"])
def test_evaluator_tracing_has_distinct_stage_and_correlation(tmp_path, provider_name):
    tracer = TraceLogger(enabled=True, directory=tmp_path, console=False)
    provider, _ = provider_factory(
        provider_name,
        evaluation(SemanticEvaluationDecision.ACCEPT),
        tracer=tracer,
    )
    request = evaluation_request()
    provider.evaluate(request)
    trace_files = sorted(tmp_path.glob("task_transmorph_*.jsonl"))
    assert len(trace_files) == 1
    records = [json.loads(line) for line in trace_files[0].read_text().splitlines()]
    evaluator_records = [
        record for record in records if record.get("stage") == "semantic_evaluation"
    ]
    assert evaluator_records
    assert {record["correlation_id"] for record in evaluator_records} == {
        request.correlation_id
    }
    assert {record["event"] for record in evaluator_records} >= {
        "llm.request",
        "llm.response",
        "llm.parsed",
    }


def test_tracing_excludes_prompt_and_response_content_by_default(tmp_path):
    tracer = TraceLogger(enabled=True, directory=tmp_path, console=False)
    provider, _ = provider_factory(
        "openai",
        evaluation(SemanticEvaluationDecision.ACCEPT),
        tracer=tracer,
    )
    provider.evaluate(evaluation_request())

    trace_file = next(tmp_path.glob("task_transmorph_*.jsonl"))
    records = [json.loads(line) for line in trace_file.read_text().splitlines()]
    request = next(record for record in records if record["event"] == "llm.request")
    response = next(record for record in records if record["event"] == "llm.response")
    assert "messages" not in request["data"]
    assert "raw_response" not in response["data"]
    assert "latency_ms" in response["data"]
