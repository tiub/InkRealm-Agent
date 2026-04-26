from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any, Optional

from .models import Artifact, ChapterRecord


WORKFLOW_STAGE_ORDER = {
    "empty": 0,
    "awaiting_canon_confirmation": 1,
    "ready_for_outline": 2,
    "ready_for_detail_outline": 3,
    "ready_for_director_review": 4,
    "ready_for_chapter": 5,
    "draft_available": 6,
}

GATE_THRESHOLD = 70
CHAPTER_GATE_REQUIRED = ["outline", "chapter_plan", "director_notes"]
CHAPTER_GATE_ADVISORY: list[str] = []

ARTIFACT_RULES: dict[str, dict[str, Any]] = {
    "outline": {
        "label": "故事大纲",
        "min_length": 1200,
        "min_keyword_hits": 3,
        "content_blocks": {
            "story_position": {
                "label": "题材/定位/基调",
                "keywords": ["题材", "定位", "基调", "风格"],
            },
            "world_background": {
                "label": "世界/背景/规则",
                "keywords": ["世界", "背景", "时代", "规则", "设定"],
            },
            "protagonist_setup": {
                "label": "主角/人物/目标",
                "keywords": ["主角", "人物", "目标", "动机"],
            },
            "plot_direction": {
                "label": "剧情/主线/走向",
                "keywords": ["剧情", "主线", "走向", "冲突", "结局", "三幕"],
            },
        },
    },
    "chapter_plan": {
        "label": "章节计划",
        "min_length": 600,
        "min_keyword_hits": 2,
        "content_blocks": {
            "chapter_goal": {
                "label": "章节目标",
                "keywords": ["章节目标", "本章目标", "任务"],
            },
            "core_conflict": {
                "label": "核心冲突",
                "keywords": ["冲突", "阻碍", "危机", "对抗"],
            },
            "progression_result": {
                "label": "推进/转折/结果",
                "keywords": ["推进", "转折", "结果", "结尾", "钩子"],
            },
        },
    },
    "director_notes": {
        "label": "导演笔记",
        "min_length": 400,
        "min_keyword_hits": 2,
        "content_blocks": {
            "scene_arrangement": {
                "label": "场景/段落/节奏",
                "keywords": ["场景", "段落", "节奏", "结构", "开场", "收束"],
            },
            "character_direction": {
                "label": "角色/视角/情绪",
                "keywords": ["角色", "人物", "视角", "情绪", "动机"],
            },
            "writing_directive": {
                "label": "写作指令/重点",
                "keywords": ["写作指令", "重点", "注意", "避免", "伏笔"],
            },
        },
    },
}

STAGE_REQUIREMENTS = {
    "stage1_world": "outline",
    "stage2_outline": "chapter_plan",
    "stage3_director": "director_notes",
}

ROOM_STAGE_SEQUENCE = tuple(STAGE_REQUIREMENTS.keys())


@dataclass
class WorkflowState:
    stage: str
    approved_canon: int
    proposed_canon: int
    artifacts: list[str]
    recommended_action: str
    next_chapter_number: int
    stage_gate: dict[str, Any] = field(default_factory=dict)
    chapter_gate: dict[str, Any] = field(default_factory=dict)

    @property
    def can_confirm(self) -> bool:
        return self.proposed_canon > 0

    @property
    def can_generate_outline(self) -> bool:
        return self.approved_canon > 0

    @property
    def can_generate_chapter(self) -> bool:
        return bool(self.chapter_gate.get("allowed"))

    @property
    def legacy_can_generate_chapter(self) -> bool:
        return legacy_can_generate_chapter(self.approved_canon, self.artifacts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "approved_canon": self.approved_canon,
            "proposed_canon": self.proposed_canon,
            "artifacts": list(self.artifacts),
            "recommended_action": self.recommended_action,
            "next_chapter_number": self.next_chapter_number,
            "stage_gate": dict(self.stage_gate),
            "chapter_gate": dict(self.chapter_gate),
            "can_confirm": self.can_confirm,
            "can_generate_outline": self.can_generate_outline,
            "can_generate_chapter": self.can_generate_chapter,
        }


