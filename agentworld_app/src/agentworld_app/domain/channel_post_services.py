from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from agentflow.id_generator import IDGenerator

from .acceptance_services import AcceptanceChecklistService
from .models import ChannelPost, MaterialImpactLink, PublicMaterial, PublicMaterialRevision, Room
from .room_services import RoomService
from ..storage.repositories import (
    ChannelPostRepository,
    MaterialImpactLinkRepository,
    PublicMaterialRepository,
    PublicMaterialRevisionRepository,
)

CHANNEL_POST_DOMAINS = {
    "world_rule",
    "character",
    "main_plot",
    "chapter",
    "foreshadow",
    "constraint_message",
}
CHANNEL_POST_STATUSES = {
    "proposed",
    "discussing",
    "review_pending",
    "published",
    "disputed",
    "closed",
    "archived",
}
PUBLIC_MATERIAL_STATUSES = {"active", "disputed", "superseded", "archived"}
PUBLIC_MATERIAL_REVISION_STATUSES = {"active", "disputed", "superseded", "archived"}
MATERIAL_IMPACT_TARGET_TYPES = {"canon", "artifact", "chapter", "channel_post"}
MATERIAL_IMPACT_ACTIONS = {"review_needed", "rewrite_target", "add_rationale_patch"}
MATERIAL_IMPACT_STATUSES = {"open", "resolved", "archived"}


