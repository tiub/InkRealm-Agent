# Repository Boundaries

## Decision

For the current stage, this project should stay in a single git repository.

The repo contains two product layers:

- `agentflow/`: the reusable SDK and framework core
- `agentworld_app/` plus `react/`: the novel creation application built on top of the SDK

This is intentionally a monorepo for now, not because the boundaries are weak, but because the SDK and the app are still co-evolving quickly.

## Why Keep One Repo For Now

- Cross-cutting changes are still common. A feature in the novel app often requires SDK adjustments in the same iteration.
- Local debugging is much faster when SDK and app tests run from one workspace.
- Versioning friction stays low while the SDK surface is still moving.
- Baseline refactors, such as prompt layering, tool disclosure, and stage rollback, are easier to land safely in one repo.

## Product Boundaries

### SDK Layer

The following paths belong to the reusable SDK surface:

- `agentflow/`
- root `[pyproject.toml](d:/V2/pyproject.toml)`
- root `[README.md](d:/V2/README.md)`
- root `examples/`
- root `tests/` for SDK-oriented tests

Responsibilities:

- packet model and chain tracing
- agent runtime and tool routing
- builtin processors and plugins
- workspace orchestration
- SDK packaging and public APIs

### Application Layer

The following paths belong to the novel creation app:

- `agentworld_app/`
- `react/`
- app-specific docs under `agentworld_app/docs/`

Responsibilities:

- novel project domain model
- room / stage / acceptance workflow
- web APIs and snapshot assembly
- frontend studio UI
- app packaging and deployment shape

## Rules For Future Refactors

When changing code, prefer these rules:

- If a change only serves the novel app, keep it in `agentworld_app/` or `react/`.
- If a change improves generic packet flow, tool routing, or multi-agent runtime behavior, it belongs in `agentflow/`.
- Do not let app-specific nouns such as room stages, acceptance items, or canon rules leak into `agentflow/`.
- Do not let SDK internals be imported casually from app code if a stable facade can be introduced instead.

## Git And Release Guidance

- Treat this repo as one source-control unit for now.
- Treat the SDK and the app as two release units.
- Before large refactors, create a clean commit on the monorepo baseline first.
- If SDK publishing becomes regular, introduce explicit version bump rules before splitting repos.

## When To Split Into Two Repos

Splitting becomes worthwhile when most of the following are true:

- the SDK public API is stable across several iterations
- the app can consume the SDK as a versioned dependency without patching SDK internals
- CI can run SDK tests and app tests independently
- a typical app feature no longer requires direct SDK source edits
- release cadence for SDK and app is meaningfully different

## Near-Term Next Step

Keep a single repo, but refactor with clear ownership:

- modularize large SDK files inside `agentflow/`
- modularize large app files inside `agentworld_app/`
- introduce prompt layering so app-level agent optimization does not depend on editing Python string literals
