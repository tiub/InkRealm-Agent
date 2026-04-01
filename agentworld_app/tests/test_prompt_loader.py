from __future__ import annotations

from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT.parent))

from agentworld_app.domain.models import AgentProfile
from agentworld_app.runtime.agents import resolve_agent_prompt, resolve_agent_runtime_config
from agentworld_app.runtime.prompt_loader import configure_prompt_dir_override, resolve_builtin_prompt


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
    )


def test_resolve_agent_prompt_prefers_explicit_then_builtin_then_fallback() -> None:
    explicit_profile = _build_profile(
        name="world_spirit_agent",
        label="显式提示词",
        kind="owner",
        system_prompt="CUSTOM PROMPT",
    )
    assert resolve_agent_prompt(explicit_profile) == "CUSTOM PROMPT"

    builtin_profile = _build_profile(
        name="world_spirit_agent",
        label="世界观主持",
        kind="owner",
    )
    builtin_prompt = resolve_agent_prompt(builtin_profile)
    assert "publish_canon" in builtin_prompt
    assert "approve_canon" in builtin_prompt
    assert "{owner_coordination_guide}" not in builtin_prompt
    assert "{owner_staffing_guide}" not in builtin_prompt

    fallback_owner = _build_profile(
        name="research_owner",
        label="资料频道主持",
        kind="owner",
    )
    owner_prompt = resolve_agent_prompt(fallback_owner)
    assert "资料频道主持" in owner_prompt
    assert "create_project_agent" in owner_prompt
    assert "{profile_label}" not in owner_prompt

    fallback_specialist = _build_profile(
        name="history_specialist",
        label="历史顾问",
        kind="specialist",
    )
    specialist_prompt = resolve_agent_prompt(fallback_specialist)
    assert "历史顾问" in specialist_prompt
    assert "canon" in specialist_prompt
    assert "artifact" in specialist_prompt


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
        "Owner fallback :: {profile_label} :: {owner_coordination_guide}",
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
            label="自定义房间主持",
            kind="owner",
        )
    )
    specialist_prompt = resolve_agent_prompt(
        _build_profile(
            name="custom_specialist",
            label="自定义专家",
            kind="specialist",
        )
    )
    assert owner_prompt == "Owner fallback :: 自定义房间主持 :: COORDINATION"
    assert specialist_prompt == "Specialist fallback :: 自定义专家"
