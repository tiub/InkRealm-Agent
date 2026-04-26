from __future__ import annotations

import json
import re

from agentflow.content_protocol import strip_hidden_trace_blocks
from agentflow import PacketType, format_chain_trace, get_chain_packets

from ..domain.base_prompt_review import extract_base_prompt_reviews
from ..domain.models import AgentProfile, ChannelPost, Room
from ..domain.review_policy import read_review_policy
from ..domain.services import ServiceContainer
from ..domain.workflow import WorkflowState, room_gate_summary
from ..runtime.agents import default_prompt_pack_refs_for_profile, describe_agent_permissions, resolve_agent_prompt
from ..runtime.base_prompt_supplements import (
    BASE_PROMPT_SUPPLEMENT_SOURCE_METADATA_KEY,
    BASE_PROMPT_SUPPLEMENT_UPDATED_AT_METADATA_KEY,
    extract_base_prompt_supplement,
)
from ..runtime.experience_packs import (
    EXPERIENCE_PACK_SOURCE_METADATA_KEY,
    EXPERIENCE_PACK_UPDATED_AT_METADATA_KEY,
    extract_experience_pack_refs,
    resolve_experience_pack_descriptors,
)
from ..runtime.prompt_packs import (
    PROMPT_PACK_SOURCE_METADATA_KEY,
    PROMPT_PACK_UPDATED_AT_METADATA_KEY,
    extract_prompt_pack_refs,
    resolve_prompt_pack_descriptors,
)
from ..domain.experience_pack_review import extract_experience_pack_reviews
from ..runtime.optimizer_reports import (
    OPTIMIZER_REPORT_SOURCE_METADATA_KEY,
    OPTIMIZER_REPORT_UPDATED_AT_METADATA_KEY,
    extract_optimizer_report,
)
from ..runtime.prompt_patches import (
    PROMPT_PATCH_SOURCE_METADATA_KEY,
    PROMPT_PATCH_UPDATED_AT_METADATA_KEY,
    extract_prompt_patch,
)
from ..runtime.workspace_factory import NovelRuntime


