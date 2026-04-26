from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT.parent))

from agentflow import LLMConfig
from agentflow.llm.base import BaseLLM, LLMResponse
from agentworld_app.app import AgentWorldBackend
from agentworld_app.config import AppConfig
from agentworld_app.runtime.agents import resolve_agent_runtime_config
from agentworld_app.runtime.workspace_factory import build_runtime
from agentworld_app.web.snapshot_builder import SnapshotBuilder


def _build_backend(tmp_path: Path) -> AgentWorldBackend:
    return AgentWorldBackend(AppConfig.from_data_dir(tmp_path / "agentworld-data"))


class _SnapshotFakeLLM(BaseLLM):
    def __init__(self, agent_name: str):
        super().__init__(model=f"snapshot-{agent_name}")
        self.agent_name = agent_name

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        return LLMResponse(content=f"[{self.agent_name}] idle", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            on_token(response.content)
        return response


def _snapshot_llm_factory(agent_name: str, _llm_config: LLMConfig) -> BaseLLM:
    return _SnapshotFakeLLM(agent_name)


def _build_snapshot(backend: AgentWorldBackend, project_id: str) -> dict:
    project = backend.get_project(project_id)
    assert project is not None
    runtime = build_runtime(
        project=project,
        services=backend.services,
        workspace_db_path=backend.config.workspace_db_path,
        agent_runtime=resolve_agent_runtime_config(llm_factory=_snapshot_llm_factory),
    )
    try:
        thread = backend.services.room_thread_service.get_by_stage(project_id, "stage1_world")
        assert thread is not None
        return SnapshotBuilder(backend.services).build_snapshot(
            runtime=runtime,
            project_id=project_id,
            chain_id=thread.current_chain_id,
            current_room_stage="stage1_world",
        )
    finally:
        runtime.workspace.close()


def test_content_network_backfills_legacy_models(tmp_path: Path) -> None:
    backend = _build_backend(tmp_path)
    try:
        project = backend.create_project(
            title="内容网络回填",
            genre="奇幻",
            premise="验证统一内容网络可以从旧模型回填。",
        )
        backend.services.canon_service.publish_entry(
            project.project_id,
            category="rule",
            title="禁夜律",
            content="子时之后不得擅自离城。",
        )
        backend.services.character_registry_service.upsert_character(
            project.project_id,
            name="沈砚",
            role="主角",
            summary="擅长推演局势的年轻书生。",
        )
        backend.services.artifact_service.save_artifact(
            project.project_id,
            kind="outline",
            title="总纲",
            content="第一卷讲述边城夜禁背后的真相。",
            source_chain_id=None,
            created_by="outline_agent",
        )
        backend.services.foreshadow_service.create_foreshadow(
            project.project_id,
            title="铜铃异响",
            setup="夜半时城门铜铃无风自动。",
            payoff_target="第一卷末揭示它与旧王朝密库有关。",
        )
        source_post = backend.services.channel_post_service.create_post(
            project_id=project.project_id,
            room_stage="stage1_world",
            domain="world_rule",
            title="夜禁帖子",
            proposer_name="测试者",
            status="published",
        )
        materials = backend.services.channel_post_service.materials
        revisions = backend.services.channel_post_service.revisions
        material = materials.create(
            project_id=project.project_id,
            source_post_id=source_post.post_id,
            room_stage="stage1_world",
            domain="world_rule",
            title="夜禁共识",
            status="active",
        )
        revision = revisions.create(
            material_id=material.material_id,
            project_id=project.project_id,
            source_post_id=source_post.post_id,
            title="夜禁共识",
            content="夜禁并非纯粹军事措施，而是封印阵法的一部分。",
            status="active",
        )
        materials.update(
            material.material_id,
            active_revision_id=revision.revision_id,
            current_version=revision.version,
            status="active",
        )

        payload = backend.services.content_network_service.snapshot_payload(project.project_id)
        source_modes = {item["source_mode"] for item in payload["content_documents"]}
        doc_types = {item["doc_type"] for item in payload["content_documents"]}

        assert {"legacy_canon", "legacy_character", "legacy_artifact", "legacy_foreshadow", "legacy_public_material"} <= source_modes
        assert {"rule_profile", "character_profile", "outline", "plot_thread_state", "shared_reference"} <= doc_types
        assert payload["content_scope_index"]["by_dimension"]
    finally:
        backend.close()


def test_native_save_production_doc_projects_to_legacy_artifact(tmp_path: Path) -> None:
    backend = _build_backend(tmp_path)
    try:
        project = backend.create_project(
            title="内容网络写入",
            genre="历史",
            premise="验证 production_doc 会投影回旧 artifact。",
        )

        payload = backend.services.content_network_service.save_production_doc(
            project.project_id,
            doc_type="chapter_draft",
            title="第一章 山雨欲来",
            raw_content="山雨压城，沈砚在城门下看见了那枚旧铜铃。",
            created_by="chapter_writer_agent",
            scopes=[
                {"dimension": "chapter_scope", "scope_key": "chapter_number", "scope_value": "1"},
                {"dimension": "hierarchy_scope", "scope_key": "level", "scope_value": "chapter"},
                {"dimension": "hierarchy_scope", "scope_key": "volume_number", "scope_value": "1"},
            ],
        )

        projection = payload.get("legacy_projection") or {}
        artifact = projection.get("artifact") or {}
        chapter = projection.get("chapter") or {}
        latest_artifact = backend.services.artifact_service.load_latest_artifact(
            project.project_id,
            "chapter_draft",
            chapter_number=1,
            volume_number=1,
        )

        assert artifact["kind"] == "chapter_draft"
        assert chapter["chapter_number"] == 1
        assert latest_artifact is not None
        assert latest_artifact.metadata["content_document_id"] == payload["document_id"]
        assert latest_artifact.metadata["content_document_source"] == "native_projection"
    finally:
        backend.close()


def test_state_sheet_and_relation_query_work_together(tmp_path: Path) -> None:
    backend = _build_backend(tmp_path)
    try:
        project = backend.create_project(
            title="状态关系",
            genre="悬疑",
            premise="验证 state_sheet 与 related query。",
        )
        character = backend.services.content_network_service.save_entity_doc(
            project.project_id,
            doc_type="character_profile",
            title="沈砚",
            raw_content="边城书生，善于从异象中找出秩序。",
            created_by="world_spirit_agent",
        )
        sheet = backend.services.content_network_service.save_state_sheet(
            project.project_id,
            title="第一章开章状态",
            sheet_kind="chapter_open",
            checkpoint="chapter_open",
            created_by="director_agent",
            scopes=[
                {"dimension": "chapter_scope", "scope_key": "chapter_number", "scope_value": "1"},
                {"dimension": "hierarchy_scope", "scope_key": "level", "scope_value": "chapter"},
                {"dimension": "entity_scope", "scope_key": "character_name", "scope_value": "沈砚"},
            ],
            relations=[
                {
                    "relation_type": "updates",
                    "target_target_type": "document",
                    "target_id": character["document_id"],
                }
            ],
            blocks=[
                {
                    "block_key": "shen-yan-state",
                    "block_type": "state",
                    "block_subtype": "character_state_block",
                    "title": "沈砚状态",
                    "raw_content": "他表面平静，实际已察觉夜禁背后另有秘密。",
                    "structured_payload": {"role": "主角"},
                }
            ],
        )

        chapter_docs = backend.services.content_network_service.list_project_documents(
            project.project_id,
            scope_filters={"chapter_scope": "1"},
        )
        related = backend.services.content_network_service.query_related_content(
            project.project_id,
            target_type="document",
            target_id=character["document_id"],
        )

        assert any(item["document_id"] == sheet["document_id"] for item in chapter_docs)
        assert any(item["document_id"] == sheet["document_id"] for item in related["documents"])
        assert any(item["relation_type"] == "updates" for item in related["relations"])
    finally:
        backend.close()


def test_snapshot_includes_content_network_payload(tmp_path: Path) -> None:
    backend = _build_backend(tmp_path)
    try:
        project = backend.create_project(
            title="快照内容网络",
            genre="玄幻",
            premise="验证 snapshot 新字段。",
        )
        backend.services.content_network_service.save_entity_doc(
            project.project_id,
            doc_type="rule_profile",
            title="灵纹共鸣",
            raw_content="同源灵纹会在近距离内互相放大。",
            created_by="world_spirit_agent",
        )

        snapshot = _build_snapshot(backend, project.project_id)

        assert "content_documents" in snapshot
        assert "content_blocks" in snapshot
        assert "content_relations" in snapshot
        assert "content_scope_index" in snapshot
        assert snapshot["content_documents"]
        assert isinstance(snapshot["content_scope_index"]["targets"], dict)
    finally:
        backend.close()


def test_content_network_reuses_existing_revision_when_legacy_backfill_repeats(tmp_path: Path) -> None:
    backend = _build_backend(tmp_path)
    try:
        project = backend.create_project(
            title="重复回填",
            genre="奇幻",
            premise="验证 legacy 回填重复执行时不会重复写入相同 document/version。",
        )
        backend.services.character_registry_service.upsert_character(
            project.project_id,
            name="沈砚",
            role="主角",
            summary="擅长推演局势的年轻书生。",
        )

        first = backend.services.content_network_service.snapshot_payload(project.project_id)
        second = backend.services.content_network_service.snapshot_payload(project.project_id)
        documents = [item for item in second["content_documents"] if item["doc_type"] == "character_profile"]

        assert len(documents) == 1
        revisions = list(documents[0].get("revisions") or [])
        assert len(revisions) == 1
        assert first["content_documents"][0]["current_revision"]["revision_id"] == revisions[0]["revision_id"]
    finally:
        backend.close()


