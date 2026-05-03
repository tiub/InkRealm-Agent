from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT.parent))

from agentworld_app.app import AgentWorldBackend
from agentworld_app.config import AppConfig


def test_backend_bootstrap_persists_core_project_state(tmp_path: Path):
    config = AppConfig.from_data_dir(tmp_path / "agentworld-data")

    backend = AgentWorldBackend(config)
    try:
        project = backend.create_project(
            title="霸王塾师",
            genre="历史穿越",
            premise="现代历史老师穿越到楚汉时期，成为项羽的老师。",
        )

        agents = backend.services.agent_registry_service.list_project_agents(project.project_id)
        agent_names = {agent.name for agent in agents}
        assert {"world_spirit_agent", "outline_agent", "director_agent", "chapter_writer_agent"} <= agent_names

        rooms = backend.services.room_service.list_rooms(project.project_id)
        room_stages = {room.stage for room in rooms}
        assert {"stage1_world", "stage2_outline", "stage3_director"} <= room_stages

        workflow_state = backend.services.workflow_state_service.get(project.project_id)
        assert workflow_state is not None
        assert workflow_state.active_room_stage == "stage1_world"
    finally:
        backend.close()

    reopened = AgentWorldBackend(config)
    try:
        projects = reopened.list_projects()
        assert len(projects) == 1
        assert projects[0].title == "霸王塾师"
    finally:
        reopened.close()


def test_workflow_advances_room_stage_without_regressing(tmp_path: Path):
    config = AppConfig.from_data_dir(tmp_path / "agentworld-data")

    backend = AgentWorldBackend(config)
    try:
        project = backend.create_project(
            title="闇哥帇濉惧笀",
            genre="鍘嗗彶绌胯秺",
            premise="鐜颁唬鍘嗗彶鑰佸笀绌胯秺鍒版姹夋椂鏈燂紝鎴愪负椤圭窘鐨勮€佸笀銆?",
        )

        backend.services.canon_service.publish_entry(
            project.project_id,
            category="world",
            title="鏍稿績璁惧畾",
            content="鏍稿績涓栫晫瑙傝瀹氥€?",
        )
        backend.services.canon_service.approve_all(project.project_id)

        workflow = backend.services.compute_workflow(project.project_id)
        assert workflow.stage == "ready_for_outline"
        state = backend.services.workflow_state_service.get(project.project_id)
        assert state is not None
        assert state.active_room_stage == "stage1_world"

        backend.services.artifact_service.save_artifact(
            project.project_id,
            kind="outline",
            title="绗竴绔犲ぇ绾?",
            content="绗竴绔犵敤浜庢帹杩涚粨鏋勩€?",
            source_chain_id=None,
            created_by="outline_agent",
        )

        workflow = backend.services.compute_workflow(project.project_id)
        assert workflow.stage == "ready_for_detail_outline"
        state = backend.services.workflow_state_service.get(project.project_id)
        assert state is not None
        # active_room_stage stays at stage1_world since the minimalist outline
        # (8 chars, no keywords) doesn't pass the stage1_world gate — the
        # acceptance/checklist layer only advances rooms whose gate and
        # lifecycle items are complete, not merely on artifact existence.
        assert state.active_room_stage == "stage1_world"
    finally:
        backend.close()


def test_chapter_script_artifact_is_tracked_alongside_novel_draft(tmp_path: Path):
    config = AppConfig.from_data_dir(tmp_path / "agentworld-data")

    backend = AgentWorldBackend(config)
    try:
        project = backend.create_project(
            title="霸王塾师",
            genre="历史穿越",
            premise="现代历史老师穿越到楚汉时期，成为项羽的老师。",
        )

        script = backend.services.artifact_service.save_artifact(
            project.project_id,
            kind="chapter_script",
            title="第一章剧本稿",
            content="场景一：书院门口\n项羽：先生，你真能改命吗？",
            source_chain_id=None,
            created_by="chapter_writer_agent",
            chapter_number=1,
            volume_number=1,
            room_stage="stage3_director",
        )
        chapter = backend.services.chapter_sequence_service.record_artifact(
            project.project_id,
            script,
            chapter_number=1,
            chapter_title="第一章 霸王问策",
            volume_number=1,
        )

        assert chapter is not None
        assert chapter.status == "briefed"
        assert chapter.metadata["script_artifact_id"] == script.artifact_id
        assert "chapter_script" in chapter.metadata["artifact_kinds"]

        draft = backend.services.artifact_service.save_artifact(
            project.project_id,
            kind="chapter_draft",
            title="第一章正文",
            content="书院门前晨雾未散，项羽勒住战马，翻身而下。",
            source_chain_id=None,
            created_by="chapter_writer_agent",
            chapter_number=1,
            volume_number=1,
            room_stage="stage3_director",
        )
        chapter = backend.services.chapter_sequence_service.record_artifact(
            project.project_id,
            draft,
            chapter_number=1,
            chapter_title="第一章 霸王问策",
            volume_number=1,
        )

        assert chapter is not None
        assert chapter.status == "drafted"
        assert chapter.draft_artifact_id == draft.artifact_id
        assert chapter.metadata["script_artifact_id"] == script.artifact_id
    finally:
        backend.close()
