from datetime import datetime

from agentflow import Agent, MemoryPlugin, SkillPlugin, Workspace, parse_skill_file
from agentflow.builtin_processors import (
    AgentCreateProcessor,
    BashProcessor,
    FileReadProcessor,
    FileSearchProcessor,
    FileWriteProcessor,
    HistoryQueryProcessor,
    PythonExecProcessor,
    SkillCatalogProcessor,
    SkillReadProcessor,
)
from agentflow.llm.base import BaseLLM, LLMResponse
from agentflow.packet import InfoPacket, PacketType
from agentflow.specs import AgentSpec, BuiltinProcessorConfig, PluginConfig


def make_packet(content, chain_id="sdk-chain", packet_type=PacketType.CALL):
    return InfoPacket(
        id=f"packet-{datetime.now().timestamp()}",
        sender_id="tester",
        parent_id=None,
        chain_id=chain_id,
        content=content,
        type=packet_type,
        timestamp=datetime.now(),
    )


class CaptureLLM(BaseLLM):
    def __init__(self):
        super().__init__(model="capture-llm")
        self.calls = []

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        self.calls.append(messages)
        return LLMResponse(content="captured", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            on_token(response.content)
        return response


def test_file_builtin_processors_and_search(tmp_path):
    writer = FileWriteProcessor(base_path=tmp_path)
    reader = FileReadProcessor(base_path=tmp_path)
    searcher = FileSearchProcessor(base_path=tmp_path)

    write_packet = writer.core_process(make_packet({"path": "notes/demo.txt", "content": "hello\nagentflow sdk"}))
    assert write_packet.content["bytes_written"] > 0

    read_packet = reader.core_process(make_packet({"path": "notes/demo.txt"}))
    assert "agentflow sdk" in read_packet.content["content"]

    search_packet = searcher.core_process(make_packet({"query": "agentflow", "path": "notes"}))
    assert search_packet.content["matches"][0]["line"] == 2

    call_read_packet = reader.core_process(
        make_packet(
            {
                "tool_name": "read_file",
                "arguments": {"path": "notes/demo.txt"},
                "tool_call_id": "builtin-call-1",
            }
        )
    )
    assert "agentflow sdk" in call_read_packet.content["content"]


def test_bash_and_python_builtin_processors(tmp_path):
    bash = BashProcessor(workdir=tmp_path)
    python_exec = PythonExecProcessor(workdir=tmp_path)

    bash_packet = bash.core_process(make_packet({"command": "Write-Output 'hello-sdk'"}))
    assert bash_packet.content["exit_code"] == 0
    assert "hello-sdk" in bash_packet.content["stdout"]

    python_packet = python_exec.core_process(make_packet({"code": "print('python-sdk')"}))
    assert python_packet.content["exit_code"] == 0
    assert "python-sdk" in python_packet.content["stdout"]


def test_history_and_skill_builtin_processors(tmp_path):
    workspace = Workspace("sdk-history", db_path=":memory:")
    history = HistoryQueryProcessor(manager=workspace.info_manager)

    first = InfoPacket(
        id="history-1",
        sender_id="user",
        parent_id=None,
        chain_id="history-chain",
        content="first request",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    second = first.create_child(sender_id="assistant", content="second response", packet_type=PacketType.NORMAL)
    workspace.info_manager.save(first)
    workspace.info_manager.save(second)

    result = history.core_process(make_packet({"chain_id": "history-chain", "query": "second"}))
    assert len(result.content["results"]) == 1
    assert result.content["results"][0]["sender_id"] == "assistant"

    skill_root = tmp_path / "skills"
    skill_dir = skill_root / "demo-skill"
    skill_dir.mkdir(parents=True)
    skill_file = skill_dir / "SKILL.md"
    skill_file.write_text(
        "---\nname: demo-skill\ndescription: Demo local skill\n---\n\n# Demo Skill\n\nUseful text.",
        encoding="utf-8",
    )

    catalog = SkillCatalogProcessor(skill_roots=[skill_root])
    catalog_result = catalog.core_process(make_packet({"query": "demo"}))
    assert catalog_result.content["skills"][0]["name"] == "demo-skill"

    reader = SkillReadProcessor(skill_roots=[skill_root])
    skill_result = reader.core_process(make_packet({"name": "demo-skill"}))
    assert "Useful text." in skill_result.content["content"]


def test_skill_frontmatter_and_structured_builtin_outputs(tmp_path):
    skill_root = tmp_path / "skills"
    skill_dir = skill_root / "plot-planner"
    skill_dir.mkdir(parents=True)
    skill_file = skill_dir / "SKILL.md"
    skill_file.write_text(
        """---
name: plot-planner
description: Plan branching plot beats
allowed-tools:
  - read_file
  - search_files
user-invocable: true
metadata:
  version: "1.0"
hooks:
  PreToolUse:
    - matcher: "read_file"
---

# Plot Planner

Use scene cards and branch checkpoints.
""",
        encoding="utf-8",
    )

    parsed = parse_skill_file(skill_file, source_root=skill_root)
    assert parsed.name == "plot-planner"
    assert parsed.allowed_tools == ["read_file", "search_files"]
    assert parsed.user_invocable is True
    assert parsed.metadata["version"] == "1.0"
    assert "PreToolUse" in parsed.hooks

    catalog = SkillCatalogProcessor(skill_roots=[skill_root])
    catalog_result = catalog.core_process(make_packet({"query": "plot"}))
    assert catalog_result.content["skills"] == [
        {
            "name": "plot-planner",
            "description": "Plan branching plot beats",
            "path": str(skill_file.resolve()),
            "allowed_tools": ["read_file", "search_files"],
            "user_invocable": True,
            "metadata": {"version": "1.0"},
            "hooks": {"PreToolUse": [{"matcher": "read_file"}]},
            "frontmatter": {
                "name": "plot-planner",
                "description": "Plan branching plot beats",
                "allowed-tools": ["read_file", "search_files"],
                "user-invocable": True,
                "metadata": {"version": "1.0"},
                "hooks": {"PreToolUse": [{"matcher": "read_file"}]},
            },
            "source_root": str(skill_root.resolve()),
            "files": ["SKILL.md"],
        }
    ]

    reader = SkillReadProcessor(skill_roots=[skill_root])
    skill_result = reader.core_process(make_packet({"name": "plot-planner"}))
    assert skill_result.content["skill"]["name"] == "plot-planner"
    assert skill_result.content["skill"]["allowed_tools"] == ["read_file", "search_files"]
    assert skill_result.content["relative_path"] == "SKILL.md"
    assert skill_result.content["available_files"] == ["SKILL.md"]
    assert "Use scene cards and branch checkpoints." in skill_result.content["content"]


def test_skill_plugin_injects_system_context_and_round_trips_via_spec(tmp_path):
    skill_root = tmp_path / "skills"
    skill_dir = skill_root / "novel-outline"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        """---
name: novel-outline
description: Outline long-form fiction
allowed-tools: read_file, search_files
---

# Novel Outline

Always produce tension, causality, and chapter-level checkpoints.
""",
        encoding="utf-8",
    )

    llm = CaptureLLM()
    agent = Agent("assistant", llm=llm, system_prompt="Base system prompt.")
    agent.add_plugin(
        SkillPlugin(
            skill_roots=[skill_root],
            skill_names=["novel-outline"],
            auto_select=False,
            max_skills=2,
            max_skill_chars=4000,
        )
    )

    packet = InfoPacket(
        id="skill-packet",
        sender_id="user",
        parent_id=None,
        chain_id="skill-chain",
        content="请按技能规范整理这个大纲。",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    agent._process(packet)

    assert packet.get_metadata("agentflow_active_skill_names") == ["novel-outline"]
    assert len(llm.calls) == 1
    rendered_messages = llm.calls[0]
    assert rendered_messages[0].content == "Base system prompt."
    assert "[Prompt Context]" in rendered_messages[1].content
    assert "name: novel-outline" in rendered_messages[1].content
    assert "chapter-level checkpoints" in rendered_messages[1].content

    spec = agent.to_spec()
    skill_plugin_spec = next(plugin for plugin in spec.plugins if plugin.kind == "skill")
    assert skill_plugin_spec.config == {
        "skill_roots": [str(skill_root.resolve())],
        "skill_names": ["novel-outline"],
        "auto_select": False,
        "max_skills": 2,
        "max_skill_chars": 4000,
    }

    recreated = Agent.from_spec(spec)
    recreated_skill_plugin = recreated.get_plugins(SkillPlugin)[0]
    assert recreated_skill_plugin.skill_roots == [str(skill_root.resolve())]
    assert recreated_skill_plugin.skill_names == ["novel-outline"]
    assert recreated_skill_plugin.auto_select is False


def test_read_skill_supports_top_level_attachment_files_and_advertises_available_skills(tmp_path):
    skill_root = tmp_path / "skills"
    skill_dir = skill_root / "story-craft"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        """---
name: story-craft
description: Story craft notes
---

# Story Craft

Read the attached checklist when refining a draft.
""",
        encoding="utf-8",
    )
    (skill_dir / "checklist.md").write_text(
        "# Checklist\n\n- tension\n- causality\n",
        encoding="utf-8",
    )

    reader = SkillReadProcessor(skill_roots=[skill_root])
    schema = reader.get_schema()
    function = schema["function"]
    assert "story-craft: Story craft notes" in function["description"]
    assert "skill_name/filename" in function["parameters"]["properties"]["name"]["description"]

    attachment_result = reader.core_process(make_packet({"name": "story-craft/checklist.md"}))
    assert attachment_result.content["name"] == "story-craft"
    assert attachment_result.content["relative_path"] == "checklist.md"
    assert attachment_result.content["available_files"] == ["SKILL.md", "checklist.md"]
    assert "- tension" in attachment_result.content["content"]


def test_agent_history_messages_keep_refs_but_strip_trace_blocks() -> None:
    llm = CaptureLLM()
    agent = Agent("assistant", llm=llm, system_prompt="Base system prompt.")

    assistant_packet = InfoPacket(
        id="assistant-history-1",
        sender_id="assistant",
        parent_id=None,
        chain_id="history-chain",
        content=(
            "正文段落。"
            "\n\n[[REFS]]\n"
            "- skill:story-craft/checklist#tension\n"
            "[[/REFS]]\n\n"
            "[[TRACE]]\n"
            "- internal:tool_memory/quality_gate\n"
            "[[/TRACE]]"
        ),
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    assistant_message = agent._packet_to_message(assistant_packet)
    assert assistant_message is not None
    assert "[[REFS]]" in assistant_message.content
    assert "story-craft/checklist#tension" in assistant_message.content
    assert "[[TRACE]]" not in assistant_message.content
    assert "tool_memory/quality_gate" not in assistant_message.content

    user_packet = InfoPacket(
        id="user-history-1",
        sender_id="user",
        parent_id=None,
        chain_id="history-chain",
        content="我就是想讨论这个协议：[[TRACE]] 不是这次要隐藏的真实内容。",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    user_message = agent._packet_to_message(user_packet)
    assert user_message is not None
    assert "[[TRACE]]" in user_message.content


def test_workspace_can_create_export_and_recreate_agent_specs(tmp_path):
    workspace = Workspace("sdk-workspace", db_path=":memory:")
    skill_root = tmp_path / "skills"
    skill_dir = skill_root / "workspace-skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: workspace-skill\ndescription: Workspace skill\n---\n\nUse workspace conventions.",
        encoding="utf-8",
    )

    spec = AgentSpec(
        name="project_agent",
        description="Project-aware assistant",
        system_prompt="Help with the project.",
        plugins=[
            PluginConfig(kind="memory", config={"max_history": 5}),
            PluginConfig(
                kind="skill",
                config={
                    "skill_roots": [str(skill_root.resolve())],
                    "skill_names": ["workspace-skill"],
                    "auto_select": False,
                },
            ),
        ],
        builtin_tools=[
            BuiltinProcessorConfig(kind="read_file", config={"base_path": str(tmp_path)}),
            BuiltinProcessorConfig(kind="search_files", config={"base_path": str(tmp_path)}),
        ],
        tool_names=[],
    )

    created_agent = workspace.create_agent_from_spec(spec)
    assert created_agent.name == "project_agent"
    assert workspace.get_agent("project_agent") is not None
    assert "read_file" in workspace.list_processors()
    assert "search_files" in workspace.list_processors()

    exported = workspace.export_agent_spec("project_agent")
    assert exported.name == "project_agent"
    assert {tool.kind for tool in exported.builtin_tools} == {"read_file", "search_files"}
    assert {plugin.kind for plugin in exported.plugins} == {"memory", "skill"}

    recreated_workspace = Workspace("sdk-workspace-2", db_path=":memory:")
    recreated_agent = recreated_workspace.create_agent_from_spec(exported)
    assert recreated_agent.name == "project_agent"
    assert recreated_workspace.get_processor("read_file") is not None
    assert recreated_agent.get_plugins(SkillPlugin)[0].skill_names == ["workspace-skill"]


def test_create_agent_builtin_processor_registers_new_agent(tmp_path):
    workspace = Workspace("sdk-create-agent", db_path=":memory:")
    creator = AgentCreateProcessor(workspace=workspace)

    spec = AgentSpec(
        name="generated_agent",
        description="Generated agent",
        system_prompt="Do generated work.",
        plugins=[PluginConfig(kind="memory", config={"max_history": 3})],
        builtin_tools=[BuiltinProcessorConfig(kind="write_file", config={"base_path": str(tmp_path)})],
        tool_names=[],
    )

    result = creator.core_process(make_packet({"spec": spec.to_dict()}))

    assert result.content["name"] == "generated_agent"
    assert workspace.get_agent("generated_agent") is not None
    assert workspace.get_processor("write_file") is not None
    exported = workspace.export_agent_spec("generated_agent")
    assert exported.builtin_tools[0].kind == "write_file"
