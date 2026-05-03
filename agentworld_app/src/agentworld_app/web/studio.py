from __future__ import annotations

from collections import deque
import ast
import hashlib
from datetime import datetime
from pathlib import Path
import re
import threading
import time
import uuid
from typing import Any, Callable, Optional

from agentflow import PacketType, get_chain_packets

from ..app import (
    AgentWorldBackend,
    _is_terminal_response_candidate,
    _is_visible_normal,
    _is_visible_response,
    count_normal_packets,
    wait_for_next_normal_packet,
    wait_for_next_normal_reply,
)
from ..config import AppConfig
from ..domain.review_policy import REVIEW_POLICY_METADATA_KEY, merge_review_policy, read_review_policy
from ..domain.room_services import room_stage_rank
from ..domain.workflow import WorkflowState, workflow_room_stage, workflow_stage_rank
from ..runtime.experience_packs import list_available_experience_packs
from ..runtime.agents import resolve_agent_runtime_config
from ..runtime.workspace_factory import NovelRuntime, build_runtime
from .session_state import ProjectSession
from .snapshot_builder import SnapshotBuilder


AGENT_ALIASES = {
    "world": "world_spirit_agent",
    "outline": "outline_agent",
    "chapter": "chapter_writer_agent",
    "director": "director_agent",
    "review": "acceptance_reviewer_agent",
    "reviewer": "acceptance_reviewer_agent",
    "复核": "acceptance_reviewer_agent",
    "评审": "acceptance_reviewer_agent",
}

ACCEPTANCE_REVIEWER_AGENT_NAME = "acceptance_reviewer_agent"
VISIBLE_META_AGENT_NAMES = {ACCEPTANCE_REVIEWER_AGENT_NAME}

MENTION_PATTERN = re.compile(r"@([^\s@，。！？；、：:（）()【】《》“”\"'‘’,.?!;]+)")


