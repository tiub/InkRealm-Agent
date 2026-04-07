from __future__ import annotations

import hashlib
from typing import Any


CONTENT_DOCUMENT_FAMILIES = {
    "entity_doc",
    "state_doc",
    "production_doc",
    "consensus_doc",
}

CONTENT_DOCUMENT_TYPES = {
    "character_profile",
    "faction_profile",
    "culture_profile",
    "history_profile",
    "geography_profile",
    "location_profile",
    "rule_profile",
    "organization_profile",
    "item_profile",
    "state_sheet",
    "character_state",
    "relationship_state",
    "faction_state",
    "location_state",
    "plot_thread_state",
    "chapter_open_state",
    "chapter_close_state",
    "continuity_state",
    "outline",
    "chapter_plan",
    "director_notes",
    "chapter_brief",
    "chapter_script",
    "chapter_draft",
    "shared_decision",
    "shared_constraint",
    "shared_reference",
}

CONTENT_BLOCK_TYPES = {
    "fact",
    "state",
    "relation",
    "event",
    "constraint",
    "summary",
    "expectation",
}

CONTENT_BLOCK_SUBTYPES = {
    "character_state_block",
    "relationship_state_block",
    "location_state_block",
    "faction_state_block",
    "plot_thread_state_block",
    "event_block",
    "constraint_block",
    "expectation_block",
}

CONTENT_RELATION_TYPES = {
    "references",
    "derives_from",
    "implements",
    "updates",
    "constrains",
    "supersedes",
    "affects",
}

CONTENT_SCOPE_DIMENSIONS = {
    "hierarchy_scope",
    "workflow_scope",
    "chapter_scope",
    "story_time_scope",
    "geo_scope",
    "entity_scope",
}

STATE_SHEET_CHECKPOINTS = {
    "chapter_open",
    "chapter_close",
    "time_slice",
    "geo_slice",
}

WORKFLOW_SCOPE_BY_DOC_TYPE = {
    "outline": "outline",
    "chapter_plan": "detail_outline",
    "director_notes": "director",
    "chapter_brief": "director",
    "chapter_script": "prose",
    "chapter_draft": "prose",
}

DOC_TYPE_FROM_CANON_CATEGORY = {
    "world": "geography_profile",
    "rule": "rule_profile",
    "faction": "faction_profile",
    "character": "character_profile",
    "location": "location_profile",
    "history": "history_profile",
    "artifact": "item_profile",
    "theme": "culture_profile",
    "other": "organization_profile",
}

DOC_TYPE_FROM_PUBLIC_DOMAIN = {
    "world_rule": "shared_reference",
    "character": "shared_reference",
    "main_plot": "shared_decision",
    "chapter": "shared_decision",
    "foreshadow": "shared_reference",
    "constraint_message": "shared_constraint",
}

ENTITY_DOC_TYPES = {
    "character_profile",
    "faction_profile",
    "culture_profile",
    "history_profile",
    "geography_profile",
    "location_profile",
    "rule_profile",
    "organization_profile",
    "item_profile",
}

PRODUCTION_DOC_TYPES = {
    "outline",
    "chapter_plan",
    "director_notes",
    "chapter_brief",
    "chapter_script",
    "chapter_draft",
}

CONSENSUS_DOC_TYPES = {
    "shared_decision",
    "shared_constraint",
    "shared_reference",
}

STATE_DOC_TYPES = {
    "state_sheet",
    "character_state",
    "relationship_state",
    "faction_state",
    "location_state",
    "plot_thread_state",
    "chapter_open_state",
    "chapter_close_state",
    "continuity_state",
}


def family_for_doc_type(doc_type: str) -> str:
    if doc_type in ENTITY_DOC_TYPES:
        return "entity_doc"
    if doc_type in STATE_DOC_TYPES:
        return "state_doc"
    if doc_type in PRODUCTION_DOC_TYPES:
        return "production_doc"
    if doc_type in CONSENSUS_DOC_TYPES:
        return "consensus_doc"
    raise ValueError(f"Unsupported content document type: {doc_type}")


def stable_content_id(prefix: str, *parts: Any) -> str:
    joined = "|".join(str(part or "").strip() for part in parts)
    digest = hashlib.sha1(joined.encode("utf-8")).hexdigest()[:20]
    return f"{prefix}-{digest}"


def ensure_supported_doc_type(doc_type: str) -> str:
    normalized = str(doc_type or "").strip()
    if normalized not in CONTENT_DOCUMENT_TYPES:
        raise ValueError(f"Unsupported content document type: {doc_type}")
    return normalized


def ensure_supported_scope_dimension(dimension: str) -> str:
    normalized = str(dimension or "").strip()
    if normalized not in CONTENT_SCOPE_DIMENSIONS:
        raise ValueError(f"Unsupported content scope dimension: {dimension}")
    return normalized


def ensure_supported_relation_type(relation_type: str) -> str:
    normalized = str(relation_type or "").strip()
    if normalized not in CONTENT_RELATION_TYPES:
        raise ValueError(f"Unsupported content relation type: {relation_type}")
    return normalized


def ensure_supported_block_type(block_type: str) -> str:
    normalized = str(block_type or "").strip()
    if normalized not in CONTENT_BLOCK_TYPES:
        raise ValueError(f"Unsupported content block type: {block_type}")
    return normalized
