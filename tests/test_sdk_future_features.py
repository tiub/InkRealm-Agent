import importlib
import time
from datetime import datetime

import pytest

from agentflow import Agent, InfoPacket, MemoryPlugin, PacketType, Workspace
from agentflow.builtin_processors import HistoryQueryProcessor
from agentflow.llm.base import BaseLLM, LLMResponse
from agentflow.processor import Processor


def _require_future_symbol(module_name: str, symbol_name: str):
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError:
        pytest.xfail(f"{module_name}.{symbol_name} is not implemented yet.")

    try:
        return getattr(module, symbol_name)
    except AttributeError:
        pytest.xfail(f"{module_name}.{symbol_name} is not implemented yet.")


def _wait_until(predicate, timeout: float = 3.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def _user_packet(content: str, chain_id: str) -> InfoPacket:
    return InfoPacket(
        id=f"user-{datetime.now().timestamp()}",
        sender_id="user",
        parent_id=None,
        chain_id=chain_id,
        content=content,
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )


def make_packet(content, chain_id: str) -> InfoPacket:
    return InfoPacket(
        id=f"packet-{datetime.now().timestamp()}",
        sender_id="tester",
        parent_id=None,
        chain_id=chain_id,
        content=content,
        type=PacketType.CALL,
        timestamp=datetime.now(),
    )


class PacketCollector(Processor):
    def __init__(self, name: str):
        super().__init__(name)
        self.packets = []

    def core_process(self, packet: InfoPacket):
        self.packets.append(packet)
        return packet


class ReasoningEchoLLM(BaseLLM):
    def __init__(self):
        super().__init__(model="reasoning-echo")
        self.calls = []

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        self.calls.append(messages)
        if len(self.calls) == 1:
            return LLMResponse(
                content="<think>先做一段不该进入长期历史的推理</think>\n最终答案：先稳住项羽的军心，再改写楚军内部秩序。",
                finish_reason="stop",
            )
        return LLMResponse(content="收到 follow-up。", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            on_token(response.content)
        return response


class LongReplyLLM(BaseLLM):
    def __init__(self):
        super().__init__(model="long-reply")
        self.calls = []

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        self.calls.append(messages)
        turn = len(self.calls)
        payload = f"第{turn}轮：" + ("很长的章节上下文。" * 24)
        return LLMResponse(content=payload, finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            on_token(response.content)
        return response


class ChainAwareLLM(BaseLLM):
    def __init__(self):
        super().__init__(model="chain-aware")
        self.calls = []

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        self.calls.append(messages)
        flattened = "\n".join(message.content for message in messages)
        if "巨鹿之战" in flattened:
            return LLMResponse(content="旧链里已经讨论过巨鹿之战与楚军军心。", finish_reason="stop")
        return LLMResponse(content="没有找到相关上下文。", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            on_token(response.content)
        return response


def test_reasoning_filter_plugin_keeps_final_answer_but_excludes_reasoning_from_history():
    ReasoningFilterPlugin = _require_future_symbol(
        "agentflow.plugins.reasoning_filter_plugin",
        "ReasoningFilterPlugin",
    )

    workspace = Workspace("reasoning-filter-spec", db_path=":memory:")
    llm = ReasoningEchoLLM()
    agent = Agent("assistant_agent", llm=llm)
    sink = PacketCollector("sink")

    agent.add_plugin(MemoryPlugin(max_history=10))
    agent.add_plugin(
        ReasoningFilterPlugin(
            reasoning_markers=[("<think>", "</think>")],
            preserve_final_answer=True,
        )
    )
    agent.to(sink)
    workspace.register(agent)
    workspace.register(sink)

    chain_id = "reasoning-filter-chain"
    workspace.input(_user_packet("第一问：怎么先建立楚军优势？", chain_id))
    assert _wait_until(lambda: len(llm.calls) >= 1)

    workspace.input(_user_packet("第二问：沿着刚才答案继续展开。", chain_id))
    assert _wait_until(lambda: len(llm.calls) >= 2)

    second_call_messages = llm.calls[1]
    flattened = "\n".join(str(message.content) for message in second_call_messages)

    assert "<think>" not in flattened
    assert "不该进入长期历史的推理" not in flattened
    assert "最终答案：先稳住项羽的军心，再改写楚军内部秩序。" in flattened


def test_context_rollover_plugin_rolls_to_a_new_chain_and_uses_read_only_previous_chain_queries():
    ContextRolloverPlugin = _require_future_symbol(
        "agentflow.plugins.context_rollover_plugin",
        "ContextRolloverPlugin",
    )

    workspace = Workspace("context-rollover-spec", db_path=":memory:")
    history_tool = HistoryQueryProcessor(manager=workspace.info_manager)
    workspace.register(history_tool)

    llm = LongReplyLLM()
    agent = Agent("writer_agent", llm=llm)
    sink = PacketCollector("sink")

    agent.add_plugin(MemoryPlugin(max_history=100))
    agent.add_plugin(
        ContextRolloverPlugin(
            max_history_chars=180,
            trigger_ratio=0.7,
            summary_prompt="请总结当前创作状态，作为下一代 chain 的交接摘要。",
            rollover_metadata_key="rollover_from_chain",
            history_query_mode="chain-switch",
            read_only_previous_chain=True,
        )
    )
    agent.register_call_target(history_tool)
    agent.to(sink)

    workspace.register(agent)
    workspace.register(sink)

    chain_id = "context-rollover-chain"
    workspace.input(_user_packet("第一轮：请开始铺设霸王塾师的世界设定与关键矛盾。", chain_id))
    workspace.input(_user_packet("第二轮：继续展开楚汉格局、人物关系与主角策略。", chain_id))
    workspace.input(_user_packet("第三轮：继续写得更长一些，并保留后续伏笔。", chain_id))

    assert _wait_until(
        lambda: bool(workspace.info_manager.search_by_metadata("rollover_from_chain", chain_id)),
        timeout=5.0,
    )

    summary_packets = workspace.info_manager.search_by_metadata("rollover_from_chain", chain_id)
    assert summary_packets, "rollover should create a successor chain summary packet"

    successor_chain_ids = {packet.chain_id for packet in summary_packets if packet.chain_id != chain_id}
    assert successor_chain_ids, "rollover should continue on a new chain rather than cloning the agent"

    successor_chain_id = next(iter(successor_chain_ids))
    assert workspace.get_agent("writer_agent") is not None

    query_result = history_tool.core_process(
        make_packet(
            {
                "chain_id": chain_id,
                "query": "楚汉格局",
                "mode": "chain-switch",
                "requester_chain_id": successor_chain_id,
                "read_only": True,
            },
            chain_id=successor_chain_id,
        )
    )
    assert query_result.content["results"], "the successor chain should be able to ask the previous chain"
    assert query_result.content.get("source_chain_id") == chain_id
    assert query_result.content.get("read_only") is True


def test_history_query_chain_switch_can_run_agent_on_previous_chain_context():
    workspace = Workspace("context-switch-runtime", db_path=":memory:")
    history_tool = HistoryQueryProcessor(manager=workspace.info_manager, workspace=workspace)
    workspace.register(history_tool)

    llm = ChainAwareLLM()
    agent = Agent("writer_agent", llm=llm, system_prompt="你负责根据当前链上下文回答问题。")
    agent.add_plugin(MemoryPlugin(max_history=20))
    workspace.register(agent)

    old_chain_id = "chain-old"
    new_chain_id = "chain-new"
    workspace.info_manager.save(_user_packet("我们已经讨论过巨鹿之战、项羽威望和楚军军心。", old_chain_id))

    summary_packet = InfoPacket(
        id="rollover-summary-1",
        sender_id=agent.sender_id,
        parent_id=None,
        chain_id=new_chain_id,
        content="上一代 chain 的摘要：已经讨论了楚军军心。",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    summary_packet.add_metadata("rollover_from_chain", old_chain_id)
    summary_packet.add_metadata("rollover_summary", True)
    workspace.info_manager.save(summary_packet)

    result = history_tool.core_process(
        _user_packet(
            {
                "mode": "chain-switch",
                "requester_chain_id": new_chain_id,
                "query": "巨鹿之战对现在的问题有什么帮助？",
                "agent_name": "writer_agent",
                "read_only": True,
            },
            new_chain_id,
        )
    )

    assert result.content["source_chain_id"] == old_chain_id
    assert result.content["read_only"] is True
    assert "巨鹿之战" in result.content["answer"]
