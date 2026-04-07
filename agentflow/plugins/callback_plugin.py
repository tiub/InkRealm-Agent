from typing import Optional, TYPE_CHECKING, Dict, Any, List, Tuple
import threading
from ..plugin import Plugin
from ..packet import InfoPacket, PacketType
from ..id_generator import IDGenerator
from datetime import datetime

if TYPE_CHECKING:
    from ..processor import Processor


class CallbackPlugin(Plugin):
    """
    回流插件：将 processor 返回的结果回流到调用者 agent
    
    工作流程：
    1. 在 pre_process 中记录 chain 的头包（第一个包）
    2. 在 post_process 中将返回的包转为头包的子包
    3. 如果头包是 call 包，则子包设为 response 类型
    4. 通过修改 output_list 将包回流到 requester（从 packet metadata 获取）
    """
    
    def __init__(self, name: Optional[str] = None):
        super().__init__(name)
        self._chain_heads: Dict[str, Dict[str, Any]] = {}
        self._call_heads: Dict[str, Dict[str, Any]] = {}
        self._requesters: Dict[str, 'Processor'] = {}
        self._lock = threading.RLock()

    def clone(self) -> 'CallbackPlugin':
        cloned = CallbackPlugin(name=self.name)
        cloned._requesters = self._requesters.copy()
        return cloned
    
    def set_callback_target(self, target: 'Processor') -> 'CallbackPlugin':
        with self._lock:
            self._requesters[target.sender_id] = target
        return self

    def pre_process(self, packet: InfoPacket) -> InfoPacket:
        with self._lock:
            if packet.type == PacketType.CALL:
                call_info = {
                    'head_packet': packet,
                    'is_call': True,
                    'requester': packet.get_metadata('requester')
                }
                self._call_heads[packet.id] = call_info
                self._chain_heads[packet.chain_id] = call_info
            elif packet.parent_id and packet.parent_id in self._call_heads:
                self._call_heads[packet.id] = self._call_heads[packet.parent_id]
            elif packet.chain_id not in self._chain_heads:
                self._chain_heads[packet.chain_id] = {
                    'head_packet': packet,
                    'is_call': False,
                    'requester': packet.get_metadata('requester')
                }
        return packet
    
    def post_process(
        self, 
        packet: InfoPacket, 
        output_list: List['Processor']
    ) -> Tuple[InfoPacket, List['Processor']]:
        if packet.type == PacketType.CALL:
            return packet, output_list
        
        with self._lock:
            chain_info = None
            if packet.parent_id and packet.parent_id in self._call_heads:
                chain_info = self._call_heads[packet.parent_id]
            elif packet.chain_id in self._chain_heads:
                chain_info = self._chain_heads[packet.chain_id]

        if not chain_info:
            return packet, output_list
        
        head_packet = chain_info['head_packet']
        is_call_chain = chain_info['is_call']
        requester_id = chain_info.get('requester')
        
        if is_call_chain:
            response_packet = self._create_callback_child(packet, head_packet)
            with self._lock:
                if requester_id:
                    requester = self._requesters.get(requester_id)
                    callback_targets = [requester] if requester is not None else []
                else:
                    callback_targets = list(self._requesters.values())

            for callback_target in callback_targets:
                if callback_target not in output_list:
                    output_list = output_list + [callback_target]
            
            return response_packet, output_list
        else:
            child_packet = self._create_normal_child(packet, head_packet)
            return child_packet, output_list
    
    def _create_callback_child(
        self, 
        packet: InfoPacket,
        call_packet: InfoPacket
    ) -> InfoPacket:
        response_metadata = self._propagate_child_metadata(call_packet.metadata)
        packet_type = PacketType.ERROR if packet.type == PacketType.ERROR else PacketType.RESPONSE
        return InfoPacket(
            id=IDGenerator.generate_packet_id(packet.sender_id, packet_type.value),
            sender_id=packet.sender_id,
            parent_id=call_packet.id,
            chain_id=packet.chain_id,
            content=packet.content,
            type=packet_type,
            timestamp=datetime.now(),
            _metadata=response_metadata
        )
    
    def _create_normal_child(
        self,
        packet: InfoPacket,
        head_packet: InfoPacket
    ) -> InfoPacket:
        child_metadata = self._propagate_child_metadata(head_packet.metadata)
        return InfoPacket(
            id=IDGenerator.generate_packet_id(packet.sender_id, packet.type.value),
            sender_id=packet.sender_id,
            parent_id=head_packet.id,
            chain_id=packet.chain_id,
            content=packet.content,
            type=packet.type,
            timestamp=datetime.now(),
            _metadata=child_metadata
        )

    def _propagate_child_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        # display_content only exists to preserve the original visible user text
        # for request packets whose raw content carries hidden room context.
        # Child assistant packets must render their own real content.
        return {
            key: value
            for key, value in metadata.items()
            if key != "display_content"
        }
    
    def clear_chain(self, chain_id: str) -> None:
        with self._lock:
            if chain_id in self._chain_heads:
                del self._chain_heads[chain_id]

            call_ids_to_remove = [
                call_id for call_id, info in self._call_heads.items()
                if info['head_packet'].chain_id == chain_id
            ]
            for call_id in call_ids_to_remove:
                del self._call_heads[call_id]