class ChannelPostService:
    def __init__(
        self,
        posts: ChannelPostRepository,
        materials: PublicMaterialRepository,
        revisions: PublicMaterialRevisionRepository,
        impacts: MaterialImpactLinkRepository,
        rooms: RoomService,
        acceptance: AcceptanceChecklistService,
    ):
        self.posts = posts
        self.materials = materials
        self.revisions = revisions
        self.impacts = impacts
        self.rooms = rooms
        self.acceptance = acceptance

    def _require_room(self, project_id: str, room_stage: str) -> Room:
        room = self.rooms.get_room_by_stage(project_id, room_stage)
        if room is None:
            raise ValueError(f"Unknown room stage: {room_stage}")
        return room

    def _normalize_post_domain(self, domain: str) -> str:
        normalized = str(domain or "").strip().lower()
        if normalized not in CHANNEL_POST_DOMAINS:
            raise ValueError(f"Unsupported channel post domain: {domain}")
        return normalized

    def _normalize_post_status(self, status: str) -> str:
        normalized = str(status or "").strip().lower()
        if normalized not in CHANNEL_POST_STATUSES:
            raise ValueError(f"Unsupported channel post status: {status}")
        return normalized

    def _normalize_material_status(self, status: str) -> str:
        normalized = str(status or "").strip().lower()
        if normalized not in PUBLIC_MATERIAL_STATUSES:
            raise ValueError(f"Unsupported public material status: {status}")
        return normalized

    def _normalize_revision_status(self, status: str) -> str:
        normalized = str(status or "").strip().lower()
        if normalized not in PUBLIC_MATERIAL_REVISION_STATUSES:
            raise ValueError(f"Unsupported public material revision status: {status}")
        return normalized

    def _normalize_impact_status(self, status: str) -> str:
        normalized = str(status or "").strip().lower()
        if normalized not in MATERIAL_IMPACT_STATUSES:
            raise ValueError(f"Unsupported material impact status: {status}")
        return normalized

    def create_post(
        self,
        *,
        project_id: str,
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
        parent_post_id: str | None = None,
        relation_type: str = "post",
        source_material_id: str | None = None,
        metadata: Optional[dict] = None,
    ) -> ChannelPost:
        room = self._require_room(project_id, room_stage)
        normalized_title = str(title or "").strip()
        if not normalized_title:
            raise ValueError("Channel post title cannot be empty.")
        normalized_proposer = str(proposer_name or "").strip() or "user"
        return self.posts.create(
            project_id=project_id,
            room_id=room.room_id,
            room_stage=room.stage,
            domain=self._normalize_post_domain(domain),
            title=normalized_title,
            proposer_name=normalized_proposer,
            motivation=str(motivation or "").strip(),
            impact_scope=str(impact_scope or "").strip(),
            alternatives=str(alternatives or "").strip(),
            risks=str(risks or "").strip(),
            existing_coverage=str(existing_coverage or "").strip(),
            status=self._normalize_post_status(status),
            parent_post_id=parent_post_id,
            relation_type=str(relation_type or "post").strip() or "post",
            source_material_id=source_material_id,
            current_chain_id=IDGenerator.generate_chain_id(),
            metadata=dict(metadata or {}),
        )

    def get_post(self, post_id: str) -> Optional[ChannelPost]:
        return self.posts.get(post_id)

    def list_project_posts(self, project_id: str, include_archived: bool = True) -> list[ChannelPost]:
        return self.posts.list_by_project(project_id, include_archived=include_archived)

    def list_room_posts(self, project_id: str, room_stage: str, include_archived: bool = True) -> list[ChannelPost]:
        return self.posts.list_by_room(project_id, room_stage, include_archived=include_archived)

    def switch_post_chain(
        self,
        post_id: str,
        *,
        current_chain_id: str,
        previous_chain_id: str | None = None,
        metadata: Optional[dict] = None,
    ) -> ChannelPost:
        post = self.posts.get(post_id)
        if post is None:
            raise ValueError(f"Unknown channel post: {post_id}")
        merged_metadata = dict(post.metadata)
        if metadata:
            merged_metadata.update(metadata)
        updated = self.posts.update(
            post_id,
            current_chain_id=current_chain_id,
            previous_chain_id=previous_chain_id,
            metadata=merged_metadata,
        )
        if updated is None:
            raise ValueError(f"Unknown channel post: {post_id}")
        return updated

    def _review_title(self, post: ChannelPost) -> str:
        return f"帖子评审：{post.title}"

    def _review_summary(self, post: ChannelPost, note: str = "") -> str:
        blocks = [
            f"提出者：{post.proposer_name}",
            f"提出原因/动机：{post.motivation or '未填写'}",
            f"目标影响范围：{post.impact_scope or '未填写'}",
            f"替代方案：{post.alternatives or '未填写'}",
            f"风险/疑点：{post.risks or '未填写'}",
            f"是否已落到正文或既有设定：{post.existing_coverage or '未填写'}",
        ]
        if note.strip():
            blocks.append(f"补充说明：{note.strip()}")
        return "\n".join(blocks)

    def ensure_review_item(self, post_id: str, note: str = "") -> ChannelPost:
        post = self.posts.get(post_id)
        if post is None:
            raise ValueError(f"Unknown channel post: {post_id}")
        if post.acceptance_item_id:
            item = self.acceptance.get_item(post.acceptance_item_id)
            if item is not None and item.status in {"completed", "archived"}:
                self.acceptance.reopen_item(item.item_id)
            updated = self.posts.update(post_id, status="review_pending")
            if updated is None:
                raise ValueError(f"Unknown channel post: {post_id}")
            return updated

        item = self.acceptance.create_custom_item(
            project_id=post.project_id,
            room_stage=post.room_stage,
            title=self._review_title(post),
            supplemental_content=self._review_summary(post, note=note),
            expected_result="完成帖子结论复核，确认是否可发布到公共资料区。",
            discussion_direction="reviewer 需要判断当前帖子结论是否已稳定、是否可对全体 agent 放开。",
            acceptance_criteria=[
                "结论内容清晰且适合作为公共资料发布。",
                "风险/影响项已明确，必要时补充影响链。",
                "review_passed 必须为 true 后才能发布。",
            ],
        )
        updated = self.posts.update(post_id, acceptance_item_id=item.item_id, status="review_pending")
        if updated is None:
            raise ValueError(f"Unknown channel post: {post_id}")
        return updated

    def _passing_review_context(self, post: ChannelPost) -> tuple[str, str]:
        if not post.acceptance_item_id:
            raise ValueError("Channel post has not been sent for review yet.")
        item = self.acceptance.get_item(post.acceptance_item_id)
        if item is None:
            raise ValueError("Linked acceptance item is missing.")
        if not item.latest_result_id:
            raise ValueError("Linked acceptance item has no latest review result.")
        results = self.acceptance.list_results(item.item_id)
        latest = results[0] if results else None
        if latest is None or latest.review_passed is not True:
            raise ValueError("Channel post can only be published after review passed.")
        return item.item_id, latest.result_id

    def publish_post(
        self,
        *,
        post_id: str,
        material_title: str,
        material_content: str,
        impacts: Optional[list[dict[str, Any]]] = None,
    ) -> tuple[ChannelPost, PublicMaterial, PublicMaterialRevision, list[MaterialImpactLink]]:
        post = self.posts.get(post_id)
        if post is None:
            raise ValueError(f"Unknown channel post: {post_id}")
        review_item_id, review_result_id = self._passing_review_context(post)

        normalized_title = str(material_title or "").strip() or post.title
        normalized_content = str(material_content or "").strip()
        if not normalized_content:
            raise ValueError("Public material content cannot be empty.")

        target_material_id = post.source_material_id or post.published_material_id
        material = self.materials.get(target_material_id) if target_material_id else None
        if material is None:
            material = self.materials.create(
                project_id=post.project_id,
                source_post_id=post.post_id,
                room_stage=post.room_stage,
                domain=post.domain,
                title=normalized_title,
                status="active",
                current_version=0,
                review_acceptance_item_id=review_item_id,
                review_result_id=review_result_id,
                metadata={"published_from_post_id": post.post_id},
            )
        else:
            for previous in self.revisions.list_by_material(material.material_id):
                if previous.status in {"active", "disputed"}:
                    self.revisions.update(previous.revision_id, status="superseded")
            material = self.materials.update(
                material.material_id,
                source_post_id=post.post_id,
                room_stage=post.room_stage,
                domain=post.domain,
                title=normalized_title,
                status="active",
                review_acceptance_item_id=review_item_id,
                review_result_id=review_result_id,
                metadata={**material.metadata, "published_from_post_id": post.post_id},
            ) or material

        revision = self.revisions.create(
            material_id=material.material_id,
            project_id=post.project_id,
            source_post_id=post.post_id,
            title=normalized_title,
            content=normalized_content,
            status="active",
            review_acceptance_item_id=review_item_id,
            review_result_id=review_result_id,
            metadata={"published_from_post_id": post.post_id},
        )
        material = self.materials.update(
            material.material_id,
            active_revision_id=revision.revision_id,
            current_version=revision.version,
            status="active",
            review_acceptance_item_id=review_item_id,
            review_result_id=review_result_id,
        ) or material

        impact_records: list[MaterialImpactLink] = []
        for impact in impacts or []:
            target_type = str(impact.get("target_type") or "").strip().lower()
            target_id = str(impact.get("target_id") or "").strip()
            impact_action = str(impact.get("impact_action") or "").strip().lower()
            note = str(impact.get("note") or "").strip()
            if target_type not in MATERIAL_IMPACT_TARGET_TYPES or not target_id:
                continue
            if impact_action not in MATERIAL_IMPACT_ACTIONS:
                continue
            impact_records.append(
                self.impacts.create(
                    project_id=post.project_id,
                    material_id=material.material_id,
                    revision_id=revision.revision_id,
                    target_type=target_type,
                    target_id=target_id,
                    impact_action=impact_action,
                    status="open",
                    note=note,
                )
            )

        if post.acceptance_item_id:
            item = self.acceptance.get_item(post.acceptance_item_id)
            if item is not None and item.latest_result_id:
                try:
                    self.acceptance.complete_item(item.item_id)
                except ValueError:
                    pass

        updated_post = self.posts.update(
            post.post_id,
            status="published",
            published_material_id=material.material_id,
            source_material_id=material.material_id,
        )
        if updated_post is None:
            raise ValueError(f"Unknown channel post: {post.post_id}")
        return updated_post, material, revision, impact_records

    def create_objection_post(
        self,
        *,
        post_id: str,
        proposer_name: str,
        motivation: str,
        title: str | None = None,
        impact_scope: str = "",
        alternatives: str = "",
        risks: str = "",
        existing_coverage: str = "",
    ) -> ChannelPost:
        original = self.posts.get(post_id)
        if original is None:
            raise ValueError(f"Unknown channel post: {post_id}")
        if not original.published_material_id:
            raise ValueError("Only published posts can receive objections.")

        original_material = self.materials.get(original.published_material_id)
        if original_material is not None:
            self.materials.update(original_material.material_id, status="disputed")
            if original_material.active_revision_id:
                self.revisions.update(original_material.active_revision_id, status="disputed")

        self.posts.update(original.post_id, status="disputed")
        return self.create_post(
            project_id=original.project_id,
            room_stage=original.room_stage,
            domain=original.domain,
            title=str(title or f"异议：{original.title}").strip(),
            proposer_name=proposer_name,
            motivation=motivation,
            impact_scope=impact_scope,
            alternatives=alternatives,
            risks=risks,
            existing_coverage=existing_coverage,
            status="discussing",
            parent_post_id=original.post_id,
            relation_type="objection",
            source_material_id=original.published_material_id,
            metadata={"objection_to_post_id": original.post_id},
        )

    def close_post(
        self,
        *,
        post_id: str,
        resolution_note: str = "",
    ) -> tuple[ChannelPost, ChannelPost | None, PublicMaterial | None, PublicMaterialRevision | None]:
        post = self.posts.get(post_id)
        if post is None:
            raise ValueError(f"Unknown channel post: {post_id}")
        if post.status in {"closed", "archived"}:
            active_revision = None
            material = self.materials.get(post.source_material_id) if post.source_material_id else None
            if material is not None and material.active_revision_id:
                active_revision = self.revisions.get(material.active_revision_id)
            original_post = self.posts.get(post.parent_post_id) if post.parent_post_id else None
            return post, original_post, material, active_revision

        original_post: ChannelPost | None = None
        material: PublicMaterial | None = None
        active_revision: PublicMaterialRevision | None = None

        metadata = dict(post.metadata)
        normalized_note = str(resolution_note or "").strip()
        if normalized_note:
            metadata["closure_resolution_note"] = normalized_note
        metadata["closed_at"] = datetime.now().isoformat()

        if post.relation_type == "objection":
            if post.status == "published":
                raise ValueError("Published objection posts cannot be closed directly.")

            original_post_id = post.parent_post_id or str(post.metadata.get("objection_to_post_id") or "").strip() or None
            if not original_post_id:
                raise ValueError("Objection post is missing its original post link.")
            original_post = self.posts.get(original_post_id)
            if original_post is None:
                raise ValueError("Original post for objection is missing.")

            material_id = post.source_material_id or original_post.published_material_id
            material = self.materials.get(material_id) if material_id else None
            if material is None:
                raise ValueError("Linked public material for objection is missing.")

            other_open_objections = [
                candidate
                for candidate in self.posts.list_by_project(post.project_id, include_archived=True)
                if candidate.post_id != post.post_id
                and candidate.relation_type == "objection"
                and candidate.status in {"proposed", "discussing", "review_pending", "disputed"}
                and (
                    candidate.source_material_id == material.material_id
                    or candidate.published_material_id == material.material_id
                    or candidate.parent_post_id == original_post.post_id
                )
            ]

            if not other_open_objections:
                material = self.materials.update(material.material_id, status="active") or material
                if material.active_revision_id:
                    active_revision = self.revisions.get(material.active_revision_id)
                    if active_revision is not None and active_revision.status == "disputed":
                        active_revision = (
                            self.revisions.update(active_revision.revision_id, status="active") or active_revision
                        )
                original_post = self.posts.update(original_post.post_id, status="published") or original_post
            elif material.active_revision_id:
                active_revision = self.revisions.get(material.active_revision_id)

        updated_post = self.posts.update(post.post_id, status="closed", metadata=metadata)
        if updated_post is None:
            raise ValueError(f"Unknown channel post: {post_id}")

        if post.acceptance_item_id:
            item = self.acceptance.get_item(post.acceptance_item_id)
            if item is not None and item.status != "archived":
                try:
                    self.acceptance.archive_item(item.item_id)
                except ValueError:
                    pass

        return updated_post, original_post, material, active_revision

    def list_public_materials(self, project_id: str, include_archived: bool = True) -> list[PublicMaterial]:
        return self.materials.list_by_project(project_id, include_archived=include_archived)

    def get_public_material(self, material_id: str) -> Optional[PublicMaterial]:
        return self.materials.get(material_id)

    def list_material_revisions(self, material_id: str) -> list[PublicMaterialRevision]:
        return self.revisions.list_by_material(material_id)

    def list_project_impacts(self, project_id: str, include_archived: bool = True) -> list[MaterialImpactLink]:
        return self.impacts.list_by_project(project_id, include_archived=include_archived)

    def list_material_impacts(self, material_id: str, include_archived: bool = True) -> list[MaterialImpactLink]:
        return self.impacts.list_by_material(material_id, include_archived=include_archived)

    def resolve_material_impact(
        self,
        *,
        material_id: str,
        impact_id: str,
        resolution_note: str = "",
    ) -> MaterialImpactLink:
        material = self.materials.get(material_id)
        if material is None:
            raise ValueError(f"Unknown public material: {material_id}")
        impact = self.impacts.get(impact_id)
        if impact is None or impact.material_id != material_id:
            raise ValueError(f"Unknown material impact: {impact_id}")
        updated = self.impacts.update(
            impact_id,
            status="resolved",
            note=str(resolution_note or "").strip() or impact.note,
            resolved_at=datetime.now().isoformat(),
        )
        if updated is None:
            raise ValueError(f"Unknown material impact: {impact_id}")
        return updated
