# Phase 1C: Shared Deterministic Orchestration Review

## Audit metadata

- Branch: `main`
- Commit: `e7ae91606b0f7c3b9d489ead28b476f352b5101e`
- Scope: provider-driven decomposition, deterministic validation and accounting handoff, and the smallest provider-free recomputation boundary.
- Paid LLM calls: none.
- Changes made during this review: this document only.

## Conclusion

Task Transmorph already has one provider-independent accounting handoff, but not one complete provider-independent recomputation entry point. The existing provider path performs semantic stages first and then runs deterministic calibration, support-work resolution, partitioning, validation, accounting, and result assembly. The smallest change is to expose a second application entry point for already-edited canonical stage contracts and extract the deterministic portion of the existing result assembler so both entry points use the same implementation. No new domain model or provider abstraction is required.

The proposed two entry points are the existing provider-driven `decompose_transformation()` and a new provider-free `recompute_transformation()` using existing request and stage contracts. `decompose()` and `estimate_transformation()` remain convenience/provider-driven wrappers; they must delegate to the same deterministic implementation rather than become additional computation paths.

## Verified current execution flow

### Baseline decomposition

`application/task_decomposition.py:54-117` implements `decompose_task()`. It resolves a task provider, sends `OperationalDecompositionRequest`, validates and semantically evaluates the response, attaches the immutable `TaskOutputContract`, and creates `TaskDecomposition`.

`application/task_decomposition.py:299-342` implements `_allocate_baseline()`. It derives each subtask product from `expected_occurrences_per_task_output * active_effort_per_occurrence`, calls `domain.allocation.allocate_effort()` once for normalized W0 shares and optionally once for measured absolute effort, and stores only `BaselineEffortAllocation` projections.

`validation/stages.py:43-163` validates operational identity, ordering, dependencies, nested baseline estimates, `PER_OPERATION`, and compatible units. `validation/stages.py:166-225` validates the resolved task-output contract, allocation coverage, and allocation ratios against deterministic products. `validation/stages.py:228-263` contains the shared `effort_product()` and operand canonicalization logic.

### Provider-driven transformation

`application/transformation_decomposition.py:76-145` implements `decompose_transformation()`. It first calls `validate_task_decomposition_consistency()` and only then resolves a transformation provider. It cannot currently run without a provider.

`application/transformation_decomposition.py:147-245` drives the four semantic stages through `call_stage()`: RETAIN/REMOVE classification, agentic-task synthesis, human/agent activity modeling, and activity-effort estimation. Each response is validated before it is passed to the next request. Provider SDK and payload coupling is isolated in `application/_provider_stage.py` and provider implementations.

`application/transformation_decomposition.py:248-344` implements `_assemble_transformation_result()`. This is the current mixed boundary: it performs deterministic calibration and support-work resolution, invokes the provider-independent staged handoff, assembles `TransformationDecompositionResult`, and then invokes the optional/provider-backed semantic evaluation.

`application/transformation_decomposition.py:400-552` contains deterministic baseline projection and partition helpers. `_apply_baseline_allocation()` attaches calibrated effort or normalized allocation ratios to classification rows; `_calibrated_subtask_efforts()` derives products and scales their ratios to supplied absolute W0; `_apply_calibrated_partition()` derives retained and gross-removed absolute work from classified rows; `_select_baseline_calibration()` chooses supplied W0 or a bottom-up total.

`application/activity_effort_estimation.py:28-125` implements `resolve_activity_support_work()`. It deterministically multiplies activity occurrence and active effort operands, converts units when absolute calibration exists, and emits the existing `SupportWorkInputs` contract. It does not call providers.

`application/staged_pipeline.py:25-145` implements `_run_staged_pipeline()`. It validates the operational/classification chain, checks that any classification effort agrees with the explicit accounting input, and dispatches exactly once to `account_absolute()` or `account_normalized()`.

`domain/accounting.py:107-239` is the sole W0/W1 formula authority. `account_normalized()` and `account_absolute()` enforce the baseline partition and compute post-transformation work from retained work plus resolved support work. `domain/allocation.py:allocate_effort()` is the allocation authority.

`application/normalized_estimation.py:40-91` derives normalized accounting from the existing baseline allocations and classification, then calls `_assemble_transformation_result()` at `:188-199`. This is a provider-driven convenience path, not a separate accounting implementation.

### Composition

`application/provider_service.py:22-90` implements `decompose()`: it calls `decompose_task()` and then `decompose_transformation()` with an explicit accounting input. It owns composition only and should remain outside the deterministic computation boundary.

## Reusable components and coupling points

### Reusable deterministic components

