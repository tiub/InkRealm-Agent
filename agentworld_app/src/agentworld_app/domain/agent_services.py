from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from .agent_optimization_execution import AgentOptimizationExecutor
from .agent_optimizer import IndependentAgentOptimizer
from .base_prompt_review import (
    BASE_PROMPT_REVIEWS_METADATA_KEY,
    apply_base_prompt_review_to_report,
    extract_base_prompt_reviews,
    review_base_prompt_proposal,
    stage_base_prompt_reviews,
)
from .experience_pack_review import (
    EXPERIENCE_PACK_REVIEWS_METADATA_KEY,
    apply_experience_pack_review_to_report,
    extract_experience_pack_reviews,
    review_experience_pack_proposal,
    stage_experience_pack_reviews,
)
from .models import AgentEvaluation, AgentProfile, NovelProject
from .presets import (
    BUILTIN_AGENT_SPECS,
    SPECIALIST_LIBRARY,
    detect_specialties,
    estimate_request_complexity,
    scoped_agent_id,
)
from ..runtime.agents import resolve_agent_prompt
from ..runtime.experience_packs import (
    EXPERIENCE_PACK_REFS_METADATA_KEY,
    EXPERIENCE_PACK_SOURCE_METADATA_KEY,
    EXPERIENCE_PACK_UPDATED_AT_METADATA_KEY,
    extract_experience_pack_refs,
    resolve_experience_pack_descriptors,
)
from ..runtime.base_prompt_supplements import (
    BASE_PROMPT_SUPPLEMENT_METADATA_KEY,
    BASE_PROMPT_SUPPLEMENT_SOURCE_METADATA_KEY,
    BASE_PROMPT_SUPPLEMENT_UPDATED_AT_METADATA_KEY,
)
from ..runtime.optimizer_reports import (
    OPTIMIZER_REPORT_METADATA_KEY,
    OPTIMIZER_REPORT_SOURCE_METADATA_KEY,
    OPTIMIZER_REPORT_UPDATED_AT_METADATA_KEY,
)
from ..runtime.prompt_loader import load_prompt_text
from ..storage.repositories import AgentEvaluationRepository, AgentProfileRepository

if TYPE_CHECKING:
    from .room_services import RoomService


def _merge_score(previous_score: float, new_score: int, evaluation_count: int) -> float:
    if evaluation_count <= 0:
        return float(new_score)
    return round(((previous_score * evaluation_count) + new_score) / (evaluation_count + 1), 2)


class AgentRegistryService:
    def __init__(self, agents: AgentProfileRepository):
        self.agents = agents

    @staticmethod
    def normalize_agent_name(name: str) -> str:
        normalized_name = name.strip().lower().replace(" ", "_")
        if not normalized_name:
            raise ValueError("Agent name cannot be empty.")
        return normalized_name if normalized_name.endswith("_agent") else f"{normalized_name}_agent"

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
        logical_name = self.normalize_agent_name(name)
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

    def get_or_create_agent(
        self,
        project_id: str,
        name: str,
        label: str,
        description: str,
        kind: str = "specialist",
        system_prompt: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> tuple[AgentProfile, bool]:
        logical_name = self.normalize_agent_name(name)
        existing = self.agents.get_by_project_name(project_id, logical_name)
        if existing is not None:
            return existing, False
        created = self.create_agent(
            project_id=project_id,
            name=logical_name,
            label=label,
            description=description,
            kind=kind,
            system_prompt=system_prompt,
            metadata=metadata,
        )
        return created, True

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
                "already_member_agents": [],
            }
        created_agents: list[AgentProfile] = []
        invited_agents: list[AgentProfile] = []
        already_member_agents: list[AgentProfile] = []
        for specialty in specialties:
            spec = SPECIALIST_LIBRARY.get(specialty)
            if spec is None:
                continue
            specialist_prompt = load_prompt_text(spec["prompt_file"])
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
                    system_prompt=specialist_prompt,
                    metadata={"specialty": specialty, "managed_by": "agent_optimizer_agent"},
                )
                created_agents.append(existing)
            try:
                invite_result = room_service.invite_agent(project_id, room_stage, existing.agent_id)
                if invite_result.added:
                    invited_agents.append(invite_result.agent)
                else:
                    already_member_agents.append(invite_result.agent)
            except ValueError:
                continue
        return {
            "complexity_score": complexity_score,
            "threshold_hit": True,
            "specialties": specialties,
            "created_agents": [agent.to_dict() for agent in created_agents],
            "invited_agents": [agent.to_dict() for agent in invited_agents],
            "already_member_agents": [agent.to_dict() for agent in already_member_agents],
        }


