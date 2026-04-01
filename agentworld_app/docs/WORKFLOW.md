# AgentWorld Workflow

This document describes the current product workflow used by `agentworld_app`.

## 1. Room Model

Default rooms:

1. `stage1_world` (`大纲`)
2. `stage2_outline` (`细纲`)
3. `stage3_director` (`章节`)

Each room keeps an independent persisted active chain in `room_threads`.

## 2. Stage Expectations

- Stage 1 focuses on world assumptions and canon stabilization.
- Stage 2 focuses on structure and chapter planning.
- Stage 3 focuses on director decisions and chapter execution.

Recommended artifact contract:

- Stage 1: stable canon + outline
- Stage 2: chapter plan
- Stage 3: director notes -> chapter brief -> chapter draft

## 3. Runtime Visibility Rules

The room should expose actual collaboration process:

- owner discussion
- specialist participation
- invitations/joins
- stage handoff signals
- high-signal runtime events

To avoid noise:

- raw tool traces are not shown as primary dialogue
- call/response low-signal events are de-emphasized in feed

## 4. Auto-Run Semantics

Auto-run is implemented as persisted background jobs.

- create: `POST /api/projects/{project_id}/auto-run-jobs`
- query: `GET /api/auto-run-jobs/{job_id}`
- pause: `POST /api/auto-run-jobs/{job_id}/pause`

Pause behavior is cooperative:

- pause request is written to job payload (`pause_requested=true`)
- worker checks stop condition between steps
- status becomes `paused` once the current step boundary is reached

## 5. Room Thread Safety

When a request includes `chain_id`, the runtime guards against cross-room chain contamination:

- if the incoming chain belongs to another room thread, it is ignored
- current room active chain remains authoritative

This prevents “all channels showing the same conversation” caused by accidental chain switching.
