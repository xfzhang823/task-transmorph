# Phase 1E: Baseline Effort Provenance and Recalibration Review

## Scope and conclusion

This review evaluates the current baseline-effort and provider-free recalibration behavior against the Phase 1E requirements and the completed Phase 1D report in [`04_shared_deterministic_orchestration.md`](04_shared_deterministic_orchestration.md). The implementation update described by this review changes the Python recomputation keyword and selected internal terminology only. No serialized contract, test schema, benchmark payload, accounting formula, or invariant was changed; no paid or live LLM call was made.

Overall conclusion: the recalibration computation is implemented and preserves the established allocation/accounting path. The main gap is regression evidence, not a demonstrated accounting defect. The public recomputation parameter was semantically misnamed: it is now `user_provided_baseline_effort`, explicitly identifying the absolute calibration input.

Phase 1E requires terminology changes and regression tests. The approved terminology changes are now implemented without a targeted functional change to the calculation path. Remaining regression gaps are recorded below; they do not justify a new recalibration path.

## Status legend

- **Implemented and verified** — behavior is present and directly covered by existing code plus focused regression evidence or the executed test suite.
- **Implemented but unverified** — the current code expresses the required behavior, but no focused regression proves the specific requirement.
- **Partially implemented** — the behavior exists for some paths or inputs, but the requirement is incomplete or its contract is ambiguous.
- **Missing** — no current implementation or evidence was found.

## 1. Terminology and ownership

| Requirement | Status | Finding |
| --- | --- | --- |
| `estimated_` means inferred or estimated effort | **Implemented and verified** | `BaselineSubtaskEffortEstimate` and `ActivityEffortEstimate` carry inferred/planning operands; `effort_product()` derives expected effort from occurrence count × active effort. `CMP-001` and focused effort tests cover the baseline product. |
| `user_provided_` means explicitly supplied effort | **Implemented and verified** | `TaskDecompositionRequest.baseline_effort` remains a serialized compatibility field, while the public recomputation keyword is now `user_provided_baseline_effort`. `AbsoluteEffortInput.baseline_human_effort` remains the canonical accounting `W0` field. |
| `calibrated_` means derived effort adjusted against supplied baseline | **Implemented and verified** | Absolute per-subtask values are now named as allocated/resolved effort; the operation preserves bottom-up proportions while materializing absolute W0. The partition projection uses resolved terminology. |
| Unqualified baseline effort means resolved canonical effort consumed by accounting | **Implemented and verified** | `BaselineEffortAllocation.effort`, `AbsoluteEffortInput.baseline_human_effort`, and accounting result fields represent resolved canonical effort or W0. Raw nested estimate operands are the exception described below because the serialized field is historically named `baseline_effort`. |
| Estimate provenance is distinct from accounting mode | **Implemented but unverified** | `estimate_source`, `allocation_source`, `baseline_calibration_source`, and `AccountingMode` are separate fields/concepts in code, but no focused test asserts that changing mode does not rewrite provenance. |

### Naming findings

- `recompute_transformation(..., user_provided_baseline_effort=...)` is now explicit about its provenance. It remains keyword-only, required in absolute mode, rejected in normalized mode, and used as an absolute calibration quantity.
- `_allocate_baseline_from_operational(..., user_provided_baseline_effort)` receives the explicit quantity in the recomputation path. It is not called `calibrated_baseline_effort`: allocation materializes effort from the input; it does not receive a calibrated result.
- `resolve_activity_support_work(..., baseline_effort=...)` receives a selected resolved baseline quantity. It may come from `AbsoluteEffortInput` or from an application-selected bottom-up result, so the value name does not assert user provenance.
- `OperationalSubtask.baseline_effort` contains a `BaselineSubtaskEffortEstimate`, so `estimated_baseline_effort` would be a clearer Python name. It is a serialized public field used by current payloads and validators; renaming it is a separate schema migration, not part of this review's minimal change.
- `BaselineSubtaskEffortEstimate.estimate_source` uses the wire literal `"supplied"`. The requested vocabulary would prefer `"user_provided"`, but changing that literal changes serialized enum compatibility. Preserve it for now and use “user-provided” in current prose when describing its meaning.

## 2. Recalibration data flow

The provider-free path is `recompute_transformation()` in `application/transformation_decomposition.py`. Its current absolute flow is:

