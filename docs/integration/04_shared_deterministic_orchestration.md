# Phase 1D: Shared Deterministic Orchestration

## Scope and outcome

Implemented on branch `main` at commit `e7ae91606b0f7c3b9d489ead28b476f352b5101e` (working tree; not committed). The implementation exposes provider-free recomputation through the existing deterministic transformation path. No new schema, contract, provider abstraction, persistence behavior, workflow behavior, or accounting formula was introduced.

The provider-driven transformation path and `recompute_transformation()` now share `_compute_transformation_result()`. Provider-backed semantic evaluation remains in `_assemble_transformation_result()` after deterministic accounting. The recomputation entry point accepts the existing `TransformationProposalRequest`, an `AccountingMode`, and an optional `user_provided_baseline_effort` `EffortQuantity`; it constructs the existing accounting input contracts internally and performs no provider, evaluator, network, or persistence operation.

## Changed files

### `src/task_transmorph/application/transformation_decomposition.py`

- Extracted deterministic calibration, support-work resolution, partitioning, staged validation/accounting, provenance assembly, and `TransformationDecompositionResult` construction into `_compute_transformation_result()`.
- Kept `_assemble_transformation_result()` as the provider-path wrapper that invokes the shared computation and then performs the existing semantic evaluation.
- Added public `recompute_transformation()` using the existing `TransformationProposalRequest`, four existing transformation stage contracts, `AccountingMode`, optional `user_provided_baseline_effort`, and the existing `TransformationDecompositionResult`.
- Recomputed classification effort or normalized ratios from canonical baseline allocations before accounting.
- Validated edited operational, classification, synthesis, activity, and activity-effort state in dependency order before deterministic computation.

### `src/task_transmorph/application/task_decomposition.py`

- Extracted the deterministic allocation body into `_allocate_baseline_from_operational()` so recomputation can regenerate normalized and measured allocations from nested baseline operands without fabricating a provider request.
- Reused `effort_product()` for baseline allocation operands, removing one duplicate product expression while preserving Decimal arithmetic, `PER_OPERATION`, and `allocate_effort()` behavior.
- Existing provider-driven task decomposition continues to call the same allocation implementation.

### Public exports

- Exported `recompute_transformation()` from `task_transmorph.application` and the top-level `task_transmorph` package.

### Tests

- Added stale-allocation regeneration and invalid activity-reference regressions in `tests/test_staged_pipeline.py`.
- Added provider-driven/provider-free quantitative parity coverage in `tests/test_agentic_task_synthesis.py`.
- The tests use existing fixtures, contracts, validators, and provider doubles; no paid or live provider calls were added.

## Reused components and preserved invariants

- `validate_operational_decomposition()`, `validate_retain_remove_classification()`, `validate_agentic_task_synthesis()`, `validate_human_agent_activity_model()`, and `validate_activity_effort_estimation()` remain the stage validation authorities.
- `validate_task_decomposition_consistency()` validates regenerated allocation coverage and ratios.
- `effort_product()` remains the baseline product authority for allocation and calibration operands.
- `allocate_effort()` remains the allocation authority for normalized W0 and optional absolute materialization.
- `resolve_activity_support_work()` remains the support-work conversion authority.
- `_run_staged_pipeline()` remains the provider-independent accounting handoff and dispatches to `account_absolute()` or `account_normalized()`.
- `domain/accounting.py` remains the sole W0/W1 formula authority.
- The existing task-output denominator, `PER_OPERATION` basis, unit conversion, Decimal precision, calibration precedence, support-ratio bases, tolerances, and zero-denominator behavior were preserved.

For recomputation, nested operational baseline estimates are authoritative. Stored `baseline_effort_allocations` are treated as derived projections and regenerated, including after stale or edited allocation data. Absolute measured effort comes only from `AbsoluteEffortInput.baseline_human_effort`; normalized mode does not fabricate measured effort. Classification effort and ratios are then regenerated from the refreshed allocation projection before the existing staged handoff.

## Verification

Fresh package import exposes the new entry point:

```text
callable(task_transmorph.recompute_transformation) == True
```

Focused deterministic and transformation tests:

```text
26 passed
```

Full credential-free non-live suite:

```text
216 passed, 3 skipped
```

Invariant registry test:

```text
1 passed
```

Targeted Ruff checks for changed source and tests:

```text
All checks passed!
```

Compilation passed with `PYTHONPYCACHEPREFIX=/tmp/task-transmorph-pycache`; the repository's existing `src/**/__pycache__` files are not writable, so direct default-cache `compileall` was not usable. `git diff --check` passed.

The parity regression confirms that provider-driven and provider-free paths produce identical quantitative accounting for the same canonical stage state. Additional regressions cover stale derived allocations and invalid references. The full suite retains existing provider-call and optional-provider isolation coverage.

## Diff review

