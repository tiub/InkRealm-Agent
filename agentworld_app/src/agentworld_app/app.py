from __future__ import annotations

from datetime import datetime
import time
from typing import Iterable, Optional

from agentflow import InfoPacket, PacketType, get_chain_packets

from .config import AppConfig
from .domain.channel_post_services import ChannelPostService
from .domain.agent_services import AgentEvaluationService, AgentRegistryService
from .domain.content_network_services import ContentNetworkService
from .domain.content_services import (
    ArtifactService,
    CanonService,
    CharacterRegistryService,
    ChapterSequenceService,
    ForeshadowService,
    ProjectService,
)
from .domain.room_services import RoomThreadService, RoomService, WorkflowStateService
from .domain.services import (
    AcceptanceChecklistService,
    BackgroundJobService,
    DiscussionService,
    ProvenanceService,
    RollbackRequestService,
    ServiceContainer,
)
from .runtime.workspace_factory import NovelRuntime, build_runtime
from .storage.content_network_repositories import (
    ContentBlockRepository,
    ContentDocumentRepository,
    ContentRelationRepository,
    ContentRevisionRepository,
    ContentScopeRepository,
)
from .storage.db import AgentWorldDatabase
from .storage.repositories import (
    AcceptanceItemRepository,
    AcceptanceItemResultRepository,
    AgentEvaluationRepository,
    AgentProfileRepository,
    ArtifactRepository,
    BackgroundJobRepository,
    CanonRepository,
    ChannelPostRepository,
    ChapterRepository,
    CharacterProfileRepository,
    DiscussionMessageRepository,
    DiscussionSessionRepository,
    ForeshadowRepository,
    MaterialImpactLinkRepository,
    ProjectRepository,
    PublicMaterialRepository,
    PublicMaterialRevisionRepository,
    RoomMemberRepository,
    RoomRepository,
    RollbackRequestRepository,
    RoomThreadRepository,
    SourceProvenanceRepository,
    WorkflowStateRepository,
)


