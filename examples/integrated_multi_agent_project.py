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
    OpenAIAdapter,
    PacketType,
    Processor,
    Workspace,
    load_env_values,
    processor,
)


def load_demo_config(env_path: Path) -> dict:
    return load_env_values(env_path)


def count_normal_packets(sink: "ResultSink") -> int:
    return len([packet for packet in sink.packets if packet.type == PacketType.NORMAL])


def wait_for_next_normal_reply(sink: "ResultSink", previous_count: int, timeout: float = 120.0) -> InfoPacket:
    deadline = time.time() + timeout
    while time.time() < deadline:
        errors = [packet for packet in sink.packets if packet.type == PacketType.ERROR]
        if errors:
            latest = errors[-1]
            raise RuntimeError(f"Integrated demo failed: {latest.content}")

        normal_packets = [packet for packet in sink.packets if packet.type == PacketType.NORMAL]
        if len(normal_packets) > previous_count:
            return normal_packets[-1]

        time.sleep(0.2)

    raise TimeoutError("Timed out waiting for a new normal reply packet.")


class ResultSink(Processor):
    def __init__(self, name: str):
        super().__init__(name)
        self.packets = []

    def core_process(self, packet: InfoPacket):
        self.packets.append(packet)
        return packet


@processor(name="weather_tool", description="Get short travel weather guidance for a city and day count")
def weather_tool(city: str, days: int) -> dict:
    return {
        "city": city,
        "days": days,
        "forecast": "多云到晴，白天 18-24C，夜间稍凉",
        "packing": ["轻薄外套", "舒适步行鞋", "便携雨伞"],
        "best_outdoor_window": "周六下午到傍晚",
    }


@processor(name="events_tool", description="Get local events and neighborhood highlights for a city")
def events_tool(city: str, interests: list) -> dict:
    return {
        "city": city,
        "interests": interests,
        "events": ["西岸艺术展", "安福路咖啡漫游", "城隍庙夜间小吃"],
        "areas": ["西岸", "安福路", "豫园片区"],
    }


@processor(name="hotel_tool", description="Estimate hotel spending for a city trip")
def hotel_tool(city: str, nights: int, budget_tier: str = "medium") -> dict:
    base_price = 380 if budget_tier == "budget" else 520
    return {
        "city": city,
        "nights": nights,
        "budget_tier": budget_tier,
        "estimated_total": base_price * nights,
        "tip": "住在地铁沿线比住热门景点旁更省钱",
    }


@processor(name="transport_tool", description="Estimate local transport spending for a city trip")
def transport_tool(city: str, days: int) -> dict:
    return {
        "city": city,
        "days": days,
        "estimated_total": 160 + days * 40,
        "tip": "优先使用地铁，夜间再少量打车",
    }


@processor(name="food_budget_tool", description="Estimate food spending for a city trip")
def food_budget_tool(city: str, days: int, style: str = "mixed") -> dict:
    daily = 150 if style == "budget" else 220
    return {
        "city": city,
        "days": days,
        "style": style,
        "estimated_total": daily * days,
        "tip": "把一顿正餐换成小吃拼配会更划算",
    }


def build_shared_llm(config: dict) -> OpenAIAdapter:
    llm_config = LLMConfig(
        provider="openai",
        model=config["MODEL_ID"],
        api_key=config["API_KEY"],
        base_url=config["BASE_URL"],
        temperature=0.0,
        max_tokens=900,
    )
    return OpenAIAdapter(
        model=llm_config.model,
        api_key=llm_config.api_key,
        base_url=llm_config.base_url,
        temperature=llm_config.temperature,
        max_tokens=llm_config.max_tokens,
    )


def build_research_agent(llm: OpenAIAdapter) -> Agent:
    agent = Agent(
        "research_agent",
        llm=llm,
        description="Research travel context, weather, local events, and district suggestions for a destination.",
        force_tool_choice_on_first_turn=True,
        schema={
            "type": "function",
            "function": {
                "name": "research_agent",
                "description": "Research the destination and return a concise travel brief.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "city": {"type": "string", "description": "The destination city."},
                        "days": {"type": "integer", "description": "The trip duration in days."},
                        "interests": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "The visitor interests.",
                        },
                    },
                    "required": ["city", "days", "interests"],
                },
            },
        },
        system_prompt=(
            "You are a travel research specialist. "
            "When you receive a structured request with city, days, and interests, your first reply must be tool calls only. "
            "Call weather_tool exactly once and events_tool exactly once. "
            "Do not answer with prose before the tool calls. "
            "After both tool results arrive, write a concise Chinese brief covering weather, useful areas, and what best matches the interests."
        ),
    )
    agent.add_plugin(AllModelPlugin())
    agent.register_call_target(weather_tool)
    agent.register_call_target(events_tool)
    return agent


