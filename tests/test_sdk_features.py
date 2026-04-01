from datetime import datetime

from agentflow import Agent, MemoryPlugin, Workspace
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


def test_workspace_can_create_export_and_recreate_agent_specs(tmp_path):
    workspace = Workspace("sdk-workspace", db_path=":memory:")

    spec = AgentSpec(
        name="project_agent",
        description="Project-aware assistant",
        system_prompt="Help with the project.",
        plugins=[PluginConfig(kind="memory", config={"max_history": 5})],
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
    assert exported.plugins[0].kind == "memory"

    recreated_workspace = Workspace("sdk-workspace-2", db_path=":memory:")
    recreated_agent = recreated_workspace.create_agent_from_spec(exported)
    assert recreated_agent.name == "project_agent"
    assert recreated_workspace.get_processor("read_file") is not None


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
