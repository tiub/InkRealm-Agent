import threading
import time
from datetime import datetime
import pytest

from agentflow.agent import Agent
from agentflow.llm.base import BaseLLM, ChatMessage, LLMResponse, ToolCall
from agentflow.manager import InfoManager
from agentflow.packet import InfoPacket, PacketType
from agentflow.plugins.allmodel_plugin import AllModelPlugin
from agentflow.plugins.callback_plugin import CallbackPlugin
from agentflow.plugins.memory_plugin import MemoryPlugin
from agentflow.processor import Processor, processor
from agentflow.workspace import Workspace


@processor(name="calculator", description="Add two integers")
def calculator(a: int, b: int = 10) -> str:
    return str(a + b)


class DummyLLM(BaseLLM):
    def __init__(self):
        super().__init__(model="dummy")

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        last_message = messages[-1].content
        if last_message == "need tool":
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(
                        id="tool-call-1",
                        name="calculator",
                        arguments={"a": 5, "b": 7},
                    )
                ],
            )

        if last_message.startswith("[Tool Result]"):
            return LLMResponse(
                content="final:12",
                finish_reason="stop",
            )

        return LLMResponse(
            content=f"final:{last_message}",
            finish_reason="stop",
        )

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            on_token(response.content)
        return response


class PacketCollector(Processor):
    def __init__(self, name: str):
        super().__init__(name)
        self.packets = []

    def core_process(self, packet: InfoPacket):
        self.packets.append(packet)
        return packet