```text
user-provided baseline quantity
        ↓
_allocate_baseline_from_operational()
        ↓
normalized ratios + absolute allocation projection
        ↓
_allocate_absolute_baseline_efforts()
        ↓
classification absolute effort + retained/removed partition
        ↓
resolve_activity_support_work()
        ↓
absolute SupportWorkInputs
        ↓
_run_staged_pipeline() → domain.accounting.account_absolute()
        ↓
canonical W0/W1 result
```

Specific ownership is as follows:

1. `validate_operational_decomposition()` and `validate_baseline_effort_estimates()` validate/canonicalize the nested bottom-up operands. `effort_product()` remains the product authority.
2. `_allocate_baseline_from_operational()` derives weights from those products, normalizes them against synthetic `W0 = 1.0`, and optionally materializes absolute allocations against the supplied quantity. It does not use stored allocations as authoritative input.
3. `_allocate_absolute_baseline_efforts()` recomputes products from the nested estimates, converts them to the resolved baseline unit, and allocates their proportions to the resolved W0. It does not scale already resolved values.
4. `_apply_baseline_allocation()` attaches resolved absolute effort to classification rows in absolute mode, or canonical normalized ratios in normalized mode.
5. `_apply_resolved_partition()` derives retained and gross-removed absolute work from the classified rows. Gross removed work is baseline work only; it excludes newly introduced support work.
6. `resolve_activity_support_work()` multiplies activity occurrences by active effort, converts compatible units to the resolved baseline unit, and returns support inputs. In absolute mode support is absolute; in normalized mode it is divided by the selected positive bottom-up baseline effort.
7. `_run_staged_pipeline()` validates the handoff and dispatches once to the deterministic accounting domain. `domain/accounting.py` alone computes W0, W1, ratios, and effect classification.

The original nested bottom-up estimates remain the authoritative decomposition inputs. Stored `baseline_effort_allocations` are derived projections and are regenerated, including when stale allocations are present. The frozen input object is not mutated; the result receives a copied task decomposition with fresh allocations.

## 3. Requirement-by-requirement recalibration assessment

