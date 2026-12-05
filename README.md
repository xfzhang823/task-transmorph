# Task Transmorph

**Human augmentation through selective substitution.**

The debate over AI and the future of work is often framed as automation (our replacement) versus augmentation (our superpower). But are the two really opposing paradigms? In many cases, substitution is precisely how augmentation occurs. AI can augment human productivity by taking over the work that constrains it.

Inspired by MIT Sloan's research on human-machine complementarities ([*The EPOCH of AI*](https://ssrn.com/abstract=5028371)), Task Transmorph "granularized" the idea: Rather than treating a task as an indivisible unit, what if we break it down and examine how AI reshapes the composition of human work?

AI doesn't just eliminate work. It also creates work. Some activities disappear, others remain, and new ones emerge as humans interact with AI and verify its outputs. **Gross automation is not net substitution.**

Consider an invoice review that requires 14 minutes of human effort. AI eliminates 7 minutes of work but introduces 3 minutes of interaction and verification. The net reduction in human effort is 28.6%, not 50% — a theoretical productivity multiplier of 1.40×. Whether this translates into higher throughput depends on where the bottlenecks are.

## What Task Transmorph Does

Task Transmorph is an open-source, host-neutral Python library that models AI-induced changes in human work from the bottom up. It combines LLM-assisted semantic analysis with deterministic computation to:

- Decompose tasks into operational subtasks and allocate baseline human effort.
- Identify retained and removed work, and estimate new AI interaction and verification activities.
- Quantify net substitution and augmentation potential on a consistent basis.

The result is a validated `TransformationDecompositionResult` containing transformation facts, assumptions, provenance, and canonical W0/W1 impact metrics.

**Built-in providers:** OpenAI, Google Gemini, and DeepSeek. Custom providers can implement the public interfaces. Deterministic accounting requires no LLM.

## Contents

