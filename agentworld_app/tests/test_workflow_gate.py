from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT.parent))

from agentworld_app.domain.models import Artifact, ChapterRecord
from agentworld_app.domain.workflow import build_workflow_state, evaluate_stage_gate


def _artifact(kind: str, content: str, *, chapter_number: int | None = None) -> Artifact:
    return Artifact(
        artifact_id=f"{kind}-{chapter_number or 'latest'}",
        project_id="project-1",
        kind=kind,
        title=kind,
        content=content,
        version=1,
        source_chain_id=None,
        created_by="test",
        chapter_number=chapter_number,
    )


def _chapter(number: int, status: str = "drafted") -> ChapterRecord:
    return ChapterRecord(
        chapter_id=f"chapter-{number}",
        project_id="project-1",
        volume_number=1,
        chapter_number=number,
        title=f"第{number}章",
        status=status,
        brief_artifact_id=None,
        draft_artifact_id=None,
    )


def test_outline_gate_rule_boundaries() -> None:
    valid_outline = "题材 世界 主角 剧情 " + ("设定" * 600)
    invalid_outline = "题材 世界 " + ("设定" * 600)

    passed = evaluate_stage_gate(
        current_stage="stage1_world",
        approved_canon=1,
        artifacts=[_artifact("outline", valid_outline)],
        chapters=[],
        quality_score=70,
        quality_reason="结构完整",
    )
    blocked = evaluate_stage_gate(
        current_stage="stage1_world",
        approved_canon=1,
        artifacts=[_artifact("outline", invalid_outline)],
        chapters=[],
        quality_score=70,
        quality_reason="长度够但内容块不足",
    )

    assert passed["rules_passed"] is True
    assert passed["quality_passed"] is True
    assert passed["allowed"] is True
    assert blocked["rules_passed"] is False
    assert "outline.plot_direction" in blocked["missing_items"]


def test_chapter_gate_first_chapter_fallback_and_post_draft_exact_match() -> None:
    workflow = build_workflow_state(
        1,
        0,
        [
            _artifact("outline", "题材 世界 主角 剧情 " + ("设定" * 300)),
            _artifact("chapter_plan", "章节目标 冲突 结果 " + ("计划" * 220)),
            _artifact("director_notes", "场景 角色 重点 " + ("笔记" * 150)),
        ],
        [],
    )
    assert workflow.chapter_gate["allowed"] is True
    assert workflow.chapter_gate["target_chapter_number"] == 1
    assert workflow.chapter_gate["fallback_used"] is True

    drafted_workflow = build_workflow_state(
        1,
        0,
        [
            _artifact("outline", "题材 世界 主角 剧情 " + ("设定" * 300)),
            _artifact("chapter_plan", "章节目标 冲突 结果 " + ("计划" * 220)),
            _artifact("director_notes", "场景 角色 重点 " + ("笔记" * 150)),
        ],
        [_chapter(1)],
    )
    assert drafted_workflow.chapter_gate["allowed"] is False
    assert drafted_workflow.chapter_gate["target_chapter_number"] == 2
    assert drafted_workflow.chapter_gate["fallback_used"] is False
    assert drafted_workflow.chapter_gate["missing"] == ["chapter_plan", "director_notes"]

    exact_match_workflow = build_workflow_state(
        1,
        0,
        [
            _artifact("outline", "题材 世界 主角 剧情 " + ("设定" * 300)),
            _artifact("chapter_plan", "章节目标 冲突 结果 " + ("计划" * 220), chapter_number=2),
            _artifact("director_notes", "场景 角色 重点 " + ("笔记" * 150), chapter_number=2),
        ],
        [_chapter(1)],
    )
    assert exact_match_workflow.chapter_gate["allowed"] is True
    assert exact_match_workflow.chapter_gate["fallback_used"] is False


def test_stage_gate_blocks_when_quality_missing_or_below_threshold() -> None:
    artifacts = [_artifact("outline", "题材 世界 主角 剧情 " + ("设定" * 600))]

    missing_quality = evaluate_stage_gate(
        current_stage="stage1_world",
        approved_canon=1,
        artifacts=artifacts,
        chapters=[],
    )
    low_quality = evaluate_stage_gate(
        current_stage="stage1_world",
        approved_canon=1,
        artifacts=artifacts,
        chapters=[],
        quality_score=69,
        quality_reason="差一点",
    )
    passing_quality = evaluate_stage_gate(
        current_stage="stage1_world",
        approved_canon=1,
        artifacts=artifacts,
        chapters=[],
        quality_score=70,
        quality_reason="通过",
    )

    assert missing_quality["rules_passed"] is True
    assert missing_quality["quality_passed"] is False
    assert missing_quality["allowed"] is False
    assert low_quality["quality_passed"] is False
    assert low_quality["allowed"] is False
    assert passing_quality["allowed"] is True
