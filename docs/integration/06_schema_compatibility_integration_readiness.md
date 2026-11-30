# Phase 1F: Schema Compatibility and Integration Readiness Review

## Scope and conclusion

This review consolidates the completed Phase 1A through Phase 1E reports with the current public contracts, application entry points, deterministic accounting boundaries, exports, validation behavior, and serialized payload behavior. It is a read-only integration review; no production code, contract, schema, compatibility adapter, or accounting formula was changed.

Task Transmorph is ready to expose its canonical decomposition and provider-free recomputation contracts to Agentic AI Compass, subject to a coordinated Compass payload migration. The remaining integration blockers are at the wire and deployment boundary: Compass must inventory and migrate legacy persisted payloads, select a versioning strategy for independently deployed payloads, and adopt the current canonical request/result shapes. No new parallel schema or duplicated accounting implementation is required in Task Transmorph.

## Canonical public surface

The public top-level package exports the canonical contracts, deterministic domain functions, validators, provider protocols, and application entry points from `src/task_transmorph/__init__.py`. The relevant application flow is:

```text
decompose_task() -> TaskDecomposition
decompose_transformation() -> TransformationDecompositionResult
recompute_transformation() -> TransformationDecompositionResult
```

`decompose()` remains convenience composition, and `estimate_transformation()` remains the normalized exploratory bridge. `recompute_transformation()` is the provider-free edited-state API introduced in Phase 1D and refined in Phase 1E. It accepts the existing `TransformationProposalRequest`, the four existing transformation-stage contracts, an explicit `AccountingMode`, and the keyword-only `user_provided_baseline_effort` for absolute mode.

The canonical public contracts are:

- `TaskDecompositionRequest` for a host task and optional supplied baseline effort;
- `OperationalDecomposition`, `OperationalSubtask`, `TaskOutputContract`, and `BaselineSubtaskEffortEstimate` for the bottom-up baseline;
- `TaskDecomposition` and `BaselineEffortAllocation` for the frozen baseline plus derived allocation projection;
- `TransformationDecompositionRequest` for provider-driven transformation requests with explicit accounting input;
- `TransformationProposalRequest` for proposal/recomputation state without redundant accounting inputs;
- `RetainRemoveClassification`, `AgenticTaskSynthesis`, `HumanAgentActivityModel`, and `ActivityEffortEstimation` for the four transformation stages;
- `AbsoluteEffortInput`, `NormalizedAccountingInput`, and `CanonicalTransformationImpact` for accounting boundaries and results; and
- `TransformationDecompositionResult` for the assembled transformation result.

These contracts are provider-neutral Pydantic models with `extra="forbid"` and frozen instances. Public request models initialize after a fresh package import without consumer-side `model_rebuild()` calls, as established by Phase 1B and `tests/test_import_boundary.py`.

## Compatibility findings

### Serialized fields intentionally retained

The following fields are current serialized contracts and should not be mechanically renamed during integration:

| Field | Current meaning | Compatibility disposition |
| --- | --- | --- |
| `OperationalSubtask.baseline_effort` | Nested bottom-up estimate, despite its unqualified wire name. | Retain for the current schema. A future `estimated_baseline_effort` rename requires an explicit versioned migration or a deliberately supported alias. |
| `TaskDecompositionRequest.baseline_effort` | Optional explicitly supplied measured baseline effort for task decomposition. | Retain because it is an established request field. Its documentation should distinguish it from the recomputation keyword. |
| `BaselineSubtaskEffortEstimate.estimate_source` values `estimated` and `supplied` | Provenance of the nested estimate. | Retain the wire literals. `supplied` is the existing serialized representation of user-provided provenance; changing it to `user_provided` is a wire migration. |
| `AbsoluteEffortInput.baseline_human_effort` | Canonical absolute W0 input for accounting. | Retain. This is an accounting-domain name, not a provenance label. |
| `TaskDecomposition.baseline_effort_allocations` | Derived normalized or absolute allocation projection. | Retain. Recompute treats it as derived and regenerates it from nested operands. |
| `ClassifiedSubtask.baseline_effort_ratio` | Normalized baseline-relative classification representation. | Retain. It is not an estimate-provenance field. |
| `TransformationDecompositionResult.baseline_calibration_source` | Serialized source label for the selected absolute baseline: `supplied` or `baseline_bottom_up`. | Retain for persisted compatibility. Internally, selection and allocation now use `baseline_effort`, resolution, and allocation terminology. |

