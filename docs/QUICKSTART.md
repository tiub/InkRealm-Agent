# Quickstart

This guide is for humans who want to go from zero to a working AgentFlow app as quickly as possible.

## The Small Mental Model

You only need to keep three things in mind:

1. `InfoPacket`
   Every input and output is a packet.
2. `Agent`
   An LLM-backed processor that can call tools or other agents.
3. `Workspace`
   A registry and router that connects everything together.

Everything else is optional improvement.

## Step 1: Create A Workspace

```python
from agentflow import Workspace

workspace = Workspace("demo", db_path=":memory:")
```

Use `:memory:` while learning.  
Use a real file path later if you want persistent history.

## Step 2: Register Some Builtin Tools

```python
from agentflow import create_project_toolset

for processor in create_project_toolset(".", workspace):
    workspace.register(processor)
```

This gives you file IO, search, shell, Python execution, history query, and agent-management tools.

## Step 3: Build An Agent

```python
from agentflow import Agent, MemoryPlugin

assistant = Agent(
    "assistant",
    llm=llm,
    system_prompt="You are a project assistant. Use tools when needed.",
)
assistant.add_plugin(MemoryPlugin())
assistant.register_call_target(workspace.get_processor("read_file"))
assistant.register_call_target(workspace.get_processor("search_files"))
```

## Step 4: Register The Agent

```python
workspace.register(assistant)
```

At this point the agent exists, but it still needs input.

## Step 5: Send A Packet

```python
from datetime import datetime
from agentflow import InfoPacket, PacketType

packet = InfoPacket(
    id="demo-1",
    sender_id="user",
    parent_id=None,
    chain_id="demo-chain",
    content="Read README.md and summarize it.",
    type=PacketType.NORMAL,
    timestamp=datetime.now(),
)
packet.add_metadata("target_processor", "assistant")
workspace.input(packet)
```

The important thing here is `chain_id`.  
If you keep using the same `chain_id`, follow-up requests become part of the same reconstructable conversation.

## Step 6: Inspect The Trace

```python
from agentflow import format_chain_trace

print(format_chain_trace(workspace, "demo-chain"))
```

This is one of the main reasons to use AgentFlow at all: the whole interaction is inspectable.

## A Good First Run Order

1. [official_sdk_demo.py](../examples/official_sdk_demo.py)
2. [sdk_builtin_capabilities.py](../examples/sdk_builtin_capabilities.py)
3. [project_builtin_assistant.py](../examples/project_builtin_assistant.py)

## When To Add More Concepts

Add `MemoryPlugin` when:

- you want follow-up questions on the same chain

Add `AllModelPlugin` when:

- you want one agent turn to call multiple tools or agents in parallel

Add `AgentSpec` when:

- you want to save, export, recreate, or dynamically create agents

## Common Pattern

Most real projects end up with this shape:

- one `Workspace`
- a handful of builtin processors
- one or more `Agent` instances
- one shared `chain_id` per user task or conversation
- trace inspection through `format_chain_trace(...)`

That is enough to build many project-assistant, docs-assistant, or IDE-assistant workflows.
