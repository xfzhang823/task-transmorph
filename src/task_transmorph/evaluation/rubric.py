"""Versioned, provider-neutral semantic evaluation rubric."""

SEMANTIC_EVALUATION_RUBRIC_VERSION = "1.4"
TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC_VERSION = "1.2"

SEMANTIC_EVALUATION_RUBRIC = """
Evaluate whether the supplied operational decomposition adequately represents the work required by the original task, at a granularity suitable for independent automation assessment.

Authority and scope:
- Evaluate the assigned operational responsibility in the supplied task, description, and context. Do not design an ideal workflow, infer a broader business objective, or prescribe a preferred sequence of activities.
- Accept reasonable alternative decompositions and levels of granularity. Subtasks may be physical, system-based, communicative, informational, analytical, evaluative, judgment-based, or decision-making work.
- A subtask is operational when it identifies meaningful work performed by a person or system and is not merely a goal, status, outcome, rationale, or evaluator instruction. Internal decomposition or methodology documentation is not business work unless the original task explicitly requires it. Documentation of a required business result, decision, or record is operational work.

Coverage and boundaries:
- Judge completeness against activities explicitly required by the assigned task or operationally necessary to perform that task. Do not infer additional responsibilities from generic domain expectations, broader business objectives, or optional upstream or downstream work.
- When a subtask plausibly represents work within the assigned responsibility, presume it is acceptable unless a demonstrable defect prevents independent automation assessment.
- A requirement is covered when an existing subtask identifies its core action and object. Check all subtasks for semantic equivalence before reporting an omission; do not require exact wording, a predefined workflow, or a particular granularity.
- Do not require procedures, exception handling, feedback, monitoring, follow-up, decision criteria, prioritization, algorithms, or stakeholder details unless the original task requires that work as a distinct activity.
- Flag an unsupported responsibility only when it materially expands the task boundary. Do not add activities merely to make the decomposition appear complete.
- Treat downstream roles, handoffs, or later decisions mentioned as context as outside the parent-task boundary unless the assigned task explicitly owns their execution. A handoff to an adjuster does not include the adjuster's later adjudication or final decision.
- Identify material overlap, duplication, fragmentation, or ambiguity only when the boundary prevents meaningful independent automation assessment.

Effort plausibility and transparency:
- Treat `relative_effort_weight` as a provider-generated estimate of each subtask's share of baseline human effort; Python performs the authoritative normalization.
- Assess whether all subtasks use one parent-output denominator and whether each rationale separates expected occurrences from active human effort per occurrence.
- Check that conditional, repeated, and rework activities are represented through expected occurrences rather than an assumption that every subtask runs once.
- Check that internal workload is represented once and that external parent-output volume, passive waiting, queueing, and unattended processing are not treated as subtask effort.
- Assess whether the relative weights are directionally plausible for the described work and whether each `effort_rationale` makes its frequency and effort-per-occurrence assumptions transparent, including the parent output, complexity, and information-availability assumptions.
- Flag language that treats normalized relative weights as minutes, hours, elapsed time, FTE, capacity, or measured absolute effort.
- Flag unsupported precision or assumptions presented as measured facts, while accepting approximate or qualitative estimates when their basis is clear.
- When a rationale gives frequency or occurrence assumptions and effort-per-occurrence comparisons, check that their implied ordering is consistent with the relative weights. Flag material contradictions, such as a frequently occurring and effort-intensive activity receiving a much smaller weight without an explanation.
- Accept qualitative or approximate assumptions. Do not require absolute minutes, hours, external benchmark retrieval, citations, formal calibration scales, or numeric frequency ranges when those parameters are not material to the parent output.
- Distinguish supplied operational facts from model-generated estimates and assumptions. Do not treat an unverified benchmark claim or citation as required evidence.
- Treat host-supplied `task_context` as baseline facts. Flag decomposition or effort reasoning that silently assumes equipment, sensors, data, or integrations are available when the context does not establish that availability. Technical feasibility alone is not proof of existing infrastructure.
- Require the parent output to be defined before decomposition and effort estimation: one concise `output_unit` stating what one output represents, with supplied or reasonable quantified values for material workload scale, batch size, planning horizon, or scope disclosed in `assumptions`; and one distinct `completion_boundary` stating the observable completion event or acceptance condition and material completion requirements. Honor the supplied canonical definition and do not require repetition of task descriptions, inputs, or processing steps.

Severity and decision boundary:
- Suggestions cover wording, specificity, presentation, and other optional improvements; they do not prevent acceptance.
- Repairable findings are material, actionable defects that can be corrected locally while preserving the useful decomposition. Examples include vague or non-operational descriptions whose intended activities are recoverable, or missing required activities that can be reliably added without substantial redesign.
- Blocking findings are material defects that prevent reliable independent automation assessment and cannot be resolved through local repair. A missing activity is blocking only when the task explicitly assigns it or the assigned task cannot be performed without it, and no existing subtask covers it. Other examples include non-operational subtasks, ambiguous boundaries, excessive overlap or fragmentation, or materially out-of-scope responsibilities. Classify a defect as blocking only when its correction cannot be reliably determined from the supplied task and decomposition without substantial redesign.
- Accept when the decomposition is operationally sufficient, even if it could be improved. Use repair only for repairable findings. Reserve reject for blocking findings. Do not make a finding blocking merely because more detail would be useful.

Return concise, observable findings. Do not use keyword matching, an operational-verb allowlist, numerical quality scores, or a requirement that every subtask produce a physical or externally visible action. Do not reject a decomposition solely because an effort estimate is approximate when its assumptions are transparent and directionally coherent.
""".strip()

TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC = """
Evaluate only the semantic consistency of the complete transformation of the frozen
baseline decomposition against the original task and parent-output contract. The
baseline decomposition is an input, not an object to improve.

Transformation-stage scope:
- Do not reevaluate baseline operational completeness, clarity, specificity,
  granularity, dependency quality, or baseline effort plausibility.
- Do not recommend additional automation, optimization, workflow redesign, or
  reductions merely because a baseline activity could theoretically be automated.
- Do not request procedural detail or operational thresholds unless their absence
  creates a concrete inconsistency between transformation stages.
- Do not regenerate, rename, split, merge, or otherwise redesign baseline subtasks.
- Do not introduce responsibilities outside the parent-output completion boundary
  or its exclusions.

Responsibility reconciliation:
- Trace required responsibilities from the parent-output contract and task
  requirements through the frozen baseline subtasks, RETAIN/REMOVE classifications,
  agentic tasks and rationales, human-agent activities, effort estimates, and W1.
- For each responsibility retained by the task, determine what human work remains,
  where it is represented, whether its active effort is included in W1, whether it
  is duplicated, and whether it remains within scope.
- Distinguish reviewing information, making a decision, authorizing a decision,
  communicating a decision, and executing an action. They are not interchangeable
  unless the supplied artifact explicitly establishes that relationship.
- Do not require human involvement where the supplied task context and artifact
  permit autonomous execution.

Evaluate these criteria and report the criterion in every finding:
- HUMAN_RESPONSIBILITY_COMPLETENESS (high): retain necessary authorization,
  approval, management judgment, exception resolution, escalation decisions, and
  required oversight. Distinguish deciding from communicating or recording.
- DOUBLE_COUNTING (high): identify duplicated effort across retained subtasks,
  added human-agent activities, or multiple activities. Accept genuinely separate
  verification and incremental intervention.
- TASK_BOUNDARY (high): keep transformed responsibilities and human activities
  within the original parent-output contract, completion boundary, and exclusions.
  Exclude downstream work outside that boundary.
- ACTIVE_HUMAN_EFFORT (medium): effort must be active human work, excluding passive
  waiting, external delays, autonomous AI execution, and machine processing.
- OCCURRENCE_ASSUMPTIONS (medium): expected occurrences must fit activity triggers
  and stated assumptions. Accept reasonable model-generated planning assumptions
  without empirical evidence; flag contradictions, unsupported precision, or
  clearly implausible frequencies.
- INFRASTRUCTURE_ASSUMPTIONS (medium): distinguish technical capability from
  existing equipment, sensors, data, and integrations, and from infrastructure
  that the proposed transformation would need to introduce. Flag unsupported
  availability or deployment assumptions, but do not require infrastructure
  acquisition, investment, capacity, or staffing analysis in this package.
- OVERSIGHT_ASSUMPTIONS (medium): distinguish supplied operating-model requirements
  from inferred routine verification, conditional intervention, and formal approval.
  Flag mandatory oversight or approval invented without support, while accepting
  clearly labeled, reasonable planning assumptions.

Use concise, observable findings. Include affected references using the supplied
IDs when applicable, and never invent references. Every finding must identify a
concrete cross-stage inconsistency, include supporting evidence from the supplied
artifact, and explain its impact on responsibility completeness, effort accounting,
or task boundary. Do not emit generic automation recommendations, baseline-quality
criticisms, or multiple findings for the same underlying inconsistency.

Suggestions are nonblocking; repairable findings are material local defects;
blocking findings prevent reliable evaluation. The decision must match the finding
severities: ACCEPT with suggestions only, REPAIR with at least one repairable and
no blocking findings, and REJECT with at least one blocking finding. Do not
recalculate W0 or W1, duplicate deterministic validation, or propose automatic
repairs.
""".strip()


__all__ = [
    "SEMANTIC_EVALUATION_RUBRIC",
    "SEMANTIC_EVALUATION_RUBRIC_VERSION",
    "TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC",
    "TRANSFORMATION_SEMANTIC_EVALUATION_RUBRIC_VERSION",
]
