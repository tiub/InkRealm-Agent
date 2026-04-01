from __future__ import annotations

from datetime import datetime
from typing import Optional

from .acceptance_services import ACCEPTANCE_OPEN_STATUSES, AcceptanceChecklistService
from .models import AcceptanceItem, RollbackRequest
from .room_services import RoomService, room_stage_rank
from ..storage.repositories import RollbackRequestRepository


ROLLBACK_OPEN_STATUSES = {"open"}
ROLLBACK_ALLOWED_STATUSES = {"open", "resolved", "archived"}
ROLLBACK_ALLOWED_SEVERITIES = {"soft", "hard"}


class RollbackRequestService:
    def __init__(
        self,
        requests: RollbackRequestRepository,
        rooms: RoomService,
        acceptance: AcceptanceChecklistService,
    ):
        self.requests = requests
        self.rooms = rooms
        self.acceptance = acceptance

    def _require_room(self, project_id: str, room_stage: str):
        room = self.rooms.get_room_by_stage(project_id, room_stage)
        if room is None:
            raise ValueError(f"Unknown room stage: {room_stage}")
        return room

    def _require_item_for_project(self, project_id: str, item_id: str) -> AcceptanceItem:
        item = self.acceptance.get_item(item_id)
        if item is None or item.project_id != project_id:
            raise ValueError(f"Unknown acceptance item for project: {item_id}")
        return item

    def _validate_stage_direction(self, source_room_stage: str, target_room_stage: str) -> None:
        if source_room_stage == target_room_stage:
            raise ValueError("Rollback target room must be different from the source room.")
        source_rank = room_stage_rank(source_room_stage)
        target_rank = room_stage_rank(target_room_stage)
        if source_rank and target_rank and target_rank >= source_rank:
            raise ValueError("Rollback target room must point to an upstream stage.")

    def _generated_item_title(
        self,
        source_room_stage: str,
        target_room_stage: str,
        source_item: AcceptanceItem | None,
    ) -> str:
        suffix = f": {source_item.title}" if source_item is not None else ""
        return f"Rollback from {source_room_stage} to {target_room_stage}{suffix}"

    def _generated_item_direction(self, source_room_stage: str) -> str:
        return f"Address this upstream gap before resuming work in {source_room_stage}."

    def create_request(
        self,
        *,
        project_id: str,
        source_room_stage: str,
        target_room_stage: str,
        severity: str,
        reason: str,
        expected_fix: str = "",
        source_acceptance_item_id: str | None = None,
        target_acceptance_item_id: str | None = None,
        source_chain_id: str | None = None,
        source_packet_id: str | None = None,
    ) -> RollbackRequest:
        normalized_reason = str(reason or "").strip()
        if not normalized_reason:
            raise ValueError("Rollback reason cannot be empty.")
        normalized_expected_fix = str(expected_fix or "").strip()
        normalized_severity = str(severity or "").strip().lower()
        if normalized_severity not in ROLLBACK_ALLOWED_SEVERITIES:
            raise ValueError(f"Unsupported rollback severity: {severity}")

        self._require_room(project_id, source_room_stage)
        self._require_room(project_id, target_room_stage)
        self._validate_stage_direction(source_room_stage, target_room_stage)

        source_item = None
        if source_acceptance_item_id:
            source_item = self._require_item_for_project(project_id, source_acceptance_item_id)
            if source_item.room_stage != source_room_stage:
                raise ValueError("Source acceptance item does not belong to the source room stage.")

        target_item = None
        if target_acceptance_item_id:
            target_item = self._require_item_for_project(project_id, target_acceptance_item_id)
            if target_item.room_stage != target_room_stage:
                raise ValueError("Target acceptance item does not belong to the target room stage.")

        request = self.requests.create(
            project_id=project_id,
            source_room_stage=source_room_stage,
            target_room_stage=target_room_stage,
            severity=normalized_severity,
            reason=normalized_reason,
            expected_fix=normalized_expected_fix,
            status="open",
            source_acceptance_item_id=source_acceptance_item_id,
            target_acceptance_item_id=target_acceptance_item_id,
            source_chain_id=source_chain_id,
            source_packet_id=source_packet_id,
        )

        if target_item is None:
            target_item = self.acceptance.create_rollback_item(
                project_id=project_id,
                room_stage=target_room_stage,
                rollback_id=request.rollback_id,
                title=self._generated_item_title(source_room_stage, target_room_stage, source_item),
                supplemental_content=normalized_reason,
                expected_result=normalized_expected_fix,
                discussion_direction=self._generated_item_direction(source_room_stage),
                acceptance_criteria=[
                    {
                        "rollback_id": request.rollback_id,
                        "severity": normalized_severity,
                        "source_room_stage": source_room_stage,
                    }
                ],
            )
            request = self.requests.update(
                request.rollback_id,
                target_acceptance_item_id=target_item.item_id,
            ) or request
        elif normalized_severity == "hard" and target_item.status == "completed":
            self.acceptance.reopen_item(target_item.item_id)

        return request

    def get(self, rollback_id: str) -> Optional[RollbackRequest]:
        return self.requests.get(rollback_id)

    def list_project_requests(self, project_id: str, *, include_archived: bool = True) -> list[RollbackRequest]:
        return self.requests.list_by_project(project_id, include_archived=include_archived)

    def open_requests(self, project_id: str) -> list[RollbackRequest]:
        return [request for request in self.list_project_requests(project_id, include_archived=False) if request.status == "open"]

    def open_blocking_requests(self, project_id: str) -> list[RollbackRequest]:
        return [
            request
            for request in self.open_requests(project_id)
            if request.severity == "hard"
        ]

    def focus_room_stage(self, project_id: str) -> str | None:
        blockers = self.open_blocking_requests(project_id)
        if not blockers:
            return None
        blockers.sort(key=lambda request: (room_stage_rank(request.target_room_stage), request.created_at))
        return blockers[0].target_room_stage

    def summarize_project_requests(self, project_id: str) -> dict:
        requests = self.list_project_requests(project_id, include_archived=False)
        open_requests = [request for request in requests if request.status == "open"]
        open_hard = [request for request in open_requests if request.severity == "hard"]
        open_soft = [request for request in open_requests if request.severity == "soft"]
        blocking_room_stages: list[str] = []
        for request in sorted(open_hard, key=lambda item: (room_stage_rank(item.target_room_stage), item.created_at)):
            if request.target_room_stage not in blocking_room_stages:
                blocking_room_stages.append(request.target_room_stage)
        return {
            "total": len(requests),
            "open_total": len(open_requests),
            "open_hard": len(open_hard),
            "open_soft": len(open_soft),
            "blocking_room_stages": blocking_room_stages,
            "blocking_target_room_stage": blocking_room_stages[0] if blocking_room_stages else None,
        }

    def resolve_request(
        self,
        rollback_id: str,
        *,
        resolution_note: str = "",
    ) -> RollbackRequest:
        request = self.requests.get(rollback_id)
        if request is None:
            raise ValueError(f"Unknown rollback request: {rollback_id}")
        if request.status != "open":
            raise ValueError("Only open rollback requests can be resolved.")

        target_item = self.acceptance.get_item(request.target_acceptance_item_id) if request.target_acceptance_item_id else None
        if (
            target_item is not None
            and target_item.source_type == "rollback"
            and target_item.source_key == f"rollback:{request.rollback_id}"
            and target_item.status != "archived"
        ):
            self.acceptance.archive_item(target_item.item_id)

        resolved_at = datetime.now().isoformat()
        updated = self.requests.update(
            rollback_id,
            status="resolved",
            resolution_note=str(resolution_note or "").strip(),
            resolved_at=resolved_at,
        )
        if updated is None:
            raise ValueError(f"Unknown rollback request: {rollback_id}")
        return updated

    def resolve_from_completed_target_item(self, target_acceptance_item_id: str) -> tuple[RollbackRequest | None, str | None]:
        for request in self.requests.list_open_by_target_acceptance_item(target_acceptance_item_id):
            resolved = self.resolve_request(
                request.rollback_id,
                resolution_note="Resolved automatically after upstream rollback item completion.",
            )
            next_focus = self.focus_room_stage(request.project_id) or request.source_room_stage
            return resolved, next_focus
        return None, None

    def archive_request(self, rollback_id: str, *, resolution_note: str = "") -> RollbackRequest:
        request = self.requests.get(rollback_id)
        if request is None:
            raise ValueError(f"Unknown rollback request: {rollback_id}")
        updated = self.requests.update(
            rollback_id,
            status="archived",
            resolution_note=str(resolution_note or "").strip(),
        )
        if updated is None:
            raise ValueError(f"Unknown rollback request: {rollback_id}")
        return updated
