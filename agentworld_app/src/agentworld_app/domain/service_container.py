from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from .acceptance_services import ACCEPTANCE_OPEN_STATUSES, ACCEPTANCE_PRIORITY, AcceptanceChecklistService
from .channel_post_services import ChannelPostService
from .agent_services import AgentEvaluationService, AgentRegistryService
from .content_network_services import ContentNetworkService
from .content_services import (
    ArtifactService,
    CanonService,
    ChapterSequenceService,
    CharacterRegistryService,
    ForeshadowService,
    ProjectService,
)
from .discussion_services import DiscussionService, ProvenanceService
from .models import AcceptanceItem, AcceptanceItemResult, Artifact, BackgroundJob, ChapterRecord, WorkflowStateRecord
from .review_policy import read_review_policy
from .rollback_services import RollbackRequestService
from .room_services import RoomService, RoomThreadService, WorkflowStateService, room_stage_rank
from .workflow import (
    WorkflowState,
    build_room_workflows,
    build_workflow_state,
    room_gate_summary,
    workflow_room_stage,
)
from ..storage.repositories import BackgroundJobRepository


class BackgroundJobService:
    def __init__(self, jobs: BackgroundJobRepository):
        self.jobs = jobs

    def get(self, job_id: str) -> Optional[BackgroundJob]:
        return self.jobs.get(job_id)

    def upsert(self, **kwargs) -> BackgroundJob:
        return self.jobs.upsert(**kwargs)

    def list_running_by_project(self, project_id: str, kind: str) -> list[BackgroundJob]:
        return self.jobs.list_running_by_project(project_id, kind)