class AgentWorldBackend:
    def __init__(self, config: AppConfig):
        self.config = config
        self.database = AgentWorldDatabase(config.product_db_path)

        project_repo = ProjectRepository(self.database)
        canon_repo = CanonRepository(self.database)
        artifact_repo = ArtifactRepository(self.database)
        chapter_repo = ChapterRepository(self.database)
        character_repo = CharacterProfileRepository(self.database)
        foreshadow_repo = ForeshadowRepository(self.database)
        agent_repo = AgentProfileRepository(self.database)
        agent_evaluation_repo = AgentEvaluationRepository(self.database)
        room_repo = RoomRepository(self.database)
        room_member_repo = RoomMemberRepository(self.database)
        workflow_state_repo = WorkflowStateRepository(self.database)
        room_thread_repo = RoomThreadRepository(self.database)
        channel_post_repo = ChannelPostRepository(self.database)
        public_material_repo = PublicMaterialRepository(self.database)
        public_material_revision_repo = PublicMaterialRevisionRepository(self.database)
        material_impact_repo = MaterialImpactLinkRepository(self.database)
        acceptance_item_repo = AcceptanceItemRepository(self.database)
        acceptance_item_result_repo = AcceptanceItemResultRepository(self.database)
        background_job_repo = BackgroundJobRepository(self.database)
        rollback_request_repo = RollbackRequestRepository(self.database)
        content_document_repo = ContentDocumentRepository(self.database)
        content_revision_repo = ContentRevisionRepository(self.database)
        content_block_repo = ContentBlockRepository(self.database)
        content_relation_repo = ContentRelationRepository(self.database)
        content_scope_repo = ContentScopeRepository(self.database)
        discussion_session_repo = DiscussionSessionRepository(self.database)
        discussion_message_repo = DiscussionMessageRepository(self.database)
        source_provenance_repo = SourceProvenanceRepository(self.database)

        agent_registry_service = AgentRegistryService(agent_repo)
        room_service = RoomService(room_repo, room_member_repo, agent_registry_service)
        workflow_state_service = WorkflowStateService(workflow_state_repo)
        room_thread_service = RoomThreadService(room_thread_repo)
        acceptance_checklist_service = AcceptanceChecklistService(
            acceptance_item_repo,
            acceptance_item_result_repo,
            room_service,
        )
        channel_post_service = ChannelPostService(
            channel_post_repo,
            public_material_repo,
            public_material_revision_repo,
            material_impact_repo,
            room_service,
            acceptance_checklist_service,
        )
        chapter_sequence_service = ChapterSequenceService(chapter_repo)
        content_network_service = ContentNetworkService(
            documents=content_document_repo,
            revisions=content_revision_repo,
            blocks=content_block_repo,
            relations=content_relation_repo,
            scopes=content_scope_repo,
            canon_service=CanonService(canon_repo),
            artifact_service=ArtifactService(artifact_repo),
            chapter_sequence_service=chapter_sequence_service,
            character_registry_service=CharacterRegistryService(character_repo),
            foreshadow_service=ForeshadowService(foreshadow_repo),
            channel_post_service=channel_post_service,
        )

        discussion_service = DiscussionService(discussion_session_repo, discussion_message_repo)
        provenance_service = ProvenanceService(source_provenance_repo, discussion_service)

        self.services = ServiceContainer(
            project_service=ProjectService(project_repo),
            canon_service=content_network_service.canon_service,
            artifact_service=content_network_service.artifact_service,
            chapter_sequence_service=chapter_sequence_service,
            character_registry_service=content_network_service.character_registry_service,
            foreshadow_service=content_network_service.foreshadow_service,
            agent_registry_service=agent_registry_service,
            agent_evaluation_service=AgentEvaluationService(agent_evaluation_repo, agent_registry_service),
            room_service=room_service,
            workflow_state_service=workflow_state_service,
            room_thread_service=room_thread_service,
            acceptance_checklist_service=acceptance_checklist_service,
            channel_post_service=channel_post_service,
            discussion_service=discussion_service,
            provenance_service=provenance_service,
            background_job_service=BackgroundJobService(background_job_repo),
            rollback_request_service=RollbackRequestService(
                rollback_request_repo,
                room_service,
                acceptance_checklist_service,
            ),
            content_network_service=content_network_service,
        )

    def create_project(self, title: str, genre: str, premise: str):
        project = self.services.project_service.create_project(title=title, genre=genre, premise=premise)
        self.services.bootstrap_project(project.project_id)
        return project

    def list_projects(self):
        return self.services.project_service.list_projects()

    def get_project(self, project_id: str):
        return self.services.project_service.get_project(project_id)

    def delete_project(self, project_id: str) -> bool:
        return self.services.project_service.delete_project(project_id)

    def build_runtime(self, project_id: str) -> NovelRuntime:
        project = self.get_project(project_id)
        if project is None:
            raise ValueError(f"Unknown project_id: {project_id}")
        return build_runtime(project=project, services=self.services, workspace_db_path=self.config.workspace_db_path)

    def ensure_content_network(self, project_id: str) -> dict:
        return self.services.ensure_content_network(project_id)

    def mark_content_network_dirty(self, project_id: str) -> None:
        self.services.mark_content_network_dirty(project_id)

    def close(self) -> None:
        self.database.close()


def send_request(
    runtime: NovelRuntime,
    content: str,
    chain_id: str,
    target_processor: str = "world_spirit_agent",
) -> None:
    packet = InfoPacket(
        id=f"agentworld-{int(time.time() * 1000)}",
        sender_id="user",
        parent_id=None,
        chain_id=chain_id,
        content=content,
        type=PacketType.NORMAL,
        timestamp=datetime.now(),
    )
    packet.add_metadata("target_processor", target_processor)
    runtime.workspace.input(packet)


