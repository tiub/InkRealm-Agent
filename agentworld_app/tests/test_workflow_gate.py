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


def test_chapter_gate_requires_exact_target_chapter_artifacts() -> None:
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
    assert workflow.chapter_gate["allowed"] is False
    assert workflow.chapter_gate["target_chapter_number"] == 1
    assert workflow.chapter_gate["fallback_used"] is False
    assert workflow.chapter_gate["missing"] == ["chapter_plan", "director_notes"]
    assert workflow.chapter_gate["blocking_reason"] == "chapter_preparation_incomplete"
    assert workflow.chapter_gate["blocking_message"] == "缺少第 1 章的章节计划与导演笔记，当前还不能进入正文生成。"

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
    assert drafted_workflow.chapter_gate["blocking_reason"] == "chapter_preparation_incomplete"
    assert drafted_workflow.chapter_gate["blocking_message"] == "缺少第 2 章的章节计划与导演笔记，当前还不能进入正文生成。"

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
    assert exact_match_workflow.chapter_gate["blocking_reason"] is None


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
    assert missing_quality["blocking_reason"] == "stage_quality_blocked"
    assert missing_quality["blocking_message"] == "当前阶段缺少质量结论，或评分未达到阈值 70。"
    assert low_quality["quality_passed"] is False
    assert low_quality["allowed"] is False
    assert low_quality["blocking_reason"] == "stage_quality_blocked"
    assert passing_quality["allowed"] is True
    assert passing_quality["blocking_reason"] is None


def test_stage_gate_accepts_embedded_quality_review_for_current_artifact() -> None:
    director_notes = """
场景安排：第一场先写异常执行的现场，第二场转入复核记录的细微偏差，结尾用未上报的异常笔记收束。
角色视角情绪动机：角色保持专业克制，以单一视角观察系统与同事反馈，情绪从平静转向警觉，动机是确认结果是否可靠。
写作指令：重点写出细节错位与回放验证，注意不要展开世界观设定，避免直接解释系统真相，保留伏笔。
质量结论：当前 director notes 已满足章节生成前置要求，评分 85 分。
""" + ("笔记" * 220)

    gate = evaluate_stage_gate(
        current_stage="stage3_director",
        approved_canon=0,
        artifacts=[_artifact("director_notes", director_notes, chapter_number=1)],
        chapters=[],
    )

    assert gate["rules_passed"] is True
    assert gate["quality_passed"] is True
    assert gate["allowed"] is True
    assert gate["quality_score"] == 85
    assert "质量结论" in gate["quality_reason"]


def test_stage_gate_accepts_embedded_quality_review_without_explicit_score() -> None:
    director_notes = """
场景安排：先建立执行现场，再写复核偏差，结尾用异常笔记收束。
角色视角情绪动机：角色保持单一视角与克制情绪，动机是确认结果是否可靠。
写作指令：重点写细节错位，注意压住解释，避免提前揭晓真相，保留伏笔。
质量结论：当前 director notes 已满足章节生成前置要求。
""" + ("笔记" * 220)

    gate = evaluate_stage_gate(
        current_stage="stage3_director",
        approved_canon=0,
        artifacts=[_artifact("director_notes", director_notes, chapter_number=1)],
        chapters=[],
    )

    assert gate["quality_passed"] is True
    assert gate["allowed"] is True
    assert gate["quality_score"] == 70
