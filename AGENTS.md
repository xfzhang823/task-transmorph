# AGENTS.md — Architectural Constitution

These rules apply repository-wide. Nested `AGENTS.md` files refine them without weakening them. Read applicable contracts, invariants, READMEs, and tests before changing a subsystem.

## Scope

Task Transmorph owns task and transformation decomposition, semantic estimation, validation, and deterministic human-effort accounting.

Workflow execution, capacity computation, period-volume scaling, scenarios, simulation, Monte Carlo, grid search, workforce planning, and alternative management belong downstream.

## Core Principles

- Every domain concept has one canonical meaning and authoritative owner.
- Establish or verify contracts before changing implementations.
- Separate semantic inference, validation, deterministic accounting, and orchestration.
- Deterministic computation uses explicit inputs without persistence, network, hidden configuration, or side effects.
- Preserve explicit units, time bases, denominators, and normalization bases.
- Prefer existing canonical capabilities over duplicate implementations, speculative abstractions, and premature generalization.
- Never invent missing information or introduce undocumented fallbacks.

## Canonical Flow

```text
decompose_task()
    → TaskDecomposition
    → decompose_transformation()
    → TransformationDecompositionResult
```

- `decompose()` is convenience composition only.
- `estimate_transformation()` is the opt-in normalized bridge. It constructs `W0 = 1.0` accounting without weakening the explicit accounting-input contract of `decompose_transformation()`.
- Transformation decomposition consumes an existing `TaskDecomposition`; it must not regenerate it.

## Ownership Boundaries

- **Contracts:** Canonical schemas, identities, units, public interfaces, and semantic definitions.
- **Task decomposition:** Operational subtasks and baseline effort allocation.
- **Transformation decomposition:** RETAIN/REMOVE classification and added/support human work.
- **Domain accounting:** Deterministic accounting mathematics. `src/task_transmorph/domain/accounting.py` is the sole accounting authority.
- **Providers:** Semantic inference and estimation proposals, not authoritative accounting metrics.
- **Validation:** Contract enforcement and untrusted-output validation.
- **Application:** Stage orchestration and coordination without duplicating domain logic.

Dependencies point toward stable contracts and domain capabilities. Pure domain computation must not depend on provider SDKs, application orchestration, or external infrastructure.

Core imports must not eagerly require optional provider SDKs.

## Decomposition Invariants

### Baseline

- Canonical baseline decomposition requires complete bottom-up effort estimates and a resolved task-output contract (`output_unit`, `completion_boundary`).
- `validate_baseline_effort_estimates()` preserves an empty collection only when called directly.
- Expected subtask effort per task output equals `expected_occurrences_per_task_output × active_effort_per_occurrence`. These products are the canonical allocation source.
- Normalize derived weights to `W0 = 1.0` using the deterministic allocation utility.
- Measured `baseline_effort` is optional and materializes absolute values only.
- No host-weight alternatives, alternate allocators, equal-effort fallbacks, or separate public allocation stage.

### Transformation

Execute stages in fixed order:

1. RETAIN/REMOVE classification.
2. Agentic task synthesis.
3. Human-agent activity modeling.
4. Activity-effort estimation.

Semantic evaluation is advisory. Baseline evaluation may trigger at most two bounded repairs. Transformation evaluation is diagnostic-only and never mutates accounting.

## Accounting Invariants

- `baseline_human_effort` represents total original human effort (`W0`), not an additional component.
- Baseline partition: `W0 = retained_human_work + gross_removed_work`.
- Post-transformation effort: `W1 = retained_human_work + resolved_support_work`.
- Gross removal contains only baseline work classified REMOVE, excluding introduced support work.
- Gross removal is not net reduction. Support work may reduce, eliminate, or exceed gross reduction.
- Normalized ratios are comparison units, never hours or capacity. Absolute accounting requires compatible `EffortQuantity` inputs.
- Per-task-output effort must not be multiplied by external period volume.
- Do not duplicate accounting formulas outside `domain/accounting.py` or silently change accounting semantics, support-ratio bases, units, tolerances, or zero-denominator behavior.

## Compatibility and Security

- Do not reintroduce `transformation_intent` or legacy `DecompositionRequest`.
- Compatibility shims require concrete caller evidence and must remain isolated from canonical producers.
- Preserve provider parity, untrusted-output validation, and optional SDK isolation.
- Keep tests credential-free. Live semantic benchmarks are opt-in.
- Never read, stage, or commit `.env`.

## Change Protocol

Identify the affected contract, invariant, authoritative owner, and external consumers before editing. Change the authoritative owner first, then affected validation, orchestration, projections, and tests.

Verification requirements by change type:

- Contracts: public exports and validation.
- Providers: parity, untrusted-output validation, SDK isolation.
- Accounting: independent known-answer regression tests.
- Effort estimation: allocation-to-accounting handoff tests.
- Public interfaces: external consumers, especially AgenticAICompass.

Preserve established contracts unless an intentional change is explicitly authorized.

## Invariant-Driven Development

`docs/invariants/registry.yaml` is the canonical machine-readable invariant index. It is descriptive, not loaded at runtime.

Before changing decomposition, estimation, validation, or accounting:

1. Identify affected invariant IDs.
2. Review definitions, ownership, enforcement, and referenced tests.
3. Review relevant evidence in the invariant audits.

After implementation:

