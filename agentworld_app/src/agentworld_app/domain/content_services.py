from __future__ import annotations

import re
from typing import Optional

from .models import (
    Artifact,
    CanonEntry,
    ChapterRecord,
    CharacterProfile,
    ForeshadowEntry,
    NovelProject,
)
from ..storage.repositories import (
    ArtifactRepository,
    CanonRepository,
    ChapterRepository,
    CharacterProfileRepository,
    ForeshadowRepository,
    ProjectRepository,
)


def _parse_chapter_number(value: str) -> Optional[int]:
    digits_match = re.search(r"\u7b2c\s*(\d+)\s*\u7ae0", value)
    if digits_match:
        return int(digits_match.group(1))
    return None


class ProjectService:
    def __init__(self, projects: ProjectRepository):
        self.projects = projects

    def create_project(self, title: str, genre: str, premise: str) -> NovelProject:
        return self.projects.create(title=title, genre=genre, premise=premise)

    def get_project(self, project_id: str) -> Optional[NovelProject]:
        return self.projects.get(project_id)

    def list_projects(self) -> list[NovelProject]:
        return self.projects.list()

    def delete_project(self, project_id: str) -> bool:
        return self.projects.delete(project_id)


class CanonService:
    def __init__(self, canon: CanonRepository):
        self.canon = canon

    def publish_entry(
        self,
        project_id: str,
        category: str,
        title: str,
        content: str,
        source_chain_id: Optional[str] = None,
        source_packet_id: Optional[str] = None,
    ) -> CanonEntry:
        return self.canon.add_entry(
            project_id=project_id,
            category=category,
            title=title,
            content=content,
            status="proposed",
            source_chain_id=source_chain_id,
            source_packet_id=source_packet_id,
        )

    def query_entries(
        self,
        project_id: str,
        status: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 20,
    ) -> list[CanonEntry]:
        return self.canon.list_entries(project_id=project_id, status=status, category=category, limit=limit)

    def approve_all(self, project_id: str) -> int:
        return self.canon.approve_all(project_id)

    def update_entry_status(self, canon_id: str, status: str) -> Optional[CanonEntry]:
        return self.canon.update_status(canon_id=canon_id, status=status)


class ArtifactService:
    def __init__(self, artifacts: ArtifactRepository):
        self.artifacts = artifacts

    def save_artifact(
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
        return self.artifacts.save(
            project_id=project_id,
            kind=kind,
            title=title,
            content=content,
            source_chain_id=source_chain_id,
            created_by=created_by,
            metadata=metadata,
            source_packet_id=source_packet_id,
            chapter_number=chapter_number,
            volume_number=volume_number,
            room_stage=room_stage,
        )

    def load_latest_artifact(
        self,
        project_id: str,
        kind: str,
        *,
        chapter_number: Optional[int] = None,
        volume_number: Optional[int] = None,
    ) -> Optional[Artifact]:
        return self.artifacts.latest(
            project_id=project_id,
            kind=kind,
            chapter_number=chapter_number,
            volume_number=volume_number,
        )

    def list_project_artifacts(self, project_id: str) -> list[Artifact]:
        return self.artifacts.list_by_project(project_id)


class ChapterSequenceService:
    def __init__(self, chapters: ChapterRepository):
        self.chapters = chapters

    def record_artifact(
        self,
        project_id: str,
        artifact: Artifact,
        chapter_number: Optional[int] = None,
        chapter_title: Optional[str] = None,
        volume_number: int = 1,
    ) -> Optional[ChapterRecord]:
        if artifact.kind not in {"chapter_brief", "chapter_script", "chapter_draft"}:
            return None
        resolved_chapter_number = chapter_number or artifact.chapter_number or _parse_chapter_number(artifact.title)
        if resolved_chapter_number is None:
            return None
        resolved_volume_number = artifact.volume_number or volume_number
        metadata = dict(artifact.metadata or {})
        metadata.setdefault("artifact_kinds", [])
        if artifact.kind not in metadata["artifact_kinds"]:
            metadata["artifact_kinds"].append(artifact.kind)
        if artifact.kind == "chapter_script":
            metadata["script_artifact_id"] = artifact.artifact_id
        status = "briefed" if artifact.kind in {"chapter_brief", "chapter_script"} else "drafted"
        return self.chapters.save_or_update(
            project_id=project_id,
            volume_number=resolved_volume_number,
            chapter_number=resolved_chapter_number,
            title=(chapter_title or artifact.title or f"\u7b2c{resolved_chapter_number}\u7ae0").strip(),
            status=status,
            brief_artifact_id=artifact.artifact_id if artifact.kind == "chapter_brief" else None,
            draft_artifact_id=artifact.artifact_id if artifact.kind == "chapter_draft" else None,
            metadata=metadata,
        )

    def list_project_chapters(self, project_id: str) -> list[ChapterRecord]:
        return self.chapters.list_by_project(project_id)

    def next_chapter_number(self, project_id: str) -> int:
        chapters = self.list_project_chapters(project_id)
        if not chapters:
            return 1
        return max(chapter.chapter_number for chapter in chapters) + 1


class CharacterRegistryService:
    def __init__(self, characters: CharacterProfileRepository):
        self.characters = characters

    def upsert_character(
        self,
        project_id: str,
        name: str,
        role: str,
        summary: str,
        status: str = "active",
        metadata: Optional[dict] = None,
    ) -> CharacterProfile:
        return self.characters.upsert(
            project_id=project_id,
            name=name,
            role=role,
            summary=summary,
            status=status,
            metadata=metadata,
        )

    def list_project_characters(self, project_id: str) -> list[CharacterProfile]:
        return self.characters.list_by_project(project_id)


class ForeshadowService:
    def __init__(self, foreshadows: ForeshadowRepository):
        self.foreshadows = foreshadows

    def create_foreshadow(
        self,
        project_id: str,
        title: str,
        setup: str,
        payoff_target: str,
        status: str = "open",
        source_chapter_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> ForeshadowEntry:
        return self.foreshadows.create(
            project_id=project_id,
            title=title,
            setup=setup,
            payoff_target=payoff_target,
            status=status,
            source_chapter_id=source_chapter_id,
            metadata=metadata,
        )

    def list_project_foreshadows(self, project_id: str, status: Optional[str] = None) -> list[ForeshadowEntry]:
        return self.foreshadows.list_by_project(project_id, status=status)

    def resolve_foreshadow(
        self,
        foreshadow_id: str,
        status: str = "paid_off",
        source_chapter_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> Optional[ForeshadowEntry]:
        return self.foreshadows.update_status(
            foreshadow_id=foreshadow_id,
            status=status,
            source_chapter_id=source_chapter_id,
            metadata=metadata,
        )


__all__ = [
    "ArtifactService",
    "CanonService",
    "ChapterSequenceService",
    "CharacterRegistryService",
    "ForeshadowService",
    "ProjectService",
]
