from __future__ import annotations

from typing import Any, Dict, Optional

from agentflow import InfoPacket, PacketType, Processor
from agentflow.plugins.memory_plugin import MemoryPlugin

from ..domain.models import AgentProfile
from ..domain.services import ServiceContainer
from ..domain.workflow import evaluate_stage_gate


def _extract_arguments(packet: InfoPacket) -> Dict[str, Any]:
    content = packet.content if isinstance(packet.content, dict) else {}
    arguments = content.get("arguments")
    if isinstance(arguments, dict):
        return arguments
    return content


def _schema(name: str, description: str, properties: Dict[str, Any], required: Optional[list] = None) -> Dict[str, Any]:
    parameters: Dict[str, Any] = {"type": "object", "properties": properties}
    if required:
        parameters["required"] = required
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": parameters,
        },
    }


def _resolve_acceptance_item_id(packet: InfoPacket, args: Dict[str, Any]) -> str:
    item_id = args.get("item_id") or packet.get_metadata("acceptance_item_id")
    if not item_id:
        raise ValueError("No acceptance_item_id provided or attached to the current discussion.")
    return str(item_id)


def _require_fresh_acceptance_review(packet: InfoPacket) -> None:
    if not bool(packet.get_metadata("acceptance_requires_review_refresh")):
        return
    if bool(packet.get_metadata("acceptance_review_refreshed_for_request")):
        return
    raise ValueError("当前有新的用户反馈，本轮必须先重新调用 review_acceptance_result，再决定是否完结或推进阶段。")


OWNER_GOVERNANCE_CALL_TOOLS = (
    "list_project_agents",
    "ensure_specialist_agent",
    "create_project_agent",
    "invite_agent_to_room",
)


def _sender_matches_agent(sender_id: object, agent_name: str) -> bool:
    if not isinstance(sender_id, str):
        return False
    return sender_id == agent_name or sender_id.startswith(f"{agent_name}_")


def _requester_matches_agent(packet: InfoPacket, agent_name: str) -> bool:
    return _sender_matches_agent(packet.get_metadata("requester"), agent_name)


def _packet_tool_name(packet: InfoPacket) -> str:
    if isinstance(packet.content, dict):
        tool_name = packet.content.get("tool_name")
        if isinstance(tool_name, str) and tool_name.strip():
            return tool_name.strip()
    tool_name = packet.get_metadata("tool_name")
    if isinstance(tool_name, str):
        return tool_name.strip()
    return ""


def _collect_owner_governance_signals(
    processor: Processor,
    services: ServiceContainer,
    project_id: str,
    profile: AgentProfile,
) -> dict[str, Any] | None:
    if profile.kind != "owner":
        return None

    packets: list[InfoPacket] = []
    memory_plugins = processor.get_plugins(MemoryPlugin)
    if memory_plugins:
        packets = memory_plugins[0].manager.query()

    tool_calls = {tool_name: 0 for tool_name in OWNER_GOVERNANCE_CALL_TOOLS}
    negative_outcomes = {
        "review_rejected": 0,
        "stage_advance_blocked": 0,
        "rollback_received_total": 0,
        "rollback_received_open": 0,
    }
    relevant_packet_count = 0

    for history_packet in packets:
        packet_matches_owner = _sender_matches_agent(history_packet.sender_id, profile.name) or _requester_matches_agent(
            history_packet,
            profile.name,
        )
        if packet_matches_owner:
            relevant_packet_count += 1

        tool_name = _packet_tool_name(history_packet)
        if (
            history_packet.type == PacketType.CALL
            and _sender_matches_agent(history_packet.sender_id, profile.name)
            and tool_name in tool_calls
        ):
            tool_calls[tool_name] += 1

        if (
            history_packet.type == PacketType.RESPONSE
            and _requester_matches_agent(history_packet, profile.name)
            and isinstance(history_packet.content, dict)
        ):
            if tool_name == "review_acceptance_result" and "review_passed" in history_packet.content:
                if not bool(history_packet.content.get("review_passed")):
                    negative_outcomes["review_rejected"] += 1
            elif tool_name == "advance_story_stage" and "allowed" in history_packet.content:
                if not bool(history_packet.content.get("allowed")):
                    negative_outcomes["stage_advance_blocked"] += 1

    target_room_stages = sorted(
        {
            room.stage
            for room in services.room_service.list_rooms(project_id)
            if room.owner_agent_id == profile.agent_id
        }
    )
    rollback_requests = services.rollback_request_service.list_project_requests(project_id, include_archived=True)
    received_rollbacks = [
        request
        for request in rollback_requests
        if request.target_room_stage in target_room_stages
    ]
    negative_outcomes["rollback_received_total"] = len(received_rollbacks)
    negative_outcomes["rollback_received_open"] = len(
        [request for request in received_rollbacks if request.status == "open"]
    )

    return {
        "source": "runtime_history",
        "target_agent_name": profile.name,
        "target_room_stages": target_room_stages,
        "packet_scan_count": len(packets),
        "relevant_packet_count": relevant_packet_count,
        "tool_calls": tool_calls,
        "negative_outcomes": negative_outcomes,
    }


class PublishCanonProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "publish_canon"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Create a proposed canon entry for the current novel project.",
            {
                "category": {"type": "string", "description": "Canon category, such as world, faction, character, or rule."},
                "title": {"type": "string", "description": "Short canon title."},
                "content": {"type": "string", "description": "Full canon proposal content."},
            },
            required=["category", "title", "content"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        entry = self.services.canon_service.publish_entry(
            project_id=self.project_id,
            category=str(args["category"]),
            title=str(args["title"]),
            content=str(args["content"]),
            source_chain_id=packet.chain_id,
            source_packet_id=packet.id,
        )
        return packet.create_child(
            sender_id=self.sender_id,
            content=entry.to_dict(),
            packet_type=PacketType.RESPONSE,
        )


class QueryCanonProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "query_canon"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Query canon entries for the current novel project.",
            {
                "status": {"type": "string", "description": "Optional status filter, such as proposed or approved."},
                "category": {"type": "string", "description": "Optional category filter."},
                "limit": {"type": "integer", "description": "Maximum number of canon entries to return."},
            },
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        entries = self.services.canon_service.query_entries(
            project_id=self.project_id,
            status=args.get("status"),
            category=args.get("category"),
            limit=int(args.get("limit", 20)),
        )
        return packet.create_child(
            sender_id=self.sender_id,
            content={"entries": [entry.to_dict() for entry in entries]},
            packet_type=PacketType.RESPONSE,
        )


class ApproveCanonProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "approve_canon"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(self.name, "Approve all currently proposed canon entries.", {})

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        approved_count = self.services.canon_service.approve_all(project_id=self.project_id)
        return packet.create_child(
            sender_id=self.sender_id,
            content={"approved_count": approved_count},
            packet_type=PacketType.RESPONSE,
        )


class SaveArtifactProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "save_artifact"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Save a generated artifact such as an outline, chapter brief, or chapter draft.",
            {
                "kind": {"type": "string", "description": "Artifact kind."},
                "title": {"type": "string", "description": "Artifact title."},
                "content": {"type": "string", "description": "Artifact content."},
                "chapter_number": {"type": "integer", "description": "Optional chapter number when saving chapter artifacts."},
                "chapter_title": {"type": "string", "description": "Optional normalized chapter title."},
                "volume_number": {"type": "integer", "description": "Optional volume number. Defaults to 1."},
                "room_stage": {"type": "string", "description": "Optional room stage where this artifact was created."},
            },
            required=["kind", "title", "content"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        resolved_volume_number = 1 if args.get("volume_number") is None else int(args["volume_number"])
        artifact = self.services.artifact_service.save_artifact(
            project_id=self.project_id,
            kind=str(args["kind"]),
            title=str(args["title"]),
            content=str(args["content"]),
            source_chain_id=packet.chain_id,
            created_by=self.sender_id,
            source_packet_id=packet.id,
            chapter_number=int(args["chapter_number"]) if args.get("chapter_number") is not None else None,
            volume_number=resolved_volume_number,
            room_stage=str(args["room_stage"]) if args.get("room_stage") else None,
            metadata={
                "chapter_number": args.get("chapter_number"),
                "chapter_title": args.get("chapter_title"),
                "volume_number": resolved_volume_number,
                "room_stage": args.get("room_stage"),
            },
        )
        chapter_number = args.get("chapter_number")
        volume_number = resolved_volume_number
        if chapter_number is not None:
            chapter_number = int(chapter_number)
        chapter_record = self.services.chapter_sequence_service.record_artifact(
            project_id=self.project_id,
            artifact=artifact,
            chapter_number=chapter_number,
            chapter_title=str(args.get("chapter_title") or ""),
            volume_number=volume_number,
        )
        payload = artifact.to_dict()
        payload["chapter"] = chapter_record.to_dict() if chapter_record else None
        return packet.create_child(
            sender_id=self.sender_id,
            content=payload,
            packet_type=PacketType.RESPONSE,
        )


class SaveAcceptanceResultProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "save_acceptance_result"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Save a structured result for the current acceptance item.",
            {
                "item_id": {"type": "string", "description": "Optional acceptance item id. Defaults to the current discussion item."},
                "result_type": {"type": "string", "description": "Result type such as note, canon, artifact, chapter, or draft."},
                "title": {"type": "string", "description": "Result title."},
                "summary": {"type": "string", "description": "Short summary of the final result."},
                "content": {"type": "string", "description": "Full structured result content."},
                "linked_canon_id": {"type": "string", "description": "Optional linked canon id."},
                "linked_artifact_id": {"type": "string", "description": "Optional linked artifact id."},
                "linked_chapter_id": {"type": "string", "description": "Optional linked chapter id."},
            },
            required=["result_type", "summary", "content"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        item_id = _resolve_acceptance_item_id(packet, args)
        result = self.services.acceptance_checklist_service.save_result(
            item_id=item_id,
            result_type=str(args["result_type"]),
            title=str(args.get("title") or ""),
            summary=str(args["summary"]),
            content=str(args["content"]),
            linked_canon_id=str(args["linked_canon_id"]) if args.get("linked_canon_id") else None,
            linked_artifact_id=str(args["linked_artifact_id"]) if args.get("linked_artifact_id") else None,
            linked_chapter_id=str(args["linked_chapter_id"]) if args.get("linked_chapter_id") else None,
            source_chain_id=packet.chain_id,
            source_packet_id=packet.id,
        )
        return packet.create_child(
            sender_id=self.sender_id,
            content=result.to_dict(),
            packet_type=PacketType.RESPONSE,
        )


class ReviewAcceptanceResultProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "review_acceptance_result"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Review the latest result of the current acceptance item and record a structured score.",
            {
                "item_id": {"type": "string", "description": "Optional acceptance item id. Defaults to the current discussion item."},
                "review_score": {"type": "integer", "description": "Structured score from 0 to 100."},
                "review_passed": {"type": "boolean", "description": "Whether this result satisfies the acceptance criteria."},
                "review_reason": {"type": "string", "description": "Main review reason."},
                "review_gaps": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional remaining gaps or follow-up fixes.",
                },
            },
            required=["review_score", "review_passed", "review_reason"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        item_id = _resolve_acceptance_item_id(packet, args)
        result = self.services.acceptance_checklist_service.review_result(
            item_id,
            review_score=int(args["review_score"]),
            review_passed=bool(args["review_passed"]),
            review_reason=str(args["review_reason"]),
            review_gaps=[str(item) for item in (args.get("review_gaps") or []) if str(item).strip()],
        )
        response = packet.create_child(
            sender_id=self.sender_id,
            content=result.to_dict(),
            packet_type=PacketType.RESPONSE,
        )
        response.add_metadata("acceptance_review_refreshed_for_request", True)
        response.add_metadata("acceptance_review_refreshed_item_id", item_id)
        return response


class CompleteAcceptanceItemProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "complete_acceptance_item"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Complete the current acceptance item after a passing review.",
            {
                "item_id": {"type": "string", "description": "Optional acceptance item id. Defaults to the current discussion item."},
            },
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        _require_fresh_acceptance_review(packet)
        item_id = _resolve_acceptance_item_id(packet, args)
        item = self.services.acceptance_checklist_service.complete_item(item_id)
        payload = item.to_dict()
        resolved_rollback, active_room_stage = self.services.rollback_request_service.resolve_from_completed_target_item(item.item_id)
        if resolved_rollback is not None:
            payload["resolved_rollback_id"] = resolved_rollback.rollback_id
            payload["resolved_rollback"] = resolved_rollback.to_dict()
        if active_room_stage:
            payload["active_room_stage"] = active_room_stage
        return packet.create_child(
            sender_id=self.sender_id,
            content=payload,
            packet_type=PacketType.RESPONSE,
        )


class CreateRollbackRequestProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "create_rollback_request"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Create a structured rollback request when a downstream room needs to send work back upstream.",
            {
                "source_room_stage": {"type": "string", "description": "The downstream room stage discovering the gap."},
                "target_room_stage": {"type": "string", "description": "The upstream room stage that must fix it."},
                "severity": {"type": "string", "description": "soft or hard. Hard blocks downstream progression."},
                "reason": {"type": "string", "description": "Why the rollback is needed."},
                "expected_fix": {"type": "string", "description": "What the upstream room should fill in or clarify."},
                "source_acceptance_item_id": {
                    "type": "string",
                    "description": "Optional source acceptance item id. Defaults to the current discussion item when available.",
                },
                "target_acceptance_item_id": {
                    "type": "string",
                    "description": "Optional existing target acceptance item to reuse instead of creating a new rollback item.",
                },
                "source_chain_id": {"type": "string", "description": "Optional source chain id. Defaults to the current chain."},
                "source_packet_id": {"type": "string", "description": "Optional source packet id. Defaults to the current packet."},
            },
            required=["source_room_stage", "target_room_stage", "severity", "reason"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        request = self.services.rollback_request_service.create_request(
            project_id=self.project_id,
            source_room_stage=str(args["source_room_stage"]),
            target_room_stage=str(args["target_room_stage"]),
            severity=str(args["severity"]),
            reason=str(args["reason"]),
            expected_fix=str(args.get("expected_fix") or ""),
            source_acceptance_item_id=(
                str(args["source_acceptance_item_id"])
                if args.get("source_acceptance_item_id")
                else str(packet.get_metadata("acceptance_item_id"))
                if packet.get_metadata("acceptance_item_id")
                else None
            ),
            target_acceptance_item_id=str(args["target_acceptance_item_id"]) if args.get("target_acceptance_item_id") else None,
            source_chain_id=str(args["source_chain_id"]) if args.get("source_chain_id") else packet.chain_id,
            source_packet_id=str(args["source_packet_id"]) if args.get("source_packet_id") else packet.id,
        )
        payload = request.to_dict()
        if request.severity == "hard":
            payload["active_room_stage"] = request.target_room_stage
        return packet.create_child(
            sender_id=self.sender_id,
            content=payload,
            packet_type=PacketType.RESPONSE,
        )


class ResolveRollbackRequestProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "resolve_rollback_request"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Resolve an existing rollback request after the upstream fix is accepted.",
            {
                "rollback_id": {"type": "string", "description": "Rollback request id."},
                "resolution_note": {"type": "string", "description": "Optional resolution summary."},
            },
            required=["rollback_id"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        request = self.services.rollback_request_service.resolve_request(
            str(args["rollback_id"]),
            resolution_note=str(args.get("resolution_note") or ""),
        )
        payload = request.to_dict()
        payload["active_room_stage"] = self.services.rollback_request_service.focus_room_stage(self.project_id) or request.source_room_stage
        return packet.create_child(
            sender_id=self.sender_id,
            content=payload,
            packet_type=PacketType.RESPONSE,
        )


class UpsertCharacterProfileProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "upsert_character_profile"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Create or update a structured character profile for the current novel project.",
            {
                "name": {"type": "string", "description": "Character name."},
                "role": {"type": "string", "description": "Character role, such as protagonist, mentor, ruler, or rival."},
                "summary": {"type": "string", "description": "Structured summary of the character's current position and importance."},
                "status": {"type": "string", "description": "Character status, such as active, hidden, deceased, or uncertain."},
            },
            required=["name", "role", "summary"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        character = self.services.character_registry_service.upsert_character(
            project_id=self.project_id,
            name=str(args["name"]),
            role=str(args["role"]),
            summary=str(args["summary"]),
            status=str(args.get("status", "active")),
        )
        return packet.create_child(
            sender_id=self.sender_id,
            content=character.to_dict(),
            packet_type=PacketType.RESPONSE,
        )


class QueryCharacterProfilesProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "query_character_profiles"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(self.name, "List structured character profiles for the current novel project.", {})

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        characters = self.services.character_registry_service.list_project_characters(self.project_id)
        return packet.create_child(
            sender_id=self.sender_id,
            content={"characters": [character.to_dict() for character in characters]},
            packet_type=PacketType.RESPONSE,
        )


class PublishForeshadowProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "publish_foreshadow"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Create a structured foreshadow entry so later chapters can track and pay it off.",
            {
                "title": {"type": "string", "description": "Short foreshadow title."},
                "setup": {"type": "string", "description": "What is being planted now."},
                "payoff_target": {"type": "string", "description": "Where or when this foreshadow should pay off."},
                "source_chapter_id": {"type": "string", "description": "Optional chapter id where the foreshadow is planted."},
                "status": {"type": "string", "description": "Usually open, paid_off, or revised."},
            },
            required=["title", "setup", "payoff_target"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        entry = self.services.foreshadow_service.create_foreshadow(
            project_id=self.project_id,
            title=str(args["title"]),
            setup=str(args["setup"]),
            payoff_target=str(args["payoff_target"]),
            source_chapter_id=str(args["source_chapter_id"]) if args.get("source_chapter_id") else None,
            status=str(args.get("status", "open")),
        )
        return packet.create_child(
            sender_id=self.sender_id,
            content=entry.to_dict(),
            packet_type=PacketType.RESPONSE,
        )


class QueryForeshadowsProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "query_foreshadows"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "List foreshadow entries for the current project.",
            {
                "status": {"type": "string", "description": "Optional status filter, such as open or paid_off."},
            },
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        entries = self.services.foreshadow_service.list_project_foreshadows(
            self.project_id,
            status=str(args["status"]) if args.get("status") else None,
        )
        return packet.create_child(
            sender_id=self.sender_id,
            content={"foreshadows": [entry.to_dict() for entry in entries]},
            packet_type=PacketType.RESPONSE,
        )


class ResolveForeshadowProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "resolve_foreshadow"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Mark an existing foreshadow as paid off, revised, or otherwise resolved.",
            {
                "foreshadow_id": {"type": "string", "description": "The foreshadow id to update."},
                "status": {"type": "string", "description": "New foreshadow status, usually paid_off or revised."},
                "source_chapter_id": {"type": "string", "description": "Optional source chapter id for this update."},
                "note": {"type": "string", "description": "Optional note describing how the foreshadow was handled."},
            },
            required=["foreshadow_id"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        entry = self.services.foreshadow_service.resolve_foreshadow(
            foreshadow_id=str(args["foreshadow_id"]),
            status=str(args.get("status", "paid_off")),
            source_chapter_id=str(args["source_chapter_id"]) if args.get("source_chapter_id") else None,
            metadata={"note": str(args["note"])} if args.get("note") else None,
        )
        return packet.create_child(
            sender_id=self.sender_id,
            content=entry.to_dict() if entry else {"foreshadow": None},
            packet_type=PacketType.RESPONSE,
        )


class LoadLatestArtifactProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "load_latest_artifact"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Load the latest saved artifact for a given kind.",
            {
                "kind": {"type": "string", "description": "Artifact kind to load."},
                "chapter_number": {"type": "integer", "description": "Optional chapter number scope."},
                "volume_number": {"type": "integer", "description": "Optional volume number scope."},
            },
            required=["kind"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        artifact = self.services.artifact_service.load_latest_artifact(
            project_id=self.project_id,
            kind=str(args["kind"]),
            chapter_number=int(args["chapter_number"]) if args.get("chapter_number") is not None else None,
            volume_number=int(args["volume_number"]) if args.get("volume_number") is not None else None,
        )
        return packet.create_child(
            sender_id=self.sender_id,
            content=artifact.to_dict() if artifact else {"artifact": None},
            packet_type=PacketType.RESPONSE,
        )


class SummarizeProjectStateProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "summarize_project_state"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(self.name, "Summarize the current project state.", {})

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        summary = self.services.summarize_project_state(project_id=self.project_id)
        return packet.create_child(
            sender_id=self.sender_id,
            content=summary,
            packet_type=PacketType.RESPONSE,
        )


class ReviewStoryStateProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "review_story_state"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(self.name, "Review long-form story state and return concrete continuity guidance.", {})

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        summary = self.services.summarize_project_state(project_id=self.project_id)
        consistency = dict(summary.get("consistency", {}))
        warnings = list(consistency.get("warnings", []))
        recommendations = []
        if summary["canon"]["approved"] == 0:
            recommendations.append("先确认核心设定，再继续大纲和章节推进。")
        elif not any(artifact["kind"] == "outline" for artifact in summary["artifacts"]):
            recommendations.append("先补正式大纲，避免章节推进失去结构。")
        elif consistency.get("open_foreshadows", 0) > 0:
            recommendations.append("下一章优先处理未回收伏笔，避免悬念堆积。")
        else:
            recommendations.append("可以继续推进下一章，并同步维护角色档案。")

        return packet.create_child(
            sender_id=self.sender_id,
            content={
                "summary": summary,
                "warnings": warnings,
                "recommendations": recommendations,
            },
            packet_type=PacketType.RESPONSE,
        )


class AdvanceStoryStageProcessor(Processor):
    STAGE_ORDER = ["stage1_world", "stage2_outline", "stage3_director"]

    def __init__(self, services: ServiceContainer, project_id: str, name: str = "advance_story_stage"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Mark the current discussion as sufficiently complete and advance the story workflow to the next room stage.",
            {
                "current_stage": {"type": "string", "description": "Current room stage, such as stage1_world."},
                "target_stage": {"type": "string", "description": "Optional explicit target room stage."},
                "reason": {"type": "string", "description": "Why the current stage is complete enough to hand off."},
                "quality_score": {"type": "integer", "description": "Required quality score for the current stage review."},
                "quality_reason": {"type": "string", "description": "Required explanation for the current quality score."},
            },
            required=["current_stage", "reason", "quality_score", "quality_reason"],
        )

    def _default_target_stage(self, current_stage: str) -> str:
        try:
            index = self.STAGE_ORDER.index(current_stage)
        except ValueError:
            return current_stage
        if index >= len(self.STAGE_ORDER) - 1:
            return current_stage
        return self.STAGE_ORDER[index + 1]

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        current_stage = str(args["current_stage"])
        target_stage = str(args.get("target_stage") or self._default_target_stage(current_stage))
        reason = str(args["reason"]).strip()
        quality_score = int(args.get("quality_score", 0))
        quality_reason = str(args.get("quality_reason", "")).strip()
        _require_fresh_acceptance_review(packet)

        rooms = {room.stage: room for room in self.services.room_service.list_rooms(self.project_id)}
        canon_entries = self.services.canon_service.query_entries(project_id=self.project_id, limit=200)
        approved_canon = len([entry for entry in canon_entries if entry.status == "approved"])
        artifacts = self.services.artifact_service.list_project_artifacts(self.project_id)
        chapters = self.services.chapter_sequence_service.list_project_chapters(self.project_id)
        persisted = self.services.workflow_state_service.get(self.project_id)
        custom_required_items = {}
        if persisted is not None:
            custom_required_items = persisted.metadata.get("custom_required_items") or {}

        stage_gate = evaluate_stage_gate(
            current_stage=current_stage,
            approved_canon=approved_canon,
            artifacts=artifacts,
            chapters=chapters,
            custom_required_items=custom_required_items,
            quality_score=quality_score,
            quality_reason=quality_reason,
        )
        checks = list(stage_gate["checks"])
        current_acceptance_item = self.services.acceptance_checklist_service.current_item_for_room(
            self.project_id,
            current_stage,
        )
        acceptance_open = current_acceptance_item is not None
        checks.append(
            {
                "key": "acceptance.current_item_completed",
                "label": "当前验收项",
                "passed": not acceptance_open,
                "category": "acceptance",
                "reason": (
                    "当前频道没有未完结验收项，可进入下一阶段。"
                    if not acceptance_open
                    else f"当前频道仍有未完结验收项：{current_acceptance_item.title}"
                ),
                "expected": "completed",
                "actual": current_acceptance_item.status if acceptance_open else "completed",
                "action": current_stage,
            }
        )

        if target_stage not in rooms:
            checks.append(
                {
                    "key": "target_room_exists",
                    "label": "目标频道",
                    "passed": False,
                    "category": "target",
                    "reason": f"Target room stage does not exist: {target_stage}",
                    "expected": target_stage,
                    "actual": None,
                    "action": current_stage,
                }
            )
        else:
            checks.append(
                {
                    "key": "target_room_exists",
                    "label": "目标频道",
                    "passed": True,
                    "category": "target",
                    "reason": f"Target room stage exists: {target_stage}",
                    "expected": target_stage,
                    "actual": target_stage,
                    "action": current_stage,
                }
            )

        room_exists = target_stage in rooms
        allowed = bool(stage_gate["allowed"]) and room_exists and not acceptance_open

        return packet.create_child(
            sender_id=self.sender_id,
            content={
                "allowed": allowed,
                "from_stage": current_stage,
                "to_stage": target_stage if allowed else current_stage,
                "reason": reason,
                "checks": checks,
                "artifacts": sorted({artifact.kind for artifact in artifacts}),
                "rules_passed": bool(stage_gate["rules_passed"]) and room_exists,
                "quality_passed": stage_gate["quality_passed"],
                "threshold": stage_gate["threshold"],
                "missing_items": list(stage_gate["missing_items"]),
                "quality_score": quality_score,
                "quality_reason": quality_reason,
            },
            packet_type=PacketType.RESPONSE,
        )


class ListProjectAgentsProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "list_project_agents"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "List existing agents in the current project so the room owner can decide whether to reuse or create one.",
            {
                "kind": {"type": "string", "description": "Optional kind filter, such as owner or specialist."},
            },
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        agents = self.services.agent_registry_service.list_project_agents(self.project_id)
        kind = args.get("kind")
        if kind:
            agents = [agent for agent in agents if agent.kind == str(kind)]
        return packet.create_child(
            sender_id=self.sender_id,
            content={"agents": [agent.to_dict() for agent in agents]},
            packet_type=PacketType.RESPONSE,
        )


class CreateProjectAgentProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "create_project_agent"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Create a new specialist agent for the current project. Use this when no existing specialist fits the task.",
            {
                "name": {"type": "string", "description": "Internal name for the agent, such as history_strategist."},
                "label": {"type": "string", "description": "User-facing display label."},
                "description": {"type": "string", "description": "What this agent is responsible for."},
                "system_prompt": {"type": "string", "description": "Optional detailed instruction for the specialist."},
                "kind": {"type": "string", "description": "Usually specialist. Owner is allowed but uncommon."},
                "room_stage": {"type": "string", "description": "Optional room stage to invite the new agent into immediately."},
            },
            required=["name", "label", "description"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        agent, created = self.services.agent_registry_service.get_or_create_agent(
            project_id=self.project_id,
            name=str(args["name"]),
            label=str(args["label"]),
            description=str(args["description"]),
            kind=str(args.get("kind", "specialist")),
            system_prompt=str(args["system_prompt"]) if args.get("system_prompt") else None,
        )
        room_stage = args.get("room_stage")
        invited = None
        if room_stage:
            invite_result = self.services.room_service.invite_agent(self.project_id, str(room_stage), agent.agent_id)
            invited = {
                "agent": invite_result.agent.to_dict(),
                "room_stage": str(room_stage),
                "invited": invite_result.added,
                "already_member": invite_result.already_member,
            }
        return packet.create_child(
            sender_id=self.sender_id,
            content={
                "agent": agent.to_dict(),
                "created": created,
                "invited_room": invited,
                "note": (
                    "The requested agent already existed, so the tool reused it. It can still be mentioned in the current turn."
                    if not created
                    else "The new agent is registered now. It can be mentioned in the current turn, and the next turn will also pick it up reliably."
                ),
            },
            packet_type=PacketType.RESPONSE,
        )


class InviteAgentToRoomProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "invite_agent_to_room"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Invite an existing project agent into a room so it can join the current discussion.",
            {
                "room_stage": {"type": "string", "description": "Target room stage, such as stage1_world or a custom room stage."},
                "agent_id": {"type": "string", "description": "Project agent id."},
                "agent_name": {"type": "string", "description": "Project agent logical name, such as history_strategist_agent."},
                "role": {"type": "string", "description": "Membership role. Defaults to member."},
            },
            required=["room_stage"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        agent_id = args.get("agent_id")
        if not agent_id and args.get("agent_name"):
            agent = self.services.agent_registry_service.get_agent_by_name(self.project_id, str(args["agent_name"]))
            if agent is None:
                raise ValueError(f"Unknown agent_name for project: {args['agent_name']}")
            agent_id = agent.agent_id
        if not agent_id:
            raise ValueError("invite_agent_to_room requires agent_id or agent_name.")

        invite_result = self.services.room_service.invite_agent(
            project_id=self.project_id,
            stage=str(args["room_stage"]),
            agent_id=str(agent_id),
            role=str(args.get("role", "member")),
        )
        return packet.create_child(
            sender_id=self.sender_id,
            content={
                "agent": invite_result.agent.to_dict(),
                "room_stage": str(args["room_stage"]),
                "invited": invite_result.added,
                "already_member": invite_result.already_member,
            },
            packet_type=PacketType.RESPONSE,
        )


class ListProjectRoomsProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "list_project_rooms"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(self.name, "List the rooms and channels in the current project.", {})

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        rooms = self.services.room_service.list_rooms(self.project_id)
        return packet.create_child(
            sender_id=self.sender_id,
            content={"rooms": [room.to_dict() for room in rooms]},
            packet_type=PacketType.RESPONSE,
        )


class EnsureSpecialistAgentProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "ensure_specialist_agent"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Estimate task complexity, then create and invite specialist agents when the current room needs them.",
            {
                "room_stage": {"type": "string", "description": "Target room stage."},
                "request": {"type": "string", "description": "The actual task request or discussion prompt."},
                "expected_output_chars": {"type": "integer", "description": "Estimated size of the expected output."},
                "force": {"type": "boolean", "description": "Force staffing even if complexity is below threshold."},
            },
            required=["room_stage", "request"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        project = self.services.project_service.get_project(self.project_id)
        result = self.services.agent_registry_service.ensure_specialists_for_request(
            project=project,
            project_id=self.project_id,
            room_stage=str(args["room_stage"]),
            request=str(args["request"]),
            room_service=self.services.room_service,
            expected_output_chars=int(args["expected_output_chars"]) if args.get("expected_output_chars") else None,
            force=bool(args.get("force", False)),
        )
        return packet.create_child(
            sender_id=self.sender_id,
            content=result,
            packet_type=PacketType.RESPONSE,
        )


class ReviewProjectAgentProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "review_project_agent"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Review a project agent and update its quality score.",
            {
                "agent_id": {"type": "string", "description": "Project agent id."},
                "agent_name": {"type": "string", "description": "Project agent logical name."},
                "score": {"type": "integer", "description": "Score from 0 to 100."},
                "strengths": {"type": "string", "description": "What this agent did well."},
                "weaknesses": {"type": "string", "description": "What this agent did poorly."},
                "recommendations": {"type": "string", "description": "Concrete optimization guidance."},
            },
            required=["score", "strengths", "weaknesses", "recommendations"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        agent_id = args.get("agent_id")
        if not agent_id and args.get("agent_name"):
            target_profile = self.services.agent_registry_service.get_agent_by_name(self.project_id, str(args["agent_name"]))
            if target_profile is None:
                raise ValueError(f"Unknown agent_name for project: {args['agent_name']}")
            agent_id = target_profile.agent_id
        if not agent_id:
            raise ValueError("review_project_agent requires agent_id or agent_name.")
        target_profile = self.services.agent_registry_service.get_agent(str(agent_id))
        evaluation_metadata = None
        if target_profile is not None:
            governance_signals = _collect_owner_governance_signals(
                self,
                self.services,
                self.project_id,
                target_profile,
            )
            if governance_signals is not None:
                evaluation_metadata = {"governance_signals": governance_signals}
        evaluation = self.services.agent_evaluation_service.review_agent(
            project_id=self.project_id,
            agent_id=str(agent_id),
            score=int(args["score"]),
            strengths=str(args["strengths"]),
            weaknesses=str(args["weaknesses"]),
            recommendations=str(args["recommendations"]),
            evaluator_agent_id=packet.sender_id,
            metadata=evaluation_metadata,
        )
        profile = self.services.agent_registry_service.get_agent(str(agent_id))
        return packet.create_child(
            sender_id=self.sender_id,
            content={
                "evaluation": evaluation.to_dict(),
                "agent": profile.to_dict() if profile else None,
            },
            packet_type=PacketType.RESPONSE,
        )


class OptimizeProjectAgentProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "optimize_project_agent"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Optimize a project agent based on its latest evaluation.",
            {
                "agent_id": {"type": "string", "description": "Project agent id."},
                "agent_name": {"type": "string", "description": "Project agent logical name."},
                "extra_guidance": {"type": "string", "description": "Optional extra instruction for the optimizer."},
            },
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        agent_id = args.get("agent_id")
        if not agent_id and args.get("agent_name"):
            target_profile = self.services.agent_registry_service.get_agent_by_name(self.project_id, str(args["agent_name"]))
            if target_profile is None:
                raise ValueError(f"Unknown agent_name for project: {args['agent_name']}")
            agent_id = target_profile.agent_id
        if not agent_id:
            raise ValueError("optimize_project_agent requires agent_id or agent_name.")
        target_profile = self.services.agent_registry_service.get_agent(str(agent_id))
        governance_signals = None
        if target_profile is not None:
            governance_signals = _collect_owner_governance_signals(
                self,
                self.services,
                self.project_id,
                target_profile,
            )
        profile = self.services.agent_evaluation_service.optimize_agent(
            project_id=self.project_id,
            agent_id=str(agent_id),
            extra_guidance=str(args.get("extra_guidance", "")),
            governance_signals=governance_signals,
        )
        return packet.create_child(
            sender_id=self.sender_id,
            content={"agent": profile.to_dict() if profile else None},
            packet_type=PacketType.RESPONSE,
        )