def _matches_sender(packet: InfoPacket, sender_prefixes: Optional[Iterable[str]]) -> bool:
    if sender_prefixes is None:
        return True
    sender_id = str(packet.sender_id)
    return any(sender_id.startswith(prefix) for prefix in sender_prefixes)


def _matches_requester(packet: InfoPacket, sender_prefixes: Optional[Iterable[str]]) -> bool:
    if sender_prefixes is None:
        return True
    requester = packet.get_metadata("requester")
    if not isinstance(requester, str):
        return False
    return any(requester.startswith(prefix) for prefix in sender_prefixes)


def _is_visible_normal(packet: InfoPacket) -> bool:
    if packet.type != PacketType.NORMAL:
        return False
    if isinstance(packet.content, dict) and packet.content.get("mode") == "all":
        return False
    if isinstance(packet.content, bytes):
        if not packet.content.decode("utf-8", errors="replace").strip():
            return False
    elif not str(packet.content).strip():
        return False
    hidden_from_snapshot = bool(packet.get_metadata("hidden_from_snapshot"))
    target_processor = packet.get_metadata("target_processor")
    sender_id = str(packet.sender_id)
    if hidden_from_snapshot and (not isinstance(target_processor, str) or not sender_id.startswith(target_processor)):
        return False
    if packet.get_metadata("rollover_handoff"):
        return False
    return True


def _is_visible_response(packet: InfoPacket) -> bool:
    if packet.type != PacketType.RESPONSE:
        return False
    if isinstance(packet.content, bytes):
        if not packet.content.decode("utf-8", errors="replace").strip():
            return False
    elif not str(packet.content).strip():
        return False
    hidden_from_snapshot = bool(packet.get_metadata("hidden_from_snapshot"))
    target_processor = packet.get_metadata("target_processor")
    sender_id = str(packet.sender_id)
    if hidden_from_snapshot and (not isinstance(target_processor, str) or not sender_id.startswith(target_processor)):
        return False
    if packet.get_metadata("rollover_handoff"):
        return False
    return True


def _is_terminal_response_candidate(packet: InfoPacket) -> bool:
    tool_name = packet.get_metadata("tool_name")
    if not isinstance(tool_name, str):
        return False
    if tool_name.endswith("_agent"):
        return True
    return tool_name in {
        "save_artifact",
        "publish_canon",
        "approve_canon",
        "save_acceptance_result",
        "review_acceptance_result",
        "complete_acceptance_item",
        "advance_story_stage",
        "save_entity_doc",
        "save_state_sheet",
        "save_production_doc",
        "publish_consensus_doc",
    }


def _is_empty_normal_reply_candidate(packet: InfoPacket) -> bool:
    if packet.type != PacketType.NORMAL:
        return False
    if isinstance(packet.content, bytes):
        return not packet.content.decode("utf-8", errors="replace").strip()
    return not str(packet.content).strip()


def count_normal_packets(
    runtime: NovelRuntime,
    chain_id: str,
    sender_prefixes: Optional[Iterable[str]] = None,
) -> int:
    return len(
        [
            packet
            for packet in get_chain_packets(runtime.workspace, chain_id)
            if _is_visible_normal(packet) and _matches_sender(packet, sender_prefixes)
        ]
    )


