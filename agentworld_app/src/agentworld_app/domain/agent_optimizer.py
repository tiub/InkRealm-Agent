from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha1
import re
from typing import Any, Optional, Sequence

from .models import AgentEvaluation, AgentProfile

LOW_SCORE_THRESHOLD = 80
LOW_SCORE_REPEAT_THRESHOLD = 2
EVALUATION_WINDOW_SIZE = 8
MAX_EVIDENCE_PER_FAMILY = 3
MAX_PROMOTED_AGENT_RULES = 3
OPTIMIZER_SOURCE_NAME = "agent_optimizer_layer"

_NON_WORD_RE = re.compile(r"[^a-z0-9\u4e00-\u9fff]+")


@dataclass(frozen=True)
class _FamilySpec:
    label: str
    keywords: tuple[str, ...]
    agent_summary: str | None
    code_summary: str | None
    human_summary: str | None
    rationale: str


_FAMILY_SPECS: dict[str, _FamilySpec] = {
    "collaboration": _FamilySpec(
        label="协作触发与补位判断",
        keywords=(
            "协作",
            "协同",
            "搭人",
            "拉人",
            "补位",
            "专员",
            "专家",
            "delegate",
            "delegation",
            "collabor",
            "collaboration",
            "specialist",
            "staff",
            "invite",
            "collaborator",
        ),
        agent_summary="在多领域任务、长输出或关键评审前，先检查现有协作者，并明确说明是否需要补位。",
        code_summary="补充 silent collaboration skip 检测，并把协作前置判断沉淀为结构化治理信号。",
        human_summary="复核 owner 基线 prompt 和协作示例，补强何时必须拉协作者的判断样例。",
        rationale="低分主要集中在协作触发不足，适合同时从 prompt、治理信号和人工规则三层修正。",
    ),
    "acceptance": _FamilySpec(
        label="验收与完成判定",
        keywords=(
            "验收",
            "评审",
            "review",
            "acceptance",
            "通过",
            "未通过",
            "complete",
            "completion",
            "evidence",
            "证据",
        ),
        agent_summary="宣告完成前，逐项映射 acceptance items 到证据；无法映射时不得宣告完成。",
        code_summary="增加 acceptance result 完整性检查，并把 reviewer 驳回原因沉淀为结构化优化输入。",
        human_summary="补充验收 rubric，明确哪些结果必须有证据链和逐项核验。",
        rationale="重复低分与验收闭环有关，单靠散文式评语不足以稳定收敛。",
    ),
    "knowledge": _FamilySpec(
        label="知识、经验与方法论缺口",
        keywords=(
            "知识",
            "经验",
            "方法",
            "方法论",
            "framework",
            "knowledge",
            "experience",
            "method",
            "heuristic",
            "checklist",
        ),
        agent_summary="遇到经验或方法论不足的任务，先显式列出检查框架，再进入执行。",
        code_summary="为高频问题补充可复用模板、检查清单或知识注入入口，而不是只追加自由文本评语。",
        human_summary="人工补齐该类任务的领域知识、方法论或 few-shot 案例，再决定是否晋升为稳定规则。",
        rationale="这类问题更像能力支架缺失，需要知识层和方法层共同介入。",
    ),
    "scope_control": _FamilySpec(
        label="职责边界与越权风险",
        keywords=(
            "越权",
            "边界",
            "scope",
            "boundary",
            "职责",
            "role boundary",
        ),
        agent_summary="超出角色边界时先请求协作或确认，不擅自扩大职责范围。",
        code_summary="收紧相关工具/权限暴露，并记录越权尝试或边界漂移信号。",
        human_summary="复核角色定义与交接边界，避免 prompt 和权限设计相互打架。",
        rationale="职责边界问题通常同时涉及 prompt、权限和人工设定。",
    ),
    "governance": _FamilySpec(
        label="治理信号与阶段门禁",
        keywords=(
            "治理",
            "阶段",
            "rollback",
            "gate",
            "workflow",
            "blocked",
            "推进",
        ),
        agent_summary="阶段推进、收口或完成前，先检查 review / rollback / gate 阻塞，并说明结论。",
        code_summary="补强阶段门禁与 rollback 告警，把高频阻塞原因转成结构化守卫而不是只留在评语里。",
        human_summary="人工复核 workflow gate 规则和阻塞优先级，确认是否需要调整产品策略。",
        rationale="治理问题通常反映为系统性摩擦，适合 code 和人共同介入。",
    ),
    "prompt": _FamilySpec(
        label="提示词与指令稳定性",
        keywords=(
            "prompt",
            "提示词",
            "system prompt",
            "instruction",
            "指令",
        ),
        agent_summary="优先遵循稳定的项目级规则，避免在执行中临时改写角色定位或顺序。",
        code_summary="继续把 prompt 组件外置并支持版本化比较，降低 patch 漂移带来的维护成本。",
        human_summary="人工复核基线 prompt 与补丁策略，避免把个例修复误沉淀成长期规则。",
        rationale="提示词问题适合用独立优化层做压缩和版本化治理。",
    ),
    "general": _FamilySpec(
        label="通用质量改进",
        keywords=(),
        agent_summary=None,
        code_summary="补充结构化诊断字段，减少只靠自由文本评估时的信息损耗。",
        human_summary="人工复核最近低分评估，确认是否值得沉淀为长期规则或系统改造。",
        rationale="当前低分还没有稳定聚类，先保留在 watch 模式更稳妥。",
    ),
}