class AgentEvaluationService:
    def __init__(
        self,
        evaluations: AgentEvaluationRepository,
        agents: AgentRegistryService,
        optimizer: Optional[IndependentAgentOptimizer] = None,
        executor: Optional[AgentOptimizationExecutor] = None,
    ):
        self.evaluations = evaluations
        self.agents = agents
        self.optimizer = optimizer or IndependentAgentOptimizer()
        self.executor = executor or AgentOptimizationExecutor()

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
        evaluation_metadata = dict(metadata or {})
        evaluation = self.evaluations.create(
            project_id=project_id,
            agent_id=agent_id,
            evaluator_agent_id=evaluator_agent_id,
            score=max(0, min(100, score)),
            strengths=strengths.strip(),
            weaknesses=weaknesses.strip(),
            recommendations=recommendations.strip(),
            metadata=evaluation_metadata,
        )
        profile = self.agents.get_agent(agent_id)
        if profile is not None:
            current_score = float(profile.metadata.get("quality_score", 75.0))
            evaluation_count = int(profile.metadata.get("evaluation_count", 0))
            merged_score = _merge_score(current_score, evaluation.score, evaluation_count)
            profile_updates = {
                "quality_score": merged_score,
                "evaluation_count": evaluation_count + 1,
                "last_evaluation_score": evaluation.score,
                "last_evaluation_at": evaluation.created_at.isoformat(),
                "last_recommendations": evaluation.recommendations,
            }
            governance_signals = evaluation.metadata.get("governance_signals")
            if isinstance(governance_signals, dict) and governance_signals:
                profile_updates["last_governance_signals"] = governance_signals
                profile_updates["last_governance_signals_at"] = evaluation.created_at.isoformat()
            self.agents.update_agent(
                agent_id,
                metadata=profile_updates,
            )
        return evaluation

    def latest_for_agent(self, project_id: str, agent_id: str) -> Optional[AgentEvaluation]:
        return self.evaluations.latest_for_agent(project_id, agent_id)

    def list_for_agent(self, project_id: str, agent_id: str, limit: int = 20) -> list[AgentEvaluation]:
        return self.evaluations.list_by_agent(project_id, agent_id, limit=limit)

    def _validate_experience_pack_names(self, pack_names: list[str]) -> list[str]:
        try:
            return [item["name"] for item in resolve_experience_pack_descriptors(pack_names)]
        except FileNotFoundError as exc:
            raise ValueError(str(exc)) from exc

    def set_experience_packs(
        self,
        project_id: str,
        agent_id: str,
        *,
        pack_names: list[str],
        replace: bool = False,
        source: str = "manual_curator",
    ) -> Optional[AgentProfile]:
        profile = self.agents.get_agent(agent_id)
        if profile is None or profile.project_id != project_id:
            return None

        validated = self._validate_experience_pack_names(pack_names)
        existing = extract_experience_pack_refs(profile.metadata)
        merged_refs = validated if replace else list(dict.fromkeys([*existing, *validated]))
        curated_at = datetime.now().isoformat()
        return self.agents.update_agent(
            agent_id,
            metadata={
                EXPERIENCE_PACK_REFS_METADATA_KEY: merged_refs,
                EXPERIENCE_PACK_SOURCE_METADATA_KEY: source.strip() or "manual_curator",
                EXPERIENCE_PACK_UPDATED_AT_METADATA_KEY: curated_at,
            },
        )

    def review_experience_pack_proposal(
        self,
        project_id: str,
        agent_id: str,
        *,
        proposal_id: str,
        decision: str,
        pack_names: list[str] | None = None,
        note: str = "",
        source: str = "manual_curator",
    ) -> Optional[AgentProfile]:
        profile = self.agents.get_agent(agent_id)
        if profile is None or profile.project_id != project_id:
            return None

        reviewed_at = datetime.now().isoformat()
        reviews = extract_experience_pack_reviews(profile.metadata)
        current_review = next((item for item in reviews if item["proposal_id"] == proposal_id), None)
        if current_review is None:
            raise ValueError(f"Unknown experience-pack proposal: {proposal_id}")

        normalized_decision = str(decision or "").strip().lower()
        selected_pack_names = list(pack_names or [])
        if normalized_decision == "apply" and not selected_pack_names:
            selected_pack_names = list(
                current_review.get("selected_pack_names") or current_review.get("suggested_pack_names") or []
            )
        validated_pack_names = self._validate_experience_pack_names(selected_pack_names) if normalized_decision == "apply" else []

        updated_reviews, reviewed_item = review_experience_pack_proposal(
            reviews,
            proposal_id=proposal_id,
            decision=normalized_decision,
            pack_names=validated_pack_names,
            note=note,
            reviewed_at=reviewed_at,
            review_source=source.strip() or "manual_curator",
        )

        metadata_updates: dict[str, object] = {
            EXPERIENCE_PACK_REVIEWS_METADATA_KEY: updated_reviews,
        }
        updated_report = apply_experience_pack_review_to_report(
            profile.metadata.get(OPTIMIZER_REPORT_METADATA_KEY),
            review_item=reviewed_item,
        )
        if updated_report is not None:
            metadata_updates[OPTIMIZER_REPORT_METADATA_KEY] = updated_report

        if normalized_decision == "apply":
            existing_refs = extract_experience_pack_refs(profile.metadata)
            merged_refs = list(dict.fromkeys([*existing_refs, *validated_pack_names]))
            metadata_updates[EXPERIENCE_PACK_REFS_METADATA_KEY] = merged_refs
            metadata_updates[EXPERIENCE_PACK_SOURCE_METADATA_KEY] = source.strip() or "manual_curator"
            metadata_updates[EXPERIENCE_PACK_UPDATED_AT_METADATA_KEY] = reviewed_at

        return self.agents.update_agent(
            agent_id,
            metadata=metadata_updates,
        )

    def review_base_prompt_proposal(
        self,
        project_id: str,
        agent_id: str,
        *,
        proposal_id: str,
        decision: str,
        prompt_lines: list[str] | None = None,
        note: str = "",
        source: str = "manual_curator",
    ) -> Optional[AgentProfile]:
        profile = self.agents.get_agent(agent_id)
        if profile is None or profile.project_id != project_id:
            return None

        reviewed_at = datetime.now().isoformat()
        reviews = extract_base_prompt_reviews(profile.metadata)
        current_review = next((item for item in reviews if item["proposal_id"] == proposal_id), None)
        if current_review is None:
            raise ValueError(f"Unknown base-prompt proposal: {proposal_id}")

        normalized_decision = str(decision or "").strip().lower()
        selected_prompt_lines = list(prompt_lines or [])
        if normalized_decision == "apply" and not selected_prompt_lines:
            selected_prompt_lines = list(
                current_review.get("selected_prompt_lines") or current_review.get("suggested_prompt_lines") or []
            )

        updated_reviews, reviewed_item = review_base_prompt_proposal(
            reviews,
            proposal_id=proposal_id,
            decision=normalized_decision,
            prompt_lines=selected_prompt_lines,
            note=note,
            reviewed_at=reviewed_at,
            review_source=source.strip() or "manual_curator",
        )

        metadata_updates: dict[str, object] = {
            BASE_PROMPT_REVIEWS_METADATA_KEY: updated_reviews,
        }
        updated_report = apply_base_prompt_review_to_report(
            profile.metadata.get(OPTIMIZER_REPORT_METADATA_KEY),
            review_item=reviewed_item,
        )
        if updated_report is not None:
            metadata_updates[OPTIMIZER_REPORT_METADATA_KEY] = updated_report

        if normalized_decision == "apply":
            metadata_updates[BASE_PROMPT_SUPPLEMENT_METADATA_KEY] = reviewed_item.get("applied_patch_text") or ""
            metadata_updates[BASE_PROMPT_SUPPLEMENT_SOURCE_METADATA_KEY] = source.strip() or "manual_curator"
            metadata_updates[BASE_PROMPT_SUPPLEMENT_UPDATED_AT_METADATA_KEY] = reviewed_at

        return self.agents.update_agent(
            agent_id,
            metadata=metadata_updates,
        )

    def optimize_agent(
        self,
        project_id: str,
        agent_id: str,
        extra_guidance: str = "",
        governance_signals: Optional[dict] = None,
    ) -> Optional[AgentProfile]:
        profile = self.agents.get_agent(agent_id)
        if profile is None or profile.project_id != project_id:
            return None
        evaluations = self.list_for_agent(project_id, agent_id, limit=self.optimizer.evaluation_window_size)
        if not evaluations:
            return profile
        latest = evaluations[0]
        effective_governance_signals = governance_signals
        if not effective_governance_signals:
            latest_signals = latest.metadata.get("governance_signals")
            if isinstance(latest_signals, dict):
                effective_governance_signals = latest_signals
        optimized_at = datetime.now().isoformat()
        optimizer_report = self.optimizer.build_plan(
            profile=profile,
            evaluations=evaluations,
            current_prompt=resolve_agent_prompt(profile),
            extra_guidance=extra_guidance,
            governance_signals=effective_governance_signals,
            optimized_at=optimized_at,
        )
        execution = self.executor.execute(
            latest_evaluation=latest,
            optimizer_report=optimizer_report,
            optimized_at=optimized_at,
            metadata_source=self.optimizer.source_name,
            extra_guidance=extra_guidance,
            governance_signals=effective_governance_signals,
        )
        staged_reviews, staged_report = stage_experience_pack_reviews(
            metadata=profile.metadata,
            optimizer_report=execution.report,
            optimized_at=optimized_at,
            optimizer_source=self.optimizer.source_name,
        )
        staged_base_prompt_reviews, staged_report = stage_base_prompt_reviews(
            metadata=profile.metadata,
            optimizer_report=staged_report or execution.report,
            optimized_at=optimized_at,
            optimizer_source=self.optimizer.source_name,
        )
        metadata_updates = {
            OPTIMIZER_REPORT_METADATA_KEY: staged_report or execution.report,
            OPTIMIZER_REPORT_UPDATED_AT_METADATA_KEY: optimized_at,
            OPTIMIZER_REPORT_SOURCE_METADATA_KEY: self.optimizer.source_name,
            EXPERIENCE_PACK_REVIEWS_METADATA_KEY: staged_reviews,
            BASE_PROMPT_REVIEWS_METADATA_KEY: staged_base_prompt_reviews,
            "optimized_at": optimized_at,
            "optimized_from_evaluation": latest.evaluation_id,
            "optimizer_agent": self.optimizer.source_name,
        }
        metadata_updates.update(execution.metadata_updates)
        if effective_governance_signals:
            metadata_updates["last_governance_signals"] = effective_governance_signals
        return self.agents.update_agent(
            agent_id,
            metadata=metadata_updates,
        )


__all__ = [
    "AgentEvaluationService",
    "AgentRegistryService",
]