@dataclass
class ServiceContainer:
    project_service: ProjectService
    canon_service: CanonService
    artifact_service: ArtifactService
    chapter_sequence_service: ChapterSequenceService
    character_registry_service: CharacterRegistryService
    foreshadow_service: ForeshadowService
    agent_registry_service: AgentRegistryService
    agent_evaluation_service: AgentEvaluationService
    room_service: RoomService
    workflow_state_service: WorkflowStateService
    room_thread_service: RoomThreadService
    acceptance_checklist_service: AcceptanceChecklistService
    channel_post_service: ChannelPostService
    background_job_service: BackgroundJobService
    rollback_request_service: RollbackRequestService
    content_network_service: ContentNetworkService
    discussion_service: DiscussionService
    provenance_service: ProvenanceService

    def bootstrap_project(self, project_id: str) -> None:
        self.agent_registry_service.ensure_builtin_agents(project_id)
        self.room_service.ensure_default_rooms(project_id)
        workflow = build_workflow_state(0, 0, [], [])
        self.workflow_state_service.upsert(project_id, workflow, active_room_stage="stage1_world")
        for room in self.room_service.list_rooms(project_id):
            self.room_thread_service.ensure_thread(room)
        self.compute_room_workflows(project_id)

    def read_review_policy(self, project_id: str) -> dict[str, str]:
        persisted = self.workflow_state_service.get(project_id)
        return read_review_policy(persisted.metadata if persisted is not None else None)

    def _room_stage_review_records(self, project_id: str, persisted: Optional[WorkflowStateRecord]) -> dict[str, dict]:
        if persisted is None:
            return {}

        reviews: dict[str, dict] = {}
        raw_reviews = persisted.metadata.get("room_stage_reviews")
        if isinstance(raw_reviews, dict):
            for stage, payload in raw_reviews.items():
                if isinstance(payload, dict):
                    review = dict(payload)
                    basis_signature = str(review.get("basis_signature") or "").strip()
                    if basis_signature:
                        basis = self.acceptance_checklist_service.build_room_review_basis(project_id, str(stage))
                        is_current = basis["signature"] == basis_signature
                        review["basis"] = basis
                        review["basis_signature_current"] = basis["signature"]
                        review["is_current"] = is_current
                        review["status"] = "current" if is_current else "stale"
                        if not is_current:
                            review["allowed"] = False
                            review["quality_score"] = None
                            review["quality_reason"] = ""
                    else:
                        review.setdefault("is_current", True)
                        review.setdefault("status", "current")
                    reviews[str(stage)] = review

        stage_advance = persisted.metadata.get("stage_advance") or {}
        if isinstance(stage_advance, dict):
            from_stage = str(stage_advance.get("from_stage") or "").strip()
            if from_stage:
                review = dict(reviews.get(from_stage, {}))
                if stage_advance.get("quality_score") is not None:
                    review["quality_score"] = stage_advance.get("quality_score")
                if stage_advance.get("quality_reason") is not None:
                    review["quality_reason"] = stage_advance.get("quality_reason")
                if "allowed" in stage_advance:
                    review["allowed"] = bool(stage_advance.get("allowed"))
                if isinstance(stage_advance.get("missing_items"), list):
                    review["missing_items"] = list(stage_advance["missing_items"])
                if stage_advance.get("review_score") is not None:
                    review["review_score"] = stage_advance.get("review_score")
                if stage_advance.get("review_reason") is not None:
                    review["review_reason"] = stage_advance.get("review_reason")
                if "review_passed" in stage_advance:
                    review["review_passed"] = bool(stage_advance.get("review_passed"))
                if isinstance(stage_advance.get("review_gaps"), list):
                    review["review_gaps"] = list(stage_advance["review_gaps"])
                if stage_advance.get("basis_signature") is not None:
                    review["basis_signature"] = stage_advance.get("basis_signature")
                if stage_advance.get("review_source") is not None:
                    review["review_source"] = stage_advance.get("review_source")
                reviews[from_stage] = review

        return reviews

    def room_stage_reviews(self, project_id: str) -> dict[str, dict]:
        return self._room_stage_review_records(project_id, self.workflow_state_service.get(project_id))

    def _workflow_context(
        self,
        project_id: str,
    ) -> tuple[int, int, list[Artifact], list[ChapterRecord], dict, dict[str, dict], Optional[WorkflowStateRecord]]:
        canon_entries = self.canon_service.query_entries(project_id=project_id, limit=200)
        approved_canon = len([entry for entry in canon_entries if entry.status == "approved"])
        proposed_canon = len([entry for entry in canon_entries if entry.status == "proposed"])
        persisted = self.workflow_state_service.get(project_id)
        custom_required_items = {}
        if persisted is not None:
            custom_required_items = persisted.metadata.get("custom_required_items") or {}
        artifacts = self.artifact_service.list_project_artifacts(project_id)
        chapters = self.chapter_sequence_service.list_project_chapters(project_id)
        room_stage_reviews = self._room_stage_review_records(project_id, persisted)
        return approved_canon, proposed_canon, artifacts, chapters, custom_required_items, room_stage_reviews, persisted

    def _should_hold_room_focus(self, project_id: str, room_stage: str) -> bool:
        current_item = self.acceptance_checklist_service.current_item_for_room(project_id, room_stage)
        return current_item is not None and current_item.status in {"discussing", "review_pending"}

    def _resolve_stage_owner_name(self, project_id: str, stage: str | None) -> str | None:
        normalized_stage = str(stage or "").strip()
        if not normalized_stage:
            return None
        room = self.room_service.get_room_by_stage(project_id, normalized_stage)
        if room is None:
            return None
        owner = self.agent_registry_service.get_agent(room.owner_agent_id)
        return owner.name if owner is not None else None

    def _select_active_room_stage(
        self,
        project_id: str,
        workflow: WorkflowState,
        persisted: Optional[WorkflowStateRecord],
        acceptance_state: dict[str, Any] | None = None,
    ) -> str:
        target_stage = workflow_room_stage(workflow)
        if acceptance_state is not None:
            progression_target_stage = str(acceptance_state.get("project_summary", {}).get("current_room_stage") or "").strip()
            if progression_target_stage:
                target_stage = progression_target_stage
        if persisted is None:
            return target_stage

        persisted_stage = str(persisted.active_room_stage or "").strip()
        if not persisted_stage:
            return target_stage
        if self.room_service.get_room_by_stage(project_id, persisted_stage) is None:
            return target_stage
        if self._should_hold_room_focus(project_id, persisted_stage):
            return persisted_stage
        if room_stage_rank(persisted_stage) >= room_stage_rank(target_stage):
            return persisted_stage
        return target_stage

    def _build_acceptance_snapshot_from_room_workflows(
        self,
        project_id: str,
        room_workflows: dict[str, WorkflowState],
        *,
        rooms: list | None = None,
    ) -> dict[str, Any]:
        rooms = list(rooms or self.room_service.list_rooms(project_id))
        items = self.acceptance_checklist_service.list_items_by_project(project_id, include_archived=True)
        default_visible_items = [
            item for item in items if self.acceptance_checklist_service._item_is_default_visible(item)
        ]

        room_items_map: dict[str, list[AcceptanceItem]] = {room.stage: [] for room in rooms}
        for item in default_visible_items:
            room_items_map.setdefault(item.room_stage, []).append(item)

        results_by_item: dict[str, list[AcceptanceItemResult]] = {
            item.item_id: self.acceptance_checklist_service.list_results(item.item_id)
            for item in default_visible_items
        }
        system_checks_by_stage = {
            stage: {
                str(check.get("key")): dict(check)
                for check in workflow.stage_gate.get("checks", [])
                if isinstance(check, dict) and check.get("key")
            }
            for stage, workflow in room_workflows.items()
        }

        acceptance_items_by_room: dict[str, list[dict[str, Any]]] = {}
        acceptance_summary_by_room: dict[str, dict[str, Any]] = {}
        pending_room_stages: list[str] = []
        pending_room_stages_for_target_chapter: list[str] = []
        ready_room_stages_for_target_chapter: list[str] = []
        current_room_stage: Optional[str] = None
        current_item_id: Optional[str] = None
        target_chapter_number = max(
            (
                int(workflow.chapter_gate.get("target_chapter_number") or 0)
                for workflow in room_workflows.values()
                if isinstance(workflow.chapter_gate, dict)
            ),
            default=0,
        )

        for room in rooms:
            room_items = sorted(
                room_items_map.get(room.stage, []),
                key=lambda item: (ACCEPTANCE_PRIORITY.get(item.status, 99), item.sort_order, item.created_at),
            )
            active_room_items = [item for item in room_items if item.status != "archived"]
            open_items = [item for item in active_room_items if item.status in ACCEPTANCE_OPEN_STATUSES]
            lifecycle_open_items = [
                item
                for item in open_items
                if not (item.source_type == "system" and (item.has_history or item.latest_result_id))
            ]
            current_item = lifecycle_open_items[0] if lifecycle_open_items else (open_items[0] if open_items else None)
            room_workflow = room_workflows.get(room.stage)
            stage_gate_allowed = bool(room_workflow.stage_gate.get("allowed")) if room_workflow is not None else True
            stage_gate_allowed_for_target_chapter = stage_gate_allowed
            blocking_open_items = list(open_items)
            room_target_chapter_number = (
                int(room_workflow.chapter_gate.get("target_chapter_number") or 0)
                if room_workflow is not None and isinstance(room_workflow.chapter_gate, dict)
                else target_chapter_number
            )
            lifecycle_completed = stage_gate_allowed and not open_items
            ready_for_target_chapter = stage_gate_allowed_for_target_chapter and not blocking_open_items
            is_completed = lifecycle_completed

            if not lifecycle_completed:
                pending_room_stages.append(room.stage)
                if current_room_stage is None:
                    current_room_stage = room.stage
                    current_item_id = current_item.item_id if current_item is not None else None
            if ready_for_target_chapter:
                ready_room_stages_for_target_chapter.append(room.stage)
            else:
                pending_room_stages_for_target_chapter.append(room.stage)
                if current_room_stage is None:
                    current_room_stage = room.stage
                    current_item_id = current_item.item_id if current_item is not None else None

            payloads: list[dict[str, Any]] = []
            for item in room_items:
                item_results = results_by_item.get(item.item_id, [])
                payload = item.to_dict()
                payload["latest_result"] = item_results[0].to_dict() if item_results else None
                payload["results"] = [result.to_dict() for result in item_results]
                payload["system_check"] = system_checks_by_stage.get(room.stage, {}).get(item.source_key)
                payload["can_edit"] = item.source_type == "custom"
                payload["can_archive"] = item.source_type == "custom"
                payload["can_delete"] = item.source_type == "custom" and not item.has_history and not item_results
                payload["is_current"] = current_item is not None and current_item.item_id == item.item_id
                payloads.append(payload)

            acceptance_items_by_room[room.stage] = payloads
            acceptance_summary_by_room[room.stage] = {
                "room_stage": room.stage,
                "room_title": room.title,
                "total": len(active_room_items),
                "pending": len([item for item in active_room_items if item.status == "pending"]),
                "discussing": len([item for item in active_room_items if item.status == "discussing"]),
                "review_pending": len([item for item in active_room_items if item.status == "review_pending"]),
                "completed": len([item for item in active_room_items if item.status == "completed"]),
                "archived": len([item for item in room_items if item.status == "archived"]),
                "open_items": len(open_items),
                "stage_gate_allowed": stage_gate_allowed,
                "stage_gate_allowed_for_target_chapter": stage_gate_allowed_for_target_chapter,
                "lifecycle_completed": lifecycle_completed,
                "ready_for_target_chapter": ready_for_target_chapter,
                "target_chapter_number": room_target_chapter_number,
                "is_completed": is_completed,
                "current_item_id": current_item.item_id if current_item is not None else None,
            }

        project_summary = {
            "total_rooms": len(rooms),
            "completed_rooms": len(
                [room for room in rooms if acceptance_summary_by_room.get(room.stage, {}).get("is_completed")]
            ),
            "all_rooms_completed": len(rooms) > 0 and not pending_room_stages,
            "all_rooms_lifecycle_completed": len(rooms) > 0 and not pending_room_stages,
            "all_rooms_ready_for_target_chapter": len(rooms) > 0 and not pending_room_stages_for_target_chapter,
            "pending_room_stages": pending_room_stages,
            "pending_room_stages_for_target_chapter": pending_room_stages_for_target_chapter,
            "ready_room_stages_for_target_chapter": ready_room_stages_for_target_chapter,
            "current_room_stage": current_room_stage,
            "current_item_id": current_item_id,
            "room_order": [room.stage for room in rooms],
            "target_chapter_number": target_chapter_number,
        }

        return {
            "items_by_room": acceptance_items_by_room,
            "summary_by_room": acceptance_summary_by_room,
            "project_summary": project_summary,
        }

    def compute_progression_state(
        self,
        project_id: str,
        *,
        workflow: WorkflowState | None = None,
        acceptance_state: dict[str, Any] | None = None,
        rollback_summary: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        workflow = workflow or self.compute_workflow(project_id)
        acceptance_state = acceptance_state or self.build_acceptance_snapshot(project_id)
        rollback_summary = rollback_summary or self.rollback_request_service.summarize_project_requests(project_id)

        project_summary = acceptance_state.get("project_summary", {})
        pending_target = list(project_summary.get("pending_room_stages_for_target_chapter") or [])
        pending_lifecycle = list(project_summary.get("pending_room_stages") or [])
        rollback_blocking = list(rollback_summary.get("blocking_room_stages") or [])
        blocking_stage = rollback_summary.get("blocking_target_room_stage") or None
        if not blocking_stage:
            blocking_stage = pending_target[0] if pending_target else (pending_lifecycle[0] if pending_lifecycle else None)
        lead_stage = str(blocking_stage or project_summary.get("current_room_stage") or workflow_room_stage(workflow)).strip() or "stage1_world"

        can_generate_chapter = (
            bool(workflow.chapter_gate.get("allowed"))
            and bool(project_summary.get("all_rooms_ready_for_target_chapter"))
            and not rollback_blocking
        )
        chapter_execution_allowed = can_generate_chapter
        blocking_item_id = None
        if blocking_stage:
            blocking_item_id = acceptance_state.get("summary_by_room", {}).get(blocking_stage, {}).get("current_item_id")
        lead_agent = self._resolve_stage_owner_name(project_id, lead_stage)

        if rollback_summary.get("blocking_target_room_stage"):
            recommended_action = "当前存在回退阻塞，请先处理对应房间的回退请求。"
        elif blocking_stage == "stage1_world":
            recommended_action = "当前最优先是补齐大纲频道的当前验收项，让世界/大纲前置真正收口。"
        elif blocking_stage == "stage2_outline":
            recommended_action = "当前最优先是补齐细纲频道的当前验收项，先把这一章写什么彻底定稿。"
        elif blocking_stage == "stage3_director":
            recommended_action = "当前最优先是补齐导演频道的当前验收项，把执行约束和写作交接说明收口。"
        elif can_generate_chapter:
            recommended_action = f"前置阶段已收口，可以进入第 {project_summary.get('target_chapter_number') or workflow.next_chapter_number} 章执行。"
        else:
            recommended_action = workflow.recommended_action

        return {
            "current_lead_stage": lead_stage,
            "current_lead_agent": lead_agent,
            "blocking_room_stage": blocking_stage,
            "blocking_item_id": blocking_item_id,
            "target_chapter_number": project_summary.get("target_chapter_number") or workflow.next_chapter_number,
            "can_generate_chapter": can_generate_chapter,
            "chapter_execution_allowed": chapter_execution_allowed,
            "recommended_action": recommended_action,
        }

    def compute_workflow(self, project_id: str) -> WorkflowState:
        (
            approved_canon,
            proposed_canon,
            artifacts,
            chapters,
            custom_required_items,
            room_stage_reviews,
            persisted,
        ) = self._workflow_context(project_id)
        active_review = room_stage_reviews.get(persisted.active_room_stage, {}) if persisted is not None else {}
        quality_score = active_review.get("quality_score")
        quality_reason = active_review.get("quality_reason")

        # Derive stage_for_gate from artifact state so build_workflow_state can
        # correctly determine intermediate stages (ready_for_detail_outline,
        # ready_for_director_review) even on first compute before room stage
        # has been advanced in persisted state.
        artifact_set = {a.kind for a in artifacts}
        has_outline = "outline" in artifact_set
        next_chapter = max((c.chapter_number for c in chapters), default=0) + 1
        stage_for_gate = None
        if has_outline:
            has_chapter_plan = any(a.kind == "chapter_plan" and a.chapter_number == next_chapter for a in artifacts)
            if not has_chapter_plan:
                stage_for_gate = "stage2_outline"
            else:
                has_director_notes = any(a.kind == "director_notes" and a.chapter_number == next_chapter for a in artifacts)
                if not has_director_notes:
                    stage_for_gate = "stage3_director"

        workflow = build_workflow_state(
            approved_canon,
            proposed_canon,
            artifacts,
            chapters,
            custom_required_items=custom_required_items,
            quality_score=int(quality_score) if quality_score is not None else None,
            quality_reason=str(quality_reason) if quality_reason is not None else None,
            stage_for_gate=stage_for_gate,
        )
        room_workflows = build_room_workflows(
            approved_canon,
            proposed_canon,
            artifacts,
            chapters,
            custom_required_items=custom_required_items,
            quality_reviews_by_stage=room_stage_reviews,
        )
        self.acceptance_checklist_service.sync_system_items(
            project_id,
            room_workflows,
            custom_required_items=custom_required_items,
            review_policy=read_review_policy(persisted.metadata if persisted is not None else None),
        )
        rooms = self.room_service.list_rooms(project_id)
        acceptance_state = self._build_acceptance_snapshot_from_room_workflows(project_id, room_workflows, rooms=rooms)
        progression = self.compute_progression_state(
            project_id,
            workflow=workflow,
            acceptance_state=acceptance_state,
        )
        target_room_stage = str(progression.get("current_lead_stage") or workflow_room_stage(workflow)).strip() or workflow_room_stage(workflow)
        if target_room_stage in room_workflows:
            workflow.stage_gate = dict(room_workflows[target_room_stage].stage_gate)
        workflow.recommended_action = str(progression.get("recommended_action") or workflow.recommended_action)

        active_room_stage = self._select_active_room_stage(project_id, workflow, persisted, acceptance_state=acceptance_state)
        rollback_focus_stage = self.rollback_request_service.focus_room_stage(project_id)
        if rollback_focus_stage:
            active_room_stage = rollback_focus_stage
        self.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage=active_room_stage,
        )
        return workflow

    def compute_room_workflows(self, project_id: str) -> dict[str, WorkflowState]:
        (
            approved_canon,
            proposed_canon,
            artifacts,
            chapters,
            custom_required_items,
            room_stage_reviews,
            persisted,
        ) = self._workflow_context(project_id)

        # Auto-link: for stages without quality data, derive from completed
        # acceptance item reviews (same quality concept). Only fire when no
        # open items exist — otherwise the current item needs explicit handling.
        _rooms = self.room_service.list_rooms(project_id)
        for _room in _rooms:
            _stage = _room.stage
            if _stage in room_stage_reviews and room_stage_reviews[_stage].get("quality_score") is not None:
                continue
            # Check for genuine open items (excluding recreated system quality
            # items that were already completed and reviewed before).
            _active_items = self.acceptance_checklist_service.list_items_by_room(project_id, _stage, include_archived=False)
            _real_open = [
                _i for _i in _active_items
                if _i.status in ACCEPTANCE_OPEN_STATUSES
                and not (_i.source_type == "system" and (_i.has_history or _i.latest_result_id))
            ]
            if _real_open:
                continue
            _completed = []
            for _item in _active_items:
                if _item.status == "completed" and _item.latest_result_id:
                    _result = self.acceptance_checklist_service.results.get(_item.latest_result_id)
                    if _result and _result.review_passed and _result.review_score is not None:
                        _completed.append((_result.review_score, _result.review_reason or ""))
            if _completed:
                _latest_score, _latest_reason = _completed[-1]
                room_stage_reviews[_stage] = {
                    "quality_score": _latest_score,
                    "quality_reason": _latest_reason,
                }

        room_workflows = build_room_workflows(
            approved_canon,
            proposed_canon,
            artifacts,
            chapters,
            custom_required_items=custom_required_items,
            quality_reviews_by_stage=room_stage_reviews,
        )
        self.acceptance_checklist_service.sync_system_items(
            project_id,
            room_workflows,
            custom_required_items=custom_required_items,
            review_policy=read_review_policy(persisted.metadata if persisted is not None else None),
        )
        return room_workflows

    def compute_room_gate_summary(self, project_id: str) -> dict:
        return room_gate_summary(self.compute_room_workflows(project_id))

    def build_acceptance_snapshot(self, project_id: str) -> dict[str, Any]:
        room_workflows = self.compute_room_workflows(project_id)
        return self._build_acceptance_snapshot_from_room_workflows(project_id, room_workflows)

    def summarize_project_state(self, project_id: str) -> dict:
        project = self.project_service.get_project(project_id)
        canon_entries = self.canon_service.query_entries(project_id=project_id, limit=200)
        artifacts = self.artifact_service.list_project_artifacts(project_id)
        chapters = self.chapter_sequence_service.list_project_chapters(project_id)
        characters = self.character_registry_service.list_project_characters(project_id)
        foreshadows = self.foreshadow_service.list_project_foreshadows(project_id)
        agents = self.agent_registry_service.list_project_agents(project_id)
        rooms = self.room_service.list_rooms(project_id)
        open_foreshadows = [entry for entry in foreshadows if entry.status == "open"]
        drafted_chapters = [chapter for chapter in chapters if chapter.status == "drafted"]
        low_score_agents = [
            agent
            for agent in agents
            if agent.kind != "meta" and float(agent.metadata.get("quality_score", 75.0)) < 60.0
        ]
        warnings: list[str] = []
        if any(entry.status == "approved" for entry in canon_entries) and not any(artifact.kind == "outline" for artifact in artifacts):
            warnings.append("已确认设定存在，但还没有正式大纲。")
        if drafted_chapters and not characters:
            warnings.append("已经开始产出章节，但角色档案仍为空。")
        if len(open_foreshadows) > max(3, len(drafted_chapters) + 1):
            warnings.append("未回收伏笔较多，建议先安排回收节奏再继续扩写。")
        workflow = self.compute_workflow(project_id)
        persisted_state = self.workflow_state_service.get(project_id)
        return {
            "project": project.to_dict() if project else None,
            "canon": {
                "approved": len([entry for entry in canon_entries if entry.status == "approved"]),
                "proposed": len([entry for entry in canon_entries if entry.status == "proposed"]),
                "total": len(canon_entries),
            },
            "artifacts": [artifact.to_dict() for artifact in artifacts],
            "chapters": [chapter.to_dict() for chapter in chapters],
            "characters": [character.to_dict() for character in characters],
            "foreshadows": [foreshadow.to_dict() for foreshadow in foreshadows],
            "agents": [agent.to_dict() for agent in agents],
            "agent_health": [
                {
                    "agent_id": agent.agent_id,
                    "name": agent.name,
                    "label": agent.label,
                    "kind": agent.kind,
                    "quality_score": float(agent.metadata.get("quality_score", 75.0)),
                    "evaluation_count": int(agent.metadata.get("evaluation_count", 0)),
                    "optimized_from_evaluation": agent.metadata.get("optimized_from_evaluation"),
                    "last_recommendations": agent.metadata.get("last_recommendations"),
                }
                for agent in agents
                if agent.kind != "meta"
            ],
            "consistency": {
                "open_foreshadows": len(open_foreshadows),
                "characters": len(characters),
                "chapters": len(chapters),
                "drafted_chapters": len(drafted_chapters),
                "next_chapter_number": workflow.next_chapter_number,
                "warning_count": len(warnings),
                "warnings": warnings,
                "low_score_agents": [
                    {
                        "agent_id": agent.agent_id,
                        "name": agent.name,
                        "label": agent.label,
                        "quality_score": float(agent.metadata.get("quality_score", 75.0)),
                    }
                    for agent in low_score_agents
                ],
            },
            "workflow_state": workflow.to_dict(),
            "persisted_workflow_state": persisted_state.to_dict() if persisted_state is not None else None,
            "rooms": [room.to_dict() for room in rooms],
            "room_threads": [
                thread.to_dict()
                for room in rooms
                if (thread := self.room_thread_service.get_by_stage(project_id, room.stage)) is not None
            ],
        }

    def ensure_content_network(self, project_id: str) -> dict[str, Any]:
        return self.content_network_service.snapshot_payload(project_id)

    def mark_content_network_dirty(self, project_id: str) -> None:
        self.content_network_service.mark_project_dirty(project_id)


__all__ = [
    "BackgroundJobService",
    "ServiceContainer",
]