def _clean_text(value: str) -> str:
    return str(value or "").strip()


def _first_non_empty_line(*values: str) -> str:
    for value in values:
        normalized = _clean_text(value)
        if normalized:
            return normalized
    return ""


def _truncate(value: str, limit: int = 180) -> str:
    text = _clean_text(value)
    if len(text) <= limit:
        return text
    return f"{text[: limit - 3].rstrip()}..."


def _compact_key(value: str) -> str:
    return _NON_WORD_RE.sub("_", value.lower()).strip("_")


def _compact_preview(value: str, limit: int = 220) -> str:
    text = re.sub(r"\s+", " ", _clean_text(value))
    if len(text) <= limit:
        return text
    return f"{text[: limit - 3].rstrip()}..."


def _coerce_count(value: Any) -> int:
    try:
        count = int(value)
    except (TypeError, ValueError):
        return 0
    return max(count, 0)


def _normalize_governance(governance_signals: Optional[dict[str, Any]]) -> dict[str, Any]:
    if not governance_signals:
        return {}
    tool_calls = governance_signals.get("tool_calls") or {}
    negative_outcomes = governance_signals.get("negative_outcomes") or {}
    return {
        "source": str(governance_signals.get("source") or "").strip() or None,
        "target_room_stages": [
            str(stage).strip()
            for stage in list(governance_signals.get("target_room_stages") or [])
            if str(stage).strip()
        ],
        "packet_scan_count": _coerce_count(governance_signals.get("packet_scan_count")),
        "relevant_packet_count": _coerce_count(governance_signals.get("relevant_packet_count")),
        "tool_calls": {
            "list_project_agents": _coerce_count(tool_calls.get("list_project_agents")),
            "ensure_specialist_agent": _coerce_count(tool_calls.get("ensure_specialist_agent")),
            "create_project_agent": _coerce_count(tool_calls.get("create_project_agent")),
            "invite_agent_to_room": _coerce_count(tool_calls.get("invite_agent_to_room")),
        },
        "negative_outcomes": {
            "review_rejected": _coerce_count(negative_outcomes.get("review_rejected")),
            "stage_advance_blocked": _coerce_count(negative_outcomes.get("stage_advance_blocked")),
            "rollback_received_total": _coerce_count(negative_outcomes.get("rollback_received_total")),
            "rollback_received_open": _coerce_count(negative_outcomes.get("rollback_received_open")),
        },
    }