- [How It Works](#how-it-works)
- [Installation](#installation)
- [Quick Start](#quick-start)
- [Accounting Model](#accounting-model)
- [Two Usage Modes](#two-usage-modes)
- [API Overview](#api-overview)
- [API Data Structures](#api-data-structures)
- [Providers and Configuration](#providers-and-configuration)
- [Architecture and Ownership Boundaries](#architecture-and-ownership-boundaries)
- [Validation, Tracing, and Development](#validation-tracing-and-development)

## How It Works

### Estimation workflow

```mermaid
flowchart TD
    A["Original Task + Context"] --> B["1. Task Decomposition<br/>provider-assisted semantic proposals"]
    B --> C["Validated Baseline Subtasks<br/>deterministic normalized allocation"]

    C --> D["2. AI Transformation Analysis<br/>provider-assisted semantic proposals"]

    D --> E["Retained · Removed · Added Human Work"]
    E --> F["3. Deterministic Impact Accounting"]
    F --> G["Post-AI Effort (W1) · Substitution · Augmentation"]

    classDef input fill:#f5f5f5,stroke:#999,color:#222
    classDef assisted fill:#e8f1ff,stroke:#6088d8,color:#183153
    classDef computed fill:#e9f7ee,stroke:#66a37a,color:#183c28

    class A input
    class B,D assisted
    class C,E,F,G computed
```

Blue stages use an LLM provider to propose semantic facts and effort estimates. Green stages represent Python validation, allocation, or accounting. Provider estimates are not deterministic; the calculations performed on validated inputs are. The transformation consumes the frozen baseline without regenerating it.

### Unit of analysis

The model is anchored to expected active human effort per completed parent output (one invoice, claim, ticket, or schedule). For each subtask:

```text
expected_effort = expected_occurrences_per_parent_output × active_effort_per_occurrence
```

Baseline effort (W0) and post-AI effort (W1) use the same output basis. Normalized estimates are comparative planning signals, not measured hours, capacity, or validated productivity improvements.

### Worked example: supplier invoice

| Human effort per invoice | Before AI | After AI |
| --- | ---: | ---: |
| Retained work | 7 min | 7 min |
| Removed work | 7 min | — |
| Added interaction and verification | — | 3 min |
| **Total human effort** | **14 min** | **10 min** |

| Impact metric | Value |
| --- | ---: |
| Gross removed work ratio | 50% |
| Added human work (relative to baseline) | 21.4% |
| Net substitution ratio | **28.6%** |
| Net augmentation multiplier | **1.40×** |

These are illustrative values, not actual API results. See the [supplier invoice transformation example](examples/supplier_invoice_transformation.md) for detailed allocations, classifications, and calculations.

## Installation

Task Transmorph supports Python 3.10 and newer.

```bash
python -m pip install task-transmorph
# or in a uv project:
uv add task-transmorph
```

Provider SDKs are optional. Install the extra for the provider you intend to use (or `providers` for all three):

```bash
python -m pip install 'task-transmorph[openai]'
python -m pip install 'task-transmorph[gemini]'
python -m pip install 'task-transmorph[deepseek]'
python -m pip install 'task-transmorph[providers]'
python -m pip install 'task-transmorph[notebooks]'
```

For development from a checkout:

```bash
python -m pip install -e .
uv build
# or:
python -m build
```

The deterministic contracts, allocation utility, and accounting functions do not require a provider SDK or an LLM call.

The `notebooks` extra is optional and restores the Jupyter, widget, and pandas dependencies used by the two checked-in notebooks. Notebook outputs and checkpoints are intentionally not part of the repository.

Ruff is the sole repository formatter and linter. Use `ruff format` for formatting and `ruff check` for linting; Black is not required.

## Quick Start

The primary workflow is `decompose_task()` → `TaskDecomposition` → `estimate_transformation()` → `TransformationDecompositionResult`. Install the OpenAI integration and set `OPENAI_API_KEY` before running it. It makes live LLM calls. Replace `"openai"` with `"deepseek"` or `"gemini"` after installing the corresponding extra and configuring its API key.

```python
from task_transmorph import (
    TaskDecompositionRequest,
    TaskReference,
    decompose_task,
    estimate_transformation,
)

request = TaskDecompositionRequest(
    task=TaskReference(
        task_name="Review a supplier invoice",
        task_description="Validate invoice details, resolve exceptions, and approve or reject the invoice.",
    ),
    task_context={"domain": "accounts_payable"},
)

# Provider-assisted baseline: operational subtasks and normalized weights.
baseline = decompose_task(request, provider="openai")

# Provider-assisted transformation: no host-supplied ratios are required.
result = estimate_transformation(
    baseline,
    provider="openai",
    transformation_context={
        "goal": "Use AI to draft invoice checks while retaining human approval",
    },
)

accounting = result.accounting
print("normalized baseline W0:", accounting.w0)
print("post-transformation human effort W1:", accounting.w1)
print("gross removed work ratio:", accounting.gross_removed_work_ratio)
print("added human work ratio:", accounting.added_human_work_ratio)
print("net substitution ratio:", accounting.net_substitution_ratio)
print("augmentation multiplier:", accounting.net_augmentation_multiplier)

for item in result.retain_remove_classification.classified_subtasks:
    print(item.subtask_id, item.classification, item.rationale)

print("assumptions:", result.estimation_assumptions)
for estimate in result.normalized_work_estimates:
    print(estimate.subtask_name, estimate.assumption, estimate.rationale)

if result.human_agent_activity_modeling:
    for activity in result.human_agent_activity_modeling.activities:
        print(activity.category, activity.activity_name)

if result.activity_effort_estimation:
    for estimate in result.activity_effort_estimation.activity_effort_estimates:
        print(estimate.activity_id, estimate.rationale, estimate.assumptions)
```

In normalized mode, `accounting.w0` is exactly `1` and `accounting.w1` is the comparable post-transformation effort. Use the normalized ratio fields rather than interpreting W0/W1 as hours or capacity. Absolute quantity fields such as `accounting.baseline_human_effort`, `accounting.net_human_effort`, and `accounting.added_human_work` are `None` in this mode. Automatic provider-assisted estimation of missing absolute effort quantities is a future enhancement, not current behavior.

## Accounting Model

The accounting domain in `src/task_transmorph/domain/effort_accounting.py` is the sole mathematical authority. W0 is baseline human effort per completed parent output; W1 is post-AI human effort per completed parent output:

```text
W0 = retained_human_work + gross_removed_work
added_human_work = ai_interaction_work + ai_verification_work
W1 = retained_human_work + added_human_work
net_substitution_ratio = 1 - (W1 / W0)
net_augmentation_multiplier = W0 / W1
```

`baseline_human_effort` is W0, not another component to add. Retained work is baseline human work remaining after the transformation. Gross removed work is baseline human work eliminated by the transformation, before support work. Added work is new AI interaction and verification effort. Therefore gross removal is not net substitution: added work can reduce, erase, or exceed the gross reduction. Negative net substitution represents degradation; derived values are not clamped. The augmentation multiplier is a theoretical effort-productivity multiplier for comparable parent outputs—not measured workflow throughput—and is undefined when W1 is zero, represented as `None`.

Absolute accounting preserves explicit effort units and time bases. Normalized accounting fixes `W0 = 1.0` and exposes ratios for comparative estimation. Do not mix units, time bases, ratio denominators, or normalization bases. See the [accounting model reference](docs/reference/ACCOUNTING_MODEL.md) for support ratio bases, conversions, tolerances, and zero-denominator behavior.

## Two Usage Modes

### Current provider-assisted estimation

Use `decompose_task()` followed by `estimate_transformation()` when the host has a reusable task baseline but does not have host-supplied accounting inputs. The provider proposes semantic classifications and support-work estimates. The application maps the completed baseline's canonical relative weights onto a 100-unit comparison baseline, normalizes accounting to `W0 = 1.0`, and computes W1 and all ratios deterministically.

This mode is intentionally comparative. A 100-unit baseline is not hours, throughput, staffing demand, or proof of an improvement. Bottom-up expected effort is the allocation source; provider-supplied `relative_effort_weight` values are non-authoritative and do not override the deterministic allocation derived from those products.

### Host-supplied accounting

Use `decompose_transformation()` when the host supplies the accounting basis. The quantities need not be measured observations; they may be planning estimates, provided they are explicit, compatible, and internally reconciled. The request can carry `AbsoluteEffortInput` with explicit units and time basis:

```python
from task_transmorph import (
    AbsoluteEffortInput,
    EffortQuantity,
    EffortUnit,
    TimeBasis,
    TransformationDecompositionRequest,
    decompose_transformation,
)

accounting_input = AbsoluteEffortInput(
    baseline_human_effort=EffortQuantity(
        value=14, unit=EffortUnit.MINUTES, time_basis=TimeBasis.PER_OPERATION
    ),
    retained_human_work=EffortQuantity(
        value=7, unit=EffortUnit.MINUTES, time_basis=TimeBasis.PER_OPERATION
    ),
    gross_removed_work=EffortQuantity(
        value=7, unit=EffortUnit.MINUTES, time_basis=TimeBasis.PER_OPERATION
    ),
)

request = TransformationDecompositionRequest(
    task_decomposition=baseline,
    transformation_context={"goal": "Draft invoice checks while retaining approval"},
    accounting_input=accounting_input,
)
absolute_result = decompose_transformation(request, provider="openai")
print(absolute_result.accounting.baseline_human_effort)
print(absolute_result.accounting.net_human_effort)
print(absolute_result.accounting.added_human_work)
```

`NormalizedAccountingInput` is the strict alternative when the host supplies baseline-relative retained and gross-removed ratios. In the absolute example above, the accounting basis is `14 min/invoice` baseline effort, `7 min/invoice` retained work, and `7 min/invoice` gross removed work. When `support_work` is omitted, the application resolves added support work from validated activity estimates; supplying `support_work` makes the host's values authoritative. This does not estimate missing baseline effort. Providers do not supply canonical W0, W1, substitution, augmentation, or effect values.

Added-work estimates use the `AI_INTERACTION` and `AI_VERIFICATION` categories. Each modeled added-work row is causally linked to one or more original `REMOVE` subtasks, while its effort reference may be a retained or removed baseline subtask or a compatible external reference. A valid transformation may have no added-work rows.

## API Overview

The four public application entry points map to the canonical flow:

### `decompose_task()`

```python
decompose_task(request, provider, *, evaluator=None, model=None, max_output_tokens=None)
```

Creates a reusable `TaskDecomposition`. It validates provider-generated operational subtasks and complete bottom-up effort estimates, derives relative allocation weights from expected effort per parent output, and normalizes those weights to `W0 = 1.0` (or materializes compatible absolute allocations when a baseline effort is supplied).
### `estimate_transformation()`

```python
estimate_transformation(task_decomposition, provider, *, evaluator=None, task_context=None, transformation_context=None, model=None, max_output_tokens=None, request_id=None)
```

The provider-assisted estimation workflow. It consumes the existing baseline, preserves host-supplied baseline context separately from transformation context, derives normalized RETAIN/REMOVE work from provider classifications, estimates added human support work, and returns deterministic comparative accounting with `W0 = 1.0`; it does not produce host-calibrated absolute effort quantities.
### `decompose_transformation()`

```python
decompose_transformation(request, provider, *, evaluator=None, model=None, max_output_tokens=None)
```

The strict transformation operation. Its `TransformationDecompositionRequest` must contain an existing baseline and explicit `AbsoluteEffortInput` or `NormalizedAccountingInput`; it never regenerates the baseline.
### `decompose()`

```python
decompose(request, provider, *, transformation_context, accounting_input, model=None, max_output_tokens=None)
```

Convenience composition: it runs `decompose_task()` and then `decompose_transformation()` in one call. It is useful when the host already owns accounting inputs, but it is not the default estimation workflow.

`provider` can be a constructed provider object or the built-in name `"openai"`, `"gemini"`, or `"deepseek"`. A named provider can receive a per-call `model` and `max_output_tokens` override. Import protocols from `task_transmorph.interfaces` when implementing a custom provider.

## API Data Structures

The public contracts are Pydantic models. The following shapes show the fields most applications use; they are abbreviated views, not complete schemas.

### Provider-assisted estimation

```text
TaskDecompositionRequest
├── task: TaskReference
│   ├── task_name: str
│   └── task_description: str | None
├── task_context: dict[str, str]
└── baseline_effort: EffortQuantity | None

decompose_task(...)
└── TaskDecomposition
    ├── operational_decomposition
    │   ├── parent_output_contract: ParentOutputContract | None
    │   └── operational_subtasks[]
    │       ├── subtask_id
    │       ├── subtask_name
    │       ├── relative_effort_weight
    │       └── effort_rationale
    └── baseline_effort_allocations[]

estimate_transformation(...)
├── task_decomposition: TaskDecomposition
├── task_context: dict[str, str]
└── transformation_context: dict[str, str]

TransformationDecompositionResult
├── retain_remove_classification
│   └── classified_subtasks[]
├── agentic_task_synthesis: AgenticTaskSynthesis | None
├── human_agent_activity_modeling: HumanAgentActivityModel | None
├── activity_effort_estimation: ActivityEffortEstimation | None
├── normalized_work_estimates[]
├── estimation_assumptions[]
└── accounting: CanonicalTransformationImpact
```

The baseline is reusable: transformation estimation consumes the existing `TaskDecomposition` and does not regenerate its subtasks or effort allocation.

### Host-supplied accounting

`decompose_transformation()` receives a `TransformationDecompositionRequest` with an existing baseline, transformation context, and one explicit accounting input:

```text
TransformationDecompositionRequest
├── task_decomposition: TaskDecomposition
├── task_context: dict[str, str]
├── transformation_context: dict[str, str]
└── accounting_input
    ├── AbsoluteEffortInput
    │   ├── baseline_human_effort: EffortQuantity
    │   ├── retained_human_work: EffortQuantity
    │   ├── gross_removed_work: EffortQuantity
    │   └── support_work: SupportWorkInputs | None
    └── NormalizedAccountingInput
        ├── retained_work_ratio: Decimal
        ├── gross_removed_work_ratio: Decimal
        └── support_work: SupportWorkInputs | None
```

Common result access looks like this:

```python
result.accounting.w0
result.accounting.w1
result.accounting.net_substitution_ratio
result.accounting.net_augmentation_multiplier

result.retain_remove_classification.classified_subtasks
result.human_agent_activity_modeling.activities
result.estimation_assumptions
```

In normalized estimation, `w0` is `1.0` and the accounting ratio fields are the meaningful comparative outputs. In absolute accounting, the corresponding `EffortQuantity` fields—such as `baseline_human_effort`, `net_human_effort`, and `added_human_work`—are populated when the accounting input and resolved support work use compatible units and time bases.

## Providers and Configuration

Provider protocols live under `task_transmorph.interfaces`; public contracts live under `task_transmorph.contracts`. The capability boundary is:

```text
TaskDecompositionProvider
  → operational subtasks and baseline effort facts

TransformationDecompositionProvider
  → RETAIN / REMOVE classifications
  → AI interaction and verification activities and estimates

DecompositionProvider
  → both capabilities for decompose()
```

OpenAI, Gemini, and DeepSeek adapters can implement both capabilities. Provider output is untrusted and is validated at each stage before the next stage runs. Core imports do not eagerly require optional provider SDKs.

The bundled integrations are OpenAI, Google Gemini, and DeepSeek. Other providers can be wired in after cloning through the public provider interfaces without changing the domain or accounting layers.

In this architecture, a provider is the lower-level vendor/model adapter: it constructs requests, calls the SDK, and parses provider responses. An evaluator is a semantic review capability used by the application after proposal output is validated. The selected provider may supply that capability through `evaluate()`, or callers may inject a separate evaluator. The application coordinates both; neither provider nor evaluator owns deterministic accounting.

Configure the relevant credential in the environment (`OPENAI_API_KEY`, `GEMINI_API_KEY`, or `DEEPSEEK_API_KEY`) or inject credentials through the provider-specific configuration object. The [supplier invoice example](examples/supplier_invoice_transformation.py) shows the end-to-end provider-assisted path and requires credentials when executed. No live or paid provider call is needed for ordinary tests.

## Architecture and Ownership Boundaries

Task decomposition owns operational subtasks and baseline effort allocation. Transformation decomposition owns RETAIN/REMOVE classification and added/support human work. The accounting domain owns deterministic W0/W1 mathematics. `decompose()` only composes the two application operations.

The library does not own workflow execution, throughput or capacity computation, scenarios, simulation, Monte Carlo, grid search, workforce planning, or alternative-scenario management. Hosts and downstream systems own those concerns.

### Source package structure

The installable package lives under `src/task_transmorph/`. The source tree is split by responsibility: application code coordinates the workflow, contracts define the provider-neutral data model, providers propose semantic facts, validation checks those proposals, and the domain package computes the deterministic accounting results.

| Directory | Responsibility |
| --- | --- |
| `application/` | Public entry points and stage orchestration |
| `contracts/` | Provider-neutral Pydantic models for decomposition, effort, accounting, and provenance |
| `domain/` | Deterministic allocation (`allocation.py`) and impact accounting (`effort_accounting.py`) |
| `providers/` | Bundled LLM adapters and prompts |
| `validation/` | Identity, coverage, dependencies, units, and stage relationships |
| `evaluation/` | Semantic evaluation contracts and rubrics |
| `interfaces/` | Custom provider and evaluator protocols |

Start in `application/` to follow an end-to-end request, `contracts/` to
understand inputs and results, `providers/` to change an integration, or
`domain/` to verify a number. `evaluation/` contains semantic-review
contracts and rubrics; `interfaces/` contains the protocols implemented by
custom providers and evaluators.

The root modules provide shared exceptions (`errors.py`), model catalog information (`catalog.py`), and opt-in tracing (`tracing.py`). Outside the package, `examples/` contains runnable workflows, `tests/` contains credential-free regression coverage, `docs/` contains reference material and invariant audits, and `benchmarks/` is reserved for benchmark and replay work.

<details>
<summary>Full package structure</summary>

```text
src/task_transmorph/
├── application
│   ├── __init__.py
│   ├── _provider_stage.py
│   ├── _semantic_evaluation.py
│   ├── activity_effort_estimation.py
│   ├── normalized_estimation.py
│   ├── provider_factory.py
│   ├── provider_service.py
│   ├── README.md
│   ├── staged_pipeline.py
│   ├── task_decomposition.py
│   └── transformation_decomposition.py
├── contracts
│   ├── __init__.py
│   ├── accounting.py
│   ├── decomposition.py
│   ├── effort.py
│   ├── provenance.py
│   ├── provider.py
│   ├── README.md
│   └── stages.py
├── domain
│   ├── __init__.py
│   ├── allocation.py
│   ├── effort_accounting.py
│   └── README.md
├── evaluation
│   ├── __init__.py
│   ├── contracts.py
│   ├── README.md
│   └── rubric.py
├── interfaces
│   ├── __init__.py
│   ├── provider.py
│   ├── README.md
│   └── semantic_evaluator.py
├── providers
│   ├── __init__.py
│   ├── _semantic.py
│   ├── _shared.py
│   ├── deepseek.py
│   ├── gemini.py
│   ├── openai.py
│   ├── prompts.py
│   └── README.md
├── validation
│   ├── __init__.py
│   ├── README.md
│   └── stages.py
├── __init__.py
├── catalog.py
├── errors.py
└── tracing.py
```

</details>

### Further reading

For the detailed contracts and weighting semantics, see the [decomposition model reference](docs/reference/DECOMPOSITION_MODEL.md), the [accounting model reference](docs/reference/ACCOUNTING_MODEL.md), the [semantic evaluation reference](docs/reference/SEMANTIC_EVALUATION.md), and the [documentation index](docs/README.md). The repository's [AGENTS.md](AGENTS.md) records maintainer constraints.

## Validation, Tracing, and Development

Pydantic contracts enforce field and value constraints. Stage validation checks identity, cardinality, dependencies, allocations, and accounting reconciliation. Semantic validation separately checks whether provider output is operational, complete, and plausible. Deterministic accounting then computes the canonical impact.

Provider tracing is disabled by default. To capture a redacted JSONL lifecycle trace for the OpenAI example:

```bash
TASK_TRANSMORPH_TRACE_ENABLED=true \
TASK_TRANSMORPH_TRACE_CONSOLE=true \
python examples/openai_decompose.py \
  --task-name "Review an invoice" \
  --task-description "Validate the invoice and approve or reject it."
```

Traces are written under `logs/llm/` by default; set `TASK_TRANSMORPH_TRACE_DIR` to change the directory. Traces include prompts and structured responses that may contain sensitive business data. Keys and common authorization values are redacted, but the directory must still be protected.

Useful filters for a captured trace are:

```bash
TRACE_FILE=$(ls -t logs/llm/task_transmorph_*.jsonl | head -1)
jq -c 'select(.correlation_id == "REQUEST_ID")' "$TRACE_FILE"
jq -c 'select(.stage == "retain_remove_classification" or .event == "llm.exception")' "$TRACE_FILE"
```

Run the credential-free checks from the repository root:

```bash
pytest
ruff check src tests
ruff format --check src tests
python -m compileall -q src
git diff --check
```

## License

Task Transmorph is distributed under the [MIT License](LICENSE).