| Requirement | Status | Evidence and assessment |
| --- | --- | --- |
| User-provided effort reaches allocation | **Implemented and verified** | `recompute_transformation()` passes the quantity to `_allocate_baseline_from_operational()`. Existing recomputation tests assert changed bottom-up proportions and absolute W0. `test_provider_and_provider_free_paths_have_quantitative_parity` also exercises the absolute input. |
| User-provided effort reaches absolute allocation | **Implemented and verified** | `_allocate_absolute_baseline_efforts()` uses the supplied baseline as the allocation parent and recomputes ratios from nested products. `test_absolute_allocation_preserves_relative_proportions` verifies the allocation utility; recomputation tests verify W0 and changed allocation ratios. |
| User-provided effort reaches partitioning | **Implemented and verified** | `_apply_resolved_partition()` rebuilds retained and gross-removed quantities from classified resolved rows; staged pipeline tests and recomputation classification-edit coverage verify the resulting retained work and W1. |
| User-provided effort reaches support-work resolution | **Implemented but unverified end-to-end** | The recomputation path passes the selected calibration into `resolve_activity_support_work()`, which converts activity work to that unit. Existing activity tests cover operand multiplication and resolver behavior, but no focused recomputation test changes only the user-provided W0 and asserts support-work scaling/conversion independently. |
| User-provided effort reaches accounting | **Implemented and verified** | The internal `AbsoluteEffortInput` is constructed with the supplied W0, derived retained work, and derived gross removal; `account_absolute()` validates the partition and computes W1. Known-answer absolute/normalized accounting tests and provider/provider-free parity cover this handoff. |
| Proportional allocation is preserved | **Implemented and verified** | `allocate_effort()` divides each product by the positive product total; `_allocate_absolute_baseline_efforts()` applies the same proportions to supplied W0. Existing allocation tests cover relative proportions; the edited-baseline recomputation test checks a changed ratio. |
| Conservation of effort is preserved | **Implemented and verified** | Allocation reconciles to its parent within tolerance; accounting enforces `W0 = retained + gross_removed`; W1 is retained plus resolved support. `CMP-004`, `CMP-005`, accounting tests, and staged pipeline tests cover these invariants. |
| Original bottom-up estimates are preserved | **Implemented and verified** | Products are recomputed from nested estimate operands, not from stored absolute allocations. Phase 1D added edited nested-operands coverage; validation canonicalizes compatible units without storing products. |
| Repeated recalibration is idempotent | **Implemented but unverified** | The code path is structurally idempotent because every run starts from nested operands and regenerates allocations/classification effort. No test runs recomputation twice with the first result or repeats the same supplied W0 and compares all quantitative outputs. |
| No cumulative scaling occurs | **Implemented but unverified** | `_allocate_absolute_baseline_efforts()` allocates from products, never prior resolved classification effort, so cumulative scaling is not present in the current path. No direct regression proves repeated application does not multiply an already resolved result. |
| Unit conversion is correct | **Implemented but unverified for recomputation** | Baseline validation canonicalizes compatible estimate units; calibrated products and activity support convert to the supplied baseline unit. Existing unit conversion and mismatch tests cover the lower-level functions, but no end-to-end recomputation case uses bottom-up hours and a user-provided minutes/hours baseline. |
| Time-basis handling is correct | **Implemented and verified at boundaries** | Baseline/activity calibration requires `PER_OPERATION`; absolute accounting requires matching units/time bases. Existing baseline per-operation, activity, and accounting mismatch tests cover rejection. A recomputation-specific positive and negative time-basis pair is not separately present. |
| Calibration precedence is correct | **Implemented but unverified as a focused recomputation matrix** | Provider-driven absolute accounting selects supplied W0; normalized/activity flows select the bottom-up total when no absolute W0 exists. Phase 1D documents and implements this precedence, but tests do not explicitly compare supplied-vs-bottom-up alternatives across all entry points. |
| Invalid/zero effort is rejected | **Implemented and verified** | Negative quantities are rejected by contract validation; zero product totals reject allocations or calibration, and zero absolute W0 reaches `ZeroBaselineError`. `test_recompute_transformation_rejects_zero_bottom_up_denominator`, allocation tests, and accounting tests cover the principal cases. A direct zero user-provided W0 recomputation test is missing. |
| Retained work changes correctly | **Implemented and verified** | Classification determines the partition over recalibrated rows; classification-edit tests assert retained work changes while W0 remains the supplied baseline. |
| Removed work changes correctly | **Implemented and verified** | Gross removal is recomputed from the RETAIN/REMOVE labels and calibrated rows; partition tests cover all-retained/all-removed and mixed cases. |
| Support work changes correctly | **Implemented but unverified for W0-only recalibration** | Activity edits change support work and W1, and resolver/accounting tests cover support bases. There is no focused test proving that changing only W0 preserves activity semantics while changing absolute support values proportionally and normalized support ratios appropriately. |
| Normalized ratios remain dimensionless | **Implemented and verified** | Normalized recomputation rejects a supplied absolute baseline and regenerates `baseline_effort_ratio`; accounting fixes W0 at 1. Existing normalized recomputation and absolute/normalized accounting equivalence tests cover this boundary. |
| W0/W1 semantics remain unchanged | **Implemented and verified** | `domain/accounting.py` remains sole authority; known-answer tests assert W0/W1, gross removal, support, ratios, and effect behavior. |
| Provider-free execution is preserved | **Implemented and verified** | `recompute_transformation()` has no provider/evaluator parameter or call. The parity regression snapshots provider calls and confirms no added provider calls and no semantic evaluation; the full suite passed. |

## 4. Authoritative inputs and derived projections

| Data | Authority | Treatment during recalibration |
| --- | --- | --- |
| Nested `BaselineSubtaskEffortEstimate` operands | Authoritative baseline estimate inputs | Validated/canonicalized, then multiplied into products. |
| `TaskDecomposition.baseline_effort_allocations` | Derived projection | Regenerated from nested products; stale values are not trusted. |
| `user_provided_baseline_effort` (currently `baseline_effort`) | Authoritative absolute calibration input in recomputation | Used as W0 target, allocation parent, support conversion basis, and accounting baseline. |
| `ClassifiedSubtask.effort` / `baseline_effort_ratio` | Derived classification projection | Rebuilt from fresh allocations according to accounting mode. |
| Retained and gross-removed accounting fields | Derived partition | Rebuilt from classification; not independently supplied to recomputation. |
| Activity occurrence and active-effort operands | Authoritative support estimate inputs | Multiplied and converted by the support resolver. |
| Support-work inputs | Derived resolver projection unless supplied through provider-driven accounting | Resolved once before accounting; no support work is added to gross removal. |
| W0/W1, ratios, effect | Canonical accounting outputs | Computed only by `domain/accounting.py`. |

This ownership is consistent with Phase 1D and avoids a second compute path.

## 5. Provenance, calibration, and accounting-mode coupling

No unnecessary computational coupling was found. The current path correctly separates:

