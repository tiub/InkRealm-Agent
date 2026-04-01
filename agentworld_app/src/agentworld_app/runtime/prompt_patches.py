from __future__ import annotations

from typing import Any, Mapping

PROMPT_PATCH_METADATA_KEY = "prompt_patch"
PROMPT_PATCH_UPDATED_AT_METADATA_KEY = "prompt_patch_updated_at"
PROMPT_PATCH_SOURCE_METADATA_KEY = "prompt_patch_source"


def extract_prompt_patch(metadata: Mapping[str, Any] | None) -> str:
    if metadata is None:
        return ""
    patch = metadata.get(PROMPT_PATCH_METADATA_KEY)
    if not isinstance(patch, str):
        return ""
    return patch.strip()


def compose_prompt(base_prompt: str, prompt_patch: str) -> str:
    normalized_base = str(base_prompt or "").strip()
    normalized_patch = str(prompt_patch or "").strip()
    if normalized_base and normalized_patch:
        return f"{normalized_base}\n\n{normalized_patch}".strip()
    return normalized_base or normalized_patch


__all__ = [
    "PROMPT_PATCH_METADATA_KEY",
    "PROMPT_PATCH_SOURCE_METADATA_KEY",
    "PROMPT_PATCH_UPDATED_AT_METADATA_KEY",
    "compose_prompt",
    "extract_prompt_patch",
]