Production changes are limited to the shared deterministic extraction, the reusable baseline-allocation helper, and public exports. Test changes add focused recomputation coverage. No existing contract fields were removed, no compatibility adapter was added, and no unrelated source or documentation file was modified by this phase.

## Unresolved issues

- The API accepts the four edited stage contracts as separate existing-model arguments because the current contracts do not provide a single canonical container for the pre-accounting transformation stages. No new container was introduced.
- Semantic evaluation is intentionally absent from provider-free results; it remains a provider/evaluator diagnostic responsibility and must be performed by the host if desired.
- Persistence migration, event handling, workflow orchestration, and Agentic AI Compass integration remain outside this phase.
- Existing unrelated Ruff findings remain outside the changed files and were not modified.

## Phase 1D acceptance-criteria review

The following subsection records the pre-correction gap identified during review. The final completion update below supersedes its unresolved contract conclusion.

### Public operand ownership

The current public request requires redundant accounting operands. `TransformationDecompositionRequest` requires an `AbsoluteEffortInput` or `NormalizedAccountingInput` (`src/task_transmorph/contracts/provider.py:73-102`). `AbsoluteEffortInput` requires `baseline_human_effort`, `retained_human_work`, and `gross_removed_work` (`src/task_transmorph/contracts/effort.py:191-231`), while `NormalizedAccountingInput` requires retained and gross-removed ratios (`:234-274`). The latter fields are derived from canonical subtask allocations and classification, not independent authoritative recomputation inputs.

Absolute recomputation uses only `user_provided_baseline_effort` as the calibration input. `recompute_transformation()` regenerates allocations from nested baseline operands, `_apply_baseline_allocation()` regenerates classification effort, and `_apply_resolved_partition()` replaces the supplied retained and gross-removed absolute values before `_run_staged_pipeline()` (`src/task_transmorph/application/transformation_decomposition.py:370-427,614-643`). Thus the absolute retained/removed fields are required for model construction but ignored as authoritative values.

Normalized recomputation does not replace the supplied retained and gross-removed ratios. It regenerates classification ratios, then `_validate_effort_handoff()` requires those regenerated ratios to equal the ratios supplied in `NormalizedAccountingInput` (`src/task_transmorph/application/staged_pipeline.py:68-145`). The ratios are therefore redundant caller inputs and consistency checks rather than values derived solely from canonical state.

This was the pre-correction acceptance gap. It was resolved without changing either accounting contract by moving accounting-input construction inside `recompute_transformation()`.

### Minimal public usage

With the current contracts, callers must provide all existing stage contracts plus the redundant accounting fields. `baseline`, `classification`, `synthesis`, `activities`, and `estimates` below are existing canonical models:

```python
from decimal import Decimal

from task_transmorph import (
    AbsoluteEffortInput,
    EffortQuantity,
    EffortUnit,
    NormalizedAccountingInput,
    TimeBasis,
    TransformationDecompositionRequest,
    recompute_transformation,
)

absolute_request = TransformationDecompositionRequest(
    task_decomposition=baseline,
    accounting_input=AbsoluteEffortInput(
        baseline_human_effort=EffortQuantity(value=100, unit=EffortUnit.EFFORT, time_basis=TimeBasis.PER_OPERATION),
        retained_human_work=EffortQuantity(value=60, unit=EffortUnit.EFFORT, time_basis=TimeBasis.PER_OPERATION),
        gross_removed_work=EffortQuantity(value=40, unit=EffortUnit.EFFORT, time_basis=TimeBasis.PER_OPERATION),
    ),
)
absolute_result = recompute_transformation(
    absolute_request, classification, synthesis, activities, estimates
)
```

The absolute `retained_human_work` and `gross_removed_work` values above must currently be supplied to construct the model, although recomputation derives and overwrites them.

```python
normalized_request = TransformationDecompositionRequest(
    task_decomposition=baseline,
    accounting_input=NormalizedAccountingInput(
        retained_work_ratio=Decimal("0.60"),
        gross_removed_work_ratio=Decimal("0.40"),
    ),
)
normalized_result = recompute_transformation(
    normalized_request, classification, synthesis, activities, estimates
)
```

The normalized ratios must currently equal the ratios implied by canonical baseline allocations and classification. A verified normalized recomputation using the existing fixtures returns `W0 = 1` and `W1 = 0.65`.

### Remaining duplicated deterministic logic

