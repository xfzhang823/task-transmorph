from test_task_transformation_boundaries import operational

from task_transmorph.application import provider_service
from task_transmorph.contracts import (
    NormalizedAccountingInput,
    TaskDecomposition,
    TaskDecompositionRequest,
    TaskReference,
)


class CompleteProvider:
    provider_id = "context-test"

    def generate_operational_decomposition(self, request):
        raise AssertionError("patched baseline decomposition should be used")

    def classify_retain_remove(self, request):
        raise AssertionError("patched transformation should be used")

    def synthesize_agentic_tasks(self, request):
        raise AssertionError("patched transformation should be used")

    def model_human_agent_activities(self, request):
        raise AssertionError("patched transformation should be used")

    def estimate_activity_effort(self, request):
        raise AssertionError("patched transformation should be used")


def test_decompose_carries_baseline_context_into_transformation_request(monkeypatch):
    captured = []
    baseline = TaskDecomposition.model_construct(
        operational_decomposition=operational()
    )

    monkeypatch.setattr(
        provider_service, "decompose_task", lambda request, provider: baseline
    )
    monkeypatch.setattr(
        provider_service,
        "decompose_transformation",
        lambda request, provider: captured.append(request),
    )

    request = TaskDecompositionRequest(
        task=TaskReference(task_name="Process an order"),
        task_context={"existing_integrations": "order API is deployed"},
    )
    provider_service.decompose(
        request,
        CompleteProvider(),
        transformation_context={"change": "add agent assistance"},
        accounting_input=NormalizedAccountingInput(
            retained_work_ratio=1,
            gross_removed_work_ratio=0,
        ),
    )

    assert captured[0].task_context == {
        "existing_integrations": "order API is deployed"
    }
    assert captured[0].transformation_context == {"change": "add agent assistance"}