def workflow_stage_rank(stage: str) -> int:
    return WORKFLOW_STAGE_ORDER.get(stage, 0)


def workflow_room_stage(workflow: WorkflowState) -> str:
    if workflow.stage in {"empty", "awaiting_canon_confirmation", "ready_for_outline"}:
        return "stage1_world"
    if workflow.stage == "ready_for_detail_outline":
        return "stage2_outline"
    if workflow.stage in {"ready_for_director_review", "ready_for_chapter", "draft_available"}:
        return "stage3_director"

    chapter_missing = set(workflow.chapter_gate.get("missing", []))
    if "outline" in chapter_missing:
        return "stage1_world"
    return "stage3_director"


def legacy_can_generate_chapter(approved_canon: int, artifacts: list[str]) -> bool:
    required = {"outline"}
    return approved_canon > 0 and required.issubset(set(artifacts))


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _find_matching_artifact(
    artifacts: list[Artifact],
    *,
    kind: str,
    chapter_number: Optional[int] = None,
) -> Optional[Artifact]:
    candidates = [artifact for artifact in artifacts if artifact.kind == kind]
    if chapter_number is not None:
        exact = [artifact for artifact in candidates if artifact.chapter_number == chapter_number]
        if exact:
            return exact[-1]
        return None
    return candidates[-1] if candidates else None


def _extract_embedded_quality_review(content: str) -> tuple[Optional[int], str]:
    normalized = str(content or "").strip()
    if not normalized:
        return None, ""

    quality_line = next(
        (
            line.strip("# -*：: ")
            for line in normalized.splitlines()
            if "质量结论" in line or "评分" in line or "/100" in line
        ),
        "",
    )
    score = None
    search_targets = [quality_line] if quality_line else []
    if quality_line and "质量结论" in quality_line:
        tail = re.split(r"质量结论\s*[:：]?", quality_line, maxsplit=1)[-1].strip()
        if tail and tail != quality_line:
            search_targets.insert(0, tail)
    if quality_line and any(token in quality_line for token in ["评分", "得分", "质量评分"]):
        tail = re.split(r"(?:评分|得分|质量评分)\s*[:：]?", quality_line, maxsplit=1)[-1].strip()
        if tail and tail not in search_targets:
            search_targets.insert(0, tail)

    if normalized not in search_targets:
        search_targets.append(normalized)

    for target in search_targets:
        explicit_match = re.search(r"(?:评分|得分|质量评分)?\s*[:：]?\s*(\d{2,3})\s*分", target)
        if explicit_match:
            score = int(explicit_match.group(1))
            break
        hundred_scale_match = re.search(r"(?<!\d)(\d{2,3})\s*/\s*100(?!\d)", target)
        if hundred_scale_match:
            score = int(hundred_scale_match.group(1))
            break
        standalone_match = re.search(r"(?<!\d)(\d{2,3})(?!\d)", target)
        if standalone_match:
            candidate = int(standalone_match.group(1))
            if candidate >= GATE_THRESHOLD:
                score = candidate
                break

    if score is None and quality_line and any(token in quality_line for token in ["满足", "通过", "可交接", "前置要求"]):
        score = GATE_THRESHOLD
    return score, quality_line


def _normalize_custom_required_items(raw: Any) -> dict[str, list[str]]:
    if not isinstance(raw, dict):
        return {}
    payload: dict[str, list[str]] = {}
    for artifact_kind, entries in raw.items():
        if artifact_kind not in ARTIFACT_RULES or not isinstance(entries, list):
            continue
        normalized = [str(entry).strip() for entry in entries if str(entry).strip()]
        if normalized:
            payload[artifact_kind] = normalized
    return payload