class AgentWorldStudio:
    def __init__(self, config: AppConfig):
        self.config = config
        self.backend = AgentWorldBackend(config)
        self._snapshot_builder = SnapshotBuilder(self.backend.services)
        self._sessions: dict[str, ProjectSession] = {}
        self._lock = threading.RLock()
        self._workspace_dir = self.config.data_dir / "workspaces"
        self._workspace_dir.mkdir(parents=True, exist_ok=True)
        self._runtime_error: str | None = None
        self.agent_runtime = None
        self._resolve_runtime()

    def _resolve_runtime(self) -> None:
        try:
            self.agent_runtime = resolve_agent_runtime_config(
                env_path=self.config.env_path,
                llm_factory=self.config.llm_factory,
            )
            self._runtime_error = None
        except ValueError as exc:
            self.agent_runtime = None
            self._runtime_error = str(exc)

    def close(self) -> None:
        with self._lock:
            for session in self._sessions.values():
                session.runtime.workspace.close()
            self._sessions.clear()
        self.backend.close()

    def _workspace_db_path(self, project_id: str) -> str:
        return str((self._workspace_dir / f"{project_id}.db").resolve())

    def _agent_signature(self, project_id: str) -> tuple[str, ...]:
        agents = self.backend.services.agent_registry_service.list_project_agents(project_id)
        return tuple(sorted(f"{agent.agent_id}:{agent.updated_at.isoformat()}" for agent in agents))

    def _ensure_runtime_available(self) -> None:
        if self.agent_runtime is None:
            raise RuntimeError(self._runtime_error or "Live runtime is not configured.")

    def _build_runtime(self, project_id: str) -> NovelRuntime:
        self._ensure_runtime_available()
        project = self.backend.get_project(project_id)
        if project is None:
            raise ValueError(f"Unknown project_id: {project_id}")
        return build_runtime(
            project=project,
            services=self.backend.services,
            workspace_db_path=self._workspace_db_path(project_id),
            agent_runtime=self.agent_runtime,
        )

    def _get_or_create_session(self, project_id: str) -> ProjectSession:
        with self._lock:
            session = self._sessions.get(project_id)
            signature = self._agent_signature(project_id)
            if session is not None and session.agent_signature == signature:
                return session
            if session is not None:
                session.runtime.workspace.close()
            new_session = ProjectSession(
                project_id=project_id,
                runtime=self._build_runtime(project_id),
                agent_signature=signature,
            )
            self._sessions[project_id] = new_session
            return new_session

    def _ensure_session_has_processor(self, project_id: str, session: ProjectSession, processor_name: str) -> ProjectSession:
        if session.runtime.workspace.get_processor(processor_name) is not None:
            return session

        refreshed = session
        for attempt in range(4):
            with self._lock:
                current = self._sessions.get(project_id)
                if current is refreshed:
                    refreshed.runtime.workspace.close()
                    self._sessions.pop(project_id, None)

            refreshed = self._get_or_create_session(project_id)
            if refreshed.runtime.workspace.get_processor(processor_name) is not None:
                return refreshed
            if attempt < 3:
                time.sleep(0.15)

        raise RuntimeError(f"Target processor is not available in runtime: {processor_name}")

    def _workflow(self, project_id: str) -> WorkflowState:
        return self.backend.services.compute_workflow(project_id)

    def _room_workflows(self, project_id: str) -> dict[str, WorkflowState]:
        return self.backend.services.compute_room_workflows(project_id)

    def _rollback_focus_stage(self, project_id: str) -> str | None:
        return self.backend.services.rollback_request_service.focus_room_stage(project_id)

    def _get_post(self, project_id: str, post_id: str | None):
        if not post_id:
            return None
        post = self.backend.services.channel_post_service.get_post(post_id)
        if post is None or post.project_id != project_id:
            raise ValueError(f"Unknown channel post for project: {post_id}")
        return post

    def _resolve_room_stage(
        self,
        project_id: str,
        room_stage: str | None = None,
        post_id: str | None = None,
    ) -> str:
        post = self._get_post(project_id, post_id)
        if post is not None:
            return post.room_stage
        if room_stage:
            return room_stage
        persisted = self.backend.services.workflow_state_service.get(project_id)
        if persisted is not None:
            return persisted.active_room_stage
        return workflow_room_stage(self._workflow(project_id))

    def _ensure_room_thread(self, project_id: str, stage: str):
        room = self.backend.services.room_service.get_room_by_stage(project_id, stage)
        if room is None:
            raise ValueError(f"Unknown room stage: {stage}")
        self.backend.services.room_thread_service.ensure_thread(room)
        thread = self.backend.services.room_thread_service.get_by_stage(project_id, stage)
        if thread is None:
            raise RuntimeError(f"Room thread missing for stage: {stage}")
        return room, thread

    def _resolve_chain(
        self,
        project_id: str,
        stage: str,
        chain_id: str | None = None,
        post_id: str | None = None,
    ) -> str:
        post = self._get_post(project_id, post_id)
        if post is not None:
            if chain_id and chain_id != post.current_chain_id:
                if chain_id == post.previous_chain_id:
                    return post.current_chain_id
                self.backend.services.channel_post_service.switch_post_chain(
                    post.post_id,
                    current_chain_id=chain_id,
                    previous_chain_id=post.current_chain_id,
                    metadata={"updated_by": "user"},
                )
                return chain_id
            return post.current_chain_id
        room, thread = self._ensure_room_thread(project_id, stage)
        if chain_id and chain_id != thread.current_chain_id:
            if chain_id == thread.previous_chain_id:
                return thread.current_chain_id
            for candidate_room in self.backend.services.room_service.list_rooms(project_id):
                candidate_thread = self.backend.services.room_thread_service.get_by_stage(project_id, candidate_room.stage)
                if candidate_thread is None:
                    continue
                if (
                    chain_id in {candidate_thread.current_chain_id, candidate_thread.previous_chain_id}
                    and candidate_room.stage != stage
                ):
                    return thread.current_chain_id
            self.backend.services.room_thread_service.switch_chain(
                room,
                current_chain_id=chain_id,
                previous_chain_id=thread.current_chain_id,
                metadata={"updated_by": "user"},
            )
            return chain_id
        return thread.current_chain_id

    def _sync_rollover(
        self,
        project_id: str,
        stage: str,
        runtime: NovelRuntime,
        chain_id: str,
        post_id: str | None = None,
    ) -> str:
        post = self._get_post(project_id, post_id)
        if post is not None:
            next_chain_id = chain_id
            for packet in get_chain_packets(runtime.workspace, chain_id):
                rollover_to = packet.get_metadata("rollover_to_chain")
                if rollover_to:
                    next_chain_id = str(rollover_to)
            if next_chain_id != post.current_chain_id:
                self.backend.services.channel_post_service.switch_post_chain(
                    post.post_id,
                    current_chain_id=next_chain_id,
                    previous_chain_id=post.current_chain_id,
                    metadata={"updated_by": "rollover"},
                )
            return next_chain_id
        room, thread = self._ensure_room_thread(project_id, stage)
        next_chain_id = chain_id
        for packet in get_chain_packets(runtime.workspace, chain_id):
            rollover_to = packet.get_metadata("rollover_to_chain")
            if rollover_to:
                next_chain_id = str(rollover_to)
        if next_chain_id != thread.current_chain_id:
            self.backend.services.room_thread_service.switch_chain(
                room,
                current_chain_id=next_chain_id,
                previous_chain_id=thread.current_chain_id,
                metadata={"updated_by": "rollover"},
            )
        return next_chain_id

    def _normalize_mention_key(self, value: str) -> str:
        normalized = re.sub(r"\s+", "", value.strip().lower())
        return normalized

    def _mention_candidates_for_agent(self, agent_name: str, label: str | None = None) -> list[str]:
        normalized = self._normalize_mention_key(agent_name)
        if not normalized:
            return []
        variants = [normalized]
        if normalized.endswith("_agent"):
            variants.append(normalized[: -len("_agent")])
        alias_variant = normalized.replace("world_spirit_agent", "world").replace("chapter_writer_agent", "chapter")
        if alias_variant not in variants:
            variants.append(alias_variant)
        normalized_label = self._normalize_mention_key(label or "")
        if normalized_label and normalized_label not in variants:
            variants.append(normalized_label)
        return variants

    def _mention_target_map(
        self,
        project_id: str,
        stage: str,
        *,
        allow_project_agents: bool,
        runtime: NovelRuntime | None = None,
        chain_id: str | None = None,
    ) -> dict[str, str]:
        target_map = dict(AGENT_ALIASES)
        room = self.backend.services.room_service.get_room_by_stage(project_id, stage)
        member_ids: set[str] = set()
        if room is not None:
            member_ids = {
                profile.agent_id
                for profile in self.backend.services.room_service.list_room_members(room.room_id)
            }

        for profile in self.backend.services.agent_registry_service.list_project_agents(project_id):
            if profile.kind == "meta" and profile.name not in VISIBLE_META_AGENT_NAMES:
                continue
            if not allow_project_agents and profile.agent_id not in member_ids and profile.name not in AGENT_ALIASES.values():
                continue
            for candidate in self._mention_candidates_for_agent(profile.name, profile.label):
                target_map.setdefault(candidate, profile.name)
        for candidate, target in self._recent_mention_target_map(runtime, chain_id).items():
            target_map.setdefault(candidate, target)
        return target_map

    def _register_recent_agent_target(self, target_map: dict[str, str], payload: object) -> None:
        if not isinstance(payload, dict):
            return
        agent_name = str(payload.get("name") or "").strip()
        if not agent_name:
            return
        agent_label = str(payload.get("label") or "").strip()
        for candidate in self._mention_candidates_for_agent(agent_name, agent_label or None):
            target_map.setdefault(candidate, agent_name)

    def _recent_mention_target_map(
        self,
        runtime: NovelRuntime | None,
        chain_id: str | None,
    ) -> dict[str, str]:
        if runtime is None or not chain_id:
            return {}

        target_map: dict[str, str] = {}
        for packet in get_chain_packets(runtime.workspace, chain_id)[-80:]:
            if packet.type != PacketType.RESPONSE:
                continue
            tool_name = packet.get_metadata("tool_name")
            if not isinstance(tool_name, str):
                continue
            if tool_name in {"create_project_agent", "invite_agent_to_room"}:
                if isinstance(packet.content, dict):
                    self._register_recent_agent_target(target_map, packet.content.get("agent"))
                continue
            if tool_name != "ensure_specialist_agent" or not isinstance(packet.content, dict):
                continue
            for key in ("created_agents", "invited_agents", "already_member_agents"):
                raw_agents = packet.content.get(key)
                if not isinstance(raw_agents, list):
                    continue
                for candidate in raw_agents:
                    self._register_recent_agent_target(target_map, candidate)
        return target_map

    def _resolve_target_mention(
        self,
        project_id: str,
        stage: str,
        message: str,
        *,
        allow_project_agents: bool,
        runtime: NovelRuntime | None = None,
        chain_id: str | None = None,
    ) -> tuple[str | None, str, str]:
        stripped = message.strip()
        if not stripped:
            return None, "", ""

        target_map = self._mention_target_map(
            project_id,
            stage,
            allow_project_agents=allow_project_agents,
            runtime=runtime,
            chain_id=chain_id,
        )
        for match in MENTION_PATTERN.finditer(stripped):
            alias = self._normalize_mention_key(match.group(1))
            target = target_map.get(alias)
            if target is None:
                continue
            dispatch_message = f"{stripped[:match.start()]} {stripped[match.end():]}".strip()
            dispatch_message = re.sub(r"\s+", " ", dispatch_message)
            return target, dispatch_message or stripped, stripped

        return None, stripped, stripped

    def _extract_relay_requests(
        self,
        project_id: str,
        stage: str,
        message: str,
        *,
        runtime: NovelRuntime | None = None,
        chain_id: str | None = None,
    ) -> list[tuple[str, str]]:
        stripped = str(message or "").strip()
        if not stripped:
            return []

        target_map = self._mention_target_map(
            project_id,
            stage,
            allow_project_agents=True,
            runtime=runtime,
            chain_id=chain_id,
        )
        lines = [line.strip() for line in stripped.splitlines()]
        relay_lines: list[tuple[int, str, str, str]] = []

        for index, line in enumerate(lines):
            if not line.startswith("@"):
                continue
            match = MENTION_PATTERN.match(line)
            if match is None:
                continue
            alias = self._normalize_mention_key(match.group(1))
            target = target_map.get(alias)
            if target is None:
                continue
            inline_message = re.sub(r"\s+", " ", line[match.end() :].strip())
            relay_lines.append((index, target, inline_message, line))

        if not relay_lines:
            return []

        first_index = relay_lines[0][0]
        last_index = relay_lines[-1][0]
        relay_block_is_contiguous = all(
            not lines[index] or lines[index].startswith("@") for index in range(first_index, last_index + 1)
        )
        shared_message = ""
        if relay_block_is_contiguous:
            shared_lines = [line for line in lines[last_index + 1 :] if line]
            shared_message = re.sub(r"\s+", " ", " ".join(shared_lines)).strip()

        requests: list[tuple[str, str]] = []
        for _, target, inline_message, raw_line in relay_lines:
            relay_message = inline_message or shared_message or raw_line
            requests.append((target, relay_message))
        return requests

    def _owner_for_stage(self, project_id: str, stage: str) -> str:
        room = self.backend.services.room_service.get_room_by_stage(project_id, stage)
        if room is None:
            return "world_spirit_agent"
        owner = self.backend.services.agent_registry_service.get_agent(room.owner_agent_id)
        return owner.name if owner is not None else "world_spirit_agent"

    def _resolve_acceptance_item(
        self,
        project_id: str,
        room_stage: str,
        acceptance_item_id: str | None = None,
        post_id: str | None = None,
        allow_room_default: bool = True,
    ) -> dict | None:
        acceptance_state = self.backend.services.build_acceptance_snapshot(project_id)
        room_items = acceptance_state["items_by_room"].get(room_stage, [])
        if acceptance_item_id:
            for item in room_items:
                if item["item_id"] == acceptance_item_id:
                    return item
            raise ValueError(f"Unknown acceptance_item_id for room: {acceptance_item_id}")

        if post_id:
            post = self._get_post(project_id, post_id)
            linked_item_id = post.acceptance_item_id if post is not None else None
            if not linked_item_id:
                return None
            for item in room_items:
                if item["item_id"] == linked_item_id:
                    return item
            return None

        if not allow_room_default:
            return None

        current_item_id = acceptance_state["summary_by_room"].get(room_stage, {}).get("current_item_id")
        if not current_item_id:
            return None
        for item in room_items:
            if item["item_id"] == current_item_id:
                return item
        return None

    def _acceptance_request_metadata(self, acceptance_item: dict | None) -> dict[str, object]:
        if acceptance_item is None:
            return {}
        if str(acceptance_item.get("source_type") or "").strip() == "rollback":
            return {}
        latest_result = acceptance_item.get("latest_result")
        if not isinstance(latest_result, dict):
            return {}
        result_id = str(latest_result.get("result_id") or "").strip()
        if not result_id:
            return {}
        return {
            "acceptance_requires_review_refresh": True,
            "acceptance_review_basis_result_id": result_id,
            "acceptance_review_basis_created_at": str(latest_result.get("created_at") or "").strip(),
        }

    def _infer_tool_execution_metadata(self, user_message: str) -> dict[str, object]:
        text = str(user_message or "").strip()
        if not text:
            return {}

        lowered = text.lower()
        has_blocker_escape = any(
            phrase in text or phrase in lowered
            for phrase in (
                "如果不能",
                "如果还不能",
                "如果现在还不能",
                "不行就",
                "缺什么",
                "缺少什么",
                "if you can't",
                "if you cannot",
                "if it can't",
                "if it cannot",
                "if this can't",
                "if this cannot",
                "missing",
                "what is missing",
            )
        )

        preferred_tool_name = ""
        requires_tool_first = False

        outline_creation_requested = (
            ("大纲" in text or "outline" in lowered)
            and any(
                phrase in text or phrase in lowered
                for phrase in (
                    "整理成正式",
                    "写成",
                    "扩写成",
                    "生成",
                    "补成",
                    "整理为",
                    "整理成",
                    "formal outline",
                    "official outline",
                    "write into",
                    "turn into",
                    "draft",
                    "create",
                )
            )
        )
        commit_requested = any(
            phrase in text or phrase in lowered
            for phrase in (
                "保存",
                "落库",
                "复核",
                "评审",
                "发起复核",
                "发起评审",
                "save",
                "persist",
                "request review",
                "start review",
                "review",
            )
        )
        if outline_creation_requested and commit_requested:
            preferred_tool_name = "save_production_doc"
            requires_tool_first = True

        if not requires_tool_first and not has_blocker_escape:
            if "complete_acceptance_item" in lowered or any(
                phrase in text or phrase in lowered
                for phrase in ("直接完结", "立即完结", "完结这条验收", "完结该验收", "complete acceptance", "complete this item")
            ):
                preferred_tool_name = "complete_acceptance_item"
                requires_tool_first = True
            elif "advance_story_stage" in lowered or any(
                phrase in text or phrase in lowered
                for phrase in ("推进阶段", "进入下一阶段", "切到下一阶段", "advance stage", "next stage")
            ):
                preferred_tool_name = "advance_story_stage"
                requires_tool_first = True
            elif "create_rollback_request" in lowered or any(
                phrase in text or phrase in lowered
                for phrase in ("创建 rollback", "创建回退", "发起回退", "发起打回", "create rollback", "open rollback")
            ):
                preferred_tool_name = "create_rollback_request"
                requires_tool_first = True
            elif "resolve_rollback_request" in lowered or any(
                phrase in text or phrase in lowered
                for phrase in ("解决 rollback", "关闭 rollback", "恢复下游", "解除回退", "resolve rollback", "close rollback")
            ):
                preferred_tool_name = "resolve_rollback_request"
                requires_tool_first = True

        if not requires_tool_first:
            return {}

        payload: dict[str, object] = {
            "force_tool_choice_required": True,
            "explicit_tool_action": True,
        }
        if preferred_tool_name:
            payload["preferred_tool_name"] = preferred_tool_name
        return payload

    def _build_internal_message(
        self,
        project_id: str,
        room_stage: str,
        user_message: str,
        acceptance_item_id: str | None = None,
        post_id: str | None = None,
        allow_room_default: bool = True,
        tool_execution_metadata: dict[str, object] | None = None,
    ) -> str:
        project = self.backend.get_project(project_id)
        room = self.backend.services.room_service.get_room_by_stage(project_id, room_stage)
        workflow = self._workflow(project_id)
        persisted = self.backend.services.workflow_state_service.get(project_id)
        acceptance_state = self.backend.services.build_acceptance_snapshot(project_id)
        room_acceptance_summary = acceptance_state["summary_by_room"].get(room_stage, {})
        project_acceptance_summary = acceptance_state["project_summary"]
        rollback_summary = self.backend.services.rollback_request_service.summarize_project_requests(project_id)
        workflow_target_room_stage = workflow_room_stage(workflow)
        current_focus_room_stage = (
            persisted.active_room_stage
            if persisted is not None and str(persisted.active_room_stage or "").strip()
            else workflow_target_room_stage
        )
        room_title = room.title if room is not None else room_stage
        room_description = room.description if room is not None else ""
        acceptance_item = self._resolve_acceptance_item(
            project_id,
            room_stage,
            acceptance_item_id=acceptance_item_id,
            post_id=post_id,
            allow_room_default=allow_room_default,
        )
        selected_post = self._get_post(project_id, post_id)
        acceptance_block = ""
        if acceptance_item is not None:
            criteria = acceptance_item.get("acceptance_criteria") or []
            latest_result = acceptance_item.get("latest_result") or {}
            criteria_lines = "\n".join(f"- {item}" for item in criteria if str(item).strip())
            acceptance_block = (
                f"\nacceptance_item_id={acceptance_item['item_id']} acceptance_item_title={acceptance_item['title']}"
                "\n<<ACCEPTANCE_ITEM>>\n"
                f"title={acceptance_item['title']}\n"
                f"status={acceptance_item['status']}\n"
                f"source_type={acceptance_item['source_type']}\n"
                f"supplemental_content={acceptance_item.get('supplemental_content', '')}\n"
                f"expected_result={acceptance_item.get('expected_result', '')}\n"
                f"discussion_direction={acceptance_item.get('discussion_direction', '')}\n"
                f"latest_result_summary={latest_result.get('summary', '')}\n"
            )
            if latest_result.get("result_id") and str(acceptance_item.get("source_type") or "").strip() != "rollback":
                acceptance_block += (
                    "fresh_review_required_before_complete=true\n"
                    "fresh_review_rule=当前这一轮用户反馈还没有自动纳入最新评审；若要完结该验收项或推进阶段，必须先重新 review_acceptance_result。\n"
                )
            if criteria_lines:
                acceptance_block += f"acceptance_criteria=\n{criteria_lines}\n"
            acceptance_block += "<<END_ACCEPTANCE_ITEM>>"
        public_materials = self.backend.services.channel_post_service.list_public_materials(project_id, include_archived=False)
        public_material_lines = [
            f"- [{material.domain}][{material.status}][v{material.current_version}] {material.title} / material_id={material.material_id}"
            for material in public_materials[:12]
            if material.status in {"active", "disputed"}
        ]
        room_posts = self.backend.services.channel_post_service.list_room_posts(project_id, room_stage, include_archived=False)
        room_post_lines = [
            f"- [{post.domain}][{post.status}] {post.title} / post_id={post.post_id}"
            for post in room_posts[:12]
        ]
        post_block = ""
        if selected_post is not None:
            post_block = (
                "\n<<CHANNEL_POST>>\n"
                f"post_id={selected_post.post_id}\n"
                f"domain={selected_post.domain}\n"
                f"status={selected_post.status}\n"
                f"title={selected_post.title}\n"
                f"proposer={selected_post.proposer_name}\n"
                f"motivation={selected_post.motivation}\n"
                f"impact_scope={selected_post.impact_scope}\n"
                f"alternatives={selected_post.alternatives}\n"
                f"risks={selected_post.risks}\n"
                f"existing_coverage={selected_post.existing_coverage}\n"
                f"linked_acceptance_item_id={selected_post.acceptance_item_id or ''}\n"
                f"linked_material_id={selected_post.published_material_id or selected_post.source_material_id or ''}\n"
                "<<END_CHANNEL_POST>>"
            )
        materials_block = ""
        if public_material_lines:
            materials_block = "\n<<PUBLIC_MATERIALS>>\n" + "\n".join(public_material_lines) + "\n<<END_PUBLIC_MATERIALS>>"
        posts_block = ""
        if room_post_lines:
            posts_block = "\n<<ROOM_POSTS>>\n" + "\n".join(room_post_lines) + "\n<<END_ROOM_POSTS>>"
        tool_policy_block = ""
        if tool_execution_metadata and bool(tool_execution_metadata.get("explicit_tool_action")):
            preferred_tool_name = str(tool_execution_metadata.get("preferred_tool_name") or "").strip()
            tool_policy_block = "\n<<TOOL_EXECUTION_POLICY>>\nexplicit_tool_action=true\n"
            if preferred_tool_name:
                tool_policy_block += f"preferred_first_tool={preferred_tool_name}\n"
            tool_policy_block += (
                "rule=本轮用户明确要求执行动作而不是继续讨论。若能执行，请先调用必要工具，再根据工具返回继续后续步骤；"
                "不要先口头声称“已经保存/已复核/已推进”。如果缺少前置条件，只能明确说明缺什么。\n"
                "<<END_TOOL_EXECUTION_POLICY>>"
            )
        return (
            f"<<ROOM_CONTEXT>> project_title={project.title if project else ''} "
            f"project_genre={project.genre if project else ''} "
            f"project_premise={project.premise if project else ''} "
            f"room_stage={room_stage} room_title={room_title} room_description={room_description} "
            f"workflow_stage={workflow.stage} "
            f"workflow_target_room_stage={workflow_target_room_stage} "
            f"current_focus_room_stage={current_focus_room_stage} "
            f"room_acceptance_open_items={room_acceptance_summary.get('open_items', 0)} "
            f"room_acceptance_current_item_id={room_acceptance_summary.get('current_item_id', '')} "
            f"room_acceptance_completed={room_acceptance_summary.get('is_completed', False)} "
            f"project_pending_acceptance_rooms={','.join(project_acceptance_summary.get('pending_room_stages', []))} "
            f"rollback_blocking_room_stage={rollback_summary.get('blocking_target_room_stage') or ''}"
            f"{acceptance_block}{post_block}{materials_block}{posts_block}{tool_policy_block}\n\n"
            f"{user_message.strip()}"
        )

    def _dispatch_request(
        self,
        runtime: NovelRuntime,
        *,
        chain_id: str,
        sender_id: str,
        content: str,
        target_processor: str,
        acceptance_item_id: str | None = None,
        display_content: str | None = None,
        hidden_from_snapshot: bool = False,
        extra_metadata: dict[str, object] | None = None,
    ) -> None:
        from agentflow import InfoPacket

        packet = InfoPacket(
            id=f"agentworld-{int(datetime.now().timestamp() * 1000)}-{uuid.uuid4().hex[:6]}",
            sender_id=sender_id,
            parent_id=None,
            chain_id=chain_id,
            content=content,
            type=PacketType.NORMAL,
            timestamp=datetime.now(),
        )
        packet.add_metadata("target_processor", target_processor)
        if acceptance_item_id:
            packet.add_metadata("acceptance_item_id", acceptance_item_id)
        if display_content is not None:
            packet.add_metadata("display_content", display_content)
        if hidden_from_snapshot:
            packet.add_metadata("hidden_from_snapshot", True)
        for key, value in (extra_metadata or {}).items():
            if value is None:
                continue
            packet.add_metadata(str(key), value)
        runtime.workspace.input(packet)

    def _is_empty_reply_error(self, exc: Exception) -> bool:
        return "智能体返回了空回复" in str(exc)

    def _recover_visible_reply_packet(
        self,
        runtime: NovelRuntime,
        chain_id: str,
        previous_packet_ids: set[str],
        sender_prefixes: list[str] | None = None,
    ):
        candidates = [
            packet
            for packet in get_chain_packets(runtime.workspace, chain_id)
            if packet.id not in previous_packet_ids
            and (
                (
                    _is_visible_normal(packet)
                    and str(packet.sender_id) not in {"user", "user_proxy_agent", "user_proxy"}
                    and (
                        sender_prefixes is None
                        or any(str(packet.sender_id).startswith(prefix) for prefix in sender_prefixes)
                    )
                )
                or (
                    _is_visible_response(packet)
                    and _is_terminal_response_candidate(packet)
                    and (
                        sender_prefixes is None
                        or any(str(packet.get_metadata("requester") or "").startswith(prefix) for prefix in sender_prefixes)
                    )
                )
            )
        ]
        if not candidates:
            return None
        return candidates[-1]

    def _follow_agent_mentions(
        self,
        *,
        session: ProjectSession,
        project_id: str,
        stage: str,
        chain_id: str,
        initial_packet,
        initial_target: str,
        timeout: float,
        acceptance_item_id: str | None,
    ):
        current_packet = initial_packet
        current_target = initial_target
        visited_targets = {initial_target}
        relay_queue = deque(
            self._extract_relay_requests(
                project_id,
                stage,
                str(current_packet.content),
                runtime=session.runtime,
                chain_id=chain_id,
            )
        )

        for _ in range(3):
            relay_target = None
            relay_message = ""
            while relay_queue:
                candidate_target, candidate_message = relay_queue.popleft()
                if candidate_target == current_target or candidate_target in visited_targets:
                    continue
                relay_target = candidate_target
                relay_message = candidate_message
                break

            if relay_target is None:
                break

            session = self._ensure_session_has_processor(project_id, session, relay_target)
            previous_count = count_normal_packets(session.runtime, chain_id, [relay_target])
            previous_error_ids = {
                packet.id
                for packet in get_chain_packets(session.runtime.workspace, chain_id)
                if packet.type == PacketType.ERROR
            }
            previous_packet_ids = {
                packet.id for packet in get_chain_packets(session.runtime.workspace, chain_id)
            }
            relay_request = self._build_internal_message(
                project_id,
                stage,
                relay_message,
                acceptance_item_id=acceptance_item_id,
                allow_room_default=acceptance_item_id is not None,
            )
            self._dispatch_request(
                session.runtime,
                chain_id=chain_id,
                sender_id=current_target,
                content=relay_request,
                target_processor=relay_target,
                acceptance_item_id=acceptance_item_id,
                hidden_from_snapshot=True,
                extra_metadata={"room_stage": stage},
            )
            current_packet = wait_for_next_normal_packet(
                session.runtime,
                chain_id=chain_id,
                previous_count=previous_count,
                timeout=timeout,
                sender_prefixes=[relay_target],
                max_total_timeout=max(timeout * 2, timeout + 20.0),
                existing_error_ids=previous_error_ids,
                existing_packet_ids=previous_packet_ids,
                allow_terminal_response=True,
            )
            current_target = relay_target
            visited_targets.add(relay_target)
            relay_queue.extend(
                self._extract_relay_requests(
                    project_id,
                    stage,
                    str(current_packet.content),
                    runtime=session.runtime,
                    chain_id=chain_id,
                )
            )

        return current_packet, session

    def _extract_stage_advance(self, runtime: NovelRuntime, chain_id: str, previous_packet_ids: set[str]) -> dict | None:
        for packet in get_chain_packets(runtime.workspace, chain_id):
            if packet.id in previous_packet_ids:
                continue
            if packet.type != PacketType.RESPONSE:
                continue
            if not str(packet.sender_id).startswith("advance_story_stage"):
                continue
            if isinstance(packet.content, dict):
                return packet.content
        return None

    def _extract_active_room_override(self, runtime: NovelRuntime, chain_id: str, previous_packet_ids: set[str]) -> str | None:
        for packet in get_chain_packets(runtime.workspace, chain_id):
            if packet.id in previous_packet_ids:
                continue
            if packet.type != PacketType.RESPONSE:
                continue
            if not isinstance(packet.content, dict):
                continue
            candidate = str(packet.content.get("active_room_stage") or "").strip()
            if not candidate:
                continue
            room = self.backend.services.room_service.get_room_by_stage(self._project_id_from_runtime(runtime), candidate)
            if room is not None:
                return candidate
        return None

    def _project_id_from_runtime(self, runtime: NovelRuntime) -> str:
        return runtime.project.project_id

    def _apply_stage_advance(self, project_id: str, payload: dict) -> str:
        current_stage = str(payload.get("from_stage") or "stage1_world")
        next_stage = str(payload.get("to_stage") or current_stage)
        room = self.backend.services.room_service.get_room_by_stage(project_id, next_stage)
        if room is None:
            return current_stage
        workflow = self._workflow(project_id)
        persisted = self.backend.services.workflow_state_service.get(project_id)
        room_stage_reviews: dict[str, dict] = {}
        if persisted is not None:
            raw_reviews = persisted.metadata.get("room_stage_reviews")
            if isinstance(raw_reviews, dict):
                room_stage_reviews = {
                    str(stage): dict(review)
                    for stage, review in raw_reviews.items()
                    if isinstance(review, dict)
                }
        room_stage_reviews[current_stage] = {
            "quality_score": payload.get("quality_score"),
            "quality_reason": payload.get("quality_reason"),
            "allowed": bool(payload.get("allowed")),
            "missing_items": list(payload.get("missing_items") or []),
            "checked_at": datetime.now().isoformat(),
            "review_score": payload.get("review_score"),
            "review_passed": payload.get("review_passed"),
            "review_reason": payload.get("review_reason"),
            "review_gaps": list(payload.get("review_gaps") or []),
            "basis_signature": payload.get("basis_signature"),
            "review_source": payload.get("review_source"),
        }
        effective_stage = next_stage if payload.get("allowed") else current_stage
        rollback_focus_stage = self._rollback_focus_stage(project_id)
        if rollback_focus_stage:
            effective_stage = rollback_focus_stage
        self.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage=effective_stage,
            metadata={"stage_advance": payload, "room_stage_reviews": room_stage_reviews},
        )
        focused_room = self.backend.services.room_service.get_room_by_stage(project_id, effective_stage) or room
        self.backend.services.room_thread_service.ensure_thread(focused_room)
        return effective_stage

    def _review_policy(self, project_id: str) -> dict[str, str]:
        persisted = self.backend.services.workflow_state_service.get(project_id)
        return read_review_policy(persisted.metadata if persisted is not None else None)

    def _room_stage_review(self, project_id: str, room_stage: str) -> dict | None:
        return self.backend.services.room_stage_reviews(project_id).get(room_stage)

    def _should_auto_request_acceptance_review(
        self,
        *,
        project_id: str,
        item_id: str | None,
        target_processor: str,
    ) -> bool:
        if not item_id or target_processor == ACCEPTANCE_REVIEWER_AGENT_NAME:
            return False
        policy = self._review_policy(project_id)
        if policy.get("granularity") != "per_item" or policy.get("trigger") != "auto":
            return False
        item = self.backend.services.acceptance_checklist_service.get_item(item_id)
        if item is None or item.status != "review_pending" or not item.latest_result_id:
            return False
        latest_result = self.backend.services.acceptance_checklist_service.results.get(item.latest_result_id)
        if latest_result is None:
            return False
        return True

    def _should_preflight_acceptance_review_refresh(
        self,
        *,
        item_id: str | None,
        room_stage: str,
        target_processor: str,
    ) -> bool:
        if not item_id or target_processor == ACCEPTANCE_REVIEWER_AGENT_NAME:
            return False
        item = self.backend.services.acceptance_checklist_service.get_item(item_id)
        if item is None or item.room_stage != room_stage or not item.latest_result_id:
            return False
        if item.status not in {"review_pending", "completed"}:
            return False
        latest_result = self.backend.services.acceptance_checklist_service.results.get(item.latest_result_id)
        if latest_result is None:
            return False
        return latest_result.review_passed is not None

    def _should_auto_request_room_stage_review(
        self,
        *,
        project_id: str,
        room_stage: str,
        target_processor: str,
    ) -> bool:
        if target_processor == ACCEPTANCE_REVIEWER_AGENT_NAME:
            return False
        policy = self._review_policy(project_id)
        if policy.get("granularity") != "per_room" or policy.get("trigger") != "auto":
            return False
        basis = self.backend.services.acceptance_checklist_service.build_room_review_basis(project_id, room_stage)
        if not basis["reviewable"]:
            return False
        review = self._room_stage_review(project_id, room_stage)
        if review is None:
            return True
        if not bool(review.get("is_current")):
            return True
        return review.get("review_passed") is None

    def _build_acceptance_review_request_message(
        self,
        *,
        item_title: str,
        note: str = "",
    ) -> str:
        instruction = (
            f"请围绕当前验收项「{item_title}」的最新结果做一次结构化复核。"
            "如果通过，就明确说明通过依据；如果不通过，就明确列出缺口和后续补齐方向。"
        )
        normalized_note = str(note or "").strip()
        if normalized_note:
            instruction += f" 补充说明：{normalized_note}"
        return instruction

    def _build_room_stage_review_request_message(
        self,
        *,
        room_stage: str,
        note: str = "",
    ) -> str:
        instruction = (
            f"请围绕当前频道「{room_stage}」做一次频道级结构化复核。"
            "重点判断当前频道是否已经整体收口，是否真的可以交接给下一个频道。"
            "如果通过，要明确说明交接依据；如果不通过，要列出 1 到 3 个最关键的频道级缺口。"
        )
        normalized_note = str(note or "").strip()
        if normalized_note:
            instruction += f" 补充说明：{normalized_note}"
        return instruction

    def _request_acceptance_review_sync(
        self,
        *,
        project_id: str,
        item_id: str,
        room_stage: str,
        chain_id: str,
        post_id: str | None = None,
        note: str = "",
    ) -> tuple[str, ProjectSession]:
        session = self._get_or_create_session(project_id)
        item = self.backend.services.acceptance_checklist_service.get_item(item_id)
        if item is None or item.project_id != project_id:
            raise ValueError(f"Unknown acceptance item for project: {item_id}")
        if item.room_stage != room_stage:
            raise ValueError("Acceptance item does not belong to the current room stage.")
        if not item.latest_result_id:
            raise ValueError("当前讨论项还没有阶段结果，不能发起复核。")

        review_message = self._build_internal_message(
            project_id,
            room_stage,
            self._build_acceptance_review_request_message(item_title=item.title, note=note),
            acceptance_item_id=item.item_id,
            post_id=post_id,
            allow_room_default=False,
        )
        previous_count = count_normal_packets(session.runtime, chain_id, [ACCEPTANCE_REVIEWER_AGENT_NAME])
        previous_error_ids = {
            packet.id
            for packet in get_chain_packets(session.runtime.workspace, chain_id)
            if packet.type == PacketType.ERROR
        }
        previous_packet_ids = {
            packet.id for packet in get_chain_packets(session.runtime.workspace, chain_id)
        }
        self._dispatch_request(
            session.runtime,
            chain_id=chain_id,
            sender_id="workflow_orchestrator",
            content=review_message,
            target_processor=ACCEPTANCE_REVIEWER_AGENT_NAME,
            acceptance_item_id=item.item_id,
            hidden_from_snapshot=True,
            extra_metadata={"review_request_source": "channel_review"},
        )
        review_packet = wait_for_next_normal_packet(
            session.runtime,
            chain_id=chain_id,
            previous_count=previous_count,
            timeout=30.0,
            sender_prefixes=[ACCEPTANCE_REVIEWER_AGENT_NAME],
            max_total_timeout=60.0,
            existing_error_ids=previous_error_ids,
            existing_packet_ids=previous_packet_ids,
            allow_terminal_response=True,
        )
        return str(review_packet.content), self._get_or_create_session(project_id)

    def _request_room_stage_review_sync(
        self,
        *,
        project_id: str,
        room_stage: str,
        chain_id: str,
        post_id: str | None = None,
        note: str = "",
    ) -> tuple[str, ProjectSession]:
        session = self._get_or_create_session(project_id)
        basis = self.backend.services.acceptance_checklist_service.build_room_review_basis(project_id, room_stage)
        if not basis["reviewable"]:
            raise ValueError("当前频道还有未完成讨论项，不能发起频道复核。")

        review_message = self._build_internal_message(
            project_id,
            room_stage,
            self._build_room_stage_review_request_message(room_stage=room_stage, note=note),
            acceptance_item_id=None,
            post_id=post_id,
            allow_room_default=False,
        )
        previous_count = count_normal_packets(session.runtime, chain_id, [ACCEPTANCE_REVIEWER_AGENT_NAME])
        previous_error_ids = {
            packet.id
            for packet in get_chain_packets(session.runtime.workspace, chain_id)
            if packet.type == PacketType.ERROR
        }
        previous_packet_ids = {
            packet.id for packet in get_chain_packets(session.runtime.workspace, chain_id)
        }
        self._dispatch_request(
            session.runtime,
            chain_id=chain_id,
            sender_id="workflow_orchestrator",
            content=review_message,
            target_processor=ACCEPTANCE_REVIEWER_AGENT_NAME,
            hidden_from_snapshot=True,
            extra_metadata={"review_request_source": "room_review", "room_stage_review": True},
        )
        review_packet = wait_for_next_normal_packet(
            session.runtime,
            chain_id=chain_id,
            previous_count=previous_count,
            timeout=30.0,
            sender_prefixes=[ACCEPTANCE_REVIEWER_AGENT_NAME],
            max_total_timeout=60.0,
            existing_error_ids=previous_error_ids,
            existing_packet_ids=previous_packet_ids,
            allow_terminal_response=True,
        )
        return str(review_packet.content), self._get_or_create_session(project_id)

    def _should_preflight_action_review_refresh(
        self,
        *,
        item_id: str | None,
        room_stage: str,
        target_processor: str,
        preferred_tool_name: str,
    ) -> bool:
        if preferred_tool_name not in {"complete_acceptance_item", "advance_story_stage"}:
            return False
        return self._should_preflight_acceptance_review_refresh(
            item_id=item_id,
            room_stage=room_stage,
            target_processor=target_processor,
        )

    def _preflight_action_review_refresh(
        self,
        *,
        project_id: str,
        chain_id: str,
        room_stage: str,
        target_processor: str,
        acceptance_item_id: str | None,
        post_id: str | None,
        preferred_tool_name: str,
        note: str,
    ) -> tuple[ProjectSession, str, dict | None, str | None, dict[str, object]]:
        session = self._get_or_create_session(project_id)
        resolved_acceptance_item = self._resolve_acceptance_item(
            project_id,
            room_stage,
            acceptance_item_id=acceptance_item_id,
            post_id=post_id,
            allow_room_default=acceptance_item_id is not None or post_id is not None,
        )
        resolved_acceptance_item_id = resolved_acceptance_item["item_id"] if resolved_acceptance_item is not None else None
        if not self._should_preflight_action_review_refresh(
            item_id=resolved_acceptance_item_id,
            room_stage=room_stage,
            target_processor=target_processor,
            preferred_tool_name=preferred_tool_name,
        ):
            return session, chain_id, resolved_acceptance_item, resolved_acceptance_item_id, {}
        assert resolved_acceptance_item_id is not None
        self._request_acceptance_review_sync(
            project_id=project_id,
            item_id=resolved_acceptance_item_id,
            room_stage=room_stage,
            chain_id=chain_id,
            post_id=post_id,
            note=note,
        )
        session = self._get_or_create_session(project_id)
        refreshed_chain_id = self._sync_rollover(project_id, room_stage, session.runtime, chain_id, post_id=post_id)
        refreshed_acceptance_item = self._resolve_acceptance_item(
            project_id,
            room_stage,
            acceptance_item_id=acceptance_item_id,
            post_id=post_id,
            allow_room_default=acceptance_item_id is not None or post_id is not None,
        )
        refreshed_acceptance_item_id = (
            refreshed_acceptance_item["item_id"] if refreshed_acceptance_item is not None else None
        )
        refreshed_acceptance_request_metadata = {
            **self._acceptance_request_metadata(refreshed_acceptance_item),
            "acceptance_review_refreshed_for_request": True,
            "acceptance_review_refreshed_item_id": refreshed_acceptance_item_id,
        }
        return (
            session,
            refreshed_chain_id,
            refreshed_acceptance_item,
            refreshed_acceptance_item_id,
            refreshed_acceptance_request_metadata,
        )

    def _send_message_sync(
        self,
        project_id: str,
        message: str,
        *,
        chain_id: str | None = None,
        timeout: float = 60.0,
        room_stage: str | None = None,
        post_id: str | None = None,
        sender_id: str = "user",
        acceptance_item_id: str | None = None,
        bypass_chapter_execution_gate: bool = False,
        acceptance_request_metadata_override: dict[str, object] | None = None,
    ) -> dict:
        session = self._get_or_create_session(project_id)
        post = self._get_post(project_id, post_id)
        stage = self._resolve_room_stage(project_id, room_stage, post_id=post_id)
        active_chain_id = self._resolve_chain(project_id, stage, chain_id, post_id=post_id)
        workflow = self._workflow(project_id)
        acceptance_state = self.backend.services.build_acceptance_snapshot(project_id)
        rollback_summary = self.backend.services.rollback_request_service.summarize_project_requests(project_id)
        progression = self.backend.services.compute_progression_state(
            project_id,
            workflow=workflow,
            acceptance_state=acceptance_state,
            rollback_summary=rollback_summary,
        )
        explicit_target, cleaned_message, display_message = self._resolve_target_mention(
            project_id,
            stage,
            message,
            allow_project_agents=True,
        )
        target_processor = explicit_target or self._owner_for_stage(project_id, stage)
        chapter_execution_targets = {"chapter_writer_agent"}
        blocked_execution_target = (
            not bypass_chapter_execution_gate
            and target_processor in chapter_execution_targets
            and not bool(progression.get("chapter_execution_allowed"))
        )
        if blocked_execution_target:
            blocking_stage = str(progression.get("blocking_room_stage") or stage).strip() or stage
            blocking_item_id = progression.get("blocking_item_id")
            room = self.backend.services.room_service.get_room_by_stage(project_id, blocking_stage)
            room_label = room.title if room is not None else blocking_stage
            blocking_message = workflow.chapter_gate.get("blocking_message") or workflow.stage_gate.get("blocking_message")
            current_item = None
            if blocking_item_id:
                current_item = next(
                    (
                        item
                        for item in acceptance_state["items_by_room"].get(blocking_stage, [])
                        if item.get("item_id") == blocking_item_id
                    ),
                    None,
                )
            item_title = str((current_item or {}).get("title") or "").strip()
            reply = f"当前还不能进入正文执行，需先完成 {room_label} 的阶段收口。"
            if blocking_message:
                reply = f"当前还不能进入正文执行：{blocking_message}"
            if item_title:
                reply += f" 当前卡在「{item_title}」。"
            snapshot = self._snapshot_builder.build_snapshot(
                runtime=session.runtime,
                project_id=project_id,
                chain_id=active_chain_id,
                current_room_stage=blocking_stage,
                current_post_id=post_id,
            )
            diagnostics = {
                "target_processor": target_processor,
                "blocking_reason": workflow.chapter_gate.get("blocking_reason") or workflow.stage_gate.get("blocking_reason") or "acceptance_blocked",
                "blocking_message": reply,
                "snapshot_ms": 0,
                "snapshot": self._build_snapshot_diagnostics(snapshot),
            }
            return {
                "project_id": project_id,
                "chain_id": active_chain_id,
                "post_id": post_id,
                "acceptance_item_id": acceptance_item_id,
                "reply": reply,
                "snapshot": snapshot,
                "diagnostics": diagnostics,
            }
        allow_room_default_acceptance = acceptance_item_id is not None or post_id is not None
        resolved_acceptance_item = self._resolve_acceptance_item(
            project_id,
            stage,
            acceptance_item_id=acceptance_item_id,
            post_id=post_id,
            allow_room_default=allow_room_default_acceptance,
        )
        resolved_acceptance_item_id = resolved_acceptance_item["item_id"] if resolved_acceptance_item is not None else None
        if (
            explicit_target == ACCEPTANCE_REVIEWER_AGENT_NAME
            and resolved_acceptance_item_id is None
            and self._review_policy(project_id).get("granularity") == "per_room"
        ):
            reply, session = self._request_room_stage_review_sync(
                project_id=project_id,
                room_stage=stage,
                chain_id=active_chain_id,
                post_id=post_id,
                note=cleaned_message or display_message or message,
            )
            snapshot = self._snapshot_builder.build_snapshot(
                runtime=session.runtime,
                project_id=project_id,
                chain_id=active_chain_id,
                current_room_stage=stage,
                current_post_id=post_id,
            )
            return {
                "project_id": project_id,
                "chain_id": active_chain_id,
                "post_id": post_id,
                "acceptance_item_id": None,
                "reply": reply,
                "snapshot": snapshot,
            }
        acceptance_request_metadata = self._acceptance_request_metadata(resolved_acceptance_item)
        if resolved_acceptance_item is not None and resolved_acceptance_item["status"] in {"pending", "discussing"}:
            assert resolved_acceptance_item_id is not None
            self.backend.services.acceptance_checklist_service.mark_discussing(resolved_acceptance_item_id)
        tool_execution_metadata = self._infer_tool_execution_metadata(display_message or message)
        preferred_tool_name = str(tool_execution_metadata.get("preferred_tool_name") or "").strip()
        session, active_chain_id, resolved_acceptance_item, resolved_acceptance_item_id, refreshed_acceptance_request_metadata = self._preflight_action_review_refresh(
            project_id=project_id,
            chain_id=active_chain_id,
            room_stage=stage,
            target_processor=target_processor,
            acceptance_item_id=acceptance_item_id,
            post_id=post_id,
            preferred_tool_name=preferred_tool_name,
            note="用户已给出新反馈，执行前先刷新当前验收复核",
        )
        acceptance_request_metadata = acceptance_request_metadata_override or refreshed_acceptance_request_metadata or self._acceptance_request_metadata(resolved_acceptance_item)
        request_message = self._build_internal_message(
            project_id,
            stage,
            cleaned_message or display_message,
            acceptance_item_id=resolved_acceptance_item_id,
            post_id=post_id,
            allow_room_default=allow_room_default_acceptance,
            tool_execution_metadata=tool_execution_metadata,
        )
        previous_count = count_normal_packets(session.runtime, active_chain_id, [target_processor])
        previous_error_ids = {
            packet.id
            for packet in get_chain_packets(session.runtime.workspace, active_chain_id)
            if packet.type == PacketType.ERROR
        }
        previous_packet_ids = {packet.id for packet in get_chain_packets(session.runtime.workspace, active_chain_id)}
        self._dispatch_request(
            session.runtime,
            chain_id=active_chain_id,
            sender_id=sender_id,
            content=request_message,
            target_processor=target_processor,
            acceptance_item_id=resolved_acceptance_item_id,
            display_content=display_message or message.strip(),
            extra_metadata={**acceptance_request_metadata, **tool_execution_metadata, "room_stage": stage},
        )
        try:
            reply_packet = wait_for_next_normal_packet(
                session.runtime,
                chain_id=active_chain_id,
                previous_count=previous_count,
                timeout=timeout,
                sender_prefixes=[target_processor],
                max_total_timeout=max(timeout * 2, timeout + 20.0),
                existing_error_ids=previous_error_ids,
                existing_packet_ids=previous_packet_ids,
                allow_terminal_response=True,
            )
            reply_packet, session = self._follow_agent_mentions(
                session=session,
                project_id=project_id,
                stage=stage,
                chain_id=active_chain_id,
                initial_packet=reply_packet,
                initial_target=target_processor,
                timeout=timeout,
                acceptance_item_id=resolved_acceptance_item_id,
            )
        except RuntimeError as exc:
            if not self._is_empty_reply_error(exc):
                raise
            session = self._get_or_create_session(project_id)
            reply_packet = self._recover_visible_reply_packet(
                session.runtime,
                active_chain_id,
                previous_packet_ids,
            )
            if reply_packet is None:
                raise
        reply = str(reply_packet.content)
        session = self._get_or_create_session(project_id)
        stage_advance = self._extract_stage_advance(session.runtime, active_chain_id, previous_packet_ids)
        active_room_override = self._extract_active_room_override(session.runtime, active_chain_id, previous_packet_ids)
        active_chain_id = self._sync_rollover(project_id, stage, session.runtime, active_chain_id, post_id=post_id)
        if stage_advance is None:
            stage_advance = self._extract_stage_advance(session.runtime, active_chain_id, previous_packet_ids)
        if active_room_override is None:
            active_room_override = self._extract_active_room_override(session.runtime, active_chain_id, previous_packet_ids)
        if self._should_auto_request_acceptance_review(
            project_id=project_id,
            item_id=resolved_acceptance_item_id,
            target_processor=target_processor,
        ):
            assert resolved_acceptance_item_id is not None
            try:
                _, session = self._request_acceptance_review_sync(
                    project_id=project_id,
                    item_id=resolved_acceptance_item_id,
                    room_stage=stage,
                    chain_id=active_chain_id,
                    post_id=post_id,
                    note="自动逐项复核",
                )
                active_chain_id = self._sync_rollover(project_id, stage, session.runtime, active_chain_id, post_id=post_id)
            except Exception:
                session = self._get_or_create_session(project_id)
        if self._should_auto_request_room_stage_review(
            project_id=project_id,
            room_stage=stage,
            target_processor=target_processor,
        ):
            try:
                _, session = self._request_room_stage_review_sync(
                    project_id=project_id,
                    room_stage=stage,
                    chain_id=active_chain_id,
                    post_id=post_id,
                    note="自动频道复核",
                )
                active_chain_id = self._sync_rollover(project_id, stage, session.runtime, active_chain_id, post_id=post_id)
            except Exception:
                session = self._get_or_create_session(project_id)
        next_stage = self._apply_stage_advance(project_id, stage_advance) if stage_advance else stage
        if active_room_override:
            next_stage = active_room_override
        workflow = self._workflow(project_id)
        self.backend.services.workflow_state_service.upsert(project_id, workflow, active_room_stage=next_stage)
        snapshot_stage = post.room_stage if post is not None else next_stage
        final_chain_id = self._resolve_chain(
            project_id,
            snapshot_stage,
            post_id=post_id,
        )
        snapshot_started = time.perf_counter()
        snapshot = self._snapshot_builder.build_snapshot(
            runtime=session.runtime,
            project_id=project_id,
            chain_id=final_chain_id,
            current_room_stage=snapshot_stage,
            current_post_id=post_id,
        )
        snapshot_ms = int((time.perf_counter() - snapshot_started) * 1000)
        diagnostics = {
            "target_processor": target_processor,
            "blocking_reason": workflow.chapter_gate.get("blocking_reason") or workflow.stage_gate.get("blocking_reason"),
            "blocking_message": workflow.chapter_gate.get("blocking_message") or workflow.stage_gate.get("blocking_message"),
            "snapshot_ms": snapshot_ms,
            "snapshot": self._build_snapshot_diagnostics(snapshot),
        }
        return {
            "project_id": project_id,
            "chain_id": final_chain_id,
            "post_id": post_id,
            "acceptance_item_id": resolved_acceptance_item_id,
            "reply": reply,
            "snapshot": snapshot,
            "diagnostics": diagnostics,
        }

    def _normalize_instruction(self, instruction: str) -> str:
        return re.sub(r"\s+", " ", str(instruction or "").strip())

    def _parse_error_payload(self, value: object) -> dict | None:
        if isinstance(value, dict):
            return value
        if not isinstance(value, str):
            return None
        text = value.strip()
        if not text or not (text.startswith("{") and text.endswith("}")):
            return None
        try:
            parsed = ast.literal_eval(text)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
        return None

    def _extract_auto_run_error_diagnostics(self, exc: Exception) -> dict:
        raw_message = str(exc)
        payload = None
        if getattr(exc, "args", None):
            payload = self._parse_error_payload(exc.args[0])
        if payload is None:
            payload = self._parse_error_payload(raw_message)

        parsed_error_message = ""
        original_id = None
        error_code = None
        error_stage = None
        tool_name = None
        acceptance_item_id = None
        room_stage = None
        latest_result_id = None
        request_source = None
        action_hint = None
        if payload is not None:
            parsed_error_message = str(payload.get("error") or payload.get("message") or "").strip()
            raw_original_id = payload.get("original_id")
            if isinstance(raw_original_id, str) and raw_original_id.strip():
                original_id = raw_original_id.strip()
            for key in (
                "error_code",
                "error_stage",
                "tool_name",
                "acceptance_item_id",
                "room_stage",
                "latest_result_id",
                "request_source",
                "action_hint",
            ):
                value = payload.get(key)
                if value is None:
                    continue
                if key == "error_code":
                    error_code = str(value)
                elif key == "error_stage":
                    error_stage = str(value)
                elif key == "tool_name":
                    tool_name = str(value)
                elif key == "acceptance_item_id":
                    acceptance_item_id = str(value)
                elif key == "room_stage":
                    room_stage = str(value)
                elif key == "latest_result_id":
                    latest_result_id = str(value) if value else None
                elif key == "request_source":
                    request_source = str(value)
                elif key == "action_hint":
                    action_hint = str(value)

        readable_error_message = parsed_error_message or raw_message
        lowered_message = readable_error_message.lower()

        if self._is_empty_reply_error(exc):
            error_category = "empty_reply"
            last_blocking_reason = "empty_reply"
        elif isinstance(exc, TimeoutError) or "timed out" in lowered_message or "timeout" in lowered_message:
            error_category = "timeout"
            last_blocking_reason = "request_timed_out"
        elif payload is not None:
            error_category = "processor_error"
            last_blocking_reason = "processor_error_packet"
        else:
            error_category = "runtime_error"
            last_blocking_reason = "unhandled_exception"

        return {
            "error_category": error_category,
            "last_blocking_reason": last_blocking_reason,
            "last_blocking_message": readable_error_message,
            "original_id": original_id,
            "error_message": readable_error_message,
            "error_code": error_code,
            "error_stage": error_stage,
            "tool_name": tool_name,
            "acceptance_item_id": acceptance_item_id,
            "room_stage": room_stage,
            "latest_result_id": latest_result_id,
            "request_source": request_source,
            "action_hint": action_hint,
        }

    def _build_auto_run_metrics(self, *, started_at: Optional[str] = None) -> dict:
        return {
            "started_at": started_at or datetime.now().isoformat(),
            "ended_at": None,
            "total_duration_ms": 0,
            "steps_total": 0,
            "steps_deduped": 0,
            "proxy_ms_total": 0,
            "send_ms_total": 0,
            "snapshot_ms_total": 0,
            "last_snapshot_ms": 0,
            "error_step_id": None,
            "error_category": None,
            "last_blocking_reason": None,
            "last_blocking_message": None,
            "last_blocking_room_stage": None,
            "original_id": None,
            "error_code": None,
            "error_stage": None,
            "tool_name": None,
            "acceptance_item_id": None,
            "room_stage": None,
            "latest_result_id": None,
            "request_source": None,
            "action_hint": None,
            "last_snapshot_diagnostics": {},
            "target_chapter_number_initial": None,
            "target_chapter_number_final": None,
            "chapter_advances": 0,
        }

    def _copy_auto_run_metrics(self, metrics: Any = None) -> dict:
        baseline = self._build_auto_run_metrics(
            started_at=metrics.get("started_at") if isinstance(metrics, dict) else None,
        )
        if isinstance(metrics, dict):
            baseline.update(metrics)
        return baseline

    def _apply_target_chapter_progress(self, metrics: dict, target_chapter_number: object) -> None:
        if target_chapter_number is None:
            return
        try:
            target_value = int(str(target_chapter_number))
        except (TypeError, ValueError):
            return
        if metrics.get("target_chapter_number_initial") is None:
            metrics["target_chapter_number_initial"] = target_value
        previous_final = metrics.get("target_chapter_number_final")
        if previous_final is not None:
            try:
                previous_final_value = int(previous_final)
            except (TypeError, ValueError):
                previous_final_value = target_value
        else:
            previous_final_value = target_value
        if previous_final_value is not None and target_value > previous_final_value:
            metrics["chapter_advances"] = int(metrics.get("chapter_advances") or 0) + (target_value - previous_final_value)
        metrics["target_chapter_number_final"] = target_value

    def _apply_send_diagnostics_to_metrics(self, metrics: dict, result: dict) -> None:
        raw_diagnostics = result.get("diagnostics")
        diagnostics = raw_diagnostics if isinstance(raw_diagnostics, dict) else {}
        snapshot_ms = diagnostics.get("snapshot_ms", 0)
        try:
            snapshot_ms_value = int(snapshot_ms)
        except (TypeError, ValueError):
            snapshot_ms_value = 0
        metrics["snapshot_ms_total"] += snapshot_ms_value
        metrics["last_snapshot_ms"] = snapshot_ms_value
        metrics["last_blocking_reason"] = diagnostics.get("blocking_reason")
        metrics["last_blocking_message"] = diagnostics.get("blocking_message")
        snapshot_details = diagnostics.get("snapshot")
        metrics["last_snapshot_diagnostics"] = dict(snapshot_details) if isinstance(snapshot_details, dict) else {}
        if isinstance(snapshot_details, dict):
            metrics["last_blocking_room_stage"] = snapshot_details.get("blocking_room_stage")
            self._apply_target_chapter_progress(metrics, snapshot_details.get("target_chapter_number"))

    def _auto_run_reached_stop_target(
        self,
        *,
        stop_stage: str,
        target_rank: int,
        stage_after: str,
        continue_from_existing_draft: bool,
        metrics: dict,
    ) -> bool:
        if workflow_stage_rank(stage_after) < target_rank:
            return False
        if self._auto_run_terminal_blocker(stop_stage=stop_stage, metrics=metrics) is not None:
            return False
        if not continue_from_existing_draft:
            return True
        if stop_stage != "draft_available":
            return True
        return int(metrics.get("chapter_advances") or 0) > 0

    def _auto_run_terminal_blocker(self, *, stop_stage: str, metrics: dict) -> dict | None:
        if stop_stage != "draft_available":
            return None
        blocking_reason = str(metrics.get("last_blocking_reason") or "").strip()
        if not blocking_reason:
            return None
        if blocking_reason in {
            "acceptance_blocked",
            "rollback_blocked",
        }:
            return {
                "error": str(metrics.get("last_blocking_message") or "自动推进未达到目标，当前仍被阶段前置阻塞。"),
                "error_category": "gate_blocked",
                "last_blocking_reason": blocking_reason,
            }
        return None

    def _raise_auto_run_terminal_blocker_if_needed(
        self,
        *,
        stop_stage: str,
        target_rank: int,
        continue_from_existing_draft: bool,
        metrics: dict,
        snapshot: dict,
        steps: list[dict],
        last_step_id: str | None,
    ) -> None:
        stage_after = str((snapshot.get("workflow") or {}).get("stage") or "").strip()
        if self._auto_run_reached_stop_target(
            stop_stage=stop_stage,
            target_rank=target_rank,
            stage_after=stage_after,
            continue_from_existing_draft=continue_from_existing_draft,
            metrics=metrics,
        ):
            return
        blocker = self._auto_run_terminal_blocker(stop_stage=stop_stage, metrics=metrics)
        if blocker is None:
            return
        exc = RuntimeError(
            {
                "error": blocker["error"],
                "message": blocker["error"],
                "error_code": blocker["last_blocking_reason"],
                "error_stage": "auto_run_terminal_check",
                "request_source": "auto_run",
                "action_hint": "continue_blocked_stage",
            }
        )
        setattr(exc, "_auto_run_error_step_id", last_step_id)
        setattr(exc, "_auto_run_partial_steps", steps)
        raise exc

    def _auto_run_payload(
        self,
        *,
        max_steps: int,
        stop_stage: str,
        timeout: float,
        pause_requested: bool,
        metrics: Optional[dict] = None,
        diagnostics: Optional[dict] = None,
    ) -> dict:
        merged_metrics = dict(metrics or self._build_auto_run_metrics())
        merged_diagnostics = dict(diagnostics or {})
        return {
            "max_steps": max_steps,
            "stop_stage": stop_stage,
            "timeout": timeout,
            "pause_requested": pause_requested,
            "metrics": merged_metrics,
            "error_category": merged_diagnostics.get("error_category") or merged_metrics.get("error_category"),
            "last_blocking_reason": merged_diagnostics.get("last_blocking_reason") or merged_metrics.get("last_blocking_reason"),
            "last_blocking_message": merged_diagnostics.get("last_blocking_message") or merged_metrics.get("last_blocking_message"),
            "original_id": merged_diagnostics.get("original_id") or merged_metrics.get("original_id"),
            "error_code": merged_diagnostics.get("error_code") or merged_metrics.get("error_code"),
            "error_stage": merged_diagnostics.get("error_stage") or merged_metrics.get("error_stage"),
            "tool_name": merged_diagnostics.get("tool_name") or merged_metrics.get("tool_name"),
            "acceptance_item_id": merged_diagnostics.get("acceptance_item_id") or merged_metrics.get("acceptance_item_id"),
            "room_stage": merged_diagnostics.get("room_stage") or merged_metrics.get("room_stage"),
            "latest_result_id": merged_diagnostics.get("latest_result_id") or merged_metrics.get("latest_result_id"),
            "request_source": merged_diagnostics.get("request_source") or merged_metrics.get("request_source"),
            "action_hint": merged_diagnostics.get("action_hint") or merged_metrics.get("action_hint"),
        }

    def _make_auto_run_step_id(
        self,
        *,
        job_id: str,
        step_index: int,
        room_stage: str,
        stage_before: str,
        instruction: str,
    ) -> str:
        normalized_instruction = self._normalize_instruction(instruction)
        raw = f"{job_id}|{step_index}|{room_stage}|{stage_before}|{normalized_instruction}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

    def _merge_auto_run_steps(
        self,
        existing_steps: list[dict],
        incoming_steps: list[dict],
    ) -> tuple[list[dict], int]:
        merged_steps = list(existing_steps)
        step_positions = {
            str(step.get("step_id")): index
            for index, step in enumerate(merged_steps)
            if step.get("step_id")
        }
        deduped = 0
        for step in incoming_steps:
            step_id = step.get("step_id")
            if step_id and str(step_id) in step_positions:
                merged_steps[step_positions[str(step_id)]] = dict(step)
                deduped += 1
                continue
            merged_steps.append(dict(step))
            if step_id:
                step_positions[str(step_id)] = len(merged_steps) - 1
        return merged_steps, deduped

    def _upsert_auto_run_job(
        self,
        *,
        job_id: str,
        project_id: str,
        chain_id: str,
        status: str,
        max_steps: int,
        stop_stage: str,
        timeout: float,
        pause_requested: bool,
        steps: Optional[list[dict]] = None,
        metrics: Optional[dict] = None,
        diagnostics: Optional[dict] = None,
        result: Optional[dict] = None,
        error: Optional[str] = None,
    ) -> dict:
        current = self.backend.services.background_job_service.get(job_id)
        existing_steps = current.steps if current is not None else []
        merged_steps, deduped = self._merge_auto_run_steps(existing_steps, steps or [])
        current_payload = current.payload if current is not None else {}
        existing_metrics = self._copy_auto_run_metrics(current_payload.get("metrics"))
        merged_metrics = self._copy_auto_run_metrics(existing_metrics)
        if metrics:
            merged_metrics.update(metrics)
        merged_metrics["steps_total"] = len(merged_steps)
        merged_metrics["steps_deduped"] = int(existing_metrics.get("steps_deduped", 0)) + deduped

        merged_diagnostics = {
            "error_category": current_payload.get("error_category"),
            "last_blocking_reason": current_payload.get("last_blocking_reason"),
            "last_blocking_message": current_payload.get("last_blocking_message"),
            "original_id": current_payload.get("original_id"),
            "error_code": current_payload.get("error_code"),
            "error_stage": current_payload.get("error_stage"),
            "tool_name": current_payload.get("tool_name"),
            "acceptance_item_id": current_payload.get("acceptance_item_id"),
            "room_stage": current_payload.get("room_stage"),
            "latest_result_id": current_payload.get("latest_result_id"),
            "request_source": current_payload.get("request_source"),
            "action_hint": current_payload.get("action_hint"),
        }
        if diagnostics:
            for key in (
                "error_category",
                "last_blocking_reason",
                "last_blocking_message",
                "original_id",
                "error_code",
                "error_stage",
                "tool_name",
                "acceptance_item_id",
                "room_stage",
                "latest_result_id",
                "request_source",
                "action_hint",
            ):
                value = diagnostics.get(key)
                if value is not None:
                    merged_diagnostics[key] = value
                    if key in merged_metrics:
                        merged_metrics[key] = value

        payload = self._auto_run_payload(
            max_steps=max_steps,
            stop_stage=stop_stage,
            timeout=timeout,
            pause_requested=pause_requested,
            metrics=merged_metrics,
            diagnostics=merged_diagnostics,
        )
        persisted = self.backend.services.background_job_service.upsert(
            job_id=job_id,
            project_id=project_id,
            kind="auto_run",
            chain_id=chain_id,
            status=status,
            payload=payload,
            result=result,
            steps=merged_steps,
            error=error,
        )
        return persisted.to_dict()

    def _safe_background_job_get(self, job_id: str):
        try:
            return self.backend.services.background_job_service.get(job_id)
        except Exception:
            return None

    def _safe_upsert_auto_run_job(self, **kwargs) -> dict | None:
        try:
            return self._upsert_auto_run_job(**kwargs)
        except Exception:
            return None

    def _safe_current_workflow_diagnostics(self, project_id: str) -> dict:
        try:
            return self._current_workflow_diagnostics(project_id)
        except Exception:
            return {
                "blocking_reason": None,
                "blocking_message": None,
            }

    def _build_user_proxy_prompt(
        self,
        *,
        project_id: str,
        workflow: WorkflowState,
        room_stage: str,
        fallback_instruction: str,
    ) -> str:
        summary = self.backend.services.summarize_project_state(project_id)
        canon = summary.get("canon", {})
        consistency = summary.get("consistency", {})
        project = self.backend.get_project(project_id)
        acceptance_item = self._resolve_acceptance_item(project_id, room_stage)
        target_chapter_number = self._resolve_target_chapter_number(project_id, workflow)
        acceptance_block = ""
        if acceptance_item is not None:
            acceptance_block = (
                f"acceptance_item_title={acceptance_item.get('title', '')}\n"
                f"acceptance_item_status={acceptance_item.get('status', '')}\n"
                f"acceptance_expected_result={acceptance_item.get('expected_result', '')}\n"
                f"acceptance_discussion_direction={acceptance_item.get('discussion_direction', '')}\n"
            )

        # 读取上次质量评估反馈，提供给 agent 做改进依据
        quality_block = ""
        persisted = self.backend.services.workflow_state_service.get(project_id)
        if persisted is not None and isinstance(persisted.metadata, dict):
            stage_reviews = persisted.metadata.get("room_stage_reviews", {})
            if isinstance(stage_reviews, dict) and room_stage in stage_reviews:
                review = stage_reviews[room_stage]
                if isinstance(review, dict):
                    reason = str(review.get("quality_reason") or "").strip()
                    score = review.get("quality_score")
                    allowed = review.get("allowed")
                    gaps = review.get("review_gaps")
                    if allowed is False and reason:
                        quality_block = (
                            f"last_review_score={score}\n"
                            f"last_review_feedback={reason}\n"
                        )
                        if isinstance(gaps, list) and gaps:
                            quality_block += f"last_review_gaps={'; '.join(str(g) for g in gaps if g)}\n"

        return (
            "你是 user_proxy_agent。请模拟用户视角，给出一条具体的推进请求。\n"
            f"project_title={project.title if project else ''}\n"
            f"project_genre={project.genre if project else ''}\n"
            f"workflow_stage={workflow.stage}\n"
            f"workflow_recommended_action={workflow.recommended_action}\n"
            f"room_stage={room_stage}\n"
            f"target_chapter_number={target_chapter_number}\n"
            f"canon_approved={canon.get('approved', 0)}\n"
            f"canon_proposed={canon.get('proposed', 0)}\n"
            f"open_foreshadows={consistency.get('open_foreshadows', 0)}\n"
            f"drafted_chapters={consistency.get('drafted_chapters', 0)}\n"
            f"{acceptance_block}"
            f"{quality_block}"
            f"fallback_request={fallback_instruction}\n"
            "输出规则：仅输出最终请求，1-2句，包含至少一个明确约束。"
        )

    def _resolve_target_chapter_number(self, project_id: str, workflow: WorkflowState) -> int:
        acceptance_summary = self.backend.services.build_acceptance_snapshot(project_id)["project_summary"]
        candidates = [
            acceptance_summary.get("target_chapter_number"),
            workflow.chapter_gate.get("target_chapter_number"),
            workflow.next_chapter_number,
        ]
        for candidate in candidates:
            try:
                value = int(candidate)
            except (TypeError, ValueError):
                continue
            if value > 0:
                return value
        return 1

    def _autopilot_progression(self, project_id: str, workflow: WorkflowState) -> dict[str, object]:
        acceptance_state = self.backend.services.build_acceptance_snapshot(project_id)
        rollback_summary = self.backend.services.rollback_request_service.summarize_project_requests(project_id)
        return self.backend.services.compute_progression_state(
            project_id,
            workflow=workflow,
            acceptance_state=acceptance_state,
            rollback_summary=rollback_summary,
        )

    def _autopilot_room_stage(self, project_id: str, workflow: WorkflowState) -> str:
        progression = self._autopilot_progression(project_id, workflow)
        return str(progression.get("current_lead_stage") or workflow_room_stage(workflow)).strip() or workflow_room_stage(workflow)

    def _chapter_planning_instruction(self, target_chapter_number: int) -> str:
        return (
            f"@director 请读取当前已确认设定、正式大纲、第 {target_chapter_number} 章的 chapter plan、director notes 与既有章节进展，"
            f"在严格遵守这些前置阶段结果的基础上继续生成第 {target_chapter_number} 章。"
        )

    def _chapter_plan_instruction(self, target_chapter_number: int) -> str:
        return (
            f"@outline 请基于当前大纲与已确认设定，直接生成第 {target_chapter_number} 章的 chapter plan，"
            "不要重复读取历史 artifact。"
        )

    def _director_notes_instruction(self, target_chapter_number: int) -> str:
        return (
            f"@director 请先生成第 {target_chapter_number} 章的 director notes，"
            "并决定是否需要邀请专家。"
        )

    def _continue_next_chapter_instruction(self, target_chapter_number: int) -> str:
        return f"@director 请继续生成第 {target_chapter_number} 章。"

    def _build_autopilot_instruction(self, project_id: str, workflow: WorkflowState) -> tuple[str, str]:
        target_chapter_number = self._resolve_target_chapter_number(project_id, workflow)
        if workflow.stage == "empty":
            return "stage1_world", "请先建立世界设定，并给我几个核心设定提案。"
        if workflow.stage == "awaiting_canon_confirmation":
            return "stage1_world", "我确认这些设定，并继续生成故事大纲。"

        missing = set(workflow.chapter_gate.get("missing", []))
        if workflow.stage == "ready_for_outline" or "outline" in missing:
            return "stage1_world", "请基于当前已确认设定生成故事大纲。"
        if workflow.stage == "ready_for_detail_outline":
            return "stage2_outline", (
                f"@outline 请基于当前正式大纲与既有章节进展，补齐第 {target_chapter_number} 章继续创作所需的信息，"
                "并让细纲频道当前清单收口。"
            )
        if workflow.stage == "ready_for_director_review":
            return "stage3_director", (
                f"@director 请基于当前剧情进展补齐第 {target_chapter_number} 章继续创作所需的导演 guidance，"
                "并让当前频道清单收口。"
            )
        return "stage3_director", self._chapter_planning_instruction(target_chapter_number)

    def _build_autopilot_instruction_v2(self, project_id: str, workflow: WorkflowState) -> tuple[str, str]:
        target_chapter_number = self._resolve_target_chapter_number(project_id, workflow)
        if workflow.stage == "empty":
            return "stage1_world", "请先建立世界设定，并给我几个核心设定提案。"
        if workflow.stage == "awaiting_canon_confirmation":
            return "stage1_world", "我确认这些设定，并继续生成故事大纲。"

        progression = self._autopilot_progression(project_id, workflow)
        blocking_stage = str(
            progression.get("blocking_room_stage")
            or progression.get("current_lead_stage")
            or ""
        ).strip()

        # 读取上次质量评估反馈
        quality_hint = ""
        if blocking_stage:
            persisted = self.backend.services.workflow_state_service.get(project_id)
            if persisted is not None and isinstance(persisted.metadata, dict):
                stage_reviews = persisted.metadata.get("room_stage_reviews", {})
                if isinstance(stage_reviews, dict):
                    review = stage_reviews.get(blocking_stage)
                    if isinstance(review, dict):
                        reason = str(review.get("quality_reason") or "").strip()
                        score = review.get("quality_score")
                        allowed = review.get("allowed")
                        if allowed is False and reason:
                            quality_hint = f"上次质量评分={score}，反馈：{reason}"

        if blocking_stage == "stage1_world":
            return "stage1_world", "请先补齐并打磨当前大纲，让大纲频道的推进清单通过。"
        if blocking_stage == "stage2_outline":
            base = f"@outline 请先补齐第 {target_chapter_number} 章的章节计划，让细纲频道的推进清单通过。"
            if quality_hint:
                base += f" {quality_hint}，请针对性改进后重新产出。"
            return "stage2_outline", base
        if blocking_stage == "stage3_director":
            base = f"@director 请先补齐第 {target_chapter_number} 章的导演笔记与写作约束，让导演频道的推进清单通过。"
            if quality_hint:
                base += f" {quality_hint}，请针对性改进后重新产出。"
            return "stage3_director", base

        missing = set(workflow.chapter_gate.get("missing", []))
        if workflow.stage == "ready_for_outline" or "outline" in missing:
            return "stage1_world", "请基于当前已确认设定生成故事大纲。"
        if workflow.stage == "ready_for_detail_outline" or "chapter_plan" in missing:
            return "stage2_outline", self._chapter_plan_instruction(target_chapter_number)
        if workflow.stage == "ready_for_director_review" or "director_notes" in missing:
            return "stage3_director", self._director_notes_instruction(target_chapter_number)
        return "stage3_director", self._chapter_planning_instruction(target_chapter_number)

    def _build_autopilot_instruction_v3(self, project_id: str, workflow: WorkflowState) -> tuple[str, str | None, str]:
        target_room_stage, fallback_instruction = self._build_autopilot_instruction_v2(project_id, workflow)
        progression = self._autopilot_progression(project_id, workflow)
        acceptance_state = self.backend.services.build_acceptance_snapshot(project_id)
        target_item_id = (
            progression.get("blocking_item_id")
            or acceptance_state["summary_by_room"].get(target_room_stage, {}).get("current_item_id")
        )
        if target_item_id:
            target_item = next(
                (
                    item
                    for item in acceptance_state["items_by_room"].get(target_room_stage, [])
                    if item["item_id"] == target_item_id
                ),
                None,
            )
            if target_item is not None:
                title = str(target_item.get("title") or "当前验收项").strip()
                direction = str(target_item.get("discussion_direction") or "").strip()
                expected = str(target_item.get("expected_result") or "").strip()
                if target_item.get("status") == "review_pending":
                    instruction = f"{fallback_instruction} 并请围绕当前验收项「{title}」复核结果是否满足验收标准，必要时补齐缺口后再收口。"
                else:
                    instruction = f"{fallback_instruction} 当前优先补齐本频道验收项「{title}」，并产出可写入的阶段结果。"
                if direction:
                    instruction += f" 讨论方向：{direction}"
                if expected:
                    instruction += f" 目标结果：{expected}"
                return target_room_stage, str(target_item_id), instruction

        return target_room_stage, None, fallback_instruction

    def _extract_user_proxy_request(self, reply: str, fallback_instruction: str) -> tuple[str, str]:
        cleaned = str(reply or "").strip()
        if not cleaned:
            return fallback_instruction, "fallback"

        lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
        if not lines:
            return fallback_instruction, "fallback"

        prefixes = [
            "[User Request]",
            "User Request:",
            "用户请求：",
            "用户请求:",
            "请求：",
            "请求:",
        ]
        for line in lines:
            for prefix in prefixes:
                if line.startswith(prefix):
                    request = line[len(prefix) :].strip()
                    if request:
                        return request, "proxy"

        for line in lines:
            if line.startswith("[User Intent]") or line.startswith("用户意图"):
                continue
            return line[:240], "proxy"
        return fallback_instruction, "fallback"

    def _build_autopilot_instruction_with_proxy(
        self,
        *,
        project_id: str,
        runtime: NovelRuntime,
        workflow: WorkflowState,
        timeout: float,
    ) -> tuple[str, str | None, str, str, int]:
        room_stage, acceptance_item_id, fallback_instruction = self._build_autopilot_instruction_v3(project_id, workflow)
        active_chain_id = self._resolve_chain(project_id, room_stage)
        previous_count = count_normal_packets(runtime, active_chain_id, ["user_proxy_agent"])
        previous_error_ids = {
            packet.id
            for packet in get_chain_packets(runtime.workspace, active_chain_id)
            if packet.type == PacketType.ERROR
        }
        previous_packet_ids = {
            packet.id for packet in get_chain_packets(runtime.workspace, active_chain_id)
        }
        planning_prompt = self._build_user_proxy_prompt(
            project_id=project_id,
            workflow=workflow,
            room_stage=room_stage,
            fallback_instruction=fallback_instruction,
        )

        self._dispatch_request(
            runtime,
            chain_id=active_chain_id,
            sender_id="autopilot_orchestrator",
            content=planning_prompt,
            target_processor="user_proxy_agent",
            acceptance_item_id=acceptance_item_id,
        )

        proxy_started = time.perf_counter()
        try:
            proxy_timeout = min(25.0, max(8.0, timeout * 0.25))
            proxy_reply = wait_for_next_normal_reply(
                runtime,
                chain_id=active_chain_id,
                previous_count=previous_count,
                timeout=proxy_timeout,
                sender_prefixes=["user_proxy_agent"],
                max_total_timeout=max(proxy_timeout + 10.0, proxy_timeout * 2),
                existing_error_ids=previous_error_ids,
                existing_packet_ids=previous_packet_ids,
            )
            instruction, instruction_source = self._extract_user_proxy_request(proxy_reply, fallback_instruction)
            proxy_ms = int((time.perf_counter() - proxy_started) * 1000)
            return room_stage, acceptance_item_id, instruction, instruction_source, proxy_ms
        except Exception:
            proxy_ms = int((time.perf_counter() - proxy_started) * 1000)
            return room_stage, acceptance_item_id, fallback_instruction, "fallback", proxy_ms

    def _run_autopilot_sync(
        self,
        project_id: str,
        *,
        job_id: str | None = None,
        max_steps: int = 4,
        stop_stage: str = "draft_available",
        timeout: float = 120.0,
        progress_callback=None,
        should_stop: Optional[Callable[[], bool]] = None,
    ) -> dict:
        steps: list[dict] = []
        metrics = self._build_auto_run_metrics()
        session = self._get_or_create_session(project_id)
        target_rank = workflow_stage_rank(stop_stage)
        initial_workflow = self._workflow(project_id)
        initial_acceptance_summary = self.backend.services.build_acceptance_snapshot(project_id)["project_summary"]
        initial_target_chapter_number = initial_acceptance_summary.get("target_chapter_number") or initial_workflow.chapter_gate.get("target_chapter_number")
        if initial_target_chapter_number is not None:
            try:
                normalized_initial_target = int(initial_target_chapter_number)
            except (TypeError, ValueError):
                normalized_initial_target = None
            if normalized_initial_target is not None:
                metrics["target_chapter_number_initial"] = normalized_initial_target
                metrics["target_chapter_number_final"] = normalized_initial_target
        continue_from_existing_draft = (
            stop_stage == "draft_available"
            and initial_workflow.stage == "draft_available"
        )
        last_step_id: str | None = None

        try:
            for step_index in range(max_steps):
                if should_stop is not None and should_stop():
                    metrics["ended_at"] = datetime.now().isoformat()
                    metrics["total_duration_ms"] = metrics["proxy_ms_total"] + metrics["send_ms_total"]
                    return {"steps": steps, "snapshot": self.get_snapshot(project_id), "stopped": True, "metrics": metrics}
                workflow = self._workflow(project_id)
                if workflow_stage_rank(workflow.stage) >= target_rank and not continue_from_existing_draft:
                    break

                stage_before = workflow.stage
                target_chapter_number_before = metrics.get("target_chapter_number_final")
                autopilot_room_stage = self._autopilot_room_stage(project_id, workflow)
                planning_step_id = self._make_auto_run_step_id(
                    job_id=job_id or "autorun-sync",
                    step_index=step_index,
                    room_stage=autopilot_room_stage,
                    stage_before=stage_before,
                    instruction=f"planning::{stage_before}::{target_chapter_number_before}",
                )
                planning_step = {
                    "step_id": planning_step_id,
                    "room_stage": autopilot_room_stage,
                    "acceptance_item_id": None,
                    "owner_agent": self._owner_for_stage(project_id, autopilot_room_stage),
                    "instruction": "[auto-run] planning",
                    "reply": "Preparing next instruction.",
                    "workflow_stage": stage_before,
                    "stage_before": stage_before,
                    "stage_after": stage_before,
                    "duration_ms": 0,
                    "instruction_source": "planning",
                    "target_chapter_number_before": target_chapter_number_before,
                    "target_chapter_number_after": target_chapter_number_before,
                    "chapter_gate_missing_before": list(workflow.chapter_gate.get("missing", [])),
                    "chapter_gate_missing_after": list(workflow.chapter_gate.get("missing", [])),
                    "chapter_gate_advisory_missing_before": list(workflow.chapter_gate.get("advisory_missing", [])),
                    "chapter_gate_advisory_missing_after": list(workflow.chapter_gate.get("advisory_missing", [])),
                    "acceptance_blocking_stage": None,
                    "status": "planning",
                }
                steps, _ = self._merge_auto_run_steps(steps, [planning_step])
                if progress_callback is not None:
                    progress_callback(planning_step, self.get_snapshot(project_id), self._resolve_chain(project_id, autopilot_room_stage), dict(metrics))

                room_stage, acceptance_item_id, instruction, instruction_source, proxy_ms = self._build_autopilot_instruction_with_proxy(
                    project_id=project_id,
                    runtime=session.runtime,
                    workflow=workflow,
                    timeout=timeout,
                )
                active_chain_id = self._resolve_chain(project_id, room_stage)
                acceptance_request_metadata_override: dict[str, object] | None = None
                if self._should_preflight_acceptance_review_refresh(
                    item_id=acceptance_item_id,
                    room_stage=room_stage,
                    target_processor=self._owner_for_stage(project_id, room_stage),
                ):
                    assert acceptance_item_id is not None
                    self._request_acceptance_review_sync(
                        project_id=project_id,
                        item_id=acceptance_item_id,
                        room_stage=room_stage,
                        chain_id=active_chain_id,
                        note="自动推进在继续前先刷新当前验收复核",
                    )
                    workflow = self._workflow(project_id)
                    acceptance_request_metadata_override = {
                        "acceptance_review_refreshed_for_request": True,
                        "acceptance_review_refreshed_item_id": acceptance_item_id,
                    }
                step_id = self._make_auto_run_step_id(
                    job_id=job_id or "autorun-sync",
                    step_index=step_index,
                    room_stage=room_stage,
                    stage_before=stage_before,
                    instruction=instruction,
                )
                last_step_id = step_id
                send_started = time.perf_counter()
                result = self._send_message_sync(
                    project_id,
                    instruction,
                    room_stage=room_stage,
                    timeout=timeout,
                    sender_id="user_proxy_agent",
                    acceptance_item_id=acceptance_item_id,
                    acceptance_request_metadata_override=acceptance_request_metadata_override,
                )
                self._apply_send_diagnostics_to_metrics(metrics, result)
                project_acceptance_summary = result["snapshot"].get("project_acceptance_summary") or {}
                self._apply_target_chapter_progress(metrics, project_acceptance_summary.get("target_chapter_number"))
                send_ms = int((time.perf_counter() - send_started) * 1000)
                stage_after = result["snapshot"]["workflow"]["stage"]
                target_chapter_number_after = project_acceptance_summary.get("target_chapter_number")
                step = {
                    "step_id": step_id,
                    "room_stage": room_stage,
                    "acceptance_item_id": acceptance_item_id,
                    "owner_agent": self._owner_for_stage(project_id, room_stage),
                    "instruction": instruction,
                    "reply": result["reply"],
                    "workflow_stage": stage_after,
                    "stage_before": stage_before,
                    "stage_after": stage_after,
                    "duration_ms": proxy_ms + send_ms,
                    "instruction_source": instruction_source,
                    "target_chapter_number_before": target_chapter_number_before,
                    "target_chapter_number_after": target_chapter_number_after,
                    "chapter_gate_missing_before": list(workflow.chapter_gate.get("missing", [])),
                    "chapter_gate_missing_after": list(result["snapshot"]["workflow"].get("chapter_gate", {}).get("missing", [])),
                    "chapter_gate_advisory_missing_before": list(workflow.chapter_gate.get("advisory_missing", [])),
                    "chapter_gate_advisory_missing_after": list(result["snapshot"]["workflow"].get("chapter_gate", {}).get("advisory_missing", [])),
                    "acceptance_blocking_stage": (project_acceptance_summary.get("pending_room_stages_for_target_chapter") or [None])[0],
                    "status": "completed",
                }
                steps, _ = self._merge_auto_run_steps(steps, [planning_step | {
                    "reply": instruction,
                    "room_stage": room_stage,
                    "acceptance_item_id": acceptance_item_id,
                    "owner_agent": self._owner_for_stage(project_id, room_stage),
                    "instruction_source": instruction_source,
                    "duration_ms": proxy_ms,
                    "status": "planned",
                }, step])
                metrics["proxy_ms_total"] += proxy_ms
                metrics["send_ms_total"] += send_ms
                metrics["total_duration_ms"] = metrics["proxy_ms_total"] + metrics["send_ms_total"]
                if progress_callback is not None:
                    progress_callback(step, result["snapshot"], result["chain_id"], dict(metrics))
                if should_stop is not None and should_stop():
                    metrics["ended_at"] = datetime.now().isoformat()
                    metrics["total_duration_ms"] = metrics["proxy_ms_total"] + metrics["send_ms_total"]
                    return {"steps": steps, "snapshot": result["snapshot"], "stopped": True, "metrics": metrics}
                if (
                    self._auto_run_reached_stop_target(
                        stop_stage=stop_stage,
                        target_rank=target_rank,
                        stage_after=result["snapshot"]["workflow"]["stage"],
                        continue_from_existing_draft=continue_from_existing_draft,
                        metrics=metrics,
                    )
                ):
                    metrics["ended_at"] = datetime.now().isoformat()
                    metrics["total_duration_ms"] = metrics["proxy_ms_total"] + metrics["send_ms_total"]
                    return {"steps": steps, "snapshot": result["snapshot"], "metrics": metrics}
        except Exception as exc:
            if last_step_id is None:
                workflow = self._workflow(project_id)
                autopilot_room_stage = self._autopilot_room_stage(project_id, workflow)
                failure_step_id = self._make_auto_run_step_id(
                    job_id=job_id or "autorun-sync",
                    step_index=len(steps),
                    room_stage=autopilot_room_stage,
                    stage_before=workflow.stage,
                    instruction=f"failure::{workflow.stage}",
                )
                steps, _ = self._merge_auto_run_steps(steps, [{
                    "step_id": failure_step_id,
                    "room_stage": autopilot_room_stage,
                    "acceptance_item_id": None,
                    "owner_agent": self._owner_for_stage(project_id, autopilot_room_stage),
                    "instruction": "[auto-run] failure",
                    "reply": str(exc),
                    "workflow_stage": workflow.stage,
                    "stage_before": workflow.stage,
                    "stage_after": workflow.stage,
                    "duration_ms": 0,
                    "instruction_source": "failure",
                    "target_chapter_number_before": metrics.get("target_chapter_number_final"),
                    "target_chapter_number_after": metrics.get("target_chapter_number_final"),
                    "chapter_gate_missing_before": list(workflow.chapter_gate.get("missing", [])),
                    "chapter_gate_missing_after": list(workflow.chapter_gate.get("missing", [])),
                    "chapter_gate_advisory_missing_before": list(workflow.chapter_gate.get("advisory_missing", [])),
                    "chapter_gate_advisory_missing_after": list(workflow.chapter_gate.get("advisory_missing", [])),
                    "acceptance_blocking_stage": None,
                    "status": "failed",
                }])
                last_step_id = failure_step_id
            metrics["error_step_id"] = last_step_id
            metrics["ended_at"] = datetime.now().isoformat()
            metrics["total_duration_ms"] = metrics["proxy_ms_total"] + metrics["send_ms_total"]
            setattr(exc, "_auto_run_error_step_id", last_step_id)
            setattr(exc, "_auto_run_partial_steps", steps)
            raise

        metrics["ended_at"] = datetime.now().isoformat()
        metrics["total_duration_ms"] = metrics["proxy_ms_total"] + metrics["send_ms_total"]
        final_snapshot = self.get_snapshot(project_id)
        self._raise_auto_run_terminal_blocker_if_needed(
            stop_stage=stop_stage,
            target_rank=target_rank,
            continue_from_existing_draft=continue_from_existing_draft,
            metrics=metrics,
            snapshot=final_snapshot,
            steps=steps,
            last_step_id=last_step_id,
        )
        return {"steps": steps, "snapshot": final_snapshot, "metrics": metrics}

    def _build_snapshot_diagnostics(self, snapshot: dict | None) -> dict:
        if not isinstance(snapshot, dict):
            return {
                "conversation_items": 0,
                "activity_items": 0,
                "stream_preview_items": 0,
                "content_documents": 0,
                "content_blocks": 0,
                "content_relations": 0,
                "blocking_room_stage": None,
                "current_lead_stage": None,
                "current_lead_agent": None,
                "target_chapter_number": None,
            }
        project_acceptance_summary = snapshot.get("project_acceptance_summary") or {}
        workflow = snapshot.get("workflow") or {}
        chapter_gate = workflow.get("chapter_gate") or {}
        pending_target_stages = list(project_acceptance_summary.get("pending_room_stages_for_target_chapter") or [])
        return {
            "conversation_items": len(snapshot.get("conversation", [])),
            "activity_items": len(snapshot.get("activity", [])),
            "stream_preview_items": len(snapshot.get("stream_preview", [])),
            "content_documents": len(snapshot.get("content_documents", [])),
            "content_blocks": len(snapshot.get("content_blocks", [])),
            "content_relations": len(snapshot.get("content_relations", [])),
            "blocking_room_stage": workflow.get("blocking_room_stage") or (pending_target_stages[0] if pending_target_stages else None),
            "current_lead_stage": workflow.get("current_lead_stage"),
            "current_lead_agent": workflow.get("current_lead_agent"),
            "target_chapter_number": project_acceptance_summary.get("target_chapter_number") or chapter_gate.get("target_chapter_number"),
        }

    def _classify_job_error(self, error: str | None) -> str | None:
        normalized = str(error or "").strip().lower()
        if not normalized:
            return None
        if "空回复" in str(error or "") or "empty reply" in normalized:
            return "empty_reply"
        if "stale" in normalized:
            return "stale"
        if "timeout" in normalized or "timed out" in normalized:
            return "timeout"
        if "rollback" in normalized:
            return "rollback_blocked"
        if "gate" in normalized or "前置" in normalized or "验收" in normalized:
            return "gate_blocked"
        return "runtime_error"

    def _current_workflow_diagnostics(self, project_id: str) -> dict:
        workflow = self._workflow(project_id)
        acceptance_state = self.backend.services.build_acceptance_snapshot(project_id)
        rollback_summary = self.backend.services.rollback_request_service.summarize_project_requests(project_id)
        progression = self.backend.services.compute_progression_state(
            project_id,
            workflow=workflow,
            acceptance_state=acceptance_state,
            rollback_summary=rollback_summary,
        )
        return {
            "blocking_reason": workflow.chapter_gate.get("blocking_reason") or workflow.stage_gate.get("blocking_reason"),
            "blocking_message": workflow.chapter_gate.get("blocking_message") or workflow.stage_gate.get("blocking_message"),
            "blocking_room_stage": progression.get("blocking_room_stage"),
            "current_lead_stage": progression.get("current_lead_stage"),
            "current_lead_agent": progression.get("current_lead_agent"),
            "target_chapter_number": progression.get("target_chapter_number"),
        }

    def _chat_job_payload(
        self,
        *,
        message: str,
        timeout: float,
        room_stage: str | None,
        post_id: str | None,
        acceptance_item_id: str | None = None,
        diagnostics: Optional[dict] = None,
    ) -> dict:
        base_diagnostics = dict(diagnostics or {})
        return {
            "message": message,
            "timeout": timeout,
            "room_stage": room_stage,
            "post_id": post_id,
            "acceptance_item_id": acceptance_item_id,
            "diagnostics": base_diagnostics,
            "error_code": base_diagnostics.get("error_code"),
            "error_stage": base_diagnostics.get("error_stage"),
            "tool_name": base_diagnostics.get("tool_name"),
            "latest_result_id": base_diagnostics.get("latest_result_id"),
            "request_source": base_diagnostics.get("request_source"),
            "action_hint": base_diagnostics.get("action_hint"),
        }

    def _mark_stale_job_if_needed(
        self,
        job: dict,
        stale_after_seconds: float = 120.0,
        max_running_seconds: float | None = None,
    ) -> dict:
        if job["status"] != "running":
            return job
        now = datetime.now()
        created_at = datetime.fromisoformat(job["created_at"])
        updated_at = datetime.fromisoformat(job["updated_at"])
        total_age_seconds = (now - created_at).total_seconds()
        if max_running_seconds is not None and total_age_seconds > max_running_seconds:
            persisted = self.backend.services.background_job_service.upsert(
                job_id=job["job_id"],
                project_id=job["project_id"],
                kind=job["kind"],
                chain_id=job["chain_id"],
                status="failed",
                payload=job.get("payload", {}),
                result=job.get("result"),
                steps=job.get("steps", []),
                error="Background job exceeded the maximum runtime and was closed automatically.",
            )
            return persisted.to_dict()
        if (now - updated_at).total_seconds() <= stale_after_seconds:
            return job
        persisted = self.backend.services.background_job_service.upsert(
            job_id=job["job_id"],
            project_id=job["project_id"],
            kind=job["kind"],
            chain_id=job["chain_id"],
            status="failed",
            payload=job.get("payload", {}),
            result=job.get("result"),
            steps=job.get("steps", []),
            error="Background job became stale and was closed automatically.",
        )
        return persisted.to_dict()

    def _heartbeat_background_job(self, job_id: str) -> None:
        current = self._safe_background_job_get(job_id)
        if current is None or current.status != "running":
            return
        try:
            self.backend.services.background_job_service.upsert(
                job_id=current.job_id,
                project_id=current.project_id,
                kind=current.kind,
                chain_id=current.chain_id,
                status=current.status,
                payload=current.payload,
                result=current.result,
                steps=current.steps,
                error=current.error,
            )
        except Exception:
            return

    def list_projects(self) -> list[dict]:
        return [project.to_dict() for project in self.backend.list_projects()]

    def list_project_agents(self, project_id: str) -> list[dict]:
        return [agent.to_dict() for agent in self.backend.services.agent_registry_service.list_project_agents(project_id)]

    def list_agent_evaluations(self, project_id: str, agent_id: str) -> list[dict]:
        return [evaluation.to_dict() for evaluation in self.backend.services.agent_evaluation_service.list_for_agent(project_id, agent_id)]

    def optimize_agent(self, project_id: str, agent_id: str, extra_guidance: str = "") -> dict:
        profile = self.backend.services.agent_evaluation_service.optimize_agent(project_id, agent_id, extra_guidance=extra_guidance)
        if profile is None:
            raise ValueError(f"Unknown agent_id for project: {agent_id}")
        return {"agent": profile.to_dict(), "snapshot": self.get_snapshot(project_id)}

    def list_experience_packs(self) -> list[dict]:
        return list_available_experience_packs()

    def update_agent_experience_packs(
        self,
        *,
        project_id: str,
        agent_id: str,
        pack_names: list[str],
        replace: bool = False,
        source: str = "manual_curator",
    ) -> dict:
        profile = self.backend.services.agent_evaluation_service.set_experience_packs(
            project_id=project_id,
            agent_id=agent_id,
            pack_names=pack_names,
            replace=replace,
            source=source,
        )
        if profile is None:
            raise ValueError(f"Unknown agent_id for project: {agent_id}")
        return {"agent": profile.to_dict(), "snapshot": self.get_snapshot(project_id)}

    def review_agent_experience_pack_proposal(
        self,
        *,
        project_id: str,
        agent_id: str,
        proposal_id: str,
        decision: str,
        pack_names: list[str],
        note: str = "",
        source: str = "manual_curator",
    ) -> dict:
        profile = self.backend.services.agent_evaluation_service.review_experience_pack_proposal(
            project_id=project_id,
            agent_id=agent_id,
            proposal_id=proposal_id,
            decision=decision,
            pack_names=pack_names,
            note=note,
            source=source,
        )
        if profile is None:
            raise ValueError(f"Unknown agent_id for project: {agent_id}")
        return {"agent": profile.to_dict(), "snapshot": self.get_snapshot(project_id)}

    def review_agent_base_prompt_proposal(
        self,
        *,
        project_id: str,
        agent_id: str,
        proposal_id: str,
        decision: str,
        prompt_lines: list[str],
        note: str = "",
        source: str = "manual_curator",
    ) -> dict:
        profile = self.backend.services.agent_evaluation_service.review_base_prompt_proposal(
            project_id=project_id,
            agent_id=agent_id,
            proposal_id=proposal_id,
            decision=decision,
            prompt_lines=prompt_lines,
            note=note,
            source=source,
        )
        if profile is None:
            raise ValueError(f"Unknown agent_id for project: {agent_id}")
        return {"agent": profile.to_dict(), "snapshot": self.get_snapshot(project_id)}

    def list_project_rooms(self, project_id: str) -> list[dict]:
        return [self._snapshot_builder._serialize_room(project_id, room) for room in self.backend.services.room_service.list_rooms(project_id)]

    def create_channel_post(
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
    ) -> dict:
        post = self.backend.services.channel_post_service.create_post(
            project_id=project_id,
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
        )
        snapshot = self.get_snapshot(project_id, room_stage=room_stage, post_id=post.post_id, persist_active_room=False)
        return {"post": post.to_dict(), "snapshot": snapshot}

    def request_channel_post_review(self, *, project_id: str, post_id: str, note: str = "") -> dict:
        post = self.backend.services.channel_post_service.ensure_review_item(post_id, note=note)
        if post.project_id != project_id:
            raise ValueError(f"Unknown channel post for project: {post_id}")
        snapshot = self.get_snapshot(project_id, room_stage=post.room_stage, post_id=post.post_id, persist_active_room=False)
        return {"post": post.to_dict(), "snapshot": snapshot}

    def publish_channel_post(
        self,
        *,
        project_id: str,
        post_id: str,
        material_title: str,
        material_content: str,
        impacts: Optional[list[dict]] = None,
    ) -> dict:
        post, material, revision, impact_records = self.backend.services.channel_post_service.publish_post(
            post_id=post_id,
            material_title=material_title,
            material_content=material_content,
            impacts=impacts,
        )
        self.backend.services.content_network_service.mark_project_dirty(project_id)
        if post.project_id != project_id:
            raise ValueError(f"Unknown channel post for project: {post_id}")
        snapshot = self.get_snapshot(project_id, room_stage=post.room_stage, post_id=post.post_id, persist_active_room=False)
        return {
            "post": post.to_dict(),
            "material": material.to_dict(),
            "revision": revision.to_dict(),
            "impacts": [impact.to_dict() for impact in impact_records],
            "snapshot": snapshot,
        }

    def create_channel_post_objection(
        self,
        *,
        project_id: str,
        post_id: str,
        proposer_name: str,
        motivation: str,
        title: str | None = None,
        impact_scope: str = "",
        alternatives: str = "",
        risks: str = "",
        existing_coverage: str = "",
    ) -> dict:
        objection = self.backend.services.channel_post_service.create_objection_post(
            post_id=post_id,
            proposer_name=proposer_name,
            motivation=motivation,
            title=title,
            impact_scope=impact_scope,
            alternatives=alternatives,
            risks=risks,
            existing_coverage=existing_coverage,
        )
        self.backend.services.content_network_service.mark_project_dirty(project_id)
        if objection.project_id != project_id:
            raise ValueError(f"Unknown channel post for project: {post_id}")
        snapshot = self.get_snapshot(
            project_id,
            room_stage=objection.room_stage,
            post_id=objection.post_id,
            persist_active_room=False,
        )
        return {"post": objection.to_dict(), "snapshot": snapshot}

    def close_channel_post(
        self,
        *,
        project_id: str,
        post_id: str,
        resolution_note: str = "",
    ) -> dict:
        post, original_post, material, active_revision = self.backend.services.channel_post_service.close_post(
            post_id=post_id,
            resolution_note=resolution_note,
        )
        self.backend.services.content_network_service.mark_project_dirty(project_id)
        if post.project_id != project_id:
            raise ValueError(f"Unknown channel post for project: {post_id}")
        snapshot = self.get_snapshot(
            project_id,
            room_stage=post.room_stage,
            post_id=post.post_id,
            persist_active_room=False,
        )
        return {
            "post": post.to_dict(),
            "original_post": original_post.to_dict() if original_post is not None else None,
            "material": material.to_dict() if material is not None else None,
            "active_revision": active_revision.to_dict() if active_revision is not None else None,
            "snapshot": snapshot,
        }

    def resolve_material_impact(
        self,
        *,
        project_id: str,
        material_id: str,
        impact_id: str,
        resolution_note: str = "",
    ) -> dict:
        impact = self.backend.services.channel_post_service.resolve_material_impact(
            material_id=material_id,
            impact_id=impact_id,
            resolution_note=resolution_note,
        )
        if impact.project_id != project_id:
            raise ValueError(f"Unknown material impact for project: {impact_id}")
        material = self.backend.services.channel_post_service.get_public_material(material_id)
        room_stage = material.room_stage if material is not None else self._resolve_room_stage(project_id)
        snapshot = self.get_snapshot(project_id, room_stage=room_stage, persist_active_room=False)
        return {"impact": impact.to_dict(), "snapshot": snapshot}

    def list_project_chapters(self, project_id: str) -> list[dict]:
        return [chapter.to_dict() for chapter in self.backend.services.chapter_sequence_service.list_project_chapters(project_id)]

    def _get_project_chapter(self, project_id: str, chapter_id: str):
        chapter = next(
            (
                item
                for item in self.backend.services.chapter_sequence_service.list_project_chapters(project_id)
                if item.chapter_id == chapter_id
            ),
            None,
        )
        if chapter is None:
            raise ValueError(f"Unknown chapter_id for project: {chapter_id}")
        return chapter

    def list_project_characters(self, project_id: str) -> list[dict]:
        return [character.to_dict() for character in self.backend.services.character_registry_service.list_project_characters(project_id)]

    def list_project_foreshadows(self, project_id: str) -> list[dict]:
        return [entry.to_dict() for entry in self.backend.services.foreshadow_service.list_project_foreshadows(project_id)]

    def review_story(self, project_id: str) -> dict:
        summary = self.backend.services.summarize_project_state(project_id)
        warnings = list(summary["consistency"].get("warnings", []))
        recommendations = []
        workflow = self._workflow(project_id)
        if workflow.stage == "awaiting_canon_confirmation":
            recommendations.append("先确认当前设定，再推进结构阶段。")
        elif workflow.stage == "ready_for_outline":
            recommendations.append("当前最优先是生成正式大纲。")
        elif workflow.stage == "ready_for_detail_outline":
            recommendations.append("当前最优先是补齐下一章继续创作所需的细纲频道收口项。")
        elif workflow.stage == "ready_for_director_review":
            recommendations.append("当前最优先是补齐下一章继续创作所需的导演 guidance。")
        elif workflow.stage == "ready_for_chapter":
            recommendations.append("当前可以读取最新进展，内部规划下一章并直接生成草稿。")
        else:
            recommendations.append("当前已有章节草稿，可以继续推进下一章或安排修订。")
        return {
            "project_id": project_id,
            "summary": summary,
            "warnings": warnings,
            "recommendations": recommendations,
            "snapshot": self.get_snapshot(project_id),
        }

    def generate_next_chapter(
        self,
        project_id: str,
        chain_id: str | None = None,
        room_stage: str | None = None,
        timeout: float = 120.0,
    ) -> dict:
        workflow = self._workflow(project_id)
        target_chapter_number = self._resolve_target_chapter_number(project_id, workflow)

        def _compat_room_gate_summary(project_summary: dict | None = None) -> dict | None:
            if project_summary is not None:
                room_order = list(project_summary.get("room_order") or [])
                pending_stages = list(
                    project_summary.get("pending_room_stages_for_target_chapter")
                    or project_summary.get("pending_room_stages")
                    or []
                )
                passed_stages = [stage for stage in room_order if stage not in pending_stages]
                return {
                    "total": int(project_summary.get("total_rooms") or len(room_order)),
                    "completed": len(passed_stages),
                    "all_passed": bool(project_summary.get("all_rooms_ready_for_target_chapter")),
                    "passed_stages": passed_stages,
                    "pending_stages": pending_stages,
                }
            acceptance_state = self.backend.services.build_acceptance_snapshot(project_id)
            return _compat_room_gate_summary(acceptance_state["project_summary"])

        missing = set(workflow.chapter_gate.get("missing", []))
        if "outline" in missing:
            target_stage = room_stage or "stage1_world"
            snapshot = self.get_snapshot(project_id, chain_id=chain_id, room_stage=target_stage)
            return {
                "project_id": project_id,
                "chain_id": snapshot["chain_id"],
                "reply": "下一章前置未通过：缺少 outline。",
                "chapter_gate": workflow.chapter_gate,
                "room_gate_summary": _compat_room_gate_summary(),
                "snapshot": snapshot,
            }

        acceptance_state = self.backend.services.build_acceptance_snapshot(project_id)
        summary = acceptance_state["project_summary"]
        if not summary.get("all_rooms_ready_for_target_chapter"):
            pending_target_stages = list(summary.get("pending_room_stages_for_target_chapter") or [])
            target_stage = pending_target_stages[0] if pending_target_stages else (room_stage or "stage3_director")
            snapshot = self.get_snapshot(project_id, chain_id=chain_id, room_stage=target_stage)
            room = self.backend.services.room_service.get_room_by_stage(project_id, target_stage)
            room_label = room.title if room is not None else target_stage
            blocking_message = workflow.chapter_gate.get("blocking_message")
            room_summary = acceptance_state["summary_by_room"].get(target_stage, {})
            current_item_id = room_summary.get("current_item_id")
            current_item = next(
                (
                    item
                    for item in acceptance_state["items_by_room"].get(target_stage, [])
                    if item.get("item_id") == current_item_id
                ),
                None,
            )
            item_title = str((current_item or {}).get("title") or "").strip()
            reply = f"下一章前置未通过：{room_label} 的推进清单尚未通过，请先补齐该频道要求。"
            if blocking_message:
                reply = f"下一章前置未通过：{blocking_message}"
            if item_title:
                reply += f" 当前卡在「{item_title}」。"
            return {
                "project_id": project_id,
                "chain_id": snapshot["chain_id"],
                "reply": reply,
                "chapter_gate": workflow.chapter_gate,
                "room_gate_summary": _compat_room_gate_summary(summary),
                "project_acceptance_summary": summary,
                "snapshot": snapshot,
            }

        target_stage = room_stage or "stage3_director"
        message = self._chapter_planning_instruction(target_chapter_number)
        result = self._send_message_sync(
            project_id=project_id,
            message=message,
            chain_id=chain_id,
            timeout=timeout,
            room_stage=target_stage,
        )
        result["chapter_gate"] = self._workflow(project_id).chapter_gate
        project_acceptance_summary = self.backend.services.build_acceptance_snapshot(project_id)["project_summary"]
        result["project_acceptance_summary"] = project_acceptance_summary
        result["room_gate_summary"] = _compat_room_gate_summary(project_acceptance_summary)
        return result

    def novelize_chapter(
        self,
        project_id: str,
        chapter_id: str,
        chain_id: str | None = None,
        room_stage: str | None = None,
        timeout: float = 120.0,
    ) -> dict:
        chapter = self._get_project_chapter(project_id, chapter_id)
        cached_artifacts = None

        def _resolve_linked_artifact(artifact_id: str | None):
            nonlocal cached_artifacts
            if not artifact_id:
                return None
            if cached_artifacts is None:
                cached_artifacts = self.backend.services.artifact_service.list_project_artifacts(project_id)
            for artifact in cached_artifacts:
                if artifact.artifact_id == artifact_id:
                    return artifact
            return None

        def _load_chapter_source_artifact(kind: str, linked_artifact_id: str | None = None):
            artifact = _resolve_linked_artifact(linked_artifact_id)
            if artifact is not None:
                return artifact
            artifact = self.backend.services.artifact_service.load_latest_artifact(
                project_id,
                kind,
                chapter_number=chapter.chapter_number,
                volume_number=chapter.volume_number,
            )
            if artifact is not None or chapter.volume_number is None:
                return artifact
            return self.backend.services.artifact_service.load_latest_artifact(
                project_id,
                kind,
                chapter_number=chapter.chapter_number,
            )

        script_artifact_id = None
        if isinstance(chapter.metadata, dict):
            raw_script_artifact_id = chapter.metadata.get("script_artifact_id")
            if isinstance(raw_script_artifact_id, str) and raw_script_artifact_id.strip():
                script_artifact_id = raw_script_artifact_id.strip()

        latest_script = _load_chapter_source_artifact("chapter_script", script_artifact_id)
        latest_draft = _load_chapter_source_artifact("chapter_draft", chapter.draft_artifact_id)
        if latest_script is None and latest_draft is None:
            raise ValueError("Current chapter has no script or draft content to rewrite.")

        target_stage = room_stage or "stage3_director"
        source_summary = []
        if latest_script is not None:
            source_summary.append(f"现有 chapter_script={latest_script.title}")
        if latest_draft is not None:
            source_summary.append(f"现有 chapter_draft={latest_draft.title}")
        source_text = "；".join(source_summary) if source_summary else "当前只有章节记录"
        message = (
            f"@chapter 请处理第 {chapter.chapter_number} 章《{chapter.title}》。"
            f"{source_text}。"
            f"请先读取第 {chapter.chapter_number} 章现有的 chapter_script / chapter_draft。"
            "如果当前只有剧本式 draft，请先把剧本式内容单独保存为 kind=chapter_script。"
            "随后在不改变既有剧情事实、角色关系、顺序与结局走向的前提下，改写并保存为适合直接阅读的小说正文 kind=chapter_draft。"
            "保存时请沿用相同的 chapter_number、volume_number、chapter_title 和 room_stage。"
        )
        result = self._send_message_sync(
            project_id=project_id,
            message=message,
            chain_id=chain_id,
            timeout=timeout,
            room_stage=target_stage,
            bypass_chapter_execution_gate=True,
        )
        return result

    def cancel_canon_entry(self, project_id: str, canon_id: str) -> dict:
        entry = self.backend.services.canon_service.update_entry_status(canon_id, "proposed")
        if entry is None or entry.project_id != project_id:
            raise ValueError(f"Unknown canon_id for project: {canon_id}")
        self.backend.services.content_network_service.mark_project_dirty(project_id)
        return {"canon_entry": entry.to_dict(), "snapshot": self.get_snapshot(project_id)}

    def create_auto_run_job(
        self,
        project_id: str,
        *,
        max_steps: int = 4,
        stop_stage: str = "draft_available",
        timeout: float = 120.0,
    ) -> dict:
        existing = self.backend.services.background_job_service.list_running_by_project(project_id, "auto_run")
        if existing:
            existing_job = self.get_auto_run_job(existing[0].job_id)
            if existing_job["status"] == "running":
                return existing_job

        stage = self._resolve_room_stage(project_id)
        chain_id = self._resolve_chain(project_id, stage)
        job_id = f"autorun-{uuid.uuid4().hex[:12]}"
        self._upsert_auto_run_job(
            job_id=job_id,
            project_id=project_id,
            chain_id=chain_id,
            status="running",
            max_steps=max_steps,
            stop_stage=stop_stage,
            timeout=timeout,
            pause_requested=False,
            steps=[],
            metrics=self._build_auto_run_metrics(),
        )

        def worker() -> None:
            heartbeat_stop = threading.Event()

            def heartbeat() -> None:
                while not heartbeat_stop.wait(10.0):
                    self._heartbeat_background_job(job_id)

            heartbeat_thread = threading.Thread(target=heartbeat, daemon=True)
            heartbeat_thread.start()

            def should_stop() -> bool:
                current = self._safe_background_job_get(job_id)
                if current is None:
                    return True
                if current.status != "running":
                    return True
                return bool(current.payload.get("pause_requested"))

            try:
                def progress(step: dict, _snapshot: dict, next_chain: str, metrics: dict) -> None:
                    del _snapshot
                    current = self._safe_background_job_get(job_id)
                    pause_requested = bool(current is not None and current.payload.get("pause_requested"))
                    self._safe_upsert_auto_run_job(
                        job_id=job_id,
                        project_id=project_id,
                        chain_id=next_chain,
                        status="running",
                        max_steps=max_steps,
                        stop_stage=stop_stage,
                        timeout=timeout,
                        pause_requested=pause_requested,
                        steps=[step],
                        metrics=metrics,
                    )

                result = self._run_autopilot_sync(
                    project_id,
                    job_id=job_id,
                    max_steps=max_steps,
                    stop_stage=stop_stage,
                    timeout=timeout,
                    progress_callback=progress,
                    should_stop=should_stop,
                )
                if result.get("stopped"):
                    self._safe_upsert_auto_run_job(
                        job_id=job_id,
                        project_id=project_id,
                        chain_id=result["snapshot"]["chain_id"],
                        status="paused",
                        max_steps=max_steps,
                        stop_stage=stop_stage,
                        timeout=timeout,
                        pause_requested=True,
                        result=result,
                        steps=result["steps"],
                        metrics=result.get("metrics"),
                        error="Paused by user.",
                    )
                    return
                self._safe_upsert_auto_run_job(
                    job_id=job_id,
                    project_id=project_id,
                    chain_id=result["snapshot"]["chain_id"],
                    status="completed",
                    max_steps=max_steps,
                    stop_stage=stop_stage,
                    timeout=timeout,
                    pause_requested=False,
                    result=result,
                    steps=result["steps"],
                    metrics=result.get("metrics"),
                )
            except Exception as exc:  # pragma: no cover - defensive background path
                current = self._safe_background_job_get(job_id)
                current_payload = current.payload if current is not None else {}
                existing_metrics = self._copy_auto_run_metrics(current_payload.get("metrics"))
                workflow_diagnostics = self._safe_current_workflow_diagnostics(project_id)
                error_diagnostics = self._extract_auto_run_error_diagnostics(exc)
                partial_steps = getattr(exc, "_auto_run_partial_steps", None)
                if not isinstance(partial_steps, list):
                    partial_steps = []
                existing_metrics["error_step_id"] = getattr(exc, "_auto_run_error_step_id", existing_metrics.get("error_step_id"))
                existing_metrics["error_category"] = error_diagnostics["error_category"]
                existing_metrics["last_blocking_reason"] = workflow_diagnostics.get("blocking_reason") or error_diagnostics["last_blocking_reason"]
                existing_metrics["last_blocking_message"] = workflow_diagnostics.get("blocking_message") or error_diagnostics["last_blocking_message"]
                existing_metrics["original_id"] = error_diagnostics["original_id"]
                for key in (
                    "error_code",
                    "error_stage",
                    "tool_name",
                    "acceptance_item_id",
                    "room_stage",
                    "latest_result_id",
                    "request_source",
                    "action_hint",
                ):
                    existing_metrics[key] = error_diagnostics.get(key)
                existing_metrics["ended_at"] = datetime.now().isoformat()
                existing_metrics["total_duration_ms"] = int(existing_metrics.get("proxy_ms_total", 0)) + int(existing_metrics.get("send_ms_total", 0))
                self._safe_upsert_auto_run_job(
                    job_id=job_id,
                    project_id=project_id,
                    chain_id=current.chain_id if current is not None else chain_id,
                    status="failed",
                    max_steps=max_steps,
                    stop_stage=stop_stage,
                    timeout=timeout,
                    pause_requested=False,
                    steps=partial_steps,
                    metrics=existing_metrics,
                    diagnostics={
                        "error_category": error_diagnostics["error_category"],
                        "last_blocking_reason": existing_metrics["last_blocking_reason"],
                        "last_blocking_message": existing_metrics["last_blocking_message"],
                        "original_id": error_diagnostics["original_id"],
                        "error_code": error_diagnostics.get("error_code"),
                        "error_stage": error_diagnostics.get("error_stage"),
                        "tool_name": error_diagnostics.get("tool_name"),
                        "acceptance_item_id": error_diagnostics.get("acceptance_item_id"),
                        "room_stage": error_diagnostics.get("room_stage"),
                        "latest_result_id": error_diagnostics.get("latest_result_id"),
                        "request_source": error_diagnostics.get("request_source"),
                        "action_hint": error_diagnostics.get("action_hint"),
                    },
                    error=error_diagnostics["error_message"],
                )
            finally:
                heartbeat_stop.set()

        threading.Thread(target=worker, daemon=True).start()
        return self.get_auto_run_job(job_id)

    def list_auto_run_jobs(self, project_id: str) -> dict:
        existing = self.backend.services.background_job_service.list_running_by_project(project_id, "auto_run")
        if existing:
            job = self.get_auto_run_job(existing[0].job_id)
            return {"job": job}
        return {"job": None}

    def get_auto_run_job(self, job_id: str) -> dict:
        job = self.backend.services.background_job_service.get(job_id)
        if job is None or job.kind != "auto_run":
            raise ValueError(f"Unknown auto_run job_id: {job_id}")
        try:
            requested_timeout = float(job.payload.get("timeout", 120.0))
        except (TypeError, ValueError):
            requested_timeout = 120.0
        idle_timeout_seconds = max(120.0, requested_timeout + 20.0)
        total_timeout_seconds = max(idle_timeout_seconds + 120.0, (requested_timeout * 3.0) + 60.0)
        payload = self._mark_stale_job_if_needed(
            job.to_dict(),
            stale_after_seconds=idle_timeout_seconds,
            max_running_seconds=total_timeout_seconds,
        )
        payload["snapshot"] = self.get_snapshot(payload["project_id"], chain_id=payload["chain_id"])
        return payload

    def pause_auto_run_job(self, job_id: str) -> dict:
        job = self.backend.services.background_job_service.get(job_id)
        if job is None or job.kind != "auto_run":
            raise ValueError(f"Unknown auto_run job_id: {job_id}")
        if job.status != "running":
            return self.get_auto_run_job(job_id)
        payload = dict(job.payload)
        payload["pause_requested"] = True
        self.backend.services.background_job_service.upsert(
            job_id=job.job_id,
            project_id=job.project_id,
            kind=job.kind,
            chain_id=job.chain_id,
            status="running",
            payload=payload,
            result=job.result,
            steps=job.steps,
            error=job.error,
        )
        return self.get_auto_run_job(job_id)

    def auto_run_project(
        self,
        project_id: str,
        *,
        max_steps: int = 4,
        stop_stage: str = "draft_available",
        timeout: float = 120.0,
    ) -> dict:
        return self._run_autopilot_sync(project_id, max_steps=max_steps, stop_stage=stop_stage, timeout=timeout)

    def create_room(
        self,
        project_id: str,
        title: str,
        description: str = "",
        owner_agent_id: str | None = None,
        stage: str | None = None,
    ) -> dict:
        room = self.backend.services.room_service.create_room(project_id, title, description, owner_agent_id, stage)
        self.backend.services.room_thread_service.ensure_thread(room)
        workflow = self._workflow(project_id)
        self.backend.services.workflow_state_service.upsert(project_id, workflow, active_room_stage=room.stage)
        return {"room": self._snapshot_builder._serialize_room(project_id, room), "snapshot": self.get_snapshot(project_id)}

    def reorder_rooms(self, project_id: str, room_ids: list[str]) -> dict:
        rooms = self.backend.services.room_service.reorder_rooms(project_id, room_ids)
        return {
            "rooms": [self._snapshot_builder._serialize_room(project_id, room) for room in rooms],
            "snapshot": self.get_snapshot(project_id),
        }

    def list_rollback_requests(self, project_id: str) -> dict:
        requests = self.backend.services.rollback_request_service.list_project_requests(project_id, include_archived=False)
        summary = self.backend.services.rollback_request_service.summarize_project_requests(project_id)
        return {
            "rollback_requests": [request.to_dict() for request in requests],
            "rollback_summary": summary,
        }

    def create_rollback_request(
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
    ) -> dict:
        request = self.backend.services.rollback_request_service.create_request(
            project_id=project_id,
            source_room_stage=source_room_stage,
            target_room_stage=target_room_stage,
            severity=severity,
            reason=reason,
            expected_fix=expected_fix,
            source_acceptance_item_id=source_acceptance_item_id,
            target_acceptance_item_id=target_acceptance_item_id,
            source_chain_id=source_chain_id,
            source_packet_id=source_packet_id,
        )
        workflow = self._workflow(project_id)
        focus_stage = request.target_room_stage if request.severity == "hard" else self._resolve_room_stage(project_id)
        self.backend.services.workflow_state_service.upsert(project_id, workflow, active_room_stage=focus_stage)
        return {
            "rollback_request": request.to_dict(),
            "snapshot": self.get_snapshot(project_id, room_stage=focus_stage),
        }

    def resolve_rollback_request(
        self,
        *,
        project_id: str,
        rollback_id: str,
        resolution_note: str = "",
    ) -> dict:
        existing = self.backend.services.rollback_request_service.get(rollback_id)
        if existing is None or existing.project_id != project_id:
            raise ValueError(f"Unknown rollback request for project: {rollback_id}")
        request = self.backend.services.rollback_request_service.resolve_request(
            rollback_id,
            resolution_note=resolution_note,
        )
        workflow = self._workflow(project_id)
        focus_stage = self._rollback_focus_stage(project_id)
        if focus_stage is None and existing.severity == "hard":
            focus_stage = existing.source_room_stage
        if focus_stage is None:
            persisted = self.backend.services.workflow_state_service.get(project_id)
            focus_stage = persisted.active_room_stage if persisted is not None else workflow_room_stage(workflow)
        self.backend.services.workflow_state_service.upsert(project_id, workflow, active_room_stage=focus_stage)
        return {
            "rollback_request": request.to_dict(),
            "snapshot": self.get_snapshot(project_id, room_stage=focus_stage),
        }

    def update_review_policy(
        self,
        *,
        project_id: str,
        granularity: str | None = None,
        trigger: str | None = None,
    ) -> dict:
        workflow = self._workflow(project_id)
        persisted = self.backend.services.workflow_state_service.get(project_id)
        merged_policy = merge_review_policy(
            current_metadata=persisted.metadata if persisted is not None else None,
            granularity=granularity,
            trigger=trigger,
        )
        metadata = dict(persisted.metadata) if persisted is not None else {}
        metadata[REVIEW_POLICY_METADATA_KEY] = merged_policy
        active_room_stage = persisted.active_room_stage if persisted is not None else workflow_room_stage(workflow)
        self.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage=active_room_stage,
            metadata=metadata,
        )
        return {
            "review_policy": merged_policy,
            "snapshot": self.get_snapshot(project_id, room_stage=active_room_stage),
        }

    def request_acceptance_review(
        self,
        *,
        project_id: str,
        item_id: str,
        note: str = "",
    ) -> dict:
        item = self.backend.services.acceptance_checklist_service.get_item(item_id)
        if item is None or item.project_id != project_id:
            raise ValueError(f"Unknown acceptance item for project: {item_id}")

        session = self._get_or_create_session(project_id)
        chain_id = self._resolve_chain(project_id, item.room_stage)
        chain_id = self._sync_rollover(project_id, item.room_stage, session.runtime, chain_id)
        reply, session = self._request_acceptance_review_sync(
            project_id=project_id,
            item_id=item.item_id,
            room_stage=item.room_stage,
            chain_id=chain_id,
            note=note,
        )
        chain_id = self._sync_rollover(project_id, item.room_stage, session.runtime, chain_id)
        workflow = self._workflow(project_id)
        self.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage=item.room_stage,
        )
        refreshed_item = self.backend.services.acceptance_checklist_service.get_item(item.item_id) or item
        snapshot = self._snapshot_builder.build_snapshot(
            runtime=session.runtime,
            project_id=project_id,
            chain_id=chain_id,
            current_room_stage=item.room_stage,
        )
        return {
            "item": refreshed_item.to_dict(),
            "reply": reply,
            "snapshot": snapshot,
        }

    def request_room_stage_review(
        self,
        *,
        project_id: str,
        room_stage: str,
        note: str = "",
    ) -> dict:
        room = self.backend.services.room_service.get_room_by_stage(project_id, room_stage)
        if room is None:
            raise ValueError(f"Unknown room stage for project: {room_stage}")

        session = self._get_or_create_session(project_id)
        chain_id = self._resolve_chain(project_id, room_stage)
        chain_id = self._sync_rollover(project_id, room_stage, session.runtime, chain_id)
        reply, session = self._request_room_stage_review_sync(
            project_id=project_id,
            room_stage=room_stage,
            chain_id=chain_id,
            note=note,
        )
        chain_id = self._sync_rollover(project_id, room_stage, session.runtime, chain_id)
        workflow = self._workflow(project_id)
        self.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage=room_stage,
        )
        snapshot = self._snapshot_builder.build_snapshot(
            runtime=session.runtime,
            project_id=project_id,
            chain_id=chain_id,
            current_room_stage=room_stage,
        )
        return {
            "room_stage": room_stage,
            "reply": reply,
            "snapshot": snapshot,
        }

    def create_acceptance_item(
        self,
        *,
        project_id: str,
        room_stage: str,
        title: str,
        supplemental_content: str = "",
        expected_result: str = "",
        discussion_direction: str = "",
        acceptance_criteria: Optional[list[str]] = None,
    ) -> dict:
        item = self.backend.services.acceptance_checklist_service.create_custom_item(
            project_id=project_id,
            room_stage=room_stage,
            title=title,
            supplemental_content=supplemental_content,
            expected_result=expected_result,
            discussion_direction=discussion_direction,
            acceptance_criteria=list(acceptance_criteria or []),
        )
        return {"item": item.to_dict(), "snapshot": self.get_snapshot(project_id, room_stage=room_stage)}

    def update_acceptance_item(
        self,
        *,
        project_id: str,
        item_id: str,
        title: str | None = None,
        supplemental_content: str | None = None,
        expected_result: str | None = None,
        discussion_direction: str | None = None,
        acceptance_criteria: Optional[list[str]] = None,
    ) -> dict:
        item = self.backend.services.acceptance_checklist_service.update_item(
            item_id,
            title=title,
            supplemental_content=supplemental_content,
            expected_result=expected_result,
            discussion_direction=discussion_direction,
            acceptance_criteria=list(acceptance_criteria) if acceptance_criteria is not None else None,
        )
        if item.project_id != project_id:
            raise ValueError(f"Unknown acceptance item for project: {item_id}")
        return {"item": item.to_dict(), "snapshot": self.get_snapshot(project_id, room_stage=item.room_stage)}

    def reorder_acceptance_items(self, project_id: str, room_stage: str, item_ids: list[str]) -> dict:
        items = self.backend.services.acceptance_checklist_service.reorder_room_items(project_id, room_stage, item_ids)
        return {"items": [item.to_dict() for item in items], "snapshot": self.get_snapshot(project_id, room_stage=room_stage)}

    def reopen_acceptance_item(self, project_id: str, item_id: str) -> dict:
        item = self.backend.services.acceptance_checklist_service.reopen_item(item_id)
        if item.project_id != project_id:
            raise ValueError(f"Unknown acceptance item for project: {item_id}")
        return {"item": item.to_dict(), "snapshot": self.get_snapshot(project_id, room_stage=item.room_stage)}

    def archive_acceptance_item(self, project_id: str, item_id: str) -> dict:
        item = self.backend.services.acceptance_checklist_service.archive_item(item_id)
        if item.project_id != project_id:
            raise ValueError(f"Unknown acceptance item for project: {item_id}")
        return {"item": item.to_dict(), "snapshot": self.get_snapshot(project_id, room_stage=item.room_stage)}

    def restore_acceptance_item(self, project_id: str, item_id: str) -> dict:
        item = self.backend.services.acceptance_checklist_service.restore_item(item_id)
        if item.project_id != project_id:
            raise ValueError(f"Unknown acceptance item for project: {item_id}")
        return {"item": item.to_dict(), "snapshot": self.get_snapshot(project_id, room_stage=item.room_stage)}

    def delete_acceptance_item(self, project_id: str, item_id: str) -> dict:
        item = self.backend.services.acceptance_checklist_service.get_item(item_id)
        if item is None or item.project_id != project_id:
            raise ValueError(f"Unknown acceptance item for project: {item_id}")
        room_stage = item.room_stage
        self.backend.services.acceptance_checklist_service.delete_item(item_id)
        return {"deleted": True, "item_id": item_id, "snapshot": self.get_snapshot(project_id, room_stage=room_stage)}

    def reject_acceptance_item(self, project_id: str, item_id: str, reason: str) -> dict:
        item = self.backend.services.acceptance_checklist_service.mark_revision_needed(item_id, reason)
        if item.project_id != project_id:
            raise ValueError(f"Unknown acceptance item for project: {item_id}")
        return {"item": item.to_dict(), "snapshot": self.get_snapshot(project_id, room_stage=item.room_stage)}

    def get_artifact_provenance(self, project_id: str, artifact_id: str) -> list[dict]:
        entries = self.backend.services.provenance_service.list_by_artifact(artifact_id)
        return [entry.to_dict() for entry in entries]

    def invite_agent_to_room(self, project_id: str, stage: str, agent_id: str) -> dict:
        invite_result = self.backend.services.room_service.invite_agent(project_id, stage, agent_id)
        with self._lock:
            if project_id in self._sessions:
                session = self._sessions.pop(project_id)
                session.runtime.workspace.close()
        return {
            "agent": invite_result.agent.to_dict(),
            "stage": stage,
            "invited": invite_result.added,
            "already_member": invite_result.already_member,
            "snapshot": self.get_snapshot(project_id),
        }

    def create_agent(
        self,
        project_id: str,
        name: str,
        label: str,
        description: str,
        kind: str = "specialist",
        system_prompt: str | None = None,
    ) -> dict:
        agent = self.backend.services.agent_registry_service.create_agent(
            project_id=project_id,
            name=name,
            label=label,
            description=description,
            kind=kind,
            system_prompt=system_prompt,
        )
        with self._lock:
            if project_id in self._sessions:
                session = self._sessions.pop(project_id)
                session.runtime.workspace.close()
        return {"agent": agent.to_dict(), "snapshot": self.get_snapshot(project_id)}

    def activate_room(self, project_id: str, stage: str) -> dict:
        blocking_stage = self._rollback_focus_stage(project_id)
        effective_stage = stage
        if blocking_stage and blocking_stage != stage and room_stage_rank(stage) >= room_stage_rank(blocking_stage):
            effective_stage = blocking_stage
        room, _ = self._ensure_room_thread(project_id, effective_stage)
        workflow = self._workflow(project_id)
        self.backend.services.workflow_state_service.upsert(project_id, workflow, active_room_stage=effective_stage)
        return {
            "stage": effective_stage,
            "blocked_by_rollback": effective_stage != stage,
            "snapshot": self.get_snapshot(project_id, room_stage=room.stage),
        }

    def get_status(self) -> dict:
        env_path = self.config.env_path.resolve() if isinstance(self.config.env_path, Path) else self.config.env_path
        return {
            "status": "ok" if self.agent_runtime is not None else "error",
            "provider": self.agent_runtime.llm_config.provider if self.agent_runtime is not None else "openai",
            "model": self.agent_runtime.llm_config.model if self.agent_runtime is not None else None,
            "provider_source": self.agent_runtime.mode_source if self.agent_runtime is not None else None,
            "config_valid": self.agent_runtime is not None,
            "error": self._runtime_error,
            "env_path": str(env_path) if env_path else None,
            "env_exists": bool(env_path and Path(env_path).exists()),
            "data_dir": str(self.config.data_dir),
        }

    def reload_runtime(self) -> dict:
        with self._lock:
            self._resolve_runtime()
            for session in self._sessions.values():
                session.runtime.workspace.close()
            self._sessions.clear()
        return self.get_status()

    def create_project(self, title: str, genre: str, premise: str) -> dict:
        project = self.backend.create_project(title=title, genre=genre, premise=premise)
        return self.get_snapshot(project.project_id)

    def delete_project(self, project_id: str) -> dict:
        project = self.backend.get_project(project_id)
        if project is None:
            raise ValueError(f"Unknown project_id: {project_id}")

        with self._lock:
            session = self._sessions.pop(project_id, None)
            if session is not None:
                session.runtime.workspace.close()

        deleted = self.backend.delete_project(project_id)
        if not deleted:
            raise ValueError(f"Unknown project_id: {project_id}")

        workspace_path = Path(self._workspace_db_path(project_id))
        for suffix in ("", "-wal", "-shm"):
            target = workspace_path if not suffix else Path(f"{workspace_path}{suffix}")
            try:
                target.unlink(missing_ok=True)
            except OSError:
                continue

        return {
            "project_id": project_id,
            "title": project.title,
            "deleted": True,
        }

    def send_message(
        self,
        project_id: str,
        message: str,
        chain_id: str | None = None,
        timeout: float = 60.0,
        room_stage: str | None = None,
        post_id: str | None = None,
        acceptance_item_id: str | None = None,
    ) -> dict:
        return self._send_message_sync(
            project_id,
            message,
            chain_id=chain_id,
            timeout=timeout,
            room_stage=room_stage,
            post_id=post_id,
            acceptance_item_id=acceptance_item_id,
        )

    def truncate_chat_history(
        self,
        project_id: str,
        packet_id: str,
        *,
        chain_id: str | None = None,
        room_stage: str | None = None,
        post_id: str | None = None,
        inclusive: bool = False,
    ) -> dict:
        session = self._get_or_create_session(project_id)
        stage = self._resolve_room_stage(project_id, room_stage, post_id=post_id)
        active_chain_id = self._resolve_chain(project_id, stage, None, post_id=post_id)
        manager = session.runtime.workspace.info_manager
        packet = manager.get_by_id(packet_id)
        if packet is None:
            raise ValueError(f"Unknown packet_id: {packet_id}")
        target_chain_id = chain_id or packet.chain_id
        if packet.chain_id != target_chain_id:
            raise ValueError("Selected message does not belong to the specified chat chain.")

        visible_chain_ids = self._snapshot_builder._snapshot_chain_ids(
            session.runtime,
            project_id,
            stage,
            active_chain_id,
            current_post_id=post_id,
        )
        if target_chain_id not in visible_chain_ids:
            raise ValueError("Selected message does not belong to the current visible chat history.")

        visible_packets = self._snapshot_builder._iter_snapshot_packets(session.runtime, visible_chain_ids)
        selected_index = next((index for index, item in enumerate(visible_packets) if item.id == packet_id), -1)
        if selected_index < 0:
            raise ValueError("Selected message does not belong to the current visible chat history.")
        delete_start = selected_index if inclusive else selected_index + 1
        delete_packet_ids = [item.id for item in visible_packets[delete_start:]]
        deleted_packet_count = manager.delete_by_ids(delete_packet_ids)

        snapshot_chain_id = active_chain_id
        if target_chain_id != active_chain_id:
            predecessor_chain_id = self._snapshot_builder._find_rollover_predecessor(session.runtime, target_chain_id)
            if post_id:
                self.backend.services.channel_post_service.switch_post_chain(
                    post_id,
                    current_chain_id=target_chain_id,
                    previous_chain_id=predecessor_chain_id,
                    metadata={"updated_by": "truncate"},
                )
            else:
                room, _ = self._ensure_room_thread(project_id, stage)
                self.backend.services.room_thread_service.switch_chain(
                    room,
                    current_chain_id=target_chain_id,
                    previous_chain_id=predecessor_chain_id,
                    metadata={"updated_by": "truncate"},
                )
            snapshot_chain_id = target_chain_id
        snapshot = self.get_snapshot(
            project_id,
            chain_id=snapshot_chain_id,
            room_stage=stage,
            post_id=post_id,
            persist_active_room=False,
        )
        return {
            "project_id": project_id,
            "chain_id": target_chain_id,
            "post_id": post_id,
            "packet_id": packet_id,
            "deleted_packet_count": deleted_packet_count,
            "snapshot": snapshot,
        }

    def regenerate_chat_reply(
        self,
        project_id: str,
        packet_id: str,
        *,
        chain_id: str | None = None,
        room_stage: str | None = None,
        post_id: str | None = None,
        timeout: float = 60.0,
    ) -> dict:
        session = self._get_or_create_session(project_id)
        stage = self._resolve_room_stage(project_id, room_stage, post_id=post_id)
        active_chain_id = self._resolve_chain(project_id, stage, None, post_id=post_id)
        manager = session.runtime.workspace.info_manager
        packet = manager.get_by_id(packet_id)
        if packet is None:
            raise ValueError(f"Unknown packet_id: {packet_id}")
        target_chain_id = chain_id or packet.chain_id
        if packet.chain_id != target_chain_id:
            raise ValueError("Selected message does not belong to the specified chat chain.")

        visible_chain_ids = self._snapshot_builder._snapshot_chain_ids(
            session.runtime,
            project_id,
            stage,
            active_chain_id,
            current_post_id=post_id,
        )
        conversation = self._snapshot_builder._conversation(session.runtime, project_id, visible_chain_ids)
        selected_index = next((index for index, item in enumerate(conversation) if item.get("packet_id") == packet_id), -1)
        if selected_index < 0:
            raise ValueError("Selected message does not belong to the current visible conversation.")
        selected_item = conversation[selected_index]
        selected_role = str(selected_item.get("role") or "")
        if selected_role == "assistant":
            source_user_item = next(
                (item for item in reversed(conversation[:selected_index]) if str(item.get("role") or "") == "user"),
                None,
            )
            if source_user_item is None:
                raise ValueError("No preceding user message was found for regeneration.")
            truncate_packet_id = packet_id
            truncate_inclusive = True
        elif selected_role == "user":
            source_user_item = selected_item
            truncate_packet_id = packet_id
            truncate_inclusive = False
        else:
            raise ValueError("Only user or assistant messages can be regenerated.")

        truncate_result = self.truncate_chat_history(
            project_id,
            truncate_packet_id,
            chain_id=target_chain_id,
            room_stage=stage,
            post_id=post_id,
            inclusive=truncate_inclusive,
        )

        session = self._get_or_create_session(project_id)
        post = self._get_post(project_id, post_id)
        regenerated_chain_id = str(truncate_result["snapshot"]["chain_id"] or target_chain_id)
        source_message = str(source_user_item.get("content") or "").strip()
        if not source_message:
            raise ValueError("The selected user message is empty and cannot be regenerated.")
        explicit_target, cleaned_message, display_message = self._resolve_target_mention(
            project_id,
            stage,
            source_message,
            allow_project_agents=True,
        )
        target_processor = explicit_target or self._owner_for_stage(project_id, stage)
        allow_room_default_acceptance = source_user_item.get("acceptance_item_id") is not None or post_id is not None
        resolved_acceptance_item = self._resolve_acceptance_item(
            project_id,
            stage,
            acceptance_item_id=source_user_item.get("acceptance_item_id"),
            post_id=post_id,
            allow_room_default=allow_room_default_acceptance,
        )
        resolved_acceptance_item_id = resolved_acceptance_item["item_id"] if resolved_acceptance_item is not None else None
        if (
            explicit_target == ACCEPTANCE_REVIEWER_AGENT_NAME
            and resolved_acceptance_item_id is None
            and self._review_policy(project_id).get("granularity") == "per_room"
        ):
            reply, session = self._request_room_stage_review_sync(
                project_id=project_id,
                room_stage=stage,
                chain_id=regenerated_chain_id,
                post_id=post_id,
                note=cleaned_message or display_message or source_message,
            )
            snapshot = self._snapshot_builder.build_snapshot(
                runtime=session.runtime,
                project_id=project_id,
                chain_id=regenerated_chain_id,
                current_room_stage=stage,
                current_post_id=post_id,
            )
            return {
                "project_id": project_id,
                "chain_id": regenerated_chain_id,
                "post_id": post_id,
                "acceptance_item_id": None,
                "reply": reply,
                "regenerated_from_packet_id": packet_id,
                "snapshot": snapshot,
            }
        acceptance_request_metadata = self._acceptance_request_metadata(resolved_acceptance_item)
        if resolved_acceptance_item is not None and resolved_acceptance_item["status"] in {"pending", "discussing"}:
            assert resolved_acceptance_item_id is not None
            self.backend.services.acceptance_checklist_service.mark_discussing(resolved_acceptance_item_id)
        tool_execution_metadata = self._infer_tool_execution_metadata(display_message or source_message)
        preferred_tool_name = str(tool_execution_metadata.get("preferred_tool_name") or "").strip()
        session, regenerated_chain_id, resolved_acceptance_item, resolved_acceptance_item_id, refreshed_acceptance_request_metadata = self._preflight_action_review_refresh(
            project_id=project_id,
            chain_id=regenerated_chain_id,
            room_stage=stage,
            target_processor=target_processor,
            acceptance_item_id=source_user_item.get("acceptance_item_id"),
            post_id=post_id,
            preferred_tool_name=preferred_tool_name,
            note="用户已给出新反馈，重试前先刷新当前验收复核",
        )
        acceptance_request_metadata = refreshed_acceptance_request_metadata or self._acceptance_request_metadata(resolved_acceptance_item)
        request_message = self._build_internal_message(
            project_id,
            stage,
            cleaned_message or display_message or source_message,
            acceptance_item_id=resolved_acceptance_item_id,
            post_id=post_id,
            allow_room_default=allow_room_default_acceptance,
            tool_execution_metadata=tool_execution_metadata,
        )
        previous_count = count_normal_packets(session.runtime, regenerated_chain_id, [target_processor])
        previous_error_ids = {
            existing_packet.id
            for existing_packet in get_chain_packets(session.runtime.workspace, regenerated_chain_id)
            if existing_packet.type == PacketType.ERROR
        }
        previous_packet_ids = {
            existing_packet.id for existing_packet in get_chain_packets(session.runtime.workspace, regenerated_chain_id)
        }
        self._dispatch_request(
            session.runtime,
            chain_id=regenerated_chain_id,
            sender_id="user",
            content=request_message,
            target_processor=target_processor,
            acceptance_item_id=resolved_acceptance_item_id,
            hidden_from_snapshot=True,
            extra_metadata={**acceptance_request_metadata, **tool_execution_metadata, "room_stage": stage},
        )
        try:
            reply_packet = wait_for_next_normal_packet(
                session.runtime,
                chain_id=regenerated_chain_id,
                previous_count=previous_count,
                timeout=timeout,
                sender_prefixes=[target_processor],
                max_total_timeout=max(timeout * 2, timeout + 20.0),
                existing_error_ids=previous_error_ids,
                allow_terminal_response=True,
            )
            reply_packet, session = self._follow_agent_mentions(
                session=session,
                project_id=project_id,
                stage=stage,
                chain_id=regenerated_chain_id,
                initial_packet=reply_packet,
                initial_target=target_processor,
                timeout=timeout,
                acceptance_item_id=resolved_acceptance_item_id,
            )
        except RuntimeError as exc:
            if not self._is_empty_reply_error(exc):
                raise
            session = self._get_or_create_session(project_id)
            reply_packet = self._recover_visible_reply_packet(
                session.runtime,
                regenerated_chain_id,
                previous_packet_ids,
            )
            if reply_packet is None:
                raise
        reply = str(reply_packet.content)
        session = self._get_or_create_session(project_id)
        stage_advance = self._extract_stage_advance(session.runtime, regenerated_chain_id, previous_packet_ids)
        active_room_override = self._extract_active_room_override(session.runtime, regenerated_chain_id, previous_packet_ids)
        regenerated_chain_id = self._sync_rollover(project_id, stage, session.runtime, regenerated_chain_id, post_id=post_id)
        if stage_advance is None:
            stage_advance = self._extract_stage_advance(session.runtime, regenerated_chain_id, previous_packet_ids)
        if active_room_override is None:
            active_room_override = self._extract_active_room_override(session.runtime, regenerated_chain_id, previous_packet_ids)
        if self._should_auto_request_acceptance_review(
            project_id=project_id,
            item_id=resolved_acceptance_item_id,
            target_processor=target_processor,
        ):
            assert resolved_acceptance_item_id is not None
            try:
                _, session = self._request_acceptance_review_sync(
                    project_id=project_id,
                    item_id=resolved_acceptance_item_id,
                    room_stage=stage,
                    chain_id=regenerated_chain_id,
                    post_id=post_id,
                    note="自动逐项复核",
                )
                regenerated_chain_id = self._sync_rollover(
                    project_id,
                    stage,
                    session.runtime,
                    regenerated_chain_id,
                    post_id=post_id,
                )
            except Exception:
                session = self._get_or_create_session(project_id)
        if self._should_auto_request_room_stage_review(
            project_id=project_id,
            room_stage=stage,
            target_processor=target_processor,
        ):
            try:
                _, session = self._request_room_stage_review_sync(
                    project_id=project_id,
                    room_stage=stage,
                    chain_id=regenerated_chain_id,
                    post_id=post_id,
                    note="自动频道复核",
                )
                regenerated_chain_id = self._sync_rollover(
                    project_id,
                    stage,
                    session.runtime,
                    regenerated_chain_id,
                    post_id=post_id,
                )
            except Exception:
                session = self._get_or_create_session(project_id)
        next_stage = self._apply_stage_advance(project_id, stage_advance) if stage_advance else stage
        if active_room_override:
            next_stage = active_room_override
        workflow = self._workflow(project_id)
        self.backend.services.workflow_state_service.upsert(project_id, workflow, active_room_stage=next_stage)
        snapshot_stage = post.room_stage if post is not None else next_stage
        final_chain_id = self._resolve_chain(
            project_id,
            snapshot_stage,
            post_id=post_id,
        )
        snapshot = self._snapshot_builder.build_snapshot(
            runtime=session.runtime,
            project_id=project_id,
            chain_id=final_chain_id,
            current_room_stage=snapshot_stage,
            current_post_id=post_id,
        )
        return {
            "project_id": project_id,
            "chain_id": final_chain_id,
            "post_id": post_id,
            "acceptance_item_id": resolved_acceptance_item_id,
            "reply": reply,
            "regenerated_from_packet_id": packet_id,
            "snapshot": snapshot,
        }

    def create_chat_job(
        self,
        project_id: str,
        message: str,
        chain_id: str | None = None,
        timeout: float = 60.0,
        room_stage: str | None = None,
        post_id: str | None = None,
        acceptance_item_id: str | None = None,
    ) -> dict:
        stage = self._resolve_room_stage(project_id, room_stage, post_id=post_id)
        resolved_chain_id = self._resolve_chain(project_id, stage, chain_id, post_id=post_id)
        job_id = f"job-{uuid.uuid4().hex[:12]}"
        self.backend.services.background_job_service.upsert(
            job_id=job_id,
            project_id=project_id,
            kind="chat",
            chain_id=resolved_chain_id,
            status="running",
            payload=self._chat_job_payload(
                message=message,
                timeout=timeout,
                room_stage=room_stage,
                post_id=post_id,
                acceptance_item_id=acceptance_item_id,
            ),
            steps=[],
        )

        def worker() -> None:
            heartbeat_stop = threading.Event()

            def heartbeat() -> None:
                while not heartbeat_stop.wait(10.0):
                    self._heartbeat_background_job(job_id)

            heartbeat_thread = threading.Thread(target=heartbeat, daemon=True)
            heartbeat_thread.start()

            try:
                result = self._send_message_sync(
                    project_id=project_id,
                    message=message,
                    chain_id=resolved_chain_id,
                    timeout=timeout,
                    room_stage=room_stage,
                    post_id=post_id,
                    acceptance_item_id=acceptance_item_id,
                )
                self.backend.services.background_job_service.upsert(
                    job_id=job_id,
                    project_id=project_id,
                    kind="chat",
                    chain_id=result["chain_id"],
                    status="completed",
                    payload=self._chat_job_payload(
                        message=message,
                        timeout=timeout,
                        room_stage=room_stage,
                        post_id=post_id,
                        acceptance_item_id=acceptance_item_id,
                        diagnostics=result.get("diagnostics"),
                    ),
                    result=result,
                    steps=[],
                )
            except Exception as exc:  # pragma: no cover - defensive background path
                diagnostics = self._extract_auto_run_error_diagnostics(exc)
                self.backend.services.background_job_service.upsert(
                    job_id=job_id,
                    project_id=project_id,
                    kind="chat",
                    chain_id=resolved_chain_id,
                    status="failed",
                    payload=self._chat_job_payload(
                        message=message,
                        timeout=timeout,
                        room_stage=room_stage,
                        post_id=post_id,
                        acceptance_item_id=acceptance_item_id,
                        diagnostics=diagnostics,
                    ),
                    steps=[],
                    error=diagnostics["error_message"],
                )
            finally:
                heartbeat_stop.set()

        threading.Thread(target=worker, daemon=True).start()
        return self.get_chat_job(job_id)

    def create_regenerate_job(
        self,
        project_id: str,
        packet_id: str,
        *,
        chain_id: str | None = None,
        timeout: float = 60.0,
        room_stage: str | None = None,
        post_id: str | None = None,
    ) -> dict:
        stage = self._resolve_room_stage(project_id, room_stage, post_id=post_id)
        resolved_chain_id = self._resolve_chain(project_id, stage, chain_id, post_id=post_id)
        job_id = f"job-{uuid.uuid4().hex[:12]}"
        self.backend.services.background_job_service.upsert(
            job_id=job_id,
            project_id=project_id,
            kind="chat_regenerate",
            chain_id=resolved_chain_id,
            status="running",
            payload={
                "message": "",
                "packet_id": packet_id,
                "timeout": timeout,
                "room_stage": room_stage,
                "post_id": post_id,
            },
            steps=[],
        )

        def worker() -> None:
            heartbeat_stop = threading.Event()

            def heartbeat() -> None:
                while not heartbeat_stop.wait(10.0):
                    self._heartbeat_background_job(job_id)

            heartbeat_thread = threading.Thread(target=heartbeat, daemon=True)
            heartbeat_thread.start()

            try:
                result = self.regenerate_chat_reply(
                    project_id=project_id,
                    packet_id=packet_id,
                    chain_id=resolved_chain_id,
                    room_stage=room_stage,
                    post_id=post_id,
                    timeout=timeout,
                )
                self.backend.services.background_job_service.upsert(
                    job_id=job_id,
                    project_id=project_id,
                    kind="chat_regenerate",
                    chain_id=result["chain_id"],
                    status="completed",
                    payload={
                        "message": "",
                        "packet_id": packet_id,
                        "timeout": timeout,
                        "room_stage": room_stage,
                        "post_id": post_id,
                    },
                    result=result,
                    steps=[],
                )
            except Exception as exc:  # pragma: no cover - defensive background path
                diagnostics = self._extract_auto_run_error_diagnostics(exc)
                self.backend.services.background_job_service.upsert(
                    job_id=job_id,
                    project_id=project_id,
                    kind="chat_regenerate",
                    chain_id=resolved_chain_id,
                    status="failed",
                    payload={
                        "message": "",
                        "packet_id": packet_id,
                        "timeout": timeout,
                        "room_stage": room_stage,
                        "post_id": post_id,
                        "diagnostics": diagnostics,
                        "error_code": diagnostics.get("error_code"),
                        "error_stage": diagnostics.get("error_stage"),
                        "tool_name": diagnostics.get("tool_name"),
                        "acceptance_item_id": diagnostics.get("acceptance_item_id"),
                        "latest_result_id": diagnostics.get("latest_result_id"),
                        "request_source": diagnostics.get("request_source"),
                        "action_hint": diagnostics.get("action_hint"),
                    },
                    steps=[],
                    error=diagnostics["error_message"],
                )
            finally:
                heartbeat_stop.set()

        threading.Thread(target=worker, daemon=True).start()
        return self.get_chat_job(job_id)

    def get_chat_job(self, job_id: str) -> dict:
        job = self.backend.services.background_job_service.get(job_id)
        if job is None or job.kind not in {"chat", "chat_regenerate"}:
            raise ValueError(f"Unknown job_id: {job_id}")
        try:
            requested_timeout = float(job.payload.get("timeout", 60.0))
        except (TypeError, ValueError):
            requested_timeout = 60.0
        idle_timeout_seconds = max(90.0, requested_timeout + 20.0)
        total_timeout_seconds = max(idle_timeout_seconds + 60.0, (requested_timeout * 2.0) + 30.0)
        payload = self._mark_stale_job_if_needed(
            job.to_dict(),
            stale_after_seconds=idle_timeout_seconds,
            max_running_seconds=total_timeout_seconds,
        )
        payload["snapshot"] = self.get_snapshot(
            payload["project_id"],
            chain_id=payload["chain_id"],
            room_stage=payload["payload"].get("room_stage"),
            post_id=payload["payload"].get("post_id"),
            persist_active_room=not bool(payload["payload"].get("post_id")),
        )
        payload["activity"] = payload["snapshot"]["activity"]
        payload["message"] = payload["payload"].get("message", "")
        return payload

    def _snapshot_stream_payload(self, snapshot: dict) -> dict:
        return {
            "project": snapshot["project"],
            "chain_id": snapshot["chain_id"],
            "current_post": snapshot.get("current_post"),
            "provider": snapshot["provider"],
            "model": snapshot["model"],
            "provider_source": snapshot["provider_source"],
            "conversation": snapshot["conversation"],
            "stream_preview": snapshot["stream_preview"],
            "summary": snapshot["summary"],
            "workflow": snapshot["workflow"],
            "room_workflows": snapshot.get("room_workflows"),
            "rooms": snapshot.get("rooms", []),
            "current_room": snapshot["current_room"],
            "channel_posts_by_room": snapshot.get("channel_posts_by_room", {}),
            "public_materials": snapshot.get("public_materials", []),
            "material_impacts": snapshot.get("material_impacts", []),
            "acceptance_items_by_room": snapshot.get("acceptance_items_by_room", {}),
            "acceptance_summary_by_room": snapshot.get("acceptance_summary_by_room", {}),
            "project_acceptance_summary": snapshot.get("project_acceptance_summary"),
            "activity": snapshot["activity"][-12:],
        }

    def get_chat_job_stream_payload(self, job_id: str, include_snapshot: bool = False) -> dict:
        payload = self.get_chat_job(job_id)
        if include_snapshot:
            return payload
        result = dict(payload)
        snapshot = result.pop("snapshot")
        result["preview"] = self._snapshot_stream_payload(snapshot)
        return result

    def get_snapshot(
        self,
        project_id: str,
        chain_id: str | None = None,
        room_stage: str | None = None,
        post_id: str | None = None,
        persist_active_room: bool = True,
    ) -> dict:
        session = self._get_or_create_session(project_id)
        stage = self._resolve_room_stage(project_id, room_stage, post_id=post_id)
        resolved_chain_id = self._resolve_chain(project_id, stage, chain_id, post_id=post_id)
        resolved_chain_id = self._sync_rollover(project_id, stage, session.runtime, resolved_chain_id, post_id=post_id)
        workflow = self._workflow(project_id)
        if persist_active_room and not post_id:
            self.backend.services.workflow_state_service.upsert(project_id, workflow, active_room_stage=stage)
        return self._snapshot_builder.build_snapshot(
            runtime=session.runtime,
            project_id=project_id,
            chain_id=resolved_chain_id,
            current_room_stage=stage,
            current_post_id=post_id,
        )
