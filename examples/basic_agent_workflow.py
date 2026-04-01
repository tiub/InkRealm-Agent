from datetime import datetime
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agentflow import Agent, InfoPacket, MemoryPlugin, PacketType, Processor, processor
from agentflow.llm.base import BaseLLM, LLMResponse, ToolCall


@processor(name="calculator", description="Add two integers")
def calculator(a: int, b: int = 0) -> str:
    return str(a + b)


class DemoLLM(BaseLLM):
    def __init__(self):
        super().__init__(model="demo")

    async def chat(self, messages, tools=None, **kwargs):
        last_message = messages[-1].content
        if last_message == "please calculate":
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[ToolCall(id="demo-call-1", name="calculator", arguments={"a": 2, "b": 3})],
            )

        if last_message.startswith("[Tool Result]"):
            return LLMResponse(content="The result is 5.", finish_reason="stop")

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
    agent = Agent("assistant", llm=DemoLLM(), system_prompt="You are a helpful assistant.")
    agent.add_plugin(MemoryPlugin())
    agent.register_call_target(calculator)
    sink = SinkProcessor("sink")
    agent.to(sink)

    packet = InfoPacket(
        id="user-demo-1",
        sender_id="user",
        parent_id=None,
        chain_id="demo-chain-1",
        content="please calculate",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )

    agent.input(packet)
    wait_until(lambda: any(p.type == PacketType.NORMAL and p.content == "The result is 5." for p in sink.packets))

    print("=== Basic Agent Workflow ===")
    for item in sink.packets:
        print(item.type.value, item.content)
