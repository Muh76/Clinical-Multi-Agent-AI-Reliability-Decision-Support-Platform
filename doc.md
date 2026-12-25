# Clinical AI engineering guide

This personal research project explores how a multi-agent decision-support system
can make the evidence, uncertainty and review requirements behind a result inspectable.
The learning goals are modular Python engineering, system design, agent orchestration,
retrieval-augmented generation (RAG) and reproducible reliability evaluation.
The platform is a research prototype. Clinical validity has not been established.

Use the [README](README.md) for setup, [coding standards](docs/standards/coding-standards.md)
for conventions and [architecture notes](docs/architecture/) for detailed designs.
This snapshot reflects source inspection on 2026-12-24. Design notes may describe future work.

## Architecture and stack

The [uv workspace](pyproject.toml) groups a Python 3.12+ API and seven packages.
The rationale below explains what each boundary enables today. It does not reconstruct
the original authors' intentions.

| Component | Responsibility and design benefit |
| --- | --- |
| [API](apps/api/src/clinical_ai_api/) | FastAPI routes, Pydantic schemas, dependencies and service mapping isolate HTTP contracts from domain models. |
| [Agents](packages/agents/) | The orchestrator orders context, evidence and risk work. A wrapper adds safety checks to the base runner. |
| [Multimodal](packages/multimodal/) | Validation, normalization and temporal processing turn heterogeneous inputs into structured context. |
| [Retrieval](packages/retrieval/) | Ingestion, search and evaluation share evidence contracts. Local retrieval supports isolated experiments. Qdrant supports vector search with a configured embedding provider. |
| [Safety](packages/safety/) | Independently callable checks separate evidence support, uncertainty, escalation and approval policy from risk analysis. |
| [Evaluation](packages/evaluation/) | Safety evaluation code and contracts support repeatable comparisons. Retrieval evaluation lives in the retrieval package. |
| [Shared](packages/shared/) | Common explainability structures give packages a consistent representation for rationale. |
| [Platform](packages/platform/) | Configuration, observability, database and Redis support centralize infrastructure. Async SQLAlchemy handles persistence, PostgreSQL stores relational records and Alembic versions schema changes. |

[Docker Compose](docker-compose.yml) describes local infrastructure. The diagram shows
logical responsibilities in the workflow, without implying separate agent deployments.

```mermaid
flowchart LR
    Client --> API[FastAPI workflow service]
    API --> Runner[Safety-aware runner]
    Runner --> Base[Base orchestrator]
    Base --> Context[Patient context]
    Base --> Search[Evidence retrieval]
    Search --> Local[Local search]
    Search --> Vector[Qdrant mode]
    Base --> Risk[Risk analysis]
    Runner --> Policy[Safety and approval checks]
    API -->|Optional persistence| Platform[Platform persistence]
    Platform --> DB[(PostgreSQL)]
```

## Request and data flow

1. The [workflow endpoints](apps/api/src/clinical_ai_api/api/v1/endpoints/workflows.py)
   accept POST requests at `/api/v1/workflows/clinical-reliability` and the compatible
   alias `/api/v1/workflows/evidence-grounding`. Both use the same handler.
2. The [service](apps/api/src/clinical_ai_api/services/workflows.py) rejects disabled
   agents, binds the case ID and optionally records the serialized request in a start
   transaction. Request and correlation IDs accompany the runner call.
3. The [container](apps/api/src/clinical_ai_api/core/agent_container.py) supplies the
   configured runner and retrieval backend. The [base run](packages/agents/src/clinical_ai_agents/end_to_end.py)
   processes patient context, retrieves evidence and performs risk analysis.
4. The [safety wrapper](packages/agents/src/clinical_ai_agents/safety_aware_workflow.py)
   extracts claims and references, evaluates hallucination risk, verifies support,
   scores uncertainty and evaluates escalation and approval requirements.
   An approval requirement does not establish that a reviewer acted.
5. The service maps the result to the API schema. It distinguishes a returned failed
   status from a raised exception. Both trigger failure handling. A failed status becomes an HTTP 500 error. Successful responses include a request ID.

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API service
    participant P as Persistence
    participant R as Runner
    C->>A: Valid synthetic request with agents enabled
    opt Persistence enabled
        A->>P: Record start
    end
    A->>R: Mapped request and trace identifiers
    alt Completed run
        R-->>A: Evidence, risk and safety output
        opt Persistence enabled
            A->>P: Persist completed run
        end
        A-->>C: Response envelope
    else Runner exception
        R-->>A: Error
        opt Persistence enabled
            A->>P: Attempt failure audit
        end
        A-->>C: API error
    end
