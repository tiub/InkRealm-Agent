from __future__ import annotations


from typing import Any, Dict, Optional

from agentflow import InfoPacket, PacketType, Processor
from agentflow.plugins.memory_plugin import MemoryPlugin

from ..domain.content_network import (
    CONTENT_DOCUMENT_TYPES,
    CONTENT_DOCUMENT_FAMILIES,
    CONTENT_RELATION_TYPES,
    CONTENT_SCOPE_DIMENSIONS,
    CONTENT_BLOCK_TYPES,
)
from ..domain.models import AgentProfile
from ..domain.review_policy import read_review_policy
from ..domain.services import ServiceContainer
from ..domain.workflow import WorkflowState, evaluate_stage_gate

CANON_CATEGORY_ENUM = [
    "world",
    "rule",
    "faction",
    "character",
    "location",
    "history",
    "artifact",
    "theme",
    "other",
]
CANON_STATUS_ENUM = ["proposed", "approved"]
ARTIFACT_KIND_ENUM = [
    "outline",
    "chapter_plan",
    "director_notes",
    "chapter_brief",
    "chapter_script",
    "chapter_draft",
]
ROOM_STAGE_ENUM = ["stage1_world", "stage2_outline", "stage3_director"]
RESULT_TYPE_ENUM = ["note", "canon", "artifact", "chapter", "draft", "decision", "review"]
ROLLBACK_SEVERITY_ENUM = ["soft", "hard"]
CHARACTER_STATUS_ENUM = ["active", "hidden", "deceased", "uncertain"]
FORESHADOW_STATUS_ENUM = ["open", "paid_off", "revised"]
PROJECT_AGENT_KIND_ENUM = ["owner", "specialist"]
CONTENT_DOCUMENT_FAMILY_ENUM = [
    "entity_doc",
    "state_doc",
    "production_doc",
    "consensus_doc",
]
CONTENT_DOCUMENT_TYPE_ENUM = sorted(CONTENT_DOCUMENT_TYPES)
CONTENT_SCOPE_DIMENSION_ENUM = sorted(CONTENT_SCOPE_DIMENSIONS)
CONTENT_RELATION_TYPE_ENUM = sorted(CONTENT_RELATION_TYPES)
CONTENT_BLOCK_TYPE_ENUM = sorted(CONTENT_BLOCK_TYPES)
CONTENT_QUERY_TARGET_TYPE_ENUM = ["document", "block", "chapter", "artifact", "channel_post", "canon"]
ENTITY_DOC_TYPE_ENUM = [
    "character_profile",
    "faction_profile",
    "culture_profile",
    "history_profile",
    "geography_profile",
    "location_profile",
    "rule_profile",
    "organization_profile",
    "item_profile",
]
PRODUCTION_DOC_TYPE_ENUM = [
    "outline",
    "chapter_plan",
    "director_notes",
    "chapter_brief",
    "chapter_script",
    "chapter_draft",
]
CONSENSUS_DOC_TYPE_ENUM = [
    "shared_decision",
    "shared_constraint",
    "shared_reference",
]
STATE_SHEET_CHECKPOINT_ENUM = ["chapter_open", "chapter_close", "time_slice", "geo_slice"]


def _extract_arguments(packet: InfoPacket) -> Dict[str, Any]:
    content = packet.content if isinstance(packet.content, dict) else {}
    arguments = content.get("arguments")
    if isinstance(arguments, dict):
        return arguments
    return content


def _validate_required(args: Dict[str, Any], field: str, valid_values: list[str] | None = None) -> None:
    if field not in args or args[field] is None or (isinstance(args[field], str) and args[field].strip() == ""):
        msg = f"Missing required field '{field}'."
        if valid_values:
            msg += f" Must be one of: {', '.join(valid_values)}."
        raise ValueError(msg)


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


def _request_source(packet: InfoPacket) -> str:
    source = packet.get_metadata("review_request_source") or packet.get_metadata("request_source")
    if isinstance(source, str) and source.strip():
        return source.strip()
    sender_id = str(packet.sender_id)
    if sender_id.startswith("acceptance_reviewer_agent"):
        return "acceptance_reviewer_agent"
    return sender_id or "unknown"


