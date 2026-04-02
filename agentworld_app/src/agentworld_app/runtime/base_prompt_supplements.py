from __future__ import annotations

from typing import Any, Mapping, Sequence

from .prompt_loader import render_prompt_template

BASE_PROMPT_SUPPLEMENT_METADATA_KEY = "base_prompt_supplement"
BASE_PROMPT_SUPPLEMENT_UPDATED_AT_METADATA_KEY = "base_prompt_supplement_updated_at"
BASE_PROMPT_SUPPLEMENT_SOURCE_METADATA_KEY = "base_prompt_supplement_source"


def _non_empty_strings(values: Sequence[Any]) -> list[str]:
    items: list[str] = []
    seen: set[str] = set()
    for value in values:
        text = str(value or "").strip()
        if not text or text in seen:
            continue
        items.append(text)
        seen.add(text)
    return items


def extract_base_prompt_supplement(metadata: Mapping[str, Any] | None) -> str:
    if metadata is None:
        return ""
    patch = metadata.get(BASE_PROMPT_SUPPLEMENT_METADATA_KEY)
    if not isinstance(patch, str):
        return ""
    return patch.strip()


def build_base_prompt_supplement(
    *,
    prompt_lines: Sequence[str],
    curator_note: str = "",
) -> str:
    normalized_lines = _non_empty_strings(prompt_lines)
    normalized_note = str(curator_note or "").strip()
    if not normalized_lines and not normalized_note:
        return ""

    prompt_rule_section = ""
    if normalized_lines:
        prompt_rule_section = "Curated role-wide adjustments:\n"
        prompt_rule_section += "\n".join(f"- {line}" for line in normalized_lines)
        prompt_rule_section += "\n"

    curator_note_section = ""
    if normalized_note:
        curator_note_section = f"Curator note: {normalized_note}\n"

    return render_prompt_template(
        "base_prompt_review_patch.md",
        prompt_rule_section=prompt_rule_section,
        curator_note_section=curator_note_section,
    )


__all__ = [
    "BASE_PROMPT_SUPPLEMENT_METADATA_KEY",
    "BASE_PROMPT_SUPPLEMENT_SOURCE_METADATA_KEY",
    "BASE_PROMPT_SUPPLEMENT_UPDATED_AT_METADATA_KEY",
    "build_base_prompt_supplement",
    "extract_base_prompt_supplement",
]
