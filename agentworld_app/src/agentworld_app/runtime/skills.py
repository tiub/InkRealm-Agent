from __future__ import annotations

from pathlib import Path

from agentflow import load_skills_from_roots

from .prompt_loader import DEFAULT_PROMPT_DIR, resolve_prompt_dir

RUNTIME_SKILLS_DIR = "skills"


def runtime_skill_roots(prompt_dir: str | Path | None = None) -> list[str]:
    resolved_dir = resolve_prompt_dir(prompt_dir)
    roots: list[str] = []
    seen: set[str] = set()
    for base_dir in [resolved_dir, DEFAULT_PROMPT_DIR]:
        candidate = (base_dir / RUNTIME_SKILLS_DIR).resolve()
        key = str(candidate)
        if key in seen or not candidate.exists():
            continue
        roots.append(key)
        seen.add(key)
    return roots


def list_available_runtime_skills(prompt_dir: str | Path | None = None) -> list[dict[str, object]]:
    items = []
    for skill in load_skills_from_roots(runtime_skill_roots(prompt_dir)):
        payload = skill.to_summary_dict()
        payload["source"] = "override" if prompt_dir and str(resolve_prompt_dir(prompt_dir)) in str(skill.path) else "builtin"
        items.append(payload)
    return items


__all__ = [
    "RUNTIME_SKILLS_DIR",
    "list_available_runtime_skills",
    "runtime_skill_roots",
]
