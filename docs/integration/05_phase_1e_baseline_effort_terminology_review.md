# Phase 1E: Baseline Effort Terminology Review

## Scope and conclusion

This is a read-only review of baseline-effort terminology across public contracts, application APIs, internal computation, tests, benchmarks, and documentation. No production code, serialized schema, accounting formula, or invariant was changed.

The approved naming change renames the public `recompute_transformation()` keyword parameter from `baseline_effort` to `user_provided_baseline_effort`. That parameter is not a resolved baseline and is not an estimate: it is an explicitly supplied absolute quantity used to calibrate the recomputation path in absolute mode. The implementation also updates its docstring, validation messages, focused tests, and Phase 1D usage examples.

Do not rename the existing Pydantic fields in this phase. In particular, `TaskDecompositionRequest.baseline_effort` and `OperationalSubtask.baseline_effort` are serialized public fields with existing consumers and different migration concerns. Their terminology should be clarified and revisited as a schema migration, not silently changed as part of the recomputation keyword cleanup.

## Terminology rule applied

| Term | Meaning in this repository | Review result |
| --- | --- | --- |
| `estimated_` | Inferred, model-generated, or otherwise estimated effort | Use for bottom-up estimate operands and estimate-oriented documentation. |
| `user_provided_` | Explicit effort supplied by the caller/host | Use for recomputation's absolute calibration keyword. |
| `calibrated_` | A derived effort adjusted to a supplied baseline | Keep only for mathematical scaling; resolved terminology is used for partition projections. |
| Unqualified baseline effort | Resolved canonical effort consumed by accounting | Keep for canonical `W0`/allocation/accounting concepts, not raw estimate inputs. |

The rule is about provenance and computational state, not about absolute versus normalized representation. A normalized ratio is still not an estimate merely because it uses `W0 = 1.0`, and an absolute quantity is not necessarily user-provided merely because it has units.

## Findings by surface

### Public contracts

- `BaselineSubtaskEffortEstimate` is correctly estimate-oriented. Its operands (`expected_occurrences_per_task_output` and `active_effort_per_occurrence`) are inferred or supplied facts used to derive the canonical product. The class name is already appropriately explicit.
- `OperationalSubtask.baseline_effort` points to a `BaselineSubtaskEffortEstimate`, so the field is an estimate despite its unqualified name. The semantically clearer Python name would be `estimated_baseline_effort`; however, changing it would change the serialized operational decomposition schema. Preserve the wire name for now and treat a future field rename as a versioned/aliased schema migration.
- `BaselineEffortAllocation.effort` is an unqualified resolved allocation. It is appropriate: it is the canonical effort projection used by accounting when absolute effort is available. `weight_ratio` remains explicitly normalized and must not be renamed to an effort quantity.
- `AbsoluteEffortInput.baseline_human_effort` is the canonical accounting `W0`, not an additional input to sum. Its unqualified baseline meaning is correct and should remain unchanged.
- `BaselineSubtaskEffortEstimate.estimate_source` currently serializes `"estimated"` or `"supplied"`. The semantic vocabulary requested here would prefer `"estimated"` or `"user_provided"`, but changing the literal is a serialized-enum migration. Retain the current values until a deliberate compatibility migration is approved; update prose to say “user-provided” where the current wire value `supplied` means that provenance.

### Application APIs and internal parameters

- `recompute_transformation(..., user_provided_baseline_effort=...)` is now explicit about its provenance. Absolute mode requires it; normalized mode rejects it. This makes the existing mode boundary explicit without changing the accounting path.
- `_allocate_baseline_from_operational(..., user_provided_baseline_effort)` receives the explicit quantity in the recomputation path and remains distinct from the resolved allocation it materializes. It is not called `calibrated_baseline_effort` because allocation is the operation that materializes effort from the input.
- `resolve_activity_support_work(..., baseline_effort=...)` receives a selected resolved baseline quantity that may be passed from the application or selected from `AbsoluteEffortInput`.
- `_allocate_absolute_baseline_efforts()` uses allocation terminology because it materializes absolute per-subtask values from bottom-up proportions. The partition helper uses resolved terminology because it derives the canonical partition.
- `_select_baseline_effort()` describes source selection; `baseline_calibration_source` remains the serialized provenance field because it records the source used for absolute accounting adjustment.

### Tests and benchmarks

