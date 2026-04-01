# Examples

## Run

```powershell
python examples/official_sdk_demo.py
python examples/basic_agent_workflow.py
python examples/memory_conversation.py
python examples/parallel_tools_workflow.py
python examples/workspace_routing.py
python examples/project_builtin_assistant.py
python examples/integrated_multi_agent_project.py
python examples/integrated_multi_agent_project_mock.py
python examples/sdk_builtin_capabilities.py
```

## What Each Example Shows

- `official_sdk_demo.py`
  Official getting-started example. Uses only a few core concepts to show builtin tools, follow-up memory,
  and packet trace output in one file.

- `basic_agent_workflow.py`
  Demonstrates `Agent + MemoryPlugin + processor decorator + tool callback flow`.

- `memory_conversation.py`
  Demonstrates multi-turn memory reconstruction on the same `chain_id`.

- `parallel_tools_workflow.py`
  Demonstrates parallel tool calls with `AllModelPlugin` aggregation.

- `workspace_routing.py`
  Demonstrates `Workspace` as a registry, router, and shared resource container.

- `integrated_multi_agent_project.py`
  Demonstrates a real-model integrated project with `planner_agent -> specialist agents -> tools`,
  nested `AllModelPlugin`, shared `MemoryPlugin`, workspace routing, and stored chain trace output.

- `project_builtin_assistant.py`
  Demonstrates a real-model project assistant using builtin file, search, history, and workspace tools.

- `integrated_multi_agent_project_mock.py`
  Demonstrates the same integrated project shape with deterministic mock LLMs so the full flow can
  be observed without relying on a live provider.

- `sdk_builtin_capabilities.py`
  Demonstrates the publish-stage SDK surface: builtin processors, workspace project toolset,
  serializable `AgentSpec`, `create_agent`, `export_agent`, history query, and skill browsing.

## Integrated Demo Notes

- `official_sdk_demo.py` is the best first example if you want the smallest mental model.
- It uses a deterministic local demo LLM, so it does not require `.env` or a live provider.
- For step-by-step onboarding, see [docs/QUICKSTART.md](../docs/QUICKSTART.md).
- For AI-oriented instructions, see [docs/AI_GUIDE.md](../docs/AI_GUIDE.md).
- `integrated_multi_agent_project.py` reads `API_KEY`, `BASE_URL`, and `MODEL_ID` from the repo-root `.env`.
- The integrated demo uses a real OpenAI-compatible model through `OpenAIAdapter`.
- It uses `force_tool_choice_on_first_turn=True` on the planner and specialist agents to keep the live tool-calling path stable.
- It sends two requests on the same `chain_id` so you can observe follow-up planning with memory.