- estimate provenance (`estimate_source` on estimate operands);
- allocation provenance (`allocation_source` on allocation projections);
- calibration origin (`baseline_calibration_source` on results);
- representation/accounting mode (`AccountingMode`); and
- canonical accounting (`account_absolute()` / `account_normalized()`).

There is terminology ambiguity, but it is not a reason to add a model:

- `allocation_source="estimated"` can coexist with a user-provided absolute W0 because the proportions remain derived from bottom-up estimates while absolute values are materialized from the supplied quantity.
- `baseline_calibration_source` values `"supplied"` and `"baseline_bottom_up"` describe calibration origin, not whether a result is absolute or normalized.
- Normalized mode intentionally does not accept a user-provided absolute W0. It derives dimensionless ratios from the canonical baseline and fixes W0 to 1.0. This is an explicit accounting contract, not an accidental provenance dependency.
- `AbsoluteEffortInput.baseline_human_effort` is unqualified because it is canonical W0. Renaming it to `user_provided_...` would incorrectly imply all accounting callers provide measured observations; the contract allows explicit planning estimates too.

The only recommended terminology change is therefore the recomputation Python keyword. Do not rename serialized fields or enum literals in this phase.

## 6. Existing coverage and missing regression cases

### Existing coverage exercised

The relevant credential-free suite was run:

```text
216 passed, 3 skipped
```

The focused subset covering recomputation, effort estimation, activity effort, mathematical validation, accounting, consistency, agentic synthesis, and the invariant registry also passed:

```text
79 passed
```

The existing suite covers nested baseline edits, stale allocation regeneration, classification edits, activity-effort edits, normalized recomputation, zero bottom-up denominator rejection, provider/provider-free quantitative parity, relative allocation, accounting conservation, support ratio bases, unit mismatch, time-basis constraints, zero W0 accounting, and invariant metadata.

### Missing focused cases

Add tests using the existing fixtures and `recompute_transformation()` only:

1. Run the same absolute recomputation twice and assert identical allocations, classification efforts, support work, W0/W1, ratios, and effect.
2. Feed the first result's derived state back into a second recomputation with the same nested baseline and supplied W0; assert no cumulative scaling.
3. Recalibrate the same baseline from W0=100 to W0=200 and assert allocation ratios and bottom-up estimate operands remain unchanged while absolute calibrated values, support effort, W0, and W1 scale as expected.
4. Use compatible bottom-up and user-provided duration units (for example, hours and minutes) and assert equivalent canonical results; add a distinct time-basis rejection case at the recomputation boundary.
5. Reject zero and negative `user_provided_baseline_effort` in absolute recomputation with the existing errors.
6. Assert normalized recomputation rejects the user-provided absolute keyword and remains independent of absolute calibration quantities.
7. Assert `baseline_calibration_source`, `estimate_source`, and `allocation_source` remain provenance labels and are not changed merely by switching accounting mode.

These are regression additions, not new functionality or abstractions.

## 7. Compatibility and smallest change

### Python parameter

The keyword-only public parameter is now:

```python
recompute_transformation(
    ...,
    accounting_mode=AccountingMode.ABSOLUTE,
    user_provided_baseline_effort=quantity,
)
```

The function docstring, error messages, internal forwarding parameter `_allocate_baseline_from_operational()`, Phase 1D examples, and focused tests now use the new keyword. Existing callers using `baseline_effort=` fail rather than silently continue; no compatibility shim was added.

### Serialized contracts and persisted payloads

Do not rename these in Phase 1E:

- `TaskDecompositionRequest.baseline_effort`;
- `OperationalSubtask.baseline_effort`;
- `BaselineSubtaskEffortEstimate.estimate_source` values;
- `AbsoluteEffortInput.baseline_human_effort`;
- `TaskDecomposition.baseline_effort_allocations`; or
- `ClassifiedSubtask.baseline_effort_ratio`.

The recomputation keyword is not a Pydantic serialized field, so its rename does not alter JSON schema or persisted payloads. The listed fields do. Any future field rename should use an explicit versioned migration/alias decision, not an opportunistic Phase 1E cleanup.

## 8. Final Phase 1E decision

**Phase 1E terminology changes are implemented; regression evidence remains the follow-up.**

- **Terminology changes:** the Python recomputation keyword is now `user_provided_baseline_effort`; `calibrated_` remains only on the actual mathematical scaling helper, while resolved terminology is used for the partition projection.
- **Regression tests:** add repeated-recalibration/idempotency, unit-conversion, zero-user-baseline, provenance/mode-separation, and W0-only support-scaling tests using existing infrastructure.
- **Targeted functional changes:** none required by the review. Existing allocation, calibration, partitioning, support resolution, validation, and accounting paths satisfy the intended semantics; the remaining work is naming and evidence.

