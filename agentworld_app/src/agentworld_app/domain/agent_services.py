from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from .models import AgentEvaluation, AgentProfile, NovelProject
from .presets import (
    BUILTIN_AGENT_SPECS,
    SPECIALIST_LIBRARY,
    detect_specialties,
    estimate_request_complexity,
    scoped_agent_id,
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


__all__ = [
    "AgentEvaluationService",
    "AgentRegistryService",
]
