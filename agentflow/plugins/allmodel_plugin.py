from __future__ import annotations

from datetime import datetime
import threading
import time
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from ..id_generator import IDGenerator
from ..packet import InfoPacket, PacketType
from ..plugin import Plugin

if TYPE_CHECKING:
    from ..processor import Processor


class AllModelPlugin(Plugin):
    """
    Aggregate parallel tool results.

    The plugin is intended to be attached on Agent processors. It tracks CALL
    packets that share the same batch id, intercepts RESPONSE/ERROR packets, and
    emits:
    - INTERRUPT packets while a batch is still incomplete
    - one aggregated NORMAL packet when the whole batch has completed
    """

    def __init__(
        self,
        name: Optional[str] = None,
        timeout: float = 30.0,
    ):
        super().__init__(name)
        self.timeout = timeout
        self._pending_calls: Dict[str, Dict[str, Any]] = {}
        self._results: Dict[str, List[InfoPacket]] = {}
        self._completed_results: Dict[str, List[InfoPacket]] = {}
        self._completion_callbacks: Dict[str, Any] = {}
        self._batch_counter = 0
        self._lock = threading.RLock()

    def clone(self) -> "AllModelPlugin":
        return AllModelPlugin(name=self.name, timeout=self.timeout)

    def pre_process(self, packet: InfoPacket) -> InfoPacket:
        if packet.type not in (PacketType.RESPONSE, PacketType.ERROR):
            return packet

        batch_id = packet.get_metadata("batch_id")
        if not batch_id:
            return packet

        callback = None
        callback_results: List[InfoPacket] = []
        aggregated_packet: InfoPacket | None = None

        with self._lock:
            pending = self._pending_calls.get(batch_id)
            if pending is None:
                return packet

            self._results.setdefault(batch_id, []).append(packet)
            pending["received"] += 1

            if pending["received"] < pending["total"]:
                return self._create_interrupt_packet(packet, batch_id, pending)

            aggregated_packet, callback_results = self._finalize_batch(packet, batch_id, pending)
            callback = self._completion_callbacks.pop(batch_id, None)

        # Run callbacks outside the lock to avoid deadlocks when callback code
        # calls back into this plugin's public methods.
        if callback is not None:
            callback(batch_id, callback_results)
        elif self._processor is not None and hasattr(self._processor, "_on_all_complete"):
            self._processor._on_all_complete(batch_id, callback_results)

        return aggregated_packet

    def post_process(self, packet: InfoPacket, output_list: list) -> tuple:
        if packet.type != PacketType.CALL:
            return packet, output_list

        batch_id = packet.get_metadata("batch_id")
        if not batch_id:
            return packet, output_list

        with self._lock:
            if batch_id not in self._pending_calls:
                self._pending_calls[batch_id] = {
                    "total": 0,
                    "received": 0,
                    "start_time": time.time(),
                    "origin_packet_id": packet.get_metadata("batch_origin_id") or packet.parent_id,
                    "calls": {},
                    "call_order": [],
                }
                self._results[batch_id] = []

            pending = self._pending_calls[batch_id]
            pending["total"] += 1

            tool_call_id = packet.get_metadata("tool_call_id")
            if tool_call_id:
                pending["calls"][tool_call_id] = {
                    "tool_name": packet.get_metadata("tool_name"),
                    "arguments": packet.content.get("arguments") if isinstance(packet.content, dict) else None,
                    "call_packet_id": packet.id,
                }
                if tool_call_id not in pending["call_order"]:
                    pending["call_order"].append(tool_call_id)

        return packet, output_list

    def _finalize_batch(
        self,
        last_packet: InfoPacket,
        batch_id: str,
        pending: Dict[str, Any],
    ) -> tuple[InfoPacket, List[InfoPacket]]:
        raw_results = list(self._results.get(batch_id, []))
        calls = pending.get("calls", {})
        call_order = pending.get("call_order", [])
        origin_packet_id = pending.get("origin_packet_id", last_packet.parent_id)

        ordered_results = self._order_results(raw_results, call_order)

        aggregated_results = []
        for result_packet in ordered_results:
            tool_call_id = result_packet.get_metadata("tool_call_id")
            call_record = calls.get(tool_call_id, {})
            aggregated_results.append(
                {
                    "tool_name": call_record.get("tool_name") or result_packet.get_metadata("tool_name"),
                    "arguments": call_record.get("arguments"),
                    "result": result_packet.content,
                    "status": "error" if result_packet.type == PacketType.ERROR else "success",
                    "call_packet_id": call_record.get("call_packet_id"),
                    "response_packet_id": result_packet.id,
                    "tool_call_id": tool_call_id,
                }
            )

        self._completed_results[batch_id] = ordered_results.copy()
        self._pending_calls.pop(batch_id, None)
        self._results.pop(batch_id, None)

        aggregated_packet = InfoPacket(
            id=IDGenerator.generate_packet_id(
                self._processor.sender_id if self._processor else "allmodel",
                PacketType.NORMAL.value,
            ),
            sender_id=self._processor.sender_id if self._processor else "allmodel",
            parent_id=origin_packet_id,
            chain_id=last_packet.chain_id,
            content={
                "mode": "all",
                "batch_id": batch_id,
                "results": aggregated_results,
            },
            type=PacketType.NORMAL,
            timestamp=datetime.now(),
            _metadata={
                "aggregate": "all",
                "batch_id": batch_id,
                "origin_packet_id": origin_packet_id,
                "call_packet_ids": [
                    item.get("call_packet_id") for item in aggregated_results if item.get("call_packet_id")
                ],
                "response_packet_ids": [item["response_packet_id"] for item in aggregated_results],
            },
        )
        return aggregated_packet, ordered_results

    def _order_results(self, results: List[InfoPacket], call_order: List[str]) -> List[InfoPacket]:
        results_by_call: Dict[str, InfoPacket] = {}
        for packet in results:
            tool_call_id = packet.get_metadata("tool_call_id")
            if tool_call_id is not None:
                results_by_call[tool_call_id] = packet

        ordered: List[InfoPacket] = []
        used_ids: set[str] = set()
        for tool_call_id in call_order:
            packet = results_by_call.get(tool_call_id)
            if packet is None:
                continue
            ordered.append(packet)
            used_ids.add(packet.id)

        for packet in results:
            if packet.id not in used_ids:
                ordered.append(packet)
                used_ids.add(packet.id)
        return ordered

    def _create_interrupt_packet(
        self,
        original_packet: InfoPacket,
        batch_id: str,
        pending: Dict[str, Any],
    ) -> InfoPacket:
        received = int(pending.get("received", 0))
        total = int(pending.get("total", 0))
        return InfoPacket(
            id=IDGenerator.generate_packet_id(
                self._processor.sender_id if self._processor else "allmodel",
                PacketType.INTERRUPT.value,
            ),
            sender_id=self._processor.sender_id if self._processor else "allmodel",
            parent_id=original_packet.id,
            chain_id=original_packet.chain_id,
            content={
                "reason": f"{self.name}: waiting for all parallel tool results",
                "batch_id": batch_id,
                "received": received,
                "total": total,
                "pending": max(total - received, 0),
            },
            type=PacketType.INTERRUPT,
            timestamp=datetime.now(),
        )

    def _on_all_complete(self, batch_id: str) -> None:
        # Backward-compatible extension hook.
        _ = batch_id

    def create_batch_id(self) -> str:
        with self._lock:
            self._batch_counter += 1
            return f"batch_{int(time.time() * 1000)}_{self._batch_counter}"

    def register_completion_callback(self, batch_id: str, callback: Any) -> None:
        with self._lock:
            self._completion_callbacks[batch_id] = callback

    def wait_for_batch(self, batch_id: str, timeout: Optional[float] = None) -> List[InfoPacket]:
        timeout_value = timeout or self.timeout
        start_time = time.time()
        while time.time() - start_time < timeout_value:
            with self._lock:
                if batch_id not in self._pending_calls:
                    return self._completed_results.get(batch_id, []).copy()
            time.sleep(0.1)
        raise TimeoutError(f"Batch {batch_id} timed out after {timeout_value} seconds")

    def get_pending_count(self, batch_id: str) -> int:
        with self._lock:
            pending = self._pending_calls.get(batch_id)
            if pending is None:
                return 0
            return int(pending["total"]) - int(pending["received"])

    def get_batch_status(self, batch_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            pending = self._pending_calls.get(batch_id)
            if pending is None:
                return None
            return {
                "total": pending["total"],
                "received": pending["received"],
                "pending": pending["total"] - pending["received"],
                "elapsed_time": time.time() - pending["start_time"],
            }

    def cancel_batch(self, batch_id: str) -> bool:
        with self._lock:
            if batch_id not in self._pending_calls:
                return False
            self._pending_calls.pop(batch_id, None)
            self._results.pop(batch_id, None)
            self._completion_callbacks.pop(batch_id, None)
            return True

    def get_all_pending_batches(self) -> List[str]:
        with self._lock:
            return list(self._pending_calls.keys())