The public Python recomputation keyword `user_provided_baseline_effort` is not a Pydantic field and does not change JSON schema. Callers using the removed `baseline_effort=` keyword must update their source code; no compatibility shim or ambiguous dual-keyword rule exists.

### Legacy payloads and aliases

No general aliases, deprecated readers, schema-version envelope, or compatibility wrappers are present in the current package. This is consistent with the repository guidance against adding shims without concrete caller evidence, but it means strict current models are not wire-compatible with the pre-consolidation payloads identified in Phase 1A. Examples include legacy `baseline_effort_estimation`, `baseline_effort_estimates`, `parent_output_contract`, and `relative_effort_weight` shapes. `benchmarks/replay_transformations.py` contains a narrow benchmark replay migration; it is not a general Compass payload migration boundary.

The current canonical persisted baseline shape is:

```text
operational_decomposition.task_output_contract
operational_decomposition.operational_subtasks[*].baseline_effort
baseline_effort_allocations
```

Compass must not persist or continue producing a parallel flat estimate, stored product, total, or relative-weight schema as a substitute for this shape. If old payloads must remain readable, migration belongs at the Compass ingestion/persistence boundary and should produce the canonical Task Transmorph models before computation.

### Schema versioning and round-trip integrity

The domain contracts themselves do not carry a general schema-version field. Evaluation contracts have rubric versions, and the invariant registry has its own metadata version, but neither versions the decomposition/result wire format. This is acceptable for an in-process or coordinated deployment, but insufficient for independently deployed Compass API, frontend, workflow-history, database, object-store, or browser-cache payloads.

A manual credential-free round-trip check validated a recomputed `TransformationDecompositionResult` through `model_dump_json()` and `model_validate_json()` with identical JSON-mode output. Existing evaluation tests also cover a request/result round trip with provenance. The broader decomposition/result round trip is therefore behaviorally sound, but it is not currently a dedicated regression test or a versioned compatibility guarantee.

The smallest integration-safe approach is for Compass to add an outer persisted-payload version owned by Compass, migrate legacy payloads into the current canonical Task Transmorph models, and coordinate producer/consumer rollout. Task Transmorph should not add a second versioned schema or duplicate migration model unless a concrete cross-deployment requirement establishes ownership for such an envelope.

## Validation and ownership boundaries

Task Transmorph owns the following responsibilities:

- Pydantic contract shape, required fields, strict extra-field rejection, frozen-model behavior, numeric validation, and unit/time-basis compatibility;
- canonical bottom-up effort products and allocation from `expected_occurrences_per_task_output × active_effort_per_occurrence`;
- validation of task-output boundaries, identity, stage ordering, cross-stage references, allocation coverage, and classification effort basis;
- deterministic provider-free recomputation from edited canonical stage state;
- support-work resolution and conversion to the selected baseline unit/time basis;
- absolute and normalized accounting, W0/W1, partition conservation, ratios, tolerances, and zero-denominator behavior; and
- stable public exports and optional-provider import isolation.

Agentic AI Compass owns the following responsibilities:

- host/API/frontend request mapping into `TaskDecompositionRequest`, `TransformationDecompositionRequest`, or `TransformationProposalRequest` as appropriate;
- selection and configuration of providers, provider credentials, semantic-review policy, and any host-side user editing workflow;
- persisted payload inventory, legacy payload migration, outer schema-version metadata, deployment coordination, and removal of obsolete readers after migration evidence;
- API and TypeScript model updates, UI fixtures, report/export fixtures, workflow-history records, database/object-store records, and browser-cache records;
- deciding whether edited stage state is accepted as a host fact or receives a separate Compass semantic-review step; and
- downstream volume, capacity, staffing, workflow, scenario, and reporting concerns that are explicitly outside Task Transmorph.

Compass must treat Task Transmorph results as authoritative for deterministic accounting. It must not recalculate W0/W1, support-ratio conversion, allocation ratios, or effect classification in TypeScript or another host layer. It must also avoid multiplying per-task-output estimates by claims, tickets, invoices, period volume, or other downstream workload measures.

## Integration readiness classification