def _normalize_quality_reviews(raw: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, dict):
        return {}

    payload: dict[str, dict[str, Any]] = {}
    for stage, review in raw.items():
        if stage not in STAGE_REQUIREMENTS or not isinstance(review, dict):
            continue

        quality_score = review.get("quality_score")
        try:
            normalized_score = int(quality_score) if quality_score is not None else None
        except (TypeError, ValueError):
            normalized_score = None

        quality_reason = str(review.get("quality_reason") or "").strip()
        normalized_review: dict[str, Any] = {}
        if normalized_score is not None:
            normalized_review["quality_score"] = normalized_score
        if quality_reason:
            normalized_review["quality_reason"] = quality_reason
        if "allowed" in review:
            normalized_review["allowed"] = bool(review.get("allowed"))
        if isinstance(review.get("missing_items"), list):
            normalized_review["missing_items"] = [str(item).strip() for item in review["missing_items"] if str(item).strip()]
        if normalized_review:
            payload[stage] = normalized_review
    return payload


def _base_stage_gate() -> dict[str, Any]:
    return {
        "allowed": False,
        "rules_passed": False,
        "quality_passed": False,
        "threshold": GATE_THRESHOLD,
        "checks": [],
        "missing_items": [],
        "blocking_reason": None,
        "blocking_message": None,
    }


def _chapter_gate(
    *,
    artifacts: list[Artifact],
    chapters: list[ChapterRecord],
) -> dict[str, Any]:
    next_chapter_number = max((chapter.chapter_number for chapter in chapters), default=0) + 1

    outline = _find_matching_artifact(artifacts, kind="outline")
    chapter_plan = _find_matching_artifact(artifacts, kind="chapter_plan", chapter_number=next_chapter_number)
    director_notes = _find_matching_artifact(artifacts, kind="director_notes", chapter_number=next_chapter_number)

    missing: list[str] = []
    if outline is None:
        missing.append("outline")
    if chapter_plan is None:
        missing.append("chapter_plan")
    if director_notes is None:
        missing.append("director_notes")

    blocking_reason, blocking_message = _chapter_gate_blocking_reason({
        "missing": missing,
        "advisory_missing": [],
        "target_chapter_number": next_chapter_number,
    })
    return {
        "allowed": len(missing) == 0,
        "required": list(CHAPTER_GATE_REQUIRED),
        "missing": missing,
        "advisory_required": list(CHAPTER_GATE_ADVISORY),
        "advisory_missing": [],
        "target_chapter_number": next_chapter_number,
        "fallback_used": False,
        "advisory_fallback_used": False,
        "blocking_reason": blocking_reason,
        "blocking_message": blocking_message,
    }


def _chapter_gate_blocking_reason(chapter_gate: dict[str, Any]) -> tuple[str | None, str | None]:
    missing = list(chapter_gate.get("missing", []))
    target = chapter_gate.get("target_chapter_number")
    if missing:
        if "outline" in missing:
            return "missing_outline", "缺少正式大纲，当前还不能进入章节生成。"
        if "chapter_plan" in missing and "director_notes" in missing:
            return "chapter_preparation_incomplete", f"缺少第 {target} 章的章节计划与导演笔记，当前还不能进入正文生成。"
        if "chapter_plan" in missing:
            return "missing_chapter_plan", f"缺少第 {target} 章的章节计划，当前还不能进入正文生成。"
        if "director_notes" in missing:
            return "missing_director_notes", f"缺少第 {target} 章的导演笔记，当前还不能进入正文生成。"
        return "chapter_gate_blocked", "章节硬前置条件尚未满足。"
    return None, None