- `validate_task_decomposition_consistency()` rejects incomplete or inconsistent baseline state before transformation work begins.
- `validate_stage_chain()` and the stage validators enforce identity, coverage, dependency, unit, and `PER_OPERATION` rules without providers.
- `effort_product()` and `canonicalize_effort_operands()` provide the existing operand/product and unit-normalization rules.
- `resolve_activity_support_work()` converts canonical activity estimates into `SupportWorkInputs` without semantic inference.
- `_run_staged_pipeline()` is already provider-independent and is the final validation/accounting boundary.
- `account_absolute()`, `account_normalized()`, and `allocate_effort()` are authoritative deterministic implementations.
- Existing frozen Pydantic contracts are sufficient: `TaskDecomposition`, `TransformationDecompositionRequest`, `RetainRemoveClassification`, `AgenticTaskSynthesis`, `HumanAgentActivityModel`, `ActivityEffortEstimation`, and `TransformationDecompositionResult`.

### Coupling that prevents direct reuse

- `decompose_transformation()` resolves and type-checks a `TransformationDecompositionProvider` before entering the internal pipeline (`transformation_decomposition.py:132-145`).
- `_assemble_transformation_result()` requires provider response provenance and always runs `_evaluate_transformation()`, whose contract requires an evaluator or provider capability (`transformation_decomposition.py:248-344,349-398`). A provider-free path cannot call it unchanged.
- `_allocate_baseline()` is deterministic but is private to task decomposition and accepts a full `TaskDecompositionRequest`, coupling baseline reallocation to the provider-facing request shape (`task_decomposition.py:299-342`).
- Baseline product totals are recomputed independently in `_calibrated_subtask_efforts()` and `_select_baseline_calibration()`. `_allocate_baseline()` and `resolve_activity_support_work()` also spell out the same operand multiplication rather than sharing `effort_product()` across compatible estimate types. These are small duplication risks, not evidence for a new abstraction layer.
- `TransformationDecompositionResult` includes semantic provenance/evaluation fields because the provider path produces them. The existing result contract can still represent a provider-free result with empty provider provenance and no semantic evaluation; this should be confirmed against the current optional field defaults before implementation.

## Canonical inputs and derived outputs

### Authoritative inputs

- `TaskDecomposition.operational_decomposition`, including the frozen `TaskOutputContract` and nested `OperationalSubtask.baseline_effort` operands.
- `TaskDecomposition.baseline_effort_allocations` as the current canonical allocation projection; its consistency must be checked against nested operands before use.
- Edited `RetainRemoveClassification`, whose subtask IDs are authoritative and whose labels determine the baseline partition.
- Edited `AgenticTaskSynthesis` and `HumanAgentActivityModel`, which provide the canonical activity relationships needed to validate activity estimates.
- Edited `ActivityEffortEstimation`, whose occurrence and active-effort operands determine support work.
- Explicit `AbsoluteEffortInput` or `NormalizedAccountingInput` in `TransformationDecompositionRequest`; no accounting ratio or total should be inferred from redundant caller fields.

### Deterministic projections

- Per-subtask baseline products and normalized allocation ratios.
- Absolute calibrated subtask efforts when a measured W0 is supplied.
- Retained human work and gross removed work derived from classification and calibrated baseline operands.
- AI interaction and verification support inputs derived from activity categories and activity products.
- W0, W1, support ratios, effect classification, and absolute/normalized accounting fields.
- The existing `TransformationDecompositionResult` assembly and provenance concatenation.

The dependency direction is therefore `TaskDecomposition + edited semantic stage contracts + explicit accounting mode -> validation -> operand products/calibration -> support inputs and partition -> domain accounting -> existing result`. Products, totals, weights, partitions, and accounting metrics are derived and must not become additional recomputation inputs.

### Effect of edits

- Editing a RETAIN/REMOVE label changes only the W0 partition after the classification contract is revalidated; it must not change the operational baseline.
- Editing an activity category or activity estimate changes resolved support work after activity references, cardinality, units, and `PER_OPERATION` are revalidated.
- Editing nested baseline operands changes products, allocation ratios, absolute calibration, and consequently both the W0 partition and any normalized support conversion. The associated allocation projection must be recomputed or the edited state must be rejected as inconsistent; silently trusting stale allocations is unsafe.
- Editing the task-output contract changes the denominator definition and therefore must be treated as a canonical-state change, not as a reporting-only edit. The same contract remains nested in the operational decomposition consumed by every stage.
- Editing transformation descriptions or contexts has no deterministic effect once semantic stage outputs are supplied; those fields remain provenance/context, not hidden computation inputs.

## Recommended smallest architecture

### Shared deterministic orchestration

Extract the deterministic body of `_assemble_transformation_result()` into one internal application function that accepts the existing `TransformationDecompositionRequest`, the four already-validated stage contracts, and their optional provider provenance. It should perform only baseline calibration, support-work resolution, calibrated partitioning, `_run_staged_pipeline()`, and construction of the existing `TransformationDecompositionResult`.

Keep semantic evaluation outside that function. The provider-driven entry point calls the shared deterministic function after `_classify_transformation()` and then attaches its existing diagnostic evaluation. The provider-free entry point calls the same function with edited canonical stage contracts and no provider or evaluator. `estimate_transformation()` continues to use the same shared function through its existing normalized bridge.

This is an extraction of existing sequencing, not a second computation path. It does not require a new schema, adapter, wrapper contract, dependency engine, or provider interface. The only unavoidable production change is making the current mixed assembler’s deterministic portion callable without a provider and keeping provider-specific evaluation/provenance at the entry-point boundary.