1. Run focused invariant regression tests, then broader tests as appropriate.
2. Keep implementation, tests, registry metadata, and audit evidence consistent.
3. Update registry metadata when definitions, ownership, or enforcement change; update audits when behavioral coverage changes.
4. Report affected invariant IDs and verification results.

Invariant status:

- `verified`: established by implementation and focused evidence.
- `partial`: not fully machine-enforced.
- `proposed`: non-authoritative.

Do not silently weaken invariants, promote proposed invariants into mandatory behavior, or change production formulas merely to satisfy failing tests.

The registry and audits govern current invariant status; do not duplicate their evolving coverage inventory here.

## Engineering Tools

Prefer deterministic tools and existing repository commands over manual inspection or generated scripts.

| Purpose | Tool |
|---|---|
| Code and reference search | `rg`, `rg --files` |
| Structural search | `ast-grep`, `ctags` |
| Code size and complexity | `cloc`, `radon` |
| Dependency discovery | `pydeps` |
| Architectural enforcement | `import-linter`, configured import guardrails |
| Static analysis | `ruff`, configured type checker |
| Dead code discovery | `vulture` |
| Dependency hygiene | `deptry` |
| Behavioral verification | `pytest`, `hypothesis`, `pytest-cov` |
| Output filtering | `jq`, `git diff` |

Reuse configured tools and the project environment. Scope commands to affected modules. Prefer concise findings, violations, and changed symbols over full source or raw output.

Treat heuristic findings as candidates requiring verification. Report unavailable tools and skipped checks; do not install dependencies without authorization.

## Structural Refactoring

Applies to module splitting, merging, relocation, and substantial restructuring.

### 1. Baseline

- Run `cloc --by-file <target_dir>`. Review modules exceeding 350 LOC; size alone does not justify splitting.
- Run `radon cc <target_dir> -s -n C` to identify elevated complexity.
- Run `pydeps <package_path> --show-deps --no-output` to capture static dependencies.
- Run `pydeps <package_path> --show-cycles --no-output` to inspect cycles.
- Identify incoming/outgoing dependencies, external consumers, public contracts, invariant IDs, and compatibility debt.
- Establish a relevant test baseline.

### 2. Target Architecture Blueprint

Specify:

- Module filenames, responsibilities, and ownership.
- Allowed directed imports forming a strict DAG.
- Public signatures and contract changes, if any.
- Preserved formulas, schemas, stage ordering, and invariants.
- Migration sequence and estimated LOC distribution.

Document existing cycles outside the approved scope. Do not expand them or use them to justify new dependencies.

### 3. Approval Gate

Stop after presenting the blueprint. Obtain explicit user approval before modifying repository files. Material deviations require renewed approval.

### 4. Implementation and Verification

- Execute the approved blueprint in incremental, testable phases.
- Repeat baseline LOC, complexity, dependency, and cycle checks using identical scope and settings.
- Verify actual imports against the blueprint and run configured import guardrails.
- Verify public contracts, invariant tests, and regression tests.
- Report before/after LOC, dependency changes, affected invariant IDs, test results, deviations, and unresolved issues.

Prioritize cohesion, separation of concerns, and minimal coupling over arbitrary LOC reduction.

## Verification

Use the project environment explicitly:

```bash
.venv/bin/python -m pytest
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
.venv/bin/python -m compileall -q src
git diff --check
```

When registry files change:

```bash
.venv/bin/python -m pytest tests/test_invariant_registry.py
```

Run configured type checks and import guardrails where applicable. Report unavailable tools, skipped checks, and pre-existing failures. Do not modify unrelated files or dependencies to make checks pass.

## Authoritative References

Read only references relevant to the affected subsystem.

| Subsystem | Reference |
|---|---|
| Contracts | `src/task_transmorph/contracts/README.md` |
| Domain | `src/task_transmorph/domain/README.md` |
| Application | `src/task_transmorph/application/README.md` |
| Validation | `src/task_transmorph/validation/README.md` |
| Providers | `src/task_transmorph/providers/README.md` |
| Decomposition | `docs/reference/DECOMPOSITION_MODEL.md` |
| Accounting | `docs/reference/ACCOUNTING_MODEL.md` |
| Invariant registry | `docs/invariants/registry.yaml` |
| Invariant audit | `docs/invariants/AUDIT.md` |
| Behavioral coverage | `docs/invariants/BEHAVIORAL_COVERAGE_AUDIT.md` |
| Documentation index | `docs/README.md` |

## Local Development Environment

- Preserve `.env`, `.env.*`, `.venv/`, local credentials, IDE settings, and machine-specific development configurations.
- Preserve ignored and untracked local resources unless the user explicitly authorizes their removal. Publication cleanup targets tracked repository content; local workspace cleanup is a separate operation.
- Never delete, overwrite, reset, relocate, or recreate protected local resources without explicit user approval. General cleanup or refactoring approval does not authorize these actions.
- Never execute `git clean -fdx`, `git clean -fdX`, or equivalent destructive cleanup commands. Check deletion targets before running any recursive removal or cleanup command.
- Use `uv` for dependency and virtual environment management. Reuse the existing `.venv/`; obtain explicit approval before any operation that would replace it.
- Before and after cleanup, verify that `.env` and `.venv/` remain present, Git-ignored, and untracked. Check metadata only; report missing resources or protection failures without modifying them.
- Never read, expose, stage, or commit local credentials. Preserve tracked configuration templates such as `.env.example`.