def _artifact_stage_checks(
    artifact_kind: str,
    artifact: Optional[Artifact],
    target_chapter_number: Optional[int],
    custom_required_items: list[str],
) -> tuple[list[dict[str, Any]], list[str], bool]:
    rule = ARTIFACT_RULES[artifact_kind]
    checks: list[dict[str, Any]] = []
    missing_items: list[str] = []

    if target_chapter_number is not None:
        checks.append(
            {
                "key": f"{artifact_kind}.target_chapter_number",
                "label": "目标章节",
                "passed": artifact is not None,
                "category": "target",
                "reason": (
                    f"已匹配第 {target_chapter_number} 章的 {rule['label']}"
                    if artifact is not None
                    else f"未找到第 {target_chapter_number} 章可用的 {rule['label']}"
                ),
                "expected": target_chapter_number,
                "actual": artifact.chapter_number if artifact is not None else None,
                "action": artifact_kind,
            }
        )

    checks.append(
        {
            "key": f"{artifact_kind}.presence",
            "label": rule["label"],
            "passed": artifact is not None,
            "category": "presence",
            "reason": f"{rule['label']}已存在" if artifact is not None else f"缺少{rule['label']}",
            "expected": "present",
            "actual": "present" if artifact is not None else "missing",
            "action": artifact_kind,
        }
    )

    if artifact is None:
        return checks, [artifact_kind], False

    content = str(artifact.content or "")
    actual_length = len(_clean_text(content))
    min_length = int(rule["min_length"])
    length_passed = actual_length >= min_length
    checks.append(
        {
            "key": f"{artifact_kind}.length",
            "label": "长度",
            "passed": length_passed,
            "category": "length",
            "reason": (
                f"长度达到要求（{actual_length}/{min_length}）"
                if length_passed
                else f"长度不足（{actual_length}/{min_length}）"
            ),
            "expected": min_length,
            "actual": actual_length,
            "action": artifact_kind,
        }
    )

    normalized_content = _clean_text(content)
    block_matches = 0
    for block_key, block_rule in rule["content_blocks"].items():
        keywords = [str(keyword).strip() for keyword in block_rule["keywords"] if str(keyword).strip()]
        matched_keyword = next((keyword for keyword in keywords if keyword in normalized_content), None)
        passed = matched_keyword is not None
        if passed:
            block_matches += 1
        else:
            missing_items.append(f"{artifact_kind}.{block_key}")
        checks.append(
            {
                "key": f"{artifact_kind}.{block_key}",
                "label": block_rule["label"],
                "passed": passed,
                "category": "content_block",
                "reason": (
                    f"已覆盖内容块：{block_rule['label']}"
                    if passed
                    else f"缺少内容块：{block_rule['label']}"
                ),
                "expected": keywords,
                "actual": matched_keyword,
                "action": artifact_kind,
            }
        )

    for index, required_text in enumerate(custom_required_items, start=1):
        passed = required_text in content
        if not passed:
            missing_items.append(f"{artifact_kind}.custom_required.{index}")
        checks.append(
            {
                "key": f"{artifact_kind}.custom_required.{index}",
                "label": f"自定义要求 {index}",
                "passed": passed,
                "category": "content_block",
                "reason": (
                    f"已覆盖自定义要求：{required_text}"
                    if passed
                    else f"缺少自定义要求：{required_text}"
                ),
                "expected": required_text,
                "actual": required_text if passed else None,
                "action": artifact_kind,
            }
        )

    required_blocks = len(rule["content_blocks"])
    required_hits = int(rule.get("min_keyword_hits", required_blocks))
    keyword_passed = block_matches >= required_hits
    checks.append(
        {
            "key": f"{artifact_kind}.keyword_hits",
            "label": "关键词命中",
            "passed": keyword_passed,
            "category": "keyword",
            "reason": (
                f"关键词命中达到要求（{block_matches}/{required_hits}）"
                if keyword_passed
                else f"关键词命中不足（{block_matches}/{required_hits}）"
            ),
            "expected": required_hits,
            "actual": block_matches,
            "action": artifact_kind,
        }
    )

    rules_passed = all(bool(check["passed"]) for check in checks)
    return checks, list(dict.fromkeys([artifact_kind, *missing_items])) if not rules_passed else [], rules_passed


