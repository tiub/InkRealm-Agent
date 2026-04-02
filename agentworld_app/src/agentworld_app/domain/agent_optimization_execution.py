from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from .models import AgentEvaluation
from ..runtime.prompt_loader import render_prompt_template
from ..runtime.prompt_patches import (
    PROMPT_PATCH_METADATA_KEY,
    PROMPT_PATCH_SOURCE_METADATA_KEY,
    PROMPT_PATCH_UPDATED_AT_METADATA_KEY,
)


def _format_governance_signal_lines(governance_signals: Optional[dict[str, Any]]) -> list[str]:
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


def build_project_prompt_patch(
    latest: AgentEvaluation,
    *,
    selected_prompt_lines: list[str],
    extra_guidance: str = "",
    governance_signals: Optional[dict[str, Any]] = None,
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


@dataclass(frozen=True)
class AgentOptimizationExecutionResult:
    report: dict[str, Any]
    metadata_updates: dict[str, Any]


class AgentOptimizationExecutor:
    executor_type = "selective_auto_apply_v1"

    def execute(
        self,
        *,
        latest_evaluation: AgentEvaluation,
        optimizer_report: dict[str, Any],
        optimized_at: str,
        metadata_source: str,
        extra_guidance: str = "",
        governance_signals: Optional[dict[str, Any]] = None,
    ) -> AgentOptimizationExecutionResult:
        normalized_guidance = str(extra_guidance or "").strip()
        proposals = optimizer_report.get("layer_proposals") or []
        updated_proposals: list[dict[str, Any]] = []
        metadata_updates: dict[str, Any] = {}

        applied_layers: list[str] = []
        held_layers: list[str] = []
        review_required_layers: list[str] = []

        for proposal in proposals:
            if not isinstance(proposal, dict):
                continue
            updated = dict(proposal)
            layer = str(updated.get("layer") or "").strip()
            mode = str(updated.get("mode") or "").strip()

            if layer == "project_patch" and mode == "auto_apply":
                candidate_prompt_lines = [
                    str(line).strip()
                    for line in list(updated.get("candidate_prompt_lines") or [])
                    if str(line).strip()
                ]
                if candidate_prompt_lines or normalized_guidance:
                    metadata_updates[PROMPT_PATCH_METADATA_KEY] = build_project_prompt_patch(
                        latest_evaluation,
                        selected_prompt_lines=candidate_prompt_lines,
                        extra_guidance=normalized_guidance,
                        governance_signals=governance_signals,
                    )
                    metadata_updates[PROMPT_PATCH_UPDATED_AT_METADATA_KEY] = optimized_at
                    metadata_updates[PROMPT_PATCH_SOURCE_METADATA_KEY] = metadata_source
                    updated["status"] = "applied"
                    updated["applied_at"] = optimized_at
                    updated["applied_artifact"] = "prompt_patch"
                    applied_layers.append(layer)
                else:
                    updated["status"] = "held"
                    updated["hold_reason"] = str(
                        optimizer_report.get("hold_reason")
                        or "No new project-level patch content qualified for auto-apply."
                    ).strip()
                    held_layers.append(layer)
            else:
                updated["status"] = "review_required"
                review_required_layers.append(layer)

            updated_proposals.append(updated)

        updated_report = dict(optimizer_report)
        updated_report["layer_proposals"] = updated_proposals
        updated_report["prompt_patch_status"] = "updated" if applied_layers else "held"
        if applied_layers:
            updated_report["hold_reason"] = None
        updated_report["execution_summary"] = {
            "executor_type": self.executor_type,
            "auto_apply_layers_supported": ["project_patch"],
            "applied_layers": applied_layers,
            "held_layers": held_layers,
            "review_required_layers": review_required_layers,
        }
        return AgentOptimizationExecutionResult(
            report=updated_report,
            metadata_updates=metadata_updates,
        )


__all__ = [
    "AgentOptimizationExecutionResult",
    "AgentOptimizationExecutor",
    "build_project_prompt_patch",
]
