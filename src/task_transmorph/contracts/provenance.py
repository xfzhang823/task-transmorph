"""Portable provenance contracts for provider-generated decomposition stages.

This module defines source references, the canonical provider-stage order, and
provider/model/request metadata. It records provenance only; persistence,
tracing, semantic validation, effort allocation, and accounting remain owned by
the host application and domain layers.
"""

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class ProvenanceRef(BaseModel):
    """A portable reference to source material supporting provider output."""

    model_config = ConfigDict(frozen=True)

    kind: str = Field(min_length=1)
    value: str = Field(min_length=1)


class ProviderStage(str, Enum):
    """The provider-driven stages supported by the standalone application."""

    OPERATIONAL_DECOMPOSITION = "operational_decomposition"
    RETAIN_REMOVE_CLASSIFICATION = "retain_remove_classification"
    AGENTIC_TASK_SYNTHESIS = "agentic_task_synthesis"
    HUMAN_AGENT_ACTIVITY_MODELING = "human_agent_activity_modeling"
    ACTIVITY_EFFORT_ESTIMATION = "activity_effort_estimation"

    @property
    def description(self) -> str:
        """Return the human-readable description for this stage."""

        return _STAGE_DESCRIPTIONS[self]


_STAGE_DESCRIPTIONS: dict[ProviderStage, str] = {
    ProviderStage.OPERATIONAL_DECOMPOSITION: (
        "Propose operational subtasks and bottom-up baseline effort estimates for a bounded task output."
    ),
    ProviderStage.RETAIN_REMOVE_CLASSIFICATION: (
        "Classify each baseline subtask as retained human work or work displaced by the transformation."
    ),
    ProviderStage.AGENTIC_TASK_SYNTHESIS: (
        "Synthesize coherent AI responsibilities from baseline work displaced by the transformation."
    ),
    ProviderStage.HUMAN_AGENT_ACTIVITY_MODELING: (
        "Model new human interaction, verification, and conditional intervention around AI responsibilities."
    ),
    ProviderStage.ACTIVITY_EFFORT_ESTIMATION: (
        "Estimate expected activity occurrences and active human effort per occurrence for post-transformation activities."
    ),
}

# Express the pipeline order explicitly:
STAGE_ORDER: tuple[ProviderStage, ...] = (
    ProviderStage.OPERATIONAL_DECOMPOSITION, 
    ProviderStage.RETAIN_REMOVE_CLASSIFICATION,
    ProviderStage.AGENTIC_TASK_SYNTHESIS,
    ProviderStage.HUMAN_AGENT_ACTIVITY_MODELING,
    ProviderStage.ACTIVITY_EFFORT_ESTIMATION,
)


class ProviderProvenance(BaseModel):
    """Portable provider metadata, without traces or persistence concerns."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    provider_id: str = Field(min_length=1)
    stage: ProviderStage
    model_id: str | None = None
    request_id: str | None = None
    references: tuple[ProvenanceRef, ...] = ()
