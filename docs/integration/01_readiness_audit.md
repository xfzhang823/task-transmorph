# Task Transmorph Readiness Audit

## Audit metadata

- Branch: `main`
- Commit: `849c3a877cda6ff16f7979b6925580bb032ebc63`
- Scope: public contracts, canonical decomposition flow, deterministic
  accounting,
  validation, tests, and persisted-payload compatibility.
- Changes made during audit: this document only.
- Paid LLM calls: none.

## Readiness assessment

Task Transmorph is not yet ready for Agentic AI Compass to delegate task-level
transformation computation as a provider-free, edit-and-recompute service.

The domain accounting and canonical decomposition boundaries are suitable for
integration, but three required gaps remain:

1. There is no minimal public provider-free recomputation API for an edited
   canonical decomposition. `decompose_transformation()` still requires a
   `TransformationDecompositionProvider` and runs semantic stages
   (`src/task_transmorph/application/transformation_decomposition.py:76-145`).
2. Public construction of `TaskDecompositionRequest` is currently broken
   without consumer-side Pydantic rebuilding. Instantiation raises
   `PydanticUserError: TaskDecompositionRequest is not fully defined` because
   `baseline_effort` is a quoted forward reference in
   `src/task_transmorph/contracts/provider.py:56-62`.
3. Existing persisted and external payloads use the pre-consolidation schema.
   Strict `extra="forbid"` models reject fields such as
   `baseline_effort_estimation`, `baseline_effort_estimates`,
   `parent_output_contract`, and `relative_effort_weight`.

The accounting core is ready for reuse after these integration contracts are
resolved. No accounting formula or domain ownership change is recommended.

## Verified capabilities

### Canonical decomposition and ownership

The documented ownership boundary is appropriate:

- `decompose_task()` produces the reusable `TaskDecomposition` baseline.
- `decompose_transformation()` consumes that baseline and must not regenerate
  it.
- Providers propose semantic facts; Python validation, allocation, calibration,
  and accounting remain authoritative.
- `decompose()` is convenience composition only; `estimate_transformation()` is
  an explicitly normalized exploratory bridge.

These boundaries are defined in `AGENTS.md`,
`src/task_transmorph/application/README.md`, and
`docs/reference/DECOMPOSITION_MODEL.md`.

The consolidated public baseline models are exported from
`src/task_transmorph/__init__.py` and
`src/task_transmorph/contracts/__init__.py`:

- `TaskOutputContract` (`contracts/stages.py:87-114`)
- `OperationalSubtask` with nested `baseline_effort`
  (`contracts/stages.py:116-137`)
- `OperationalDecomposition` (`contracts/stages.py:139-149`)
- `BaselineEffortAllocation` (`contracts/stages.py:192-222`)
- `TaskDecomposition` (`contracts/stages.py:224-266`)
- `TransformationDecompositionResult`
  (`contracts/stages.py:473-525`)

The models are frozen. Canonical baseline validation requires a nested estimate
for every subtask and a resolved task-output contract
(`src/task_transmorph/validation/stages.py:43-111`).

### Deterministic accounting

`src/task_transmorph/domain/accounting.py` is a suitable integration authority:

- `account_normalized()` fixes `W0 = 1` and computes `W1` from retained work
  plus resolved support (`:107-163`).
- `account_absolute()` validates compatible units, the baseline partition, and
  computes absolute `W0`/`W1` (`:166-239`).
- `classify_effect()` preserves neutral tolerance and allows degradation when
  support exceeds gross removal (`:90-104`).

The public accounting inputs are:

- `AbsoluteEffortInput` (`contracts/effort.py:191-231`)
- `NormalizedAccountingInput` (`contracts/effort.py:234-274`)

These preserve the required semantics:

```text
W0 = retained_human_work + gross_removed_work
W1 = retained_human_work + resolved_support_work
```

TypeScript or Agentic AI Compass should not duplicate these formulas.

### Baseline effort and allocation

The canonical baseline operand is validated and unit-normalized by
`validate_baseline_effort_estimates()` and calculated through
`effort_product()` (`src/task_transmorph/validation/stages.py:114-163,228-235`).
The allocation path derives normalized shares and uses `allocate_effort()` from
`src/task_transmorph/domain/allocation.py` through
`application/task_decomposition.py:299-342`.

