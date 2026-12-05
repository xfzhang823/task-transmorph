# Focused Architectural Simplification Audit

Read-only audit of computational ownership, tracing, and provider adapters. No
source or configuration files were modified during the audit.

## 1. Computational ownership

### Current ownership

`domain/effort_accounting.py` correctly owns final W0/W1 accounting:

- absolute and normalized accounting;
- support-work basis conversion;
- unit and time-basis compatibility;
- effect classification; and
- accounting invariants.

`domain/allocation.py` owns generic normalized effort allocation.

Several deterministic calculations still live in application modules:

| Location | Responsibility | Assessment |
| --- | --- | --- |
| `application/task_decomposition.py` | Converts baseline effort operands into normalized and absolute allocations | Domain-like allocation |
| `application/transformation_decomposition.py` | Recomputes bottom-up effort products | Domain-like calculation |
| `application/transformation_decomposition.py` | Applies absolute allocations to classified subtasks | Domain-like allocation |
| `application/transformation_decomposition.py` | Builds retained/removed absolute partitions | Domain-like partitioning |
| `application/normalized_estimation.py` | Builds normalized retained/removed inputs | Estimation orchestration mixed with arithmetic |
| `application/staged_pipeline.py` | Recomputes retained/removed totals for handoff validation | Validation duplicating identities |
| `examples/openai_decompose.py` | Independently checks retained + removed = baseline | Demonstration-level duplication |

### Competing sources of truth

The retained/removed partition is independently calculated by:

- `_apply_resolved_partition`;
- `recompute_transformation`;
- `_validate_effort_handoff`;
- `normalized_accounting_from_classification`;
- `domain.aggregate_baseline_rows`; and
- the OpenAI example.

`domain.aggregate_baseline_rows()` is tested and publicly exported, but the
production orchestration does not use it. This is the clearest competing
source of truth.

### Recommended correction

Move or consolidate only pure calculations:

1. Make effort-product calculation domain-owned. The implementation currently
   sits in `validation.stages` even though both validation and application
   allocation consume it.
2. Reuse `domain.allocate_effort()` wherever absolute effort is allocated.
   `_allocate_absolute_baseline_efforts()` currently performs manual ratio
   multiplication.
3. Consolidate retained/removed partition calculation into one canonical
   operation. Application code should decide when the partition is needed;
   domain code should own the identity.
4. Keep `recompute_transformation()` in the application layer. It coordinates
   validation, edited stage state, provenance, and accounting-input assembly;
   moving it into the domain would couple the domain to provider-stage
   contracts.

Expected safe reduction: approximately 35–80 production LOC.

The desired dependency direction is:

```text
application orchestration
    -> domain allocation/partition primitives
    -> domain accounting
```

## 2. Tracing

### Actual consumers

Tracing is used by the OpenAI, Gemini, and DeepSeek adapters; application
orchestration and validation; the README; `examples/openai_decompose.py`;
`notebooks/jsonl_trace_explorer.ipynb`; and three provider tracing tests.

There are no production consumers that require the full current event schema
beyond the library itself.

| Event | Actual use | Assessment |
| --- | --- | --- |
| `trace.session` | Written by `TraceLogger`; no meaningful consumer | Remove |
| `llm.request` | Notebook, tests, diagnostics | Keep |
| `llm.response` | Notebook, tests, latency and usage inspection | Keep |
| `llm.parsed` | Notebook ordering and tests | Redundant with successful response |
| `llm.exception` | Diagnostics and log inspection | Keep |
| `provider.exception` | Application error diagnostics | Merge into `llm.exception` |
| `evaluator.exception` | Application error diagnostics | Merge into `llm.exception` |
| `validation.*` | Notebook filtering and diagnostics | Keep, but simplify |
| `repair.*` | No dedicated consumer | Represent with request/validation metadata |
| `execution.summary` | Notebook summary display | Derivable; optional |

`tracing.py` currently provides JSONL file management, repository-root
discovery, environment configuration, context-local sessions, redaction,
recursive serialization, SDK response extraction, exception introspection,
and event-specific console formatting. It is 497 code LOC and has the highest
production complexity.

The least necessary public-release features are `include_content`, arbitrary
recursive serialization, raw exception-attribute capture, custom file
reservation, event-specific console formatting, and separate parsed/repair/
summary event types. Prompt and response capture is also a sensitive-data
risk.

### Preferred simplification

Use standard Python logging with a minimal structured event contract:

```text
event, stage, provider, correlation_id, result,
model, latency_ms, usage, error
```

Retain only `llm.request`, `llm.response`, `llm.exception`, and `validation`.
Remove the custom JSONL file owner, `TraceInvocation`, content capture,
`trace.session`, `llm.parsed`, `repair.*`, provider/evaluator-specific
exception events, and `execution.summary`.

Estimated impact:

- `tracing.py`: −300 to −400 LOC;
- provider/application call-site cleanup: −40 to −80 LOC;
- trace-specific tests and notebook updates: −50 to −120 LOC if the JSONL
  explorer moves to separate research tooling;
- total estimated repository reduction: approximately 390–600 LOC.

The trace explorer is a legitimate research/demo consumer. If it remains in
the public repository, a small JSONL handler must remain an intentional public
contract. For a lean public library, standard logging plus separate research
tooling is preferable.

## 3. Provider adapters

`providers/_shared.py` already centralizes the genuinely common mechanics:

- stage payload construction;
- request metadata;
- output-token validation and lookup;
- structured response mapping; and
- provider-stage response construction.

The adapters should not be merged behind a provider base class. Their apparent
similarity hides real semantics:

- OpenAI uses the Responses API, refusal/status handling, incomplete-output
  handling, schema-format conversion, and Decimal canonicalization.
- Gemini has parsed-versus-text fallback and Gemini-specific response
  configuration.
- DeepSeek uses a chat-completion response shape, truncation handling, and
  provider-specific authentication/error behavior despite its compatible
  transport.

Safe consolidation is limited to using the existing shared payload,
provenance, parser, token, and error helpers. After tracing simplification,
the adapters can also use the same standard logging call pattern.

Estimated provider-specific reduction: 20–60 LOC, mostly from removing
tracing-related duplication. A generic provider lifecycle abstraction is not
recommended.

## Recommended change set

| Area | Proposed action | Estimated net LOC |
| --- | --- | ---: |
| Effort products | Relocate/consolidate deterministic effort-product logic | −5 to −15 |
| Allocation | Reuse the domain allocator in transformation paths | −10 to −25 |
| RETAIN/REMOVE partition | Consolidate duplicate summations | −20 to −40 |
| Tracing | Replace custom tracing with standard logging | −390 to −600 |
| Provider adapters | Remove tracing-related duplication only | −20 to −60 |
| **Total** | **Focused simplification** | **−445 to −740** |

The largest architectural benefit comes from deleting the custom tracing
subsystem, not from merging provider adapters.