class IndependentAgentOptimizer:
    source_name = OPTIMIZER_SOURCE_NAME
    evaluation_window_size = EVALUATION_WINDOW_SIZE
    low_score_threshold = LOW_SCORE_THRESHOLD
    repeat_threshold = LOW_SCORE_REPEAT_THRESHOLD

    def _families_for_evaluation(
        self,
        evaluation: AgentEvaluation,
        governance_signals: dict[str, Any],
    ) -> list[str]:
        merged_text = "\n".join(
            part
            for part in (
                _clean_text(evaluation.weaknesses),
                _clean_text(evaluation.recommendations),
                _clean_text(evaluation.strengths),
            )
            if part
        ).lower()
        families: list[str] = []
        for family, spec in _FAMILY_SPECS.items():
            if family == "general":
                continue
            if any(keyword in merged_text for keyword in spec.keywords):
                families.append(family)

        negative_outcomes = governance_signals.get("negative_outcomes") or {}
        tool_calls = governance_signals.get("tool_calls") or {}
        if any(_coerce_count(negative_outcomes.get(key)) > 0 for key in negative_outcomes):
            if "governance" not in families:
                families.append("governance")
        if (
            all(_coerce_count(tool_calls.get(key)) == 0 for key in tool_calls)
            and any(_coerce_count(negative_outcomes.get(key)) > 0 for key in ("review_rejected", "rollback_received_total"))
            and "collaboration" not in families
        ):
            families.append("collaboration")
        if not families:
            families.append("general")
        return families

    def _severity(self, average_score: float, repeat_count: int) -> str:
        if average_score < 65 or repeat_count >= 3:
            return "high"
        if average_score < 75 or repeat_count >= 2:
            return "medium"
        return "low"

    def _priority(self, severity: str, target: str) -> str:
        if severity == "high":
            return "high"
        if target == "agent":
            return "high" if severity == "medium" else "medium"
        return severity

    def _family_recommendations(
        self,
        family: str,
        *,
        severity: str,
        repeat_count: int,
        average_score: float,
        governance_signals: dict[str, Any],
    ) -> list[dict[str, Any]]:
        spec = _FAMILY_SPECS[family]
        items: list[dict[str, Any]] = []
        for target, summary, prompt_line in (
            ("agent", spec.agent_summary, spec.agent_summary),
            (
                "code",
                self._code_summary_for_family(family, spec.code_summary, governance_signals),
                None,
            ),
            ("human", spec.human_summary, None),
        ):
            if not summary:
                continue
            items.append(
                {
                    "target": target,
                    "priority": self._priority(severity, target),
                    "family": family,
                    "family_label": spec.label,
                    "summary": summary,
                    "rationale": spec.rationale,
                    "repeat_count": repeat_count,
                    "average_score": round(average_score, 2),
                    "candidate_prompt_line": prompt_line,
                }
            )
        return items

    def _code_summary_for_family(
        self,
        family: str,
        default_summary: str | None,
        governance_signals: dict[str, Any],
    ) -> str | None:
        if family != "collaboration":
            return default_summary
        negative_outcomes = governance_signals.get("negative_outcomes") or {}
        tool_calls = governance_signals.get("tool_calls") or {}
        if (
            all(_coerce_count(tool_calls.get(key)) == 0 for key in tool_calls)
            and any(_coerce_count(negative_outcomes.get(key)) > 0 for key in ("review_rejected", "rollback_received_total"))
        ):
            return "补充 silent collaboration skip 检测，并在 owner 没有显式做协作判断时输出结构化风险信号。"
        return default_summary

    def _build_family_payload(
        self,
        family: str,
        evaluations: Sequence[AgentEvaluation],
        governance_signals: dict[str, Any],
    ) -> dict[str, Any]:
        spec = _FAMILY_SPECS[family]
        average_score = sum(item.score for item in evaluations) / max(len(evaluations), 1)
        severity = self._severity(average_score, len(evaluations))
        evidence = [
            {
                "evaluation_id": item.evaluation_id,
                "score": item.score,
                "created_at": item.created_at.isoformat(),
                "weaknesses_excerpt": _truncate(item.weaknesses, 140),
                "recommendations_excerpt": _truncate(item.recommendations, 140),
            }
            for item in list(evaluations)[:MAX_EVIDENCE_PER_FAMILY]
        ]
        return {
            "family": family,
            "label": spec.label,
            "repeat_count": len(evaluations),
            "average_score": round(average_score, 2),
            "severity": severity,
            "evidence": evidence,
            "recommendations": self._family_recommendations(
                family,
                severity=severity,
                repeat_count=len(evaluations),
                average_score=average_score,
                governance_signals=governance_signals,
            ),
        }

    def _selected_prompt_lines(
        self,
        recommendations_by_target: dict[str, list[dict[str, Any]]],
        current_prompt: str,
    ) -> list[str]:
        current_prompt_key = _compact_key(current_prompt)
        selected: list[str] = []
        seen: set[str] = set()
        priority_rank = {"high": 0, "medium": 1, "low": 2}
        agent_items = sorted(
            recommendations_by_target.get("agent", []),
            key=lambda item: (
                priority_rank.get(str(item.get("priority")), 9),
                -_coerce_count(item.get("repeat_count")),
                float(item.get("average_score") or 0.0),
            ),
        )
        for item in agent_items:
            candidate = _clean_text(str(item.get("candidate_prompt_line") or item.get("summary") or ""))
            if not candidate:
                continue
            candidate_key = _compact_key(candidate)
            if not candidate_key or candidate_key in seen:
                continue
            if candidate_key and candidate_key in current_prompt_key:
                continue
            selected.append(candidate)
            seen.add(candidate_key)
            if len(selected) >= MAX_PROMOTED_AGENT_RULES:
                break
        return selected

    def _recommendation_summaries(
        self,
        items: Sequence[dict[str, Any]],
        *,
        limit: int = 3,
    ) -> list[str]:
        summaries: list[str] = []
        seen: set[str] = set()
        for item in items:
            summary = _clean_text(str(item.get("summary") or ""))
            summary_key = _compact_key(summary)
            if not summary_key or summary_key in seen:
                continue
            summaries.append(summary)
            seen.add(summary_key)
            if len(summaries) >= limit:
                break
        return summaries

    def _recommendation_family_names(
        self,
        items: Sequence[dict[str, Any]],
        family_payloads: dict[str, dict[str, Any]],
        *,
        known_only: bool = False,
    ) -> list[str]:
        families = [
            family
            for family in dict.fromkeys(
                str(item.get("family") or "").strip()
                for item in items
                if str(item.get("family") or "").strip()
            )
        ]
        if known_only:
            families = [family for family in families if family in family_payloads]
        return families

    def _layer_proposals(
        self,
        *,
        promoted_families: Sequence[dict[str, Any]],
        recommendations_by_target: dict[str, list[dict[str, Any]]],
        selected_prompt_lines: Sequence[str],
        extra_guidance: str,
        hold_reason: str | None,
    ) -> list[dict[str, Any]]:
        proposals: list[dict[str, Any]] = []
        normalized_guidance = _clean_text(extra_guidance)
        family_payloads = {
            str(item.get("family")): item
            for item in promoted_families
            if isinstance(item, dict) and _clean_text(str(item.get("family") or ""))
        }

        agent_items = recommendations_by_target.get("agent", [])
        agent_family_names = self._recommendation_family_names(agent_items, family_payloads, known_only=True)
        if agent_items or list(selected_prompt_lines) or normalized_guidance:
            proposal_summary = "Promote repeated agent-level rules into the project prompt patch."
            if normalized_guidance and not selected_prompt_lines:
                proposal_summary = "Apply the explicit extra guidance through the project prompt patch."
            elif not selected_prompt_lines and not normalized_guidance:
                proposal_summary = "Project prompt patch stays the closest execution layer, but no new rule passed dedupe."
            proposals.append(
                {
                    "layer": "project_patch",
                    "mode": "auto_apply",
                    "summary": proposal_summary,
                    "reason": hold_reason or "Project-local fixes can still be auto-applied at the prompt-patch layer.",
                    "source_families": agent_family_names,
                    "source_family_labels": [
                        str(family_payloads[family].get("label") or family) for family in agent_family_names
                    ],
                    "recommendation_summaries": self._recommendation_summaries(agent_items),
                    "candidate_prompt_lines": [str(line).strip() for line in selected_prompt_lines if str(line).strip()],
                    "extra_guidance": normalized_guidance or None,
                }
            )

        knowledge_families = [
            item for item in promoted_families if isinstance(item, dict) and str(item.get("family")) == "knowledge"
        ]
        if knowledge_families:
            proposals.append(
                {
                    "layer": "experience_pack",
                    "mode": "review_required",
                    "summary": "Repeated knowledge or methodology gaps should be extracted into a reusable experience pack.",
                    "reason": "This issue family points to missing reusable heuristics, checklists, or few-shot guidance.",
                    "source_families": ["knowledge"],
                    "source_family_labels": [str(item.get("label") or "knowledge") for item in knowledge_families],
                    "recommendation_summaries": self._recommendation_summaries(
                        [
                            item
                            for target_items in recommendations_by_target.values()
                            for item in target_items
                            if str(item.get("family") or "") == "knowledge"
                        ]
                    ),
                }
            )

        prompt_families = [
            item for item in promoted_families if isinstance(item, dict) and str(item.get("family")) == "prompt"
        ]
        if prompt_families:
            prompt_agent_items = [
                item
                for item in recommendations_by_target.get("agent", [])
                if str(item.get("family") or "") == "prompt"
            ]
            prompt_candidate_lines = [
                line
                for line in dict.fromkeys(
                    _clean_text(str(item.get("candidate_prompt_line") or item.get("summary") or ""))
                    for item in prompt_agent_items
                )
                if line
            ]
            proposals.append(
                {
                    "layer": "base_prompt_review",
                    "mode": "review_required",
                    "summary": "Repeated prompt-stability issues should be reviewed in the file-based base prompt.",
                    "reason": "Role-wide instruction drift should be fixed in the curated base prompt, not only by project patches.",
                    "source_families": ["prompt"],
                    "source_family_labels": [str(item.get("label") or "prompt") for item in prompt_families],
                    "recommendation_summaries": self._recommendation_summaries(
                        [
                            item
                            for target_items in recommendations_by_target.values()
                            for item in target_items
                            if str(item.get("family") or "") == "prompt"
                        ]
                    ),
                    "candidate_prompt_lines": prompt_candidate_lines,
                }
            )

        code_items = recommendations_by_target.get("code", [])
        if code_items:
            code_family_names = self._recommendation_family_names(code_items, family_payloads)
            known_code_family_names = [family for family in code_family_names if family in family_payloads]
            proposals.append(
                {
                    "layer": "code",
                    "mode": "review_required",
                    "summary": "Repeated low-score findings suggest a runtime or product-code follow-up.",
                    "reason": "Some gaps are better fixed through runtime checks, tooling, or workflow changes than prompt edits.",
                    "source_families": code_family_names,
                    "source_family_labels": [
                        str(family_payloads[family].get("label") or family) for family in known_code_family_names
                    ],
                    "recommendation_summaries": self._recommendation_summaries(code_items),
                }
            )

        human_items = recommendations_by_target.get("human", [])
        if human_items:
            human_family_names = self._recommendation_family_names(human_items, family_payloads)
            known_human_family_names = [family for family in human_family_names if family in family_payloads]
            proposals.append(
                {
                    "layer": "human",
                    "mode": "review_required",
                    "summary": "Some repeated issues still require manual curation or product-level judgment.",
                    "reason": "Human review is still the safest place for cross-role policy, prompt curation, and product tradeoffs.",
                    "source_families": human_family_names,
                    "source_family_labels": [
                        str(family_payloads[family].get("label") or family) for family in known_human_family_names
                    ],
                    "recommendation_summaries": self._recommendation_summaries(human_items),
                }
            )

        return proposals

    def build_plan(
        self,
        *,
        profile: AgentProfile,
        evaluations: Sequence[AgentEvaluation],
        current_prompt: str,
        extra_guidance: str = "",
        governance_signals: Optional[dict[str, Any]] = None,
        optimized_at: str,
    ) -> dict[str, Any]:
        normalized_governance = _normalize_governance(governance_signals)
        low_score_evaluations = [item for item in evaluations if item.score < self.low_score_threshold]

        families: dict[str, list[AgentEvaluation]] = {}
        for evaluation in low_score_evaluations:
            for family in self._families_for_evaluation(evaluation, normalized_governance):
                families.setdefault(family, []).append(evaluation)

        promoted_families = [
            self._build_family_payload(family, items, normalized_governance)
            for family, items in families.items()
            if len(items) >= self.repeat_threshold
        ]
        promoted_families.sort(
            key=lambda item: (
                {"high": 0, "medium": 1, "low": 2}.get(str(item.get("severity")), 9),
                -_coerce_count(item.get("repeat_count")),
                float(item.get("average_score") or 0.0),
            )
        )

        recommendations_by_target: dict[str, list[dict[str, Any]]] = {"agent": [], "code": [], "human": []}
        for family_payload in promoted_families:
            for recommendation in family_payload["recommendations"]:
                recommendations_by_target[recommendation["target"]].append(recommendation)

        selected_prompt_lines = self._selected_prompt_lines(recommendations_by_target, current_prompt)
        hold_reason = None
        if not promoted_families:
            hold_reason = "No repeated low-score issue families have reached the promotion threshold yet."
        elif not selected_prompt_lines and not _clean_text(extra_guidance):
            hold_reason = "Repeated low-score families were detected, but no new agent-level rule exceeded the dedupe threshold."
        layer_proposals = self._layer_proposals(
            promoted_families=promoted_families,
            recommendations_by_target=recommendations_by_target,
            selected_prompt_lines=selected_prompt_lines,
            extra_guidance=extra_guidance,
            hold_reason=hold_reason,
        )

        latest_evaluation = evaluations[0] if evaluations else None
        prompt_patch_status = "updated" if selected_prompt_lines or _clean_text(extra_guidance) else "held"
        average_low_score = (
            round(sum(item.score for item in low_score_evaluations) / len(low_score_evaluations), 2)
            if low_score_evaluations
            else None
        )

        report = {
            "optimizer_type": "independent_rule_layer_v1",
            "optimized_at": optimized_at,
            "agent_id": profile.agent_id,
            "agent_name": profile.name,
            "prompt_patch_status": prompt_patch_status,
            "hold_reason": hold_reason,
            "input_summary": {
                "current_prompt_chars": len(_clean_text(current_prompt)),
                "current_prompt_hash": sha1(_clean_text(current_prompt).encode("utf-8")).hexdigest()[:12]
                if _clean_text(current_prompt)
                else None,
                "current_prompt_preview": _compact_preview(current_prompt),
                "evaluation_window_size": len(evaluations),
                "governance_signal_present": bool(normalized_governance),
            },
            "low_score_summary": {
                "window_evaluation_count": len(evaluations),
                "low_score_count": len(low_score_evaluations),
                "repeated_family_count": len(promoted_families),
                "average_low_score": average_low_score,
                "latest_low_score": low_score_evaluations[0].score if low_score_evaluations else None,
                "low_score_threshold": self.low_score_threshold,
                "repeat_threshold": self.repeat_threshold,
            },
            "latest_evaluation": {
                "evaluation_id": latest_evaluation.evaluation_id,
                "score": latest_evaluation.score,
                "strengths_excerpt": _truncate(latest_evaluation.strengths, 160),
                "weaknesses_excerpt": _truncate(latest_evaluation.weaknesses, 160),
                "recommendations_excerpt": _truncate(latest_evaluation.recommendations, 160),
            }
            if latest_evaluation is not None
            else None,
            "issue_families": promoted_families,
            "recommendations_by_target": recommendations_by_target,
            "layer_proposals": layer_proposals,
            "selected_prompt_lines": selected_prompt_lines,
            "extra_guidance": _clean_text(extra_guidance) or None,
            "governance_snapshot": normalized_governance or None,
        }
        return report


__all__ = [
    "EVALUATION_WINDOW_SIZE",
    "IndependentAgentOptimizer",
    "LOW_SCORE_REPEAT_THRESHOLD",
    "LOW_SCORE_THRESHOLD",
    "OPTIMIZER_SOURCE_NAME",
]
