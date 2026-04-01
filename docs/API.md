# API Overview

This document is a lightweight reference for the publish-stage SDK surface.

For onboarding:

- human quickstart: [QUICKSTART.md](QUICKSTART.md)
- AI-oriented usage guide: [AI_GUIDE.md](AI_GUIDE.md)

## Core Runtime

- `InfoPacket`
  Immutable packet with append-only metadata. Every message, tool call, response, and error is represented as a packet.

- `Processor`
  The universal processing node. A processor can receive packets, emit packets, attach plugins, and route output to downstream processors.

- `Agent`
  A processor backed by an LLM. Agents can call builtin processors, custom processors, or other agents.

- `Workspace`
  Registry, router, and shared resource container. It binds a shared `InfoManager` to memory-aware processors and can create/export agents from specs.

## Plugins

- `MemoryPlugin`
  Loads chain history and persists packets to storage.

- `CallbackPlugin`
  Routes tool or agent results back to the original caller.

- `AllModelPlugin`
  Aggregates parallel call results into a structured packet.

## Builtin Processors

Use `create_builtin_processor(...)` to create one processor, or `create_project_toolset(...)` to register a standard project assistant toolbox.

- `read_file`
- `write_file`
- `search_files`
- `run_bash`
- `run_python`
- `query_history`
- `list_skills`
- `read_skill`
- `list_agents`
- `export_agent`
- `create_agent`

## Agent Specs

- `LLMConfig`
  Serializable provider configuration.

- `PluginConfig`
  Serializable plugin configuration.

- `BuiltinProcessorConfig`
  Serializable builtin processor configuration.

- `AgentSpec`
  Serializable agent definition, including prompt, plugins, builtin tools, and tool names.

## Debug Helpers

- `get_chain_packets(source, chain_id)`
- `chain_packets_to_dicts(source, chain_id)`
- `format_chain_trace(source, chain_id, preview_chars=120, include_metadata=False)`

These helpers accept either an `InfoManager` or any object exposing `info_manager`, such as `Workspace`.

## Recommended Entry Points

- `examples/official_sdk_demo.py`
  Smallest official example. Best first stop for understanding the SDK mental model.

- `examples/project_builtin_assistant.py`
  Real-model builtin project assistant demo.

- `examples/integrated_multi_agent_project.py`
  Real-model multi-agent orchestration demo with memory and parallel aggregation.

- `examples/sdk_builtin_capabilities.py`
  Deterministic SDK surface walkthrough, including `AgentSpec` and `create_agent`.