Activity and baseline operands share the canonicalization helper
`canonicalize_effort_operands()` (`validation/stages.py:238+`). Both enforce
`TimeBasis.PER_OPERATION`.

### Regression coverage

The repository contains focused coverage for:

- baseline product and allocation behavior;
- activity effort products and unit rules;
- absolute and normalized accounting;
- W0/W1 partition invariants;
- allocation-to-accounting handoff;
- provider payload allowlists;
- task-context propagation;
- invariant registry metadata.

Relevant invariant IDs include `CMP-001`, `CMP-002`, `CMP-003`, `CMP-004`,
`CMP-005`, `CMP-006`, `CMP-010`, `SEM-001` through `SEM-003`, and `BND-002`
through `BND-004` in `docs/invariants/registry.yaml`.

## Readiness gaps and required changes

### 1. Add a provider-free recomputation API — required

Current behavior is provider-dependent:

- `decompose_transformation()` validates the baseline, resolves a provider,
  runs RETAIN/REMOVE classification, synthesis, activity modeling, and activity
  effort stages, then attaches deterministic accounting
  (`application/transformation_decomposition.py:132-180`).
- `validate_task_decomposition_consistency()` validates a baseline but does not
  recompute classifications, support work, or accounting.
- `staged_pipeline.py` assembles accounting only after provider-produced stage
  outputs exist.

Agentic AI Compass needs a deliberately smaller API for edited canonical state.
The target should accept an already-validated `TaskDecomposition`, edited
RETAIN/REMOVE and human-support estimate contracts, and explicit
`AbsoluteEffortInput` or `NormalizedAccountingInput`, then call the existing
validation and `domain.accounting` functions. It must not invoke providers or
regenerate subtasks.

The API should return the existing `TransformationDecompositionResult` or a
small existing result projection, not a parallel accounting model. A new
public model is optional only if the existing stage contracts cannot express
the edited inputs without allowing provider-only fields.

Acceptance criteria:

- zero provider calls;
- edited canonical decomposition is consumed exactly as supplied after
  validation;
- absolute and normalized results match existing known-answer tests;
- no W0/W1 formula is duplicated outside `domain/accounting.py`;
- support ratios, units, tolerances, and zero-denominator behavior are
  unchanged.

### 2. Fix public Pydantic initialization — required

Public consumers must not call `model_rebuild()` themselves. The current
failure is reproducible with:

```python
from task_transmorph import TaskDecompositionRequest, TaskReference
TaskDecompositionRequest(task=TaskReference(task_name="Example"))
```

The failure originates at `contracts/provider.py:59`, where
`EffortQuantity` is referenced as a string despite being an imported contract.
The public contract module also contains quoted stage references that should be
verified for eager construction.

Acceptance criteria:

- all top-level exported request and result models instantiate directly after
  `import task_transmorph`;
- no consumer-side `model_rebuild()` or `update_forward_refs()` is required;
- add a public-model initialization test covering task, transformation,
  accounting, activity, and provider-stage request models;
- preserve optional-provider SDK isolation.

### 3. Define the minimal recomputation contract — required

The existing public inputs are sufficient for accounting but not for a
provider-free transformation recomputation. The integration contract must
explicitly decide whether edited state includes:

- `RetainRemoveClassification` only;
- already-synthesized agentic tasks and human activities;
- activity effort estimates;
- explicit accounting inputs, or derivation from baseline allocations.

The safest first version accepts fully edited canonical stage state and does no
semantic inference. Missing stage state should fail clearly rather than invoke a
provider implicitly.

### 4. Measured-effort and benchmark extensibility — required for Compass use

The library already supports measured baseline effort through
`TaskDecompositionRequest.baseline_effort` and absolute accounting through
`AbsoluteEffortInput`. Normalized comparison uses `NormalizedAccountingInput`.

The gap is an explicit, provider-free way to replace or recalibrate measured
inputs after decomposition edits while preserving the bottom-up allocation
precedence. The integration API should accept measured `EffortQuantity` values
and benchmark cases as host inputs, without adding workload volume, capacity,
or scenario orchestration to this library.

Benchmark process definitions currently live outside the domain contracts in
`tests/benchmark_support.py` and `benchmarks/processes.json`. Their role should
remain test/report input, not accounting state.