| Finding | Classification | Rationale and owner |
| --- | --- | --- |
| Compass still emits or stores pre-consolidation baseline payloads. | Integration blocker | Current strict models reject legacy fields and shapes. Compass must migrate or normalize these payloads before passing them to Task Transmorph. |
| Independently deployed Compass payloads have no agreed outer schema version. | Integration blocker | Current Task Transmorph contracts do not version the full wire format. Compass must add deployment-safe versioning or coordinate a single atomic rollout. |
| Compass API/frontend types have not adopted the canonical nested decomposition and current recomputation inputs/outputs. | Integration blocker | Integration cannot rely on legacy flat summaries or duplicate accounting fields. Compass owns the adapter and consumer migration. |
| Public Pydantic request initialization requires no consumer rebuild. | Verified; no blocker | Phase 1B and import-boundary tests confirm direct construction after package import. |
| Provider-free recomputation exists and is publicly exported. | Verified; no blocker | Phase 1D/1E use existing contracts, make no provider calls, and preserve deterministic accounting. |
| Serialized baseline/provenance terminology remains partly legacy or ambiguous. | Recommended improvement | Retain current wire names for compatibility. Clarify them in integration documentation and defer any rename to a versioned migration. |
| Full decomposition/result round-trip has no permanent dedicated regression. | Recommended improvement | Add coverage when the integration test suite is next extended, using current `model_dump_json()`/`model_validate_json()` behavior. No production change is needed now. |
| No general Task Transmorph schema-version field or alias layer exists. | Deferred work | Do not add parallel schemas preemptively. Reassess only if Task Transmorph itself becomes the owner of persisted cross-deployment payloads. |
| Semantic evaluation of edited provider-free state is absent. | Deferred work | This is intentional. Compass may apply its own review policy; deterministic recomputation must remain provider-free and diagnostic-only. |

## Smallest necessary changes before integration

Task Transmorph requires no production or schema changes before the first coordinated integration. The smallest necessary integration work is:

1. Compass inventories all persisted and external payload producers and consumers.
2. Compass migrates legacy payloads to the current nested canonical schema before model validation or computation.
3. Compass adopts the current public exports and the `recompute_transformation()` signature, including `user_provided_baseline_effort` for absolute mode and no absolute baseline keyword for normalized mode.
4. Compass adds an outer schema-version/migration marker for independently persisted payloads, or coordinates an atomic producer/consumer rollout if persistence is not durable across versions.
5. Cross-repository credential-free tests assert canonical request construction, serialized round trips, provider-free execution, and numerical parity with Task Transmorph known-answer cases.

Do not add a second decomposition schema, a Compass-side accounting formula, a compatibility wrapper accepting both old and new recomputation keywords, or a new Task Transmorph persistence abstraction without concrete integration evidence.

## Verification

Relevant credential-free tests passed:

- Focused contract, import-boundary, transformation-boundary, staged-pipeline, accounting, and invariant tests: `67 passed`.
- Manual provider-free `TransformationDecompositionResult` JSON round trip: passed with identical JSON-mode output.

No paid LLM calls or live semantic benchmarks were run. Only this review document was modified for Phase 1F.

## Final readiness decision

Task Transmorph's canonical contracts, exports, validation boundaries, deterministic recomputation API, and accounting ownership are integration-ready. Cross-deployment integration remains blocked until Compass completes payload migration/versioning and adopts the canonical schema. The recommended path is consumer-side migration and regression evidence, with deferred terminology cleanup and no new Task Transmorph schema or compatibility layer unless concrete persisted-consumer requirements later justify it.

## Phase 1F serialization regression completion

Dedicated JSON round-trip regressions were added in `tests/test_staged_pipeline.py` for the two canonical contracts required by integration:

- `TaskDecomposition` round-trips through `model_dump_json()` and `model_validate_json()` while preserving task identity, task-output contract, ordered operational subtasks, nested `BaselineSubtaskEffortEstimate` values, `EffortQuantity` unit/time-basis metadata, allocation projections, and provenance references.
- `TransformationDecompositionResult` round-trips through the same JSON boundary while preserving the nested task decomposition, classified subtask identities, all transformation stage contracts, allocation projections, provenance references, `baseline_calibration_source`, and the complete canonical accounting result including W0/W1 and derived ratios.

The tests assert full model equality after deserialization and also assert representative nested identities, effort quantities, allocations, provenance, and accounting fields explicitly. They reuse the existing staged-pipeline fixtures and public contracts. No production code, schema, validator, formula, or computation path was changed.

Updated verification:

- Focused staged-pipeline suite: `18 passed`.
- Full credential-free suite: `224 passed, 3 skipped`; the skipped tests are opt-in live semantic benchmarks.
- Ruff check for the changed test module: passed.
- Ruff format check for the changed test module: passed.
- `git diff --check`: passed.

These regressions close the recommended round-trip evidence gap. The Phase 1F integration blockers remain unchanged: Compass must still migrate legacy payloads and own durable schema-version coordination for independently persisted payloads. No Task Transmorph compatibility wrapper or parallel schema is warranted.