class SnapshotBuilder:
    def __init__(self, services: ServiceContainer):
        self.services = services

    REVIEWER_VISIBLE_AGENT_NAMES = {"acceptance_reviewer_agent"}

    LOW_SIGNAL_TOOL_NAMES = {
        "list_project_agents",
        "list_project_rooms",
        "summarize_project_state",
        "query_history",
        "query_canon",
        "query_character_profiles",
        "query_foreshadows",
        "load_latest_artifact",
        "review_story_state",
        "create_project_agent",
        "invite_agent_to_room",
        "ensure_specialist_agent",
    }

    def _is_internal_rollover_text(self, content: str) -> bool:
        normalized = str(content or "").strip()
        return normalized.startswith("[Rollover] Continue on chain ")

    def _preferred_agent_mention(self, profile: AgentProfile) -> str:
        label_token = re.sub(r"\s+", "", profile.label.strip())
        if label_token:
            return f"@{label_token}"
        mention = profile.name.replace("_agent", "")
        mention = mention.replace("world_spirit", "world").replace("chapter_writer", "chapter")
        return f"@{mention}"

    def _append_unique_chain(self, chain_ids: list[str], chain_id: str | None) -> None:
        if not chain_id:
            return
        if chain_id in chain_ids:
            return
        chain_ids.append(chain_id)

    def _find_rollover_predecessor(self, runtime: NovelRuntime, chain_id: str) -> str | None:
        for packet in get_chain_packets(runtime.workspace, chain_id):
            previous_chain = packet.get_metadata("rollover_from_chain")
            if previous_chain is None:
                continue
            previous_chain_id = str(previous_chain).strip()
            if previous_chain_id:
                return previous_chain_id
        return None
        if tool_name == "save_acceptance_result":
            title = str(content.get("title") or content.get("summary") or "验收结果").strip()
            return f"已写入验收结果：{title}"

        if tool_name == "review_acceptance_result":
            score = content.get("review_score")
            passed = content.get("review_passed")
            return f"验收复核{'通过' if passed else '未通过'}：{score} 分"

        if tool_name == "review_room_stage":
            room_stage = str(content.get("room_stage") or "current_room").strip()
            score = content.get("review_score")
            passed = content.get("review_passed")
            return f"频道复核{'通过' if passed else '未通过'}：{room_stage} / {score} 分"

        if tool_name == "review_room_stage":
            room_stage = str(content.get("room_stage") or "current_room").strip()
            score = content.get("review_score")
            passed = content.get("review_passed")
            reason = str(content.get("review_reason") or "").strip()
            gaps = [str(item).strip() for item in (content.get("review_gaps") or []) if str(item).strip()]
            basis = content.get("basis") if isinstance(content.get("basis"), dict) else {}
            lines = [f"频道：{room_stage}", f"结论：{'通过' if passed else '未通过'}"]
            if score is not None:
                lines.append(f"评分：{score}")
            if reason:
                lines.append(f"原因：{reason}")
            if gaps:
                lines.append(f"待补项：{'；'.join(gaps)}")
            if basis:
                lines.append(
                    f"复核基线：{int(basis.get('completed_items') or 0)}/{int(basis.get('total_items') or 0)} 已完成，open_items={int(basis.get('open_items') or 0)}"
                )
            return "[频道复核]\n\n" + "\n".join(lines)

        if tool_name == "complete_acceptance_item":
            title = str(content.get("title") or "验收项").strip()
            return f"已完结验收项：{title}"

        return None

    def _rollover_ancestors(
        self,
        runtime: NovelRuntime,
        start_chain_id: str,
        max_hops: int = 12,
    ) -> list[str]:
        ancestors: list[str] = []
        visited = {start_chain_id}
        current_chain = start_chain_id

        for _ in range(max_hops):
            previous_chain = self._find_rollover_predecessor(runtime, current_chain)
            if not previous_chain or previous_chain in visited:
                break
            ancestors.append(previous_chain)
            visited.add(previous_chain)
            current_chain = previous_chain

        return ancestors

    def _sender_label(self, project_id: str, sender_id: str) -> str:
        if sender_id == "user":
            return "用户"
        if sender_id == "user_proxy_agent":
            return "用户代办"
        if sender_id == "workflow_orchestrator":
            return "流程系统"
        for agent in self.services.agent_registry_service.list_project_agents(project_id):
            if sender_id.startswith(agent.name):
                return agent.label
        return sender_id

    def _serialize_agent_profile(self, profile: AgentProfile) -> dict:
        payload = profile.to_dict()
        payload["effective_system_prompt"] = resolve_agent_prompt(profile)
        payload["permissions"] = describe_agent_permissions(profile)
        payload["prompt_patch"] = extract_prompt_patch(profile.metadata) or None
        prompt_patch_source = profile.metadata.get(PROMPT_PATCH_SOURCE_METADATA_KEY)
        payload["prompt_patch_source"] = str(prompt_patch_source).strip() if isinstance(prompt_patch_source, str) else None
        prompt_patch_updated_at = profile.metadata.get(PROMPT_PATCH_UPDATED_AT_METADATA_KEY)
        payload["prompt_patch_updated_at"] = (
            str(prompt_patch_updated_at).strip() if isinstance(prompt_patch_updated_at, str) else None
        )
        payload["base_prompt_supplement"] = extract_base_prompt_supplement(profile.metadata) or None
        base_prompt_supplement_source = profile.metadata.get(BASE_PROMPT_SUPPLEMENT_SOURCE_METADATA_KEY)
        payload["base_prompt_supplement_source"] = (
            str(base_prompt_supplement_source).strip()
            if isinstance(base_prompt_supplement_source, str)
            else None
        )
        base_prompt_supplement_updated_at = profile.metadata.get(BASE_PROMPT_SUPPLEMENT_UPDATED_AT_METADATA_KEY)
        payload["base_prompt_supplement_updated_at"] = (
            str(base_prompt_supplement_updated_at).strip()
            if isinstance(base_prompt_supplement_updated_at, str)
            else None
        )
        payload["base_prompt_reviews"] = extract_base_prompt_reviews(profile.metadata)
        payload["prompt_packs"] = resolve_prompt_pack_descriptors(
            [*default_prompt_pack_refs_for_profile(profile), *extract_prompt_pack_refs(profile.metadata)]
        )
        prompt_pack_source = profile.metadata.get(PROMPT_PACK_SOURCE_METADATA_KEY)
        payload["prompt_pack_source"] = str(prompt_pack_source).strip() if isinstance(prompt_pack_source, str) else None
        prompt_pack_updated_at = profile.metadata.get(PROMPT_PACK_UPDATED_AT_METADATA_KEY)
        payload["prompt_pack_updated_at"] = (
            str(prompt_pack_updated_at).strip() if isinstance(prompt_pack_updated_at, str) else None
        )
        payload["experience_packs"] = resolve_experience_pack_descriptors(extract_experience_pack_refs(profile.metadata))
        experience_pack_source = profile.metadata.get(EXPERIENCE_PACK_SOURCE_METADATA_KEY)
        payload["experience_pack_source"] = (
            str(experience_pack_source).strip() if isinstance(experience_pack_source, str) else None
        )
        experience_pack_updated_at = profile.metadata.get(EXPERIENCE_PACK_UPDATED_AT_METADATA_KEY)
        payload["experience_pack_updated_at"] = (
            str(experience_pack_updated_at).strip() if isinstance(experience_pack_updated_at, str) else None
        )
        payload["experience_pack_reviews"] = extract_experience_pack_reviews(profile.metadata)
        payload["optimizer_report"] = extract_optimizer_report(profile.metadata)
        optimizer_report_source = profile.metadata.get(OPTIMIZER_REPORT_SOURCE_METADATA_KEY)
        payload["optimizer_report_source"] = (
            str(optimizer_report_source).strip() if isinstance(optimizer_report_source, str) else None
        )
        optimizer_report_updated_at = profile.metadata.get(OPTIMIZER_REPORT_UPDATED_AT_METADATA_KEY)
        payload["optimizer_report_updated_at"] = (
            str(optimizer_report_updated_at).strip() if isinstance(optimizer_report_updated_at, str) else None
        )
        governance_signals = profile.metadata.get("last_governance_signals")
        payload["governance_signals"] = dict(governance_signals) if isinstance(governance_signals, dict) else None
        governance_signals_updated_at = profile.metadata.get("last_governance_signals_at")
        payload["governance_signals_updated_at"] = (
            str(governance_signals_updated_at).strip()
            if isinstance(governance_signals_updated_at, str)
            else None
        )
        return payload

    def _room_chain_ids(
        self,
        project_id: str,
        room_stage: str,
        fallback_chain_id: str | None = None,
        runtime: NovelRuntime | None = None,
    ) -> list[str]:
        thread = self.services.room_thread_service.get_by_stage(project_id, room_stage)
        if thread is None:
            return [fallback_chain_id] if fallback_chain_id else []

        ids: list[str] = []
        if runtime is not None:
            ancestors = self._rollover_ancestors(runtime, thread.current_chain_id)
            for chain_id in reversed(ancestors):
                self._append_unique_chain(ids, chain_id)

        self._append_unique_chain(ids, thread.previous_chain_id)
        self._append_unique_chain(ids, thread.current_chain_id)
        self._append_unique_chain(ids, fallback_chain_id)
        return ids

    def _post_chain_ids(
        self,
        post: ChannelPost,
        runtime: NovelRuntime | None = None,
        fallback_chain_id: str | None = None,
    ) -> list[str]:
        ids: list[str] = []
        if runtime is not None and post.current_chain_id:
            ancestors = self._rollover_ancestors(runtime, post.current_chain_id)
            for chain_id in reversed(ancestors):
                self._append_unique_chain(ids, chain_id)
        self._append_unique_chain(ids, post.previous_chain_id)
        self._append_unique_chain(ids, post.current_chain_id)
        self._append_unique_chain(ids, fallback_chain_id)
        return ids

    def _snapshot_chain_ids(
        self,
        runtime: NovelRuntime,
        project_id: str,
        current_room_stage: str,
        chain_id: str,
        current_post_id: str | None = None,
    ) -> list[str]:
        if current_post_id:
            post = self.services.channel_post_service.get_post(current_post_id)
            if post is not None and post.project_id == project_id:
                ids = self._post_chain_ids(post, runtime=runtime, fallback_chain_id=chain_id)
                self._append_unique_chain(ids, chain_id)
                return ids
        ids = self._room_chain_ids(
            project_id,
            current_room_stage,
            fallback_chain_id=chain_id,
            runtime=runtime,
        )
        self._append_unique_chain(ids, chain_id)
        return ids

    def _iter_snapshot_packets(
        self,
        runtime: NovelRuntime,
        chain_ids: list[str],
    ) -> list:
        packets = []
        seen_ids: set[str] = set()
        for target_chain_id in chain_ids:
            for packet in get_chain_packets(runtime.workspace, target_chain_id):
                if packet.id in seen_ids:
                    continue
                seen_ids.add(packet.id)
                packets.append(packet)
        packets.sort(key=lambda packet: packet.timestamp)
        return packets

    def _strip_internal_context(self, content: str) -> str:
        normalized = content.strip()
        if not normalized.startswith("<<ROOM_CONTEXT>>"):
            return normalized
        for separator in ("\n\n", "\n"):
            marker_pos = normalized.find(separator)
            if marker_pos >= 0:
                stripped = normalized[marker_pos + len(separator) :].strip()
                if stripped:
                    return stripped
        return ""

    def _is_hidden_from_snapshot(self, packet) -> bool:
        if not packet.get_metadata("hidden_from_snapshot"):
            return False
        target_processor = packet.get_metadata("target_processor")
        sender_id = str(packet.sender_id)
        return not (isinstance(target_processor, str) and sender_id.startswith(target_processor))

    def _display_content(self, packet) -> str:
        sender_id = str(packet.sender_id)
        display_override = packet.get_metadata("display_content")
        if sender_id in {"user", "user_proxy_agent"} and isinstance(display_override, str) and display_override.strip():
            if self._is_internal_rollover_text(display_override):
                return ""
            return display_override.strip()
        content = str(packet.content)
        if sender_id in {"user", "user_proxy_agent"}:
            stripped = self._strip_internal_context(content)
            return "" if self._is_internal_rollover_text(stripped) else stripped
        normalized = content.strip()
        if self._is_internal_rollover_text(normalized):
            return ""
        return strip_hidden_trace_blocks(normalized)

    def _strip_tool_trace_lines(self, text: str) -> str:
        lines = text.splitlines()
        kept = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("[Tool Call]"):
                continue
            if stripped.startswith("[Tool Result]"):
                continue
            if stripped.startswith("[Tool Error]"):
                continue
            kept.append(line)
        return "\n".join(kept).strip()

    def _truncate_text(self, text: str, limit: int = 180) -> str:
        normalized = " ".join(text.split())
        if len(normalized) <= limit:
            return normalized
        return f"{normalized[:limit].rstrip()}..."

    def _activity_sender_label(self, project_id: str, packet) -> str:
        requester = packet.get_metadata("requester")
        if isinstance(requester, str) and requester.strip():
            return self._sender_label(project_id, requester)
        return self._sender_label(project_id, str(packet.sender_id))

    def _tool_call_summary(self, tool_name: str, content: object) -> str:
        arguments = content.get("arguments") if isinstance(content, dict) else None
        if tool_name == "create_project_agent" and isinstance(arguments, dict):
            label = str(arguments.get("label") or arguments.get("name") or "").strip()
            return f"{tool_name}: {label}" if label else tool_name
        if tool_name == "invite_agent_to_room" and isinstance(arguments, dict):
            label = str(arguments.get("agent_name") or arguments.get("agent_id") or "").strip()
            return f"{tool_name}: {label}" if label else tool_name
        return tool_name

    def _activity_detail_payload(self, packet, tool_name: str | None) -> object | None:
        if packet.type == PacketType.CALL and isinstance(packet.content, dict):
            arguments = packet.content.get("arguments")
            payload = arguments if arguments is not None else packet.content
            return self._strip_hidden_trace_from_payload(payload)
        if packet.type in {PacketType.RESPONSE, PacketType.ERROR}:
            return self._strip_hidden_trace_from_payload(packet.content)
        return None

    def _strip_hidden_trace_from_payload(self, value: object) -> object:
        if isinstance(value, str):
            return strip_hidden_trace_blocks(value)
        if isinstance(value, list):
            return [self._strip_hidden_trace_from_payload(item) for item in value]
        if isinstance(value, dict):
            return {
                str(key): self._strip_hidden_trace_from_payload(item)
                for key, item in value.items()
            }
        return value

    def _activity_signal(self, packet, tool_name: str | None) -> str:
        if packet.type == PacketType.ERROR:
            return "error"
        if packet.type == PacketType.INTERRUPT:
            return "interrupt"
        if tool_name and tool_name.endswith("_agent"):
            return "agent"
        if tool_name and tool_name in self.LOW_SIGNAL_TOOL_NAMES:
            return "low"
        if tool_name:
            return "tool"
        return "default"

    def _coerce_int(self, value: object, default: int = 0) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    def _artifact_kind_label(self, kind: str) -> str:
        mapping = {
            "outline": "故事大纲",
            "chapter_plan": "章节细纲",
            "director_notes": "导演笔记",
            "chapter_brief": "章节筹备",
            "chapter_script": "剧本稿",
            "chapter_draft": "小说正文",
        }
        return mapping.get(kind, kind.replace("_", " "))

    def _content_document_kind_label(self, tool_name: str, content: dict) -> str:
        doc_type = str(content.get("doc_type") or "").strip()
        if tool_name == "save_entity_doc":
            return "实体文档"
        if tool_name == "save_state_sheet":
            return "状态文档"
        if tool_name == "publish_consensus_doc":
            return "公共共识"
        if tool_name == "save_production_doc":
            return self._artifact_kind_label(doc_type) if doc_type else "创作产物"
        return doc_type or "内容文档"

    def _content_document_body(self, content: dict) -> str:
        revision = content.get("current_revision")
        if isinstance(revision, dict):
            raw_content = str(revision.get("raw_content") or "").strip()
            if raw_content:
                return raw_content
        return str(content.get("raw_content") or "").strip()

    def _content_document_location_lines(self, content: dict) -> list[str]:
        lines: list[str] = []
        document_id = str(content.get("document_id") or "").strip()
        doc_type = str(content.get("doc_type") or "").strip()
        if document_id:
            lines.append(f"写入位置：统一内容网络 / {doc_type or 'document'} / {document_id}")

        legacy_projection = content.get("legacy_projection")
        if isinstance(legacy_projection, dict):
            artifact = legacy_projection.get("artifact")
            if isinstance(artifact, dict):
                artifact_id = str(artifact.get("artifact_id") or "").strip()
                artifact_title = str(artifact.get("title") or "").strip()
                if artifact_id:
                    projection_line = f"兼容投影：产物 {artifact_id}"
                    if artifact_title:
                        projection_line = f"{projection_line} / {artifact_title}"
                    lines.append(projection_line)
        return lines

    def _render_tool_response_summary(self, tool_name: str, content: object) -> str | None:
        if not isinstance(content, dict):
            return None

        if tool_name in {"save_entity_doc", "save_state_sheet", "save_production_doc", "publish_consensus_doc"}:
            title = str(content.get("title") or content.get("document_id") or "未命名内容").strip()
            kind_label = self._content_document_kind_label(tool_name, content)
            return f"已写入{kind_label}：{title}"

        if tool_name == "publish_canon":
            category = str(content.get("category") or "设定").strip()
            title = str(content.get("title") or "未命名设定").strip()
            status = str(content.get("status") or "proposed").strip().lower()
            prefix = "已确认设定" if status == "approved" else "已登记设定"
            return f"{prefix}：[{category}] {title}"

        if tool_name == "approve_canon":
            approved_count = self._coerce_int(content.get("approved_count"))
            return f"已确认 {approved_count} 条待确认设定"

        if tool_name == "save_artifact":
            kind = str(content.get("kind") or "artifact").strip().lower()
            title = str(content.get("title") or "未命名产物").strip()
            return f"已保存产物：{self._artifact_kind_label(kind)} · {title}"

        if tool_name == "save_acceptance_result":
            title = str(content.get("title") or content.get("summary") or "阶段交付").strip()
            return f"已写入阶段交付：{title}"

        if tool_name == "review_acceptance_result":
            score = content.get("review_score")
            passed = bool(content.get("review_passed"))
            score_text = f"{score} 分" if score is not None else "未打分"
            return f"阶段评审{'通过' if passed else '未通过'}：{score_text}"

        if tool_name == "complete_acceptance_item":
            title = str(content.get("title") or "当前讨论项").strip()
            return f"已完成讨论项：{title}"

        return self._tool_response_summary(tool_name, content)

    def _render_tool_response_conversation(self, tool_name: str, content: object) -> str | None:
        if not isinstance(content, dict):
            return None

        if tool_name in {"save_entity_doc", "save_state_sheet", "save_production_doc", "publish_consensus_doc"}:
            title = str(content.get("title") or content.get("document_id") or "未命名内容").strip()
            kind_label = self._content_document_kind_label(tool_name, content)
            body = self._content_document_body(content)
            footer_lines = self._content_document_location_lines(content)
            sections = [section for section in [body, *footer_lines] if section]
            header = f"[{kind_label}] {title}".strip()
            return f"{header}\n\n" + "\n\n".join(sections) if sections else header

        if tool_name == "save_artifact":
            kind = str(content.get("kind") or "artifact").strip().lower()
            title = str(content.get("title") or "").strip()
            body = str(content.get("content") or "").strip()
            if not body:
                return None
            header = f"[{self._artifact_kind_label(kind)}] {title}".strip()
            return f"{header}\n\n{body}" if header else body

        if tool_name == "publish_canon":
            category = str(content.get("category") or "设定").strip()
            title = str(content.get("title") or "未命名设定").strip()
            body = str(content.get("content") or "").strip()
            header = f"[设定入库][{category}] {title}"
            return f"{header}\n\n{body}" if body else header

        if tool_name == "approve_canon":
            approved_count = self._coerce_int(content.get("approved_count"))
            return f"[设定确认]\n\n本轮已确认 {approved_count} 条待确认设定。"

        if tool_name == "save_acceptance_result":
            result_type = str(content.get("result_type") or "result").strip()
            title = str(content.get("title") or content.get("summary") or "阶段交付").strip()
            summary = str(content.get("summary") or "").strip()
            body = str(content.get("content") or "").strip()
            sections = []
            if summary and summary != title:
                sections.append(f"摘要：{summary}")
            if body and body != summary:
                sections.append(body)
            header = f"[阶段交付][{result_type}] {title}"
            return f"{header}\n\n" + "\n\n".join(sections) if sections else header

        if tool_name == "review_acceptance_result":
            score = content.get("review_score")
            passed = content.get("review_passed")
            reason = str(content.get("review_reason") or "").strip()
            gaps = [str(item).strip() for item in (content.get("review_gaps") or []) if str(item).strip()]
            title = str(content.get("title") or content.get("summary") or "当前阶段结果").strip()
            lines = [f"结论：{'通过' if passed else '未通过'}"]
            if score is not None:
                lines.append(f"评分：{score}")
            if reason:
                lines.append(f"原因：{reason}")
            if gaps:
                lines.append(f"待补项：{'；'.join(gaps)}")
            return f"[阶段评审] {title}\n\n" + "\n".join(lines)

        if tool_name == "complete_acceptance_item":
            title = str(content.get("title") or "当前讨论项").strip()
            latest_result = content.get("latest_result")
            lines = ["该讨论项已完成，可作为本阶段已交付结果继续推进。"]
            if isinstance(latest_result, dict):
                summary = str(latest_result.get("summary") or "").strip()
                review_score = latest_result.get("review_score")
                review_passed = latest_result.get("review_passed")
                review_reason = str(latest_result.get("review_reason") or "").strip()
                if summary:
                    lines.append(f"结果摘要：{summary}")
                if review_score is not None:
                    lines.append(f"评审分数：{review_score}")
                if review_passed is not None:
                    lines.append(f"评审结论：{'通过' if review_passed else '未通过'}")
                if review_reason:
                    lines.append(f"评审说明：{review_reason}")
            active_room_stage = str(content.get("active_room_stage") or "").strip()
            if active_room_stage:
                lines.append(f"当前流程焦点：{active_room_stage}")
            return f"[讨论项完成] {title}\n\n" + "\n".join(lines)

        return None

    def _tool_response_summary(self, tool_name: str, content: object) -> str | None:
        if not isinstance(content, dict):
            return None

        if tool_name in {"save_entity_doc", "save_state_sheet", "save_production_doc", "publish_consensus_doc"}:
            title = str(content.get("title") or content.get("document_id") or "未命名内容").strip()
            kind_label = self._content_document_kind_label(tool_name, content)
            return f"已写入{kind_label}：{title}"

        if tool_name == "publish_canon":
            category = str(content.get("category") or "设定").strip()
            title = str(content.get("title") or "未命名条目").strip()
            status = str(content.get("status") or "proposed").strip().lower()
            prefix = "已确认设定" if status == "approved" else "已入库设定"
            return f"{prefix}：[{category}] {title}"

        if tool_name == "approve_canon":
            approved_count = int(content.get("approved_count") or 0)
            return f"已确认设定 {approved_count} 条"

        if tool_name == "save_artifact":
            kind = str(content.get("kind") or "artifact").strip()
            title = str(content.get("title") or "未命名产物").strip()
            kind_mapping = {
                "outline": "故事大纲",
                "chapter_plan": "章节计划",
                "director_notes": "导演笔记",
                "chapter_brief": "章节 brief",
                "chapter_script": "剧本稿",
                "chapter_draft": "章节草稿",
            }
            kind_label = kind_mapping.get(kind, kind.replace("_", " "))
            return f"已保存产物：{kind_label} · {title}"

        if tool_name == "upsert_character_profile":
            name = str(content.get("name") or "未知角色").strip()
            role = str(content.get("role") or "").strip()
            return f"角色档案已更新：{name}{f'（{role}）' if role else ''}"

        if tool_name == "publish_foreshadow":
            title = str(content.get("title") or "未命名伏笔").strip()
            return f"已登记伏笔：{title}"

        if tool_name == "resolve_foreshadow":
            title = str(content.get("title") or content.get("foreshadow_id") or "伏笔").strip()
            status = str(content.get("status") or "paid_off").strip()
            return f"伏笔状态已更新：{title} → {status}"

        if tool_name == "create_project_agent":
            agent = content.get("agent")
            if isinstance(agent, dict):
                label = str(agent.get("label") or agent.get("name") or "协作者").strip()
                return f"已创建协作者：{label}"
            return "已创建协作者"

        if tool_name == "invite_agent_to_room":
            agent = content.get("agent")
            if isinstance(agent, dict):
                label = str(agent.get("label") or agent.get("name") or "协作者").strip()
                if content.get("already_member") or content.get("invited") is False:
                    return f"协作者已在当前频道：{label}"
                return f"已邀请协作者：{label}"
            return "已邀请协作者"

        if tool_name == "ensure_specialist_agent":
            created = len(content.get("created_agents") or [])
            invited = len(content.get("invited_agents") or [])
            already_member = len(content.get("already_member_agents") or [])
            if created == 0 and invited == 0 and already_member == 0:
                return "协作评估：当前不需要新增协作者"
            if created == 0 and invited == 0 and already_member > 0:
                return f"协作评估：{already_member} 位已在当前频道，无需重复邀请"
            suffix = f"，已在频道 {already_member} 位" if already_member else ""
            return f"协作评估：新增 {created} 位，邀请 {invited} 位{suffix}"

        if tool_name == "create_rollback_request":
            severity = str(content.get("severity") or "soft").strip().lower()
            source_stage = str(content.get("source_room_stage") or "").strip()
            target_stage = str(content.get("target_room_stage") or "").strip()
            reason = self._truncate_text(str(content.get("reason") or "").strip(), 80)
            prefix = "Hard rollback" if severity == "hard" else "Soft rollback"
            if source_stage and target_stage:
                return f"{prefix}: {source_stage} -> {target_stage}{f' ({reason})' if reason else ''}"
            return f"{prefix} created{f': {reason}' if reason else ''}"

        if tool_name == "resolve_rollback_request":
            rollback_id = str(content.get("rollback_id") or "rollback").strip()
            source_stage = str(content.get("source_room_stage") or "").strip()
            if source_stage:
                return f"Rollback resolved: resume {source_stage}"
            return f"Rollback resolved: {rollback_id}"

        if tool_name == "advance_story_stage":
            from_stage = str(content.get("from_stage") or "").strip()
            to_stage = str(content.get("to_stage") or from_stage).strip()
            allowed = bool(content.get("allowed"))
            if allowed and from_stage and to_stage and from_stage != to_stage:
                return f"阶段推进成功：{from_stage} → {to_stage}"
            if allowed:
                return f"阶段检查完成：{to_stage}"
            return f"阶段推进未通过：仍停留在 {from_stage or to_stage}"

        return None

    def _compact_error_message(self, content: object) -> str:
        if isinstance(content, dict):
            for key in ("error", "message", "detail"):
                value = content.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
            return self._truncate_text(json.dumps(content, ensure_ascii=False, sort_keys=True), 180)
        if isinstance(content, str):
            raw = content.strip()
            if not raw:
                return "未知错误"
            try:
                parsed = json.loads(raw)
            except Exception:
                return self._truncate_text(raw, 180)
            if isinstance(parsed, dict):
                for key in ("error", "message", "detail"):
                    value = parsed.get(key)
                    if isinstance(value, str) and value.strip():
                        return value.strip()
            return self._truncate_text(raw, 180)
        return self._truncate_text(str(content), 180)

    def _is_user_proxy_planning_reply(self, runtime: NovelRuntime, packet) -> bool:
        if packet.type != PacketType.NORMAL:
            return False
        sender_id = str(packet.sender_id)
        if not sender_id.startswith("user_proxy_agent"):
            return False
        if not packet.parent_id:
            return False
        parent = runtime.workspace.info_manager.get_by_id(packet.parent_id)
        if parent is None:
            return False
        if str(parent.sender_id) != "autopilot_orchestrator":
            return False
        if not isinstance(parent.content, dict):
            return False
        if parent.content.get("mode") != "all":
            return False
        request = parent.content.get("request")
        return isinstance(request, str) and "user_proxy_agent" in request

    def _conversation(
        self,
        runtime: NovelRuntime,
        project_id: str,
        chain_ids: list[str],
    ) -> list[dict]:
        items: list[dict] = []
        for packet in self._iter_snapshot_packets(runtime, chain_ids):
            if self._is_hidden_from_snapshot(packet):
                continue
            if isinstance(packet.content, dict) and packet.content.get("mode") == "all":
                continue
            if packet.get_metadata("rollover_summary") or packet.get_metadata("rollover_handoff"):
                continue

            if packet.type == PacketType.NORMAL:
                if self._is_user_proxy_planning_reply(runtime, packet):
                    continue
                sender_id = str(packet.sender_id)
                display_content = self._strip_tool_trace_lines(self._display_content(packet))
                if not display_content:
                    continue
                items.append(
                    {
                        "role": "assistant" if sender_id not in {"user", "user_proxy_agent"} else "user",
                        "content": display_content,
                        "label": self._sender_label(project_id, sender_id),
                        "sender": sender_id,
                        "packet_id": packet.id,
                        "chain_id": packet.chain_id,
                        "acceptance_item_id": packet.get_metadata("acceptance_item_id"),
                        "timestamp": packet.timestamp.isoformat(),
                    }
                )
                continue

            # Surface nested agent collaboration as readable conversation:
            # when an owner agent calls another *_agent and receives RESPONSE,
            # render it as assistant speech in timeline.
            if packet.type == PacketType.RESPONSE:
                tool_name = packet.get_metadata("tool_name")
                if isinstance(tool_name, str):
                    rendered_tool_response = self._render_tool_response_conversation(tool_name, packet.content)
                    if rendered_tool_response:
                        requester = str(packet.get_metadata("requester") or packet.sender_id)
                        items.append(
                            {
                                "role": "assistant",
                                "content": strip_hidden_trace_blocks(rendered_tool_response),
                                "label": self._sender_label(project_id, requester),
                                "sender": requester,
                                "packet_id": packet.id,
                                "chain_id": packet.chain_id,
                                "acceptance_item_id": packet.get_metadata("acceptance_item_id"),
                                "timestamp": packet.timestamp.isoformat(),
                            }
                        )
                        continue
                    if not tool_name.endswith("_agent"):
                        continue
                else:
                    continue
                raw_response = str(packet.content).strip()
                if self._is_internal_rollover_text(raw_response):
                    continue
                display_content = self._strip_tool_trace_lines(strip_hidden_trace_blocks(raw_response))
                if not display_content:
                    continue
                sender_id = str(packet.sender_id)
                items.append(
                    {
                        "role": "assistant",
                        "content": display_content,
                        "label": self._sender_label(project_id, sender_id),
                        "sender": sender_id,
                        "packet_id": packet.id,
                        "chain_id": packet.chain_id,
                        "acceptance_item_id": packet.get_metadata("acceptance_item_id"),
                        "timestamp": packet.timestamp.isoformat(),
                    }
                )
        return items

    def _activity(
        self,
        runtime: NovelRuntime,
        project_id: str,
        chain_ids: list[str],
        limit: int = 40,
    ) -> list[dict]:
        items: list[dict] = []
        for packet in self._iter_snapshot_packets(runtime, chain_ids):
            if self._is_hidden_from_snapshot(packet):
                continue
            if packet.type == PacketType.STREAM:
                continue
            if isinstance(packet.content, dict) and packet.content.get("mode") == "all":
                continue
            if packet.get_metadata("rollover_summary") or packet.get_metadata("rollover_handoff"):
                continue
            tool_name: str | None = None
            content = self._display_content(packet)
            if packet.type == PacketType.CALL and isinstance(packet.content, dict):
                tool_name = str(packet.content.get("tool_name") or packet.get_metadata("tool_name") or "call")
                content = self._tool_call_summary(tool_name, packet.content)
            elif packet.type == PacketType.RESPONSE and packet.get_metadata("tool_name"):
                tool_name = str(packet.get_metadata("tool_name"))
                summary = self._render_tool_response_summary(tool_name, packet.content)
                content = summary or f"{tool_name} completed"
            elif packet.type == PacketType.ERROR and packet.get_metadata("tool_name"):
                tool_name = str(packet.get_metadata("tool_name"))
                content = f"{tool_name} failed: {self._compact_error_message(content)}"
            elif packet.type == PacketType.INTERRUPT:
                content = self._truncate_text(content, 140)
            else:
                content = self._truncate_text(content, 200)
            if not content:
                continue
            items.append(
                {
                    "id": packet.id,
                    "packet_id": packet.id,
                    "chain_id": packet.chain_id,
                    "acceptance_item_id": packet.get_metadata("acceptance_item_id"),
                    "kind": packet.type.value,
                    "label": self._activity_sender_label(project_id, packet),
                    "content": content,
                    "tool_name": tool_name,
                    "signal": self._activity_signal(packet, tool_name),
                    "structured_content": self._activity_detail_payload(packet, tool_name),
                    "timestamp": packet.timestamp.isoformat(),
                }
            )
        return items[-limit:]

    def _stream_preview(self, runtime: NovelRuntime, project_id: str, chain_id: str) -> list[dict]:
        preview_by_sender: dict[str, dict] = {}
        active_sender_ids: list[str] = []
        packets = [packet for packet in runtime.sink.packets if packet.chain_id == chain_id]
        packets.sort(key=lambda packet: packet.timestamp)

        for packet in packets:
            sender_id = str(packet.sender_id)
            if packet.type == PacketType.STREAM:
                item = preview_by_sender.get(sender_id)
                if item is None:
                    item = {
                        "sender": sender_id,
                        "label": self._sender_label(project_id, sender_id),
                        "content": "",
                        "updated_at": packet.timestamp.isoformat(),
                        "acceptance_item_id": packet.get_metadata("acceptance_item_id"),
                    }
                    preview_by_sender[sender_id] = item
                    active_sender_ids.append(sender_id)
                item["content"] = strip_hidden_trace_blocks(f"{item['content']}{packet.content}")
                item["updated_at"] = packet.timestamp.isoformat()
                item["acceptance_item_id"] = packet.get_metadata("acceptance_item_id")
                continue

            if sender_id in preview_by_sender:
                preview_by_sender.pop(sender_id, None)
                active_sender_ids = [active_id for active_id in active_sender_ids if active_id != sender_id]

        return [
            preview_by_sender[sender_id]
            for sender_id in active_sender_ids
            if sender_id in preview_by_sender and preview_by_sender[sender_id]["content"].strip()
        ]

    def _serialize_room(self, project_id: str, room: Room, runtime: NovelRuntime | None = None) -> dict:
        owner = self.services.agent_registry_service.get_agent(room.owner_agent_id)
        thread = self.services.room_thread_service.get_by_stage(project_id, room.stage)
        fallback_chain_id = thread.current_chain_id if thread is not None else None
        chain_aliases = self._room_chain_ids(
            project_id,
            room.stage,
            fallback_chain_id=fallback_chain_id,
            runtime=runtime,
        )

        latest = None
        if runtime is not None and thread is not None:
            activity = self._activity(runtime, project_id, chain_aliases, limit=1)
            latest = activity[-1] if activity else None

        payload = room.to_dict()
        payload["owner_agent_name"] = owner.name if owner is not None else room.owner_agent_id
        payload["owner_agent_label"] = owner.label if owner is not None else room.owner_agent_id
        payload["chain_id"] = fallback_chain_id
        payload["chain_aliases"] = chain_aliases
        payload["latest_activity_at"] = latest["timestamp"] if latest else None
        payload["latest_activity_preview"] = latest["content"] if latest else None
        return payload

    def _serialize_channel_post(self, post: ChannelPost, runtime: NovelRuntime | None = None) -> dict:
        chain_aliases = self._post_chain_ids(post, runtime=runtime, fallback_chain_id=post.current_chain_id)
        latest = None
        if runtime is not None and post.current_chain_id:
            activity = self._activity(runtime, post.project_id, chain_aliases, limit=1)
            latest = activity[-1] if activity else None
        payload = post.to_dict()
        payload["chain_id"] = post.current_chain_id
        payload["chain_aliases"] = chain_aliases
        payload["latest_activity_at"] = latest["timestamp"] if latest else None
        payload["latest_activity_preview"] = latest["content"] if latest else None
        return payload

    def _channel_posts_snapshot(
        self,
        runtime: NovelRuntime,
        project_id: str,
        current_post_id: str | None = None,
    ) -> tuple[dict[str, list[dict]], dict | None]:
        posts = self.services.channel_post_service.list_project_posts(project_id, include_archived=False)
        by_room: dict[str, list[dict]] = {}
        current_post = None
        for post in posts:
            payload = self._serialize_channel_post(post, runtime=runtime)
            by_room.setdefault(post.room_stage, []).append(payload)
            if current_post_id and post.post_id == current_post_id:
                current_post = payload
        for values in by_room.values():
            values.sort(key=lambda item: (item.get("updated_at") or "", item.get("created_at") or ""), reverse=True)
        return by_room, current_post

    def _public_materials_snapshot(self, project_id: str) -> tuple[list[dict], list[dict]]:
        materials = self.services.channel_post_service.list_public_materials(project_id, include_archived=False)
        impacts = self.services.channel_post_service.list_project_impacts(project_id, include_archived=False)
        impacts_by_material: dict[str, list[dict]] = {}
        for impact in impacts:
            impacts_by_material.setdefault(impact.material_id, []).append(impact.to_dict())

        payloads: list[dict] = []
        for material in materials:
            revisions = [
                revision.to_dict()
                for revision in self.services.channel_post_service.list_material_revisions(material.material_id)
            ]
            payload = material.to_dict()
            payload["revisions"] = revisions
            payload["active_revision"] = next(
                (revision for revision in revisions if revision["revision_id"] == material.active_revision_id),
                revisions[0] if revisions else None,
            )
            payload["impacts"] = impacts_by_material.get(material.material_id, [])
            payload["impact_count"] = len(payload["impacts"])
            payload["open_impact_count"] = len(
                [impact for impact in payload["impacts"] if impact.get("status") == "open"]
            )
            payloads.append(payload)

        payloads.sort(key=lambda item: (item.get("updated_at") or "", item.get("created_at") or ""), reverse=True)
        impact_payloads = [impact.to_dict() for impact in impacts]
        return payloads, impact_payloads

    def _current_room_snapshot(
        self,
        runtime: NovelRuntime,
        project_id: str,
        workflow: WorkflowState,
        stage: str | None,
    ) -> tuple[dict | None, list[dict], list[dict], list[dict]]:
        current_stage = stage or self.services.workflow_state_service.get(project_id).active_room_stage
        rooms = self.services.room_service.list_rooms(project_id)
        current_room = next((room for room in rooms if room.stage == current_stage), None)
        serialized_rooms = [self._serialize_room(project_id, room, runtime=runtime) for room in rooms]
        if current_room is None:
            return None, serialized_rooms, [], []
        members = [
            self._serialize_agent_profile(member)
            for member in self.services.room_service.list_room_members(current_room.room_id)
        ]
        visible_member_ids = {member["agent_id"] for member in members}
        for agent in self.services.agent_registry_service.list_project_agents(project_id):
            if agent.name not in self.REVIEWER_VISIBLE_AGENT_NAMES:
                continue
            if agent.agent_id in visible_member_ids:
                continue
            members.append(self._serialize_agent_profile(agent))
        invitable = [
            self._serialize_agent_profile(agent)
            for agent in self.services.room_service.list_invitable_agents(project_id, current_room.room_id)
        ]
        return self._serialize_room(project_id, current_room, runtime=runtime), serialized_rooms, members, invitable

    def _available_agents(self, project_id: str, stage: str) -> list[dict]:
        room = self.services.room_service.get_room_by_stage(project_id, stage)
        if room is None:
            return []
        member_ids = {agent.agent_id for agent in self.services.room_service.list_room_members(room.room_id)}
        payload: list[dict] = []
        for agent in self.services.agent_registry_service.list_project_agents(project_id):
            if agent.kind == "meta" and agent.name not in self.REVIEWER_VISIBLE_AGENT_NAMES:
                continue
            payload.append(
                {
                    "name": agent.name,
                    "agent_id": agent.agent_id,
                    "label": agent.label,
                    "mention": self._preferred_agent_mention(agent),
                    "description": agent.description,
                    "membership": "member"
                    if agent.agent_id in member_ids or agent.name in self.REVIEWER_VISIBLE_AGENT_NAMES
                    else "invitable",
                }
            )
        return payload

    def build_snapshot(
        self,
        *,
        runtime: NovelRuntime,
        project_id: str,
        chain_id: str,
        current_room_stage: str,
        current_post_id: str | None = None,
    ) -> dict:
        project = self.services.project_service.get_project(project_id)
        if project is None:
            raise ValueError(f"Unknown project_id: {project_id}")

        content_payload = self.services.content_network_service.snapshot_payload(project_id)
        canon_entries = [entry.to_dict() for entry in self.services.canon_service.query_entries(project_id=project_id, limit=200)]
        artifacts = [artifact.to_dict() for artifact in self.services.artifact_service.list_project_artifacts(project_id)]
        chapters = [chapter.to_dict() for chapter in self.services.chapter_sequence_service.list_project_chapters(project_id)]
        characters = [character.to_dict() for character in self.services.character_registry_service.list_project_characters(project_id)]
        foreshadows = [entry.to_dict() for entry in self.services.foreshadow_service.list_project_foreshadows(project_id)]
        summary = self.services.summarize_project_state(project_id)
        workflow = self.services.compute_workflow(project_id)
        room_workflows = self.services.compute_room_workflows(project_id)
        gate_summary = room_gate_summary(room_workflows)
        persisted = self.services.workflow_state_service.get(project_id)
        review_policy = read_review_policy(persisted.metadata if persisted is not None else None)
        room_stage_reviews = self.services.room_stage_reviews(project_id)
        acceptance_state = self.services.build_acceptance_snapshot(project_id)
        rollback_requests = [
            request.to_dict()
            for request in self.services.rollback_request_service.list_project_requests(project_id, include_archived=False)
        ]
        rollback_summary = self.services.rollback_request_service.summarize_project_requests(project_id)
        progression = self.services.compute_progression_state(
            project_id,
            workflow=workflow,
            acceptance_state=acceptance_state,
            rollback_summary=rollback_summary,
        )
        channel_posts_by_room, current_post = self._channel_posts_snapshot(
            runtime,
            project_id,
            current_post_id=current_post_id,
        )
        public_materials, material_impacts = self._public_materials_snapshot(project_id)
        workflow_payload = workflow.to_dict()
        workflow_payload["room_gate_summary"] = gate_summary
        workflow_payload["blocking_room_stages"] = list(
            acceptance_state["project_summary"].get("pending_room_stages_for_target_chapter")
            or acceptance_state["project_summary"].get("pending_room_stages", [])
        )
        workflow_payload["rollback_summary"] = rollback_summary
        workflow_payload["rollback_blocking_room_stages"] = list(rollback_summary["blocking_room_stages"])
        workflow_payload["review_policy"] = review_policy
        workflow_payload["room_stage_reviews"] = room_stage_reviews
        workflow_payload["can_generate_chapter"] = bool(progression.get("can_generate_chapter"))
        workflow_payload["current_lead_stage"] = progression.get("current_lead_stage")
        workflow_payload["current_lead_agent"] = progression.get("current_lead_agent")
        workflow_payload["blocking_room_stage"] = progression.get("blocking_room_stage")
        workflow_payload["blocking_item_id"] = progression.get("blocking_item_id")
        workflow_payload["chapter_execution_allowed"] = bool(progression.get("chapter_execution_allowed"))
        workflow_payload["acceptance_summary"] = acceptance_state["project_summary"]
        current_room, rooms, room_members, invitable_agents = self._current_room_snapshot(
            runtime,
            project_id,
            workflow,
            current_room_stage,
        )
        chain_ids = self._snapshot_chain_ids(
            runtime,
            project_id,
            current_room_stage,
            chain_id,
            current_post_id=current_post_id,
        )

        return {
            "project": project.to_dict(),
            "chain_id": chain_id,
            "current_post": current_post,
            "provider": runtime.provider,
            "model": runtime.model,
            "provider_source": runtime.provider_source,
            "conversation": self._conversation(runtime, project_id, chain_ids),
            "summary": summary,
            "workflow": workflow_payload,
            "room_workflows": {stage: item.to_dict() for stage, item in room_workflows.items()},
            "acceptance_items_by_room": acceptance_state["items_by_room"],
            "acceptance_summary_by_room": acceptance_state["summary_by_room"],
            "project_acceptance_summary": acceptance_state["project_summary"],
            "rollback_requests": rollback_requests,
            "rollback_summary": rollback_summary,
            "channel_posts_by_room": channel_posts_by_room,
            "public_materials": public_materials,
            "material_impacts": material_impacts,
            "content_documents": content_payload["content_documents"],
            "content_blocks": content_payload["content_blocks"],
            "content_relations": content_payload["content_relations"],
            "content_scope_index": content_payload["content_scope_index"],
            "activity": self._activity(runtime, project_id, chain_ids),
            "stream_preview": self._stream_preview(runtime, project_id, chain_id),
            "current_room": current_room,
            "rooms": rooms,
            "room_members": room_members,
            "invitable_agents": invitable_agents,
            "available_agents": self._available_agents(project_id, current_room_stage),
            "canon_entries": canon_entries,
            "artifacts": artifacts,
            "chapters": chapters,
            "characters": characters,
            "foreshadows": foreshadows,
            "trace": format_chain_trace(runtime.workspace, chain_id),
        }
