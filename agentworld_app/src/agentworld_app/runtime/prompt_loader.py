from __future__ import annotations

import os
from pathlib import Path

DEFAULT_PROMPT_DIR = Path(__file__).with_name("prompts")
_PROMPT_DIR_OVERRIDE: Path | None = None

OWNER_BUILTIN_AGENT_NAMES = {
    "world_spirit_agent",
    "outline_agent",
    "director_agent",
}

BUILTIN_PROMPT_FILES = {
    "world_spirit_agent": "world_spirit_agent.md",
    "outline_agent": "outline_agent.md",
    "director_agent": "director_agent.md",
    "chapter_writer_agent": "chapter_writer_agent.md",
    "user_proxy_agent": "user_proxy_agent.md",
    "acceptance_reviewer_agent": "acceptance_reviewer_agent.md",
}

OWNER_COORDINATION_GUIDE_FILE = "owner_coordination_guide.md"
OWNER_STAFFING_GUIDE_FILE = "owner_staffing_guide.md"
REGISTERED_OWNER_FALLBACK_FILE = "registered_owner_fallback.md"
REGISTERED_SPECIALIST_FALLBACK_FILE = "registered_specialist_fallback.md"


def configure_prompt_dir_override(prompt_dir: str | Path | None) -> Path | None:
    global _PROMPT_DIR_OVERRIDE

    if prompt_dir is None or not str(prompt_dir).strip():
        _PROMPT_DIR_OVERRIDE = None
        return None

    _PROMPT_DIR_OVERRIDE = Path(prompt_dir).expanduser().resolve()
    return _PROMPT_DIR_OVERRIDE


def resolve_prompt_dir(prompt_dir: str | Path | None = None) -> Path:
    if prompt_dir is not None and str(prompt_dir).strip():
        return Path(prompt_dir).expanduser().resolve()
    if _PROMPT_DIR_OVERRIDE is not None:
        return _PROMPT_DIR_OVERRIDE
    env_prompt_dir = os.environ.get("AGENTWORLD_PROMPT_DIR")
    if env_prompt_dir and env_prompt_dir.strip():
        return Path(env_prompt_dir).expanduser().resolve()
    return DEFAULT_PROMPT_DIR


def load_prompt_text(name: str, prompt_dir: str | Path | None = None) -> str:
    resolved_dir = resolve_prompt_dir(prompt_dir)
    prompt_path = resolved_dir / name
    if prompt_path.exists():
        return prompt_path.read_text(encoding="utf-8").strip()

    if resolved_dir != DEFAULT_PROMPT_DIR:
        builtin_prompt_path = DEFAULT_PROMPT_DIR / name
        if builtin_prompt_path.exists():
            return builtin_prompt_path.read_text(encoding="utf-8").strip()
        raise FileNotFoundError(
            f"Prompt file not found in override or builtin directories: {prompt_path} | {builtin_prompt_path}"
        )

    raise FileNotFoundError(f"Prompt file not found: {prompt_path}")


def _prompt_context(prompt_dir: str | Path | None = None) -> dict[str, str]:
    return {
        "owner_coordination_guide": load_prompt_text(OWNER_COORDINATION_GUIDE_FILE, prompt_dir),
        "owner_staffing_guide": load_prompt_text(OWNER_STAFFING_GUIDE_FILE, prompt_dir),
    }


def render_prompt_template(
    name: str,
    *,
    prompt_dir: str | Path | None = None,
    **variables: str,
) -> str:
    template = load_prompt_text(name, prompt_dir)
    return template.format(**variables).strip()


def resolve_builtin_prompt(agent_name: str, prompt_dir: str | Path | None = None) -> str | None:
    file_name = BUILTIN_PROMPT_FILES.get(agent_name)
    if file_name is None:
        return None
    context = _prompt_context(prompt_dir) if agent_name in OWNER_BUILTIN_AGENT_NAMES else {}
    return render_prompt_template(file_name, prompt_dir=prompt_dir, **context)


def resolve_registered_owner_prompt(profile_label: str, prompt_dir: str | Path | None = None) -> str:
    return render_prompt_template(
        REGISTERED_OWNER_FALLBACK_FILE,
        prompt_dir=prompt_dir,
        profile_label=profile_label,
        owner_coordination_guide=load_prompt_text(OWNER_COORDINATION_GUIDE_FILE, prompt_dir),
        owner_staffing_guide=load_prompt_text(OWNER_STAFFING_GUIDE_FILE, prompt_dir),
    )


def resolve_registered_specialist_prompt(profile_label: str, prompt_dir: str | Path | None = None) -> str:
    return render_prompt_template(
        REGISTERED_SPECIALIST_FALLBACK_FILE,
        prompt_dir=prompt_dir,
        profile_label=profile_label,
    )


__all__ = [
    "configure_prompt_dir_override",
    "load_prompt_text",
    "render_prompt_template",
    "resolve_builtin_prompt",
    "resolve_prompt_dir",
    "resolve_registered_owner_prompt",
    "resolve_registered_specialist_prompt",
]