def wait_for_next_normal_packet(
    runtime: NovelRuntime,
    chain_id: str,
    previous_count: int,
    timeout: float = 20.0,
    sender_prefixes: Optional[Iterable[str]] = None,
    max_total_timeout: Optional[float] = None,
    existing_error_ids: Optional[Iterable[str]] = None,
    existing_packet_ids: Optional[Iterable[str]] = None,
    allow_terminal_response: bool = False,
):
    idle_timeout = max(timeout, 1.0)
    absolute_timeout = max_total_timeout if max_total_timeout is not None else max(idle_timeout * 3, idle_timeout + 30.0)
    started_at = time.time()
    idle_deadline = started_at + idle_timeout
    absolute_deadline = started_at + absolute_timeout
    max_absolute_deadline = started_at + max(absolute_timeout * 3, absolute_timeout + idle_timeout * 4)
    last_packet_id: Optional[str] = None
    ignored_error_ids = set(existing_error_ids or [])
    seen_packet_ids = set(existing_packet_ids or [])
    detect_empty_replies = existing_packet_ids is not None
    latest_response_candidate: Optional[InfoPacket] = None
    latest_error_candidate: Optional[InfoPacket] = None

    while True:
        chain_packets = get_chain_packets(runtime.workspace, chain_id)

        errors = [
            packet
            for packet in chain_packets
            if packet.type == PacketType.ERROR and packet.id not in ignored_error_ids
        ]
        if errors:
            latest_error_candidate = errors[-1]
            if not allow_terminal_response:
                raise RuntimeError(latest_error_candidate.content)

        normals = [
            packet
            for packet in chain_packets
            if _is_visible_normal(packet) and _matches_sender(packet, sender_prefixes)
        ]
        if len(normals) > previous_count:
            return normals[-1]

        if allow_terminal_response:
            matching_responses = [
                packet
                for packet in chain_packets
                if packet.id not in seen_packet_ids
                and _is_visible_response(packet)
                and _is_terminal_response_candidate(packet)
                and _matches_requester(packet, sender_prefixes)
            ]
            if matching_responses:
                latest_response_candidate = matching_responses[-1]

        if detect_empty_replies:
            matching_normals = [
                packet
                for packet in chain_packets
                if packet.type == PacketType.NORMAL
                and _matches_sender(packet, sender_prefixes)
                and packet.id not in seen_packet_ids
            ]
            if matching_normals and _is_empty_normal_reply_candidate(matching_normals[-1]):
                if not allow_terminal_response:
                    raise RuntimeError("智能体返回了空回复。")
                if latest_response_candidate is None and latest_error_candidate is None and now < absolute_deadline:
                    next_deadline = absolute_deadline
                    next_poll_in = min(0.1, max(0.01, next_deadline - now))
                    time.sleep(next_poll_in)
                    continue
                raise RuntimeError("智能体返回了空回复。")

        current_last_id = chain_packets[-1].id if chain_packets else None
        if current_last_id != last_packet_id:
            last_packet_id = current_last_id
            now = time.time()
            idle_deadline = now + idle_timeout
            if max_total_timeout is not None:
                # Keep waiting while the chain is actively progressing, but
                # still preserve an upper bound to avoid indefinite loops.
                absolute_deadline = min(max_absolute_deadline, max(absolute_deadline, now + idle_timeout * 2))

        now = time.time()
        if now >= absolute_deadline:
            break
        if not allow_terminal_response and now >= idle_deadline:
            break

        next_deadline = absolute_deadline if allow_terminal_response else min(absolute_deadline, idle_deadline)
        next_poll_in = min(0.1, max(0.01, next_deadline - now))
        time.sleep(next_poll_in)

    if allow_terminal_response and latest_response_candidate is not None:
        return latest_response_candidate
    if allow_terminal_response and latest_error_candidate is not None:
        raise RuntimeError(latest_error_candidate.content)

    raise TimeoutError("Timed out waiting for a normal reply.")


def wait_for_next_normal_reply(
    runtime: NovelRuntime,
    chain_id: str,
    previous_count: int,
    timeout: float = 20.0,
    sender_prefixes: Optional[Iterable[str]] = None,
    max_total_timeout: Optional[float] = None,
    existing_error_ids: Optional[Iterable[str]] = None,
    existing_packet_ids: Optional[Iterable[str]] = None,
) -> str:
    return str(
        wait_for_next_normal_packet(
            runtime,
            chain_id,
            previous_count,
            timeout=timeout,
            sender_prefixes=sender_prefixes,
            max_total_timeout=max_total_timeout,
            existing_error_ids=existing_error_ids,
            existing_packet_ids=existing_packet_ids,
        ).content
    )
