from datetime import datetime
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agentflow import Agent, InfoPacket, MemoryPlugin, PacketType, Processor
from agentflow.llm.base import BaseLLM, LLMResponse


class MemoryDemoLLM(BaseLLM):
    def __init__(self):
        super().__init__(model="memory-demo")

    async def chat(self, messages, tools=None, **kwargs):
        last_message = messages[-1].content

        if last_message == "my name is Alice":
            return LLMResponse(content="Nice to meet you, Alice.", finish_reason="stop")

        if last_message == "what's my name?":
            seen_name = any("my name is Alice" in message.content for message in messages[:-1])
            if seen_name:
                return LLMResponse(content="Your name is Alice.", finish_reason="stop")
            return LLMResponse(content="I don't know your name yet.", finish_reason="stop")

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
    agent = Agent("assistant", llm=MemoryDemoLLM())
    agent.add_plugin(MemoryPlugin())
    sink = SinkProcessor("sink")
    agent.to(sink)

    chain_id = "memory-demo-chain"

    first_packet = InfoPacket(
        id="memory-demo-1",
        sender_id="user",
        parent_id=None,
        chain_id=chain_id,
        content="my name is Alice",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    agent.input(first_packet)
    wait_until(lambda: any(p.content == "Nice to meet you, Alice." for p in sink.packets))

    second_packet = InfoPacket(
        id="memory-demo-2",
        sender_id="user",
        parent_id=None,
        chain_id=chain_id,
        content="what's my name?",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    agent.input(second_packet)
    wait_until(lambda: any(p.content == "Your name is Alice." for p in sink.packets))

    print("=== Memory Conversation Demo ===")
    for item in sink.packets:
        print(item.type.value, item.content)
