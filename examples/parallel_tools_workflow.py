from datetime import datetime
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agentflow import Agent, AllModelPlugin, InfoPacket, PacketType, Processor, processor
from agentflow.llm.base import BaseLLM, LLMResponse, ToolCall


@processor(name="weather", description="Get simple weather data")
def weather(city: str) -> str:
    return f"{city}: sunny, 25C"


@processor(name="events", description="Get simple weekend events")
def events(city: str) -> str:
    return f"{city}: art fair and night market"


class ParallelDemoLLM(BaseLLM):
    def __init__(self):
        super().__init__(model="parallel-demo")

    async def chat(self, messages, tools=None, **kwargs):
        last_message = messages[-1].content

        if last_message == "plan my weekend in Shanghai":
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(id="parallel-call-1", name="weather", arguments={"city": "Shanghai"}),
                    ToolCall(id="parallel-call-2", name="events", arguments={"city": "Shanghai"}),
                ],
            )

        if last_message.startswith("[Parallel Tool Results]"):
            return LLMResponse(
                content="Shanghai looks great this weekend: sunny weather plus an art fair and night market.",
                finish_reason="stop",
            )

        return LLMResponse(content=f"Echo: {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs):
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            on_token(response.content)
        return response


class SinkProcessor(Processor):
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


if __name__ == "__main__":
    agent = Agent("assistant", llm=ParallelDemoLLM())
    agent.add_plugin(AllModelPlugin())
    agent.register_call_target(weather)
    agent.register_call_target(events)
    sink = SinkProcessor("sink")
    agent.to(sink)

    packet = InfoPacket(
        id="parallel-demo-1",
        sender_id="user",
        parent_id=None,
        chain_id="parallel-demo-chain",
        content="plan my weekend in Shanghai",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )

    agent.input(packet)
    wait_until(lambda: any(
        p.type == PacketType.NORMAL and isinstance(p.content, str) and "Shanghai looks great this weekend" in p.content
        for p in sink.packets
    ))

    print("=== Parallel Tools Workflow ===")
    for item in sink.packets:
        print(item.type.value, item.content)
