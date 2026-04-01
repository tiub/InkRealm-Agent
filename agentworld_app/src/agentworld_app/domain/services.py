from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Optional

from agentflow.id_generator import IDGenerator

from .models import (
    AcceptanceItem,
    AcceptanceItemResult,
    AgentEvaluation,
    AgentProfile,
    Artifact,
    BackgroundJob,
    CanonEntry,
    ChapterRecord,
    CharacterProfile,
    ForeshadowEntry,
    NovelProject,
    Room,
    WorkflowStateRecord,
)
from .presets import (
    BUILTIN_AGENT_SPECS,
    DEFAULT_ROOM_SPECS,
    SPECIALIST_LIBRARY,
    detect_specialties,
    estimate_request_complexity,
    scoped_agent_id,
    slugify,
)
from .workflow import (
    ARTIFACT_RULES,
    GATE_THRESHOLD,
    ROOM_STAGE_SEQUENCE,
    STAGE_REQUIREMENTS,
    WorkflowState,
    build_room_workflows,
    build_workflow_state,
    room_gate_summary,
    workflow_room_stage,
)
from ..storage.repositories import (
    AcceptanceItemRepository,
    AcceptanceItemResultRepository,
    AgentEvaluationRepository,
    AgentProfileRepository,
    ArtifactRepository,
    BackgroundJobRepository,
    CanonRepository,
    ChapterRepository,
    CharacterProfileRepository,
    ForeshadowRepository,
    ProjectRepository,
    RoomMemberRepository,
    RoomRepository,
    RoomThreadRepository,
    WorkflowStateRepository,
)


def _parse_chapter_number(value: str) -> Optional[int]:
    digits_match = re.search(r"第\s*(\d+)\s*章", value)
    if digits_match:
        return int(digits_match.group(1))
    return None


def _merge_score(previous_score: float, new_score: int, evaluation_count: int) -> float:
    if evaluation_count <= 0:
        return float(new_score)
    return round(((previous_score * evaluation_count) + new_score) / (evaluation_count + 1), 2)


ROOM_STAGE_ORDER = {
    "stage1_world": 0,
    "stage2_outline": 1,
    "stage3_director": 2,
}

SYSTEM_ROOM_SORT_ORDER = {
    "stage1_world": 100,
    "stage2_outline": 200,
    "stage3_director": 300,
}

ACCEPTANCE_OPEN_STATUSES = {"pending", "discussing", "review_pending"}
ACCEPTANCE_PRIORITY = {
    "discussing": 0,
    "review_pending": 1,
    "pending": 2,
    "completed": 3,
    "archived": 4,
}


def room_stage_rank(stage: str) -> int:
    return ROOM_STAGE_ORDER.get(stage, 0)


class ProjectService:
    def __init__(self, projects: ProjectRepository):
        self.projects = projects

    def create_project(self, title: str, genre: str, premise: str) -> NovelProject:
        return self.projects.create(title=title, genre=genre, premise=premise)

    def get_project(self, project_id: str) -> Optional[NovelProject]:
        return self.projects.get(project_id)

    def list_projects(self) -> list[NovelProject]:
        return self.projects.list()

    def delete_project(self, project_id: str) -> bool:
        return self.projects.delete(project_id)


class CanonService:
    def __init__(self, canon: CanonRepository):
        self.canon = canon

    def publish_entry(
        self,
        project_id: str,
        category: str,
        title: str,
        content: str,
        source_chain_id: Optional[str] = None,
        source_packet_id: Optional[str] = None,
    ) -> CanonEntry:
        return self.canon.add_entry(
            project_id=project_id,
            category=category,
            title=title,
            content=content,
            status="proposed",
            source_chain_id=source_chain_id,
            source_packet_id=source_packet_id,
        )

    def query_entries(
        self,
        project_id: str,
        status: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 20,
    ) -> list[CanonEntry]:
        return self.canon.list_entries(project_id=project_id, status=status, category=category, limit=limit)

    def approve_all(self, project_id: str) -> int:
        return self.canon.approve_all(project_id)

    def update_entry_status(self, canon_id: str, status: str) -> Optional[CanonEntry]:
        return self.canon.update_status(canon_id=canon_id, status=status)


class ArtifactService:
    def __init__(self, artifacts: ArtifactRepository):
        self.artifacts = artifacts

    def save_artifact(
        self,
        project_id: str,
        kind: str,
        title: str,
        content: str,
        source_chain_id: Optional[str],
        created_by: str,
        metadata: Optional[dict] = None,
        *,
        source_packet_id: Optional[str] = None,
        chapter_number: Optional[int] = None,
        volume_number: Optional[int] = None,
        room_stage: Optional[str] = None,
    ) -> Artifact:
        return self.artifacts.save(
            project_id=project_id,
            kind=kind,
            title=title,
            content=content,
            source_chain_id=source_chain_id,
            created_by=created_by,
            metadata=metadata,
            source_packet_id=source_packet_id,
            chapter_number=chapter_number,
            volume_number=volume_number,
            room_stage=room_stage,
        )

    def load_latest_artifact(
        self,
        project_id: str,
        kind: str,
        *,
        chapter_number: Optional[int] = None,
        volume_number: Optional[int] = None,
    ) -> Optional[Artifact]:
        return self.artifacts.latest(
            project_id=project_id,
            kind=kind,
            chapter_number=chapter_number,
            volume_number=volume_number,
        )

    def list_project_artifacts(self, project_id: str) -> list[Artifact]:
        return self.artifacts.list_by_project(project_id)


