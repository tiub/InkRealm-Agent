from datetime import datetime
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agentflow import (
    AgentSpec,
    BuiltinProcessorConfig,
    LLMConfig,
    PluginConfig,
    Workspace,
    create_project_toolset,
    load_env_values,
)
from agentflow.packet import InfoPacket, PacketType


def call_processor(processor, content, chain_id="sdk-builtins-demo"):
    packet = InfoPacket(
        id=f"demo-{datetime.now().timestamp()}",
        sender_id="demo-user",
        parent_id=None,
        chain_id=chain_id,
        content=content,
        type=PacketType.CALL,
        timestamp=datetime.now(),
    )
    return processor.core_process(packet)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    env_values = load_env_values(root / ".env")
    llm_config = LLMConfig(
        provider="openai",
        model=env_values["MODEL_ID"],
        api_key=env_values["API_KEY"],
        base_url=env_values["BASE_URL"],
        temperature=0.2,
    )

    workspace = Workspace("sdk_builtin_demo", db_path=":memory:")
    for processor in create_project_toolset(root, workspace, default_llm_config=llm_config):
        workspace.register(processor)

    print("=== SDK Builtin Capabilities Demo ===")

    create_agent = workspace.get_processor("create_agent")
    docs_agent_spec = AgentSpec(
        name="docs_agent",
        description="A specialized agent for reading project files and docs.",
        system_prompt="Read project files and summarize them clearly.",
        llm_config=llm_config,
        plugins=[PluginConfig(kind="memory", config={"max_history": 8})],
        builtin_tools=[
            BuiltinProcessorConfig(kind="read_file", config={"base_path": str(root)}),
            BuiltinProcessorConfig(kind="search_files", config={"base_path": str(root)}),
            BuiltinProcessorConfig(kind="query_history"),
        ],
        tool_names=["list_agents", "export_agent"],
    )
    created = call_processor(create_agent, {"spec": docs_agent_spec.to_dict()})
    print("Created agent:", created.content)

    list_agents = workspace.get_processor("list_agents")
    print("Registered agents:", call_processor(list_agents, {}).content)

    read_file = workspace.get_processor("read_file")
    read_result = call_processor(read_file, {"path": "idea.md", "start_line": 1, "end_line": 12})
    print("\nRead idea.md excerpt:")
    print(read_result.content["content"])

    search_files = workspace.get_processor("search_files")
    search_result = call_processor(search_files, {"query": "create_agent", "path": "agentflow"})
    print("\nSearch results for 'create_agent':")
    print(json.dumps(search_result.content, ensure_ascii=False, indent=2))

    export_agent = workspace.get_processor("export_agent")
    exported = call_processor(export_agent, {"name": "docs_agent"})
    print("\nExported docs_agent spec keys:")
    print(list(exported.content.keys()))

    history_note = InfoPacket(
        id="history-note-1",
        sender_id="demo-user",
        parent_id=None,
        chain_id="sdk-builtins-demo",
        content="remember that we created docs_agent in the workspace",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    workspace.info_manager.save(history_note)

    query_history = workspace.get_processor("query_history")
    history_result = call_processor(query_history, {"query": "docs_agent"})
    print("\nHistory query:")
    print(json.dumps(history_result.content, ensure_ascii=False, indent=2))

    list_skills = workspace.get_processor("list_skills")
    skills_result = call_processor(list_skills, {"query": "planning"})
    print("\nSkill search:")
    print(json.dumps(skills_result.content, ensure_ascii=False, indent=2))
