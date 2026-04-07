from __future__ import annotations

from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT.parent))

from agentworld_app.app import AgentWorldBackend
from agentworld_app.config import AppConfig
from agentworld_app.domain.models import AgentProfile
from agentworld_app.runtime.agents import describe_agent_permissions, resolve_agent_prompt, resolve_agent_runtime_config
from agentworld_app.runtime.experience_packs import (
    EXPERIENCE_PACK_REFS_METADATA_KEY,
    list_available_experience_packs,
)
from agentworld_app.runtime.prompt_packs import list_available_prompt_packs
from agentworld_app.runtime.prompt_patches import PROMPT_PATCH_METADATA_KEY
from agentworld_app.runtime.prompt_loader import configure_prompt_dir_override, load_prompt_text, resolve_builtin_prompt
from agentworld_app.runtime.skills import runtime_skill_roots


@pytest.fixture(autouse=True)
def reset_prompt_dir_override():
    configure_prompt_dir_override(None)
    yield
    configure_prompt_dir_override(None)


def _build_profile(
    *,
    name: str,
    label: str,
    kind: str,
    system_prompt: str | None = None,
    metadata: dict | None = None,
) -> AgentProfile:
    return AgentProfile(
        agent_id="agent-test",
        project_id="project-test",
        name=name,
        label=label,
        description="test profile",
        kind=kind,
        source="test",
        status="active",
        system_prompt=system_prompt,
        metadata=metadata or {},
    )


def test_resolve_agent_prompt_prefers_explicit_then_builtin_then_fallback() -> None:
    explicit_profile = _build_profile(
        name="world_spirit_agent",
        label="Explicit Prompt",
        kind="owner",
        system_prompt="CUSTOM PROMPT",
    )
    explicit_prompt = resolve_agent_prompt(explicit_profile)
    assert explicit_prompt.startswith("CUSTOM PROMPT")
    assert "[Prompt Packs]" in explicit_prompt
    assert "Source Refs Protocol" in explicit_prompt

    builtin_profile = _build_profile(
        name="world_spirit_agent",
        label="World Owner",
        kind="owner",
    )
    builtin_prompt = resolve_agent_prompt(builtin_profile)
    assert "publish_canon" in builtin_prompt
    assert "approve_canon" in builtin_prompt
    assert "[Prompt Packs]" in builtin_prompt
    assert "Source Refs Protocol" in builtin_prompt
    assert "{owner_coordination_guide}" not in builtin_prompt
    assert "{owner_staffing_guide}" not in builtin_prompt

    fallback_owner = _build_profile(
        name="research_owner",
        label="Research Owner",
        kind="owner",
    )
    owner_prompt = resolve_agent_prompt(fallback_owner)
    assert "Research Owner" in owner_prompt
    assert "create_project_agent" in owner_prompt
    assert "{profile_label}" not in owner_prompt

    fallback_specialist = _build_profile(
        name="history_specialist",
        label="History Specialist",
        kind="specialist",
    )
    specialist_prompt = resolve_agent_prompt(fallback_specialist)
    assert "History Specialist" in specialist_prompt
    assert "canon" in specialist_prompt
    assert "artifact" in specialist_prompt


def test_resolve_agent_prompt_appends_project_patch_after_base_prompt() -> None:
    profile = _build_profile(
        name="world_spirit_agent",
        label="World Owner",
        kind="owner",
        metadata={PROMPT_PATCH_METADATA_KEY: "[Project Prompt Patch]\nCall ensure_specialist_agent earlier."},
    )

    prompt = resolve_agent_prompt(profile)

    assert "approve_canon" in prompt
    assert "[Project Prompt Patch]" in prompt
    assert "Call ensure_specialist_agent earlier." in prompt
    assert prompt.index("approve_canon") < prompt.index("[Project Prompt Patch]")


def test_resolve_agent_prompt_includes_experience_packs_before_project_patch() -> None:
    profile = _build_profile(
        name="world_spirit_agent",
        label="World Owner",
        kind="owner",
        metadata={
            EXPERIENCE_PACK_REFS_METADATA_KEY: ["owner_collaboration_first", "structured_methodology_checklist"],
            PROMPT_PATCH_METADATA_KEY: "[Project Prompt Patch]\nKeep staffing visible.",
        },
    )

    prompt = resolve_agent_prompt(profile)

    assert "approve_canon" in prompt
    assert "[Prompt Packs]" in prompt
    assert "[Experience Packs]" in prompt
    assert "Collaboration First" in prompt
    assert "Structured Methodology Checklist" in prompt
    assert "[Project Prompt Patch]" in prompt
    assert prompt.index("[Prompt Packs]") < prompt.index("[Experience Packs]")
    assert prompt.index("[Experience Packs]") < prompt.index("[Project Prompt Patch]")


def test_list_available_experience_packs_exposes_builtin_library() -> None:
    packs = list_available_experience_packs()

    names = {item["name"] for item in packs}
    assert "owner_collaboration_first" in names
    assert "acceptance_evidence_gate" in names
    assert "structured_methodology_checklist" in names
    collaboration_pack = next(item for item in packs if item["name"] == "owner_collaboration_first")
    assert collaboration_pack["title"] == "Collaboration First"
    assert collaboration_pack["source"] == "builtin"


def test_list_available_prompt_packs_exposes_builtin_protocol_and_tool_memory() -> None:
    packs = list_available_prompt_packs()

    names = {item["name"] for item in packs}
    assert "source_refs_protocol" in names
    assert "tool_memory/owner_workflow_tools" in names
    assert "tool_memory/chapter_writer_tools" in names

    source_pack = next(item for item in packs if item["name"] == "source_refs_protocol")
    assert source_pack["title"] == "Source Refs Protocol"
    assert source_pack["source"] == "builtin"