class ChapterSequenceService:
    def __init__(self, chapters: ChapterRepository):
        self.chapters = chapters

    def record_artifact(
        self,
        project_id: str,
        artifact: Artifact,
        chapter_number: Optional[int] = None,
        chapter_title: Optional[str] = None,
        volume_number: int = 1,
    ) -> Optional[ChapterRecord]:
        if artifact.kind not in {"chapter_brief", "chapter_draft"}:
            return None
        resolved_chapter_number = chapter_number or artifact.chapter_number or _parse_chapter_number(artifact.title)
        if resolved_chapter_number is None:
            return None
        resolved_volume_number = artifact.volume_number or volume_number
        metadata = dict(artifact.metadata)
        metadata.setdefault("artifact_kinds", [])
        if artifact.kind not in metadata["artifact_kinds"]:
            metadata["artifact_kinds"].append(artifact.kind)
        status = "briefed" if artifact.kind == "chapter_brief" else "drafted"
        return self.chapters.save_or_update(
            project_id=project_id,
            volume_number=resolved_volume_number,
            chapter_number=resolved_chapter_number,
            title=(chapter_title or artifact.title or f"第{resolved_chapter_number}章").strip(),
            status=status,
            brief_artifact_id=artifact.artifact_id if artifact.kind == "chapter_brief" else None,
            draft_artifact_id=artifact.artifact_id if artifact.kind == "chapter_draft" else None,
            metadata=metadata,
        )

    def list_project_chapters(self, project_id: str) -> list[ChapterRecord]:
        return self.chapters.list_by_project(project_id)

    def next_chapter_number(self, project_id: str) -> int:
        chapters = self.list_project_chapters(project_id)
        if not chapters:
            return 1
        return max(chapter.chapter_number for chapter in chapters) + 1


class CharacterRegistryService:
    def __init__(self, characters: CharacterProfileRepository):
        self.characters = characters

    def upsert_character(
        self,
        project_id: str,
        name: str,
        role: str,
        summary: str,
        status: str = "active",
        metadata: Optional[dict] = None,
    ) -> CharacterProfile:
        return self.characters.upsert(
            project_id=project_id,
            name=name,
            role=role,
            summary=summary,
            status=status,
            metadata=metadata,
        )

    def list_project_characters(self, project_id: str) -> list[CharacterProfile]:
        return self.characters.list_by_project(project_id)


