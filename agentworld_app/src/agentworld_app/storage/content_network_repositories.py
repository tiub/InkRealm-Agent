from __future__ import annotations

from datetime import datetime
import json
import uuid
from typing import Any, Iterable, Optional

from ..domain.content_network_models import (
    ContentBlock,
    ContentDocument,
    ContentRelation,
    ContentRevision,
    ContentScope,
)
from .db import AgentWorldDatabase


def _now_iso() -> str:
    return datetime.now().isoformat()


class ContentDocumentRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> ContentDocument:
        return ContentDocument(
            document_id=row["document_id"],
            project_id=row["project_id"],
            family=row["family"],
            doc_type=row["doc_type"],
            title=row["title"],
            status=row["status"],
            current_revision_id=row["current_revision_id"],
            source_mode=row["source_mode"],
            created_by=row["created_by"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def upsert(
        self,
        *,
        document_id: str,
        project_id: str,
        family: str,
        doc_type: str,
        title: str,
        status: str,
        current_revision_id: Optional[str],
        source_mode: str,
        created_by: str,
        created_at: Optional[str] = None,
        updated_at: Optional[str] = None,
    ) -> ContentDocument:
        created = created_at or _now_iso()
        updated = updated_at or created
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO content_documents(
                    document_id, project_id, family, doc_type, title, status,
                    current_revision_id, source_mode, created_by, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_id) DO UPDATE SET
                    project_id = excluded.project_id,
                    family = excluded.family,
                    doc_type = excluded.doc_type,
                    title = excluded.title,
                    status = excluded.status,
                    current_revision_id = excluded.current_revision_id,
                    source_mode = excluded.source_mode,
                    created_by = excluded.created_by,
                    created_at = excluded.created_at,
                    updated_at = excluded.updated_at
                """,
                (
                    document_id,
                    project_id,
                    family,
                    doc_type,
                    title,
                    status,
                    current_revision_id,
                    source_mode,
                    created_by,
                    created,
                    updated,
                ),
            )
            self.db.connection.commit()
        return self.get(document_id) or ContentDocument(
            document_id=document_id,
            project_id=project_id,
            family=family,
            doc_type=doc_type,
            title=title,
            status=status,
            current_revision_id=current_revision_id,
            source_mode=source_mode,
            created_by=created_by,
            created_at=datetime.fromisoformat(created),
            updated_at=datetime.fromisoformat(updated),
        )

    def get(self, document_id: str) -> Optional[ContentDocument]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM content_documents WHERE document_id = ?",
                (document_id,),
            ).fetchone()
        return self._hydrate(row) if row is not None else None

    def list_by_project(
        self,
        project_id: str,
        *,
        family: Optional[str] = None,
        doc_type: Optional[str] = None,
        status: Optional[str] = None,
    ) -> list[ContentDocument]:
        query = "SELECT * FROM content_documents WHERE project_id = ?"
        params: list[Any] = [project_id]
        if family:
            query += " AND family = ?"
            params.append(family)
        if doc_type:
            query += " AND doc_type = ?"
            params.append(doc_type)
        if status:
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY updated_at DESC, created_at DESC"
        with self.db.lock:
            rows = self.db.connection.execute(query, tuple(params)).fetchall()
        return [self._hydrate(row) for row in rows]


class ContentRevisionRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> ContentRevision:
        return ContentRevision(
            revision_id=row["revision_id"],
            document_id=row["document_id"],
            version=int(row["version"]),
            raw_content=row["raw_content"],
            summary=row["summary"],
            created_by=row["created_by"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def create(
        self,
        *,
        document_id: str,
        raw_content: str,
        summary: str,
        created_by: str,
        revision_id: Optional[str] = None,
        version: Optional[int] = None,
        created_at: Optional[str] = None,
    ) -> ContentRevision:
        created = created_at or _now_iso()
        with self.db.lock:
            resolved_version = int(version) if version is not None else self.next_version(document_id)
            resolved_revision_id = revision_id or f"content-revision-{uuid.uuid4().hex[:16]}"
            existing_row = self.db.connection.execute(
                """
                SELECT * FROM content_revisions
                WHERE document_id = ? AND version = ?
                """,
                (document_id, resolved_version),
            ).fetchone()
            if existing_row is not None:
                persisted_revision_id = str(existing_row["revision_id"])
                self.db.connection.execute(
                    """
                    UPDATE content_revisions
                    SET raw_content = ?,
                        summary = ?,
                        created_by = ?,
                        created_at = ?
                    WHERE revision_id = ?
                    """,
                    (
                        raw_content,
                        summary,
                        created_by,
                        created,
                        persisted_revision_id,
                    ),
                )
                self.db.connection.commit()
                row = self.db.connection.execute(
                    "SELECT * FROM content_revisions WHERE revision_id = ?",
                    (persisted_revision_id,),
                ).fetchone()
                if row is not None:
                    return self._hydrate(row)
            self.db.connection.execute(
                """
                INSERT INTO content_revisions(
                    revision_id, document_id, version, raw_content, summary, created_by, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(revision_id) DO UPDATE SET
                    document_id = excluded.document_id,
                    version = excluded.version,
                    raw_content = excluded.raw_content,
                    summary = excluded.summary,
                    created_by = excluded.created_by,
                    created_at = excluded.created_at
                """,
                (
                    resolved_revision_id,
                    document_id,
                    resolved_version,
                    raw_content,
                    summary,
                    created_by,
                    created,
                ),
            )
            self.db.connection.commit()
        return self.get(resolved_revision_id) or ContentRevision(
            revision_id=resolved_revision_id,
            document_id=document_id,
            version=resolved_version,
            raw_content=raw_content,
            summary=summary,
            created_by=created_by,
            created_at=datetime.fromisoformat(created),
        )

    def next_version(self, document_id: str) -> int:
        with self.db.lock:
            row = self.db.connection.execute(
                """
                SELECT COALESCE(MAX(version), 0) + 1 AS next_version
                FROM content_revisions
                WHERE document_id = ?
                """,
                (document_id,),
            ).fetchone()
        return int(row["next_version"]) if row is not None else 1

    def get(self, revision_id: str) -> Optional[ContentRevision]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM content_revisions WHERE revision_id = ?",
                (revision_id,),
            ).fetchone()
        return self._hydrate(row) if row is not None else None

    def list_by_document(self, document_id: str) -> list[ContentRevision]:
        with self.db.lock:
            rows = self.db.connection.execute(
                """
                SELECT * FROM content_revisions
                WHERE document_id = ?
                ORDER BY version DESC, created_at DESC
                """,
                (document_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]


class ContentBlockRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> ContentBlock:
        return ContentBlock(
            block_id=row["block_id"],
            document_id=row["document_id"],
            revision_id=row["revision_id"],
            block_type=row["block_type"],
            block_subtype=row["block_subtype"],
            title=row["title"],
            order_index=int(row["order_index"]),
            raw_content=row["raw_content"],
            structured_payload=json.loads(row["structured_payload_json"]),
            parent_block_id=row["parent_block_id"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def replace_for_revision(
        self,
        *,
        document_id: str,
        revision_id: str,
        blocks: Iterable[dict[str, Any]],
    ) -> list[ContentBlock]:
        created = _now_iso()
        with self.db.lock:
            self.db.connection.execute(
                "DELETE FROM content_blocks WHERE revision_id = ?",
                (revision_id,),
            )
            for index, block in enumerate(blocks):
                block_id = str(block.get("block_id") or f"{revision_id}-block-{index}")
                self.db.connection.execute(
                    """
                    INSERT INTO content_blocks(
                        block_id, document_id, revision_id, block_type, block_subtype, title,
                        order_index, raw_content, structured_payload_json, parent_block_id, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        block_id,
                        document_id,
                        revision_id,
                        str(block.get("block_type") or "summary"),
                        str(block.get("block_subtype") or ""),
                        str(block.get("title") or ""),
                        int(block.get("order_index", index)),
                        str(block.get("raw_content") or ""),
                        json.dumps(dict(block.get("structured_payload") or {}), ensure_ascii=False, sort_keys=True),
                        str(block["parent_block_id"]) if block.get("parent_block_id") else None,
                        created,
                    ),
                )
            self.db.connection.commit()
        return self.list_by_revision(revision_id)

    def get(self, block_id: str) -> Optional[ContentBlock]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM content_blocks WHERE block_id = ?",
                (block_id,),
            ).fetchone()
        return self._hydrate(row) if row is not None else None

    def list_by_revision(self, revision_id: str) -> list[ContentBlock]:
        with self.db.lock:
            rows = self.db.connection.execute(
                """
                SELECT * FROM content_blocks
                WHERE revision_id = ?
                ORDER BY order_index ASC, created_at ASC
                """,
                (revision_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]

    def list_by_project_current(self, project_id: str) -> list[ContentBlock]:
        with self.db.lock:
            rows = self.db.connection.execute(
                """
                SELECT blocks.*
                FROM content_blocks AS blocks
                JOIN content_documents AS documents
                  ON documents.document_id = blocks.document_id
                 AND documents.current_revision_id = blocks.revision_id
                WHERE documents.project_id = ?
                ORDER BY documents.updated_at DESC, blocks.order_index ASC, blocks.created_at ASC
                """,
                (project_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]

    def list_by_document_current(self, document_id: str) -> list[ContentBlock]:
        with self.db.lock:
            rows = self.db.connection.execute(
                """
                SELECT blocks.*
                FROM content_blocks AS blocks
                JOIN content_documents AS documents
                  ON documents.document_id = blocks.document_id
                 AND documents.current_revision_id = blocks.revision_id
                WHERE blocks.document_id = ?
                ORDER BY blocks.order_index ASC, blocks.created_at ASC
                """,
                (document_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]


class ContentRelationRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> ContentRelation:
        return ContentRelation(
            relation_id=row["relation_id"],
            project_id=row["project_id"],
            source_target_type=row["source_target_type"],
            source_id=row["source_id"],
            relation_type=row["relation_type"],
            target_target_type=row["target_target_type"],
            target_id=row["target_id"],
            metadata=json.loads(row["metadata_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def replace_for_sources(
        self,
        *,
        project_id: str,
        source_refs: Iterable[tuple[str, str]],
        relations: Iterable[dict[str, Any]],
    ) -> list[ContentRelation]:
        source_refs_list = [(str(target_type), str(target_id)) for target_type, target_id in source_refs]
        created = _now_iso()
        with self.db.lock:
            for target_type, target_id in source_refs_list:
                self.db.connection.execute(
                    """
                    DELETE FROM content_relations
                    WHERE project_id = ? AND source_target_type = ? AND source_id = ?
                    """,
                    (project_id, target_type, target_id),
                )
            for relation in relations:
                relation_id = str(relation.get("relation_id") or f"content-relation-{uuid.uuid4().hex[:16]}")
                self.db.connection.execute(
                    """
                    INSERT INTO content_relations(
                        relation_id, project_id, source_target_type, source_id, relation_type,
                        target_target_type, target_id, metadata_json, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        relation_id,
                        project_id,
                        str(relation.get("source_target_type") or "document"),
                        str(relation["source_id"]),
                        str(relation["relation_type"]),
                        str(relation.get("target_target_type") or "document"),
                        str(relation["target_id"]),
                        json.dumps(dict(relation.get("metadata") or {}), ensure_ascii=False, sort_keys=True),
                        created,
                    ),
                )
            self.db.connection.commit()
        return self.list_by_project(project_id)

    def list_by_project(self, project_id: str) -> list[ContentRelation]:
        with self.db.lock:
            rows = self.db.connection.execute(
                """
                SELECT * FROM content_relations
                WHERE project_id = ?
                ORDER BY created_at DESC
                """,
                (project_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]

    def list_related(
        self,
        *,
        project_id: str,
        target_type: str,
        target_id: str,
        relation_type: Optional[str] = None,
    ) -> list[ContentRelation]:
        query = """
            SELECT * FROM content_relations
            WHERE project_id = ?
              AND (
                (source_target_type = ? AND source_id = ?)
                OR (target_target_type = ? AND target_id = ?)
              )
        """
        params: list[Any] = [project_id, target_type, target_id, target_type, target_id]
        if relation_type:
            query += " AND relation_type = ?"
            params.append(relation_type)
        query += " ORDER BY created_at DESC"
        with self.db.lock:
            rows = self.db.connection.execute(query, tuple(params)).fetchall()
        return [self._hydrate(row) for row in rows]


class ContentScopeRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> ContentScope:
        return ContentScope(
            scope_id=row["scope_id"],
            project_id=row["project_id"],
            target_type=row["target_type"],
            target_id=row["target_id"],
            dimension=row["dimension"],
            scope_key=row["scope_key"],
            scope_value=row["scope_value"],
            sort_order=int(row["sort_order"]),
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def replace_for_targets(
        self,
        *,
        project_id: str,
        target_refs: Iterable[tuple[str, str]],
        scopes: Iterable[dict[str, Any]],
    ) -> list[ContentScope]:
        target_refs_list = [(str(target_type), str(target_id)) for target_type, target_id in target_refs]
        created = _now_iso()
        with self.db.lock:
            for target_type, target_id in target_refs_list:
                self.db.connection.execute(
                    """
                    DELETE FROM content_scopes
                    WHERE project_id = ? AND target_type = ? AND target_id = ?
                    """,
                    (project_id, target_type, target_id),
                )
            for index, scope in enumerate(scopes):
                scope_id = str(scope.get("scope_id") or f"content-scope-{uuid.uuid4().hex[:16]}")
                self.db.connection.execute(
                    """
                    INSERT INTO content_scopes(
                        scope_id, project_id, target_type, target_id, dimension,
                        scope_key, scope_value, sort_order, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        scope_id,
                        project_id,
                        str(scope.get("target_type") or "document"),
                        str(scope["target_id"]),
                        str(scope["dimension"]),
                        str(scope.get("scope_key") or ""),
                        str(scope["scope_value"]),
                        int(scope.get("sort_order", index)),
                        created,
                    ),
                )
            self.db.connection.commit()
        return self.list_by_project(project_id)

    def list_by_project(self, project_id: str) -> list[ContentScope]:
        with self.db.lock:
            rows = self.db.connection.execute(
                """
                SELECT * FROM content_scopes
                WHERE project_id = ?
                ORDER BY dimension ASC, sort_order ASC, created_at ASC
                """,
                (project_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]

    def list_for_target(self, project_id: str, target_type: str, target_id: str) -> list[ContentScope]:
        with self.db.lock:
            rows = self.db.connection.execute(
                """
                SELECT * FROM content_scopes
                WHERE project_id = ? AND target_type = ? AND target_id = ?
                ORDER BY sort_order ASC, created_at ASC
                """,
                (project_id, target_type, target_id),
            ).fetchall()
        return [self._hydrate(row) for row in rows]
