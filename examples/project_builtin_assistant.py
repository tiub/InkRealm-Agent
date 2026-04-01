from datetime import datetime
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agentflow import (
    Agent,
    AllModelPlugin,
    format_chain_trace,
    InfoPacket,
    LLMConfig,
    MemoryPlugin,
    PacketType,
    Processor,
    Workspace,
    build_llm_from_config,
    create_project_toolset,
    load_env_values,
)


class ResultSink(Processor):
    def __init__(self, name: str):
        super().__init__(name)
        self.packets = []

    def core_process(self, packet: InfoPacket):
        self.packets.append(packet)
        return packet


def wait_for_reply(sink: ResultSink, timeout: float = 60.0) -> InfoPacket:
    deadline = time.time() + timeout
    while time.time() < deadline:
        errors = [packet for packet in sink.packets if packet.type == PacketType.ERROR]
        if errors:
            raise RuntimeError(errors[-1].content)

        normal_packets = [packet for packet in sink.packets if packet.type == PacketType.NORMAL]
        if normal_packets:
            return normal_packets[-1]
        time.sleep(0.2)

    raise TimeoutError("Timed out waiting for the assistant reply.")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    env_values = load_env_values(root / ".env")
    llm_config = LLMConfig(
        provider="openai",
        model=env_values["MODEL_ID"],
        api_key=env_values["API_KEY"],
        base_url=env_values["BASE_URL"],
        temperature=0.0,
        max_tokens=600,
    )

    workspace = Workspace("project_builtin_demo", db_path=":memory:")
    for processor in create_project_toolset(root, workspace, default_llm_config=llm_config):
        workspace.register(processor)

    assistant = Agent(
        "project_assistant",
        llm=build_llm_from_config(llm_config),
        llm_config=llm_config,
        system_prompt=(
            "你是一个项目内置能力演示助手。"
            "当用户询问项目功能时，你必须优先使用 read_file、search_files、query_history 来获取依据。"
            "如果用户要求总结 SDK 能力或最近新增内容，你的第一轮回复必须且只能调用工具，不允许直接回答。"
            "本轮请优先读取 README.md 和 CHANGELOG.md，再根据结果总结。"
            "拿到足够信息后，用中文输出简洁总结。"
        ),
        description="A project assistant with builtin file, search, shell, and history tools.",
    )
    assistant.add_plugin(AllModelPlugin())
    assistant.add_plugin(MemoryPlugin(max_history=12))

    for tool_name in ["read_file", "search_files", "query_history", "list_agents"]:
        assistant.register_call_target(workspace.get_processor(tool_name))

    sink = ResultSink("result_sink")
    assistant.to(sink)

    workspace.register(assistant)
    workspace.register(sink)

    chain_id = "project-builtin-demo-chain"
    packet = InfoPacket(
        id="project-builtin-demo-1",
        sender_id="user",
        parent_id=None,
        chain_id=chain_id,
        content="请总结一下这个 SDK 现在具备哪些关键能力，并说明最近新增了什么。",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    packet.add_metadata("target_processor", "project_assistant")
    workspace.input(packet)

    reply = wait_for_reply(sink)

    print("=== Project Builtin Assistant Demo ===")
    print(f"Model: {llm_config.model}")
    print("\n--- Reply ---")
    print(reply.content)
    print("\n--- Trace ---")
    print(format_chain_trace(workspace, chain_id))