class ForeshadowService:
    def __init__(self, foreshadows: ForeshadowRepository):
        self.foreshadows = foreshadows

    def create_foreshadow(
        self,
        project_id: str,
        title: str,
        setup: str,
        payoff_target: str,
        status: str = "open",
        source_chapter_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> ForeshadowEntry:
        return self.foreshadows.create(
            project_id=project_id,
            title=title,
            setup=setup,
            payoff_target=payoff_target,
            status=status,
            source_chapter_id=source_chapter_id,
            metadata=metadata,
        )

    def list_project_foreshadows(self, project_id: str, status: Optional[str] = None) -> list[ForeshadowEntry]:
        return self.foreshadows.list_by_project(project_id, status=status)

    def resolve_foreshadow(
        self,
        foreshadow_id: str,
        status: str = "paid_off",
        source_chapter_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> Optional[ForeshadowEntry]:
        return self.foreshadows.update_status(
            foreshadow_id=foreshadow_id,
            status=status,
            source_chapter_id=source_chapter_id,
            metadata=metadata,
        )


class AgentRegistryService:
    def __init__(self, agents: AgentProfileRepository):
        self.agents = agents

    def ensure_builtin_agents(self, project_id: str) -> list[AgentProfile]:
        existing_names = {agent.name for agent in self.agents.list_by_project(project_id)}
        created: list[AgentProfile] = []
        for spec in BUILTIN_AGENT_SPECS:
            if spec["name"] in existing_names:
                continue
            created.append(
                self.agents.create(
                    project_id=project_id,
                    agent_id=scoped_agent_id(project_id, spec["name"]),
                    name=spec["name"],
                    label=spec["label"],
                    description=spec["description"],
                    kind=spec["kind"],
                    source="builtin",
                    metadata={
                        "quality_score": 75.0,
                        "evaluation_count": 0,
                    },
                )
            )
        return created

    def list_project_agents(self, project_id: str) -> list[AgentProfile]:
        return self.agents.list_by_project(project_id)

    def get_agent(self, agent_id: str) -> Optional[AgentProfile]:
        return self.agents.get(agent_id)

    def get_agent_by_name(self, project_id: str, name: str) -> Optional[AgentProfile]:
        return self.agents.get_by_project_name(project_id, name)

    def create_agent(
        self,
        project_id: str,
        name: str,
        label: str,
        description: str,
        kind: str = "specialist",
        system_prompt: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> AgentProfile:
        normalized_name = name.strip().lower().replace(" ", "_")
        if not normalized_name:
            raise ValueError("Agent name cannot be empty.")
        logical_name = normalized_name if normalized_name.endswith("_agent") else f"{normalized_name}_agent"
        existing = self.agents.get_by_project_name(project_id, logical_name)
        if existing is not None:
            raise ValueError(f"Agent already exists: {logical_name}")
        return self.agents.create(
            project_id=project_id,
            agent_id=scoped_agent_id(project_id, logical_name),
            name=logical_name,
            label=label.strip() or logical_name,
            description=description.strip(),
            kind=kind,
            source="user_created",
            system_prompt=system_prompt,
            metadata={
                "quality_score": 75.0,
                "evaluation_count": 0,
                **(metadata or {}),
            },
        )

    def update_agent(self, agent_id: str, **kwargs) -> Optional[AgentProfile]:
        return self.agents.update(agent_id, **kwargs)

    def ensure_specialists_for_request(
        self,
        project: Optional[NovelProject],
        project_id: str,
        room_stage: str,
        request: str,
        room_service: "RoomService",
        expected_output_chars: Optional[int] = None,
        force: bool = False,
    ) -> dict:
        complexity_score = estimate_request_complexity(request, expected_output_chars=expected_output_chars)
        specialties = detect_specialties(project, request)
        if not (force or complexity_score >= 65 or specialties):
            return {
                "complexity_score": complexity_score,
                "threshold_hit": False,
                "specialties": specialties,
                "created_agents": [],
                "invited_agents": [],
            }
        created_agents: list[AgentProfile] = []
        invited_agents: list[AgentProfile] = []
        for specialty in specialties:
            spec = SPECIALIST_LIBRARY.get(specialty)
            if spec is None:
                continue
            existing = next(
                (
                    agent
                    for agent in self.list_project_agents(project_id)
                    if agent.metadata.get("specialty") == specialty or agent.name == f"{spec['name']}_agent"
                ),
                None,
            )
            if existing is None:
                existing = self.create_agent(
                    project_id=project_id,
                    name=spec["name"],
                    label=spec["label"],
                    description=spec["description"],
                    kind=spec["kind"],
                    system_prompt=spec["prompt"],
                    metadata={"specialty": specialty, "managed_by": "agent_optimizer_agent"},
                )
                created_agents.append(existing)
            try:
                invited_agents.append(room_service.invite_agent(project_id, room_stage, existing.agent_id))
            except ValueError:
                continue
        return {
            "complexity_score": complexity_score,
            "threshold_hit": True,
            "specialties": specialties,
            "created_agents": [agent.to_dict() for agent in created_agents],
            "invited_agents": [agent.to_dict() for agent in invited_agents],
        }


class AgentEvaluationService:
    def __init__(self, evaluations: AgentEvaluationRepository, agents: AgentRegistryService):
        self.evaluations = evaluations
        self.agents = agents

    def review_agent(
        self,
        project_id: str,
        *,
        agent_id: str,
        score: int,
        strengths: str,
        weaknesses: str,
        recommendations: str,
        evaluator_agent_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> AgentEvaluation:
        evaluation = self.evaluations.create(
            project_id=project_id,
            agent_id=agent_id,
            evaluator_agent_id=evaluator_agent_id,
            score=max(0, min(100, score)),
            strengths=strengths.strip(),
            weaknesses=weaknesses.strip(),
            recommendations=recommendations.strip(),
            metadata=metadata,
        )
        profile = self.agents.get_agent(agent_id)
        if profile is not None:
            current_score = float(profile.metadata.get("quality_score", 75.0))
            evaluation_count = int(profile.metadata.get("evaluation_count", 0))
            merged_score = _merge_score(current_score, evaluation.score, evaluation_count)
            self.agents.update_agent(
                agent_id,
                metadata={
                    "quality_score": merged_score,
                    "evaluation_count": evaluation_count + 1,
                    "last_evaluation_score": evaluation.score,
                    "last_evaluation_at": evaluation.created_at.isoformat(),
                    "last_recommendations": evaluation.recommendations,
                },
            )
        return evaluation

    def latest_for_agent(self, project_id: str, agent_id: str) -> Optional[AgentEvaluation]:
        return self.evaluations.latest_for_agent(project_id, agent_id)

    def list_for_agent(self, project_id: str, agent_id: str, limit: int = 20) -> list[AgentEvaluation]:
        return self.evaluations.list_by_agent(project_id, agent_id, limit=limit)

    def optimize_agent(self, project_id: str, agent_id: str, extra_guidance: str = "") -> Optional[AgentProfile]:
        profile = self.agents.get_agent(agent_id)
        if profile is None or profile.project_id != project_id:
            return None
        latest = self.latest_for_agent(project_id, agent_id)
        if latest is None:
            return profile
        optimization_block = (
            "\n\n[Optimization Notes]\n"
            f"Strengths: {latest.strengths}\n"
            f"Weaknesses: {latest.weaknesses}\n"
            f"Recommendations: {latest.recommendations}\n"
        )
        if extra_guidance.strip():
            optimization_block += f"Extra guidance: {extra_guidance.strip()}\n"
        return self.agents.update_agent(
            agent_id,
            system_prompt=((profile.system_prompt or "") + optimization_block).strip(),
            metadata={
                "optimized_at": latest.created_at.isoformat(),
                "optimized_from_evaluation": latest.evaluation_id,
                "optimizer_agent": "agent_optimizer_agent",
            },
        )


class RoomService:
    def __init__(self, rooms: RoomRepository, room_members: RoomMemberRepository, agents: AgentRegistryService):
        self.rooms = rooms
        self.room_members = room_members
        self.agents = agents

    def ensure_default_rooms(self, project_id: str) -> list[Room]:
        self.agents.ensure_builtin_agents(project_id)
        existing = {room.stage: room for room in self.rooms.list_by_project(project_id)}
        created: list[Room] = []
        for spec in DEFAULT_ROOM_SPECS:
            owner = self.agents.get_agent_by_name(project_id, spec["owner_agent_name"])
            if owner is None:
                raise ValueError(f"Builtin owner agent missing for room bootstrap: {spec['owner_agent_name']}")
            room = existing.get(spec["stage"])
            if room is None:
                room = self.rooms.create(
                    project_id=project_id,
                    stage=spec["stage"],
                    title=spec["title"],
                    description=spec["description"],
                    owner_agent_id=owner.agent_id,
                    sort_order=SYSTEM_ROOM_SORT_ORDER.get(spec["stage"]),
                )
                created.append(room)
            self.room_members.add_member(room.room_id, owner.agent_id, role="owner")
        return created

    def create_room(
        self,
        project_id: str,
        title: str,
        description: str = "",
        owner_agent_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> Room:
        self.ensure_default_rooms(project_id)
        owner = self.agents.get_agent(owner_agent_id) if owner_agent_id else self.agents.get_agent_by_name(project_id, "world_spirit_agent")
        if owner is None or owner.project_id != project_id:
            raise ValueError("Unknown owner agent for project.")
        normalized_title = title.strip()
        if not normalized_title:
            raise ValueError("Room title cannot be empty.")
        requested_stage = stage or f"custom_{slugify(normalized_title)}"
        existing_stages = {room.stage for room in self.rooms.list_by_project(project_id)}
        if requested_stage in existing_stages:
            index = 2
            while f"{requested_stage}_{index}" in existing_stages:
                index += 1
            requested_stage = f"{requested_stage}_{index}"
        room = self.rooms.create(
            project_id=project_id,
            stage=requested_stage,
            title=normalized_title,
            description=description.strip(),
            owner_agent_id=owner.agent_id,
        )
        self.room_members.add_member(room.room_id, owner.agent_id, role="owner")
        return room

    def list_rooms(self, project_id: str) -> list[Room]:
        return self.rooms.list_by_project(project_id)

    def reorder_rooms(self, project_id: str, ordered_room_ids: list[str]) -> list[Room]:
        self.ensure_default_rooms(project_id)
        return self.rooms.reorder(project_id, ordered_room_ids)

    def get_room_by_stage(self, project_id: str, stage: str) -> Optional[Room]:
        return self.rooms.get_by_stage(project_id, stage)

    def list_room_members(self, room_id: str) -> list[AgentProfile]:
        profiles: list[AgentProfile] = []
        for membership in self.room_members.list_members(room_id):
            profile = self.agents.get_agent(membership.agent_id)
            if profile is not None:
                profiles.append(profile)
        return profiles

    def list_invitable_agents(self, project_id: str, room_id: str) -> list[AgentProfile]:
        member_ids = {membership.agent_id for membership in self.room_members.list_members(room_id)}
        return [
            agent
            for agent in self.agents.list_project_agents(project_id)
            if agent.agent_id not in member_ids and agent.kind != "meta"
        ]

    def invite_agent(self, project_id: str, stage: str, agent_id: str, role: str = "member") -> AgentProfile:
        room = self.get_room_by_stage(project_id, stage)
        if room is None:
            raise ValueError(f"Unknown room stage: {stage}")
        agent = self.agents.get_agent(agent_id)
        if agent is None or agent.project_id != project_id:
            raise ValueError(f"Unknown agent_id for project: {agent_id}")
        self.room_members.add_member(room.room_id, agent_id, role=role)
        return agent


class WorkflowStateService:
    def __init__(self, workflow_states: WorkflowStateRepository):
        self.workflow_states = workflow_states

    def get(self, project_id: str) -> Optional[WorkflowStateRecord]:
        return self.workflow_states.get(project_id)

    def upsert(self, project_id: str, workflow: WorkflowState, active_room_stage: Optional[str] = None, metadata: Optional[dict] = None) -> WorkflowStateRecord:
        return self.workflow_states.upsert(
            project_id=project_id,
            current_stage=workflow.stage,
            active_room_stage=active_room_stage or workflow_room_stage(workflow),
            status="active",
            metadata=metadata,
        )


class RoomThreadService:
    def __init__(self, room_threads: RoomThreadRepository):
        self.room_threads = room_threads

    def get_by_stage(self, project_id: str, stage: str):
        return self.room_threads.get_by_project_stage(project_id, stage)

    def ensure_thread(self, room: Room, chain_id: Optional[str] = None) -> None:
        existing = self.room_threads.get(room.room_id)
        if existing is not None:
            return
        self.room_threads.upsert(
            room_id=room.room_id,
            project_id=room.project_id,
            stage=room.stage,
            current_chain_id=chain_id or IDGenerator.generate_chain_id(),
        )

    def switch_chain(self, room: Room, current_chain_id: str, previous_chain_id: Optional[str] = None, metadata: Optional[dict] = None) -> None:
        self.room_threads.upsert(
            room_id=room.room_id,
            project_id=room.project_id,
            stage=room.stage,
            current_chain_id=current_chain_id,
            previous_chain_id=previous_chain_id,
            metadata=metadata,
        )


class AcceptanceChecklistService:
    def __init__(
        self,
        items: AcceptanceItemRepository,
        results: AcceptanceItemResultRepository,
        rooms: RoomService,
    ):
        self.items = items
        self.results = results
        self.rooms = rooms

    def _system_template_checks(self, room_stage: str, custom_required_items: Optional[list[str]] = None) -> list[dict[str, Any]]:
        artifact_kind = STAGE_REQUIREMENTS.get(room_stage)
        if artifact_kind is None:
            return []
        rule = ARTIFACT_RULES[artifact_kind]
        checks: list[dict[str, Any]] = [
            {
                "key": f"{artifact_kind}.presence",
                "label": rule["label"],
                "passed": False,
                "category": "presence",
                "reason": f"需要先具备 {rule['label']} 这一产物。",
                "expected": "present",
                "actual": "missing",
                "action": artifact_kind,
            },
            {
                "key": f"{artifact_kind}.length",
                "label": "长度",
                "passed": False,
                "category": "length",
                "reason": f"需要达到最少 {int(rule['min_length'])} 字的有效内容。",
                "expected": int(rule["min_length"]),
                "actual": None,
                "action": artifact_kind,
            },
        ]

        for block_key, block_rule in rule["content_blocks"].items():
            keywords = [str(keyword).strip() for keyword in block_rule["keywords"] if str(keyword).strip()]
            checks.append(
                {
                    "key": f"{artifact_kind}.{block_key}",
                    "label": block_rule["label"],
                    "passed": False,
                    "category": "content_block",
                    "reason": f"需要覆盖内容块：{block_rule['label']}。",
                    "expected": keywords,
                    "actual": None,
                    "action": artifact_kind,
                }
            )

        for index, required_text in enumerate(custom_required_items or [], start=1):
            normalized = str(required_text or "").strip()
            if not normalized:
                continue
            checks.append(
                {
                    "key": f"{artifact_kind}.custom_required.{index}",
                    "label": f"自定义要求 {index}",
                    "passed": False,
                    "category": "content_block",
                    "reason": f"需要覆盖自定义要求：{normalized}",
                    "expected": normalized,
                    "actual": None,
                    "action": artifact_kind,
                }
            )

        checks.extend(
            [
                {
                    "key": f"{artifact_kind}.keyword_hits",
                    "label": "关键词命中",
                    "passed": False,
                    "category": "keyword",
                    "reason": "需要达到该阶段最少的内容块命中数。",
                    "expected": int(rule.get("min_keyword_hits", len(rule["content_blocks"]))),
                    "actual": 0,
                    "action": artifact_kind,
                },
                {
                    "key": f"{artifact_kind}.quality",
                    "label": "质量评分",
                    "passed": False,
                    "category": "quality",
                    "reason": f"需要有复核评分，且分数不低于 {GATE_THRESHOLD}。",
                    "expected": GATE_THRESHOLD,
                    "actual": None,
                    "action": artifact_kind,
                },
            ]
        )
        return checks

    def _merged_system_checks(
        self,
        room_stage: str,
        workflow: Optional[WorkflowState],
        custom_required_items: Optional[list[str]] = None,
    ) -> list[dict[str, Any]]:
        templates = self._system_template_checks(room_stage, custom_required_items=custom_required_items)
        actual_checks = {}
        if workflow is not None:
            for check in workflow.stage_gate.get("checks", []):
                if isinstance(check, dict) and check.get("key"):
                    actual_checks[str(check["key"])] = dict(check)

        merged: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        for template in templates:
            key = str(template["key"])
            payload = dict(template)
            if key in actual_checks:
                payload.update(actual_checks.pop(key))
            merged.append(payload)
            seen_keys.add(key)

        for key, payload in actual_checks.items():
            if key in seen_keys:
                continue
            merged.append(dict(payload))
        return merged

    def _criteria_payload(self, check: dict[str, Any]) -> list[dict[str, Any]]:
        return [
            {
                "category": check.get("category"),
                "expected": check.get("expected"),
                "action": check.get("action"),
            }
        ]

    def _expected_result_text(self, check: dict[str, Any]) -> str:
        expected = check.get("expected")
        if isinstance(expected, list):
            return "需要覆盖：" + "、".join(str(item) for item in expected if str(item).strip())
        if expected is None:
            return ""
        return str(expected)

    def _discussion_direction_text(self, room_stage: str, check: dict[str, Any]) -> str:
        category = str(check.get("category") or "")
        artifact_kind = str(check.get("action") or STAGE_REQUIREMENTS.get(room_stage) or "").strip()
        if category == "presence":
            return f"优先补齐 {artifact_kind} 这一阶段产物，再继续往下讨论。"
        if category == "quality":
            return "围绕结果完整性、质量分数和缺口进行复核，再决定是否完结。"
        if category == "length":
            return "补足内容深度与结构展开，避免只有标题级结论。"
        if category == "keyword":
            return "补齐关键结构块，确保该阶段的核心信息都被覆盖。"
        return "围绕该验收物缺口继续讨论，直到能写出满足要求的结果。"

    def sync_system_items(
        self,
        project_id: str,
        room_workflows: dict[str, WorkflowState],
        *,
        custom_required_items: Optional[dict[str, list[str]]] = None,
    ) -> list[AcceptanceItem]:
        existing_items = self.items.list_by_project(project_id, include_archived=True)
        existing_by_key = {
            (item.room_stage, item.source_key): item
            for item in existing_items
            if item.source_type == "system"
        }
        desired_keys: set[tuple[str, str]] = set()

        for room in self.rooms.list_rooms(project_id):
            if room.stage not in STAGE_REQUIREMENTS:
                continue
            artifact_kind = STAGE_REQUIREMENTS[room.stage]
            checks = self._merged_system_checks(
                room.stage,
                room_workflows.get(room.stage),
                custom_required_items=(custom_required_items or {}).get(artifact_kind, []),
            )
            for index, check in enumerate(checks, start=1):
                source_key = str(check["key"])
                desired_key = (room.stage, source_key)
                desired_keys.add(desired_key)
                existing = existing_by_key.get(desired_key)
                passed = bool(check.get("passed"))
                if passed:
                    status = "completed"
                elif existing is not None and existing.status in {"discussing", "review_pending"}:
                    status = existing.status
                else:
                    status = "pending"

                payload = {
                    "title": str(check.get("label") or source_key),
                    "supplemental_content": str(check.get("reason") or ""),
                    "expected_result": self._expected_result_text(check),
                    "discussion_direction": self._discussion_direction_text(room.stage, check),
                    "acceptance_criteria": self._criteria_payload(check),
                    "status": status,
                    "sort_order": index * 10,
                    "has_history": existing.has_history if existing is not None else False,
                }
                if existing is None:
                    self.items.create(
                        project_id=project_id,
                        room_stage=room.stage,
                        source_type="system",
                        source_key=source_key,
                        latest_result_id=None,
                        **payload,
                    )
                else:
                    self.items.update(existing.item_id, **payload)

        for item in existing_items:
            if item.source_type != "system":
                continue
            if (item.room_stage, item.source_key) in desired_keys:
                continue
            self.items.update(item.item_id, status="archived")

        return self.items.list_by_project(project_id, include_archived=True)

    def list_items_by_project(self, project_id: str, include_archived: bool = True) -> list[AcceptanceItem]:
        return self.items.list_by_project(project_id, include_archived=include_archived)

    def list_items_by_room(self, project_id: str, room_stage: str, include_archived: bool = True) -> list[AcceptanceItem]:
        return self.items.list_by_room(project_id, room_stage, include_archived=include_archived)

    def list_results(self, item_id: str) -> list[AcceptanceItemResult]:
        return self.results.list_by_item(item_id)

    def get_item(self, item_id: str) -> Optional[AcceptanceItem]:
        return self.items.get(item_id)

    def create_custom_item(
        self,
        *,
        project_id: str,
        room_stage: str,
        title: str,
        supplemental_content: str = "",
        expected_result: str = "",
        discussion_direction: str = "",
        acceptance_criteria: Optional[list[Any]] = None,
    ) -> AcceptanceItem:
        normalized_title = str(title or "").strip()
        if not normalized_title:
            raise ValueError("Acceptance item title cannot be empty.")
        return self.items.create(
            project_id=project_id,
            room_stage=room_stage,
            source_type="custom",
            source_key=f"custom_{IDGenerator.generate_packet_id('acceptance', 'item')}",
            title=normalized_title,
            supplemental_content=str(supplemental_content or "").strip(),
            expected_result=str(expected_result or "").strip(),
            discussion_direction=str(discussion_direction or "").strip(),
            acceptance_criteria=list(acceptance_criteria or []),
            status="pending",
            has_history=False,
        )

    def update_item(
        self,
        item_id: str,
        *,
        title: Optional[str] = None,
        supplemental_content: Optional[str] = None,
        expected_result: Optional[str] = None,
        discussion_direction: Optional[str] = None,
        acceptance_criteria: Optional[list[Any]] = None,
    ) -> AcceptanceItem:
        item = self.items.get(item_id)
        if item is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        if item.source_type != "custom":
            raise ValueError("System acceptance items cannot be manually edited.")

        changed_fields: dict[str, Any] = {}
        if title is not None:
            normalized_title = str(title).strip()
            if not normalized_title:
                raise ValueError("Acceptance item title cannot be empty.")
            if normalized_title != item.title:
                changed_fields["title"] = normalized_title
        if supplemental_content is not None and str(supplemental_content).strip() != item.supplemental_content:
            changed_fields["supplemental_content"] = str(supplemental_content).strip()
        if expected_result is not None and str(expected_result).strip() != item.expected_result:
            changed_fields["expected_result"] = str(expected_result).strip()
        if discussion_direction is not None and str(discussion_direction).strip() != item.discussion_direction:
            changed_fields["discussion_direction"] = str(discussion_direction).strip()
        if acceptance_criteria is not None and list(acceptance_criteria) != item.acceptance_criteria:
            changed_fields["acceptance_criteria"] = list(acceptance_criteria)

        if not changed_fields:
            return item

        if item.status == "completed":
            changed_fields["status"] = "pending"
        updated = self.items.update(item_id, **changed_fields)
        if updated is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        return updated

    def reorder_room_items(self, project_id: str, room_stage: str, ordered_pending_item_ids: list[str]) -> list[AcceptanceItem]:
        current_items = self.items.list_by_room(project_id, room_stage, include_archived=False)
        discussing_ids = [item.item_id for item in current_items if item.status == "discussing"]
        review_pending_ids = [item.item_id for item in current_items if item.status == "review_pending"]
        pending_ids = [item.item_id for item in current_items if item.status == "pending"]
        completed_ids = [item.item_id for item in current_items if item.status == "completed"]
        seen: set[str] = set()
        normalized_pending = [
            item_id
            for item_id in ordered_pending_item_ids
            if item_id in pending_ids and item_id not in seen and not seen.add(item_id)
        ]
        normalized_pending.extend(item_id for item_id in pending_ids if item_id not in seen)
        self.items.reorder(project_id, room_stage, discussing_ids + review_pending_ids + normalized_pending + completed_ids)
        return self.items.list_by_room(project_id, room_stage, include_archived=True)

    def mark_discussing(self, item_id: str) -> AcceptanceItem:
        item = self.items.get(item_id)
        if item is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        if item.status == "completed":
            raise ValueError("Completed acceptance items must be reopened before discussing again.")
        for candidate in self.items.list_by_room(item.project_id, item.room_stage, include_archived=False):
            if candidate.item_id == item_id:
                continue
            if candidate.status == "discussing":
                self.items.update(candidate.item_id, status="pending")
        updated = self.items.update(item_id, status="discussing", has_history=True)
        if updated is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        return updated

    def save_result(
        self,
        *,
        item_id: str,
        result_type: str,
        title: str,
        summary: str,
        content: str,
        linked_canon_id: Optional[str] = None,
        linked_artifact_id: Optional[str] = None,
        linked_chapter_id: Optional[str] = None,
        source_chain_id: Optional[str] = None,
        source_packet_id: Optional[str] = None,
    ) -> AcceptanceItemResult:
        item = self.items.get(item_id)
        if item is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        result = self.results.create(
            item_id=item_id,
            result_type=result_type,
            title=str(title or "").strip() or item.title,
            summary=str(summary or "").strip(),
            content=str(content or "").strip(),
            linked_canon_id=linked_canon_id,
            linked_artifact_id=linked_artifact_id,
            linked_chapter_id=linked_chapter_id,
            source_chain_id=source_chain_id,
            source_packet_id=source_packet_id,
        )
        self.items.update(
            item_id,
            latest_result_id=result.result_id,
            has_history=True,
            status="review_pending",
        )
        return result

    def review_result(
        self,
        item_id: str,
        *,
        review_score: int,
        review_passed: bool,
        review_reason: str,
        review_gaps: Optional[list[Any]] = None,
    ) -> AcceptanceItemResult:
        item = self.items.get(item_id)
        if item is None or not item.latest_result_id:
            raise ValueError(f"Acceptance item has no result to review: {item_id}")
        result = self.results.update_review(
            item.latest_result_id,
            review_score=int(review_score),
            review_passed=bool(review_passed),
            review_reason=str(review_reason or "").strip(),
            review_gaps=list(review_gaps or []),
        )
        if result is None:
            raise ValueError(f"Unknown acceptance result for item: {item_id}")
        self.items.update(
            item_id,
            has_history=True,
            status="review_pending" if review_passed else "discussing",
        )
        return result

    def complete_item(self, item_id: str) -> AcceptanceItem:
        item = self.items.get(item_id)
        if item is None or not item.latest_result_id:
            raise ValueError(f"Acceptance item has no latest result: {item_id}")
        latest_result = self.results.get(item.latest_result_id)
        if latest_result is None or latest_result.review_passed is not True:
            raise ValueError("Acceptance item can only be completed after a passing review.")
        updated = self.items.update(item_id, status="completed", has_history=True)
        if updated is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        return updated

    def reopen_item(self, item_id: str) -> AcceptanceItem:
        updated = self.items.update(item_id, status="pending")
        if updated is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        return updated

    def archive_item(self, item_id: str) -> AcceptanceItem:
        item = self.items.get(item_id)
        if item is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        if item.source_type == "system":
            raise ValueError("System acceptance items cannot be archived.")
        updated = self.items.update(item_id, status="archived")
        if updated is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        return updated

    def restore_item(self, item_id: str) -> AcceptanceItem:
        item = self.items.get(item_id)
        if item is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        restored_status = "pending" if item.status == "archived" else item.status
        updated = self.items.update(item_id, status=restored_status)
        if updated is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        return updated

    def delete_item(self, item_id: str) -> None:
        item = self.items.get(item_id)
        if item is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        if item.source_type == "system":
            raise ValueError("System acceptance items cannot be deleted.")
        if item.has_history or item.latest_result_id or self.results.list_by_item(item_id):
            raise ValueError("Acceptance items with history can only be archived.")
        deleted = self.items.delete(item_id)
        if not deleted:
            raise ValueError(f"Unknown acceptance item: {item_id}")

    def current_item_for_room(self, project_id: str, room_stage: str) -> Optional[AcceptanceItem]:
        items = [
            item
            for item in self.items.list_by_room(project_id, room_stage, include_archived=False)
            if item.status in ACCEPTANCE_OPEN_STATUSES
        ]
        if not items:
            return None
        return sorted(items, key=lambda item: (ACCEPTANCE_PRIORITY.get(item.status, 99), item.sort_order, item.created_at))[0]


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
    background_job_service: BackgroundJobService

    def bootstrap_project(self, project_id: str) -> None:
        self.agent_registry_service.ensure_builtin_agents(project_id)
        self.room_service.ensure_default_rooms(project_id)
        workflow = build_workflow_state(0, 0, [], [])
        self.workflow_state_service.upsert(project_id, workflow, active_room_stage="stage1_world")
        for room in self.room_service.list_rooms(project_id):
            self.room_thread_service.ensure_thread(room)
        self.compute_room_workflows(project_id)

    def _workflow_quality_reviews(self, persisted: Optional[WorkflowStateRecord]) -> dict[str, dict]:
        if persisted is None:
            return {}

        reviews: dict[str, dict] = {}
        raw_reviews = persisted.metadata.get("room_stage_reviews")
        if isinstance(raw_reviews, dict):
            for stage, payload in raw_reviews.items():
                if isinstance(payload, dict):
                    reviews[str(stage)] = dict(payload)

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
                reviews[from_stage] = review

        return reviews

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
        room_stage_reviews = self._workflow_quality_reviews(persisted)
        return approved_canon, proposed_canon, artifacts, chapters, custom_required_items, room_stage_reviews, persisted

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
        workflow = build_workflow_state(
            approved_canon,
            proposed_canon,
            artifacts,
            chapters,
            custom_required_items=custom_required_items,
            quality_score=int(quality_score) if quality_score is not None else None,
            quality_reason=str(quality_reason) if quality_reason is not None else None,
        )
        active_room_stage = workflow_room_stage(workflow)
        if persisted is not None and room_stage_rank(persisted.active_room_stage) >= room_stage_rank(active_room_stage):
            active_room_stage = persisted.active_room_stage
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
            _,
        ) = self._workflow_context(project_id)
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
        )
        return room_workflows

    def compute_room_gate_summary(self, project_id: str) -> dict:
        return room_gate_summary(self.compute_room_workflows(project_id))

    def build_acceptance_snapshot(self, project_id: str) -> dict[str, Any]:
        room_workflows = self.compute_room_workflows(project_id)
        rooms = self.room_service.list_rooms(project_id)
        items = self.acceptance_checklist_service.list_items_by_project(project_id, include_archived=True)

        room_items_map: dict[str, list[AcceptanceItem]] = {room.stage: [] for room in rooms}
        for item in items:
            room_items_map.setdefault(item.room_stage, []).append(item)

        results_by_item: dict[str, list[AcceptanceItemResult]] = {
            item.item_id: self.acceptance_checklist_service.list_results(item.item_id)
            for item in items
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
        current_room_stage: Optional[str] = None
        current_item_id: Optional[str] = None

        for room in rooms:
            room_items = sorted(
                room_items_map.get(room.stage, []),
                key=lambda item: (ACCEPTANCE_PRIORITY.get(item.status, 99), item.sort_order, item.created_at),
            )
            open_items = [item for item in room_items if item.status in ACCEPTANCE_OPEN_STATUSES]
            current_item = open_items[0] if open_items else None
            stage_gate_allowed = bool(room_workflows.get(room.stage).stage_gate.get("allowed")) if room.stage in room_workflows else True
            is_completed = not open_items and stage_gate_allowed

            if not is_completed:
                pending_room_stages.append(room.stage)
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
                "total": len(room_items),
                "pending": len([item for item in room_items if item.status == "pending"]),
                "discussing": len([item for item in room_items if item.status == "discussing"]),
                "review_pending": len([item for item in room_items if item.status == "review_pending"]),
                "completed": len([item for item in room_items if item.status == "completed"]),
                "archived": len([item for item in room_items if item.status == "archived"]),
                "open_items": len(open_items),
                "stage_gate_allowed": stage_gate_allowed,
                "is_completed": is_completed,
                "current_item_id": current_item.item_id if current_item is not None else None,
            }

        project_summary = {
            "total_rooms": len(rooms),
            "completed_rooms": len(
                [room for room in rooms if acceptance_summary_by_room.get(room.stage, {}).get("is_completed")]
            ),
            "all_rooms_completed": len(rooms) > 0 and not pending_room_stages,
            "pending_room_stages": pending_room_stages,
            "current_room_stage": current_room_stage,
            "current_item_id": current_item_id,
            "room_order": [room.stage for room in rooms],
        }

        return {
            "items_by_room": acceptance_items_by_room,
            "summary_by_room": acceptance_summary_by_room,
            "project_summary": project_summary,
        }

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
        low_score_agents = [agent for agent in agents if agent.kind != "meta" and float(agent.metadata.get("quality_score", 75.0)) < 60.0]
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