def build_budget_agent(llm: OpenAIAdapter) -> Agent:
    agent = Agent(
        "budget_agent",
        llm=llm,
        description="Estimate whether a trip fits a user budget and where to save money.",
        force_tool_choice_on_first_turn=True,
        schema={
            "type": "function",
            "function": {
                "name": "budget_agent",
                "description": "Estimate a travel budget and give cost-saving advice.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "city": {"type": "string", "description": "The destination city."},
                        "days": {"type": "integer", "description": "The trip duration in days."},
                        "nights": {"type": "integer", "description": "The hotel nights."},
                        "budget": {"type": "integer", "description": "The total budget in RMB."},
                    },
                    "required": ["city", "days", "nights", "budget"],
                },
            },
        },
        system_prompt=(
            "You are a travel budget specialist. "
            "When you receive city, days, nights, and budget, your first reply must be tool calls only. "
            "Call hotel_tool, transport_tool, and food_budget_tool exactly once each. "
            "Do not answer with prose before those tool calls. "
            "After the tool results arrive, write a concise Chinese budget summary with totals, whether the budget fits, and 1-2 savings suggestions."
        ),
    )
    agent.add_plugin(AllModelPlugin())
    agent.register_call_target(hotel_tool)
    agent.register_call_target(transport_tool)
    agent.register_call_target(food_budget_tool)
    return agent


def build_planner_agent(llm: OpenAIAdapter, result_sink: ResultSink) -> Agent:
    agent = Agent(
        "planner_agent",
        llm=llm,
        force_tool_choice_on_first_turn=True,
        system_prompt=(
            "You are the lead trip planner. "
            "For each user request, first extract city, days, nights, interests, and budget. "
            "For a weekend trip, assume days=2 and nights=2 when not specified. "
            "If the user is modifying the previous plan, recover the missing city, interests, and duration from conversation history. "
            "On each new user request, your first reply must be tool calls only: call research_agent once and budget_agent once. "
            "Do not answer with prose before those tool calls. "
            "After both sub-agent results arrive, write a concise Chinese answer with four short sections: 方案概览, 预算判断, 建议行程, 调整建议."
        ),
    )
    agent.add_plugin(AllModelPlugin())
    agent.register_call_target(build_research_agent(llm))
    agent.register_call_target(build_budget_agent(llm))
    agent.to(result_sink)
    return agent


def send_workspace_request(workspace: Workspace, target_processor: str, chain_id: str, content: str) -> None:
    packet = InfoPacket(
        id=f"user-{int(time.time() * 1000)}",
        sender_id="user",
        parent_id=None,
        chain_id=chain_id,
        content=content,
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    packet.add_metadata("target_processor", target_processor)
    workspace.input(packet)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    config = load_demo_config(root / ".env")

    required_keys = ["API_KEY", "BASE_URL", "MODEL_ID"]
    missing = [key for key in required_keys if not config.get(key)]
    if missing:
        raise RuntimeError(f"Missing required keys in .env: {', '.join(missing)}")

    llm = build_shared_llm(config)
    sink = ResultSink("result_sink")

    workspace = Workspace("travel_studio", db_path=":memory:")
    workspace.add_plugin_to_all(MemoryPlugin(max_history=40))

    planner_agent = build_planner_agent(llm, sink)
    workspace.register(planner_agent)
    workspace.register(sink)

    chain_id = "integrated-demo-chain"

    print("=== Integrated Multi-Agent Project Demo ===")
    print(f"Model: {config['MODEL_ID']}")
    print("Scenario: 多 agent 周末旅行规划，包含 memory、callback、all 聚合和 workspace 路由")

    first_request = "请为我做一个上海周末两日游方案。我喜欢咖啡、艺术展和本地小吃，预算 1800 元以内。"
    previous_normal_count = count_normal_packets(sink)
    send_workspace_request(workspace, "planner_agent", chain_id, first_request)
    first_reply = wait_for_next_normal_reply(sink, previous_normal_count)

    second_request = "在刚才那个上海周末方案基础上，把预算压到 1200 元，并且保留最值得去的内容。"
    time.sleep(1.0)
    previous_normal_count = count_normal_packets(sink)
    send_workspace_request(workspace, "planner_agent", chain_id, second_request)
    second_reply = wait_for_next_normal_reply(sink, previous_normal_count)

    print("\n--- Final Replies ---")
    for index, packet in enumerate([first_reply, second_reply], start=1):
        print(f"[Reply {index}] {packet.content}\n")

    print("--- Stored Trace ---")
    print(format_chain_trace(workspace, chain_id))
