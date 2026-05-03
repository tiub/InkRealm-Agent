from __future__ import annotations

from typing import Optional

from ..storage.repositories import (
    DiscussionMessageRepository,
    DiscussionSessionRepository,
    SourceProvenanceRepository,
)


class DiscussionService:
    def __init__(self, sessions: DiscussionSessionRepository, messages: DiscussionMessageRepository):
        self.sessions = sessions
        self.messages = messages

    def create_session(
        self,
        *,
        project_id: str,
        room_stage: str,
        acceptance_item_id: str,
        host_agent: str,
        topic: str = "",
        revision_of: Optional[str] = None,
    ):
        return self.sessions.create(
            project_id=project_id,
            room_stage=room_stage,
            acceptance_item_id=acceptance_item_id,
            host_agent=host_agent,
            topic=topic,
            revision_of=revision_of,
        )

    def invite_participant(self, session_id: str, agent_name: str):
        session = self.sessions.get(session_id)
        if session is None:
            raise ValueError(f"Unknown discussion session: {session_id}")
        if agent_name not in session.participants:
            participants = list(session.participants) + [agent_name]
            new_status = "in_progress" if session.status == "inviting" else session.status
            return self.sessions.update(session_id, participants=participants, status=new_status)
        return session

    def record_message(
        self,
        session_id: str,
        agent_name: str,
        content: str,
        message_type: str,
        packet_id: Optional[str] = None,
    ):
        session = self.sessions.get(session_id)
        if session is None:
            raise ValueError(f"Unknown discussion session: {session_id}")
        msg = self.messages.create(
            discussion_session_id=session_id,
            project_id=session.project_id,
            agent_name=agent_name,
            content=content,
            message_type=message_type,
            packet_id=packet_id,
        )
        if message_type == "specialist_reply":
            self.sessions.update(session_id, round_count=session.round_count + 1)
        return msg

    def conclude_session(self, session_id: str, summary: str):
        return self.sessions.conclude(session_id, summary)

    def get_active_session(self, project_id: str, room_stage: str):
        return self.sessions.get_active(project_id, room_stage)

    def get_by_acceptance_item(self, item_id: str):
        return self.sessions.get_by_acceptance_item(item_id)

    def list_messages(self, session_id: str):
        return self.messages.list_by_session(session_id)


class ProvenanceService:
    def __init__(self, provenance: SourceProvenanceRepository, discussions: DiscussionService):
        self.provenance = provenance
        self.discussions = discussions

    def auto_create_provenance(self, artifact_id: str, project_id: str, room_stage: str):
        session = self.discussions.sessions.get_active(project_id, room_stage)
        if session is None:
            all_sessions = self.discussions.sessions.list_by_project(project_id)
            concluded = [s for s in all_sessions if s.room_stage == room_stage and s.status == "concluded"]
            session = concluded[-1] if concluded else None
        if session is None:
            return []

        msgs = self.discussions.messages.list_by_session(session.session_id)
        if not msgs:
            return []

        results = []
        for msg in msgs:
            if msg.message_type == "specialist_reply":
                snippet = msg.content[:200] if msg.content else ""
                prov = self.provenance.create(
                    project_id=project_id,
                    artifact_id=artifact_id,
                    section_path="content",
                    discussion_session_id=session.session_id,
                    agent_name=msg.agent_name,
                    message_snippet=snippet,
                    contribution_type="summary",
                    confidence=0.7,
                )
                results.append(prov)
        return results

    def list_by_artifact(self, artifact_id: str):
        return self.provenance.list_by_artifact(artifact_id)

    def list_by_discussion(self, session_id: str):
        return self.provenance.list_by_discussion(session_id)


__all__ = [
    "DiscussionService",
    "ProvenanceService",
]
