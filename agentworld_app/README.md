# AgentWorld App

`agentworld_app` is the novel product layer built on top of `agentflow`.

It focuses on a concrete product model:

- project
- rooms/channels
- canon
- artifacts
- chapters
- characters
- foreshadows
- owner/specialist agents

## Runtime Policy

The app is now **live-only** for public runtime behavior.

- Provider config is required (`API_KEY`, `BASE_URL`, `MODEL_ID`).
- Health endpoint reports provider/model validity directly.
- No public `demo/auto mode switch` API is exposed.
- Tests use a dedicated fake LLM factory instead of demo runtime branches.

## Default Room Flow

There are three default rooms:

1. `stage1_world` (`大纲`)
2. `stage2_outline` (`细纲`)
3. `stage3_director` (`章节`)

Each room has its own persisted active chain (`room_threads`).

## Auto-Run Jobs

Auto-run is persisted as background jobs (`background_jobs`) and is not a hidden script.

- `POST /api/projects/{project_id}/auto-run-jobs`
  Create or reuse a running auto-run job.
- `GET /api/auto-run-jobs/{job_id}`
  Poll job status, steps, and snapshot.
- `POST /api/auto-run-jobs/{job_id}/pause`
  Request pause. The worker stops after the current step boundary.

Job status values include:

- `running`
- `paused`
- `completed`
- `failed`

## Feed and Conversation Behavior

To improve readability:

- Main conversation timeline prioritizes readable user/assistant dialogue.
- Tool trace lines (`[Tool Call]`, `[Tool Result]`, `[Tool Error]`) are stripped from dialogue text.
- Nested agent collaboration responses are surfaced as readable assistant messages.
- Event feed keeps high-signal runtime events (`error`, `interrupt`) and avoids call/response noise spam.

## Local Development

From repo root:

```powershell
pip install -e .
pip install -e agentworld_app[dev]
python agentworld_app\run_web_app.py
```

Open:

```text
http://127.0.0.1:8010
```

## Key Endpoints

- `GET /api/health`
- `POST /api/runtime/reload`
- `GET /api/projects`
- `POST /api/projects`
- `GET /api/projects/{project_id}`
- `POST /api/projects/{project_id}/chat`
- `POST /api/projects/{project_id}/chat-jobs`
- `POST /api/projects/{project_id}/chat-stream`
- `POST /api/projects/{project_id}/activate-room`
- `POST /api/projects/{project_id}/auto-run-jobs`
- `GET /api/auto-run-jobs/{job_id}`
- `POST /api/auto-run-jobs/{job_id}/pause`
- `GET /api/projects/{project_id}/trace`