Affected invariants are `CMP-001`, `CMP-004`, `CMP-005`, `CMP-009`, `CMP-010`, and `BND-003`. The executed credential-free suite passed without modifying implementation.

## Remaining calibration-identifier review

This follow-up reviews the remaining `calibrat*` identifiers by responsibility. It proposes terminology changes only; no implementation change was made in this review.

| Identifier | Actual responsibility | Assessment | Proposed terminology |
| --- | --- | --- | --- |
| `_allocate_absolute_baseline_efforts()` | Recomputes bottom-up products, derives proportions, and materializes absolute per-subtask effort against authoritative W0. | Proportional allocation/resolution; the function does not need a separate calibration name. | Keep allocation terminology. |
| `baseline_effort` in `resolve_activity_support_work()` | A baseline quantity used as the unit/time anchor for support conversion and as the denominator for normalized support. It may be supplied or bottom-up. | Implemented terminology: the function does not itself calibrate the baseline. | Keep `baseline_effort`. |
| `baseline_effort` local in `resolve_activity_support_work()` | The effective baseline quantity after choosing the explicit accounting baseline or the supplied function argument. | Names the domain value rather than how it was derived. | Keep `baseline_effort`. |
| `_select_baseline_effort()` | Chooses the absolute baseline quantity from explicit accounting input or the bottom-up product total. It does not adjust effort. | Implemented selection terminology. | Keep `_select_baseline_effort()`. |
| Local `baseline_effort` from `_select_baseline_effort()` | The selected baseline quantity passed to support resolution and recorded as the source of absolute accounting adjustment. | The value is resolved baseline effort; its provenance is separately represented by the source. | Keep `baseline_effort`; retain the serialized source field. |
| `baseline_calibration_source` result field | Provenance of the baseline used to establish absolute accounting: supplied versus bottom-up. | Calibration terminology is semantically necessary because this is source metadata for the mathematical adjustment. | Keep the serialized field unchanged. Do not rename it to `baseline_effort_source` without a schema migration. |
| `_apply_resolved_partition()` | Sums resolved classified effort into RETAIN and REMOVE portions of W0. | Correctly uses resolution/partition terminology. It does not calibrate. | Keep unchanged. |
| `resolved_efforts` in `_apply_baseline_allocation()` | Absolute effort values attached to classification rows after allocation or calibration. | Correct domain meaning; provenance is not needed in the value name. | Keep unchanged. |
| `_bottom_up_effort_products(..., target=...)` | Computes canonical products and optionally converts them to a target unit/time basis. | Allocation operand normalization, not calibration. | Keep unchanged; `target` is a unit-conversion target, not a calibration target. |

### Responsibility boundaries

`_select_baseline_effort()` and `_allocate_absolute_baseline_efforts()` are related but not overlapping authorities. The selector chooses one baseline quantity according to precedence. The allocation helper derives products and materializes absolute per-subtask effort from those proportions. Neither function owns W0/W1 formulas.

`resolve_activity_support_work()` also does not calibrate the baseline. It multiplies activity operands, converts compatible units, and—only for normalized support—divides by the resolved baseline effort. Its optional baseline argument should therefore be named for the value's domain meaning, not for the provenance or the downstream use of that value.

`_apply_resolved_partition()` and `_run_staged_pipeline()` have intentionally different responsibilities. The former derives the accounting partition from classified rows; the latter validates the handoff and dispatches to the sole accounting authority. Their repeated partition checks are validation/ownership checks, not competing computational paths.

### Proposed change set for a later implementation turn

1. Keep `resolve_activity_support_work(..., baseline_effort=...)` and its local `baseline_effort` value names.
2. Keep `_select_baseline_effort()` and its selected `baseline_effort` value.
3. Keep `_allocate_absolute_baseline_efforts()` and `baseline_calibration_source`; the former owns proportional absolute allocation, while the latter records the provenance of the baseline used for accounting adjustment.
4. Keep all serialized fields, including `baseline_calibration_source`, `OperationalSubtask.baseline_effort`, and `TaskDecompositionRequest.baseline_effort`, unchanged.
5. Add no new abstraction or compute path; update only internal call sites, docstrings, error text, and focused tests for the renamed internal symbols.

This is a terminology-only follow-up. No formula, invariant, accounting mode, allocation rule, or persisted payload requires modification.