The recomputation keyword occurs in `tests/test_staged_pipeline.py` and in the Phase 1D integration examples. Those call sites should be updated together with the public parameter and should retain the existing absolute/normalized, edited-state, stale-allocation, and validation coverage.

The benchmark helpers use canonical `baseline_effort_allocations` and `baseline_human_effort` inputs; these are resolved allocation/accounting concepts and should not be mechanically renamed. Replay code contains legacy payload keys such as `baseline_effort_estimates`; those are payload migration boundaries and must not be conflated with the current nested contract.

No benchmark computation needs to change. In particular, benchmark results must continue to compare canonical accounting values and must not infer a provenance change from `accounting_mode`.

### Documentation

Current reference documentation generally distinguishes supplied/calibrated baseline effort from bottom-up estimates, but the same unqualified `baseline_effort` label is used for both the nested estimate field and the recomputation calibration argument. Update current API prose and examples to use “user-provided baseline effort” for the recomputation argument. Preserve historical documents as historical evidence; do not rewrite old migration records to pretend that the old API name was never used.

## Compatibility implications

### Python API

The recomputation argument is keyword-only, so callers using `baseline_effort=` will fail with an unexpected-keyword error after the rename; there is no positional compatibility path for this parameter. The function is public and exported from both `task_transmorph.application` and the top-level package, so the rename needs a release-note/API migration entry and focused absence/presence tests.

The smallest compatibility-preserving implementation could temporarily accept both keywords, but that would add a compatibility shim and an ambiguous duplicate-input rule. Under the repository's current guidance, do not add that shim without concrete downstream caller evidence. Prefer the single precise keyword in the next intentional API change.

### Serialized schemas and persisted payloads

`recompute_transformation()` does not take a Pydantic request containing this keyword, so its parameter rename does not itself alter serialized models. Renaming `TaskDecompositionRequest.baseline_effort`, `OperationalSubtask.baseline_effort`, or the `estimate_source` literal would alter JSON/schema output and strict `extra="forbid"` input compatibility. Those changes require aliases or an explicit payload migration and should not be bundled with this small API clarification.

`AbsoluteEffortInput.baseline_human_effort`, `TaskDecomposition.baseline_effort_allocations`, and `ClassifiedSubtask.baseline_effort_ratio` are established accounting/schema names. They should remain unchanged because they denote canonical W0, resolved allocation, and baseline-relative classification representation, respectively.

## Provenance, calibration, and accounting-mode coupling

The current computation path keeps the important separation:

1. bottom-up estimate operands produce products and normalized allocation weights;
2. a supplied absolute W0 may calibrate those proportions into absolute subtask effort;
3. accounting mode selects normalized or absolute representation; and
4. `domain/accounting.py` computes W0/W1 and validates the baseline partition.

There are two terminology risks, but neither justifies a new contract:

- `BaselineEffortAllocation.allocation_source` (`estimated`/`host`) can be read as one provenance axis even though relative allocation evidence and absolute calibration provenance are separate axes. With a supplied W0, the ratios can still be bottom-up estimated while absolute values are materialized from a user-provided quantity. Do not use this field or `accounting_mode` as a substitute for explicit provenance.
- `estimate_source` uses `supplied` rather than `user_provided`, but its value describes the estimate operands, not whether later accounting is absolute. Do not rename or derive it from accounting mode.

The review therefore recommends terminology-only clarification, not a new provenance model, calibration field, accounting mode, allocator, or formula.

## Invariants and verification scope

Any implementation of the approved keyword rename must preserve:

- `CMP-001` — bottom-up baseline product;
- `CMP-004` — allocation normalization and reconciliation;
- `CMP-005` — `W0 = retained_human_work + gross_removed_work`;
- `CMP-010` — bottom-up allocation precedence;
- `CMP-009` — no external parent-volume multiplication; and
- `BND-003` — transformation consumes the existing baseline rather than regenerating semantic subtasks.

The focused verification should be the existing recomputation tests and invariant registry test, followed by the normal credential-free test, Ruff, format, compile, and `git diff --check` commands when implementation is authorized. This review itself changes documentation only.

## Recommendation

Approve one implementation change: rename the public recomputation keyword to `user_provided_baseline_effort`, update its docstring/errors/tests/examples, and leave all serialized contract fields and accounting-domain terminology unchanged. Record the clearer future candidates— `OperationalSubtask.estimated_baseline_effort` and an `estimate_source="user_provided"` wire value—as separate versioned schema work, not as part of Phase 1E.