- `_allocate_absolute_baseline_efforts()` independently sums `effort_product()` values to derive a bottom-up total, while `_select_baseline_effort()` independently sums the same products (`transformation_decomposition.py:544-612,645-658`). The existing shared `effort_product()` is reused, but the total/ratio sequencing is still duplicated.
- `_apply_resolved_partition()` separately sums classified effort to rebuild retained and removed work. This is necessary as a classification projection, but it repeats partition aggregation already checked by `_validate_effort_handoff()` and the accounting domain.
- Recompute validates the operational decomposition and full edited stage chain, then `_compute_transformation_result()` calls `_run_staged_pipeline()`, which validates the operational/classification prefix again. This is duplicated validation sequencing, not a second accounting formula.
- Provider classification applies baseline allocation before downstream provider stages, and the shared deterministic function applies it again. The second application ensures canonical recomputation but is redundant on the provider path.
- Activity effort multiplication in `resolve_activity_support_work()` remains a parallel product expression. It operates on `ActivityEffortEstimate`, not `BaselineSubtaskEffortEstimate`, so the existing typed `effort_product()` cannot be reused without broadening or adding an abstraction; no such change is justified by this review.

### Regression coverage verified

- Baseline edits: not explicitly covered. The added test covers stale stored allocations, but leaves nested baseline effort operands unchanged; it does not prove that editing occurrences or active effort changes the recomputed allocation and accounting.
- Classification edits: not explicitly covered through `recompute_transformation()`. Existing staged/provider tests cover classification accounting, and the parity test reuses provider-produced classification, but there is no direct edited-classification recomputation test.
- Activity-effort edits: not explicitly covered through recomputation. Existing activity tests validate operand shape and `PER_OPERATION`, but no test changes an activity estimate and asserts changed support work through the new API.
- Absolute/normalized parity: provider-driven/provider-free quantitative parity is covered for the absolute path. Normalized direct staged accounting is covered, and a manual normalized recomputation smoke check succeeded, but no regression test exercises normalized `recompute_transformation()` parity.
- Zero provider/evaluator calls: no explicit spy/count assertion exists for `recompute_transformation()`. The function has no provider or evaluator parameter and its implementation contains no provider call, but this acceptance criterion is not directly regression-protected.
- Zero-denominator behavior: existing domain/accounting tests cover zero-denominator behavior; no recomputation-specific zero-denominator test exists.

### Smallest resolution identified in the review

The review recommended permitting the recomputation boundary to derive retained/removed partitions and normalized ratios from canonical state, while leaving provider-driven accounting contracts unchanged. That recommendation is implemented in the completion update below, with the focused tests and bottom-up consolidation completed.

## Phase 1D completion update

The reviewed contract conflict is resolved. `recompute_transformation()` now accepts `TransformationProposalRequest`, the four existing canonical transformation stage contracts, `accounting_mode`, and optional `user_provided_baseline_effort`; it no longer accepts `TransformationDecompositionRequest` or any derived accounting partition fields. `TransformationDecompositionRequest`, `AbsoluteEffortInput`, and `NormalizedAccountingInput` remain unchanged for provider-driven callers and are constructed internally only for the shared deterministic path.

Minimal absolute recomputation:

```python
proposal = TransformationProposalRequest(task_decomposition=baseline)
result = recompute_transformation(
    proposal,
    classification,
    synthesis,
    activities,
    estimates,
    accounting_mode=AccountingMode.ABSOLUTE,
    user_provided_baseline_effort=EffortQuantity(
        value=100, unit=EffortUnit.EFFORT, time_basis=TimeBasis.PER_OPERATION
    ),
)
```

Minimal normalized recomputation:

```python
proposal = TransformationProposalRequest(task_decomposition=baseline)
result = recompute_transformation(
    proposal,
    classification,
    synthesis,
    activities,
    estimates,
    accounting_mode=AccountingMode.NORMALIZED,
)
```

In absolute mode, the implementation regenerates allocations from nested baseline operands, applies the measured baseline only as calibration, derives retained and gross-removed work from classification, and constructs `AbsoluteEffortInput` internally. In normalized mode, it derives the retained and gross-removed ratios from regenerated classification ratios and constructs `NormalizedAccountingInput` internally. Supplying measured effort in normalized mode or omitting it in absolute mode is rejected.

The bottom-up total is now derived through `_bottom_up_effort_products()` and reused by `_allocate_absolute_baseline_efforts()` and `_select_baseline_effort()`. Baseline allocation continues to reuse `effort_product()` and `allocate_effort()`. Repeated baseline-allocation application was removed from the shared deterministic computation; provider-driven stages apply it once before downstream semantic stages, while recomputation applies it once after canonical validation. Existing staged accounting validation remains at the accounting boundary to preserve invariant enforcement.

Regression coverage now explicitly verifies actual nested baseline operand edits, classification edits, activity-effort edits, absolute and normalized recomputation, provider/evaluator call stability, stale allocations, invalid references, and zero bottom-up denominator behavior. The provider parity test snapshots provider calls before recomputation and confirms no additional provider calls and no semantic evaluation are produced.

Final verification:

```text
Credential-free non-live suite: 216 passed, 3 skipped
Invariant registry: 1 passed
Targeted Ruff checks: All checks passed!
git diff --check: passed
Paid LLM calls: none
```

No architectural conflict remains within the approved scope. Persistence, events, workflow orchestration, and consumer migration remain outside Phase 1D.
