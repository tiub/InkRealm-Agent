from __future__ import annotations

from datetime import datetime
import uuid
from typing import Any, Optional

from .channel_post_services import ChannelPostService
from .content_network import (
    CONTENT_BLOCK_SUBTYPES,
    DOC_TYPE_FROM_CANON_CATEGORY,
    DOC_TYPE_FROM_PUBLIC_DOMAIN,
    STATE_SHEET_CHECKPOINTS,
    WORKFLOW_SCOPE_BY_DOC_TYPE,
    ensure_supported_block_type,
    ensure_supported_doc_type,
    ensure_supported_relation_type,
    ensure_supported_scope_dimension,
    family_for_doc_type,
    stable_content_id,
)
from .content_services import (
    ArtifactService,
    CanonService,
    ChapterSequenceService,
    CharacterRegistryService,
    ForeshadowService,
)
from ..storage.content_network_repositories import (
    ContentBlockRepository,
    ContentDocumentRepository,
    ContentRelationRepository,
    ContentRevisionRepository,
    ContentScopeRepository,
)


def _now_iso() -> str:
    return datetime.now().isoformat()


def _normalize_text(value: Any) -> str:
    return str(value or "").strip()


def _summary_for_text(title: str, raw_content: str) -> str:
    if title.strip():
        return title.strip()
    lines = [line.strip() for line in str(raw_content or "").splitlines() if line.strip()]
    return (lines[0] if lines else "")[:160]