def _acceptance_review_error_payload(
    *,
    packet: InfoPacket,
    item_id: str,
    error: str,
    error_code: str,
    error_stage: str = "review_acceptance_result_precheck",
    room_stage: str | None = None,
    latest_result_id: str | None = None,
    action_hint: str = "save_acceptance_result_first",
) -> dict[str, Any]:
    return {
        "error": error,
        "message": error,
        "error_code": error_code,
        "error_stage": error_stage,
        "tool_name": "review_acceptance_result",
        "acceptance_item_id": item_id,
        "room_stage": room_stage,
        "latest_result_id": latest_result_id,
        "chain_id": packet.chain_id,
        "request_source": _request_source(packet),
        "action_hint": action_hint,
        "original_id": packet.id,
    }


def _require_fresh_acceptance_review(packet: InfoPacket) -> None:
    if not bool(packet.get_metadata("acceptance_requires_review_refresh")):
        return
    if bool(packet.get_metadata("acceptance_review_refreshed_for_request")):
        return
    raise ValueError("当前有新的用户反馈，本轮必须先重新调用 review_acceptance_result，再决定是否完结或推进阶段。")


def _project_review_policy(services: ServiceContainer, project_id: str) -> dict[str, str]:
    persisted = services.workflow_state_service.get(project_id)
    return read_review_policy(persisted.metadata if persisted is not None else None)


OWNER_GOVERNANCE_CALL_TOOLS = (
    "list_project_agents",
    "ensure_specialist_agent",
    "create_project_agent",
    "invite_agent_to_room",
)


def _normalize_scope_filters(args: Dict[str, Any]) -> Dict[str, str]:
    filters: Dict[str, str] = {}
    for dimension in CONTENT_SCOPE_DIMENSION_ENUM:
        value = str(args.get(dimension) or "").strip()
        if value:
            filters[dimension] = value
    return filters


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
                "category": {
                    "type": "string",
                    "description": "Canon category, such as world, faction, character, or rule.",
                    "enum": CANON_CATEGORY_ENUM,
                },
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
        self.services.content_network_service.mark_project_dirty(self.project_id)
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
                "status": {
                    "type": "string",
                    "description": "Optional status filter, such as proposed or approved.",
                    "enum": CANON_STATUS_ENUM,
                },
                "category": {
                    "type": "string",
                    "description": "Optional category filter.",
                    "enum": CANON_CATEGORY_ENUM,
                },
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
        self.services.content_network_service.mark_project_dirty(self.project_id)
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
                "kind": {"type": "string", "description": "Artifact kind (必填)。必须指定产物类型：outline=大纲, chapter_plan=章节计划, director_notes=导演笔记, chapter_brief=章节brief, chapter_script=剧本稿, chapter_draft=小说正文。", "enum": ARTIFACT_KIND_ENUM},
                "title": {"type": "string", "description": "Artifact title."},
                "content": {"type": "string", "description": "Artifact content."},
                "chapter_number": {"type": "integer", "description": "Optional chapter number when saving chapter artifacts."},
                "chapter_title": {"type": "string", "description": "Optional normalized chapter title."},
                "volume_number": {"type": "integer", "description": "Optional volume number. Defaults to 1."},
                "room_stage": {
                    "type": "string",
                    "description": "Optional room stage where this artifact was created.",
                    "enum": ROOM_STAGE_ENUM,
                },
            },
            required=["kind", "title", "content"],
        )

    def _infer_kind_from_room_stage(self, room_stage: str | None) -> str | None:
        if not room_stage:
            return None
        mapping = {
            "stage1_world": "outline",
            "stage2_outline": "chapter_plan",
            "stage3_director": "director_notes",
        }
        return mapping.get(room_stage)

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = dict(_extract_arguments(packet))
        if not args.get("kind") or not str(args["kind"]).strip():
            room_stage = str(args.get("room_stage") or "").strip() or str(packet.get_metadata("room_stage") or "").strip() or None
            inferred = self._infer_kind_from_room_stage(room_stage)
            if inferred is not None:
                args["kind"] = inferred
        _validate_required(args, "kind", ARTIFACT_KIND_ENUM)
        _validate_required(args, "title")
        _validate_required(args, "content")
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
        self.services.content_network_service.mark_project_dirty(self.project_id)

        room_stage = str(args["room_stage"]) if args.get("room_stage") else None
        provenance_entries = []
        if room_stage:
            try:
                provenance_entries = self.services.provenance_service.auto_create_provenance(
                    artifact_id=artifact.artifact_id,
                    project_id=self.project_id,
                    room_stage=room_stage,
                )
            except Exception:
                provenance_entries = []

        payload = artifact.to_dict()
        payload["chapter"] = chapter_record.to_dict() if chapter_record else None
        payload["provenance"] = [p.to_dict() for p in provenance_entries]
        return packet.create_child(
            sender_id=self.sender_id,
            content=payload,
            packet_type=PacketType.RESPONSE,
        )


class SaveEntityDocProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "save_entity_doc"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "写入稳定实体档案，适合角色、势力、地理、规则等长期设定。",
            {
                "document_id": {"type": "string", "description": "可选。已有文档 ID，提供后会追加新版本。"},
                "doc_type": {"type": "string", "description": "实体文档类型。", "enum": ENTITY_DOC_TYPE_ENUM},
                "title": {"type": "string", "description": "文档标题。"},
                "raw_content": {"type": "string", "description": "文档正文；如果 blocks 已提供可留空。"},
                "status": {"type": "string", "description": "文档状态，默认 active。"},
                "scopes": {"type": "array", "description": "可选作用域列表。", "items": {"type": "object"}},
                "relations": {"type": "array", "description": "可选关系边列表。", "items": {"type": "object"}},
                "blocks": {"type": "array", "description": "可选结构化内容块列表。", "items": {"type": "object"}},
            },
            required=["doc_type", "title"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        _validate_required(args, "doc_type", ENTITY_DOC_TYPE_ENUM)
        _validate_required(args, "title")
        payload = self.services.content_network_service.save_entity_doc(
            self.project_id,
            doc_type=str(args["doc_type"]),
            title=str(args["title"]),
            raw_content=str(args.get("raw_content") or ""),
            created_by=self.sender_id,
            document_id=str(args["document_id"]) if args.get("document_id") else None,
            status=str(args.get("status") or "active"),
            scopes=list(args.get("scopes") or []),
            relations=list(args.get("relations") or []),
            blocks=list(args.get("blocks") or []),
        )
        return packet.create_child(sender_id=self.sender_id, content=payload, packet_type=PacketType.RESPONSE)


class SaveStateSheetProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "save_state_sheet"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "写入某个章节、时间切片或地点切片下的状态集合文档。",
            {
                "document_id": {"type": "string", "description": "可选。已有文档 ID，提供后会追加新版本。"},
                "title": {"type": "string", "description": "状态文档标题。"},
                "sheet_kind": {"type": "string", "description": "这张状态表的用途，例如 chapter_open、chapter_close、battlefield、travel。"},
                "checkpoint": {
                    "type": "string",
                    "description": "状态快照检查点。",
                    "enum": STATE_SHEET_CHECKPOINT_ENUM,
                },
                "raw_content": {"type": "string", "description": "可选整体说明。"},
                "status": {"type": "string", "description": "文档状态，默认 active。"},
                "scopes": {"type": "array", "description": "可选作用域列表。", "items": {"type": "object"}},
                "relations": {"type": "array", "description": "可选关系边列表。", "items": {"type": "object"}},
                "blocks": {"type": "array", "description": "状态块列表。", "items": {"type": "object"}},
            },
            required=["title", "sheet_kind", "blocks"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        _validate_required(args, "title")
        _validate_required(args, "sheet_kind")
        payload = self.services.content_network_service.save_state_sheet(
            self.project_id,
            title=str(args["title"]),
            sheet_kind=str(args["sheet_kind"]),
            checkpoint=str(args.get("checkpoint") or "time_slice"),
            raw_content=str(args.get("raw_content") or ""),
            created_by=self.sender_id,
            document_id=str(args["document_id"]) if args.get("document_id") else None,
            status=str(args.get("status") or "active"),
            scopes=list(args.get("scopes") or []),
            relations=list(args.get("relations") or []),
            blocks=list(args.get("blocks") or []),
        )
        return packet.create_child(sender_id=self.sender_id, content=payload, packet_type=PacketType.RESPONSE)


class SaveProductionDocProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "save_production_doc"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "写入创作产物文档，例如大纲、细纲、导演笔记、剧本稿和小说正文。",
            {
                "document_id": {"type": "string", "description": "可选。已有文档 ID，提供后会追加新版本。"},
                "doc_type": {"type": "string", "description": "产物文档类型。", "enum": PRODUCTION_DOC_TYPE_ENUM},
                "title": {"type": "string", "description": "文档标题。"},
                "raw_content": {"type": "string", "description": "文档正文；如果 blocks 已提供可留空。"},
                "status": {"type": "string", "description": "文档状态，默认 active。"},
                "scopes": {"type": "array", "description": "可选作用域列表。", "items": {"type": "object"}},
                "relations": {"type": "array", "description": "可选关系边列表。", "items": {"type": "object"}},
                "blocks": {"type": "array", "description": "可选结构化内容块列表。", "items": {"type": "object"}},
            },
            required=["doc_type", "title"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        _validate_required(args, "doc_type", PRODUCTION_DOC_TYPE_ENUM)
        _validate_required(args, "title")
        payload = self.services.content_network_service.save_production_doc(
            self.project_id,
            doc_type=str(args["doc_type"]),
            title=str(args["title"]),
            raw_content=str(args.get("raw_content") or ""),
            created_by=self.sender_id,
            document_id=str(args["document_id"]) if args.get("document_id") else None,
            status=str(args.get("status") or "active"),
            scopes=list(args.get("scopes") or []),
            relations=list(args.get("relations") or []),
            blocks=list(args.get("blocks") or []),
        )
        return packet.create_child(sender_id=self.sender_id, content=payload, packet_type=PacketType.RESPONSE)


class PublishConsensusDocProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "publish_consensus_doc"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "发布可全局复用的稳定结论文档，例如共享决策、共享约束、共享参考。",
            {
                "document_id": {"type": "string", "description": "可选。已有文档 ID，提供后会追加新版本。"},
                "doc_type": {"type": "string", "description": "共识文档类型。", "enum": CONSENSUS_DOC_TYPE_ENUM},
                "title": {"type": "string", "description": "文档标题。"},
                "raw_content": {"type": "string", "description": "文档正文；如果 blocks 已提供可留空。"},
                "status": {"type": "string", "description": "文档状态，默认 active。"},
                "scopes": {"type": "array", "description": "可选作用域列表。", "items": {"type": "object"}},
                "relations": {"type": "array", "description": "可选关系边列表。", "items": {"type": "object"}},
                "blocks": {"type": "array", "description": "可选结构化内容块列表。", "items": {"type": "object"}},
            },
            required=["doc_type", "title"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        _validate_required(args, "doc_type", CONSENSUS_DOC_TYPE_ENUM)
        _validate_required(args, "title")
        payload = self.services.content_network_service.publish_consensus_doc(
            self.project_id,
            doc_type=str(args["doc_type"]),
            title=str(args["title"]),
            raw_content=str(args.get("raw_content") or ""),
            created_by=self.sender_id,
            document_id=str(args["document_id"]) if args.get("document_id") else None,
            status=str(args.get("status") or "active"),
            scopes=list(args.get("scopes") or []),
            relations=list(args.get("relations") or []),
            blocks=list(args.get("blocks") or []),
        )
        return packet.create_child(sender_id=self.sender_id, content=payload, packet_type=PacketType.RESPONSE)


class QueryContentDocumentsProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "query_content_documents"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "按文档家族、类型和作用域筛选内容网络文档。",
            {
                "family": {"type": "string", "description": "可选文档家族。", "enum": CONTENT_DOCUMENT_FAMILY_ENUM},
                "doc_type": {"type": "string", "description": "可选文档类型。", "enum": CONTENT_DOCUMENT_TYPE_ENUM},
                "status": {"type": "string", "description": "可选文档状态过滤。"},
                "title_query": {"type": "string", "description": "可选标题或正文关键词。"},
                "hierarchy_scope": {"type": "string", "description": "可选层级作用域，例如 chapter / scene。"},
                "workflow_scope": {"type": "string", "description": "可选工作流作用域，例如 outline / prose。"},
                "chapter_scope": {"type": "string", "description": "可选章节作用域，例如章节号或章节 ID。"},
                "story_time_scope": {"type": "string", "description": "可选故事时间作用域。"},
                "geo_scope": {"type": "string", "description": "可选地点作用域。"},
                "entity_scope": {"type": "string", "description": "可选实体作用域。"},
                "limit": {"type": "integer", "description": "返回文档数量上限。"},
            },
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        payload = self.services.content_network_service.list_project_documents(
            self.project_id,
            family=str(args["family"]) if args.get("family") else None,
            doc_type=str(args["doc_type"]) if args.get("doc_type") else None,
            status=str(args["status"]) if args.get("status") else None,
            title_query=str(args["title_query"]) if args.get("title_query") else None,
            scope_filters=_normalize_scope_filters(args),
            limit=int(args["limit"]) if args.get("limit") is not None else None,
        )
        return packet.create_child(
            sender_id=self.sender_id,
            content={"documents": payload},
            packet_type=PacketType.RESPONSE,
        )


class ReadContentDocumentProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "read_content_document"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "读取单份内容文档及其当前版本、内容块、作用域和关系。",
            {
                "document_id": {"type": "string", "description": "要读取的文档 ID。"},
            },
            required=["document_id"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        payload = self.services.content_network_service.read_document(self.project_id, str(args["document_id"]))
        return packet.create_child(
            sender_id=self.sender_id,
            content=payload or {"document": None},
            packet_type=PacketType.RESPONSE,
        )


class QueryRelatedContentProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "query_related_content"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "查询某个文档、块或外部目标相连的内容关系网络。",
            {
                "target_type": {"type": "string", "description": "起点目标类型。", "enum": CONTENT_QUERY_TARGET_TYPE_ENUM},
                "target_id": {"type": "string", "description": "起点目标 ID。"},
                "relation_type": {"type": "string", "description": "可选关系类型过滤。", "enum": CONTENT_RELATION_TYPE_ENUM},
            },
            required=["target_type", "target_id"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        payload = self.services.content_network_service.query_related_content(
            self.project_id,
            target_type=str(args["target_type"]),
            target_id=str(args["target_id"]),
            relation_type=str(args["relation_type"]) if args.get("relation_type") else None,
        )
        return packet.create_child(sender_id=self.sender_id, content=payload, packet_type=PacketType.RESPONSE)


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
                "result_type": {
                    "type": "string",
                    "description": "Result type such as note, canon, artifact, chapter, or draft.",
                    "enum": RESULT_TYPE_ENUM,
                },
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
        _validate_required(args, "result_type", RESULT_TYPE_ENUM)
        _validate_required(args, "summary")
        _validate_required(args, "content")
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
        item = self.services.acceptance_checklist_service.get_item(item_id)
        if item is None:
            raise ValueError(
                _acceptance_review_error_payload(
                    packet=packet,
                    item_id=item_id,
                    error=f"Unknown acceptance item: {item_id}",
                    error_code="ACCEPTANCE_ITEM_NOT_FOUND",
                    room_stage=None,
                    latest_result_id=None,
                    action_hint="check_acceptance_item_id",
                )
            )
        latest_result_id = item.latest_result_id
        latest_result = self.services.acceptance_checklist_service.results.get(latest_result_id) if latest_result_id else None
        if not latest_result_id or latest_result is None:
            raise ValueError(
                _acceptance_review_error_payload(
                    packet=packet,
                    item_id=item_id,
                    error=f"Acceptance item has no result to review: {item_id}",
                    error_code="ACCEPTANCE_RESULT_MISSING",
                    room_stage=item.room_stage,
                    latest_result_id=latest_result_id,
                    action_hint="save_acceptance_result_first",
                )
            )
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


class ReviewRoomStageProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "review_room_stage"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Review the current room stage as a whole after all discussion items are completed, and record a room-level handoff review.",
            {
                "room_stage": {
                    "type": "string",
                    "description": "Room stage to review.",
                    "enum": ROOM_STAGE_ENUM,
                },
                "review_score": {"type": "integer", "description": "Structured score from 0 to 100."},
                "review_passed": {"type": "boolean", "description": "Whether this room is ready to hand off."},
                "review_reason": {"type": "string", "description": "Main review reason."},
                "review_gaps": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional remaining room-level gaps before handoff.",
                },
            },
            required=["room_stage", "review_score", "review_passed", "review_reason"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        room_stage = str(args["room_stage"])
        basis = self.services.acceptance_checklist_service.build_room_review_basis(self.project_id, room_stage)
        if not basis["reviewable"]:
            raise ValueError("Current room still has unfinished discussion items and cannot enter room-level review.")

        review_score = int(args["review_score"])
        review_passed = bool(args["review_passed"])
        review_reason = str(args["review_reason"] or "").strip()
        review_gaps = [str(item).strip() for item in (args.get("review_gaps") or []) if str(item).strip()]

        persisted = self.services.workflow_state_service.get(self.project_id)
        active_room_stage = persisted.active_room_stage if persisted is not None else room_stage
        metadata = dict(persisted.metadata) if persisted is not None else {}
        raw_reviews = metadata.get("room_stage_reviews")
        room_stage_reviews = (
            {str(stage): dict(payload) for stage, payload in raw_reviews.items() if isinstance(payload, dict)}
            if isinstance(raw_reviews, dict)
            else {}
        )
        room_stage_reviews[room_stage] = {
            "quality_score": review_score,
            "quality_reason": review_reason,
            "allowed": review_passed,
            "missing_items": list(review_gaps),
            "review_score": review_score,
            "review_passed": review_passed,
            "review_reason": review_reason,
            "review_gaps": list(review_gaps),
            "checked_at": packet.timestamp.isoformat(),
            "review_source": "acceptance_reviewer_agent",
            "review_granularity": "per_room",
            "basis_signature": basis["signature"],
        }
        metadata["room_stage_reviews"] = room_stage_reviews
        workflow = WorkflowState(
            stage=persisted.current_stage if persisted is not None else room_stage,
            approved_canon=0,
            proposed_canon=0,
            artifacts=[],
            recommended_action="",
            next_chapter_number=1,
        )
        self.services.workflow_state_service.upsert(
            self.project_id,
            workflow,
            active_room_stage=active_room_stage,
            metadata=metadata,
        )
        self.services.compute_room_workflows(self.project_id)
        payload = dict(room_stage_reviews[room_stage])
        payload["room_stage"] = room_stage
        payload["basis"] = basis
        return packet.create_child(
            sender_id=self.sender_id,
            content=payload,
            packet_type=PacketType.RESPONSE,
        )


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
        require_passing_review = _project_review_policy(self.services, self.project_id).get("granularity") != "per_room"
        if require_passing_review:
            _require_fresh_acceptance_review(packet)
        item_id = _resolve_acceptance_item_id(packet, args)
        item = self.services.acceptance_checklist_service.complete_item(
            item_id,
            require_passing_review=require_passing_review,
        )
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
                "source_room_stage": {
                    "type": "string",
                    "description": "The downstream room stage discovering the gap.",
                    "enum": ROOM_STAGE_ENUM,
                },
                "target_room_stage": {
                    "type": "string",
                    "description": "The upstream room stage that must fix it.",
                    "enum": ROOM_STAGE_ENUM,
                },
                "severity": {
                    "type": "string",
                    "description": "soft or hard. Hard blocks downstream progression.",
                    "enum": ROLLBACK_SEVERITY_ENUM,
                },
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
                "status": {
                    "type": "string",
                    "description": "Character status, such as active, hidden, deceased, or uncertain.",
                    "enum": CHARACTER_STATUS_ENUM,
                },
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
        self.services.content_network_service.mark_project_dirty(self.project_id)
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
                "status": {
                    "type": "string",
                    "description": "Usually open, paid_off, or revised.",
                    "enum": FORESHADOW_STATUS_ENUM,
                },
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
        self.services.content_network_service.mark_project_dirty(self.project_id)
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
                "status": {
                    "type": "string",
                    "description": "Optional status filter, such as open or paid_off.",
                    "enum": FORESHADOW_STATUS_ENUM,
                },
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
                "status": {
                    "type": "string",
                    "description": "New foreshadow status, usually paid_off or revised.",
                    "enum": FORESHADOW_STATUS_ENUM,
                },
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
        self.services.content_network_service.mark_project_dirty(self.project_id)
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
                "kind": {"type": "string", "description": "Artifact kind to load.", "enum": ARTIFACT_KIND_ENUM},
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
                "current_stage": {
                    "type": "string",
                    "description": "Current room stage, such as stage1_world.",
                    "enum": ROOM_STAGE_ENUM,
                },
                "target_stage": {
                    "type": "string",
                    "description": "Optional explicit target room stage.",
                    "enum": ROOM_STAGE_ENUM,
                },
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
        review_policy = _project_review_policy(self.services, self.project_id)
        if review_policy.get("granularity") == "per_room":
            room_review = self.services.room_stage_reviews(self.project_id).get(current_stage, {})
            quality_score = int(room_review.get("quality_score") or 0) if room_review.get("quality_score") is not None else 0
            quality_reason = str(room_review.get("quality_reason") or "").strip()
            room_review_gaps = [str(item).strip() for item in (room_review.get("review_gaps") or []) if str(item).strip()]
        else:
            quality_score = int(args.get("quality_score", 0))
            quality_reason = str(args.get("quality_reason", "")).strip()
            room_review = {}
            room_review_gaps = []
            _require_fresh_acceptance_review(packet)

        # Auto-link: if agent didn't pass explicit quality score, derive from
        # completed acceptance item reviews (same quality concept).
        if quality_score <= 0 or not quality_reason:
            try:
                _items = self.services.acceptance_checklist_service.list_items_by_room(
                    self.project_id, current_stage, include_archived=False
                )
                _completed = []
                for _item in _items:
                    if _item.status == "completed" and _item.latest_result_id:
                        _result = self.services.acceptance_checklist_service.results.get(_item.latest_result_id)
                        if _result and _result.review_passed and _result.review_score is not None:
                            _completed.append((_result.review_score, _result.review_reason or ""))
                if _completed:
                    _latest_score, _latest_reason = _completed[-1]
                    if quality_score <= 0:
                        quality_score = _latest_score
                    if not quality_reason:
                        quality_reason = _latest_reason
            except Exception:
                pass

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
        if room_review_gaps:
            stage_gate["missing_items"] = list(dict.fromkeys(list(stage_gate.get("missing_items", [])) + room_review_gaps))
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
                "review_policy": review_policy,
                "review_score": room_review.get("review_score"),
                "review_passed": room_review.get("review_passed"),
                "review_reason": room_review.get("review_reason"),
                "review_gaps": room_review_gaps,
                "basis_signature": room_review.get("basis_signature"),
                "review_source": room_review.get("review_source"),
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
                "kind": {
                    "type": "string",
                    "description": "Optional kind filter, such as owner or specialist.",
                    "enum": PROJECT_AGENT_KIND_ENUM,
                },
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
                "kind": {
                    "type": "string",
                    "description": "Usually specialist. Owner is allowed but uncommon.",
                    "enum": PROJECT_AGENT_KIND_ENUM,
                },
                "room_stage": {
                    "type": "string",
                    "description": "Optional room stage to invite the new agent into immediately.",
                    "enum": ROOM_STAGE_ENUM,
                },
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
                "room_stage": {
                    "type": "string",
                    "description": "Target room stage, such as stage1_world or a custom room stage.",
                    "enum": ROOM_STAGE_ENUM,
                },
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
                "room_stage": {"type": "string", "description": "Target room stage.", "enum": ROOM_STAGE_ENUM},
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


class ConveneDiscussionProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "convene_discussion"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Create a hosted discussion session for the current acceptance item. "
            "Invite relevant specialist agents to participate and give their perspectives.",
            {
                "acceptance_item_id": {"type": "string", "description": "The acceptance item to discuss."},
                "topic": {"type": "string", "description": "Discussion topic and scope."},
                "initial_context": {"type": "string", "description": "Known premises and constraints."},
                "suggested_specialists": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Suggested specialist agent names to invite.",
                },
            },
            required=["acceptance_item_id", "topic"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        item_id = _resolve_acceptance_item_id(packet, args)
        room_stage = str(packet.get_metadata("room_stage") or self.services.acceptance_checklist_service.get_item(item_id).room_stage)

        session = self.services.discussion_service.create_session(
            project_id=self.project_id,
            room_stage=room_stage,
            acceptance_item_id=item_id,
            host_agent=str(packet.sender_id),  # Use packet sender to identify the host
            topic=str(args["topic"]),
        )

        suggested = list(args.get("suggested_specialists") or [])
        for specialist_name in suggested:
            self.services.discussion_service.invite_participant(session.session_id, str(specialist_name))

        return packet.create_child(
            sender_id=self.sender_id,
            content=session.to_dict(),
            packet_type=PacketType.RESPONSE,
        )


class InviteSpecialistProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "invite_specialist"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Invite a specialist agent into the hosted discussion with a specific question. "
            "The specialist will respond with their domain expertise.",
            {
                "discussion_session_id": {"type": "string", "description": "Active discussion session ID."},
                "specialist_name": {"type": "string", "description": "Specialist agent name to invite."},
                "question": {"type": "string", "description": "Specific question or task for the specialist."},
                "context": {"type": "string", "description": "Relevant background information for the specialist."},
            },
            required=["discussion_session_id", "specialist_name", "question"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        session_id = str(args["discussion_session_id"])
        specialist_name = str(args["specialist_name"])

        self.services.discussion_service.invite_participant(session_id, specialist_name)

        question_msg = self.services.discussion_service.record_message(
            session_id=session_id,
            agent_name=str(packet.sender_id),
            content=str(args["question"]),
            message_type="host_question",
            packet_id=packet.id,
        )

        response = packet.create_child(
            sender_id=self.sender_id,
            content={
                "discussion_session_id": session_id,
                "specialist_name": specialist_name,
                "question_recorded": question_msg.to_dict(),
                "invite_note": f"Delegate to {specialist_name} to answer this question in the discussion.",
            },
            packet_type=PacketType.RESPONSE,
        )
        response.add_metadata("discussion_session_id", session_id)
        response.add_metadata("discussion_invite_target", specialist_name)
        return response


class ConcludeDiscussionProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "conclude_discussion"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Conclude the active hosted discussion session and record the summary and conclusions.",
            {
                "discussion_session_id": {"type": "string", "description": "Discussion session to conclude."},
                "summary": {"type": "string", "description": "Synthesis of conclusions reached."},
                "unresolved_issues": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Any unresolved questions to track.",
                },
            },
            required=["discussion_session_id", "summary"],
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        session_id = str(args["discussion_session_id"])

        session = self.services.discussion_service.conclude_session(
            session_id=session_id,
            summary=str(args["summary"]),
        )

        return packet.create_child(
            sender_id=self.sender_id,
            content=session.to_dict(),
            packet_type=PacketType.RESPONSE,
        )


class QueryDiscussionProcessor(Processor):
    def __init__(self, services: ServiceContainer, project_id: str, name: str = "query_discussion"):
        super().__init__(name)
        self.services = services
        self.project_id = project_id

    def get_schema(self) -> Dict[str, Any]:
        return _schema(
            self.name,
            "Query discussion sessions and their messages for the current project. "
            "Use this to recall past discussion outcomes, check session status, or review what was said.",
            {
                "discussion_session_id": {"type": "string", "description": "Optional specific session ID to query."},
                "acceptance_item_id": {"type": "string", "description": "Optional acceptance item to find related discussions."},
                "room_stage": {
                    "type": "string",
                    "description": "Optional room stage filter.",
                    "enum": ROOM_STAGE_ENUM,
                },
            },
        )

    def core_process(self, packet: InfoPacket) -> InfoPacket:
        args = _extract_arguments(packet)
        session_id = args.get("discussion_session_id")
        item_id = args.get("acceptance_item_id")
        room_stage = args.get("room_stage")

        sessions = []
        messages: Dict[str, list[dict]] = {}

        if session_id:
            session = self.services.discussion_service.sessions.get(str(session_id))
            if session:
                sessions.append(session)
                messages[session.session_id] = [
                    msg.to_dict() for msg in self.services.discussion_service.list_messages(session.session_id)
                ]
        elif item_id:
            sessions = self.services.discussion_service.get_by_acceptance_item(str(item_id))
            for s in sessions:
                messages[s.session_id] = [
                    msg.to_dict() for msg in self.services.discussion_service.list_messages(s.session_id)
                ]
        elif room_stage:
            active = self.services.discussion_service.get_active_session(self.project_id, str(room_stage))
            if active:
                sessions.append(active)
                messages[active.session_id] = [
                    msg.to_dict() for msg in self.services.discussion_service.list_messages(active.session_id)
                ]

        return packet.create_child(
            sender_id=self.sender_id,
            content={
                "sessions": [s.to_dict() for s in sessions],
                "messages_by_session": messages,
            },
            packet_type=PacketType.RESPONSE,
        )
