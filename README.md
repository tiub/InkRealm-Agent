# AgentFlow SDK

AgentFlow is a packet-first agent framework for building systems where information flow, traceability, callback routing, and post-hoc analysis matter as much as final answers.

It is not centered around "just send prompts to a model".  
It is centered around `InfoPacket`:

- every input is a packet
- every tool call is a packet
- every tool result is a packet
- every packet belongs to a chain
- every chain can be reconstructed later

If you want agents that are easier to inspect, replay, route, and analyze, this is what AgentFlow is for.

## Why AgentFlow

Most agent libraries optimize first for prompting convenience.  
AgentFlow optimizes first for information flow:

- explicit `CALL / RESPONSE / ERROR / NORMAL` packet semantics
- agents can call tools or other agents through the same model
- history is rebuilt from stored packets instead of hidden chat state
- routing happens through `Workspace`, not ad-hoc glue code
- traces are first-class, so debugging is part of the normal workflow

## The 3 Concepts To Learn First

If you only remember three things, remember these:

1. `InfoPacket`
   This is the universal unit of information.
2. `Processor`
   Anything that can receive and emit packets is a processor.
3. `Workspace`
   This is the registry, router, and shared history container.

Everything else is layered on top:

- `Agent` = a `Processor` backed by an LLM
- `Plugin` = cross-cutting behavior such as memory, callback routing, or parallel aggregation
- builtin processors = ready-made capabilities like file IO, search, bash, history query, and agent creation

## Start Here

If you only want one file to understand the SDK, start with [official_sdk_demo.py](examples/official_sdk_demo.py).

Run it:

```powershell
python examples/official_sdk_demo.py
```

What it shows:

- one `Workspace`
- one `Agent`
- one shared `chain_id`
- builtin tools (`read_file`, `search_files`)
- optional memory and parallel aggregation
- final packet trace output

It uses a deterministic local demo LLM, so it does not require `.env` or a live provider.

## Quick Start

This is the smallest real shape of an AgentFlow app:

```python
from datetime import datetime

from agentflow import (
    Agent,
    InfoPacket,
    MemoryPlugin,
    PacketType,
    Workspace,
    create_project_toolset,
    format_chain_trace,
)
from agentflow import LLMConfig, build_llm_from_config

workspace = Workspace("demo", db_path=":memory:")

llm_config = LLMConfig(
    provider="openai",
    model="kimi-k2",
    api_key_env="API_KEY",
    base_url_env="BASE_URL",
)
llm = build_llm_from_config(llm_config)

for processor in create_project_toolset(".", workspace, default_llm_config=llm_config):
    workspace.register(processor)

assistant = Agent(
    "assistant",
    llm=llm,
    llm_config=llm_config,
    system_prompt="You are a project assistant. Use tools before answering when needed.",
)
assistant.add_plugin(MemoryPlugin())
assistant.register_call_target(workspace.get_processor("read_file"))
assistant.register_call_target(workspace.get_processor("search_files"))
assistant.to(workspace.get_processor("query_history"))

workspace.register(assistant)

packet = InfoPacket(
    id="demo-1",
    sender_id="user",
    parent_id=None,
    chain_id="demo-chain",
    content="Read README.md and summarize the SDK.",
    type=PacketType.NORMAL,
    timestamp=datetime.now(),
)
packet.add_metadata("target_processor", "assistant")
workspace.input(packet)

print(format_chain_trace(workspace, "demo-chain"))
```

## Builtin Capabilities

AgentFlow ships with configurable builtin processors, so you can assemble project or IDE-style assistants without writing every tool from scratch.

Available builtins:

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

Use them individually with `create_builtin_processor(...)`, or register a standard toolbox with `create_project_toolset(...)`.

Builtin processors understand the standard `CALL.arguments` structure and normalize common model outputs such as:

- `"2"` -> `2`
- `"true"` -> `True`
- `"a, b, c"` -> `["a", "b", "c"]`

## Builtin Plugins

AgentFlow now includes two optional builtin plugins that are especially useful for long-running agents:

- `ReasoningFilterPlugin`
  Filters chain-of-thought style blocks such as `<think>...</think>` before they enter durable history, while keeping the final answer available to later turns.
- `ContextRolloverPlugin`
  When a chain approaches a configured context threshold, it summarizes the current chain, opens a successor chain, and lets the agent continue on the new chain.

The rollover design is chain-first, not clone-first:

- the agent identity stays the same
- the active `chain_id` changes
- the new chain starts from a structured handoff summary
- old chains can still be queried with `query_history(mode="chain-switch")`

This makes long-lived assistants easier to sustain without turning history management into hidden prompt hacks.

## Multi-Agent Without Special Cases

In AgentFlow, an agent can call another agent the same way it calls a tool.

That means:

- a planner agent can call specialist agents
- specialist agents can call builtin processors
- all of it still becomes packets in one reconstructable chain

See:

- [integrated_multi_agent_project.py](examples/integrated_multi_agent_project.py)
- [integrated_multi_agent_project_mock.py](examples/integrated_multi_agent_project_mock.py)

## AgentSpec And Dynamic Agent Creation

Agents can be serialized and recreated later through `AgentSpec`.

This is the basis for:

- saving agent definitions
- exporting/importing agents
- runtime "agent creates agent" workflows

Example:

```python
from agentflow import AgentSpec, BuiltinProcessorConfig, PluginConfig

spec = AgentSpec(
    name="docs_agent",
    description="A docs-focused helper",
    system_prompt="Read project docs and summarize them.",
    plugins=[PluginConfig(kind="memory", config={"max_history": 8})],
    builtin_tools=[
        BuiltinProcessorConfig(kind="read_file", config={"base_path": "."}),
        BuiltinProcessorConfig(kind="search_files", config={"base_path": "."}),
    ],
)

created_agent = workspace.create_agent_from_spec(spec)
exported_spec = workspace.export_agent_spec("docs_agent")
```

## Observability

Tracing is part of the core SDK surface, not a side utility.

Use:

```python
from agentflow import format_chain_trace, get_chain_packets, chain_packets_to_dicts

print(format_chain_trace(workspace, "demo-chain"))
packets = get_chain_packets(workspace, "demo-chain")
packet_dicts = chain_packets_to_dicts(workspace, "demo-chain")
```

## Suggested Learning Path

If you are new to the SDK:

1. Run [official_sdk_demo.py](examples/official_sdk_demo.py)
2. Run [sdk_builtin_capabilities.py](examples/sdk_builtin_capabilities.py)
3. Run [project_builtin_assistant.py](examples/project_builtin_assistant.py)
4. Run [integrated_multi_agent_project_mock.py](examples/integrated_multi_agent_project_mock.py)
5. Run [integrated_multi_agent_project.py](examples/integrated_multi_agent_project.py)

## Documentation

- [examples/README.md](examples/README.md)
- [docs/API.md](docs/API.md)
- [docs/QUICKSTART.md](docs/QUICKSTART.md)
- [docs/AI_GUIDE.md](docs/AI_GUIDE.md)
- [docs/PLUGIN_GUIDE.md](docs/PLUGIN_GUIDE.md)

## Current Status

This repository is in a usable, verifiable, pre-release SDK stage:

- core packet semantics are in place
- builtin processors are available
- nested agent calls work
- agent serialization and dynamic creation work
- real-model and deterministic demos are both available
- chain tracing is part of the public surface

The next major layer is release polish:

- richer tutorial docs
- more provider smoke tests
- a stronger runtime model than "one packet, one thread"
- more powerful graph/debug tooling
