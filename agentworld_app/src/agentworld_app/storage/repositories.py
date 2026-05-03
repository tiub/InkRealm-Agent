from __future__ import annotations

from datetime import datetime
import json
import uuid
from typing import Any, List, Optional

from ..domain.models import (
    AcceptanceItem,
    AcceptanceItemResult,
    AgentEvaluation,
    AgentProfile,
    Artifact,
    BackgroundJob,
    CanonEntry,
    ChannelPost,
    ChapterRecord,
    CharacterProfile,
    DiscussionMessage,
    DiscussionSession,
    ForeshadowEntry,
    MaterialImpactLink,
    NovelProject,
    PublicMaterial,
    PublicMaterialRevision,
    RollbackRequest,
    Room,
    RoomMember,
    RoomThread,
    SourceProvenance,
    WorkflowStateRecord,
)
from .db import AgentWorldDatabase


def _now_iso() -> str:
    return datetime.now().isoformat()


def _chapter_status_rank(status: str) -> int:
    order = {
        "planned": 1,
        "briefed": 2,
        "drafted": 3,
        "revised": 4,
    }
    return order.get(status, 0)


class ProjectRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def create(self, title: str, genre: str, premise: str) -> NovelProject:
        now = _now_iso()
        project = NovelProject(
            project_id=f"project-{uuid.uuid4().hex[:12]}",
            title=title,
            genre=genre,
            premise=premise,
            status="active",
            created_at=datetime.fromisoformat(now),
            updated_at=datetime.fromisoformat(now),
        )
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO novel_projects(project_id, title, genre, premise, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    project.project_id,
                    project.title,
                    project.genre,
                    project.premise,
                    project.status,
                    now,
                    now,
                ),
            )
            self.db.connection.commit()
        return project

    def get(self, project_id: str) -> Optional[NovelProject]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM novel_projects WHERE project_id = ?",
                (project_id,),
            ).fetchone()
        if row is None:
            return None
        return NovelProject(
            project_id=row["project_id"],
            title=row["title"],
            genre=row["genre"],
            premise=row["premise"],
            status=row["status"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def list(self) -> List[NovelProject]:
        with self.db.lock:
            rows = self.db.connection.execute(
                "SELECT * FROM novel_projects ORDER BY created_at DESC",
            ).fetchall()
        return [
            NovelProject(
                project_id=row["project_id"],
                title=row["title"],
                genre=row["genre"],
                premise=row["premise"],
                status=row["status"],
                created_at=datetime.fromisoformat(row["created_at"]),
                updated_at=datetime.fromisoformat(row["updated_at"]),
            )
            for row in rows
        ]

    def delete(self, project_id: str) -> bool:
        with self.db.lock:
            cursor = self.db.connection.execute(
                "DELETE FROM novel_projects WHERE project_id = ?",
                (project_id,),
            )
            self.db.connection.commit()
        return cursor.rowcount > 0


class CanonRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def add_entry(
        self,
        project_id: str,
        category: str,
        title: str,
        content: str,
        status: str = "proposed",
        source_chain_id: Optional[str] = None,
        source_packet_id: Optional[str] = None,
    ) -> CanonEntry:
        now = _now_iso()
        with self.db.lock:
            version = self.db.connection.execute(
                """
                SELECT COALESCE(MAX(version), 0) + 1 AS next_version
                FROM canon_entries
                WHERE project_id = ? AND category = ? AND title = ?
                """,
                (project_id, category, title),
            ).fetchone()["next_version"]

            entry = CanonEntry(
                canon_id=f"canon-{uuid.uuid4().hex[:12]}",
                project_id=project_id,
                category=category,
                title=title,
                content=content,
                status=status,
                source_chain_id=source_chain_id,
                source_packet_id=source_packet_id,
                version=version,
                created_at=datetime.fromisoformat(now),
                updated_at=datetime.fromisoformat(now),
            )
            self.db.connection.execute(
                """
                INSERT INTO canon_entries(
                    canon_id, project_id, category, title, content, status,
                    source_chain_id, source_packet_id, version, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.canon_id,
                    entry.project_id,
                    entry.category,
                    entry.title,
                    entry.content,
                    entry.status,
                    entry.source_chain_id,
                    entry.source_packet_id,
                    entry.version,
                    now,
                    now,
                ),
            )
            self.db.connection.commit()
        return entry

    def list_entries(
        self,
        project_id: str,
        status: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 20,
    ) -> List[CanonEntry]:
        sql = "SELECT * FROM canon_entries WHERE project_id = ?"
        params = [project_id]
        if status:
            sql += " AND status = ?"
            params.append(status)
        if category:
            sql += " AND category = ?"
            params.append(category)
        sql += " ORDER BY created_at ASC LIMIT ?"
        params.append(limit)

        with self.db.lock:
            rows = self.db.connection.execute(sql, params).fetchall()
        return [
            CanonEntry(
                canon_id=row["canon_id"],
                project_id=row["project_id"],
                category=row["category"],
                title=row["title"],
                content=row["content"],
                status=row["status"],
                source_chain_id=row["source_chain_id"],
                source_packet_id=row["source_packet_id"],
                version=row["version"],
                created_at=datetime.fromisoformat(row["created_at"]),
                updated_at=datetime.fromisoformat(row["updated_at"]),
            )
            for row in rows
        ]

    def approve_all(self, project_id: str) -> int:
        now = _now_iso()
        with self.db.lock:
            cursor = self.db.connection.execute(
                """
                UPDATE canon_entries
                SET status = 'approved', updated_at = ?
                WHERE project_id = ? AND status = 'proposed'
                """,
                (now, project_id),
            )
            self.db.connection.commit()
        return cursor.rowcount

    def update_status(self, canon_id: str, status: str) -> Optional[CanonEntry]:
        now = _now_iso()
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM canon_entries WHERE canon_id = ?",
                (canon_id,),
            ).fetchone()
            if row is None:
                return None
            self.db.connection.execute(
                """
                UPDATE canon_entries
                SET status = ?, updated_at = ?
                WHERE canon_id = ?
                """,
                (status, now, canon_id),
            )
            self.db.connection.commit()
            updated_row = self.db.connection.execute(
                "SELECT * FROM canon_entries WHERE canon_id = ?",
                (canon_id,),
            ).fetchone()
        if updated_row is None:
            return None
        return CanonEntry(
            canon_id=updated_row["canon_id"],
            project_id=updated_row["project_id"],
            category=updated_row["category"],
            title=updated_row["title"],
            content=updated_row["content"],
            status=updated_row["status"],
            source_chain_id=updated_row["source_chain_id"],
            source_packet_id=updated_row["source_packet_id"],
            version=updated_row["version"],
            created_at=datetime.fromisoformat(updated_row["created_at"]),
            updated_at=datetime.fromisoformat(updated_row["updated_at"]),
        )


class ArtifactRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> Artifact:
        return Artifact(
            artifact_id=row["artifact_id"],
            project_id=row["project_id"],
            kind=row["kind"],
            title=row["title"],
            content=row["content"],
            version=row["version"],
            source_chain_id=row["source_chain_id"],
            created_by=row["created_by"],
            source_packet_id=row["source_packet_id"] if "source_packet_id" in row.keys() else None,
            chapter_number=row["chapter_number"] if "chapter_number" in row.keys() else None,
            volume_number=row["volume_number"] if "volume_number" in row.keys() else None,
            room_stage=row["room_stage"] if "room_stage" in row.keys() else None,
            metadata=json.loads(row["metadata_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def save(
        self,
        project_id: str,
        kind: str,
        title: str,
        content: str,
        source_chain_id: Optional[str],
        created_by: str,
        metadata: Optional[dict] = None,
        *,
        source_packet_id: Optional[str] = None,
        chapter_number: Optional[int] = None,
        volume_number: Optional[int] = None,
        room_stage: Optional[str] = None,
    ) -> Artifact:
        now = _now_iso()
        with self.db.lock:
            version = self.db.connection.execute(
                """
                SELECT COALESCE(MAX(version), 0) + 1 AS next_version
                FROM artifacts
                WHERE project_id = ? AND kind = ?
                AND COALESCE(chapter_number, -1) = COALESCE(?, -1)
                AND COALESCE(volume_number, -1) = COALESCE(?, -1)
                """,
                (project_id, kind, chapter_number, volume_number),
            ).fetchone()["next_version"]

            artifact = Artifact(
                artifact_id=f"artifact-{uuid.uuid4().hex[:12]}",
                project_id=project_id,
                kind=kind,
                title=title,
                content=content,
                version=version,
                source_chain_id=source_chain_id,
                created_by=created_by,
                source_packet_id=source_packet_id,
                chapter_number=chapter_number,
                volume_number=volume_number,
                room_stage=room_stage,
                metadata=metadata or {},
                created_at=datetime.fromisoformat(now),
            )
            self.db.connection.execute(
                """
                INSERT INTO artifacts(
                    artifact_id, project_id, kind, title, content, version,
                    source_chain_id, created_by, metadata_json, created_at,
                    source_packet_id, chapter_number, volume_number, room_stage
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    artifact.artifact_id,
                    artifact.project_id,
                    artifact.kind,
                    artifact.title,
                    artifact.content,
                    artifact.version,
                    artifact.source_chain_id,
                    artifact.created_by,
                    json.dumps(artifact.metadata, ensure_ascii=False, sort_keys=True),
                    now,
                    artifact.source_packet_id,
                    artifact.chapter_number,
                    artifact.volume_number,
                    artifact.room_stage,
                ),
            )
            self.db.connection.commit()
        return artifact

    def latest(
        self,
        project_id: str,
        kind: str,
        *,
        chapter_number: Optional[int] = None,
        volume_number: Optional[int] = None,
    ) -> Optional[Artifact]:
        sql = """
            SELECT * FROM artifacts
            WHERE project_id = ? AND kind = ?
        """
        params: list[object] = [project_id, kind]
        if chapter_number is not None:
            sql += " AND chapter_number = ?"
            params.append(chapter_number)
        if volume_number is not None:
            sql += " AND volume_number = ?"
            params.append(volume_number)
        sql += " ORDER BY version DESC, created_at DESC LIMIT 1"
        with self.db.lock:
            row = self.db.connection.execute(sql, params).fetchone()
        if row is None:
            return None
        return self._hydrate(row)

    def list_by_project(self, project_id: str) -> List[Artifact]:
        with self.db.lock:
            rows = self.db.connection.execute(
                "SELECT * FROM artifacts WHERE project_id = ? ORDER BY created_at ASC",
                (project_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]


class ChapterRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def get_by_position(self, project_id: str, volume_number: int, chapter_number: int) -> Optional[ChapterRecord]:
        with self.db.lock:
            row = self.db.connection.execute(
                """
                SELECT * FROM chapter_records
                WHERE project_id = ? AND volume_number = ? AND chapter_number = ?
                """,
                (project_id, volume_number, chapter_number),
            ).fetchone()
        if row is None:
            return None
        return ChapterRecord(
            chapter_id=row["chapter_id"],
            project_id=row["project_id"],
            volume_number=row["volume_number"],
            chapter_number=row["chapter_number"],
            title=row["title"],
            status=row["status"],
            brief_artifact_id=row["brief_artifact_id"],
            draft_artifact_id=row["draft_artifact_id"],
            metadata=json.loads(row["metadata_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def save_or_update(
        self,
        project_id: str,
        volume_number: int,
        chapter_number: int,
        title: str,
        status: str,
        brief_artifact_id: Optional[str] = None,
        draft_artifact_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> ChapterRecord:
        now = _now_iso()
        with self.db.lock:
            existing = self.get_by_position(project_id, volume_number, chapter_number)
            merged_metadata = dict(existing.metadata) if existing else {}
            if metadata:
                merged_metadata.update(metadata)

            if existing is None:
                record = ChapterRecord(
                    chapter_id=f"chapter-{uuid.uuid4().hex[:12]}",
                    project_id=project_id,
                    volume_number=volume_number,
                    chapter_number=chapter_number,
                    title=title,
                    status=status,
                    brief_artifact_id=brief_artifact_id,
                    draft_artifact_id=draft_artifact_id,
                    metadata=merged_metadata,
                    created_at=datetime.fromisoformat(now),
                    updated_at=datetime.fromisoformat(now),
                )
                self.db.connection.execute(
                    """
                    INSERT INTO chapter_records(
                        chapter_id, project_id, volume_number, chapter_number, title, status,
                        brief_artifact_id, draft_artifact_id, metadata_json, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record.chapter_id,
                        record.project_id,
                        record.volume_number,
                        record.chapter_number,
                        record.title,
                        record.status,
                        record.brief_artifact_id,
                        record.draft_artifact_id,
                        json.dumps(record.metadata, ensure_ascii=False, sort_keys=True),
                        now,
                        now,
                    ),
                )
                self.db.connection.commit()
                return record

            updated = ChapterRecord(
                chapter_id=existing.chapter_id,
                project_id=existing.project_id,
                volume_number=existing.volume_number,
                chapter_number=existing.chapter_number,
                title=title or existing.title,
                status=status if _chapter_status_rank(status) >= _chapter_status_rank(existing.status) else existing.status,
                brief_artifact_id=brief_artifact_id or existing.brief_artifact_id,
                draft_artifact_id=draft_artifact_id or existing.draft_artifact_id,
                metadata=merged_metadata,
                created_at=existing.created_at,
                updated_at=datetime.fromisoformat(now),
            )
            self.db.connection.execute(
                """
                UPDATE chapter_records
                SET title = ?, status = ?, brief_artifact_id = ?, draft_artifact_id = ?, metadata_json = ?, updated_at = ?
                WHERE chapter_id = ?
                """,
                (
                    updated.title,
                    updated.status,
                    updated.brief_artifact_id,
                    updated.draft_artifact_id,
                    json.dumps(updated.metadata, ensure_ascii=False, sort_keys=True),
                    now,
                    updated.chapter_id,
                ),
            )
            self.db.connection.commit()
            return updated

    def list_by_project(self, project_id: str) -> List[ChapterRecord]:
        with self.db.lock:
            rows = self.db.connection.execute(
                """
                SELECT * FROM chapter_records
                WHERE project_id = ?
                ORDER BY volume_number ASC, chapter_number ASC, created_at ASC
                """,
                (project_id,),
            ).fetchall()
        return [
            ChapterRecord(
                chapter_id=row["chapter_id"],
                project_id=row["project_id"],
                volume_number=row["volume_number"],
                chapter_number=row["chapter_number"],
                title=row["title"],
                status=row["status"],
                brief_artifact_id=row["brief_artifact_id"],
                draft_artifact_id=row["draft_artifact_id"],
                metadata=json.loads(row["metadata_json"]),
                created_at=datetime.fromisoformat(row["created_at"]),
                updated_at=datetime.fromisoformat(row["updated_at"]),
            )
            for row in rows
        ]


class CharacterProfileRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def get_by_name(self, project_id: str, name: str) -> Optional[CharacterProfile]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM character_profiles WHERE project_id = ? AND name = ?",
                (project_id, name),
            ).fetchone()
        if row is None:
            return None
        return CharacterProfile(
            character_id=row["character_id"],
            project_id=row["project_id"],
            name=row["name"],
            role=row["role"],
            summary=row["summary"],
            status=row["status"],
            metadata=json.loads(row["metadata_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def upsert(
        self,
        project_id: str,
        name: str,
        role: str,
        summary: str,
        status: str = "active",
        metadata: Optional[dict] = None,
    ) -> CharacterProfile:
        now = _now_iso()
        with self.db.lock:
            existing = self.get_by_name(project_id, name)
            merged_metadata = dict(existing.metadata) if existing else {}
            if metadata:
                merged_metadata.update(metadata)

            if existing is None:
                record = CharacterProfile(
                    character_id=f"character-{uuid.uuid4().hex[:12]}",
                    project_id=project_id,
                    name=name,
                    role=role,
                    summary=summary,
                    status=status,
                    metadata=merged_metadata,
                    created_at=datetime.fromisoformat(now),
                    updated_at=datetime.fromisoformat(now),
                )
                self.db.connection.execute(
                    """
                    INSERT INTO character_profiles(
                        character_id, project_id, name, role, summary, status, metadata_json, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record.character_id,
                        record.project_id,
                        record.name,
                        record.role,
                        record.summary,
                        record.status,
                        json.dumps(record.metadata, ensure_ascii=False, sort_keys=True),
                        now,
                        now,
                    ),
                )
                self.db.connection.commit()
                return record

            updated = CharacterProfile(
                character_id=existing.character_id,
                project_id=existing.project_id,
                name=existing.name,
                role=role or existing.role,
                summary=summary or existing.summary,
                status=status or existing.status,
                metadata=merged_metadata,
                created_at=existing.created_at,
                updated_at=datetime.fromisoformat(now),
            )
            self.db.connection.execute(
                """
                UPDATE character_profiles
                SET role = ?, summary = ?, status = ?, metadata_json = ?, updated_at = ?
                WHERE character_id = ?
                """,
                (
                    updated.role,
                    updated.summary,
                    updated.status,
                    json.dumps(updated.metadata, ensure_ascii=False, sort_keys=True),
                    now,
                    updated.character_id,
                ),
            )
            self.db.connection.commit()
            return updated

    def list_by_project(self, project_id: str) -> List[CharacterProfile]:
        with self.db.lock:
            rows = self.db.connection.execute(
                "SELECT * FROM character_profiles WHERE project_id = ? ORDER BY created_at ASC",
                (project_id,),
            ).fetchall()
        return [
            CharacterProfile(
                character_id=row["character_id"],
                project_id=row["project_id"],
                name=row["name"],
                role=row["role"],
                summary=row["summary"],
                status=row["status"],
                metadata=json.loads(row["metadata_json"]),
                created_at=datetime.fromisoformat(row["created_at"]),
                updated_at=datetime.fromisoformat(row["updated_at"]),
            )
            for row in rows
        ]


class ForeshadowRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def get(self, foreshadow_id: str) -> Optional[ForeshadowEntry]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM foreshadow_entries WHERE foreshadow_id = ?",
                (foreshadow_id,),
            ).fetchone()
        if row is None:
            return None
        return ForeshadowEntry(
            foreshadow_id=row["foreshadow_id"],
            project_id=row["project_id"],
            title=row["title"],
            setup=row["setup"],
            payoff_target=row["payoff_target"],
            status=row["status"],
            source_chapter_id=row["source_chapter_id"],
            metadata=json.loads(row["metadata_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def create(
        self,
        project_id: str,
        title: str,
        setup: str,
        payoff_target: str,
        status: str = "open",
        source_chapter_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> ForeshadowEntry:
        now = _now_iso()
        entry = ForeshadowEntry(
            foreshadow_id=f"foreshadow-{uuid.uuid4().hex[:12]}",
            project_id=project_id,
            title=title,
            setup=setup,
            payoff_target=payoff_target,
            status=status,
            source_chapter_id=source_chapter_id,
            metadata=metadata or {},
            created_at=datetime.fromisoformat(now),
            updated_at=datetime.fromisoformat(now),
        )
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO foreshadow_entries(
                    foreshadow_id, project_id, title, setup, payoff_target, status,
                    source_chapter_id, metadata_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.foreshadow_id,
                    entry.project_id,
                    entry.title,
                    entry.setup,
                    entry.payoff_target,
                    entry.status,
                    entry.source_chapter_id,
                    json.dumps(entry.metadata, ensure_ascii=False, sort_keys=True),
                    now,
                    now,
                ),
            )
            self.db.connection.commit()
        return entry

    def update_status(
        self,
        foreshadow_id: str,
        status: str,
        source_chapter_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> Optional[ForeshadowEntry]:
        now = _now_iso()
        with self.db.lock:
            existing = self.get(foreshadow_id)
            if existing is None:
                return None
            merged_metadata = dict(existing.metadata)
            if metadata:
                merged_metadata.update(metadata)
            updated = ForeshadowEntry(
                foreshadow_id=existing.foreshadow_id,
                project_id=existing.project_id,
                title=existing.title,
                setup=existing.setup,
                payoff_target=existing.payoff_target,
                status=status,
                source_chapter_id=source_chapter_id or existing.source_chapter_id,
                metadata=merged_metadata,
                created_at=existing.created_at,
                updated_at=datetime.fromisoformat(now),
            )
            self.db.connection.execute(
                """
                UPDATE foreshadow_entries
                SET status = ?, source_chapter_id = ?, metadata_json = ?, updated_at = ?
                WHERE foreshadow_id = ?
                """,
                (
                    updated.status,
                    updated.source_chapter_id,
                    json.dumps(updated.metadata, ensure_ascii=False, sort_keys=True),
                    now,
                    updated.foreshadow_id,
                ),
            )
            self.db.connection.commit()
            return updated

    def list_by_project(self, project_id: str, status: Optional[str] = None) -> List[ForeshadowEntry]:
        sql = "SELECT * FROM foreshadow_entries WHERE project_id = ?"
        params: list[object] = [project_id]
        if status:
            sql += " AND status = ?"
            params.append(status)
        sql += " ORDER BY created_at ASC"
        with self.db.lock:
            rows = self.db.connection.execute(sql, params).fetchall()
        return [
            ForeshadowEntry(
                foreshadow_id=row["foreshadow_id"],
                project_id=row["project_id"],
                title=row["title"],
                setup=row["setup"],
                payoff_target=row["payoff_target"],
                status=row["status"],
                source_chapter_id=row["source_chapter_id"],
                metadata=json.loads(row["metadata_json"]),
                created_at=datetime.fromisoformat(row["created_at"]),
                updated_at=datetime.fromisoformat(row["updated_at"]),
            )
            for row in rows
        ]


class AgentProfileRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> AgentProfile:
        return AgentProfile(
            agent_id=row["agent_id"],
            project_id=row["project_id"],
            name=row["name"],
            label=row["label"],
            description=row["description"],
            kind=row["kind"],
            source=row["source"],
            status=row["status"],
            system_prompt=row["system_prompt"],
            metadata=json.loads(row["metadata_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def create(
        self,
        project_id: str,
        name: str,
        label: str,
        description: str,
        kind: str,
        source: str,
        status: str = "active",
        system_prompt: Optional[str] = None,
        metadata: Optional[dict] = None,
        agent_id: Optional[str] = None,
    ) -> AgentProfile:
        now = _now_iso()
        profile = AgentProfile(
            agent_id=agent_id or f"agent-{uuid.uuid4().hex[:12]}",
            project_id=project_id,
            name=name,
            label=label,
            description=description,
            kind=kind,
            source=source,
            status=status,
            system_prompt=system_prompt,
            metadata=metadata or {},
            created_at=datetime.fromisoformat(now),
            updated_at=datetime.fromisoformat(now),
        )
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO agent_profiles(
                    agent_id, project_id, name, label, description, kind, source,
                    status, system_prompt, metadata_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    profile.agent_id,
                    profile.project_id,
                    profile.name,
                    profile.label,
                    profile.description,
                    profile.kind,
                    profile.source,
                    profile.status,
                    profile.system_prompt,
                    json.dumps(profile.metadata, ensure_ascii=False, sort_keys=True),
                    now,
                    now,
                ),
            )
            self.db.connection.commit()
        return profile

    def get(self, agent_id: str) -> Optional[AgentProfile]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM agent_profiles WHERE agent_id = ?",
                (agent_id,),
            ).fetchone()
        if row is None:
            return None
        return self._hydrate(row)

    def get_by_project_name(self, project_id: str, name: str) -> Optional[AgentProfile]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM agent_profiles WHERE project_id = ? AND name = ?",
                (project_id, name),
            ).fetchone()
        if row is None:
            return None
        return self._hydrate(row)

    def list_by_project(self, project_id: str) -> List[AgentProfile]:
        with self.db.lock:
            rows = self.db.connection.execute(
                "SELECT * FROM agent_profiles WHERE project_id = ? ORDER BY created_at ASC",
                (project_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]

    def update(
        self,
        agent_id: str,
        *,
        label: Optional[str] = None,
        description: Optional[str] = None,
        kind: Optional[str] = None,
        source: Optional[str] = None,
        status: Optional[str] = None,
        system_prompt: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> Optional[AgentProfile]:
        existing = self.get(agent_id)
        if existing is None:
            return None

        now = _now_iso()
        merged_metadata = dict(existing.metadata)
        if metadata:
            merged_metadata.update(metadata)

        with self.db.lock:
            self.db.connection.execute(
                """
                UPDATE agent_profiles
                SET label = ?, description = ?, kind = ?, source = ?, status = ?, system_prompt = ?, metadata_json = ?, updated_at = ?
                WHERE agent_id = ?
                """,
                (
                    label if label is not None else existing.label,
                    description if description is not None else existing.description,
                    kind if kind is not None else existing.kind,
                    source if source is not None else existing.source,
                    status if status is not None else existing.status,
                    system_prompt if system_prompt is not None else existing.system_prompt,
                    json.dumps(merged_metadata, ensure_ascii=False, sort_keys=True),
                    now,
                    agent_id,
                ),
            )
            self.db.connection.commit()
        return self.get(agent_id)


class AgentEvaluationRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> AgentEvaluation:
        return AgentEvaluation(
            evaluation_id=row["evaluation_id"],
            project_id=row["project_id"],
            agent_id=row["agent_id"],
            evaluator_agent_id=row["evaluator_agent_id"],
            score=row["score"],
            strengths=row["strengths"],
            weaknesses=row["weaknesses"],
            recommendations=row["recommendations"],
            metadata=json.loads(row["metadata_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def create(
        self,
        project_id: str,
        agent_id: str,
        score: int,
        strengths: str,
        weaknesses: str,
        recommendations: str,
        evaluator_agent_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> AgentEvaluation:
        now = _now_iso()
        evaluation = AgentEvaluation(
            evaluation_id=f"evaluation-{uuid.uuid4().hex[:12]}",
            project_id=project_id,
            agent_id=agent_id,
            evaluator_agent_id=evaluator_agent_id,
            score=score,
            strengths=strengths,
            weaknesses=weaknesses,
            recommendations=recommendations,
            metadata=metadata or {},
            created_at=datetime.fromisoformat(now),
        )
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO agent_evaluations(
                    evaluation_id, project_id, agent_id, evaluator_agent_id, score,
                    strengths, weaknesses, recommendations, metadata_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    evaluation.evaluation_id,
                    evaluation.project_id,
                    evaluation.agent_id,
                    evaluation.evaluator_agent_id,
                    evaluation.score,
                    evaluation.strengths,
                    evaluation.weaknesses,
                    evaluation.recommendations,
                    json.dumps(evaluation.metadata, ensure_ascii=False, sort_keys=True),
                    now,
                ),
            )
            self.db.connection.commit()
        return evaluation

    def list_by_agent(self, project_id: str, agent_id: str, limit: int = 20) -> List[AgentEvaluation]:
        with self.db.lock:
            rows = self.db.connection.execute(
                """
                SELECT * FROM agent_evaluations
                WHERE project_id = ? AND agent_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (project_id, agent_id, limit),
            ).fetchall()
        return [self._hydrate(row) for row in rows]

    def latest_for_agent(self, project_id: str, agent_id: str) -> Optional[AgentEvaluation]:
        rows = self.list_by_agent(project_id, agent_id, limit=1)
        return rows[0] if rows else None


class RoomRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> Room:
        return Room(
            room_id=row["room_id"],
            project_id=row["project_id"],
            stage=row["stage"],
            title=row["title"],
            description=row["description"],
            owner_agent_id=row["owner_agent_id"],
            status=row["status"],
            sort_order=int(row["sort_order"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def _next_sort_order(self, project_id: str) -> int:
        row = self.db.connection.execute(
            "SELECT COALESCE(MAX(sort_order), 0) AS max_sort_order FROM rooms WHERE project_id = ?",
            (project_id,),
        ).fetchone()
        max_sort_order = int(row["max_sort_order"]) if row is not None and row["max_sort_order"] is not None else 0
        return max_sort_order + 10

    def create(
        self,
        project_id: str,
        stage: str,
        title: str,
        description: str,
        owner_agent_id: str,
        status: str = "active",
        sort_order: Optional[int] = None,
    ) -> Room:
        now = _now_iso()
        with self.db.lock:
            resolved_sort_order = int(sort_order) if sort_order is not None else self._next_sort_order(project_id)
            room = Room(
                room_id=f"room-{uuid.uuid4().hex[:12]}",
                project_id=project_id,
                stage=stage,
                title=title,
                description=description,
                owner_agent_id=owner_agent_id,
                status=status,
                sort_order=resolved_sort_order,
                created_at=datetime.fromisoformat(now),
                updated_at=datetime.fromisoformat(now),
            )
            self.db.connection.execute(
                """
                INSERT INTO rooms(
                    room_id, project_id, stage, title, description, owner_agent_id, status, sort_order, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    room.room_id,
                    room.project_id,
                    room.stage,
                    room.title,
                    room.description,
                    room.owner_agent_id,
                    room.status,
                    room.sort_order,
                    now,
                    now,
                ),
            )
            self.db.connection.commit()
        return room

    def list_by_project(self, project_id: str) -> List[Room]:
        with self.db.lock:
            rows = self.db.connection.execute(
                "SELECT * FROM rooms WHERE project_id = ? ORDER BY sort_order ASC, created_at ASC",
                (project_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]

    def get_by_stage(self, project_id: str, stage: str) -> Optional[Room]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM rooms WHERE project_id = ? AND stage = ? ORDER BY sort_order ASC, created_at ASC LIMIT 1",
                (project_id, stage),
            ).fetchone()
        if row is None:
            return None
        return self._hydrate(row)

    def reorder(self, project_id: str, ordered_room_ids: list[str]) -> List[Room]:
        with self.db.lock:
            rows = self.db.connection.execute(
                "SELECT room_id FROM rooms WHERE project_id = ? ORDER BY sort_order ASC, created_at ASC",
                (project_id,),
            ).fetchall()
            existing_ids = [str(row["room_id"]) for row in rows]
            if not existing_ids:
                return []

            seen: set[str] = set()
            normalized_ids = [room_id for room_id in ordered_room_ids if room_id in existing_ids and room_id not in seen and not seen.add(room_id)]
            normalized_ids.extend(room_id for room_id in existing_ids if room_id not in seen)

            for index, room_id in enumerate(normalized_ids, start=1):
                self.db.connection.execute(
                    "UPDATE rooms SET sort_order = ?, updated_at = ? WHERE room_id = ?",
                    (index * 100, _now_iso(), room_id),
                )
            self.db.connection.commit()
        return self.list_by_project(project_id)


class RoomMemberRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def has_member(self, room_id: str, agent_id: str) -> bool:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT 1 FROM room_members WHERE room_id = ? AND agent_id = ? LIMIT 1",
                (room_id, agent_id),
            ).fetchone()
        return row is not None

    def add_member(self, room_id: str, agent_id: str, role: str = "member") -> RoomMember:
        joined_at = _now_iso()
        member = RoomMember(
            room_id=room_id,
            agent_id=agent_id,
            role=role,
            joined_at=datetime.fromisoformat(joined_at),
        )
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT OR IGNORE INTO room_members(room_id, agent_id, role, joined_at)
                VALUES (?, ?, ?, ?)
                """,
                (room_id, agent_id, role, joined_at),
            )
            self.db.connection.commit()
        return member

    def list_members(self, room_id: str) -> List[RoomMember]:
        with self.db.lock:
            rows = self.db.connection.execute(
                "SELECT * FROM room_members WHERE room_id = ? ORDER BY joined_at ASC",
                (room_id,),
            ).fetchall()
        return [
            RoomMember(
                room_id=row["room_id"],
                agent_id=row["agent_id"],
                role=row["role"],
                joined_at=datetime.fromisoformat(row["joined_at"]),
            )
            for row in rows
        ]


class AcceptanceItemRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> AcceptanceItem:
        return AcceptanceItem(
            item_id=row["item_id"],
            project_id=row["project_id"],
            room_stage=row["room_stage"],
            source_type=row["source_type"],
            source_key=row["source_key"],
            title=row["title"],
            supplemental_content=row["supplemental_content"],
            expected_result=row["expected_result"],
            discussion_direction=row["discussion_direction"],
            acceptance_criteria=json.loads(row["acceptance_criteria_json"]),
            status=row["status"],
            sort_order=int(row["sort_order"]),
            has_history=bool(row["has_history"]),
            latest_result_id=row["latest_result_id"],
            evaluation_result=json.loads(row["evaluation_result_json"]) if row["evaluation_result_json"] else None,
            last_revision_reason=row["last_revision_reason"],
            revision_history=json.loads(row["revision_history_json"]) if row["revision_history_json"] else [],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def _next_sort_order(self, project_id: str, room_stage: str) -> int:
        row = self.db.connection.execute(
            """
            SELECT COALESCE(MAX(sort_order), 0) AS max_sort_order
            FROM acceptance_items
            WHERE project_id = ? AND room_stage = ?
            """,
            (project_id, room_stage),
        ).fetchone()
        max_sort_order = int(row["max_sort_order"]) if row is not None and row["max_sort_order"] is not None else 0
        return max_sort_order + 10

    def create(
        self,
        *,
        project_id: str,
        room_stage: str,
        source_type: str,
        source_key: str,
        title: str,
        supplemental_content: str = "",
        expected_result: str = "",
        discussion_direction: str = "",
        acceptance_criteria: Optional[list[Any]] = None,
        status: str = "pending",
        sort_order: Optional[int] = None,
        has_history: bool = False,
        latest_result_id: Optional[str] = None,
    ) -> AcceptanceItem:
        now = _now_iso()
        with self.db.lock:
            resolved_sort_order = int(sort_order) if sort_order is not None else self._next_sort_order(project_id, room_stage)
            item = AcceptanceItem(
                item_id=f"acc-{uuid.uuid4().hex[:12]}",
                project_id=project_id,
                room_stage=room_stage,
                source_type=source_type,
                source_key=source_key,
                title=title,
                supplemental_content=supplemental_content,
                expected_result=expected_result,
                discussion_direction=discussion_direction,
                acceptance_criteria=list(acceptance_criteria or []),
                status=status,
                sort_order=resolved_sort_order,
                has_history=has_history,
                latest_result_id=latest_result_id,
                created_at=datetime.fromisoformat(now),
                updated_at=datetime.fromisoformat(now),
            )
            self.db.connection.execute(
                """
                INSERT INTO acceptance_items(
                    item_id, project_id, room_stage, source_type, source_key, title,
                    supplemental_content, expected_result, discussion_direction,
                    acceptance_criteria_json, status, sort_order, has_history,
                    latest_result_id, evaluation_result_json, last_revision_reason,
                    revision_history_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.item_id,
                    item.project_id,
                    item.room_stage,
                    item.source_type,
                    item.source_key,
                    item.title,
                    item.supplemental_content,
                    item.expected_result,
                    item.discussion_direction,
                    json.dumps(item.acceptance_criteria, ensure_ascii=False, sort_keys=True),
                    item.status,
                    item.sort_order,
                    1 if item.has_history else 0,
                    item.latest_result_id,
                    json.dumps(item.evaluation_result) if item.evaluation_result else None,
                    item.last_revision_reason,
                    json.dumps(item.revision_history) if item.revision_history else "[]",
                    now,
                    now,
                ),
            )
            self.db.connection.commit()
        return item

    def get(self, item_id: str) -> Optional[AcceptanceItem]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM acceptance_items WHERE item_id = ?",
                (item_id,),
            ).fetchone()
        return self._hydrate(row) if row is not None else None

    def get_by_source(
        self,
        *,
        project_id: str,
        room_stage: str,
        source_type: str,
        source_key: str,
    ) -> Optional[AcceptanceItem]:
        with self.db.lock:
            row = self.db.connection.execute(
                """
                SELECT * FROM acceptance_items
                WHERE project_id = ? AND room_stage = ? AND source_type = ? AND source_key = ?
                LIMIT 1
                """,
                (project_id, room_stage, source_type, source_key),
            ).fetchone()
        return self._hydrate(row) if row is not None else None

    def list_by_project(self, project_id: str, include_archived: bool = True) -> List[AcceptanceItem]:
        query = "SELECT * FROM acceptance_items WHERE project_id = ?"
        params: list[Any] = [project_id]
        if not include_archived:
            query += " AND status != ?"
            params.append("archived")
        query += " ORDER BY room_stage ASC, sort_order ASC, created_at ASC"
        with self.db.lock:
            rows = self.db.connection.execute(query, tuple(params)).fetchall()
        return [self._hydrate(row) for row in rows]

    def list_by_room(self, project_id: str, room_stage: str, include_archived: bool = True) -> List[AcceptanceItem]:
        query = "SELECT * FROM acceptance_items WHERE project_id = ? AND room_stage = ?"
        params: list[Any] = [project_id, room_stage]
        if not include_archived:
            query += " AND status != ?"
            params.append("archived")
        query += " ORDER BY sort_order ASC, created_at ASC"
        with self.db.lock:
            rows = self.db.connection.execute(query, tuple(params)).fetchall()
        return [self._hydrate(row) for row in rows]

    def update(self, item_id: str, **changes: Any) -> Optional[AcceptanceItem]:
        field_map = {
            "title": "title",
            "supplemental_content": "supplemental_content",
            "expected_result": "expected_result",
            "discussion_direction": "discussion_direction",
            "acceptance_criteria": "acceptance_criteria_json",
            "status": "status",
            "sort_order": "sort_order",
            "has_history": "has_history",
            "latest_result_id": "latest_result_id",
            "source_key": "source_key",
            "evaluation_result": "evaluation_result_json",
            "last_revision_reason": "last_revision_reason",
            "revision_history": "revision_history_json",
        }
        updates: list[str] = []
        values: list[Any] = []
        for key, column in field_map.items():
            if key not in changes:
                continue
            value = changes[key]
            if key == "acceptance_criteria":
                value = json.dumps(list(value or []), ensure_ascii=False, sort_keys=True)
            elif key == "evaluation_result":
                value = json.dumps(value) if value else None
            elif key == "revision_history":
                value = json.dumps(list(value or []), ensure_ascii=False, sort_keys=True)
            elif key == "has_history":
                value = 1 if value else 0
            updates.append(f"{column} = ?")
            values.append(value)
        if not updates:
            return self.get(item_id)
        now = _now_iso()
        updates.append("updated_at = ?")
        values.append(now)
        values.append(item_id)
        with self.db.lock:
            self.db.connection.execute(
                f"UPDATE acceptance_items SET {', '.join(updates)} WHERE item_id = ?",
                tuple(values),
            )
            self.db.connection.commit()
        return self.get(item_id)

    def reorder(self, project_id: str, room_stage: str, ordered_item_ids: list[str]) -> List[AcceptanceItem]:
        with self.db.lock:
            rows = self.db.connection.execute(
                """
                SELECT item_id
                FROM acceptance_items
                WHERE project_id = ? AND room_stage = ? AND status != 'archived'
                ORDER BY sort_order ASC, created_at ASC
                """,
                (project_id, room_stage),
            ).fetchall()
            existing_ids = [str(row["item_id"]) for row in rows]
            seen: set[str] = set()
            normalized_ids = [item_id for item_id in ordered_item_ids if item_id in existing_ids and item_id not in seen and not seen.add(item_id)]
            normalized_ids.extend(item_id for item_id in existing_ids if item_id not in seen)
            now = _now_iso()
            for index, item_id in enumerate(normalized_ids, start=1):
                self.db.connection.execute(
                    "UPDATE acceptance_items SET sort_order = ?, updated_at = ? WHERE item_id = ?",
                    (index * 10, now, item_id),
                )
            self.db.connection.commit()
        return self.list_by_room(project_id, room_stage, include_archived=True)

    def delete(self, item_id: str) -> bool:
        with self.db.lock:
            cursor = self.db.connection.execute("DELETE FROM acceptance_items WHERE item_id = ?", (item_id,))
            self.db.connection.commit()
        return cursor.rowcount > 0


class AcceptanceItemResultRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> AcceptanceItemResult:
        review_passed_raw = row["review_passed"]
        review_passed = None if review_passed_raw is None else bool(review_passed_raw)
        return AcceptanceItemResult(
            result_id=row["result_id"],
            item_id=row["item_id"],
            result_type=row["result_type"],
            title=row["title"],
            summary=row["summary"],
            content=row["content"],
            linked_canon_id=row["linked_canon_id"],
            linked_artifact_id=row["linked_artifact_id"],
            linked_chapter_id=row["linked_chapter_id"],
            source_chain_id=row["source_chain_id"],
            source_packet_id=row["source_packet_id"],
            review_score=int(row["review_score"]) if row["review_score"] is not None else None,
            review_passed=review_passed,
            review_reason=row["review_reason"],
            review_gaps=json.loads(row["review_gaps_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def create(
        self,
        *,
        item_id: str,
        result_type: str,
        title: str,
        summary: str,
        content: str,
        linked_canon_id: Optional[str] = None,
        linked_artifact_id: Optional[str] = None,
        linked_chapter_id: Optional[str] = None,
        source_chain_id: Optional[str] = None,
        source_packet_id: Optional[str] = None,
        review_score: Optional[int] = None,
        review_passed: Optional[bool] = None,
        review_reason: Optional[str] = None,
        review_gaps: Optional[list[Any]] = None,
    ) -> AcceptanceItemResult:
        now = _now_iso()
        result = AcceptanceItemResult(
            result_id=f"acr-{uuid.uuid4().hex[:12]}",
            item_id=item_id,
            result_type=result_type,
            title=title,
            summary=summary,
            content=content,
            linked_canon_id=linked_canon_id,
            linked_artifact_id=linked_artifact_id,
            linked_chapter_id=linked_chapter_id,
            source_chain_id=source_chain_id,
            source_packet_id=source_packet_id,
            review_score=review_score,
            review_passed=review_passed,
            review_reason=review_reason,
            review_gaps=list(review_gaps or []),
            created_at=datetime.fromisoformat(now),
        )
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO acceptance_item_results(
                    result_id, item_id, result_type, title, summary, content,
                    linked_canon_id, linked_artifact_id, linked_chapter_id,
                    source_chain_id, source_packet_id,
                    review_score, review_passed, review_reason, review_gaps_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.result_id,
                    result.item_id,
                    result.result_type,
                    result.title,
                    result.summary,
                    result.content,
                    result.linked_canon_id,
                    result.linked_artifact_id,
                    result.linked_chapter_id,
                    result.source_chain_id,
                    result.source_packet_id,
                    result.review_score,
                    None if result.review_passed is None else (1 if result.review_passed else 0),
                    result.review_reason,
                    json.dumps(result.review_gaps, ensure_ascii=False, sort_keys=True),
                    now,
                ),
            )
            self.db.connection.commit()
        return result

    def get(self, result_id: str) -> Optional[AcceptanceItemResult]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM acceptance_item_results WHERE result_id = ?",
                (result_id,),
            ).fetchone()
        return self._hydrate(row) if row is not None else None

    def list_by_item(self, item_id: str) -> List[AcceptanceItemResult]:
        with self.db.lock:
            rows = self.db.connection.execute(
                "SELECT * FROM acceptance_item_results WHERE item_id = ? ORDER BY created_at DESC",
                (item_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]

    def update_review(
        self,
        result_id: str,
        *,
        review_score: Optional[int],
        review_passed: Optional[bool],
        review_reason: Optional[str],
        review_gaps: Optional[list[Any]] = None,
    ) -> Optional[AcceptanceItemResult]:
        with self.db.lock:
            self.db.connection.execute(
                """
                UPDATE acceptance_item_results
                SET review_score = ?, review_passed = ?, review_reason = ?, review_gaps_json = ?
                WHERE result_id = ?
                """,
                (
                    review_score,
                    None if review_passed is None else (1 if review_passed else 0),
                    review_reason,
                    json.dumps(list(review_gaps or []), ensure_ascii=False, sort_keys=True),
                    result_id,
                ),
            )
            self.db.connection.commit()
        return self.get(result_id)


class WorkflowStateRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def get(self, project_id: str) -> Optional[WorkflowStateRecord]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM workflow_states WHERE project_id = ?",
                (project_id,),
            ).fetchone()
        if row is None:
            return None
        return WorkflowStateRecord(
            project_id=row["project_id"],
            current_stage=row["current_stage"],
            active_room_stage=row["active_room_stage"],
            status=row["status"],
            metadata=json.loads(row["metadata_json"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def upsert(
        self,
        project_id: str,
        current_stage: str,
        active_room_stage: str,
        status: str = "active",
        metadata: Optional[dict] = None,
    ) -> WorkflowStateRecord:
        now = _now_iso()
        existing = self.get(project_id)
        merged_metadata = dict(existing.metadata) if existing else {}
        if metadata:
            merged_metadata.update(metadata)
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO workflow_states(project_id, current_stage, active_room_stage, status, metadata_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    current_stage = excluded.current_stage,
                    active_room_stage = excluded.active_room_stage,
                    status = excluded.status,
                    metadata_json = excluded.metadata_json,
                    updated_at = excluded.updated_at
                """,
                (
                    project_id,
                    current_stage,
                    active_room_stage,
                    status,
                    json.dumps(merged_metadata, ensure_ascii=False, sort_keys=True),
                    now,
                ),
            )
            self.db.connection.commit()
        return self.get(project_id) or WorkflowStateRecord(
            project_id=project_id,
            current_stage=current_stage,
            active_room_stage=active_room_stage,
            status=status,
            metadata=merged_metadata,
            updated_at=datetime.fromisoformat(now),
        )


class RollbackRequestRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> RollbackRequest:
        return RollbackRequest(
            rollback_id=row["rollback_id"],
            project_id=row["project_id"],
            source_room_stage=row["source_room_stage"],
            target_room_stage=row["target_room_stage"],
            severity=row["severity"],
            reason=row["reason"],
            expected_fix=row["expected_fix"],
            status=row["status"],
            source_acceptance_item_id=row["source_acceptance_item_id"],
            target_acceptance_item_id=row["target_acceptance_item_id"],
            source_chain_id=row["source_chain_id"],
            source_packet_id=row["source_packet_id"],
            resolution_note=row["resolution_note"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            resolved_at=datetime.fromisoformat(row["resolved_at"]) if row["resolved_at"] else None,
        )

    def create(
        self,
        *,
        project_id: str,
        source_room_stage: str,
        target_room_stage: str,
        severity: str,
        reason: str,
        expected_fix: str = "",
        status: str = "open",
        source_acceptance_item_id: Optional[str] = None,
        target_acceptance_item_id: Optional[str] = None,
        source_chain_id: Optional[str] = None,
        source_packet_id: Optional[str] = None,
        resolution_note: Optional[str] = None,
        resolved_at: Optional[str] = None,
    ) -> RollbackRequest:
        now = _now_iso()
        request = RollbackRequest(
            rollback_id=f"rollback-{uuid.uuid4().hex[:12]}",
            project_id=project_id,
            source_room_stage=source_room_stage,
            target_room_stage=target_room_stage,
            severity=severity,
            reason=reason,
            expected_fix=expected_fix,
            status=status,
            source_acceptance_item_id=source_acceptance_item_id,
            target_acceptance_item_id=target_acceptance_item_id,
            source_chain_id=source_chain_id,
            source_packet_id=source_packet_id,
            resolution_note=resolution_note,
            created_at=datetime.fromisoformat(now),
            updated_at=datetime.fromisoformat(now),
            resolved_at=datetime.fromisoformat(resolved_at) if resolved_at else None,
        )
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO rollback_requests(
                    rollback_id, project_id, source_room_stage, target_room_stage,
                    severity, reason, expected_fix, status,
                    source_acceptance_item_id, target_acceptance_item_id,
                    source_chain_id, source_packet_id, resolution_note,
                    created_at, updated_at, resolved_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    request.rollback_id,
                    request.project_id,
                    request.source_room_stage,
                    request.target_room_stage,
                    request.severity,
                    request.reason,
                    request.expected_fix,
                    request.status,
                    request.source_acceptance_item_id,
                    request.target_acceptance_item_id,
                    request.source_chain_id,
                    request.source_packet_id,
                    request.resolution_note,
                    now,
                    now,
                    resolved_at,
                ),
            )
            self.db.connection.commit()
        return request

    def get(self, rollback_id: str) -> Optional[RollbackRequest]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM rollback_requests WHERE rollback_id = ?",
                (rollback_id,),
            ).fetchone()
        return self._hydrate(row) if row is not None else None

    def list_by_project(
        self,
        project_id: str,
        *,
        include_archived: bool = True,
    ) -> List[RollbackRequest]:
        query = "SELECT * FROM rollback_requests WHERE project_id = ?"
        params: list[Any] = [project_id]
        if not include_archived:
            query += " AND status != ?"
            params.append("archived")
        query += " ORDER BY created_at DESC"
        with self.db.lock:
            rows = self.db.connection.execute(query, tuple(params)).fetchall()
        return [self._hydrate(row) for row in rows]

    def update(self, rollback_id: str, **changes: Any) -> Optional[RollbackRequest]:
        field_map = {
            "target_acceptance_item_id": "target_acceptance_item_id",
            "status": "status",
            "resolution_note": "resolution_note",
            "resolved_at": "resolved_at",
            "expected_fix": "expected_fix",
            "reason": "reason",
        }
        updates: list[str] = []
        values: list[Any] = []
        for key, column in field_map.items():
            if key not in changes:
                continue
            updates.append(f"{column} = ?")
            values.append(changes[key])
        if not updates:
            return self.get(rollback_id)
        now = _now_iso()
        updates.append("updated_at = ?")
        values.append(now)
        values.append(rollback_id)
        with self.db.lock:
            self.db.connection.execute(
                f"UPDATE rollback_requests SET {', '.join(updates)} WHERE rollback_id = ?",
                tuple(values),
            )
            self.db.connection.commit()
        return self.get(rollback_id)

    def list_open_by_target_acceptance_item(self, target_acceptance_item_id: str) -> List[RollbackRequest]:
        with self.db.lock:
            rows = self.db.connection.execute(
                """
                SELECT * FROM rollback_requests
                WHERE target_acceptance_item_id = ? AND status = 'open'
                ORDER BY created_at ASC
                """,
                (target_acceptance_item_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]


class RoomThreadRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> RoomThread:
        return RoomThread(
            room_id=row["room_id"],
            project_id=row["project_id"],
            stage=row["stage"],
            current_chain_id=row["current_chain_id"],
            previous_chain_id=row["previous_chain_id"],
            metadata=json.loads(row["metadata_json"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def get(self, room_id: str) -> Optional[RoomThread]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM room_threads WHERE room_id = ?",
                (room_id,),
            ).fetchone()
        if row is None:
            return None
        return self._hydrate(row)

    def get_by_project_stage(self, project_id: str, stage: str) -> Optional[RoomThread]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM room_threads WHERE project_id = ? AND stage = ?",
                (project_id, stage),
            ).fetchone()
        if row is None:
            return None
        return self._hydrate(row)

    def upsert(
        self,
        room_id: str,
        project_id: str,
        stage: str,
        current_chain_id: str,
        previous_chain_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> RoomThread:
        now = _now_iso()
        existing = self.get(room_id)
        merged_metadata = dict(existing.metadata) if existing else {}
        if metadata:
            merged_metadata.update(metadata)
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO room_threads(room_id, project_id, stage, current_chain_id, previous_chain_id, metadata_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(room_id) DO UPDATE SET
                    project_id = excluded.project_id,
                    stage = excluded.stage,
                    current_chain_id = excluded.current_chain_id,
                    previous_chain_id = excluded.previous_chain_id,
                    metadata_json = excluded.metadata_json,
                    updated_at = excluded.updated_at
                """,
                (
                    room_id,
                    project_id,
                    stage,
                    current_chain_id,
                    previous_chain_id,
                    json.dumps(merged_metadata, ensure_ascii=False, sort_keys=True),
                    now,
                ),
            )
            self.db.connection.commit()
        return self.get(room_id) or RoomThread(
            room_id=room_id,
            project_id=project_id,
            stage=stage,
            current_chain_id=current_chain_id,
            previous_chain_id=previous_chain_id,
            metadata=merged_metadata,
            updated_at=datetime.fromisoformat(now),
        )


class ChannelPostRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> ChannelPost:
        return ChannelPost(
            post_id=row["post_id"],
            project_id=row["project_id"],
            room_id=row["room_id"],
            room_stage=row["room_stage"],
            domain=row["domain"],
            title=row["title"],
            proposer_name=row["proposer_name"],
            motivation=row["motivation"],
            impact_scope=row["impact_scope"],
            alternatives=row["alternatives"],
            risks=row["risks"],
            existing_coverage=row["existing_coverage"],
            status=row["status"],
            acceptance_item_id=row["acceptance_item_id"],
            published_material_id=row["published_material_id"],
            parent_post_id=row["parent_post_id"],
            relation_type=row["relation_type"],
            source_material_id=row["source_material_id"],
            current_chain_id=row["current_chain_id"],
            previous_chain_id=row["previous_chain_id"],
            metadata=json.loads(row["metadata_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def create(
        self,
        *,
        project_id: str,
        room_id: str,
        room_stage: str,
        domain: str,
        title: str,
        proposer_name: str,
        motivation: str = "",
        impact_scope: str = "",
        alternatives: str = "",
        risks: str = "",
        existing_coverage: str = "",
        status: str = "proposed",
        acceptance_item_id: Optional[str] = None,
        published_material_id: Optional[str] = None,
        parent_post_id: Optional[str] = None,
        relation_type: str = "post",
        source_material_id: Optional[str] = None,
        current_chain_id: str = "",
        previous_chain_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> ChannelPost:
        now = _now_iso()
        post = ChannelPost(
            post_id=f"post-{uuid.uuid4().hex[:12]}",
            project_id=project_id,
            room_id=room_id,
            room_stage=room_stage,
            domain=domain,
            title=title,
            proposer_name=proposer_name,
            motivation=motivation,
            impact_scope=impact_scope,
            alternatives=alternatives,
            risks=risks,
            existing_coverage=existing_coverage,
            status=status,
            acceptance_item_id=acceptance_item_id,
            published_material_id=published_material_id,
            parent_post_id=parent_post_id,
            relation_type=relation_type,
            source_material_id=source_material_id,
            current_chain_id=current_chain_id,
            previous_chain_id=previous_chain_id,
            metadata=metadata or {},
            created_at=datetime.fromisoformat(now),
            updated_at=datetime.fromisoformat(now),
        )
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO channel_posts(
                    post_id, project_id, room_id, room_stage, domain, title, proposer_name,
                    motivation, impact_scope, alternatives, risks, existing_coverage,
                    status, acceptance_item_id, published_material_id, parent_post_id,
                    relation_type, source_material_id, current_chain_id, previous_chain_id,
                    metadata_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    post.post_id,
                    post.project_id,
                    post.room_id,
                    post.room_stage,
                    post.domain,
                    post.title,
                    post.proposer_name,
                    post.motivation,
                    post.impact_scope,
                    post.alternatives,
                    post.risks,
                    post.existing_coverage,
                    post.status,
                    post.acceptance_item_id,
                    post.published_material_id,
                    post.parent_post_id,
                    post.relation_type,
                    post.source_material_id,
                    post.current_chain_id,
                    post.previous_chain_id,
                    json.dumps(post.metadata, ensure_ascii=False, sort_keys=True),
                    now,
                    now,
                ),
            )
            self.db.connection.commit()
        return post

    def get(self, post_id: str) -> Optional[ChannelPost]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM channel_posts WHERE post_id = ?",
                (post_id,),
            ).fetchone()
        return self._hydrate(row) if row is not None else None

    def list_by_project(self, project_id: str, include_archived: bool = True) -> List[ChannelPost]:
        query = "SELECT * FROM channel_posts WHERE project_id = ?"
        params: list[Any] = [project_id]
        if not include_archived:
            query += " AND status != ?"
            params.append("archived")
        query += " ORDER BY updated_at DESC, created_at DESC"
        with self.db.lock:
            rows = self.db.connection.execute(query, tuple(params)).fetchall()
        return [self._hydrate(row) for row in rows]

    def list_by_room(self, project_id: str, room_stage: str, include_archived: bool = True) -> List[ChannelPost]:
        query = "SELECT * FROM channel_posts WHERE project_id = ? AND room_stage = ?"
        params: list[Any] = [project_id, room_stage]
        if not include_archived:
            query += " AND status != ?"
            params.append("archived")
        query += " ORDER BY updated_at DESC, created_at DESC"
        with self.db.lock:
            rows = self.db.connection.execute(query, tuple(params)).fetchall()
        return [self._hydrate(row) for row in rows]

    def update(self, post_id: str, **changes: Any) -> Optional[ChannelPost]:
        field_map = {
            "domain": "domain",
            "title": "title",
            "proposer_name": "proposer_name",
            "motivation": "motivation",
            "impact_scope": "impact_scope",
            "alternatives": "alternatives",
            "risks": "risks",
            "existing_coverage": "existing_coverage",
            "status": "status",
            "acceptance_item_id": "acceptance_item_id",
            "published_material_id": "published_material_id",
            "parent_post_id": "parent_post_id",
            "relation_type": "relation_type",
            "source_material_id": "source_material_id",
            "current_chain_id": "current_chain_id",
            "previous_chain_id": "previous_chain_id",
            "metadata": "metadata_json",
        }
        updates: list[str] = []
        values: list[Any] = []
        for key, column in field_map.items():
            if key not in changes:
                continue
            value = changes[key]
            if key == "metadata":
                value = json.dumps(dict(value or {}), ensure_ascii=False, sort_keys=True)
            updates.append(f"{column} = ?")
            values.append(value)
        if not updates:
            return self.get(post_id)
        now = _now_iso()
        updates.append("updated_at = ?")
        values.append(now)
        values.append(post_id)
        with self.db.lock:
            self.db.connection.execute(
                f"UPDATE channel_posts SET {', '.join(updates)} WHERE post_id = ?",
                tuple(values),
            )
            self.db.connection.commit()
        return self.get(post_id)


class PublicMaterialRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> PublicMaterial:
        return PublicMaterial(
            material_id=row["material_id"],
            project_id=row["project_id"],
            source_post_id=row["source_post_id"],
            room_stage=row["room_stage"],
            domain=row["domain"],
            title=row["title"],
            status=row["status"],
            active_revision_id=row["active_revision_id"],
            current_version=int(row["current_version"]),
            review_acceptance_item_id=row["review_acceptance_item_id"],
            review_result_id=row["review_result_id"],
            metadata=json.loads(row["metadata_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def create(
        self,
        *,
        project_id: str,
        source_post_id: str,
        room_stage: str,
        domain: str,
        title: str,
        status: str,
        active_revision_id: Optional[str] = None,
        current_version: int = 0,
        review_acceptance_item_id: Optional[str] = None,
        review_result_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> PublicMaterial:
        now = _now_iso()
        material = PublicMaterial(
            material_id=f"material-{uuid.uuid4().hex[:12]}",
            project_id=project_id,
            source_post_id=source_post_id,
            room_stage=room_stage,
            domain=domain,
            title=title,
            status=status,
            active_revision_id=active_revision_id,
            current_version=current_version,
            review_acceptance_item_id=review_acceptance_item_id,
            review_result_id=review_result_id,
            metadata=metadata or {},
            created_at=datetime.fromisoformat(now),
            updated_at=datetime.fromisoformat(now),
        )
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO public_materials(
                    material_id, project_id, source_post_id, room_stage, domain, title, status,
                    active_revision_id, current_version, review_acceptance_item_id, review_result_id,
                    metadata_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    material.material_id,
                    material.project_id,
                    material.source_post_id,
                    material.room_stage,
                    material.domain,
                    material.title,
                    material.status,
                    material.active_revision_id,
                    material.current_version,
                    material.review_acceptance_item_id,
                    material.review_result_id,
                    json.dumps(material.metadata, ensure_ascii=False, sort_keys=True),
                    now,
                    now,
                ),
            )
            self.db.connection.commit()
        return material

    def get(self, material_id: str) -> Optional[PublicMaterial]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM public_materials WHERE material_id = ?",
                (material_id,),
            ).fetchone()
        return self._hydrate(row) if row is not None else None

    def list_by_project(self, project_id: str, include_archived: bool = True) -> List[PublicMaterial]:
        query = "SELECT * FROM public_materials WHERE project_id = ?"
        params: list[Any] = [project_id]
        if not include_archived:
            query += " AND status != ?"
            params.append("archived")
        query += " ORDER BY updated_at DESC, created_at DESC"
        with self.db.lock:
            rows = self.db.connection.execute(query, tuple(params)).fetchall()
        return [self._hydrate(row) for row in rows]

    def update(self, material_id: str, **changes: Any) -> Optional[PublicMaterial]:
        field_map = {
            "source_post_id": "source_post_id",
            "room_stage": "room_stage",
            "domain": "domain",
            "title": "title",
            "status": "status",
            "active_revision_id": "active_revision_id",
            "current_version": "current_version",
            "review_acceptance_item_id": "review_acceptance_item_id",
            "review_result_id": "review_result_id",
            "metadata": "metadata_json",
        }
        updates: list[str] = []
        values: list[Any] = []
        for key, column in field_map.items():
            if key not in changes:
                continue
            value = changes[key]
            if key == "metadata":
                value = json.dumps(dict(value or {}), ensure_ascii=False, sort_keys=True)
            updates.append(f"{column} = ?")
            values.append(value)
        if not updates:
            return self.get(material_id)
        now = _now_iso()
        updates.append("updated_at = ?")
        values.append(now)
        values.append(material_id)
        with self.db.lock:
            self.db.connection.execute(
                f"UPDATE public_materials SET {', '.join(updates)} WHERE material_id = ?",
                tuple(values),
            )
            self.db.connection.commit()
        return self.get(material_id)


class PublicMaterialRevisionRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> PublicMaterialRevision:
        return PublicMaterialRevision(
            revision_id=row["revision_id"],
            material_id=row["material_id"],
            project_id=row["project_id"],
            source_post_id=row["source_post_id"],
            version=int(row["version"]),
            title=row["title"],
            content=row["content"],
            status=row["status"],
            review_acceptance_item_id=row["review_acceptance_item_id"],
            review_result_id=row["review_result_id"],
            metadata=json.loads(row["metadata_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def _next_version(self, material_id: str) -> int:
        row = self.db.connection.execute(
            """
            SELECT COALESCE(MAX(version), 0) + 1 AS next_version
            FROM public_material_revisions
            WHERE material_id = ?
            """,
            (material_id,),
        ).fetchone()
        return int(row["next_version"]) if row is not None else 1

    def create(
        self,
        *,
        material_id: str,
        project_id: str,
        source_post_id: str,
        title: str,
        content: str,
        status: str,
        version: Optional[int] = None,
        review_acceptance_item_id: Optional[str] = None,
        review_result_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> PublicMaterialRevision:
        now = _now_iso()
        resolved_version = int(version) if version is not None else self._next_version(material_id)
        revision = PublicMaterialRevision(
            revision_id=f"revision-{uuid.uuid4().hex[:12]}",
            material_id=material_id,
            project_id=project_id,
            source_post_id=source_post_id,
            version=resolved_version,
            title=title,
            content=content,
            status=status,
            review_acceptance_item_id=review_acceptance_item_id,
            review_result_id=review_result_id,
            metadata=metadata or {},
            created_at=datetime.fromisoformat(now),
            updated_at=datetime.fromisoformat(now),
        )
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO public_material_revisions(
                    revision_id, material_id, project_id, source_post_id, version, title, content,
                    status, review_acceptance_item_id, review_result_id, metadata_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    revision.revision_id,
                    revision.material_id,
                    revision.project_id,
                    revision.source_post_id,
                    revision.version,
                    revision.title,
                    revision.content,
                    revision.status,
                    revision.review_acceptance_item_id,
                    revision.review_result_id,
                    json.dumps(revision.metadata, ensure_ascii=False, sort_keys=True),
                    now,
                    now,
                ),
            )
            self.db.connection.commit()
        return revision

    def get(self, revision_id: str) -> Optional[PublicMaterialRevision]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM public_material_revisions WHERE revision_id = ?",
                (revision_id,),
            ).fetchone()
        return self._hydrate(row) if row is not None else None

    def list_by_material(self, material_id: str) -> List[PublicMaterialRevision]:
        with self.db.lock:
            rows = self.db.connection.execute(
                """
                SELECT * FROM public_material_revisions
                WHERE material_id = ?
                ORDER BY version DESC, updated_at DESC
                """,
                (material_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]

    def update(self, revision_id: str, **changes: Any) -> Optional[PublicMaterialRevision]:
        field_map = {
            "source_post_id": "source_post_id",
            "title": "title",
            "content": "content",
            "status": "status",
            "review_acceptance_item_id": "review_acceptance_item_id",
            "review_result_id": "review_result_id",
            "metadata": "metadata_json",
        }
        updates: list[str] = []
        values: list[Any] = []
        for key, column in field_map.items():
            if key not in changes:
                continue
            value = changes[key]
            if key == "metadata":
                value = json.dumps(dict(value or {}), ensure_ascii=False, sort_keys=True)
            updates.append(f"{column} = ?")
            values.append(value)
        if not updates:
            return self.get(revision_id)
        now = _now_iso()
        updates.append("updated_at = ?")
        values.append(now)
        values.append(revision_id)
        with self.db.lock:
            self.db.connection.execute(
                f"UPDATE public_material_revisions SET {', '.join(updates)} WHERE revision_id = ?",
                tuple(values),
            )
            self.db.connection.commit()
        return self.get(revision_id)


class MaterialImpactLinkRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> MaterialImpactLink:
        return MaterialImpactLink(
            impact_id=row["impact_id"],
            project_id=row["project_id"],
            material_id=row["material_id"],
            revision_id=row["revision_id"],
            target_type=row["target_type"],
            target_id=row["target_id"],
            impact_action=row["impact_action"],
            status=row["status"],
            note=row["note"],
            metadata=json.loads(row["metadata_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            resolved_at=datetime.fromisoformat(row["resolved_at"]) if row["resolved_at"] else None,
        )

    def create(
        self,
        *,
        project_id: str,
        material_id: str,
        revision_id: Optional[str],
        target_type: str,
        target_id: str,
        impact_action: str,
        status: str = "open",
        note: str = "",
        metadata: Optional[dict] = None,
        resolved_at: Optional[str] = None,
    ) -> MaterialImpactLink:
        now = _now_iso()
        impact = MaterialImpactLink(
            impact_id=f"impact-{uuid.uuid4().hex[:12]}",
            project_id=project_id,
            material_id=material_id,
            revision_id=revision_id,
            target_type=target_type,
            target_id=target_id,
            impact_action=impact_action,
            status=status,
            note=note,
            metadata=metadata or {},
            created_at=datetime.fromisoformat(now),
            updated_at=datetime.fromisoformat(now),
            resolved_at=datetime.fromisoformat(resolved_at) if resolved_at else None,
        )
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO material_impact_links(
                    impact_id, project_id, material_id, revision_id, target_type, target_id,
                    impact_action, status, note, metadata_json, created_at, updated_at, resolved_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    impact.impact_id,
                    impact.project_id,
                    impact.material_id,
                    impact.revision_id,
                    impact.target_type,
                    impact.target_id,
                    impact.impact_action,
                    impact.status,
                    impact.note,
                    json.dumps(impact.metadata, ensure_ascii=False, sort_keys=True),
                    now,
                    now,
                    resolved_at,
                ),
            )
            self.db.connection.commit()
        return impact

    def get(self, impact_id: str) -> Optional[MaterialImpactLink]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM material_impact_links WHERE impact_id = ?",
                (impact_id,),
            ).fetchone()
        return self._hydrate(row) if row is not None else None

    def list_by_project(self, project_id: str, include_archived: bool = True) -> List[MaterialImpactLink]:
        query = "SELECT * FROM material_impact_links WHERE project_id = ?"
        params: list[Any] = [project_id]
        if not include_archived:
            query += " AND status != ?"
            params.append("archived")
        query += " ORDER BY updated_at DESC, created_at DESC"
        with self.db.lock:
            rows = self.db.connection.execute(query, tuple(params)).fetchall()
        return [self._hydrate(row) for row in rows]

    def list_by_material(self, material_id: str, include_archived: bool = True) -> List[MaterialImpactLink]:
        query = "SELECT * FROM material_impact_links WHERE material_id = ?"
        params: list[Any] = [material_id]
        if not include_archived:
            query += " AND status != ?"
            params.append("archived")
        query += " ORDER BY updated_at DESC, created_at DESC"
        with self.db.lock:
            rows = self.db.connection.execute(query, tuple(params)).fetchall()
        return [self._hydrate(row) for row in rows]

    def update(self, impact_id: str, **changes: Any) -> Optional[MaterialImpactLink]:
        field_map = {
            "revision_id": "revision_id",
            "status": "status",
            "note": "note",
            "metadata": "metadata_json",
            "resolved_at": "resolved_at",
        }
        updates: list[str] = []
        values: list[Any] = []
        for key, column in field_map.items():
            if key not in changes:
                continue
            value = changes[key]
            if key == "metadata":
                value = json.dumps(dict(value or {}), ensure_ascii=False, sort_keys=True)
            updates.append(f"{column} = ?")
            values.append(value)
        if not updates:
            return self.get(impact_id)
        now = _now_iso()
        updates.append("updated_at = ?")
        values.append(now)
        values.append(impact_id)
        with self.db.lock:
            self.db.connection.execute(
                f"UPDATE material_impact_links SET {', '.join(updates)} WHERE impact_id = ?",
                tuple(values),
            )
            self.db.connection.commit()
        return self.get(impact_id)


class BackgroundJobRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def get(self, job_id: str) -> Optional[BackgroundJob]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM background_jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
        if row is None:
            return None
        return BackgroundJob(
            job_id=row["job_id"],
            project_id=row["project_id"],
            kind=row["kind"],
            chain_id=row["chain_id"],
            status=row["status"],
            payload=json.loads(row["payload_json"]),
            result=json.loads(row["result_json"]) if row["result_json"] else None,
            steps=json.loads(row["steps_json"]),
            error=row["error"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def upsert(
        self,
        job_id: str,
        project_id: str,
        kind: str,
        chain_id: str,
        status: str,
        payload: Optional[dict] = None,
        result: Optional[dict] = None,
        steps: Optional[list[dict]] = None,
        error: Optional[str] = None,
    ) -> BackgroundJob:
        existing = self.get(job_id)
        now = _now_iso()
        payload_data = payload if payload is not None else (existing.payload if existing else {})
        result_data = result if result is not None else (existing.result if existing else None)
        steps_data = steps if steps is not None else (existing.steps if existing else [])
        created_at = existing.created_at.isoformat() if existing else now
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO background_jobs(
                    job_id, project_id, kind, chain_id, status, payload_json, result_json,
                    steps_json, error, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    project_id = excluded.project_id,
                    kind = excluded.kind,
                    chain_id = excluded.chain_id,
                    status = excluded.status,
                    payload_json = excluded.payload_json,
                    result_json = excluded.result_json,
                    steps_json = excluded.steps_json,
                    error = excluded.error,
                    updated_at = excluded.updated_at
                """,
                (
                    job_id,
                    project_id,
                    kind,
                    chain_id,
                    status,
                    json.dumps(payload_data, ensure_ascii=False, sort_keys=True),
                    json.dumps(result_data, ensure_ascii=False, sort_keys=True) if result_data is not None else None,
                    json.dumps(steps_data, ensure_ascii=False, sort_keys=True),
                    error,
                    created_at,
                    now,
                ),
            )
            self.db.connection.commit()
        return self.get(job_id) or BackgroundJob(
            job_id=job_id,
            project_id=project_id,
            kind=kind,
            chain_id=chain_id,
            status=status,
            payload=payload_data,
            result=result_data,
            steps=steps_data,
            error=error,
            created_at=datetime.fromisoformat(created_at),
            updated_at=datetime.fromisoformat(now),
        )

    def list_running_by_project(self, project_id: str, kind: str) -> List[BackgroundJob]:
        with self.db.lock:
            rows = self.db.connection.execute(
                """
                SELECT job_id FROM background_jobs
                WHERE project_id = ? AND kind = ? AND status = 'running'
                ORDER BY updated_at DESC
                """,
                (project_id, kind),
            ).fetchall()
        return [job for row in rows if (job := self.get(row["job_id"])) is not None]


class DiscussionSessionRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> DiscussionSession:
        return DiscussionSession(
            session_id=row["session_id"],
            project_id=row["project_id"],
            room_stage=row["room_stage"],
            acceptance_item_id=row["acceptance_item_id"],
            host_agent=row["host_agent"],
            participants=json.loads(row["participants_json"]),
            status=row["status"],
            topic=row["topic"],
            conclusion_summary=row["conclusion_summary"],
            round_count=int(row["round_count"]),
            revision_of=row["revision_of"],
            created_at=datetime.fromisoformat(row["created_at"]),
            concluded_at=datetime.fromisoformat(row["concluded_at"]) if row["concluded_at"] else None,
        )

    def create(
        self,
        *,
        project_id: str,
        room_stage: str,
        acceptance_item_id: str,
        host_agent: str,
        topic: str = "",
        status: str = "inviting",
        revision_of: Optional[str] = None,
    ) -> DiscussionSession:
        now = _now_iso()
        session = DiscussionSession(
            session_id=f"ds-{uuid.uuid4().hex[:12]}",
            project_id=project_id,
            room_stage=room_stage,
            acceptance_item_id=acceptance_item_id,
            host_agent=host_agent,
            participants=[],
            status=status,
            topic=topic,
            revision_of=revision_of,
            created_at=datetime.fromisoformat(now),
        )
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO discussion_sessions(
                    session_id, project_id, room_stage, acceptance_item_id, host_agent,
                    participants_json, status, topic, conclusion_summary, round_count,
                    revision_of, created_at, concluded_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session.session_id,
                    session.project_id,
                    session.room_stage,
                    session.acceptance_item_id,
                    session.host_agent,
                    json.dumps(session.participants, ensure_ascii=False, sort_keys=True),
                    session.status,
                    session.topic,
                    session.conclusion_summary,
                    session.round_count,
                    session.revision_of,
                    now,
                    session.concluded_at.isoformat() if session.concluded_at else None,
                ),
            )
            self.db.connection.commit()
        return session

    def get(self, session_id: str) -> Optional[DiscussionSession]:
        with self.db.lock:
            row = self.db.connection.execute(
                "SELECT * FROM discussion_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        return self._hydrate(row) if row is not None else None

    def get_active(self, project_id: str, room_stage: str) -> Optional[DiscussionSession]:
        with self.db.lock:
            row = self.db.connection.execute(
                """
                SELECT * FROM discussion_sessions
                WHERE project_id = ? AND room_stage = ? AND status IN ('inviting', 'in_progress')
                ORDER BY created_at DESC LIMIT 1
                """,
                (project_id, room_stage),
            ).fetchone()
        return self._hydrate(row) if row is not None else None

    def get_by_acceptance_item(self, item_id: str) -> List[DiscussionSession]:
        with self.db.lock:
            rows = self.db.connection.execute(
                "SELECT * FROM discussion_sessions WHERE acceptance_item_id = ? ORDER BY created_at DESC",
                (item_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]

    def list_by_project(self, project_id: str) -> List[DiscussionSession]:
        with self.db.lock:
            rows = self.db.connection.execute(
                "SELECT * FROM discussion_sessions WHERE project_id = ? ORDER BY created_at DESC",
                (project_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]

    def update(self, session_id: str, **changes: Any) -> Optional[DiscussionSession]:
        field_map = {
            "status": "status",
            "topic": "topic",
            "conclusion_summary": "conclusion_summary",
            "round_count": "round_count",
            "host_agent": "host_agent",
            "revision_of": "revision_of",
            "participants": "participants_json",
        }
        updates: list[str] = []
        values: list[Any] = []
        for key, column in field_map.items():
            if key not in changes:
                continue
            value = changes[key]
            if key == "participants":
                value = json.dumps(list(value or []), ensure_ascii=False, sort_keys=True)
            updates.append(f"{column} = ?")
            values.append(value)
        if not updates:
            return self.get(session_id)
        now = _now_iso()
        updates.append("updated_at = ?")
        values.append(now)
        values.append(session_id)
        with self.db.lock:
            self.db.connection.execute(
                f"UPDATE discussion_sessions SET {', '.join(updates)} WHERE session_id = ?",
                tuple(values),
            )
            self.db.connection.commit()
        return self.get(session_id)

    def conclude(self, session_id: str, summary: str) -> Optional[DiscussionSession]:
        now = _now_iso()
        with self.db.lock:
            self.db.connection.execute(
                """
                UPDATE discussion_sessions
                SET status = 'concluded', conclusion_summary = ?, concluded_at = ?
                WHERE session_id = ?
                """,
                (summary, now, session_id),
            )
            self.db.connection.commit()
        return self.get(session_id)


class DiscussionMessageRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> DiscussionMessage:
        return DiscussionMessage(
            message_id=row["message_id"],
            discussion_session_id=row["discussion_session_id"],
            project_id=row["project_id"],
            agent_name=row["agent_name"],
            content=row["content"],
            message_type=row["message_type"],
            packet_id=row["packet_id"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def create(
        self,
        *,
        discussion_session_id: str,
        project_id: str,
        agent_name: str,
        content: str,
        message_type: str,
        packet_id: Optional[str] = None,
    ) -> DiscussionMessage:
        now = _now_iso()
        msg = DiscussionMessage(
            message_id=f"dm-{uuid.uuid4().hex[:12]}",
            discussion_session_id=discussion_session_id,
            project_id=project_id,
            agent_name=agent_name,
            content=content,
            message_type=message_type,
            packet_id=packet_id,
            created_at=datetime.fromisoformat(now),
        )
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO discussion_messages(
                    message_id, discussion_session_id, project_id, agent_name,
                    content, message_type, packet_id, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    msg.message_id,
                    msg.discussion_session_id,
                    msg.project_id,
                    msg.agent_name,
                    msg.content,
                    msg.message_type,
                    msg.packet_id,
                    now,
                ),
            )
            self.db.connection.commit()
        return msg

    def list_by_session(self, session_id: str) -> List[DiscussionMessage]:
        with self.db.lock:
            rows = self.db.connection.execute(
                "SELECT * FROM discussion_messages WHERE discussion_session_id = ? ORDER BY created_at ASC",
                (session_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]


class SourceProvenanceRepository:
    def __init__(self, db: AgentWorldDatabase):
        self.db = db

    def _hydrate(self, row) -> SourceProvenance:
        return SourceProvenance(
            id=row["id"],
            project_id=row["project_id"],
            artifact_id=row["artifact_id"],
            section_path=row["section_path"],
            discussion_session_id=row["discussion_session_id"],
            agent_name=row["agent_name"],
            message_snippet=row["message_snippet"],
            contribution_type=row["contribution_type"],
            confidence=float(row["confidence"]),
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def create(
        self,
        *,
        project_id: str,
        artifact_id: str,
        section_path: str,
        discussion_session_id: str,
        agent_name: str,
        message_snippet: str,
        contribution_type: str,
        confidence: float = 0.5,
    ) -> SourceProvenance:
        now = _now_iso()
        prov = SourceProvenance(
            id=f"prov-{uuid.uuid4().hex[:12]}",
            project_id=project_id,
            artifact_id=artifact_id,
            section_path=section_path,
            discussion_session_id=discussion_session_id,
            agent_name=agent_name,
            message_snippet=message_snippet,
            contribution_type=contribution_type,
            confidence=confidence,
            created_at=datetime.fromisoformat(now),
        )
        with self.db.lock:
            self.db.connection.execute(
                """
                INSERT INTO source_provenance(
                    id, project_id, artifact_id, section_path, discussion_session_id,
                    agent_name, message_snippet, contribution_type, confidence, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    prov.id,
                    prov.project_id,
                    prov.artifact_id,
                    prov.section_path,
                    prov.discussion_session_id,
                    prov.agent_name,
                    prov.message_snippet,
                    prov.contribution_type,
                    prov.confidence,
                    now,
                ),
            )
            self.db.connection.commit()
        return prov

    def list_by_artifact(self, artifact_id: str) -> List[SourceProvenance]:
        with self.db.lock:
            rows = self.db.connection.execute(
                "SELECT * FROM source_provenance WHERE artifact_id = ? ORDER BY created_at DESC",
                (artifact_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]

    def list_by_discussion(self, session_id: str) -> List[SourceProvenance]:
        with self.db.lock:
            rows = self.db.connection.execute(
                "SELECT * FROM source_provenance WHERE discussion_session_id = ? ORDER BY created_at DESC",
                (session_id,),
            ).fetchall()
        return [self._hydrate(row) for row in rows]