def evaluate_stage_gate(
    *,
    current_stage: str,
    approved_canon: int,
    artifacts: list[Artifact],
    chapters: list[ChapterRecord],
    custom_required_items: Optional[dict[str, list[str]]] = None,
    quality_score: Optional[int] = None,
    quality_reason: Optional[str] = None,
) -> dict[str, Any]:
    payload = _base_stage_gate()
    artifact_kind = STAGE_REQUIREMENTS.get(current_stage)
    if artifact_kind is None:
        return payload

    chapter_gate = _chapter_gate(artifacts=artifacts, chapters=chapters)
    target_chapter_number = chapter_gate["target_chapter_number"] if artifact_kind != "outline" else None
    selected = (
        _find_matching_artifact(artifacts, kind=artifact_kind)
        if artifact_kind == "outline"
        else _find_matching_artifact(artifacts, kind=artifact_kind, chapter_number=target_chapter_number)
    )

    checks, missing_items, rules_passed = _artifact_stage_checks(
        artifact_kind=artifact_kind,
        artifact=selected,
        target_chapter_number=target_chapter_number,
        custom_required_items=(custom_required_items or {}).get(artifact_kind, []),
    )

    embedded_quality_score, embedded_quality_reason = _extract_embedded_quality_review(str(selected.content or "")) if selected is not None else (None, "")
    quality_value = int(quality_score) if quality_score is not None else embedded_quality_score
    quality_reason_text = str(quality_reason or "").strip() or embedded_quality_reason
    quality_passed = quality_value is not None and bool(quality_reason_text) and quality_value >= GATE_THRESHOLD
    checks.append(
        {
            "key": f"{artifact_kind}.quality",
            "label": "质量评分",
            "passed": quality_passed,
            "category": "quality",
            "reason": (
                f"质量评分通过（{quality_value}/{GATE_THRESHOLD}）"
                if quality_passed and quality_value is not None
                else f"缺少质量结论或评分不足（阈值 {GATE_THRESHOLD}）"
            ),
            "expected": GATE_THRESHOLD,
            "actual": quality_value,
            "action": artifact_kind,
        }
    )

    payload.update(
        {
            "allowed": rules_passed and quality_passed,
            "rules_passed": rules_passed,
            "quality_passed": quality_passed,
            "checks": checks,
            "missing_items": list(dict.fromkeys(missing_items)),
            "blocking_reason": None,
            "blocking_message": None,
        }
    )
    if not rules_passed:
        payload["blocking_reason"] = "stage_rules_incomplete"
        payload["blocking_message"] = "当前阶段产出还未满足规则检查，请先补齐缺失项。"
    elif not quality_passed:
        payload["blocking_reason"] = "stage_quality_blocked"
        payload["blocking_message"] = f"当前阶段缺少质量结论，或评分未达到阈值 {GATE_THRESHOLD}。"
    if quality_score is not None:
        payload["quality_score"] = int(quality_score)
    elif embedded_quality_score is not None:
        payload["quality_score"] = embedded_quality_score
    if quality_reason_text:
        payload["quality_reason"] = quality_reason_text
    return payload


def _recommended_action(
    *,
    stage: str,
    chapter_gate: dict[str, Any],
) -> str:
    missing = set(chapter_gate.get("missing", []))
    target_chapter_number = chapter_gate["target_chapter_number"]
    if stage == "empty":
        return "先生成一批世界设定候选，再逐步确认核心设定。"
    if stage == "awaiting_canon_confirmation":
        return "先确认当前设定，再推进到大纲阶段。"
    if "outline" in missing:
        return "当前最优先是补齐正式大纲。"
    if stage == "ready_for_detail_outline":
        return f"当前最优先是补齐第 {target_chapter_number} 章所需的细纲频道收口项。"
    if stage == "ready_for_director_review":
        return f"当前最优先是补齐第 {target_chapter_number} 章所需的导演频道收口项。"
    if chapter_gate.get("allowed"):
        return f"前置已齐，可以继续生成第 {target_chapter_number} 章。"
    return "当前已有章节草稿，可以继续推进下一章或安排修订。"