class ContentNetworkService:
    def __init__(
        self,
        *,
        documents: ContentDocumentRepository,
        revisions: ContentRevisionRepository,
        blocks: ContentBlockRepository,
        relations: ContentRelationRepository,
        scopes: ContentScopeRepository,
        canon_service: CanonService,
        artifact_service: ArtifactService,
        chapter_sequence_service: ChapterSequenceService,
        character_registry_service: CharacterRegistryService,
        foreshadow_service: ForeshadowService,
        channel_post_service: ChannelPostService,
    ):
        self.documents = documents
        self.revisions = revisions
        self.blocks = blocks
        self.relations = relations
        self.scopes = scopes
        self.canon_service = canon_service
        self.artifact_service = artifact_service
        self.chapter_sequence_service = chapter_sequence_service
        self.character_registry_service = character_registry_service
        self.foreshadow_service = foreshadow_service
        self.channel_post_service = channel_post_service
        self._synced_projects: set[str] = set()
        self._dirty_projects: set[str] = set()
        self._project_signatures: dict[str, tuple[Any, ...]] = {}

    def mark_project_dirty(self, project_id: str) -> None:
        normalized = _normalize_text(project_id)
        if normalized:
            self._dirty_projects.add(normalized)

    def ensure_project_synced(self, project_id: str, *, force: bool = False) -> None:
        normalized = _normalize_text(project_id)
        if not normalized:
            raise ValueError("project_id is required.")
        signature = self._legacy_signature(normalized)
        if (
            not force
            and normalized in self._synced_projects
            and normalized not in self._dirty_projects
            and self._project_signatures.get(normalized) == signature
        ):
            return
        self._backfill_project(normalized)
        self._dirty_projects.discard(normalized)
        self._synced_projects.add(normalized)
        self._project_signatures[normalized] = signature

    def _base_document_scopes(self, project_id: str) -> list[dict[str, Any]]:
        return [
            {
                "target_type": "document",
                "target_id": "",
                "dimension": "hierarchy_scope",
                "scope_key": "level",
                "scope_value": "project",
                "sort_order": 0,
                "project_id": project_id,
            }
        ]

    def _normalize_scope_inputs(
        self,
        *,
        project_id: str,
        document_id: str,
        revision_block_map: dict[str, Any],
        scopes: list[dict[str, Any]] | None,
    ) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        for index, scope in enumerate(scopes or []):
            dimension = ensure_supported_scope_dimension(str(scope.get("dimension") or ""))
            target_type = str(scope.get("target_type") or "document").strip() or "document"
            target_id = str(scope.get("target_id") or document_id).strip()
            if target_type == "block" and target_id in revision_block_map:
                target_id = str(revision_block_map[target_id].block_id)
            normalized.append(
                {
                    "project_id": project_id,
                    "target_type": target_type,
                    "target_id": target_id,
                    "dimension": dimension,
                    "scope_key": str(scope.get("scope_key") or ""),
                    "scope_value": str(scope.get("scope_value") or "").strip(),
                    "sort_order": int(scope.get("sort_order", index)),
                }
            )
        return [scope for scope in normalized if scope["scope_value"]]

    def _normalize_relation_inputs(
        self,
        *,
        project_id: str,
        document_id: str,
        revision_block_map: dict[str, Any],
        relations: list[dict[str, Any]] | None,
    ) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        for relation in relations or []:
            relation_type = ensure_supported_relation_type(str(relation.get("relation_type") or ""))
            source_target_type = str(relation.get("source_target_type") or "document").strip() or "document"
            target_target_type = str(relation.get("target_target_type") or "document").strip() or "document"
            source_id = str(relation.get("source_id") or document_id).strip()
            target_id = str(relation.get("target_id") or "").strip()
            if source_target_type == "block" and source_id in revision_block_map:
                source_id = str(revision_block_map[source_id].block_id)
            if target_target_type == "block" and target_id in revision_block_map:
                target_id = str(revision_block_map[target_id].block_id)
            if not target_id:
                continue
            normalized.append(
                {
                    "project_id": project_id,
                    "source_target_type": source_target_type,
                    "source_id": source_id,
                    "relation_type": relation_type,
                    "target_target_type": target_target_type,
                    "target_id": target_id,
                    "metadata": dict(relation.get("metadata") or {}),
                }
            )
        return normalized

    def _normalize_block_inputs(
        self,
        *,
        doc_type: str,
        title: str,
        raw_content: str,
        blocks: list[dict[str, Any]] | None,
    ) -> list[dict[str, Any]]:
        if not blocks:
            default_block_type = "summary"
            default_block_subtype = ""
            if doc_type.endswith("_profile"):
                default_block_type = "fact"
            elif doc_type in {"state_sheet", "chapter_open_state", "chapter_close_state", "continuity_state", "plot_thread_state"}:
                default_block_type = "state"
                default_block_subtype = "plot_thread_state_block" if doc_type == "plot_thread_state" else ""
            return [
                {
                    "block_key": "default",
                    "block_type": default_block_type,
                    "block_subtype": default_block_subtype,
                    "title": title,
                    "order_index": 0,
                    "raw_content": raw_content,
                    "structured_payload": {},
                    "scopes": [],
                }
            ]

        normalized: list[dict[str, Any]] = []
        for index, block in enumerate(blocks):
            block_type = ensure_supported_block_type(str(block.get("block_type") or "summary"))
            block_subtype = str(block.get("block_subtype") or "").strip()
            if block_subtype and block_type == "state" and block_subtype not in CONTENT_BLOCK_SUBTYPES:
                raise ValueError(f"Unsupported content block subtype: {block_subtype}")
            normalized.append(
                {
                    "block_key": str(block.get("block_key") or f"block-{index}"),
                    "block_type": block_type,
                    "block_subtype": block_subtype,
                    "title": str(block.get("title") or ""),
                    "order_index": int(block.get("order_index", index)),
                    "raw_content": str(block.get("raw_content") or ""),
                    "structured_payload": dict(block.get("structured_payload") or {}),
                    "parent_block_id": block.get("parent_block_id"),
                    "scopes": list(block.get("scopes") or []),
                }
            )
        return normalized

    def _write_bundle(
        self,
        *,
        project_id: str,
        document_id: str,
        doc_type: str,
        title: str,
        raw_content: str,
        created_by: str,
        source_mode: str,
        status: str,
        scopes: list[dict[str, Any]] | None = None,
        relations: list[dict[str, Any]] | None = None,
        blocks: list[dict[str, Any]] | None = None,
        revision_id: str | None = None,
        version: int | None = None,
        created_at: str | None = None,
        updated_at: str | None = None,
    ) -> dict[str, Any]:
        resolved_doc_type = ensure_supported_doc_type(doc_type)
        family = family_for_doc_type(resolved_doc_type)
        existing_document = self.documents.get(document_id)
        document_created_at = created_at
        if existing_document is not None:
            document_created_at = existing_document.created_at.isoformat()
        document = self.documents.upsert(
            document_id=document_id,
            project_id=project_id,
            family=family,
            doc_type=resolved_doc_type,
            title=title.strip() or resolved_doc_type,
            status=str(status or "active").strip() or "active",
            current_revision_id=revision_id,
            source_mode=source_mode,
            created_by=created_by or "system",
            created_at=document_created_at,
            updated_at=updated_at,
        )
        revision = self.revisions.create(
            revision_id=revision_id,
            document_id=document.document_id,
            version=version,
            raw_content=raw_content,
            summary=_summary_for_text(document.title, raw_content),
            created_by=created_by or "system",
            created_at=created_at,
        )
        if document.current_revision_id != revision.revision_id:
            document = self.documents.upsert(
                document_id=document.document_id,
                project_id=document.project_id,
                family=document.family,
                doc_type=document.doc_type,
                title=document.title,
                status=document.status,
                current_revision_id=revision.revision_id,
                source_mode=document.source_mode,
                created_by=document.created_by,
                created_at=document.created_at.isoformat(),
                updated_at=updated_at or _now_iso(),
            )

        normalized_blocks = self._normalize_block_inputs(
            doc_type=document.doc_type,
            title=document.title,
            raw_content=raw_content,
            blocks=blocks,
        )
        block_id_by_key = {
            str(block["block_key"]): stable_content_id(
                "content-block",
                document.document_id,
                revision.revision_id,
                block["block_key"],
            )
            for block in normalized_blocks
        }
        for block in normalized_blocks:
            block["block_id"] = block_id_by_key[str(block["block_key"])]
        for block in normalized_blocks:
            parent_block_id = _normalize_text(block.get("parent_block_id"))
            if parent_block_id and parent_block_id in block_id_by_key:
                block["parent_block_id"] = block_id_by_key[parent_block_id]
        persisted_blocks = self.blocks.replace_for_revision(
            document_id=document.document_id,
            revision_id=revision.revision_id,
            blocks=normalized_blocks,
        )
        block_by_key = {
            normalized_blocks[index]["block_key"]: persisted_blocks[index]
            for index in range(min(len(normalized_blocks), len(persisted_blocks)))
        }

        normalized_scopes = list(self._base_document_scopes(project_id))
        normalized_scopes[0]["target_id"] = document.document_id
        normalized_scopes.extend(
            self._normalize_scope_inputs(
                project_id=project_id,
                document_id=document.document_id,
                revision_block_map=block_by_key,
                scopes=scopes,
            )
        )
        target_refs: list[tuple[str, str]] = [("document", document.document_id)]
        for block_input, block in zip(normalized_blocks, persisted_blocks):
            block_scopes = self._normalize_scope_inputs(
                project_id=project_id,
                document_id=document.document_id,
                revision_block_map=block_by_key,
                scopes=[
                    {**scope, "target_type": "block", "target_id": block_input["block_key"]}
                    for scope in block_input.get("scopes") or []
                ],
            )
            normalized_scopes.extend(block_scopes)
            target_refs.append(("block", block.block_id))
        self.scopes.replace_for_targets(
            project_id=project_id,
            target_refs=target_refs,
            scopes=normalized_scopes,
        )
        normalized_relations = self._normalize_relation_inputs(
            project_id=project_id,
            document_id=document.document_id,
            revision_block_map=block_by_key,
            relations=relations,
        )
        self.relations.replace_for_sources(
            project_id=project_id,
            source_refs=target_refs,
            relations=normalized_relations,
        )
        refreshed_document = self.documents.get(document.document_id) or document
        return self._document_payload(project_id, refreshed_document)

    def _legacy_artifact_is_projection(self, artifact: Any) -> bool:
        metadata = dict(getattr(artifact, "metadata", {}) or {})
        return bool(metadata.get("content_document_id")) and metadata.get("content_document_source") == "native_projection"

    def _legacy_character_is_projection(self, character: Any) -> bool:
        metadata = dict(getattr(character, "metadata", {}) or {})
        return bool(metadata.get("content_document_id")) and metadata.get("content_document_source") == "native_projection"

    def _legacy_foreshadow_is_projection(self, entry: Any) -> bool:
        metadata = dict(getattr(entry, "metadata", {}) or {})
        return bool(metadata.get("content_document_id")) and metadata.get("content_document_source") == "native_projection"

    def _legacy_material_is_projection(self, material: Any) -> bool:
        metadata = dict(getattr(material, "metadata", {}) or {})
        return bool(metadata.get("content_document_id")) and metadata.get("content_document_source") == "native_projection"

    def _legacy_canon_to_document(self, project_id: str, entry: Any) -> None:
        doc_type = DOC_TYPE_FROM_CANON_CATEGORY.get(str(entry.category), "organization_profile")
        self._write_bundle(
            project_id=project_id,
            document_id=stable_content_id("content-canon", project_id, entry.canon_id),
            doc_type=doc_type,
            title=str(entry.title),
            raw_content=str(entry.content),
            created_by="legacy_migration",
            source_mode="legacy_canon",
            status=str(entry.status),
            scopes=[
                {
                    "dimension": "entity_scope",
                    "scope_key": "canon_id",
                    "scope_value": entry.canon_id,
                    "sort_order": 10,
                }
            ],
            relations=[],
            blocks=[
                {
                    "block_key": "overview",
                    "block_type": "fact",
                    "block_subtype": doc_type,
                    "title": str(entry.title),
                    "order_index": 0,
                    "raw_content": str(entry.content),
                    "structured_payload": {
                        "legacy_source": "canon_entry",
                        "canon_id": entry.canon_id,
                        "category": entry.category,
                        "version": entry.version,
                    },
                }
            ],
            revision_id=stable_content_id("content-revision-canon", entry.canon_id, entry.version),
            version=int(entry.version),
            created_at=entry.created_at.isoformat(),
            updated_at=entry.updated_at.isoformat(),
        )

    def _legacy_character_to_document(self, project_id: str, character: Any) -> None:
        if self._legacy_character_is_projection(character):
            return
        self._write_bundle(
            project_id=project_id,
            document_id=stable_content_id("content-character", project_id, character.character_id),
            doc_type="character_profile",
            title=str(character.name),
            raw_content=str(character.summary),
            created_by="legacy_migration",
            source_mode="legacy_character",
            status=str(character.status),
            scopes=[
                {
                    "dimension": "entity_scope",
                    "scope_key": "character_id",
                    "scope_value": character.character_id,
                    "sort_order": 10,
                },
                {
                    "dimension": "entity_scope",
                    "scope_key": "character_name",
                    "scope_value": character.name,
                    "sort_order": 11,
                },
            ],
            relations=[],
            blocks=[
                {
                    "block_key": "profile",
                    "block_type": "fact",
                    "block_subtype": "character_profile",
                    "title": str(character.name),
                    "order_index": 0,
                    "raw_content": str(character.summary),
                    "structured_payload": {
                        "legacy_source": "character_profile",
                        "character_id": character.character_id,
                        "name": character.name,
                        "role": character.role,
                        "status": character.status,
                    },
                }
            ],
            revision_id=stable_content_id("content-revision-character", character.character_id, character.updated_at.isoformat()),
            version=1,
            created_at=character.created_at.isoformat(),
            updated_at=character.updated_at.isoformat(),
        )

    def _legacy_artifact_to_document(self, project_id: str, artifact: Any) -> None:
        if self._legacy_artifact_is_projection(artifact):
            return
        scopes: list[dict[str, Any]] = []
        workflow_scope = WORKFLOW_SCOPE_BY_DOC_TYPE.get(str(artifact.kind))
        if workflow_scope:
            scopes.append({"dimension": "workflow_scope", "scope_key": "layer", "scope_value": workflow_scope, "sort_order": 10})
        if artifact.chapter_number is not None:
            scopes.append(
                {
                    "dimension": "chapter_scope",
                    "scope_key": "chapter_number",
                    "scope_value": str(artifact.chapter_number),
                    "sort_order": 11,
                }
            )
            scopes.append({"dimension": "hierarchy_scope", "scope_key": "level", "scope_value": "chapter", "sort_order": 12})
        if artifact.volume_number is not None:
            scopes.append(
                {
                    "dimension": "hierarchy_scope",
                    "scope_key": "volume_number",
                    "scope_value": str(artifact.volume_number),
                    "sort_order": 13,
                }
            )
        self._write_bundle(
            project_id=project_id,
            document_id=stable_content_id("content-artifact", project_id, artifact.artifact_id),
            doc_type=str(artifact.kind),
            title=str(artifact.title),
            raw_content=str(artifact.content),
            created_by=str(artifact.created_by or "legacy_migration"),
            source_mode="legacy_artifact",
            status="active",
            scopes=scopes,
            relations=[],
            blocks=[
                {
                    "block_key": "body",
                    "block_type": "summary",
                    "block_subtype": str(artifact.kind),
                    "title": str(artifact.title),
                    "order_index": 0,
                    "raw_content": str(artifact.content),
                    "structured_payload": {
                        "legacy_source": "artifact",
                        "artifact_id": artifact.artifact_id,
                        "kind": artifact.kind,
                        "version": artifact.version,
                        "chapter_number": artifact.chapter_number,
                        "volume_number": artifact.volume_number,
                        "room_stage": artifact.room_stage,
                    },
                }
            ],
            revision_id=stable_content_id("content-revision-artifact", artifact.artifact_id, artifact.version),
            version=int(artifact.version),
            created_at=artifact.created_at.isoformat(),
            updated_at=artifact.created_at.isoformat(),
        )

    def _legacy_foreshadow_to_document(self, project_id: str, entry: Any) -> None:
        if self._legacy_foreshadow_is_projection(entry):
            return
        relations: list[dict[str, Any]] = []
        if entry.source_chapter_id:
            relations.append(
                {
                    "source_target_type": "document",
                    "source_id": stable_content_id("content-foreshadow", project_id, entry.foreshadow_id),
                    "relation_type": "derives_from",
                    "target_target_type": "chapter",
                    "target_id": str(entry.source_chapter_id),
                    "metadata": {"legacy_source": "foreshadow_entry"},
                }
            )
        self._write_bundle(
            project_id=project_id,
            document_id=stable_content_id("content-foreshadow", project_id, entry.foreshadow_id),
            doc_type="plot_thread_state",
            title=str(entry.title),
            raw_content=str(entry.setup),
            created_by="legacy_migration",
            source_mode="legacy_foreshadow",
            status=str(entry.status),
            scopes=[
                {
                    "dimension": "entity_scope",
                    "scope_key": "foreshadow_id",
                    "scope_value": entry.foreshadow_id,
                    "sort_order": 10,
                }
            ],
            relations=relations,
            blocks=[
                {
                    "block_key": "plot-thread",
                    "block_type": "state",
                    "block_subtype": "plot_thread_state_block",
                    "title": str(entry.title),
                    "order_index": 0,
                    "raw_content": str(entry.setup),
                    "structured_payload": {
                        "legacy_source": "foreshadow_entry",
                        "foreshadow_id": entry.foreshadow_id,
                        "setup": entry.setup,
                        "payoff_target": entry.payoff_target,
                        "status": entry.status,
                        "source_chapter_id": entry.source_chapter_id,
                    },
                }
            ],
            revision_id=stable_content_id("content-revision-foreshadow", entry.foreshadow_id, entry.updated_at.isoformat()),
            version=1,
            created_at=entry.created_at.isoformat(),
            updated_at=entry.updated_at.isoformat(),
        )

    def _legacy_signature(self, project_id: str) -> tuple[Any, ...]:
        canon_entries = self.canon_service.query_entries(project_id=project_id, limit=5000)
        artifacts = self.artifact_service.list_project_artifacts(project_id)
        characters = self.character_registry_service.list_project_characters(project_id)
        foreshadows = self.foreshadow_service.list_project_foreshadows(project_id)
        materials = self.channel_post_service.list_public_materials(project_id, include_archived=True)
        return (
            len(canon_entries),
            max((entry.updated_at.isoformat() for entry in canon_entries), default=""),
            len(artifacts),
            max((artifact.created_at.isoformat() for artifact in artifacts), default=""),
            len(characters),
            max((character.updated_at.isoformat() for character in characters), default=""),
            len(foreshadows),
            max((entry.updated_at.isoformat() for entry in foreshadows), default=""),
            len(materials),
            max((material.updated_at.isoformat() for material in materials), default=""),
        )

    def _refresh_project_signature(self, project_id: str) -> None:
        normalized = _normalize_text(project_id)
        if not normalized:
            return
        self._project_signatures[normalized] = self._legacy_signature(normalized)
        self._dirty_projects.discard(normalized)
        self._synced_projects.add(normalized)

    def _raw_content_from_blocks(
        self,
        raw_content: str,
        blocks: list[dict[str, Any]] | None,
        *,
        fallback_title: str,
    ) -> str:
        normalized = _normalize_text(raw_content)
        if normalized:
            return normalized
        rendered_parts = [
            _normalize_text(block.get("raw_content") or block.get("title"))
            for block in (blocks or [])
        ]
        joined = "\n\n".join(part for part in rendered_parts if part)
        return joined or fallback_title.strip()

    def _scope_signature_parts(self, scopes: list[dict[str, Any]] | None) -> list[str]:
        normalized_parts: list[str] = []
        for scope in scopes or []:
            dimension = _normalize_text(scope.get("dimension"))
            scope_key = _normalize_text(scope.get("scope_key"))
            scope_value = _normalize_text(scope.get("scope_value"))
            target_type = _normalize_text(scope.get("target_type") or "document")
            target_id = _normalize_text(scope.get("target_id"))
            if not dimension or not scope_value:
                continue
            normalized_parts.append(
                "|".join([dimension, scope_key, scope_value, target_type, target_id])
            )
        normalized_parts.sort()
        return normalized_parts

    def _resolve_document_id(
        self,
        *,
        explicit_document_id: str | None,
        project_id: str,
        doc_type: str,
        title: str,
        scopes: list[dict[str, Any]] | None,
    ) -> str:
        normalized_explicit = _normalize_text(explicit_document_id)
        if normalized_explicit:
            return normalized_explicit
        return stable_content_id(
            "content-native",
            project_id,
            doc_type,
            title.strip().lower(),
            *self._scope_signature_parts(scopes),
        )

    def _scopes_for_payload(
        self,
        project_id: str,
        *,
        document_id: str,
        blocks: list[Any],
    ) -> list[dict[str, Any]]:
        payload = [scope.to_dict() for scope in self.scopes.list_for_target(project_id, "document", document_id)]
        for block in blocks:
            payload.extend(
                scope.to_dict()
                for scope in self.scopes.list_for_target(project_id, "block", block.block_id)
            )
        return payload

    def _relations_for_payload(
        self,
        project_id: str,
        *,
        document_id: str,
        blocks: list[Any],
    ) -> list[dict[str, Any]]:
        payload = [
            relation.to_dict()
            for relation in self.relations.list_related(
                project_id=project_id,
                target_type="document",
                target_id=document_id,
            )
        ]
        for block in blocks:
            payload.extend(
                relation.to_dict()
                for relation in self.relations.list_related(
                    project_id=project_id,
                    target_type="block",
                    target_id=block.block_id,
                )
            )
        seen_ids: set[str] = set()
        unique_payload: list[dict[str, Any]] = []
        for relation in payload:
            relation_id = str(relation.get("relation_id") or "")
            if relation_id in seen_ids:
                continue
            unique_payload.append(relation)
            seen_ids.add(relation_id)
        return unique_payload

    def _document_payload(self, project_id: str, document: Any) -> dict[str, Any]:
        revisions = self.revisions.list_by_document(document.document_id)
        current_revision = self.revisions.get(document.current_revision_id) if document.current_revision_id else None
        blocks = self.blocks.list_by_document_current(document.document_id)
        return {
            **document.to_dict(),
            "current_revision": current_revision.to_dict() if current_revision is not None else None,
            "revisions": [revision.to_dict() for revision in revisions],
            "blocks": [block.to_dict() for block in blocks],
            "scopes": self._scopes_for_payload(
                project_id,
                document_id=document.document_id,
                blocks=blocks,
            ),
            "relations": self._relations_for_payload(
                project_id,
                document_id=document.document_id,
                blocks=blocks,
            ),
        }

    def _matches_scope_filters(
        self,
        payload: dict[str, Any],
        scope_filters: dict[str, str | list[str]] | None,
    ) -> bool:
        if not scope_filters:
            return True
        scopes = list(payload.get("scopes") or [])
        for dimension, expected_value in scope_filters.items():
            expected_values = (
                [str(item).strip() for item in expected_value]
                if isinstance(expected_value, list)
                else [str(expected_value).strip()]
            )
            expected_values = [item for item in expected_values if item]
            if not expected_values:
                continue
            actual_values = [
                str(scope.get("scope_value") or "").strip()
                for scope in scopes
                if str(scope.get("dimension") or "").strip() == dimension
            ]
            if not any(item in actual_values for item in expected_values):
                return False
        return True

    def _matches_title_query(self, payload: dict[str, Any], title_query: str | None) -> bool:
        normalized_query = _normalize_text(title_query).lower()
        if not normalized_query:
            return True
        haystacks = [
            str(payload.get("title") or ""),
            str((payload.get("current_revision") or {}).get("raw_content") or ""),
            str((payload.get("current_revision") or {}).get("summary") or ""),
        ]
        return any(normalized_query in haystack.lower() for haystack in haystacks if haystack)

    def _project_room_stage_for_doc_type(self, doc_type: str) -> str | None:
        if doc_type in {"outline", "chapter_plan"}:
            return "stage2_outline"
        if doc_type in {"director_notes", "chapter_brief", "chapter_script", "chapter_draft"}:
            return "stage3_director"
        return None

    def _scope_value(
        self,
        scopes: list[dict[str, Any]],
        *,
        dimension: str,
        scope_key: str | None = None,
    ) -> str | None:
        for scope in scopes:
            if str(scope.get("dimension") or "").strip() != dimension:
                continue
            if scope_key is not None and str(scope.get("scope_key") or "").strip() != scope_key:
                continue
            value = _normalize_text(scope.get("scope_value"))
            if value:
                return value
        return None

    def _project_native_character(self, project_id: str, payload: dict[str, Any]) -> None:
        if str(payload.get("doc_type") or "") != "character_profile":
            return
        blocks = list(payload.get("blocks") or [])
        role = ""
        status = _normalize_text(payload.get("status")) or "active"
        for block in blocks:
            structured_payload = dict(block.get("structured_payload") or {})
            role = _normalize_text(structured_payload.get("role")) or role
            status = _normalize_text(structured_payload.get("status")) or status
        revision = payload.get("current_revision") or {}
        self.character_registry_service.upsert_character(
            project_id=project_id,
            name=str(payload.get("title") or "").strip(),
            role=role or "supporting",
            summary=str(revision.get("raw_content") or payload.get("title") or "").strip(),
            status=status or "active",
            metadata={
                "content_document_id": payload["document_id"],
                "content_document_source": "native_projection",
                "content_revision_id": payload.get("current_revision_id"),
            },
        )

    def _project_native_artifact(self, project_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        doc_type = str(payload.get("doc_type") or "").strip()
        if doc_type not in WORKFLOW_SCOPE_BY_DOC_TYPE:
            return None
        scopes = list(payload.get("scopes") or [])
        chapter_number_value = self._scope_value(scopes, dimension="chapter_scope", scope_key="chapter_number")
        volume_number_value = self._scope_value(scopes, dimension="hierarchy_scope", scope_key="volume_number")
        chapter_number = int(chapter_number_value) if chapter_number_value and chapter_number_value.isdigit() else None
        volume_number = int(volume_number_value) if volume_number_value and volume_number_value.isdigit() else 1
        room_stage = self._project_room_stage_for_doc_type(doc_type)
        revision = payload.get("current_revision") or {}
        artifact = self.artifact_service.save_artifact(
            project_id=project_id,
            kind=doc_type,
            title=str(payload.get("title") or doc_type).strip(),
            content=str(revision.get("raw_content") or "").strip(),
            source_chain_id=None,
            created_by=str(payload.get("created_by") or "content_network").strip() or "content_network",
            source_packet_id=None,
            chapter_number=chapter_number,
            volume_number=volume_number,
            room_stage=room_stage,
            metadata={
                "content_document_id": payload["document_id"],
                "content_document_source": "native_projection",
                "content_revision_id": payload.get("current_revision_id"),
                "chapter_number": chapter_number,
                "chapter_title": str(payload.get("title") or "").strip(),
                "volume_number": volume_number,
                "room_stage": room_stage,
            },
        )
        chapter_record = self.chapter_sequence_service.record_artifact(
            project_id=project_id,
            artifact=artifact,
            chapter_number=chapter_number,
            chapter_title=str(payload.get("title") or "").strip(),
            volume_number=volume_number,
        )
        return {
            "artifact": artifact.to_dict(),
            "chapter": chapter_record.to_dict() if chapter_record is not None else None,
        }

    def _legacy_material_to_document(self, project_id: str, material: Any) -> None:
        if self._legacy_material_is_projection(material):
            return
        revisions = list(reversed(self.channel_post_service.list_material_revisions(material.material_id)))
        if not revisions:
            active_revision = None
        else:
            active_revision = next(
                (revision for revision in revisions if revision.revision_id == material.active_revision_id),
                revisions[-1],
            )

        doc_type = DOC_TYPE_FROM_PUBLIC_DOMAIN.get(str(material.domain), "shared_reference")
        document_id = stable_content_id("content-material", project_id, material.material_id)
        relation_inputs: list[dict[str, Any]] = []
        if material.source_post_id:
            relation_inputs.append(
                {
                    "source_target_type": "document",
                    "source_id": document_id,
                    "relation_type": "derives_from",
                    "target_target_type": "channel_post",
                    "target_id": str(material.source_post_id),
                    "metadata": {
                        "legacy_source": "public_material",
                        "material_id": material.material_id,
                    },
                }
            )

        if not revisions:
            revisions = [
                type(
                    "_MaterialRevisionStub",
                    (),
                    {
                        "revision_id": material.active_revision_id or stable_content_id("content-revision-material", material.material_id),
                        "version": int(material.current_version or 1),
                        "title": material.title,
                        "content": "",
                        "status": material.status,
                        "review_acceptance_item_id": material.review_acceptance_item_id,
                        "review_result_id": material.review_result_id,
                        "metadata": dict(material.metadata or {}),
                        "created_at": material.created_at,
                        "updated_at": material.updated_at,
                    },
                )()
            ]
            active_revision = revisions[0]

        for revision in revisions:
            block_type = "constraint" if doc_type == "shared_constraint" else "summary"
            block_subtype = "constraint_block" if doc_type == "shared_constraint" else ""
            self._write_bundle(
                project_id=project_id,
                document_id=document_id,
                doc_type=doc_type,
                title=str(revision.title or material.title),
                raw_content=str(revision.content or ""),
                created_by="legacy_migration",
                source_mode="legacy_public_material",
                status=str(material.status),
                scopes=[
                    {
                        "dimension": "entity_scope",
                        "scope_key": "material_id",
                        "scope_value": material.material_id,
                        "sort_order": 10,
                    }
                ],
                relations=relation_inputs,
                blocks=[
                    {
                        "block_key": "material-body",
                        "block_type": block_type,
                        "block_subtype": block_subtype,
                        "title": str(revision.title or material.title),
                        "order_index": 0,
                        "raw_content": str(revision.content or ""),
                        "structured_payload": {
                            "legacy_source": "public_material",
                            "material_id": material.material_id,
                            "revision_id": revision.revision_id,
                            "review_acceptance_item_id": revision.review_acceptance_item_id,
                            "review_result_id": revision.review_result_id,
                            "room_stage": material.room_stage,
                            "domain": material.domain,
                            "status": revision.status,
                            **dict(revision.metadata or {}),
                        },
                    }
                ],
                revision_id=stable_content_id("content-revision-material", revision.revision_id, revision.version),
                version=int(revision.version),
                created_at=revision.created_at.isoformat(),
                updated_at=revision.updated_at.isoformat(),
            )

        document = self.documents.get(document_id)
        if document is None:
            return
        current_revision_id = (
            stable_content_id("content-revision-material", active_revision.revision_id, active_revision.version)
            if active_revision is not None
            else document.current_revision_id
        )
        self.documents.upsert(
            document_id=document.document_id,
            project_id=document.project_id,
            family=document.family,
            doc_type=document.doc_type,
            title=document.title,
            status=str(material.status),
            current_revision_id=current_revision_id,
            source_mode=document.source_mode,
            created_by=document.created_by,
            created_at=material.created_at.isoformat(),
            updated_at=material.updated_at.isoformat(),
        )

    def _backfill_project(self, project_id: str) -> None:
        for entry in self.canon_service.query_entries(project_id=project_id, limit=5000):
            self._legacy_canon_to_document(project_id, entry)
        for character in self.character_registry_service.list_project_characters(project_id):
            self._legacy_character_to_document(project_id, character)
        for artifact in self.artifact_service.list_project_artifacts(project_id):
            self._legacy_artifact_to_document(project_id, artifact)
        for entry in self.foreshadow_service.list_project_foreshadows(project_id):
            self._legacy_foreshadow_to_document(project_id, entry)
        for material in self.channel_post_service.list_public_materials(project_id, include_archived=True):
            self._legacy_material_to_document(project_id, material)

    def read_document(self, project_id: str, document_id: str) -> dict[str, Any] | None:
        self.ensure_project_synced(project_id)
        document = self.documents.get(document_id)
        if document is None or document.project_id != project_id:
            return None
        return self._document_payload(project_id, document)

    def list_project_documents(
        self,
        project_id: str,
        *,
        family: str | None = None,
        doc_type: str | None = None,
        status: str | None = None,
        title_query: str | None = None,
        scope_filters: dict[str, str | list[str]] | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        self.ensure_project_synced(project_id)
        documents = self.documents.list_by_project(
            project_id,
            family=_normalize_text(family) or None,
            doc_type=_normalize_text(doc_type) or None,
            status=_normalize_text(status) or None,
        )
        payloads: list[dict[str, Any]] = []
        for document in documents:
            payload = self._document_payload(project_id, document)
            if not self._matches_scope_filters(payload, scope_filters):
                continue
            if not self._matches_title_query(payload, title_query):
                continue
            payloads.append(payload)
            if limit is not None and len(payloads) >= max(0, int(limit)):
                break
        return payloads

    def query_related_content(
        self,
        project_id: str,
        *,
        target_type: str,
        target_id: str,
        relation_type: str | None = None,
    ) -> dict[str, Any]:
        self.ensure_project_synced(project_id)
        normalized_target_type = _normalize_text(target_type)
        normalized_target_id = _normalize_text(target_id)
        normalized_relation_type = _normalize_text(relation_type) or None
        if not normalized_target_type or not normalized_target_id:
            raise ValueError("target_type and target_id are required.")
        if normalized_relation_type:
            normalized_relation_type = ensure_supported_relation_type(normalized_relation_type)
        relations = self.relations.list_related(
            project_id=project_id,
            target_type=normalized_target_type,
            target_id=normalized_target_id,
            relation_type=normalized_relation_type,
        )
        document_ids: set[str] = set()
        block_ids: set[str] = set()
        for relation in relations:
            if relation.source_target_type == "document":
                document_ids.add(relation.source_id)
            elif relation.source_target_type == "block":
                block_ids.add(relation.source_id)
            if relation.target_target_type == "document":
                document_ids.add(relation.target_id)
            elif relation.target_target_type == "block":
                block_ids.add(relation.target_id)
        documents = [
            payload
            for document_id in sorted(document_ids)
            if (payload := self.read_document(project_id, document_id)) is not None
        ]
        blocks = [
            block.to_dict()
            for block_id in sorted(block_ids)
            if (block := self.blocks.get(block_id)) is not None
        ]
        return {
            "target": {
                "target_type": normalized_target_type,
                "target_id": normalized_target_id,
            },
            "relations": [relation.to_dict() for relation in relations],
            "documents": documents,
            "blocks": blocks,
        }

    def build_scope_index(
        self,
        project_id: str,
        *,
        document_ids: set[str] | None = None,
        block_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        self.ensure_project_synced(project_id)
        scopes = self.scopes.list_by_project(project_id)
        index: dict[str, Any] = {
            "targets": {},
            "by_dimension": {},
        }
        for scope in scopes:
            if document_ids is not None and scope.target_type == "document" and scope.target_id not in document_ids:
                continue
            if block_ids is not None and scope.target_type == "block" and scope.target_id not in block_ids:
                continue
            scope_payload = scope.to_dict()
            target_key = f"{scope.target_type}:{scope.target_id}"
            index["targets"].setdefault(target_key, []).append(scope_payload)
            index["by_dimension"].setdefault(scope.dimension, {}).setdefault(scope.scope_value, []).append(
                {
                    "target_type": scope.target_type,
                    "target_id": scope.target_id,
                    "scope_key": scope.scope_key,
                    "scope_value": scope.scope_value,
                    "sort_order": scope.sort_order,
                }
            )
        return index

    def snapshot_payload(
        self,
        project_id: str,
        *,
        family: str | None = None,
        doc_type: str | None = None,
        status: str | None = None,
        title_query: str | None = None,
        scope_filters: dict[str, str | list[str]] | None = None,
    ) -> dict[str, Any]:
        documents = self.list_project_documents(
            project_id,
            family=family,
            doc_type=doc_type,
            status=status,
            title_query=title_query,
            scope_filters=scope_filters,
        )
        document_ids = {str(item["document_id"]) for item in documents}
        block_payloads: list[dict[str, Any]] = []
        for item in documents:
            block_payloads.extend(list(item.get("blocks") or []))
        block_ids = {str(item["block_id"]) for item in block_payloads}
        relations = [
            relation.to_dict()
            for relation in self.relations.list_by_project(project_id)
            if (
                (relation.source_target_type == "document" and relation.source_id in document_ids)
                or (relation.target_target_type == "document" and relation.target_id in document_ids)
                or (relation.source_target_type == "block" and relation.source_id in block_ids)
                or (relation.target_target_type == "block" and relation.target_id in block_ids)
            )
        ]
        return {
            "content_documents": documents,
            "content_blocks": block_payloads,
            "content_relations": relations,
            "content_scope_index": self.build_scope_index(
                project_id,
                document_ids=document_ids,
                block_ids=block_ids,
            ),
        }

    def save_entity_doc(
        self,
        project_id: str,
        *,
        doc_type: str,
        title: str,
        raw_content: str = "",
        created_by: str = "agent",
        document_id: str | None = None,
        status: str = "active",
        scopes: list[dict[str, Any]] | None = None,
        relations: list[dict[str, Any]] | None = None,
        blocks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        self.ensure_project_synced(project_id)
        resolved_doc_type = ensure_supported_doc_type(doc_type)
        if family_for_doc_type(resolved_doc_type) != "entity_doc":
            raise ValueError(f"{doc_type} is not an entity_doc type.")
        normalized_scopes = list(scopes or [])
        if not any(
            str(scope.get("dimension") or "").strip() == "entity_scope"
            for scope in normalized_scopes
        ):
            normalized_scopes.append(
                {
                    "dimension": "entity_scope",
                    "scope_key": "entity_title",
                    "scope_value": title,
                    "sort_order": 100,
                }
            )
        resolved_raw_content = self._raw_content_from_blocks(raw_content, blocks, fallback_title=title)
        payload = self._write_bundle(
            project_id=project_id,
            document_id=self._resolve_document_id(
                explicit_document_id=document_id,
                project_id=project_id,
                doc_type=resolved_doc_type,
                title=title,
                scopes=normalized_scopes,
            ),
            doc_type=resolved_doc_type,
            title=title,
            raw_content=resolved_raw_content,
            created_by=created_by,
            source_mode="native_entity",
            status=status,
            scopes=normalized_scopes,
            relations=relations,
            blocks=blocks,
        )
        if resolved_doc_type == "character_profile":
            self._project_native_character(project_id, payload)
        self._refresh_project_signature(project_id)
        return payload

    def save_state_sheet(
        self,
        project_id: str,
        *,
        title: str,
        sheet_kind: str,
        checkpoint: str = "time_slice",
        raw_content: str = "",
        created_by: str = "agent",
        document_id: str | None = None,
        status: str = "active",
        scopes: list[dict[str, Any]] | None = None,
        relations: list[dict[str, Any]] | None = None,
        blocks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        self.ensure_project_synced(project_id)
        normalized_checkpoint = _normalize_text(checkpoint) or "time_slice"
        if normalized_checkpoint not in STATE_SHEET_CHECKPOINTS:
            raise ValueError(f"Unsupported state sheet checkpoint: {checkpoint}")
        state_blocks = list(blocks or [])
        if not state_blocks:
            raise ValueError("save_state_sheet requires at least one block.")
        header_block = {
            "block_key": "sheet-header",
            "block_type": "summary",
            "block_subtype": "",
            "title": f"{title} / {sheet_kind}",
            "order_index": -1,
            "raw_content": _normalize_text(raw_content) or f"{sheet_kind} / {normalized_checkpoint}",
            "structured_payload": {
                "sheet_kind": _normalize_text(sheet_kind) or "state_sheet",
                "checkpoint": normalized_checkpoint,
            },
        }
        resolved_blocks = [header_block, *state_blocks]
        resolved_raw_content = self._raw_content_from_blocks(raw_content, resolved_blocks, fallback_title=title)
        payload = self._write_bundle(
            project_id=project_id,
            document_id=self._resolve_document_id(
                explicit_document_id=document_id,
                project_id=project_id,
                doc_type="state_sheet",
                title=title,
                scopes=scopes,
            ),
            doc_type="state_sheet",
            title=title,
            raw_content=resolved_raw_content,
            created_by=created_by,
            source_mode="native_state_sheet",
            status=status,
            scopes=scopes,
            relations=relations,
            blocks=resolved_blocks,
        )
        self._refresh_project_signature(project_id)
        return payload

    def save_production_doc(
        self,
        project_id: str,
        *,
        doc_type: str,
        title: str,
        raw_content: str = "",
        created_by: str = "agent",
        document_id: str | None = None,
        status: str = "active",
        scopes: list[dict[str, Any]] | None = None,
        relations: list[dict[str, Any]] | None = None,
        blocks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        self.ensure_project_synced(project_id)
        resolved_doc_type = ensure_supported_doc_type(doc_type)
        if family_for_doc_type(resolved_doc_type) != "production_doc":
            raise ValueError(f"{doc_type} is not a production_doc type.")
        normalized_scopes = list(scopes or [])
        workflow_scope = WORKFLOW_SCOPE_BY_DOC_TYPE.get(resolved_doc_type)
        if workflow_scope and not any(
            str(scope.get("dimension") or "").strip() == "workflow_scope"
            and str(scope.get("scope_value") or "").strip() == workflow_scope
            for scope in normalized_scopes
        ):
            normalized_scopes.append(
                {
                    "dimension": "workflow_scope",
                    "scope_key": "layer",
                    "scope_value": workflow_scope,
                    "sort_order": 50,
                }
            )
        resolved_raw_content = self._raw_content_from_blocks(raw_content, blocks, fallback_title=title)
        payload = self._write_bundle(
            project_id=project_id,
            document_id=self._resolve_document_id(
                explicit_document_id=document_id,
                project_id=project_id,
                doc_type=resolved_doc_type,
                title=title,
                scopes=normalized_scopes,
            ),
            doc_type=resolved_doc_type,
            title=title,
            raw_content=resolved_raw_content,
            created_by=created_by,
            source_mode="native_production",
            status=status,
            scopes=normalized_scopes,
            relations=relations,
            blocks=blocks,
        )
        projection = self._project_native_artifact(project_id, payload)
        self._refresh_project_signature(project_id)
        if projection is not None:
            payload["legacy_projection"] = projection
        return payload

    def publish_consensus_doc(
        self,
        project_id: str,
        *,
        doc_type: str,
        title: str,
        raw_content: str = "",
        created_by: str = "agent",
        document_id: str | None = None,
        status: str = "active",
        scopes: list[dict[str, Any]] | None = None,
        relations: list[dict[str, Any]] | None = None,
        blocks: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        self.ensure_project_synced(project_id)
        resolved_doc_type = ensure_supported_doc_type(doc_type)
        if family_for_doc_type(resolved_doc_type) != "consensus_doc":
            raise ValueError(f"{doc_type} is not a consensus_doc type.")
        resolved_raw_content = self._raw_content_from_blocks(raw_content, blocks, fallback_title=title)
        payload = self._write_bundle(
            project_id=project_id,
            document_id=self._resolve_document_id(
                explicit_document_id=document_id,
                project_id=project_id,
                doc_type=resolved_doc_type,
                title=title,
                scopes=scopes,
            ),
            doc_type=resolved_doc_type,
            title=title,
            raw_content=resolved_raw_content,
            created_by=created_by,
            source_mode="native_consensus",
            status=status,
            scopes=scopes,
            relations=relations,
            blocks=blocks,
        )
        self._refresh_project_signature(project_id)
        return payload
