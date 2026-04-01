from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from .agent_optimizer import IndependentAgentOptimizer
from .models import AgentEvaluation, AgentProfile, NovelProject
from .presets import (
    BUILTIN_AGENT_SPECS,
    SPECIALIST_LIBRARY,
    detect_specialties,
    estimate_request_complexity,
    scoped_agent_id,
)
from ..runtime.agents import resolve_agent_prompt
from ..runtime.optimizer_reports import (
    OPTIMIZER_REPORT_METADATA_KEY,
    OPTIMIZER_REPORT_SOURCE_METADATA_KEY,
    OPTIMIZER_REPORT_UPDATED_AT_METADATA_KEY,
)
from ..runtime.prompt_loader import load_prompt_text, render_prompt_template
from ..runtime.prompt_patches import (
    PROMPT_PATCH_METADATA_KEY,
    PROMPT_PATCH_SOURCE_METADATA_KEY,
    PROMPT_PATCH_UPDATED_AT_METADATA_KEY,
)
from ..storage.repositories import AgentEvaluationRepository, AgentProfileRepository

if TYPE_CHECKING:
    from .room_services import RoomService


def _merge_score(previous_score: float, new_score: int, evaluation_count: int) -> float:
    if evaluation_count <= 0:
        return float(new_score)
    return round(((previous_score * evaluation_count) + new_score) / (evaluation_count + 1), 2)


def _format_governance_signal_lines(governance_signals: Optional[dict]) -> list[str]:
    if not governance_signals:
        return []

    lines: list[str] = []
    target_room_stages = governance_signals.get("target_room_stages") or []
    if target_room_stages:
        room_stage_text = ", ".join(str(stage) for stage in target_room_stages if str(stage).strip())
        if room_stage_text:
            lines.append(f"Owner rooms: {room_stage_text}")

    tool_calls = governance_signals.get("tool_calls") or {}
    for tool_name in (
        "list_project_agents",
        "ensure_specialist_agent",
        "create_project_agent",
        "invite_agent_to_room",
    ):
        count = int(tool_calls.get(tool_name) or 0)
        if count > 0:
            lines.append(f"{tool_name}: {count}")

    negative_outcomes = governance_signals.get("negative_outcomes") or {}
    for label, key in (
        ("review rejections", "review_rejected"),
        ("blocked stage advances", "stage_advance_blocked"),
        ("rollback requests received", "rollback_received_total"),
        ("open rollback requests", "rollback_received_open"),
    ):
        count = int(negative_outcomes.get(key) or 0)
        if count > 0:
            lines.append(f"{label}: {count}")

    return lines


def _build_prompt_patch(
    latest: AgentEvaluation,
    *,
    selected_prompt_lines: list[str],
    extra_guidance: str = "",
    governance_signals: Optional[dict] = None,
) -> str:
    strength_line = latest.strengths.strip() or "Keep the currently working stable behaviors."
    agent_guidance_lines = [line.strip() for line in selected_prompt_lines if line and line.strip()]
    agent_guidance_section = ""
    if agent_guidance_lines:
        agent_guidance_section = "Active agent optimization rules:\n"
        agent_guidance_section += "\n".join(f"- {line}" for line in agent_guidance_lines)
        agent_guidance_section += "\n"

    signal_lines = _format_governance_signal_lines(governance_signals)
    governance_section = ""
    if signal_lines:
        governance_section = "Observed collaboration governance signals:\n"
        governance_section += "\n".join(f"- {line}" for line in signal_lines)
        governance_section += "\n"

    extra_guidance_section = ""
    normalized_guidance = extra_guidance.strip()
    if normalized_guidance:
        extra_guidance_section = f"Extra guidance: {normalized_guidance}\n"

    return render_prompt_template(
        "project_prompt_patch.md",
        strengths_line=strength_line,
        agent_guidance_section=agent_guidance_section,
        governance_section=governance_section,
        extra_guidance_section=extra_guidance_section,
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
    ):
        self.evaluations = evaluations
        self.agents = agents
        self.optimizer = optimizer or IndependentAgentOptimizer()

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
        metadata_updates = {
            OPTIMIZER_REPORT_METADATA_KEY: optimizer_report,
            OPTIMIZER_REPORT_UPDATED_AT_METADATA_KEY: optimized_at,
            OPTIMIZER_REPORT_SOURCE_METADATA_KEY: self.optimizer.source_name,
            "optimized_at": optimized_at,
            "optimized_from_evaluation": latest.evaluation_id,
            "optimizer_agent": self.optimizer.source_name,
        }
        selected_prompt_lines = optimizer_report.get("selected_prompt_lines") or []
        if isinstance(selected_prompt_lines, list) and (selected_prompt_lines or extra_guidance.strip()):
            optimization_block = _build_prompt_patch(
                latest,
                selected_prompt_lines=[str(line) for line in selected_prompt_lines],
                extra_guidance=extra_guidance,
                governance_signals=effective_governance_signals,
            )
            metadata_updates[PROMPT_PATCH_METADATA_KEY] = optimization_block
            metadata_updates[PROMPT_PATCH_UPDATED_AT_METADATA_KEY] = optimized_at
            metadata_updates[PROMPT_PATCH_SOURCE_METADATA_KEY] = self.optimizer.source_name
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
