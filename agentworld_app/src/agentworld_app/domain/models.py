from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional


@dataclass
class NovelProject:
    project_id: str
    title: str
    genre: str
    premise: str
    status: str
    created_at: datetime
    updated_at: datetime

    def to_dict(self) -> Dict[str, Any]:
        return {
            "project_id": self.project_id,
            "title": self.title,
            "genre": self.genre,
            "premise": self.premise,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class CanonEntry:
    canon_id: str
    project_id: str
    category: str
    title: str
    content: str
    status: str
    source_chain_id: Optional[str]
    source_packet_id: Optional[str]
    version: int
    created_at: datetime
    updated_at: datetime

    def to_dict(self) -> Dict[str, Any]:
        return {
            "canon_id": self.canon_id,
            "project_id": self.project_id,
            "category": self.category,
            "title": self.title,
            "content": self.content,
            "status": self.status,
            "source_chain_id": self.source_chain_id,
            "source_packet_id": self.source_packet_id,
            "version": self.version,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class Artifact:
    artifact_id: str
    project_id: str
    kind: str
    title: str
    content: str
    version: int
    source_chain_id: Optional[str]
    created_by: str
    source_packet_id: Optional[str] = None
    chapter_number: Optional[int] = None
    volume_number: Optional[int] = None
    room_stage: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "project_id": self.project_id,
            "kind": self.kind,
            "title": self.title,
            "content": self.content,
            "version": self.version,
            "source_chain_id": self.source_chain_id,
            "created_by": self.created_by,
            "source_packet_id": self.source_packet_id,
            "chapter_number": self.chapter_number,
            "volume_number": self.volume_number,
            "room_stage": self.room_stage,
            "metadata": dict(self.metadata),
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class ChapterRecord:
    chapter_id: str
    project_id: str
    volume_number: int
    chapter_number: int
    title: str
    status: str
    brief_artifact_id: Optional[str]
    draft_artifact_id: Optional[str]
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chapter_id": self.chapter_id,
            "project_id": self.project_id,
            "volume_number": self.volume_number,
            "chapter_number": self.chapter_number,
            "title": self.title,
            "status": self.status,
            "brief_artifact_id": self.brief_artifact_id,
            "draft_artifact_id": self.draft_artifact_id,
            "metadata": dict(self.metadata),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class CharacterProfile:
    character_id: str
    project_id: str
    name: str
    role: str
    summary: str
    status: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "character_id": self.character_id,
            "project_id": self.project_id,
            "name": self.name,
            "role": self.role,
            "summary": self.summary,
            "status": self.status,
            "metadata": dict(self.metadata),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class ForeshadowEntry:
    foreshadow_id: str
    project_id: str
    title: str
    setup: str
    payoff_target: str
    status: str
    source_chapter_id: Optional[str]
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "foreshadow_id": self.foreshadow_id,
            "project_id": self.project_id,
            "title": self.title,
            "setup": self.setup,
            "payoff_target": self.payoff_target,
            "status": self.status,
            "source_chapter_id": self.source_chapter_id,
            "metadata": dict(self.metadata),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class AgentProfile:
    agent_id: str
    project_id: str
    name: str
    label: str
    description: str
    kind: str
    source: str
    status: str
    system_prompt: Optional[str]
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "project_id": self.project_id,
            "name": self.name,
            "label": self.label,
            "description": self.description,
            "kind": self.kind,
            "source": self.source,
            "status": self.status,
            "system_prompt": self.system_prompt,
            "metadata": dict(self.metadata),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class AgentEvaluation:
    evaluation_id: str
    project_id: str
    agent_id: str
    evaluator_agent_id: Optional[str]
    score: int
    strengths: str
    weaknesses: str
    recommendations: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "evaluation_id": self.evaluation_id,
            "project_id": self.project_id,
            "agent_id": self.agent_id,
            "evaluator_agent_id": self.evaluator_agent_id,
            "score": self.score,
            "strengths": self.strengths,
            "weaknesses": self.weaknesses,
            "recommendations": self.recommendations,
            "metadata": dict(self.metadata),
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class Room:
    room_id: str
    project_id: str
    stage: str
    title: str
    description: str
    owner_agent_id: str
    status: str
    sort_order: int
    created_at: datetime
    updated_at: datetime

    def to_dict(self) -> Dict[str, Any]:
        return {
            "room_id": self.room_id,
            "project_id": self.project_id,
            "stage": self.stage,
            "title": self.title,
            "description": self.description,
            "owner_agent_id": self.owner_agent_id,
            "status": self.status,
            "sort_order": self.sort_order,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class RoomMember:
    room_id: str
    agent_id: str
    role: str
    joined_at: datetime

    def to_dict(self) -> Dict[str, Any]:
        return {
            "room_id": self.room_id,
            "agent_id": self.agent_id,
            "role": self.role,
            "joined_at": self.joined_at.isoformat(),
        }


@dataclass
class WorkflowStateRecord:
    project_id: str
    current_stage: str
    active_room_stage: str
    status: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "project_id": self.project_id,
            "current_stage": self.current_stage,
            "active_room_stage": self.active_room_stage,
            "status": self.status,
            "metadata": dict(self.metadata),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class RoomThread:
    room_id: str
    project_id: str
    stage: str
    current_chain_id: str
    previous_chain_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "room_id": self.room_id,
            "project_id": self.project_id,
            "stage": self.stage,
            "current_chain_id": self.current_chain_id,
            "previous_chain_id": self.previous_chain_id,
            "metadata": dict(self.metadata),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class ChannelPost:
    post_id: str
    project_id: str
    room_id: str
    room_stage: str
    domain: str
    title: str
    proposer_name: str
    motivation: str = ""
    impact_scope: str = ""
    alternatives: str = ""
    risks: str = ""
    existing_coverage: str = ""
    status: str = "proposed"
    acceptance_item_id: Optional[str] = None
    published_material_id: Optional[str] = None
    parent_post_id: Optional[str] = None
    relation_type: str = "post"
    source_material_id: Optional[str] = None
    current_chain_id: str = ""
    previous_chain_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "post_id": self.post_id,
            "project_id": self.project_id,
            "room_id": self.room_id,
            "room_stage": self.room_stage,
            "domain": self.domain,
            "title": self.title,
            "proposer_name": self.proposer_name,
            "motivation": self.motivation,
            "impact_scope": self.impact_scope,
            "alternatives": self.alternatives,
            "risks": self.risks,
            "existing_coverage": self.existing_coverage,
            "status": self.status,
            "acceptance_item_id": self.acceptance_item_id,
            "published_material_id": self.published_material_id,
            "parent_post_id": self.parent_post_id,
            "relation_type": self.relation_type,
            "source_material_id": self.source_material_id,
            "current_chain_id": self.current_chain_id,
            "previous_chain_id": self.previous_chain_id,
            "metadata": dict(self.metadata),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class PublicMaterial:
    material_id: str
    project_id: str
    source_post_id: str
    room_stage: str
    domain: str
    title: str
    status: str
    active_revision_id: Optional[str]
    current_version: int
    review_acceptance_item_id: Optional[str] = None
    review_result_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "material_id": self.material_id,
            "project_id": self.project_id,
            "source_post_id": self.source_post_id,
            "room_stage": self.room_stage,
            "domain": self.domain,
            "title": self.title,
            "status": self.status,
            "active_revision_id": self.active_revision_id,
            "current_version": self.current_version,
            "review_acceptance_item_id": self.review_acceptance_item_id,
            "review_result_id": self.review_result_id,
            "metadata": dict(self.metadata),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class PublicMaterialRevision:
    revision_id: str
    material_id: str
    project_id: str
    source_post_id: str
    version: int
    title: str
    content: str
    status: str
    review_acceptance_item_id: Optional[str] = None
    review_result_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "revision_id": self.revision_id,
            "material_id": self.material_id,
            "project_id": self.project_id,
            "source_post_id": self.source_post_id,
            "version": self.version,
            "title": self.title,
            "content": self.content,
            "status": self.status,
            "review_acceptance_item_id": self.review_acceptance_item_id,
            "review_result_id": self.review_result_id,
            "metadata": dict(self.metadata),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class MaterialImpactLink:
    impact_id: str
    project_id: str
    material_id: str
    revision_id: Optional[str]
    target_type: str
    target_id: str
    impact_action: str
    status: str
    note: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    resolved_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "impact_id": self.impact_id,
            "project_id": self.project_id,
            "material_id": self.material_id,
            "revision_id": self.revision_id,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "impact_action": self.impact_action,
            "status": self.status,
            "note": self.note,
            "metadata": dict(self.metadata),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at is not None else None,
        }


@dataclass
class AcceptanceItem:
    item_id: str
    project_id: str
    room_stage: str
    source_type: str
    source_key: str
    title: str
    supplemental_content: str
    expected_result: str
    discussion_direction: str
    acceptance_criteria: list[Any] = field(default_factory=list)
    status: str = "pending"
    sort_order: int = 0
    has_history: bool = False
    latest_result_id: Optional[str] = None
    evaluation_result: Optional[dict] = None
    last_revision_reason: Optional[str] = None
    revision_history: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "item_id": self.item_id,
            "project_id": self.project_id,
            "room_stage": self.room_stage,
            "source_type": self.source_type,
            "source_key": self.source_key,
            "title": self.title,
            "supplemental_content": self.supplemental_content,
            "expected_result": self.expected_result,
            "discussion_direction": self.discussion_direction,
            "acceptance_criteria": list(self.acceptance_criteria),
            "status": self.status,
            "sort_order": self.sort_order,
            "has_history": self.has_history,
            "latest_result_id": self.latest_result_id,
            "evaluation_result": dict(self.evaluation_result) if self.evaluation_result else None,
            "last_revision_reason": self.last_revision_reason,
            "revision_history": list(self.revision_history),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class AcceptanceItemResult:
    result_id: str
    item_id: str
    result_type: str
    title: str
    summary: str
    content: str
    linked_canon_id: Optional[str] = None
    linked_artifact_id: Optional[str] = None
    linked_chapter_id: Optional[str] = None
    source_chain_id: Optional[str] = None
    source_packet_id: Optional[str] = None
    review_score: Optional[int] = None
    review_passed: Optional[bool] = None
    review_reason: Optional[str] = None
    review_gaps: list[Any] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "result_id": self.result_id,
            "item_id": self.item_id,
            "result_type": self.result_type,
            "title": self.title,
            "summary": self.summary,
            "content": self.content,
            "linked_canon_id": self.linked_canon_id,
            "linked_artifact_id": self.linked_artifact_id,
            "linked_chapter_id": self.linked_chapter_id,
            "source_chain_id": self.source_chain_id,
            "source_packet_id": self.source_packet_id,
            "review_score": self.review_score,
            "review_passed": self.review_passed,
            "review_reason": self.review_reason,
            "review_gaps": list(self.review_gaps),
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class RollbackRequest:
    rollback_id: str
    project_id: str
    source_room_stage: str
    target_room_stage: str
    severity: str
    reason: str
    expected_fix: str
    status: str
    source_acceptance_item_id: Optional[str] = None
    target_acceptance_item_id: Optional[str] = None
    source_chain_id: Optional[str] = None
    source_packet_id: Optional[str] = None
    resolution_note: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    resolved_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rollback_id": self.rollback_id,
            "project_id": self.project_id,
            "source_room_stage": self.source_room_stage,
            "target_room_stage": self.target_room_stage,
            "severity": self.severity,
            "reason": self.reason,
            "expected_fix": self.expected_fix,
            "status": self.status,
            "source_acceptance_item_id": self.source_acceptance_item_id,
            "target_acceptance_item_id": self.target_acceptance_item_id,
            "source_chain_id": self.source_chain_id,
            "source_packet_id": self.source_packet_id,
            "resolution_note": self.resolution_note,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at is not None else None,
        }


@dataclass
class BackgroundJob:
    job_id: str
    project_id: str
    kind: str
    chain_id: str
    status: str
    payload: Dict[str, Any] = field(default_factory=dict)
    result: Optional[Dict[str, Any]] = None
    steps: list[dict] = field(default_factory=list)
    error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "project_id": self.project_id,
            "kind": self.kind,
            "chain_id": self.chain_id,
            "status": self.status,
            "payload": dict(self.payload),
            "result": self.result,
            "steps": list(self.steps),
            "error": self.error,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class DiscussionSession:
    session_id: str
    project_id: str
    room_stage: str
    acceptance_item_id: str
    host_agent: str
    participants: list[str] = field(default_factory=list)
    status: str = "inviting"  # inviting | in_progress | concluded | revising
    topic: str = ""
    conclusion_summary: Optional[str] = None
    round_count: int = 0
    revision_of: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    concluded_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "project_id": self.project_id,
            "room_stage": self.room_stage,
            "acceptance_item_id": self.acceptance_item_id,
            "host_agent": self.host_agent,
            "participants": list(self.participants),
            "status": self.status,
            "topic": self.topic,
            "conclusion_summary": self.conclusion_summary,
            "round_count": self.round_count,
            "revision_of": self.revision_of,
            "created_at": self.created_at.isoformat(),
            "concluded_at": self.concluded_at.isoformat() if self.concluded_at else None,
        }


@dataclass
class DiscussionMessage:
    message_id: str
    discussion_session_id: str
    project_id: str
    agent_name: str
    content: str
    message_type: str  # host_question | specialist_reply | summary
    packet_id: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "message_id": self.message_id,
            "discussion_session_id": self.discussion_session_id,
            "project_id": self.project_id,
            "agent_name": self.agent_name,
            "content": self.content,
            "message_type": self.message_type,
            "packet_id": self.packet_id,
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class SourceProvenance:
    id: str
    project_id: str
    artifact_id: str
    section_path: str
    discussion_session_id: str
    agent_name: str
    message_snippet: str
    contribution_type: str  # direct_quote | summary | derived | independent
    confidence: float = 0.5
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "project_id": self.project_id,
            "artifact_id": self.artifact_id,
            "section_path": self.section_path,
            "discussion_session_id": self.discussion_session_id,
            "agent_name": self.agent_name,
            "message_snippet": self.message_snippet,
            "contribution_type": self.contribution_type,
            "confidence": self.confidence,
            "created_at": self.created_at.isoformat(),
        }
