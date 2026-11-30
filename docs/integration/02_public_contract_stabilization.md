# Phase 1B: Public-Contract Stabilization

## Scope and outcome

Implemented on branch `main` at commit `12fbac2e4d3cba003718ae4c6cd529ccf5628c8`.

Scope was limited to public Pydantic initialization and regression stabilization. No recomputation API, persistence migration, measured-effort extension, accounting change, provider call, or new contract was introduced.

## Root causes

`TaskDecompositionRequest` declared `baseline_effort` as the quoted annotation `"EffortQuantity | None"`, but `EffortQuantity` was not imported into `src/task_transmorph/contracts/provider.py`. Pydantic therefore left the public model incomplete and consumers received:

```text
PydanticUserError: TaskDecompositionRequest is not fully defined
```

The same module contained unnecessary quoted references for already imported `AgenticTaskSynthesis` types. These were resolved at the source rather than by requiring consumer-side `model_rebuild()` calls.

Two test failures were stale assertions, not implementation defects:

- rubric assertion expected `one parent-output denominator` instead of the authoritative `one task-output denominator`;
- prompt assertion expected `external parent-output volume` instead of `external task-output volume`.

## Changed files

### `src/task_transmorph/contracts/provider.py`

- Imported the existing `EffortQuantity` contract.
- Changed `TaskDecompositionRequest.baseline_effort` to a direct `EffortQuantity | None` annotation.
- Removed unnecessary quoted annotations for existing `AgenticTaskSynthesis` references.
- Added no schemas, wrappers, adapters, or compatibility properties.

### `tests/test_evaluation_contracts.py`

- Updated two stale semantic prompt/rubric assertions to the consolidated `task_output` terminology.
- No validation was weakened and no accounting assertion was removed.

### `tests/test_import_boundary.py`

- Added one fresh-subprocess regression that imports every public provider-request model, verifies Pydantic completion, and directly constructs `TaskDecompositionRequest` without `model_rebuild()`.

### `docs/integration/02_public_contract_stabilization.md`

- Added this implementation and verification report.

## Reused authoritative components

- Existing public exports in `src/task_transmorph/__init__.py`.
- Existing Pydantic contracts in `contracts/provider.py` and `contracts/stages.py`.
- Existing validation in `src/task_transmorph/validation/`.
- Existing allocation in `src/task_transmorph/domain/allocation.py`.
- Existing accounting in `src/task_transmorph/domain/accounting.py`.
- Existing invariant registry and test infrastructure.

No domain formula, accounting ownership, provider boundary, optional-SDK behavior, or persisted schema was changed.

## Verification

Fresh-process public initialization succeeded without `model_rebuild()`:

```text
TaskDecompositionRequest.__pydantic_complete__ == True
TransformationDecompositionRequest.__pydantic_complete__ == True
TransformationProposalRequest.__pydantic_complete__ == True
OperationalDecompositionRequest.__pydantic_complete__ == True
RetainRemoveClassificationRequest.__pydantic_complete__ == True
AgenticTaskSynthesisRequest.__pydantic_complete__ == True
HumanAgentActivityModelingRequest.__pydantic_complete__ == True
ActivityEffortEstimationRequest.__pydantic_complete__ == True
```

Direct construction after package import also succeeded:

```python
TaskDecompositionRequest(task=TaskReference(task_name="smoke"))
```

Focused import-boundary regression:

```text
4 passed
```

Credential-free non-live suite:

```text
209 passed, 3 skipped
```

Invariant registry:

```text
1 passed
```

Targeted Ruff and format checks:

```text
All checks passed!
2 files already formatted
```

`git diff --check` passed. No paid LLM calls were made.

## Diff review

The implementation diff is limited to three source/test files plus this report:

```text
3 files changed, 28 insertions(+), 6 deletions(-)
```

The source change is a direct import/annotation correction. The test changes add one fresh-process contract regression and align two assertions with the already-authoritative consolidated contract. There are no new abstractions, duplicate calculations, compatibility layers, or scope-expanding refactors.

## Remaining issues

Phase 1B establishes public model initialization but does not address the remaining readiness items from `01_readiness_audit.md`:

- provider-free recomputation for edited canonical transformation state;
- measured-effort and benchmark-input extensions;
- Agentic AI Compass API/frontend migration;
- persisted-payload migration and deployment coordination.

Those remain deferred to later phases.