def test_runtime_config_can_override_prompt_directory_from_env_file(tmp_path: Path) -> None:
    prompt_dir = tmp_path / "prompts"
    prompt_dir.mkdir()
    (prompt_dir / "owner_coordination_guide.md").write_text("COORDINATION", encoding="utf-8")
    (prompt_dir / "owner_staffing_guide.md").write_text("STAFFING", encoding="utf-8")
    (prompt_dir / "world_spirit_agent.md").write_text(
        "Builtin prompt :: {owner_coordination_guide} :: {owner_staffing_guide}",
        encoding="utf-8",
    )
    (prompt_dir / "registered_owner_fallback.md").write_text(
        "Owner fallback :: {profile_label} :: {owner_coordination_guide} :: {owner_staffing_guide}",
        encoding="utf-8",
    )
    (prompt_dir / "registered_specialist_fallback.md").write_text(
        "Specialist fallback :: {profile_label}",
        encoding="utf-8",
    )

    env_path = tmp_path / ".env"
    env_path.write_text(
        "\n".join(
            [
                "API_KEY=test-key",
                "BASE_URL=http://example.invalid/v1",
                "MODEL_ID=test-model",
                f"AGENTWORLD_PROMPT_DIR={prompt_dir}",
            ]
        ),
        encoding="utf-8",
    )

    runtime_config = resolve_agent_runtime_config(env_path=env_path)

    assert runtime_config.llm_config.model == "test-model"
    assert resolve_builtin_prompt("world_spirit_agent") == "Builtin prompt :: COORDINATION :: STAFFING"

    owner_prompt = resolve_agent_prompt(
        _build_profile(
            name="custom_owner",
            label="Custom Owner",
            kind="owner",
        )
    )
    specialist_prompt = resolve_agent_prompt(
        _build_profile(
            name="custom_specialist",
            label="Custom Specialist",
            kind="specialist",
        )
    )
    assert owner_prompt.startswith("Owner fallback :: Custom Owner :: COORDINATION :: STAFFING")
    assert "[Prompt Packs]" in owner_prompt
    assert specialist_prompt.startswith("Specialist fallback :: Custom Specialist")
    assert "[Prompt Packs]" in specialist_prompt


def test_load_prompt_text_falls_back_to_builtin_dir_when_override_file_is_missing(tmp_path: Path) -> None:
    prompt_dir = tmp_path / "prompts"
    prompt_dir.mkdir()

    builtin_text = load_prompt_text("specialists/historical_consultant.md")
    override_text = load_prompt_text("specialists/historical_consultant.md", prompt_dir)

    assert override_text == builtin_text
    assert "历史顾问" in override_text


def test_specialist_library_uses_external_prompt_files_and_override_directory(tmp_path: Path) -> None:
    prompt_dir = tmp_path / "prompts"
    specialist_dir = prompt_dir / "specialists"
    specialist_dir.mkdir(parents=True)
    (specialist_dir / "historical_consultant.md").write_text("CUSTOM HISTORY PROMPT", encoding="utf-8")

    configure_prompt_dir_override(prompt_dir)

    backend = AgentWorldBackend(AppConfig.from_data_dir(tmp_path / "agentworld-data"))
    try:
        project = backend.create_project(
            title="楚汉重构",
            genre="历史架空",
            premise="需要历史顾问先给出制度与事件顺序边界。",
        )

        result = backend.services.agent_registry_service.ensure_specialists_for_request(
            project=project,
            project_id=project.project_id,
            room_stage="stage1_world",
            request="请补一位历史顾问，先核对历史边界。",
            room_service=backend.services.room_service,
            force=True,
        )

        assert result["specialties"] == ["historical_consultant"]
        assert len(result["created_agents"]) == 1

        created_agent = backend.services.agent_registry_service.get_agent(result["created_agents"][0]["agent_id"])
        assert created_agent is not None
        assert created_agent.system_prompt == "CUSTOM HISTORY PROMPT"
    finally:
        backend.close()


def test_runtime_skill_tools_are_visible_without_enabling_local_file_access() -> None:
    owner_profile = _build_profile(
        name="world_spirit_agent",
        label="World Owner",
        kind="owner",
    )
    specialist_profile = _build_profile(
        name="chapter_writer_agent",
        label="Chapter Writer",
        kind="specialist",
    )

    owner_permissions = describe_agent_permissions(owner_profile)
    specialist_permissions = describe_agent_permissions(specialist_profile)

    assert "list_skills" in owner_permissions["tool_permissions"]
    assert "read_skill" in owner_permissions["tool_permissions"]
    assert "read_skill" in specialist_permissions["tool_permissions"]
    assert "list_skills" not in specialist_permissions["tool_permissions"]

    read_skill_detail = next(item for item in specialist_permissions["tool_details"] if item["name"] == "read_skill")
    assert "novel_channel_workflow" in read_skill_detail["description"]
    assert "script_to_novel_conversion" in read_skill_detail["description"]
    assert "skill_name/filename" in read_skill_detail["parameters"]["properties"]["name"]["description"]

    file_access_scope = "\n".join(specialist_permissions["file_access_scope"])
    assert "未开放本地文件系统读写工具" in file_access_scope
    assert "skill 资料库" in file_access_scope


def test_runtime_skill_roots_include_builtin_skill_library() -> None:
    roots = runtime_skill_roots()

    assert roots
    assert any(path.endswith("runtime\\prompts\\skills") or path.endswith("runtime/prompts/skills") for path in roots)
