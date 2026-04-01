# AgentWorld Novel App Plan

This document defines the first implementation plan for a new novel-writing application built on top of AgentFlow SDK.

The goal is not to turn the SDK itself into a novel framework.  
The goal is to use the SDK as the runtime engine for a separate product.

## Product Direction

The application is an AI-assisted novel creation system with staged creation flows:

1. world creation and canon building
2. outline refinement and story progression planning
3. chapter drafting and revision

The system should feel like a collaborative "agent world":

- a `world_spirit_agent` coordinates the project
- specialist agents can be generated or registered for different domains
- confirmed settings become shared canon
- later drafting agents can query and reuse canon instead of relying only on prompt memory

## Why AgentFlow Fits

AgentFlow already provides the right runtime shape:

- `InfoPacket` gives explicit, traceable information flow
- `Workspace` gives us isolated but composable creation environments
- `Agent -> agent -> processor` composition is already available
- callback routing and chain history are already available
- `AgentSpec` and `create_agent` make dynamic specialist-agent creation possible

For this product, AgentFlow should be treated as:

- the orchestration/runtime layer
- the traceability layer
- the inter-agent communication layer

The product-specific domain model should live in the new project.

## MVP Principle

Do not build the entire "agent civilization" in version 1.

The backend MVP should only prove one complete path:

1. create a novel project
2. talk to the world spirit
3. generate and confirm world canon
4. generate an outline
5. generate one chapter brief
6. draft one chapter
7. save artifacts and inspect trace

If this path is stable, the rest can grow from it.

## Backend MVP Scope

### Included

- novel project creation
- one main `world_spirit_agent`
- canon proposal and approval flow
- outline generation
- chapter brief generation
- chapter draft generation
- artifact persistence
- chain trace inspection

### Deliberately Excluded From MVP

- complex multi-room UI semantics
- full director / actor / editor simulation
- live collaboration features
- multi-user auth
- polished frontend
- rich workflow scheduling

These can come later.

## Core Product Concepts

These are product-layer concepts, not SDK-core concepts.

### `NovelProject`

Represents one book or story project.

Suggested fields:

- `project_id`
- `title`
- `genre`
- `premise`
- `status`
- `created_at`
- `updated_at`

### `Room`

A scoped conversation and creation space inside a novel project.

Recommended room kinds:

- `world`
- `outline`
- `chapter`
- `research`

Each room can map to:

- one `Workspace`, or
- one logical scope inside a shared `Workspace`

For MVP, prefer one shared workspace plus explicit room metadata.  
This is simpler than physically splitting everything too early.

### `CanonEntry`

A confirmed world fact or setting.

Suggested fields:

- `canon_id`
- `project_id`
- `category`
- `title`
- `content`
- `status` (`proposed`, `approved`, `archived`)
- `source_packet_id`
- `source_chain_id`
- `version`

This is one of the most important product concepts.

### `Artifact`

A durable long-form output document.

Suggested artifact kinds:

- `world_summary`
- `outline`
- `chapter_brief`
- `chapter_draft`
- `revision`

Suggested fields:

- `artifact_id`
- `project_id`
- `kind`
- `title`
- `content`
- `version`
- `source_chain_id`
- `created_by`

### `SessionThread`

Represents one user-facing conversation thread tied to a `chain_id`.

This gives product semantics on top of packet chains.

## Product Architecture

## Layer 1: AgentFlow Runtime

Use the SDK for:

- agents
- processors
- packet routing
- chain persistence
- trace output

## Layer 2: Domain Services

Implement product services in the new project:

- `project_service`
- `canon_service`
- `artifact_service`
- `room_service`
- `draft_service`

These services should not be embedded into the SDK.

## Layer 3: Product Processors

Build product processors that the agents can call:

- `query_canon`
- `publish_canon`
- `list_canon_entries`
- `save_artifact`
- `load_artifact`
- `create_room`
- `list_rooms`
- `summarize_project_state`

These are strong candidates for the product backend MVP.

## Suggested MVP Agents

### `world_spirit_agent`

Responsibilities:

- talk with the user
- interpret writing goals
- propose setting directions
- decide when to call canon/artifact processors
- call outline and chapter planning agents later

This should be the single entry agent for MVP.

### `outline_agent`

Responsibilities:

- generate a high-level story outline
- produce arc or chapter-level briefs
- query canon before generating

### `chapter_writer_agent`

Responsibilities:

- generate a chapter draft from canon + outline + chapter brief

### `chapter_editor_agent`

Responsibilities:

- revise chapter tone, clarity, consistency

For MVP, `chapter_writer_agent` and `chapter_editor_agent` are enough.  
Do not add director/actor simulation yet.

## MVP Workflow

### Flow A: Create Project

1. User creates a novel project.
2. Backend creates project record.
3. Backend creates one initial workspace/runtime context.
4. Backend registers:
   - `world_spirit_agent`
   - product processors

### Flow B: Build Canon

1. User chats with `world_spirit_agent`.
2. Agent proposes world facts, factions, rules, characters, or conflicts.
3. Proposed entries are stored as `proposed` canon.
4. User approves selected entries.
5. Approved entries become shared canon.

This approval boundary is essential.

### Flow C: Generate Outline

1. User asks for an outline.
2. `world_spirit_agent` calls `outline_agent`.
3. `outline_agent` queries canon.
4. The resulting outline is saved as an artifact.

### Flow D: Draft Chapter

1. User selects or creates a chapter brief.
2. `world_spirit_agent` or `outline_agent` prepares chapter context.
3. `chapter_writer_agent` drafts.
4. `chapter_editor_agent` revises.
5. Draft is saved as an artifact.

## Suggested Backend Storage

For MVP:

- use SQLite or Postgres for domain records
- keep AgentFlow `InfoManager` storage available for packet chains
- store long-form artifacts separately from packet metadata

Do not overload packet metadata with full canon or chapter text.

Recommended split:

- AgentFlow storage: packets and chain trace
- product DB: projects, rooms, canon entries, artifacts

## Recommended Repo Structure

Suggested new project layout:

```text
agentworld-app/
  pyproject.toml
  README.md
  src/
    agentworld_app/
      app.py
      config.py
      domain/
        models.py
        services.py
      runtime/
        workspace_factory.py
        agents.py
        processors.py
      storage/
        db.py
        repositories.py
      api/
        schemas.py
  tests/
```

## First Implementation Order

### Phase 1: Local Backend MVP

- initialize project
- install local AgentFlow SDK
- implement product DB models
- implement canon and artifact processors
- implement `world_spirit_agent`
- run one end-to-end CLI/demo flow

### Phase 2: Multi-Agent Authoring Flow

- add `outline_agent`
- add `chapter_writer_agent`
- add `chapter_editor_agent`
- run one chapter draft pipeline

### Phase 3: API Layer

- wrap backend flows in FastAPI
- expose project, canon, outline, and draft endpoints

### Phase 4: Frontend

- build project dashboard
- build canon review UI
- build outline/chapter drafting UI

## What Should Stay In The SDK vs Product

### Keep In Product

- canon model
- artifact model
- room model
- novel workflow
- chapter generation orchestration

### Potential Future SDK Candidates

Only promote these back into the SDK if they prove broadly reusable:

- scoped room abstraction
- proposal/approval state helpers
- document/artifact helpers
- shared-knowledge query/publish interfaces

## Immediate Recommendation

Start the new project now.

Do not block on more SDK work first.

Use the current SDK as the runtime base, then validate the product abstractions in the new project.  
If a product abstraction proves reusable, promote it back into AgentFlow later.
