from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from agentflow.id_generator import IDGenerator

from .agent_services import AgentRegistryService
from .models import AgentProfile, Room, WorkflowStateRecord
from .presets import DEFAULT_ROOM_SPECS, slugify
from .workflow import WorkflowState, workflow_room_stage
from ..storage.repositories import (
    RoomMemberRepository,
    RoomRepository,
    RoomThreadRepository,
    WorkflowStateRepository,
)

ROOM_STAGE_ORDER = {
    "stage1_world": 0,
    "stage2_outline": 1,
    "stage3_director": 2,
}

SYSTEM_ROOM_SORT_ORDER = {
    "stage1_world": 100,
    "stage2_outline": 200,
    "stage3_director": 300,
}


def room_stage_rank(stage: str) -> int:
    return ROOM_STAGE_ORDER.get(stage, 0)


class RoomService:
    def __init__(self, rooms: RoomRepository, room_members: RoomMemberRepository, agents: AgentRegistryService):
        self.rooms = rooms
        self.room_members = room_members
        self.agents = agents

    def ensure_default_rooms(self, project_id: str) -> list[Room]:
        self.agents.ensure_builtin_agents(project_id)
        existing = {room.stage: room for room in self.rooms.list_by_project(project_id)}
        created: list[Room] = []
        for spec in DEFAULT_ROOM_SPECS:
            owner = self.agents.get_agent_by_name(project_id, spec["owner_agent_name"])
            if owner is None:
                raise ValueError(f"Builtin owner agent missing for room bootstrap: {spec['owner_agent_name']}")
            room = existing.get(spec["stage"])
            if room is None:
                room = self.rooms.create(
                    project_id=project_id,
                    stage=spec["stage"],
                    title=spec["title"],
                    description=spec["description"],
                    owner_agent_id=owner.agent_id,
                    sort_order=SYSTEM_ROOM_SORT_ORDER.get(spec["stage"]),
                )
                created.append(room)
            self.room_members.add_member(room.room_id, owner.agent_id, role="owner")
        return created

    def create_room(
        self,
        project_id: str,
        title: str,
        description: str = "",
        owner_agent_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> Room:
        self.ensure_default_rooms(project_id)
        owner = self.agents.get_agent(owner_agent_id) if owner_agent_id else self.agents.get_agent_by_name(project_id, "world_spirit_agent")
        if owner is None or owner.project_id != project_id:
            raise ValueError("Unknown owner agent for project.")
        normalized_title = title.strip()
        if not normalized_title:
            raise ValueError("Room title cannot be empty.")
        requested_stage = stage or f"custom_{slugify(normalized_title)}"
        existing_stages = {room.stage for room in self.rooms.list_by_project(project_id)}
        if requested_stage in existing_stages:
            index = 2
            while f"{requested_stage}_{index}" in existing_stages:
                index += 1
            requested_stage = f"{requested_stage}_{index}"
        room = self.rooms.create(
            project_id=project_id,
            stage=requested_stage,
            title=normalized_title,
            description=description.strip(),
            owner_agent_id=owner.agent_id,
        )
        self.room_members.add_member(room.room_id, owner.agent_id, role="owner")
        return room

    def list_rooms(self, project_id: str) -> list[Room]:
        return self.rooms.list_by_project(project_id)

    def reorder_rooms(self, project_id: str, ordered_room_ids: list[str]) -> list[Room]:
        self.ensure_default_rooms(project_id)
        return self.rooms.reorder(project_id, ordered_room_ids)

    def get_room_by_stage(self, project_id: str, stage: str) -> Optional[Room]:
        return self.rooms.get_by_stage(project_id, stage)

    def list_room_members(self, room_id: str) -> list[AgentProfile]:
        profiles: list[AgentProfile] = []
        for membership in self.room_members.list_members(room_id):
            profile = self.agents.get_agent(membership.agent_id)
            if profile is not None:
                profiles.append(profile)
        return profiles

    def list_invitable_agents(self, project_id: str, room_id: str) -> list[AgentProfile]:
        member_ids = {membership.agent_id for membership in self.room_members.list_members(room_id)}
        return [
            agent
            for agent in self.agents.list_project_agents(project_id)
            if agent.agent_id not in member_ids and agent.kind != "meta"
        ]

    def invite_agent(self, project_id: str, stage: str, agent_id: str, role: str = "member") -> "RoomInviteResult":
        room = self.get_room_by_stage(project_id, stage)
        if room is None:
            raise ValueError(f"Unknown room stage: {stage}")
        agent = self.agents.get_agent(agent_id)
        if agent is None or agent.project_id != project_id:
            raise ValueError(f"Unknown agent_id for project: {agent_id}")
        already_member = self.room_members.has_member(room.room_id, agent_id)
        self.room_members.add_member(room.room_id, agent_id, role=role)
        return RoomInviteResult(agent=agent, room=room, role=role, added=not already_member)


@dataclass
class RoomInviteResult:
    agent: AgentProfile
    room: Room
    role: str
    added: bool

    @property
    def already_member(self) -> bool:
        return not self.added


class WorkflowStateService:
    def __init__(self, workflow_states: WorkflowStateRepository):
        self.workflow_states = workflow_states

    def get(self, project_id: str) -> Optional[WorkflowStateRecord]:
        return self.workflow_states.get(project_id)

    def upsert(
        self,
        project_id: str,
        workflow: WorkflowState,
        active_room_stage: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> WorkflowStateRecord:
        return self.workflow_states.upsert(
            project_id=project_id,
            current_stage=workflow.stage,
            active_room_stage=active_room_stage or workflow_room_stage(workflow),
            status="active",
            metadata=metadata,
        )


class RoomThreadService:
    def __init__(self, room_threads: RoomThreadRepository):
        self.room_threads = room_threads

    def get_by_stage(self, project_id: str, stage: str):
        return self.room_threads.get_by_project_stage(project_id, stage)

    def ensure_thread(self, room: Room, chain_id: Optional[str] = None) -> None:
        existing = self.room_threads.get(room.room_id)
        if existing is not None:
            return
        self.room_threads.upsert(
            room_id=room.room_id,
            project_id=room.project_id,
            stage=room.stage,
            current_chain_id=chain_id or IDGenerator.generate_chain_id(),
        )

    def switch_chain(
        self,
        room: Room,
        current_chain_id: str,
        previous_chain_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> None:
        self.room_threads.upsert(
            room_id=room.room_id,
            project_id=room.project_id,
            stage=room.stage,
            current_chain_id=current_chain_id,
            previous_chain_id=previous_chain_id,
            metadata=metadata,
        )


__all__ = [
    "ROOM_STAGE_ORDER",
    "SYSTEM_ROOM_SORT_ORDER",
    "RoomInviteResult",
    "RoomService",
    "RoomThreadService",
    "WorkflowStateService",
    "room_stage_rank",
]
