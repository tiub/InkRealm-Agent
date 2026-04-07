from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional


@dataclass
class ContentDocument:
    document_id: str
    project_id: str
    family: str
    doc_type: str
    title: str
    status: str
    current_revision_id: Optional[str]
    source_mode: str
    created_by: str
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "document_id": self.document_id,
            "project_id": self.project_id,
            "family": self.family,
            "doc_type": self.doc_type,
            "title": self.title,
            "status": self.status,
            "current_revision_id": self.current_revision_id,
            "source_mode": self.source_mode,
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


@dataclass
class ContentRevision:
    revision_id: str
    document_id: str
    version: int
    raw_content: str
    summary: str
    created_by: str
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "revision_id": self.revision_id,
            "document_id": self.document_id,
            "version": self.version,
            "raw_content": self.raw_content,
            "summary": self.summary,
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class ContentBlock:
    block_id: str
    document_id: str
    revision_id: str
    block_type: str
    block_subtype: str
    title: str
    order_index: int
    raw_content: str
    structured_payload: Dict[str, Any] = field(default_factory=dict)
    parent_block_id: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "block_id": self.block_id,
            "document_id": self.document_id,
            "revision_id": self.revision_id,
            "block_type": self.block_type,
            "block_subtype": self.block_subtype,
            "title": self.title,
            "order_index": self.order_index,
            "raw_content": self.raw_content,
            "structured_payload": dict(self.structured_payload),
            "parent_block_id": self.parent_block_id,
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class ContentRelation:
    relation_id: str
    project_id: str
    source_target_type: str
    source_id: str
    relation_type: str
    target_target_type: str
    target_id: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "relation_id": self.relation_id,
            "project_id": self.project_id,
            "source_target_type": self.source_target_type,
            "source_id": self.source_id,
            "relation_type": self.relation_type,
            "target_target_type": self.target_target_type,
            "target_id": self.target_id,
            "metadata": dict(self.metadata),
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class ContentScope:
    scope_id: str
    project_id: str
    target_type: str
    target_id: str
    dimension: str
    scope_key: str
    scope_value: str
    sort_order: int = 0
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scope_id": self.scope_id,
            "project_id": self.project_id,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "dimension": self.dimension,
            "scope_key": self.scope_key,
            "scope_value": self.scope_value,
            "sort_order": self.sort_order,
            "created_at": self.created_at.isoformat(),
        }