```

## Implementation status and technical debt

- **Implemented in source** — workflow routing, orchestration, selectable retrieval,
  safety evaluation, trace metadata and optional persistence. Runtime behaviour
  was not exercised during this documentation setup.
- **Experimental** — evidence ranking, risk outputs, uncertainty and escalation
  policies. A supported claim can still be clinically inappropriate. Assess each
  stage separately before interpreting an end-to-end score.
- **Incomplete** — [patient listing](apps/api/src/clinical_ai_api/services/patients.py)
  returns an empty list. Standalone [safety](apps/api/src/clinical_ai_api/services/safety.py)
  and [evaluation](apps/api/src/clinical_ai_api/services/evaluation.py) methods return
  queued responses without dispatching work in those methods.
- **Audit gap to investigate** — start and completion use separate transactions.
  A crash between them could leave an unresolved start. Define reconciliation
  and retry semantics before adding automated retries.
- **Coverage gap** — root pytest discovery lists API, agents, retrieval and platform
  tests. Coverage reporting targets only API and platform. A green default run
  alone cannot establish coverage across all packages.

## Architecture decision records

Dates record adoption of these project rules. No historical alternatives are
attributed to earlier implementation work. Add a dated record for each meaningful
decision and link any record it supersedes.

### ADR-001 — Keep engineering decisions in this guide

- **Date** 2026-12-24
- **Status** Accepted
- **Context** Detailed subsystem designs exist alongside setup instructions.
- **Alternatives considered** Separate ADR files or a growing README decision log.
- **Decision and rationale** Keep decisions and current system boundaries together
  here. Link to detailed designs so readers can check implementation status.
- **Consequences** Update this guide when decisions change and the README when
  user-facing behaviour changes. Review links for drift.

### ADR-002 — Isolate restricted research data

- **Date** 2026-12-24
- **Status** Accepted
- **Context** Requests and derived artifacts can cross persistence, retrieval,
  observability and assistant boundaries.
- **Alternatives considered** Synthetic-only research indefinitely or synthetic
  development with a separate owner-controlled research environment.
- **Decision and rationale** Adopt the latter to permit future authorized research
  while keeping development, automation and coding agents on synthetic inputs.
- **Consequences** Maintain synthetic contract fixtures. The owner must evaluate
  real-world generalization separately. This decision grants no data access.

### ADR-003 — Run quality checks in one Windows job

- **Date** 2026-12-25
- **Status** Accepted
- **Context** The local baseline uses Windows, Python 3.14.4 and uv 0.13.5. Installing
  the entire workspace brings in the embedding stack even for synthetic tests.
- **Alternatives considered** Separate jobs for each check or a matrix of Python versions.
- **Decision and rationale** The [CI workflow](.github/workflows/ci.yml) installs the
  workspace once. After setup, each check runs even if another fails. A failed check
  fails the job. Read-only repository access and synthetic tests avoid deployment
  credentials. Coverage uses the existing API and platform scope with no new threshold.
- **Consequences** One environment keeps checks comparable but leaves other Python
  versions and Linux untested. The repository ignores `uv.lock`, so dependency
  resolution can vary between runs. The XML artifact expires after seven days.

## Testing and evaluation strategy

Use versioned [synthetic fixtures](docs/samples/synthetic_clinical_dataset/) and
a prepared environment. Start with `pytest apps/api/tests/test_workflow_persistence.py`
for service changes or the relevant individual test for other work. Expand to
related package suites, then run `make test`, `make lint` and `make typecheck`
using the [Makefile](Makefile). Ruff checks style and lint rules. Strict mypy
checks typed boundaries. Run suites outside configured discovery explicitly.

| Proposed check | Evidence to collect |
| --- | --- |
| Unit | Missing modalities, event ordering, conflicting evidence and policy boundary cases with deterministic doubles. |
| API contract | Compare both routes on the same synthetic input, accounting for generated IDs and timestamps. Check disabled agents and invalid payloads. |
| Integration | Use isolated PostgreSQL to verify start, success and failure records. Test local and Qdrant retrieval separately against a fixed corpus. |
| Retrieval | Use the [retrieval evaluator](packages/retrieval/src/clinical_ai_retrieval/evaluation.py) and labelled evidence IDs. Compare recall at a fixed k and inspect misses. |
| Safety | Track unsupported claims, missed required escalations and unnecessary escalations separately. Report counts and denominators by scenario. |

Record corpus, fixture, policy, model and code versions with results. Establish
a baseline before choosing thresholds. Synthetic regression results measure
software behaviour and cannot establish clinical benefit.

## PhysioNet strategy, security and privacy

The [MIMIC-IV design](docs/architecture/mimic-iv-processing.md) is a roadmap.
A working restricted-data import has not been verified.

1. Develop mappings using synthetic tables. Validate admission links, units,
   timestamps, missingness and duplicates. Keep source version, row lineage,
   mapping version and validation outcomes with transformed events.
2. Before any restricted processing, the owner must confirm applicable permissions
   and provision an isolated environment outside this workspace and agent access.
   Keep raw records, derived text, embeddings, indexes and backups inside it.
3. Never send restricted PhysioNet data to external services, hosted LLMs or coding
   agents. Keep credentials and patient records out of development. Review
   outbound connections, access controls, encryption and retention before use.
4. Treat persisted payloads, errors and traces as sensitive. Minimize stored fields,
   exclude notes and secrets from logs, and preserve append-only audit history.
   Test redaction with synthetic markers. These are requirements to verify.

## Proposed roadmap and open decisions

| Order | Deliverable | Decision still needed |
| --- | --- | --- |
| 1 | Synthetic API contract tests across both workflow routes | Which fields must remain stable across versions and aliases? |
| 2 | Reproducible retrieval and safety baseline | Which corpus, cutoffs and escalation error limits are appropriate? |
| 3 | Failure recovery and human review lifecycle | How should retries, reviewer identity, decision history and retention work? |
| 4 | Synthetic MIMIC-shaped adapter and isolation review | Which tables, terminology mappings and controls are required before owner-only research? |
