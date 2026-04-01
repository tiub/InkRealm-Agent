from datetime import datetime
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agentflow import InfoPacket, MemoryPlugin, PacketType, Processor, Workspace


class SinkProcessor(Processor):
    def __init__(self, name: str):
        super().__init__(name)
        self.packets = []

    def core_process(self, packet: InfoPacket):
        self.packets.append(packet)
        return packet


if __name__ == "__main__":
    source = Workspace("source", db_path=":memory:")
    target = Workspace("target", db_path=":memory:")
    target.add_plugin_to_all(MemoryPlugin())

    inbox = SinkProcessor("inbox")
    target.register(inbox)

    direct_packet = InfoPacket(
        id="workspace-demo-1",
        sender_id="user",
        parent_id=None,
        chain_id="workspace-demo-chain",
        content="hello inbox",
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    direct_packet.add_metadata("target_processor", "inbox")
    target.input(direct_packet)

    source.call_workspace(target, "inbox", {"task": "sync"})

    time.sleep(0.5)
    print(f"Received packets: {len(inbox.packets)}")
    for packet in inbox.packets:
        print(packet.id, packet.content, packet.metadata)
