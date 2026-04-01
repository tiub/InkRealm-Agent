"""
AgentFlow 官方示例

这个 demo 故意只围绕 3 个核心概念展开：

1. Workspace：注册 agent / processor，并共享历史与路由
2. Agent：负责思考和调用工具
3. InfoPacket：所有输入输出统一走 packet

可选增强：
- MemoryPlugin：让同一个 chain_id 的追问自动带上上下文
- AllModelPlugin：让 agent 可以并行调用多个工具，再统一收敛

如果你只想看一个最适合上手的示例，就先看这个文件。
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agentflow import (
    Agent,
    AllModelPlugin,
    BaseLLM,
    InfoPacket,
    LLMResponse,
    MemoryPlugin,
    PacketType,
    Processor,
    ToolCall,
    Workspace,
    create_project_toolset,
    format_chain_trace,
)


class ResultSink(Processor):
    def __init__(self, name: str = "result_sink"):
        super().__init__(name)
        self.packets = []

    def core_process(self, packet: InfoPacket):
        self.packets.append(packet)
        return packet


class OfficialDemoLLM(BaseLLM):
    """
    一个稳定的本地 demo LLM。

    它不追求“像真实模型一样聪明”，只负责稳定演示：
    - 并行工具调用
    - follow-up memory
    - packet trace

    如果你想切换到真实模型，可以把这里换成 build_llm_from_config(...)。
    """

    def __init__(self):
        super().__init__(model="official-demo")

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        last_message = messages[-1].content

        if "概括" in last_message and "create_agent" in last_message:
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(
                        id="official-readme",
                        name="read_file",
                        arguments={"path": "README.md"},
                    ),
                    ToolCall(
                        id="official-search",
                        name="search_files",
                        arguments={"query": "create_agent", "path": "agentflow"},
                    ),
                ],
            )

        if last_message.startswith("[Parallel Tool Results]"):
            return LLMResponse(
                content=(
                    "这个 SDK 最值得关注的地方有三点：\n"
                    "1. 所有消息都会变成可追踪的 InfoPacket，而不是只剩 prompt 文本。\n"
                    "2. Agent 可以直接调用内置 processors，也可以调用其他 agent。\n"
                    "3. create_agent 已经具备，说明它支持把 agent 当作可序列化、可动态创建的运行时对象。"
                ),
                finish_reason="stop",
            )

        if "压缩成 3 点" in last_message:
            return LLMResponse(
                content=(
                    "1. InfoPacket 让信息流可追踪。\n"
                    "2. Agent + Workspace 让工具调用和多 agent 编排足够简单。\n"
                    "3. 内置 processors 和 create_agent 让它很适合做项目助手或 IDE assistant。"
                ),
                finish_reason="stop",
            )

        return LLMResponse(content=f"收到：{last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            on_token(response.content)
        return response


def wait_for_next_normal_reply(sink: ResultSink, previous_count: int, timeout: float = 15.0) -> InfoPacket:
    deadline = time.time() + timeout
    while time.time() < deadline:
        errors = [packet for packet in sink.packets if packet.type == PacketType.ERROR]
        if errors:
            raise RuntimeError(errors[-1].content)

        normals = [packet for packet in sink.packets if packet.type == PacketType.NORMAL]
        if len(normals) > previous_count:
            return normals[-1]
        time.sleep(0.1)

    raise TimeoutError("Timed out waiting for the next normal reply.")


def count_normal_packets(sink: ResultSink) -> int:
    return len([packet for packet in sink.packets if packet.type == PacketType.NORMAL])


def send_request(workspace: Workspace, chain_id: str, content: str) -> None:
    packet = InfoPacket(
        id=f"official-demo-{int(time.time() * 1000)}",
        sender_id="user",
        parent_id=None,
        chain_id=chain_id,
        content=content,
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    packet.add_metadata("target_processor", "project_assistant")
    workspace.input(packet)


def build_official_demo(root: Path) -> tuple[Workspace, Agent, ResultSink]:
    workspace = Workspace("official_demo", db_path=":memory:")

    for processor in create_project_toolset(root, workspace):
        workspace.register(processor)

    assistant = Agent(
        "project_assistant",
        llm=OfficialDemoLLM(),
        system_prompt=(
            "你是一个项目助手。"
            "优先通过 read_file、search_files 等工具获取依据，再总结。"
        ),
    )
    assistant.add_plugin(MemoryPlugin(max_history=12))
    assistant.add_plugin(AllModelPlugin())

    assistant.register_call_target(workspace.get_processor("read_file"))
    assistant.register_call_target(workspace.get_processor("search_files"))

    sink = ResultSink()
    assistant.to(sink)

    workspace.register(assistant)
    workspace.register(sink)

    return workspace, assistant, sink


def run_demo() -> dict:
    root = Path(__file__).resolve().parents[1]
    workspace, _, sink = build_official_demo(root)
    chain_id = "official-demo-chain"

    previous_count = count_normal_packets(sink)
    send_request(
        workspace,
        chain_id,
        "请概括一下当前项目最值得关注的能力，并确认 create_agent 是否已经具备。",
    )
    first_reply = wait_for_next_normal_reply(sink, previous_count)

    previous_count = count_normal_packets(sink)
    send_request(workspace, chain_id, "把它压缩成 3 点，给新同事做快速介绍。")
    second_reply = wait_for_next_normal_reply(sink, previous_count)

    return {
        "first_reply": first_reply.content,
        "second_reply": second_reply.content,
        "trace": format_chain_trace(workspace, chain_id),
    }


if __name__ == "__main__":
    result = run_demo()

    print("=== AgentFlow Official Demo ===")
    print("\n--- Reply 1 ---")
    print(result["first_reply"])
    print("\n--- Reply 2 ---")
    print(result["second_reply"])
    print("\n--- Trace ---")
    print(result["trace"])