def workflow_recommended_action(*, stage: str, chapter_gate: dict[str, Any]) -> str:
    return _recommended_action(stage=stage, chapter_gate=chapter_gate)


def build_workflow_state(
    approved_canon: int,
    proposed_canon: int,
    artifacts: list[Artifact],
    chapters: list[ChapterRecord],
    *,
    custom_required_items: Optional[dict[str, list[str]]] = None,
    quality_score: Optional[int] = None,
    quality_reason: Optional[str] = None,
    stage_for_gate: Optional[str] = None,
) -> WorkflowState:
    artifact_kinds = [artifact.kind for artifact in artifacts]
    artifact_set = set(artifact_kinds)
    chapter_gate = _chapter_gate(artifacts=artifacts, chapters=chapters)
    drafted_exists = any(chapter.status == "drafted" for chapter in chapters)

    if approved_canon == 0 and proposed_canon == 0 and not artifact_set and not chapters:
        stage = "empty"
    elif approved_canon == 0 and proposed_canon > 0 and not artifact_set and not chapters:
        stage = "awaiting_canon_confirmation"
    elif "outline" not in artifact_set:
        stage = "ready_for_outline"
    elif not drafted_exists and stage_for_gate == "stage2_outline":
        stage = "ready_for_detail_outline"
    elif not drafted_exists and stage_for_gate == "stage3_director":
        stage = "ready_for_director_review"
    elif not drafted_exists and chapter_gate["allowed"]:
        stage = "ready_for_chapter"
    else:
        stage = "draft_available"

    workflow = WorkflowState(
        stage=stage,
        approved_canon=approved_canon,
        proposed_canon=proposed_canon,
        artifacts=artifact_kinds,
        recommended_action="",
        next_chapter_number=chapter_gate["target_chapter_number"],
        chapter_gate=chapter_gate,
    )
    gate_stage = stage_for_gate or workflow_room_stage(workflow)
    workflow.stage_gate = evaluate_stage_gate(
        current_stage=gate_stage,
        approved_canon=approved_canon,
        artifacts=artifacts,
        chapters=chapters,
        custom_required_items=_normalize_custom_required_items(custom_required_items),
        quality_score=quality_score,
        quality_reason=quality_reason,
    )
    workflow.recommended_action = _recommended_action(stage=stage, chapter_gate=chapter_gate)
    return workflow


def build_room_workflows(
    approved_canon: int,
    proposed_canon: int,
    artifacts: list[Artifact],
    chapters: list[ChapterRecord],
    *,
    custom_required_items: Optional[dict[str, list[str]]] = None,
    quality_reviews_by_stage: Optional[dict[str, dict[str, Any]]] = None,
) -> dict[str, WorkflowState]:
    normalized_required_items = _normalize_custom_required_items(custom_required_items)
    normalized_quality_reviews = _normalize_quality_reviews(quality_reviews_by_stage)
    workflows: dict[str, WorkflowState] = {}

    for room_stage in ROOM_STAGE_SEQUENCE:
        review = normalized_quality_reviews.get(room_stage, {})
        workflows[room_stage] = build_workflow_state(
            approved_canon,
            proposed_canon,
            artifacts,
            chapters,
            custom_required_items=normalized_required_items,
            quality_score=review.get("quality_score"),
            quality_reason=review.get("quality_reason"),
            stage_for_gate=room_stage,
        )

    return workflows


def room_gate_summary(room_workflows: dict[str, WorkflowState]) -> dict[str, Any]:
    passed_stages = [stage for stage, workflow in room_workflows.items() if bool(workflow.stage_gate.get("allowed"))]
    pending_stages = [stage for stage in ROOM_STAGE_SEQUENCE if stage in room_workflows and stage not in passed_stages]
    total = len([stage for stage in ROOM_STAGE_SEQUENCE if stage in room_workflows])

    return {
        "total": total,
        "completed": len(passed_stages),
        "all_passed": total > 0 and len(passed_stages) == total,
        "passed_stages": passed_stages,
        "pending_stages": pending_stages,
    }
