from __future__ import annotations

from datetime import datetime
import hashlib
import json
from typing import Any, Optional

from agentflow.id_generator import IDGenerator

from .models import AcceptanceItem, AcceptanceItemResult
from .room_services import RoomService
from .workflow import ARTIFACT_RULES, GATE_THRESHOLD, STAGE_REQUIREMENTS, WorkflowState
from ..storage.repositories import AcceptanceItemRepository, AcceptanceItemResultRepository

ACCEPTANCE_OPEN_STATUSES = {"pending", "discussing", "review_pending", "revision_needed"}
ACCEPTANCE_PRIORITY = {
    "discussing": 0,
    "review_pending": 1,
    "revision_needed": 1,
    "pending": 2,
    "completed": 3,
    "archived": 4,
}


class AcceptanceChecklistService:
    def __init__(
        self,
        items: AcceptanceItemRepository,
        results: AcceptanceItemResultRepository,
        rooms: RoomService,
    ):
        self.items = items
        self.results = results
        self.rooms = rooms

    def _system_template_checks(
        self,
        room_stage: str,
        custom_required_items: Optional[list[str]] = None,
    ) -> list[dict[str, Any]]:
        artifact_kind = STAGE_REQUIREMENTS.get(room_stage)
        if artifact_kind is None:
            return []
        rule = ARTIFACT_RULES[artifact_kind]
        checks: list[dict[str, Any]] = [
            {
                "key": f"{artifact_kind}.presence",
                "label": rule["label"],
                "passed": False,
                "category": "presence",
                "reason": f"需要先具备 {rule['label']} 这一阶段产物。",
                "expected": "present",
                "actual": "missing",
                "action": artifact_kind,
            },
            {
                "key": f"{artifact_kind}.length",
                "label": "长度",
                "passed": False,
                "category": "length",
                "reason": f"需要达到至少 {int(rule['min_length'])} 字的有效内容。",
                "expected": int(rule["min_length"]),
                "actual": None,
                "action": artifact_kind,
            },
        ]

        for block_key, block_rule in rule["content_blocks"].items():
            keywords = [str(keyword).strip() for keyword in block_rule["keywords"] if str(keyword).strip()]
            checks.append(
                {
                    "key": f"{artifact_kind}.{block_key}",
                    "label": block_rule["label"],
                    "passed": False,
                    "category": "content_block",
                    "reason": f"需要覆盖内容块：{block_rule['label']}。",
                    "expected": keywords,
                    "actual": None,
                    "action": artifact_kind,
                }
            )

        for index, required_text in enumerate(custom_required_items or [], start=1):
            normalized = str(required_text or "").strip()
            if not normalized:
                continue
            checks.append(
                {
                    "key": f"{artifact_kind}.custom_required.{index}",
                    "label": f"自定义要求 {index}",
                    "passed": False,
                    "category": "content_block",
                    "reason": f"需要覆盖自定义要求：{normalized}",
                    "expected": normalized,
                    "actual": None,
                    "action": artifact_kind,
                }
            )

        checks.extend(
            [
                {
                    "key": f"{artifact_kind}.keyword_hits",
                    "label": "关键词命中",
                    "passed": False,
                    "category": "keyword",
                    "reason": "需要达到该阶段至少的内容块命中数。",
                    "expected": int(rule.get("min_keyword_hits", len(rule["content_blocks"]))),
                    "actual": 0,
                    "action": artifact_kind,
                },
                {
                    "key": f"{artifact_kind}.quality",
                    "label": "质量评分",
                    "passed": False,
                    "category": "quality",
                    "reason": f"需要有复核评分，且分数不低于 {GATE_THRESHOLD}。",
                    "expected": GATE_THRESHOLD,
                    "actual": None,
                    "action": artifact_kind,
                },
            ]
        )
        return checks

    def _merged_system_checks(
        self,
        room_stage: str,
        workflow: Optional[WorkflowState],
        custom_required_items: Optional[list[str]] = None,
    ) -> list[dict[str, Any]]:
        templates = self._system_template_checks(room_stage, custom_required_items=custom_required_items)
        actual_checks: dict[str, dict[str, Any]] = {}
        if workflow is not None:
            for check in workflow.stage_gate.get("checks", []):
                if isinstance(check, dict) and check.get("key"):
                    actual_checks[str(check["key"])] = dict(check)

        merged: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        for template in templates:
            key = str(template["key"])
            payload = dict(template)
            if key in actual_checks:
                payload.update(actual_checks.pop(key))
            merged.append(payload)
            seen_keys.add(key)

        for key, payload in actual_checks.items():
            if key in seen_keys:
                continue
            merged.append(dict(payload))
        return merged

    def _criteria_payload(self, check: dict[str, Any]) -> list[dict[str, Any]]:
        return [
            {
                "category": check.get("category"),
                "expected": check.get("expected"),
                "action": check.get("action"),
            }
        ]

    def _expected_result_text(self, check: dict[str, Any]) -> str:
        expected = check.get("expected")
        if isinstance(expected, list):
            return "需要覆盖：" + "、".join(str(item) for item in expected if str(item).strip())
        if expected is None:
            return ""
        return str(expected)

    def _discussion_direction_text(self, room_stage: str, check: dict[str, Any]) -> str:
        category = str(check.get("category") or "")
        artifact_kind = str(check.get("action") or STAGE_REQUIREMENTS.get(room_stage) or "").strip()
        if category == "presence":
            return f"优先补齐 {artifact_kind} 这一阶段产物，再继续往下讨论。"
        if category == "quality":
            return "围绕结果完整性、质量分数和缺口进行复核，再决定是否完结。"
        if category == "length":
            return "补足内容深度与结构展开，避免只有标题级结论。"
        if category == "keyword":
            return "补齐关键结构块，确保该阶段的核心信息都被覆盖。"
        return "围绕该验收物缺口继续讨论，直到能写出满足要求的结果。"

    def _desired_system_status(self, check: dict[str, Any], existing: Optional[AcceptanceItem]) -> str:
        if bool(check.get("passed")):
            return "completed"
        if existing is not None and existing.status in {"discussing", "review_pending"}:
            return existing.status
        return "pending"

    def _item_is_default_visible(self, item: AcceptanceItem) -> bool:
        _ = item
        return True

    def sync_system_items(
        self,
        project_id: str,
        room_workflows: dict[str, WorkflowState],
        *,
        custom_required_items: Optional[dict[str, list[str]]] = None,
        review_policy: Optional[dict[str, str]] = None,
    ) -> list[AcceptanceItem]:
        existing_items = self.items.list_by_project(project_id, include_archived=True)
        existing_by_key = {
            (item.room_stage, item.source_key): item
            for item in existing_items
            if item.source_type == "system"
        }
        desired_keys: set[tuple[str, str]] = set()
        review_granularity = str((review_policy or {}).get("granularity") or "per_item").strip() or "per_item"

        for room in self.rooms.list_rooms(project_id):
            if room.stage not in STAGE_REQUIREMENTS:
                continue
            artifact_kind = STAGE_REQUIREMENTS[room.stage]
            checks = self._merged_system_checks(
                room.stage,
                room_workflows.get(room.stage),
                custom_required_items=(custom_required_items or {}).get(artifact_kind, []),
            )
            if review_granularity == "per_room":
                checks = [check for check in checks if str(check.get("category") or "") != "quality"]
            for index, check in enumerate(checks, start=1):
                source_key = str(check["key"])
                desired_key = (room.stage, source_key)
                desired_keys.add(desired_key)
                existing = existing_by_key.get(desired_key)
                status = self._desired_system_status(check, existing)

                payload = {
                    "title": str(check.get("label") or source_key),
                    "supplemental_content": str(check.get("reason") or ""),
                    "expected_result": self._expected_result_text(check),
                    "discussion_direction": self._discussion_direction_text(room.stage, check),
                    "acceptance_criteria": self._criteria_payload(check),
                    "status": status,
                    "sort_order": index * 10,
                    "has_history": (existing.has_history or existing.latest_result_id is not None) if existing is not None else False,
                }
                if existing is None:
                    self.items.create(
                        project_id=project_id,
                        room_stage=room.stage,
                        source_type="system",
                        source_key=source_key,
                        latest_result_id=None,
                        **payload,
                    )
                else:
                    self.items.update(existing.item_id, **payload)

        for item in existing_items:
            if item.source_type != "system":
                continue
            if (item.room_stage, item.source_key) in desired_keys:
                continue
            self.items.update(item.item_id, status="archived")

        return self.items.list_by_project(project_id, include_archived=True)

    def list_items_by_project(self, project_id: str, include_archived: bool = True) -> list[AcceptanceItem]:
        return self.items.list_by_project(project_id, include_archived=include_archived)

    def list_items_by_room(self, project_id: str, room_stage: str, include_archived: bool = True) -> list[AcceptanceItem]:
        return self.items.list_by_room(project_id, room_stage, include_archived=include_archived)

    def build_room_review_basis(self, project_id: str, room_stage: str) -> dict[str, Any]:
        items = sorted(
            self.items.list_by_room(project_id, room_stage, include_archived=False),
            key=lambda item: (ACCEPTANCE_PRIORITY.get(item.status, 99), item.sort_order, item.created_at),
        )
        basis_items: list[dict[str, Any]] = []
        open_items = 0
        completed_items = 0
        for item in items:
            if item.status in ACCEPTANCE_OPEN_STATUSES:
                open_items += 1
            if item.status == "completed":
                completed_items += 1
            basis_items.append(
                {
                    "item_id": item.item_id,
                    "source_key": item.source_key,
                    "source_type": item.source_type,
                    "status": item.status,
                    "latest_result_id": item.latest_result_id,
                }
            )

        signature_source = json.dumps(basis_items, ensure_ascii=False, sort_keys=True)
        signature = hashlib.sha1(signature_source.encode("utf-8")).hexdigest()
        return {
            "room_stage": room_stage,
            "total_items": len(items),
            "open_items": open_items,
            "completed_items": completed_items,
            "reviewable": len(items) > 0 and open_items == 0,
            "signature": signature,
            "items": basis_items,
        }

    def list_results(self, item_id: str) -> list[AcceptanceItemResult]:
        return self.results.list_by_item(item_id)

    def get_item(self, item_id: str) -> Optional[AcceptanceItem]:
        return self.items.get(item_id)

    def create_custom_item(
        self,
        *,
        project_id: str,
        room_stage: str,
        title: str,
        supplemental_content: str = "",
        expected_result: str = "",
        discussion_direction: str = "",
        acceptance_criteria: Optional[list[Any]] = None,
    ) -> AcceptanceItem:
        normalized_title = str(title or "").strip()
        if not normalized_title:
            raise ValueError("Acceptance item title cannot be empty.")
        return self.items.create(
            project_id=project_id,
            room_stage=room_stage,
            source_type="custom",
            source_key=f"custom_{IDGenerator.generate_packet_id('acceptance', 'item')}",
            title=normalized_title,
            supplemental_content=str(supplemental_content or "").strip(),
            expected_result=str(expected_result or "").strip(),
            discussion_direction=str(discussion_direction or "").strip(),
            acceptance_criteria=list(acceptance_criteria or []),
            status="pending",
            has_history=False,
        )

    def create_rollback_item(
        self,
        *,
        project_id: str,
        room_stage: str,
        rollback_id: str,
        title: str,
        supplemental_content: str = "",
        expected_result: str = "",
        discussion_direction: str = "",
        acceptance_criteria: Optional[list[Any]] = None,
    ) -> AcceptanceItem:
        normalized_title = str(title or "").strip()
        if not normalized_title:
            raise ValueError("Rollback acceptance item title cannot be empty.")
        return self.items.create(
            project_id=project_id,
            room_stage=room_stage,
            source_type="rollback",
            source_key=f"rollback:{rollback_id}",
            title=normalized_title,
            supplemental_content=str(supplemental_content or "").strip(),
            expected_result=str(expected_result or "").strip(),
            discussion_direction=str(discussion_direction or "").strip(),
            acceptance_criteria=list(acceptance_criteria or []),
            status="pending",
            sort_order=5,
            has_history=False,
        )

    def update_item(
        self,
        item_id: str,
        *,
        title: Optional[str] = None,
        supplemental_content: Optional[str] = None,
        expected_result: Optional[str] = None,
        discussion_direction: Optional[str] = None,
        acceptance_criteria: Optional[list[Any]] = None,
    ) -> AcceptanceItem:
        item = self.items.get(item_id)
        if item is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        if item.source_type != "custom":
            raise ValueError("System acceptance items cannot be manually edited.")

        changed_fields: dict[str, Any] = {}
        if title is not None:
            normalized_title = str(title).strip()
            if not normalized_title:
                raise ValueError("Acceptance item title cannot be empty.")
            if normalized_title != item.title:
                changed_fields["title"] = normalized_title
        if supplemental_content is not None and str(supplemental_content).strip() != item.supplemental_content:
            changed_fields["supplemental_content"] = str(supplemental_content).strip()
        if expected_result is not None and str(expected_result).strip() != item.expected_result:
            changed_fields["expected_result"] = str(expected_result).strip()
        if discussion_direction is not None and str(discussion_direction).strip() != item.discussion_direction:
            changed_fields["discussion_direction"] = str(discussion_direction).strip()
        if acceptance_criteria is not None and list(acceptance_criteria) != item.acceptance_criteria:
            changed_fields["acceptance_criteria"] = list(acceptance_criteria)

        if not changed_fields:
            return item

        if item.status == "completed":
            changed_fields["status"] = "pending"
        updated = self.items.update(item_id, **changed_fields)
        if updated is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        return updated

    def reorder_room_items(self, project_id: str, room_stage: str, ordered_pending_item_ids: list[str]) -> list[AcceptanceItem]:
        current_items = self.items.list_by_room(project_id, room_stage, include_archived=False)
        discussing_ids = [item.item_id for item in current_items if item.status == "discussing"]
        review_pending_ids = [item.item_id for item in current_items if item.status == "review_pending"]
        pending_ids = [item.item_id for item in current_items if item.status == "pending"]
        completed_ids = [item.item_id for item in current_items if item.status == "completed"]
        seen: set[str] = set()
        normalized_pending = [
            item_id
            for item_id in ordered_pending_item_ids
            if item_id in pending_ids and item_id not in seen and not seen.add(item_id)
        ]
        normalized_pending.extend(item_id for item_id in pending_ids if item_id not in seen)
        self.items.reorder(project_id, room_stage, discussing_ids + review_pending_ids + normalized_pending + completed_ids)
        return self.items.list_by_room(project_id, room_stage, include_archived=True)

    def mark_discussing(self, item_id: str) -> AcceptanceItem:
        item = self.items.get(item_id)
        if item is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        if item.status == "completed":
            raise ValueError("Completed acceptance items must be reopened before discussing again.")
        for candidate in self.items.list_by_room(item.project_id, item.room_stage, include_archived=False):
            if candidate.item_id == item_id:
                continue
            if candidate.status == "discussing":
                self.items.update(candidate.item_id, status="pending")
        updated = self.items.update(item_id, status="discussing", has_history=True)
        if updated is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        return updated

    def save_result(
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
    ) -> AcceptanceItemResult:
        item = self.items.get(item_id)
        if item is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        result = self.results.create(
            item_id=item_id,
            result_type=result_type,
            title=str(title or "").strip() or item.title,
            summary=str(summary or "").strip(),
            content=str(content or "").strip(),
            linked_canon_id=linked_canon_id,
            linked_artifact_id=linked_artifact_id,
            linked_chapter_id=linked_chapter_id,
            source_chain_id=source_chain_id,
            source_packet_id=source_packet_id,
        )
        self.items.update(
            item_id,
            latest_result_id=result.result_id,
            has_history=True,
            status="review_pending",
        )
        return result

    def review_result(
        self,
        item_id: str,
        *,
        review_score: int,
        review_passed: bool,
        review_reason: str,
        review_gaps: Optional[list[Any]] = None,
    ) -> AcceptanceItemResult:
        item = self.items.get(item_id)
        if item is None or not item.latest_result_id:
            raise ValueError(f"Acceptance item has no result to review: {item_id}")
        result = self.results.update_review(
            item.latest_result_id,
            review_score=int(review_score),
            review_passed=bool(review_passed),
            review_reason=str(review_reason or "").strip(),
            review_gaps=list(review_gaps or []),
        )
        if result is None:
            raise ValueError(f"Unknown acceptance result for item: {item_id}")
        self.items.update(
            item_id,
            has_history=True,
        status="completed" if review_passed else "discussing",
        )
        return result

    def complete_item(self, item_id: str, *, require_passing_review: bool = True) -> AcceptanceItem:
        item = self.items.get(item_id)
        if item is None or not item.latest_result_id:
            raise ValueError(f"Acceptance item has no latest result: {item_id}")
        latest_result = self.results.get(item.latest_result_id)
        if latest_result is None:
            raise ValueError(f"Acceptance item has no latest result: {item_id}")
        if require_passing_review and latest_result.review_passed is not True:
            raise ValueError("Acceptance item can only be completed after a passing review.")
        updated = self.items.update(item_id, status="completed", has_history=True)
        if updated is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        return updated

    def reopen_item(self, item_id: str) -> AcceptanceItem:
        updated = self.items.update(item_id, status="pending")
        if updated is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        return updated

    def archive_item(self, item_id: str) -> AcceptanceItem:
        item = self.items.get(item_id)
        if item is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        if item.source_type == "system":
            raise ValueError("System acceptance items cannot be archived.")
        updated = self.items.update(item_id, status="archived")
        if updated is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        return updated

    def restore_item(self, item_id: str) -> AcceptanceItem:
        item = self.items.get(item_id)
        if item is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        restored_status = "pending" if item.status == "archived" else item.status
        updated = self.items.update(item_id, status=restored_status)
        if updated is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        return updated

    def delete_item(self, item_id: str) -> None:
        item = self.items.get(item_id)
        if item is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        if item.source_type == "system":
            raise ValueError("System acceptance items cannot be deleted.")
        if item.has_history or item.latest_result_id or self.results.list_by_item(item_id):
            raise ValueError("Acceptance items with history can only be archived.")
        deleted = self.items.delete(item_id)
        if not deleted:
            raise ValueError(f"Unknown acceptance item: {item_id}")

    def save_evaluation_result(self, item_id: str, dimensions: dict, score: int, feedback: str) -> AcceptanceItem:
        evaluation = {
            "dimensions": dict(dimensions),
            "score": int(score),
            "feedback": str(feedback),
            "evaluated_at": datetime.now().isoformat(),
        }
        updated = self.items.update(item_id, evaluation_result=evaluation)
        if updated is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        return updated

    def mark_revision_needed(self, item_id: str, reason: str) -> AcceptanceItem:
        item = self.items.get(item_id)
        if item is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        history = list(item.revision_history or [])
        updated = self.items.update(
            item_id,
            status="revision_needed",
            last_revision_reason=str(reason),
            revision_history=history,
        )
        if updated is None:
            raise ValueError(f"Unknown acceptance item: {item_id}")
        return updated

    def current_item_for_room(self, project_id: str, room_stage: str) -> Optional[AcceptanceItem]:
        items = [
            item
            for item in self.items.list_by_room(project_id, room_stage, include_archived=False)
            if item.status in ACCEPTANCE_OPEN_STATUSES
        ]
        if not items:
            return None
        return sorted(
            items,
            key=lambda item: (ACCEPTANCE_PRIORITY.get(item.status, 99), item.sort_order, item.created_at),
        )[0]


__all__ = [
    "ACCEPTANCE_OPEN_STATUSES",
    "ACCEPTANCE_PRIORITY",
    "AcceptanceChecklistService",
]
