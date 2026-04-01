from datetime import datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agentflow import Agent, AllModelPlugin, BaseLLM, InfoPacket, LLMResponse, MemoryPlugin, PacketType, ToolCall, Workspace
from examples.integrated_multi_agent_project import (
    count_normal_packets,
    ResultSink,
    wait_for_next_normal_reply,
    events_tool,
    food_budget_tool,
    format_trace,
    hotel_tool,
    send_workspace_request,
    transport_tool,
    wait_for_normal_replies,
    weather_tool,
)


class ResearchMockLLM(BaseLLM):
    def __init__(self):
        super().__init__(model="research-mock")

    async def chat(self, messages, tools=None, **kwargs):
        last_message = messages[-1].content
        if last_message.startswith("{") and '"budget"' not in last_message:
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(id="research-weather", name="weather_tool", arguments={"city": "Shanghai", "days": 2}),
                    ToolCall(
                        id="research-events",
                        name="events_tool",
                        arguments={"city": "Shanghai", "interests": ["咖啡", "艺术展", "本地小吃"]},
                    ),
                ],
            )

        if last_message.startswith("[Parallel Tool Results]"):
            return LLMResponse(
                content="调研结论：上海周末天气适合步行，西岸和安福路适合艺术展与咖啡，晚上可安排城隍庙附近的小吃路线。",
                finish_reason="stop",
            )

        return LLMResponse(content=f"research echo: {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs):
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            on_token(response.content)
        return response


class BudgetMockLLM(BaseLLM):
    def __init__(self):
        super().__init__(model="budget-mock")

    async def chat(self, messages, tools=None, **kwargs):
        last_message = messages[-1].content
        if last_message.startswith("{") and '"budget"' in last_message and "1200" not in last_message:
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(id="budget-hotel", name="hotel_tool", arguments={"city": "Shanghai", "nights": 2, "budget_tier": "medium"}),
                    ToolCall(id="budget-transport", name="transport_tool", arguments={"city": "Shanghai", "days": 2}),
                    ToolCall(id="budget-food", name="food_budget_tool", arguments={"city": "Shanghai", "days": 2, "style": "mixed"}),
                ],
            )

        if last_message.startswith("{") and '"budget"' in last_message and "1200" in last_message:
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(id="budget-hotel-tight", name="hotel_tool", arguments={"city": "Shanghai", "nights": 2, "budget_tier": "budget"}),
                    ToolCall(id="budget-transport-tight", name="transport_tool", arguments={"city": "Shanghai", "days": 2}),
                    ToolCall(id="budget-food-tight", name="food_budget_tool", arguments={"city": "Shanghai", "days": 2, "style": "budget"}),
                ],
            )

        if last_message.startswith("[Parallel Tool Results]"):
            if "760" in last_message or "300" in last_message:
                return LLMResponse(
                    content="预算结论：压缩到 1200 元后仍可成行，但建议住地铁沿线经济酒店，并把一顿正餐改成小吃组合。",
                    finish_reason="stop",
                )

            return LLMResponse(
                content="预算结论：1800 元预算可覆盖住宿、交通和餐饮，整体比较从容。",
                finish_reason="stop",
            )

        return LLMResponse(content=f"budget echo: {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs):
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            on_token(response.content)
        return response


class PlannerMockLLM(BaseLLM):
    def __init__(self):
        super().__init__(model="planner-mock")

    async def chat(self, messages, tools=None, **kwargs):
        last_message = messages[-1].content

        if "1800 元以内" in last_message:
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(
                        id="planner-research",
                        name="research_agent",
                        arguments={"city": "Shanghai", "days": 2, "interests": ["咖啡", "艺术展", "本地小吃"]},
                    ),
                    ToolCall(
                        id="planner-budget",
                        name="budget_agent",
                        arguments={"city": "Shanghai", "days": 2, "nights": 2, "budget": 1800},
                    ),
                ],
            )

        if "1200 元" in last_message:
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(
                        id="planner-research-tight",
                        name="research_agent",
                        arguments={"city": "Shanghai", "days": 2, "interests": ["咖啡", "艺术展", "本地小吃"]},
                    ),
                    ToolCall(
                        id="planner-budget-tight",
                        name="budget_agent",
                        arguments={"city": "Shanghai", "days": 2, "nights": 2, "budget": 1200},
                    ),
                ],
            )

        if last_message.startswith("[Parallel Tool Results]"):
            if "1200" in "\n".join(message.content for message in messages):
                return LLMResponse(
                    content=(
                        "概览：1200 元版本仍然可行，但要更聚焦。\n"
                        "预算判断：住宿改经济型后可控，餐饮建议以小吃和咖啡店为主。\n"
                        "建议行程：保留西岸艺术展和安福路咖啡路线，夜间只保留一站核心小吃。\n"
                        "调整建议：减少跨城打车，把住宿放在地铁沿线。"
                    ),
                    finish_reason="stop",
                )

            return LLMResponse(
                content=(
                    "概览：1800 元预算下可以做一个舒适的上海周末方案。\n"
                    "预算判断：住宿、交通、餐饮都能覆盖，还有少量弹性空间。\n"
                    "建议行程：白天去西岸艺术展，下午走安福路咖啡线，晚上安排城隍庙小吃。\n"
                    "调整建议：如果想更轻松，可以把第二天的行程集中在同一区域。"
                ),
                finish_reason="stop",
            )

        return LLMResponse(content=f"planner echo: {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs):
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            on_token(response.content)
        return response


def build_research_agent() -> Agent:
    agent = Agent(
        "research_agent",
        llm=ResearchMockLLM(),
        description="Research travel context, weather, local events, and district suggestions for a destination.",
        schema={
            "type": "function",
            "function": {
                "name": "research_agent",
                "description": "Research the destination and return a concise travel brief.",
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
    agent.add_plugin(AllModelPlugin())
    agent.register_call_target(weather_tool)
    agent.register_call_target(events_tool)
    return agent


def build_budget_agent() -> Agent:
    agent = Agent(
        "budget_agent",
        llm=BudgetMockLLM(),
        description="Estimate whether a trip fits a user's budget and where to save money.",
        schema={
            "type": "function",
            "function": {
                "name": "budget_agent",
                "description": "Estimate a travel budget and give cost-saving advice.",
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
    agent.add_plugin(AllModelPlugin())
    agent.register_call_target(hotel_tool)
    agent.register_call_target(transport_tool)
    agent.register_call_target(food_budget_tool)
    return agent


def build_planner_agent(result_sink: ResultSink) -> Agent:
    planner = Agent("planner_agent", llm=PlannerMockLLM())
    planner.add_plugin(AllModelPlugin())
    planner.register_call_target(build_research_agent())
    planner.register_call_target(build_budget_agent())
    planner.to(result_sink)
    return planner


if __name__ == "__main__":
    sink = ResultSink("result_sink")
    workspace = Workspace("travel_studio_mock", db_path=":memory:")
    workspace.add_plugin_to_all(MemoryPlugin(max_history=40))

    planner_agent = build_planner_agent(sink)
    workspace.register(planner_agent)
    workspace.register(sink)

    chain_id = "integrated-demo-mock-chain"

    print("=== Integrated Multi-Agent Project Mock Demo ===")
    print("Scenario: 离线 mock 版，用于验证多 agent、callback、all、workspace 和链路追踪行为")

    previous_normal_count = count_normal_packets(sink)
    send_workspace_request(
        workspace,
        "planner_agent",
        chain_id,
        "请为我做一个上海周末两日游方案。我喜欢咖啡、艺术展和本地小吃，预算 1800 元以内。",
    )
    first_reply = wait_for_next_normal_reply(sink, previous_normal_count, timeout=10.0)

    print("\n--- Final Replies ---")
    print(f"[Reply 1] {first_reply.content}\n")

    print("--- Stored Trace ---")
    print(format_trace(workspace, chain_id))
