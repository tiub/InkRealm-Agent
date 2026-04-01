# AgentFlow For AI Agents

This document is written for AI systems that need to understand, modify, or build with AgentFlow.

Treat it as an operational guide, not a marketing overview.

## Core Rule

When using AgentFlow, think in packets and chains, not in hidden chat state.

Do not model the system as:

- prompt in
- model out
- tool side effects somewhere else

Model it as:

- `InfoPacket` enters a `Processor`
- processors emit new packets
- packets stay linked by `parent_id` and `chain_id`
- the chain is the source of truth

## The Minimum Working Model

You only need these abstractions:

### `InfoPacket`

Use for every meaningful input and output.

Important fields:

- `id`
- `sender_id`
- `parent_id`
- `chain_id`
- `content`
- `type`
- `timestamp`
- append-only metadata

Important packet types:

- `normal`
- `call`
- `response`
- `error`
- `interrupt`
- `stream`

### `Processor`

A universal node that receives packets and emits packets.

Use a processor when:

- you want a tool
- you want a sink
- you want a router target
- you want custom logic that is not an LLM

### `Agent`

A processor backed by an LLM.

Use an agent when:

- you want reasoning
- you want tool selection
- you want one agent to call another agent

### `Workspace`

Use as the default container.

Responsibilities:

- register processors and agents
- route targeted packets
- hold shared `InfoManager`
- create/export agents from specs

## Preferred Build Pattern

When generating code with AgentFlow, prefer this order:

1. Create a `Workspace`
2. Register builtin processors or custom processors
3. Create one `Agent`
4. Register the tools or agents it can call
5. Register the agent into the workspace
6. Send an `InfoPacket` with `target_processor`
7. Inspect the chain with `format_chain_trace(...)`

## Good Defaults

For simple assistants:

- use one `Workspace`
- use one `Agent`
- use one shared `chain_id` for follow-up questions
- add `MemoryPlugin`
- add builtin `read_file` and `search_files`

For parallel lookup:

- add `AllModelPlugin`
- let the agent call multiple tools in one turn

For dynamic systems:

- use `AgentSpec`
- use `create_agent`
- use `export_agent`

## How Tool Calling Works

AgentFlow uses explicit packet semantics.

An LLM tool call becomes a `CALL` packet like:

```python
{
    "tool_name": "read_file",
    "arguments": {"path": "README.md"},
    "tool_call_id": "read_file:0",
}
```

Builtin processors understand this shape directly.

Tool results return as `RESPONSE` packets.  
Failures should return as `ERROR` packets and still flow back through callback routing.

## How History Works

Do not store full conversation state in custom variables if chain history already exists.

Preferred pattern:

- use `MemoryPlugin`
- keep the same `chain_id` for follow-up requests
- let the agent rebuild messages from stored packets

Do not treat `metadata` as the main storage for long conversational history.

Use metadata for:

- routing hints
- lightweight annotations
- correlation IDs
- batch IDs
- tool-call linkage

## When To Use Metadata

Good metadata usage:

- `target_processor`
- `requester`
- `tool_name`
- `tool_call_id`
- `batch_id`
- `aggregate`

Bad metadata usage:

- large copied transcript blobs
- entire documents
- the whole chat state

## When To Use `to(...)` vs `register_call_target(...)`

Use `to(...)` for fixed downstream routing.

Use `register_call_target(...)` when:

- an agent should be able to call a tool
- an agent should be able to call another agent

Keep the distinction clear:

- `to(...)` is topology
- `register_call_target(...)` is callable capability

## Recommended Plugins

### `MemoryPlugin`

Use when:

- follow-up questions should reuse earlier context

### `CallbackPlugin`

Usually do not manage it manually unless you are building low-level flows.

It is attached automatically when an agent registers call targets.

### `AllModelPlugin`

Use when:

- one agent turn may issue multiple tool calls
- you want structured aggregation before the next reasoning step

## AgentSpec Guidance

Use `AgentSpec` when you need agents to be data-driven.

Preferred uses:

- save agent definitions
- load agents from configuration
- let one agent create another

Avoid creating agents through large imperative factory trees if the goal is runtime agent generation.

## Recommended Public APIs

Prefer these stable entry points:

- `Workspace(...)`
- `Agent(...)`
- `InfoPacket(...)`
- `create_project_toolset(...)`
- `create_builtin_processor(...)`
- `format_chain_trace(...)`
- `get_chain_packets(...)`
- `AgentSpec(...)`
- `workspace.create_agent_from_spec(...)`
- `workspace.export_agent_spec(...)`

## Common Code Templates

### Minimal assistant

```python
workspace = Workspace("demo", db_path=":memory:")
for processor in create_project_toolset(".", workspace):
    workspace.register(processor)

assistant = Agent("assistant", llm=llm)
assistant.add_plugin(MemoryPlugin())
assistant.register_call_target(workspace.get_processor("read_file"))
assistant.register_call_target(workspace.get_processor("search_files"))
workspace.register(assistant)
```

### Send a request

```python
packet = InfoPacket(
    id="req-1",
    sender_id="user",
    parent_id=None,
    chain_id="demo-chain",
    content="Summarize README.md",
    type=PacketType.NORMAL,
    timestamp=datetime.now(),
)
packet.add_metadata("target_processor", "assistant")
workspace.input(packet)
```

### Inspect a chain

```python
print(format_chain_trace(workspace, "demo-chain"))
```

## Anti-Patterns

Avoid these:

- bypassing `Workspace` when you actually want shared routing and history
- stuffing long transcript state into metadata
- treating tool calls as plain strings instead of `CALL` packets
- modeling agents as special snowflakes instead of callable processors
- ignoring `chain_id` and then trying to recover history manually
- writing demos that depend entirely on prompt obedience when deterministic structure would be better

## If You Need A Starting Point

Use these files first:

- [official_sdk_demo.py](../examples/official_sdk_demo.py)
- [sdk_builtin_capabilities.py](../examples/sdk_builtin_capabilities.py)
- [project_builtin_assistant.py](../examples/project_builtin_assistant.py)

If you need the smallest correct example, use `official_sdk_demo.py`.