### 5. Persisted-payload migration — required

The current models use strict extra-field rejection. Legacy payloads containing
the removed summary and flat estimate structures cannot be loaded directly.
The repository has a narrow benchmark replay migration in
`benchmarks/replay_transformations.py`, but that is not a general integration
migration.

Agentic AI Compass must migrate:

- API response types and normalization;
- UI fixtures and saved decomposition payloads;
- Excel/report fixtures;
- any database, object-store, workflow-history, or browser-cache payloads.

The migration target is:

```text
operational_decomposition.task_output_contract
operational_decomposition.operational_subtasks[*].baseline_effort
baseline_effort_allocations
```

No old summary contract, flat estimate array, stored product, total, or relative
weight should remain in the new persisted schema. The old and new payloads are
not wire-compatible; deployment must be coordinated or versioned explicitly.

## Optional improvements

- Add a read-only derived-total/reporting helper for presentation, provided it
  delegates to the canonical operand/product path and is not persisted.
- Add a public `recompute_accounting` name only if the minimal API cannot be
  expressed clearly through an existing application boundary.
- Add explicit schema-version metadata to external persisted payloads if Compass
  stores results across independent deployments.
- Promote `SEM-001` and related denominator identity checks only if a structural
  contract can enforce them without adding duplicate denominator fields.

These are secondary. They must not introduce scenario management, workload
volume multiplication, duplicate accounting, or another provider abstraction.

## Dependencies, risks, and unresolved questions

### Dependencies

- Agentic AI Compass API and frontend must migrate together with the
  consolidated library schema.
- Persisted payload inventory is required before removing any legacy reader.
- The consumer must choose whether edited classifications/support estimates are
  trusted host facts or still require semantic review outside this library.

### Risks

- A consumer-side recalculation could accidentally multiply per-task-output
  effort by invoices, tickets, claims, or period volume. That remains outside
  Task Transmorph's scope.
- Reimplementing W0/W1 or support-ratio conversion in TypeScript could create
  divergence from `domain/accounting.py`.
- Treating normalized ratios as measured time would corrupt absolute
  calibration.
- Independent producer/consumer deployment can leave old persisted payloads
  unreadable unless migration or versioning is completed.

### Unresolved questions

1. Which exact edited stage states will Agentic AI Compass own locally?
2. Are cached decompositions persisted in a database or only in API/frontend
   artifacts and browser state?
3. Should provider-free recomputation return a full existing
   `TransformationDecompositionResult`, or a smaller accounting projection that
   is then embedded by the consumer?
4. Is semantic validation of edited classifications performed by Compass, or is
   the provider-produced state treated as an accepted host fact?

## Proposed implementation sequence

### Phase 1: Public-contract readiness

1. Resolve all forward references during library import and add public model
   initialization tests.
2. Inventory Compass persisted payloads and select a coordinated schema-version
   migration strategy.
3. Specify the provider-free recomputation input/output using existing models.

### Phase 2: Provider-free deterministic recomputation

1. Add the smallest application entry point that accepts edited canonical stage
   state and explicit accounting inputs.
2. Reuse validation, `effort_product()`, `allocate_effort()`, and
   `domain.accounting`.
3. Add known-answer absolute/normalized tests, edited-classification tests,
   unit/basis tests, and zero-denominator tests.

### Phase 3: Compass migration

1. Migrate API and TypeScript contracts to nested `baseline_effort` and
   `task_output_contract`.
2. Remove summary, flat-array, product, total, and relative-weight consumers.
3. Update UI, exports, fixtures, and persisted-data migration.
4. Run cross-repository integration tests with provider calls mocked or absent.

### Phase 4: Removal and acceptance

1. Remove obsolete migration readers only after persisted-data verification.
2. Verify public exports and optional-provider import isolation.
3. Run the full credential-free test suites in both repositories.
4. Confirm no consumer computes accounting formulas independently.

## Current verification

The credential-free non-live suite was run during this audit. Result:

```text
175 passed, 33 failed, 3 skipped
```

The failures are dominated by direct construction of
`TaskDecompositionRequest` raising the unresolved-forward-reference Pydantic
error, with additional legacy prompt/schema assertions. This confirms that
public-model initialization is a release-blocking readiness issue, not merely an
integration preference.