### Proposed public entry point

Add one application-level `recompute_transformation()` entry point using existing contracts rather than a new request model. Its inputs should be the existing `TransformationDecompositionRequest` plus the existing edited `RetainRemoveClassification`, `AgenticTaskSynthesis`, `HumanAgentActivityModel`, and `ActivityEffortEstimation` contracts. Its return type should be the existing `TransformationDecompositionResult`.

The entry point should not accept a provider, model, evaluator, persisted event, workflow object, precomputed products, totals, weights, support totals, or alternate accounting formulas. It should validate all supplied state, call the shared deterministic orchestration, and fail with existing validation/accounting errors if state is incomplete or inconsistent. It must never invoke a provider implicitly.

For baseline edits, the implementation should reuse the existing allocation logic against the authoritative nested baseline operands before transformation accounting. If the current private `_allocate_baseline()` signature prevents that reuse, make the smallest signature-level extraction to accept an operational decomposition and optional measured effort; do not construct a fake provider request or introduce a public allocation stage. If the integration contract instead treats `TaskDecomposition` as immutable and rejects stale allocations, that decision must be explicit and tested.

## Rejection behavior without providers

The provider-free entry point should reject, before any accounting call:

- missing task-output contract or missing nested baseline estimates;
- unknown, duplicate, missing, or out-of-order subtask/activity references;
- incomplete baseline allocations or allocations whose ratios do not match canonical products;
- missing classification, synthesis, activity model, or activity estimates required by the supplied stage relationships;
- incompatible units or time bases, including non-`PER_OPERATION` baseline/activity operands;
- partial absolute efforts or partial normalized ratios;
- mismatch between classified effort and explicit absolute/normalized accounting input;
- zero or non-positive calibration where the existing accounting rules reject it.

These checks are already represented by `validate_task_decomposition_consistency()`, `validate_stage_chain()`, the later stage validators, `_validate_effort_handoff()`, `resolve_activity_support_work()`, and `account_absolute()`/`account_normalized()`. The implementation should compose those checks in dependency order rather than add a second validation framework.

## Required changes

1. Define the exact existing-contract argument shape for `recompute_transformation()` and document whether baseline allocation projections are refreshed from edited nested operands or stale projections are rejected.
2. Extract the deterministic portion of `_assemble_transformation_result()` so provider-driven and provider-free entries share one computation and result assembly.
3. Reuse all existing stage validators before support resolution and accounting; add only focused tests for provider absence, edited classification/activity state, incomplete state, and absolute/normalized equivalence.
4. Remove no public fields or persisted readers in this phase. Confirm the existing optional result fields and exports before exposing the new function.
5. Update public exports and integration documentation only after the entry-point contract is approved.

## Risks and unresolved decisions

- The current `validate_stage_chain()` validates only operational decomposition and RETAIN/REMOVE classification. The provider-free path must explicitly invoke the existing synthesis, activity-model, and activity-estimate validators in the same dependency order; otherwise it could accept referentially incomplete state.
- `TransformationDecompositionResult` carries provider-oriented provenance and semantic-evaluation fields. The result contract appears suitable for an empty-provider recomputation, but this must be confirmed by model construction tests rather than solved with a new result model.
- Baseline allocations are stored projections. The integration contract must choose between deterministic refresh on nested baseline edits and rejection of any stale `TaskDecomposition`. Refresh is preferable for edited canonical state, but it requires decoupling `_allocate_baseline()` from `TaskDecompositionRequest`.
- `_calibrated_subtask_efforts()` and `_select_baseline_calibration()` duplicate total derivation. Consolidating them during the same change is desirable, but only if it does not alter Decimal precision, unit conversion order, or zero-total behavior.
- Existing semantic evaluation is a diagnostic provider/evaluator operation, not deterministic validation. The provider-free result should not pretend to reproduce that evaluation; semantic review remains outside this entry point.
- Persisted payload migration and event handling remain application/consumer responsibilities and are outside this library change.

## Acceptance criteria

- `decompose_transformation()` and `recompute_transformation()` converge on one deterministic orchestration and one accounting implementation.
- The provider-free path performs zero provider SDK calls, evaluator calls, network calls, or persistence operations.
- Existing absolute and normalized known-answer results remain identical, including W0/W1, support-ratio bases, units, tolerances, and zero-denominator behavior.
- Edited classifications and activity estimates produce deterministic updated results; incomplete or inconsistent state fails before accounting and without provider fallback.
- Baseline products and allocations remain bottom-up and `PER_OPERATION`; no caller-supplied redundant product, total, or weight is required.
- `domain/accounting.py` remains the only W0/W1 formula authority and `allocate_effort()` remains the allocation authority.
- The existing `TransformationDecompositionResult` remains the output contract; no parallel recomputation schema or compatibility adapter is introduced.
- Focused provider-free tests cover fresh canonical input, edited state, validation rejection, absolute/normalized parity, and provider-call count. Existing credential-free non-live tests and invariant checks continue to pass.