def wait_until(predicate, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def test_infopacket_freezes_nested_content_and_metadata_values():
    content = {"payload": {"count": 1}, "items": [1, {"x": 2}]}
    metadata_value = {"trace": {"step": 1}, "tags": ["a"]}

    packet = InfoPacket(
        id="immut-1",
        sender_id="user",
        parent_id=None,
        chain_id="chain-immut",
        content=content,
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    packet.add_metadata("meta", metadata_value)

    content["payload"]["count"] = 99
    metadata_value["trace"]["step"] = 99

    assert packet.content["payload"]["count"] == 1
    assert packet.get_metadata("meta")["trace"]["step"] == 1

    with pytest.raises(TypeError):
        packet.content["payload"]["count"] = 3

    metadata_copy = packet.metadata
    metadata_copy["meta"]["trace"]["step"] = 8
    assert packet.get_metadata("meta")["trace"]["step"] == 1


def test_infomanager_save_is_append_only_for_existing_packet_ids():
    manager = InfoManager(":memory:")
    packet = InfoPacket(
        id="persist-1",
        sender_id="user",
        parent_id=None,
        chain_id="chain-persist",
        content={"value": 1},
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )

    manager.save(packet)

    duplicate_packet = InfoPacket(
        id="persist-1",
        sender_id="user",
        parent_id=None,
        chain_id="chain-persist",
        content={"value": 2},
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )

    with pytest.raises(ValueError):
        manager.save(duplicate_packet)

    stored_packet = manager.get_by_id("persist-1")
    assert stored_packet.content == {"value": 1}


def test_infomanager_bytes_round_trip_and_read_only_query_guard():
    manager = InfoManager(":memory:")
    packet = InfoPacket(
        id="bytes-1",
        sender_id="user",
        parent_id=None,
        chain_id="chain-bytes",
        content=b"\xe4\xbd\xa0\xe5\xa5\xbd",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )

    manager.save(packet)
    stored_packet = manager.get_by_id("bytes-1")

    assert stored_packet.content == b"\xe4\xbd\xa0\xe5\xa5\xbd"
    assert manager.execute_query("SELECT * FROM info_packets WHERE id = ?", ("bytes-1",))[0].id == "bytes-1"

    with pytest.raises(ValueError):
        manager.execute_query("UPDATE info_packets SET type = 'error'")


def test_infomanager_transaction_rolls_back_on_error():
    manager = InfoManager(":memory:")
    packet = InfoPacket(
        id="tx-1",
        sender_id="user",
        parent_id=None,
        chain_id="chain-tx",
        content="hello",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )

    with pytest.raises(RuntimeError):
        with manager.transaction():
            manager.save(packet, auto_commit=False)
            raise RuntimeError("boom")

    assert manager.get_by_id("tx-1") is None


def test_processor_decorator_extracts_call_arguments_and_defaults():
    call_packet = InfoPacket(
        id="call-1",
        sender_id="agent-1",
        parent_id=None,
        chain_id="chain-1",
        content={
            "tool_name": "calculator",
            "arguments": {"a": 8},
            "tool_call_id": "tool-call-1",
        },
        type=PacketType.CALL,
        timestamp=datetime.now(),
    )

    result = calculator.core_process(call_packet)

    assert result.type == PacketType.RESPONSE
    assert result.content == "18"


def test_callback_plugin_routes_response_to_matching_requester_and_preserves_call_metadata():
    requester = PacketCollector("requester")
    other_requester = PacketCollector("other_requester")
    tool = PacketCollector("tool")

    plugin = CallbackPlugin()
    plugin.attach(tool)
    plugin.set_callback_target(requester)
    plugin.set_callback_target(other_requester)

    call_packet = InfoPacket(
        id="call-2",
        sender_id="agent-1",
        parent_id=None,
        chain_id="chain-2",
        content={"tool_name": "calculator", "arguments": {"a": 1, "b": 2}},
        type=PacketType.CALL,
        timestamp=datetime.now(),
    )
    call_packet.add_metadata("requester", requester.sender_id)
    call_packet.add_metadata("tool_name", "calculator")
    call_packet.add_metadata("tool_call_id", "tool-call-2")

    plugin.pre_process(call_packet)

    tool_result = call_packet.create_child(
        sender_id=tool.sender_id,
        content="3",
        packet_type=PacketType.NORMAL,
        inherit_metadata=False,
    )

    response_packet, output_list = plugin.post_process(tool_result, [])

    assert response_packet.type == PacketType.RESPONSE
    assert response_packet.parent_id == call_packet.id
    assert response_packet.get_metadata("requester") == requester.sender_id
    assert response_packet.get_metadata("tool_name") == "calculator"
    assert response_packet.get_metadata("tool_call_id") == "tool-call-2"
    assert requester in output_list
    assert other_requester not in output_list


def test_agent_tool_call_packets_preserve_request_metadata():
    agent = Agent("assistant", llm=DummyLLM())
    request_packet = InfoPacket(
        id="request-1",
        sender_id="user",
        parent_id=None,
        chain_id="chain-request",
        content="need tool",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    request_packet.add_metadata("acceptance_item_id", "acc-123")
    request_packet.add_metadata("room_stage", "stage3_director")

    response = LLMResponse(
        content="",
        finish_reason="tool_calls",
        tool_calls=[
            ToolCall(
                id="tool-call-request-1",
                name="calculator",
                arguments={"a": 5, "b": 7},
            )
        ],
    )

    call_packets = agent._build_call_packets(request_packet, response)

    assert len(call_packets) == 1
    assert call_packets[0].get_metadata("acceptance_item_id") == "acc-123"
    assert call_packets[0].get_metadata("room_stage") == "stage3_director"
    assert call_packets[0].get_metadata("requester") == agent.sender_id
    assert call_packets[0].get_metadata("tool_name") == "calculator"
    assert call_packets[0].get_metadata("tool_call_id") == "tool-call-request-1"


def test_callback_plugin_supports_multiple_calls_on_the_same_chain():
    requester = PacketCollector("requester")
    tool = PacketCollector("tool")

    plugin = CallbackPlugin()
    plugin.attach(tool)
    plugin.set_callback_target(requester)

    first_call = InfoPacket(
        id="call-first",
        sender_id="agent-1",
        parent_id=None,
        chain_id="shared-chain",
        content={"tool_name": "calculator", "arguments": {"a": 1}},
        type=PacketType.CALL,
        timestamp=datetime.now(),
    )
    first_call.add_metadata("requester", requester.sender_id)
    first_call.add_metadata("tool_name", "calculator")
    first_call.add_metadata("tool_call_id", "tool-call-first")

    second_call = InfoPacket(
        id="call-second",
        sender_id="agent-1",
        parent_id=None,
        chain_id="shared-chain",
        content={"tool_name": "calculator", "arguments": {"a": 2}},
        type=PacketType.CALL,
        timestamp=datetime.now(),
    )
    second_call.add_metadata("requester", requester.sender_id)
    second_call.add_metadata("tool_name", "calculator")
    second_call.add_metadata("tool_call_id", "tool-call-second")

    plugin.pre_process(first_call)
    plugin.pre_process(second_call)

    second_result = second_call.create_child(
        sender_id=tool.sender_id,
        content="12",
        packet_type=PacketType.NORMAL,
        inherit_metadata=False,
    )

    response_packet, output_list = plugin.post_process(second_result, [])

    assert response_packet.type == PacketType.RESPONSE
    assert response_packet.parent_id == second_call.id
    assert response_packet.get_metadata("tool_call_id") == "tool-call-second"
    assert requester in output_list


def test_agent_tool_call_round_trip_reaches_final_output():
    agent = Agent("assistant", llm=DummyLLM())
    sink = PacketCollector("sink")

    agent.register_call_target(calculator)
    agent.to(sink)

    user_packet = InfoPacket(
        id="user-1",
        sender_id="user",
        parent_id=None,
        chain_id="chain-3",
        content="need tool",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )

    agent.input(user_packet)

    wait_until(lambda: any(packet.type == PacketType.NORMAL and packet.content == "final:12" for packet in sink.packets))
    assert any(packet.type == PacketType.NORMAL and packet.content == "final:12" for packet in sink.packets)
    assert not any(packet.type == PacketType.CALL for packet in sink.packets)


def test_memory_plugin_records_loading_notes_and_build_messages_uses_chain_history():
    manager = InfoManager(":memory:")
    memory_plugin = MemoryPlugin(manager=manager, max_history=10)
    agent = Agent("assistant", llm=DummyLLM())
    agent.add_plugin(memory_plugin)

    user_packet = InfoPacket(
        id="user-2",
        sender_id="user",
        parent_id=None,
        chain_id="chain-4",
        content="need tool",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )

    call_packet = InfoPacket(
        id="call-3",
        sender_id=agent.sender_id,
        parent_id=user_packet.id,
        chain_id="chain-4",
        content={"tool_name": "calculator", "arguments": {"a": 5, "b": 7}, "tool_call_id": "tool-call-3"},
        type=PacketType.CALL,
        timestamp=datetime.now(),
    )
    call_packet.add_metadata("requester", agent.sender_id)
    call_packet.add_metadata("tool_name", "calculator")
    call_packet.add_metadata("tool_call_id", "tool-call-3")

    response_packet = InfoPacket(
        id="resp-3",
        sender_id="tool",
        parent_id=call_packet.id,
        chain_id="chain-4",
        content="12",
        type=PacketType.RESPONSE,
        timestamp=datetime.now(),
        _metadata=call_packet.metadata,
    )

    manager.save(user_packet)
    manager.save(call_packet)

    enriched_packet = memory_plugin.pre_process(response_packet)
    messages = agent._build_messages(enriched_packet)

    assert enriched_packet.get_metadata("memory_loaded") is True
    assert enriched_packet.get_metadata("history_packet_ids") == [user_packet.id, call_packet.id]
    assert "need tool" in messages[0].content
    assert "[Tool Call] calculator" in messages[1].content
    assert "[Tool Result] calculator result=12" in messages[2].content


def test_memory_plugin_works_across_agent_input_threads_with_in_memory_db():
    class MemoryAwareLLM(BaseLLM):
        def __init__(self):
            super().__init__(model="memory-aware")

        async def chat(self, messages, tools=None, **kwargs):
            last_message = messages[-1].content
            if last_message == "my name is Alice":
                return LLMResponse(content="Nice to meet you, Alice.", finish_reason="stop")
            if last_message == "what's my name?":
                seen_name = any("my name is Alice" in message.content for message in messages[:-1])
                return LLMResponse(
                    content="Your name is Alice." if seen_name else "I don't know your name yet.",
                    finish_reason="stop",
                )
            return LLMResponse(content=f"Echo: {last_message}", finish_reason="stop")

        async def chat_stream(self, messages, tools=None, on_token=None, **kwargs):
            response = await self.chat(messages, tools=tools, **kwargs)
            if on_token and response.content:
                on_token(response.content)
            return response

    agent = Agent("assistant", llm=MemoryAwareLLM())
    agent.add_plugin(MemoryPlugin())
    sink = PacketCollector("sink")
    agent.to(sink)

    chain_id = "thread-memory-chain"
    first_packet = InfoPacket(
        id="thread-memory-1",
        sender_id="user",
        parent_id=None,
        chain_id=chain_id,
        content="my name is Alice",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    agent.input(first_packet)
    assert wait_until(lambda: any(p.content == "Nice to meet you, Alice." for p in sink.packets))

    second_packet = InfoPacket(
        id="thread-memory-2",
        sender_id="user",
        parent_id=None,
        chain_id=chain_id,
        content="what's my name?",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    agent.input(second_packet)
    assert wait_until(lambda: any(p.content == "Your name is Alice." for p in sink.packets))


def test_allmodel_plugin_aggregates_parallel_results_into_structured_packet():
    owner = PacketCollector("owner")
    plugin = AllModelPlugin()
    plugin.attach(owner)

    batch_id = plugin.create_batch_id()
    origin_packet_id = "question-1"

    call_packet_1 = InfoPacket(
        id="call-a",
        sender_id="assistant",
        parent_id=origin_packet_id,
        chain_id="chain-5",
        content={"tool_name": "weather", "arguments": {"city": "Beijing"}},
        type=PacketType.CALL,
        timestamp=datetime.now(),
    )
    call_packet_1.add_metadata("batch_id", batch_id)
    call_packet_1.add_metadata("batch_origin_id", origin_packet_id)
    call_packet_1.add_metadata("tool_name", "weather")
    call_packet_1.add_metadata("tool_call_id", "tool-call-a")

    call_packet_2 = InfoPacket(
        id="call-b",
        sender_id="assistant",
        parent_id=origin_packet_id,
        chain_id="chain-5",
        content={"tool_name": "news", "arguments": {"topic": "travel"}},
        type=PacketType.CALL,
        timestamp=datetime.now(),
    )
    call_packet_2.add_metadata("batch_id", batch_id)
    call_packet_2.add_metadata("batch_origin_id", origin_packet_id)
    call_packet_2.add_metadata("tool_name", "news")
    call_packet_2.add_metadata("tool_call_id", "tool-call-b")

    plugin.post_process(call_packet_1, [])
    plugin.post_process(call_packet_2, [])

    response_packet_1 = InfoPacket(
        id="resp-a",
        sender_id="weather-tool",
        parent_id=call_packet_1.id,
        chain_id="chain-5",
        content="晴，25度",
        type=PacketType.RESPONSE,
        timestamp=datetime.now(),
    )
    response_packet_1.add_metadata("batch_id", batch_id)
    response_packet_1.add_metadata("tool_name", "weather")
    response_packet_1.add_metadata("tool_call_id", "tool-call-a")

    response_packet_2 = InfoPacket(
        id="resp-b",
        sender_id="news-tool",
        parent_id=call_packet_2.id,
        chain_id="chain-5",
        content="今日出行顺畅",
        type=PacketType.RESPONSE,
        timestamp=datetime.now(),
    )
    response_packet_2.add_metadata("batch_id", batch_id)
    response_packet_2.add_metadata("tool_name", "news")
    response_packet_2.add_metadata("tool_call_id", "tool-call-b")

    interrupt_packet = plugin.pre_process(response_packet_1)
    aggregated_packet = plugin.pre_process(response_packet_2)

    assert interrupt_packet.type == PacketType.INTERRUPT
    assert aggregated_packet.type == PacketType.NORMAL
    assert aggregated_packet.parent_id == origin_packet_id
    assert aggregated_packet.get_metadata("aggregate") == "all"
    assert aggregated_packet.content["mode"] == "all"
    assert len(aggregated_packet.content["results"]) == 2
    assert aggregated_packet.content["results"][0]["tool_name"] == "weather"
    assert aggregated_packet.content["results"][0]["arguments"] == {"city": "Beijing"}
    assert aggregated_packet.content["results"][0]["call_packet_id"] == "call-a"
    assert aggregated_packet.content["results"][0]["response_packet_id"] == "resp-a"


def test_allmodel_completion_callback_executes_outside_internal_lock():
    owner = PacketCollector("owner")
    plugin = AllModelPlugin()
    plugin.attach(owner)

    batch_id = plugin.create_batch_id()
    call_packet = InfoPacket(
        id="call-lock",
        sender_id="assistant",
        parent_id="origin-lock",
        chain_id="chain-lock",
        content={"tool_name": "weather", "arguments": {"city": "Beijing"}},
        type=PacketType.CALL,
        timestamp=datetime.now(),
    )
    call_packet.add_metadata("batch_id", batch_id)
    call_packet.add_metadata("batch_origin_id", "origin-lock")
    call_packet.add_metadata("tool_name", "weather")
    call_packet.add_metadata("tool_call_id", "tool-call-lock")
    plugin.post_process(call_packet, [])

    response_packet = InfoPacket(
        id="resp-lock",
        sender_id="weather-tool",
        parent_id=call_packet.id,
        chain_id="chain-lock",
        content="sunny",
        type=PacketType.RESPONSE,
        timestamp=datetime.now(),
    )
    response_packet.add_metadata("batch_id", batch_id)
    response_packet.add_metadata("tool_name", "weather")
    response_packet.add_metadata("tool_call_id", "tool-call-lock")

    callback_invoked: dict[str, object] = {}

    def completion_callback(complete_batch_id: str, results: list[InfoPacket]) -> None:
        callback_invoked["batch_id"] = complete_batch_id
        callback_invoked["result_count"] = len(results)
        callback_invoked["status_after_complete"] = plugin.get_batch_status(complete_batch_id)

    plugin.register_completion_callback(batch_id, completion_callback)

    holder: dict[str, InfoPacket] = {}

    def run_preprocess() -> None:
        holder["packet"] = plugin.pre_process(response_packet)

    worker = threading.Thread(target=run_preprocess, daemon=True)
    worker.start()
    worker.join(timeout=1.0)

    assert worker.is_alive() is False
    assert holder["packet"].type == PacketType.NORMAL
    assert callback_invoked["batch_id"] == batch_id
    assert callback_invoked["result_count"] == 1
    assert callback_invoked["status_after_complete"] is None


def test_workspace_add_plugin_to_all_clones_plugin_per_processor_and_shares_manager():
    workspace = Workspace("main", db_path=":memory:")
    first = PacketCollector("first")
    second = PacketCollector("second")

    workspace.register(first)
    workspace.add_plugin_to_all(MemoryPlugin(max_history=5))
    workspace.register(second)

    first_memory = first.get_plugins(MemoryPlugin)[0]
    second_memory = second.get_plugins(MemoryPlugin)[0]

    assert first_memory is not second_memory
    assert first_memory.manager is workspace.info_manager
    assert second_memory.manager is workspace.info_manager
    assert workspace.global_plugins == ["MemoryPlugin"]


def test_workspace_binds_existing_memory_plugin_to_shared_manager_on_register():
    local_manager = InfoManager(":memory:")
    processor = PacketCollector("worker")
    processor.add_plugin(MemoryPlugin(manager=local_manager))

    workspace = Workspace("main", db_path=":memory:")
    workspace.register(processor)

    assert processor.get_plugins(MemoryPlugin)[0].manager is workspace.info_manager


def test_workspace_routes_targeted_packets_and_cross_workspace_calls():
    source = Workspace("source", db_path=":memory:")
    target = Workspace("target", db_path=":memory:")
    alpha = PacketCollector("alpha")
    beta = PacketCollector("beta")
    target.register(alpha)
    target.register(beta)

    targeted_packet = InfoPacket(
        id="ws-1",
        sender_id="user",
        parent_id=None,
        chain_id="chain-ws",
        content="hello alpha",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    targeted_packet.add_metadata("target_processor", "alpha")
    target.input(targeted_packet)

    assert wait_until(lambda: len(alpha.packets) == 1)
    assert len(beta.packets) == 0

    source.call_workspace(target, "beta", {"task": "ping"}, chain_id="chain-ws-2")

    assert wait_until(lambda: len(beta.packets) == 1)
    assert beta.packets[0].get_metadata("target_processor") == "beta"
    assert beta.packets[0].get_metadata("source_workspace") == "source"


def test_agent_can_call_other_agents_with_nested_parallel_tools():
    research_tool_calls = []
    budget_tool_calls = []

    @processor(name="weather_tool", description="Get weather for a city")
    def weather_tool(city: str) -> dict:
        research_tool_calls.append(("weather_tool", city))
        return {"city": city, "weather": "sunny", "temperature_c": 24}

    @processor(name="events_tool", description="Get events for a city")
    def events_tool(city: str) -> dict:
        research_tool_calls.append(("events_tool", city))
        return {"city": city, "events": ["art fair", "night market"]}

    @processor(name="hotel_tool", description="Estimate hotel cost")
    def hotel_tool(city: str, nights: int) -> dict:
        budget_tool_calls.append(("hotel_tool", city, nights))
        return {"city": city, "nights": nights, "hotel_cost": 900}

    @processor(name="transport_tool", description="Estimate transport cost")
    def transport_tool(city: str, days: int) -> dict:
        budget_tool_calls.append(("transport_tool", city, days))
        return {"city": city, "days": days, "transport_cost": 280}

    class ResearchLLM(BaseLLM):
        def __init__(self):
            super().__init__(model="research-demo")

        async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
            last_message = messages[-1].content

            if last_message.startswith("{") and '"city"' in last_message and '"budget"' not in last_message:
                return LLMResponse(
                    content="",
                    finish_reason="tool_calls",
                    tool_calls=[
                        ToolCall(id="research-weather", name="weather_tool", arguments={"city": "Shanghai"}),
                        ToolCall(id="research-events", name="events_tool", arguments={"city": "Shanghai"}),
                    ],
                )

            if last_message.startswith("[Parallel Tool Results]"):
                return LLMResponse(
                    content="Research summary: Shanghai will be sunny and there are art fair and night market options.",
                    finish_reason="stop",
                )

            return LLMResponse(content=f"Research echo:{last_message}", finish_reason="stop")

        async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
            response = await self.chat(messages, tools=tools, **kwargs)
            if on_token and response.content:
                on_token(response.content)
            return response

    class BudgetLLM(BaseLLM):
        def __init__(self):
            super().__init__(model="budget-demo")

        async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
            last_message = messages[-1].content

            if last_message.startswith("{") and '"budget"' in last_message:
                return LLMResponse(
                    content="",
                    finish_reason="tool_calls",
                    tool_calls=[
                        ToolCall(id="budget-hotel", name="hotel_tool", arguments={"city": "Shanghai", "nights": 2}),
                        ToolCall(id="budget-transport", name="transport_tool", arguments={"city": "Shanghai", "days": 2}),
                    ],
                )

            if last_message.startswith("[Parallel Tool Results]"):
                return LLMResponse(
                    content="Budget summary: expected lodging and transport total about 1180 RMB, which fits 1800 RMB.",
                    finish_reason="stop",
                )

            return LLMResponse(content=f"Budget echo:{last_message}", finish_reason="stop")

        async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
            response = await self.chat(messages, tools=tools, **kwargs)
            if on_token and response.content:
                on_token(response.content)
            return response

    class PlannerLLM(BaseLLM):
        def __init__(self):
            super().__init__(model="planner-demo")

        async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
            last_message = messages[-1].content

            if last_message == "plan a weekend trip to Shanghai":
                return LLMResponse(
                    content="",
                    finish_reason="tool_calls",
                    tool_calls=[
                        ToolCall(
                            id="planner-research",
                            name="research_agent",
                            arguments={"city": "Shanghai", "days": 2, "interests": ["art", "food"]},
                        ),
                        ToolCall(
                            id="planner-budget",
                            name="budget_agent",
                            arguments={"city": "Shanghai", "days": 2, "nights": 2, "budget": 1800},
                        ),
                    ],
                )

            if last_message.startswith("[Parallel Tool Results]"):
                return LLMResponse(
                    content="Final plan: Shanghai is sunny, events look good, and the trip stays within budget.",
                    finish_reason="stop",
                )

            return LLMResponse(content=f"Planner echo:{last_message}", finish_reason="stop")

        async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
            response = await self.chat(messages, tools=tools, **kwargs)
            if on_token and response.content:
                on_token(response.content)
            return response

    research_agent = Agent(
        "research_agent",
        llm=ResearchLLM(),
        description="Research travel context for a destination.",
        schema={
            "type": "function",
            "function": {
                "name": "research_agent",
                "description": "Research weather and events for a trip.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "city": {"type": "string"},
                        "days": {"type": "integer"},
                        "interests": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["city", "days"],
                },
            },
        },
    )
    research_agent.add_plugin(AllModelPlugin())
    research_agent.register_call_target(weather_tool)
    research_agent.register_call_target(events_tool)

    budget_agent = Agent(
        "budget_agent",
        llm=BudgetLLM(),
        description="Estimate whether a trip fits within a budget.",
        schema={
            "type": "function",
            "function": {
                "name": "budget_agent",
                "description": "Estimate travel costs for a short trip.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "city": {"type": "string"},
                        "days": {"type": "integer"},
                        "nights": {"type": "integer"},
                        "budget": {"type": "integer"},
                    },
                    "required": ["city", "days", "budget"],
                },
            },
        },
    )
    budget_agent.add_plugin(AllModelPlugin())
    budget_agent.register_call_target(hotel_tool)
    budget_agent.register_call_target(transport_tool)

    planner = Agent("planner", llm=PlannerLLM())
    planner.add_plugin(AllModelPlugin())
    planner.register_call_target(research_agent)
    planner.register_call_target(budget_agent)

    sink = PacketCollector("sink")
    planner.to(sink)

    user_packet = InfoPacket(
        id="nested-agent-1",
        sender_id="user",
        parent_id=None,
        chain_id="nested-agent-chain",
        content="plan a weekend trip to Shanghai",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )

    planner.input(user_packet)

    assert wait_until(
        lambda: any(
            packet.type == PacketType.NORMAL
            and packet.content == "Final plan: Shanghai is sunny, events look good, and the trip stays within budget."
            for packet in sink.packets
        )
    )

    assert research_agent.get_schema()["function"]["name"] == "research_agent"
    assert budget_agent.get_schema()["function"]["name"] == "budget_agent"
    assert ("weather_tool", "Shanghai") in research_tool_calls
    assert ("events_tool", "Shanghai") in research_tool_calls
    assert ("hotel_tool", "Shanghai", 2) in budget_tool_calls
    assert ("transport_tool", "Shanghai", 2) in budget_tool_calls
