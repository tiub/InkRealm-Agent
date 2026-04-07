from __future__ import annotations

from pathlib import Path
import re
from typing import Any, Mapping

from .prompt_loader import DEFAULT_PROMPT_DIR, load_prompt_text, render_prompt_template, resolve_prompt_dir

PROMPT_PACK_REFS_METADATA_KEY = "prompt_pack_refs"
PROMPT_PACK_SOURCE_METADATA_KEY = "prompt_pack_source"
PROMPT_PACK_UPDATED_AT_METADATA_KEY = "prompt_pack_updated_at"

PROMPT_PACKS_DIR = "prompt_packs"
PROMPT_PACK_LAYER_TEMPLATE_FILE = "prompt_pack_layer.md"

_NON_WORD_RE = re.compile(r"[^a-z0-9_/.-]+")


def normalize_prompt_pack_name(name: str) -> str:
    normalized = _NON_WORD_RE.sub("_", str(name or "").strip().lower().replace("\\", "/")).strip("._/")
    if normalized.endswith(".md"):
        normalized = normalized[: -len(".md")]
    if normalized.startswith(f"{PROMPT_PACKS_DIR}/"):
        normalized = normalized[len(PROMPT_PACKS_DIR) + 1 :]
    return normalized.strip("._/")


def prompt_pack_file_name(name: str) -> str:
    normalized = normalize_prompt_pack_name(name)
    if not normalized:
        raise ValueError("Prompt pack name cannot be empty.")
    return f"{PROMPT_PACKS_DIR}/{normalized}.md"


def extract_prompt_pack_refs(metadata: Mapping[str, Any] | None) -> list[str]:
    if metadata is None:
        return []
    value = metadata.get(PROMPT_PACK_REFS_METADATA_KEY)
    if not isinstance(value, list):
        return []

    refs: list[str] = []
    seen: set[str] = set()
    for item in value:
        normalized = normalize_prompt_pack_name(str(item))
        if not normalized or normalized in seen:
            continue
        refs.append(normalized)
        seen.add(normalized)
    return refs


def load_prompt_pack_text(name: str, prompt_dir: str | Path | None = None) -> str:
    return load_prompt_text(prompt_pack_file_name(name), prompt_dir)


def _candidate_prompt_pack_paths(prompt_dir: str | Path | None = None) -> list[Path]:
    resolved_dir = resolve_prompt_dir(prompt_dir)
    candidates: list[Path] = []
    search_dirs = [resolved_dir]
    if resolved_dir != DEFAULT_PROMPT_DIR:
        search_dirs.append(DEFAULT_PROMPT_DIR)

    seen: set[str] = set()
    for root in search_dirs:
        pack_dir = root / PROMPT_PACKS_DIR
        if not pack_dir.exists():
            continue
        for path in sorted(pack_dir.rglob("*.md")):
            relative = path.relative_to(pack_dir).with_suffix("").as_posix()
            normalized = normalize_prompt_pack_name(relative)
            if not normalized or normalized in seen:
                continue
            candidates.append(path)
            seen.add(normalized)
    return candidates


def _prompt_pack_descriptor(name: str, text: str, *, source: str) -> dict[str, str]:
    normalized = normalize_prompt_pack_name(name)
    title = normalized.replace("_", " ").replace("/", " / ").strip().title() or normalized
    description = ""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            title = stripped.lstrip("#").strip() or title
            continue
        if stripped:
            description = stripped
            break
    return {
        "name": normalized,
        "title": title,
        "description": description,
        "content": text.strip(),
        "source": source,
    }


def list_available_prompt_packs(prompt_dir: str | Path | None = None) -> list[dict[str, str]]:
    resolved_dir = resolve_prompt_dir(prompt_dir)
    items: list[dict[str, str]] = []
    for path in _candidate_prompt_pack_paths(prompt_dir):
        pack_root = next(parent for parent in path.parents if parent.name == PROMPT_PACKS_DIR)
        if resolved_dir != DEFAULT_PROMPT_DIR and resolved_dir in path.parents:
            source = "override"
        else:
            source = "builtin"
        name = path.relative_to(pack_root).with_suffix("").as_posix()
        items.append(_prompt_pack_descriptor(name, path.read_text(encoding="utf-8").strip(), source=source))
    items.sort(key=lambda item: item["name"])
    return items


def resolve_prompt_pack_descriptors(
    pack_names: list[str] | tuple[str, ...],
    prompt_dir: str | Path | None = None,
) -> list[dict[str, str]]:
    descriptors: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in pack_names:
        normalized = normalize_prompt_pack_name(str(item))
        if not normalized or normalized in seen:
            continue
        text = load_prompt_pack_text(normalized, prompt_dir)
        descriptors.append(_prompt_pack_descriptor(normalized, text, source="active"))
        seen.add(normalized)
    return descriptors


def render_prompt_pack_layer(
    pack_names: list[str] | tuple[str, ...],
    prompt_dir: str | Path | None = None,
) -> str:
    descriptors = resolve_prompt_pack_descriptors(pack_names, prompt_dir)
    if not descriptors:
        return ""
    sections = "\n\n".join(item["content"] for item in descriptors if item["content"].strip())
    if not sections.strip():
        return ""
    return render_prompt_template(
        PROMPT_PACK_LAYER_TEMPLATE_FILE,
        prompt_dir=prompt_dir,
        prompt_pack_sections=sections,
    )


__all__ = [
    "PROMPT_PACK_REFS_METADATA_KEY",
    "PROMPT_PACK_SOURCE_METADATA_KEY",
    "PROMPT_PACK_UPDATED_AT_METADATA_KEY",
    "extract_prompt_pack_refs",
    "list_available_prompt_packs",
    "load_prompt_pack_text",
    "normalize_prompt_pack_name",
    "render_prompt_pack_layer",
    "resolve_prompt_pack_descriptors",
]
