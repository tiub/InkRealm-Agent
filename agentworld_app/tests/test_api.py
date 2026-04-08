from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
import re
import sys
import threading
import time
import pytest

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT.parent))

from agentflow import InfoPacket, LLMConfig, PacketType, get_chain_packets
from agentflow.llm.base import BaseLLM, LLMResponse, ToolCall
from agentworld_app.app import count_normal_packets, wait_for_next_normal_packet
from agentworld_app.config import AppConfig
from agentworld_app.runtime.agents import owner_tool_permissions_for
from agentworld_app.web import create_app


class FakeAgentLLM(BaseLLM):
    def __init__(self, agent_name: str):
        super().__init__(model=f"fake-{agent_name}")
        self.agent_name = agent_name

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        last_message = messages[-1].content if messages else ""
        if not isinstance(last_message, str):
            last_message = str(last_message)
        if len(last_message) > 120:
            last_message = last_message[-120:]
        return LLMResponse(content=f"[{self.agent_name}] {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            for chunk in response.content.split(" "):
                on_token(f"{chunk} ")
        return response


def fake_llm_factory(agent_name: str, _llm_config: LLMConfig) -> BaseLLM:
    return FakeAgentLLM(agent_name)


class NonEmptyHistoryGuardLLM(BaseLLM):
    def __init__(self, agent_name: str):
        super().__init__(model=f"non-empty-guard-{agent_name}")
        self.agent_name = agent_name

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        blank_messages = [
            message
            for message in messages
            if not str(getattr(message, "content", "")).strip()
        ]
        if blank_messages:
            raise AssertionError("blank message reached llm")

        last_message = messages[-1].content if messages else ""
        if not isinstance(last_message, str):
            last_message = str(last_message)
        if len(last_message) > 120:
            last_message = last_message[-120:]
        return LLMResponse(content=f"[{self.agent_name}] {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            for chunk in response.content.split(" "):
                on_token(f"{chunk} ")
        return response


def non_empty_history_guard_llm_factory(agent_name: str, _llm_config: LLMConfig) -> BaseLLM:
    return NonEmptyHistoryGuardLLM(agent_name)


class ScriptedAgentLLM(BaseLLM):
    def __init__(self, agent_name: str, scripted_responses: dict[str, str]):
        super().__init__(model=f"scripted-{agent_name}")
        self.agent_name = agent_name
        self.scripted_responses = scripted_responses

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        scripted = self.scripted_responses.get(self.agent_name)
        if scripted is not None:
            return LLMResponse(content=scripted, finish_reason="stop")
        last_message = messages[-1].content if messages else ""
        if not isinstance(last_message, str):
            last_message = str(last_message)
        return LLMResponse(content=f"[{self.agent_name}] {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            for chunk in response.content.split(" "):
                on_token(f"{chunk} ")
        return response


def build_scripted_llm_factory(scripted_responses: dict[str, str]):
    def factory(agent_name: str, _llm_config: LLMConfig) -> BaseLLM:
        return ScriptedAgentLLM(agent_name, scripted_responses)

    return factory


class NovelizeChapterLLM(BaseLLM):
    def __init__(self, agent_name: str):
        super().__init__(model=f"novelize-{agent_name}")
        self.agent_name = agent_name
        self._novelize_stage = 0

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        last_message = messages[-1].content if messages else ""
        if not isinstance(last_message, str):
            last_message = str(last_message)

        if self.agent_name == "chapter_writer_agent":
            if "[Tool Result] save_artifact" in last_message and self._novelize_stage >= 2:
                return LLMResponse(content="这一章已经补齐剧本稿和小说正文。", finish_reason="stop")
            if "[Tool Result] save_artifact" in last_message and self._novelize_stage == 1:
                self._novelize_stage = 2
                return LLMResponse(
                    content="",
                    finish_reason="tool_calls",
                    tool_calls=[
                        ToolCall(
                            id="novelize-draft-1",
                            name="save_artifact",
                            arguments={
                                "kind": "chapter_draft",
                                "title": "第一章小说正文",
                                "content": "晨雾还未散尽，项羽勒住战马，先朝书院门口看了一眼。",
                                "chapter_number": 1,
                                "chapter_title": "第一章 霸王问策",
                                "volume_number": 1,
                                "room_stage": "stage3_director",
                            },
                        )
                    ],
                )
            self._novelize_stage = 1
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(
                        id="novelize-script-1",
                        name="save_artifact",
                        arguments={
                            "kind": "chapter_script",
                            "title": "第一章剧本稿",
                            "content": "场景一：书院门口\n项羽：先生，你真能改命吗？",
                            "chapter_number": 1,
                            "chapter_title": "第一章 霸王问策",
                            "volume_number": 1,
                            "room_stage": "stage3_director",
                        },
                    )
                ],
            )

        return LLMResponse(content=f"[{self.agent_name}] {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            for chunk in response.content.split(" "):
                on_token(f"{chunk} ")
        return response


def novelize_chapter_llm_factory(agent_name: str, _llm_config: LLMConfig) -> BaseLLM:
    return NovelizeChapterLLM(agent_name)


class ToolCallingAgentLLM(BaseLLM):
    def __init__(self, agent_name: str):
        super().__init__(model=f"tooling-{agent_name}")
        self.agent_name = agent_name

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        last_message = messages[-1].content if messages else ""
        if not isinstance(last_message, str):
            last_message = str(last_message)

        if self.agent_name == "world_spirit_agent":
            if "[Tool Result] list_project_agents" in last_message:
                return LLMResponse(content="工具已完成。", finish_reason="stop")
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[ToolCall(id="list-project-agents-1", name="list_project_agents", arguments={})],
            )

        return LLMResponse(content=f"[{self.agent_name}] {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            for chunk in response.content.split(" "):
                on_token(f"{chunk} ")
        return response


def tool_calling_llm_factory(agent_name: str, _llm_config: LLMConfig) -> BaseLLM:
    return ToolCallingAgentLLM(agent_name)


class EnsureSpecialistRelayLLM(BaseLLM):
    def __init__(self, agent_name: str):
        super().__init__(model=f"relay-{agent_name}")
        self.agent_name = agent_name

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        last_message = messages[-1].content if messages else ""
        if not isinstance(last_message, str):
            last_message = str(last_message)

        if self.agent_name == "world_spirit_agent":
            if "[Tool Result] ensure_specialist_agent" in last_message:
                return LLMResponse(
                    content="@historical_consultant_agent 请先给出三条历史约束，再说明你会优先核对哪些设定。",
                    finish_reason="stop",
                )
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(
                        id="ensure-specialist-1",
                        name="ensure_specialist_agent",
                        arguments={
                            "room_stage": "stage1_world",
                            "request": "需要历史考据与制度边界校验，请补一位历史顾问。",
                            "expected_output_chars": 800,
                            "force": True,
                        },
                    )
                ],
            )

        if self.agent_name == "historical_consultant_agent":
            return LLMResponse(
                content="我是历史顾问，我会先核对制度边界、时代顺序与人物关系，再给出三条不可违背的历史约束。",
                finish_reason="stop",
            )

        return LLMResponse(content=f"[{self.agent_name}] {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            for chunk in response.content.split(" "):
                on_token(f"{chunk} ")
        return response


def ensure_specialist_relay_llm_factory(agent_name: str, _llm_config: LLMConfig) -> BaseLLM:
    return EnsureSpecialistRelayLLM(agent_name)


class CreateProjectAgentRelayLLM(BaseLLM):
    def __init__(self, agent_name: str):
        super().__init__(model=f"create-relay-{agent_name}")
        self.agent_name = agent_name

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        last_message = messages[-1].content if messages else ""
        if not isinstance(last_message, str):
            last_message = str(last_message)

        if self.agent_name == "world_spirit_agent":
            if "[Tool Result] create_project_agent" in last_message:
                return LLMResponse(
                    content="@trad_xuanhuan_strategist_agent 请从传统玄幻爽点和毒点的角度，直接说当前设定最该补哪一刀。",
                    finish_reason="stop",
                )
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(
                        id="create-project-agent-1",
                        name="create_project_agent",
                        arguments={
                            "name": "trad_xuanhuan_strategist",
                            "label": "传统玄幻策略师",
                            "description": "负责判断传统玄幻的爽点、毒点、老套风险与爆点节奏。",
                            "system_prompt": "你是传统玄幻网文策略师，要直接指出爽点、毒点和最该补的结构刀口。",
                            "room_stage": "stage1_world",
                        },
                    )
                ],
            )

        if self.agent_name == "trad_xuanhuan_strategist_agent":
            return LLMResponse(
                content="我是传统玄幻策略师。当前最该补的一刀，是先明确主角为什么必须被卷进天铸，而不是任何人都能顶替。",
                finish_reason="stop",
            )

        return LLMResponse(content=f"[{self.agent_name}] {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            for chunk in response.content.split(" "):
                on_token(f"{chunk} ")
        return response


def create_project_agent_relay_llm_factory(agent_name: str, _llm_config: LLMConfig) -> BaseLLM:
    return CreateProjectAgentRelayLLM(agent_name)


class CompleteRollbackItemLLM(BaseLLM):
    def __init__(self, agent_name: str):
        super().__init__(model=f"complete-rollback-{agent_name}")
        self.agent_name = agent_name

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        last_message = messages[-1].content if messages else ""
        if not isinstance(last_message, str):
            last_message = str(last_message)

        if self.agent_name == "world_spirit_agent":
            if "[Tool Result] complete_acceptance_item" in last_message:
                return LLMResponse(content="上游修复项已完成，可以回到下游继续。", finish_reason="stop")
            acceptance_item_match = re.search(r"acceptance_item_id=([A-Za-z0-9_-]+)", last_message)
            item_id = acceptance_item_match.group(1) if acceptance_item_match else None
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(
                        id="complete-rollback-1",
                        name="complete_acceptance_item",
                        arguments={"item_id": item_id} if item_id else {},
                    )
                ],
            )

        return LLMResponse(content=f"[{self.agent_name}] {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            for chunk in response.content.split(" "):
                on_token(f"{chunk} ")
        return response


def complete_rollback_item_llm_factory(agent_name: str, _llm_config: LLMConfig) -> BaseLLM:
    return CompleteRollbackItemLLM(agent_name)


class AcceptanceReviewFlowLLM(BaseLLM):
    def __init__(self, agent_name: str):
        super().__init__(model=f"acceptance-review-{agent_name}")
        self.agent_name = agent_name

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        last_message = messages[-1].content if messages else ""
        if not isinstance(last_message, str):
            last_message = str(last_message)

        if self.agent_name == "world_spirit_agent":
            if "[Tool Result] save_acceptance_result" in last_message:
                return LLMResponse(content="阶段结果已提交，等待复核。", finish_reason="stop")
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(
                        id="save-acceptance-result-1",
                        name="save_acceptance_result",
                        arguments={
                            "result_type": "outline",
                            "title": "阶段结果",
                            "summary": "阶段结果已经产出，可进入复核。",
                            "content": "这里是完整的阶段结果内容，用于触发后续复核。",
                        },
                    )
                ],
            )

        if self.agent_name == "acceptance_reviewer_agent":
            is_room_review_request = (
                "[Tool Result] review_room_stage" in last_message
                or ("当前频道" in last_message and "复核" in last_message)
            )
            if is_room_review_request:
                room_stage = next(
                    (stage for stage in ("stage1_world", "stage2_outline", "stage3_director") if stage in last_message),
                    "stage1_world",
                )
                if "[Tool Result] review_room_stage" in last_message:
                    return LLMResponse(
                        content="频道复核已完成，交接结论已经写回。",
                        finish_reason="stop",
                    )
                return LLMResponse(
                    content="",
                    finish_reason="tool_calls",
                    tool_calls=[
                        ToolCall(
                            id="review-room-stage-1",
                            name="review_room_stage",
                            arguments={
                                "room_stage": room_stage,
                                "review_score": 91,
                                "review_passed": True,
                                "review_reason": "当前频道已经收口，可以交接给下一个频道。",
                                "review_gaps": [],
                            },
                        )
                    ],
                )
            if "[Tool Result] review_acceptance_result" in last_message:
                return LLMResponse(content="复核已完成，结果已经写回当前讨论项。", finish_reason="stop")
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(
                        id="review-acceptance-result-1",
                        name="review_acceptance_result",
                        arguments={
                            "review_score": 88,
                            "review_passed": True,
                            "review_reason": "当前结果满足讨论项要求，可以继续推进。",
                            "review_gaps": [],
                        },
                    )
                ],
            )

        return LLMResponse(content=f"[{self.agent_name}] {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            for chunk in response.content.split(" "):
                on_token(f"{chunk} ")
        return response


def acceptance_review_flow_llm_factory(agent_name: str, _llm_config: LLMConfig) -> BaseLLM:
    return AcceptanceReviewFlowLLM(agent_name)


class RoomStageReviewFlowLLM(BaseLLM):
    def __init__(self, agent_name: str):
        super().__init__(model=f"room-stage-review-{agent_name}")
        self.agent_name = agent_name

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        last_message = messages[-1].content if messages else ""
        if not isinstance(last_message, str):
            last_message = str(last_message)

        if self.agent_name == "acceptance_reviewer_agent":
            room_stage = next(
                (stage for stage in ("stage1_world", "stage2_outline", "stage3_director") if stage in last_message),
                "stage1_world",
            )
            if "[Tool Result] review_room_stage" in last_message:
                return LLMResponse(content="频道复核已完成，交接结论已经写回。", finish_reason="stop")
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(
                        id="review-room-stage-1",
                        name="review_room_stage",
                        arguments={
                            "room_stage": room_stage,
                            "review_score": 91,
                            "review_passed": True,
                            "review_reason": "当前频道已经收口，可以交接给下一个频道。",
                            "review_gaps": [],
                        },
                    )
                ],
            )

        return LLMResponse(content=f"[{self.agent_name}] {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            for chunk in response.content.split(" "):
                on_token(f"{chunk} ")
        return response


def room_stage_review_flow_llm_factory(agent_name: str, _llm_config: LLMConfig) -> BaseLLM:
    return RoomStageReviewFlowLLM(agent_name)


def build_live_test_app(tmp_path: Path):
    return create_app(
        AppConfig.from_data_dir(
            tmp_path / "agentworld-data",
            llm_factory=fake_llm_factory,
        )
    )


def build_non_empty_history_guard_test_app(tmp_path: Path):
    return create_app(
        AppConfig.from_data_dir(
            tmp_path / "agentworld-data",
            llm_factory=non_empty_history_guard_llm_factory,
        )
    )


def build_scripted_test_app(tmp_path: Path, scripted_responses: dict[str, str]):
    return create_app(
        AppConfig.from_data_dir(
            tmp_path / "agentworld-data",
            llm_factory=build_scripted_llm_factory(scripted_responses),
        )
    )


def build_acceptance_review_test_app(tmp_path: Path):
    return create_app(
        AppConfig.from_data_dir(
            tmp_path / "agentworld-data",
            llm_factory=acceptance_review_flow_llm_factory,
        )
    )


def build_room_stage_review_test_app(tmp_path: Path):
    return create_app(
        AppConfig.from_data_dir(
            tmp_path / "agentworld-data",
            llm_factory=room_stage_review_flow_llm_factory,
        )
    )


def build_tool_calling_test_app(tmp_path: Path):
    return create_app(
        AppConfig.from_data_dir(
            tmp_path / "agentworld-data",
            llm_factory=tool_calling_llm_factory,
        )
    )


def build_novelize_chapter_test_app(tmp_path: Path):
    return create_app(
        AppConfig.from_data_dir(
            tmp_path / "agentworld-data",
            llm_factory=novelize_chapter_llm_factory,
        )
    )


def build_ensure_specialist_relay_test_app(tmp_path: Path):
    return create_app(
        AppConfig.from_data_dir(
            tmp_path / "agentworld-data",
            llm_factory=ensure_specialist_relay_llm_factory,
        )
    )


def build_create_project_agent_relay_test_app(tmp_path: Path):
    return create_app(
        AppConfig.from_data_dir(
            tmp_path / "agentworld-data",
            llm_factory=create_project_agent_relay_llm_factory,
        )
    )


def build_complete_rollback_item_test_app(tmp_path: Path):
    return create_app(
        AppConfig.from_data_dir(
            tmp_path / "agentworld-data",
            llm_factory=complete_rollback_item_llm_factory,
        )
    )


class ToolChoiceExecutionLLM(BaseLLM):
    call_log: list[dict[str, object]] = []

    def __init__(self, agent_name: str):
        super().__init__(model=f"tool-choice-{agent_name}")
        self.agent_name = agent_name

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        last_message = messages[-1].content if messages else ""
        if not isinstance(last_message, str):
            last_message = str(last_message)
        combined_text = "\n".join(
            str(getattr(message, "content", ""))
            for message in messages
        )

        ToolChoiceExecutionLLM.call_log.append(
            {
                "agent_name": self.agent_name,
                "tool_choice": kwargs.get("tool_choice"),
                "last_message": last_message[-240:],
            }
        )

        if self.agent_name == "world_spirit_agent":
            if "[Tool Result] save_acceptance_result" in last_message:
                return LLMResponse(content="正式大纲已落库，当前讨论结果也已保存，接下来可以进入复核。", finish_reason="stop")
            if "[Tool Result] save_production_doc" in last_message:
                item_id_match = re.search(
                    r"(?:acceptance_item_id|room_acceptance_current_item_id)=([A-Za-z0-9_-]+)",
                    combined_text,
                )
                item_id = item_id_match.group(1) if item_id_match else None
                return LLMResponse(
                    content="",
                    finish_reason="tool_calls",
                    tool_calls=[
                        ToolCall(
                            id="save-acceptance-result-1",
                            name="save_acceptance_result",
                            arguments={
                                "item_id": item_id,
                                "result_type": "artifact",
                                "title": "阶段一正式大纲结果",
                                "summary": "正式大纲草案已经形成并写入内容网络，可进入复核。",
                                "content": "已基于当前讨论整理正式大纲草案，并作为本轮阶段结果保存。",
                            }
                            if item_id
                            else {
                                "result_type": "artifact",
                                "title": "阶段一正式大纲结果",
                                "summary": "正式大纲草案已经形成并写入内容网络，可进入复核。",
                                "content": "已基于当前讨论整理正式大纲草案，并作为本轮阶段结果保存。",
                            },
                        )
                    ],
                )
            if kwargs.get("tool_choice") == {"type": "function", "function": {"name": "save_production_doc"}}:
                return LLMResponse(
                    content="",
                    finish_reason="tool_calls",
                    tool_calls=[
                        ToolCall(
                            id="save-production-doc-1",
                            name="save_production_doc",
                            arguments={
                                "doc_type": "outline",
                                "title": "正式大纲草案",
                                "raw_content": "第一卷大纲：先立世界规则与核心代价，再逐步收束主角的阶段性目标。",
                            },
                        )
                    ],
                )
            return LLMResponse(content="没有收到明确的首步工具执行信号。", finish_reason="stop")

        return LLMResponse(content=f"[{self.agent_name}] {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            for chunk in response.content.split(" "):
                on_token(f"{chunk} ")
        return response


def tool_choice_execution_llm_factory(agent_name: str, _llm_config: LLMConfig) -> BaseLLM:
    return ToolChoiceExecutionLLM(agent_name)


def build_tool_choice_execution_test_app(tmp_path: Path):
    ToolChoiceExecutionLLM.call_log = []
    return create_app(
        AppConfig.from_data_dir(
            tmp_path / "agentworld-data",
            llm_factory=tool_choice_execution_llm_factory,
        )
    )


class CreateRollbackRequestLLM(BaseLLM):
    def __init__(self, agent_name: str):
        super().__init__(model=f"create-rollback-{agent_name}")
        self.agent_name = agent_name

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        last_message = messages[-1].content if messages else ""
        if not isinstance(last_message, str):
            last_message = str(last_message)

        if self.agent_name == "director_agent":
            if "[Tool Result] create_rollback_request" in last_message:
                return LLMResponse(content="Rollback request created. Resume upstream fixes first.", finish_reason="stop")
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(
                        id="create-rollback-1",
                        name="create_rollback_request",
                        arguments={
                            "source_room_stage": "stage3_director",
                            "target_room_stage": "stage1_world",
                            "severity": "hard",
                            "reason": "The upstream world rule is still missing.",
                            "expected_fix": "Document the missing world rule before downstream work continues.",
                        },
                    )
                ],
            )

        return LLMResponse(content=f"[{self.agent_name}] {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            for chunk in response.content.split(" "):
                on_token(f"{chunk} ")
        return response


def create_rollback_request_llm_factory(agent_name: str, _llm_config: LLMConfig) -> BaseLLM:
    return CreateRollbackRequestLLM(agent_name)


class ResolveRollbackRequestLLM(BaseLLM):
    def __init__(self, agent_name: str):
        super().__init__(model=f"resolve-rollback-{agent_name}")
        self.agent_name = agent_name

    async def chat(self, messages, tools=None, **kwargs) -> LLMResponse:
        last_message = messages[-1].content if messages else ""
        if not isinstance(last_message, str):
            last_message = str(last_message)

        if self.agent_name == "world_spirit_agent":
            if "[Tool Result] resolve_rollback_request" in last_message:
                return LLMResponse(content="Rollback resolved. Downstream work can continue.", finish_reason="stop")
            rollback_match = re.search(r"rollback_id=([A-Za-z0-9_-]+)", last_message)
            rollback_id = rollback_match.group(1) if rollback_match else None
            return LLMResponse(
                content="",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(
                        id="resolve-rollback-1",
                        name="resolve_rollback_request",
                        arguments={
                            "rollback_id": rollback_id,
                            "resolution_note": "The upstream fix has been accepted.",
                        }
                        if rollback_id
                        else {},
                    )
                ],
            )

        return LLMResponse(content=f"[{self.agent_name}] {last_message}", finish_reason="stop")

    async def chat_stream(self, messages, tools=None, on_token=None, **kwargs) -> LLMResponse:
        response = await self.chat(messages, tools=tools, **kwargs)
        if on_token and response.content:
            for chunk in response.content.split(" "):
                on_token(f"{chunk} ")
        return response


def resolve_rollback_request_llm_factory(agent_name: str, _llm_config: LLMConfig) -> BaseLLM:
    return ResolveRollbackRequestLLM(agent_name)


def build_create_rollback_request_test_app(tmp_path: Path):
    return create_app(
        AppConfig.from_data_dir(
            tmp_path / "agentworld-data",
            llm_factory=create_rollback_request_llm_factory,
        )
    )


def build_resolve_rollback_request_test_app(tmp_path: Path):
    return create_app(
        AppConfig.from_data_dir(
            tmp_path / "agentworld-data",
            llm_factory=resolve_rollback_request_llm_factory,
        )
    )


def create_project(client: TestClient) -> dict:
    response = client.post(
        "/api/projects",
        json={
            "title": "霸王塾师",
            "genre": "历史穿越",
            "premise": "现代历史老师穿越到楚汉时期，成为项羽的老师并尝试逆转结局。",
        },
    )
    assert response.status_code == 200
    return response.json()["snapshot"]


def prepare_project_for_ready_for_chapter(client: TestClient, project_id: str) -> None:
    studio = client.app.state.studio
    services = studio.backend.services
    services.canon_service.publish_entry(
        project_id=project_id,
        category="world",
        title="已确认世界设定",
        content="世界规则已经确认。",
    )
    services.canon_service.approve_all(project_id)
    services.artifact_service.save_artifact(
        project_id=project_id,
        kind="outline",
        title="故事大纲",
        content="题材 世界 主角 剧情 " + ("设定" * 600),
        source_chain_id=None,
        created_by="test",
        room_stage="stage1_world",
    )
    services.artifact_service.save_artifact(
        project_id=project_id,
        kind="chapter_plan",
        title="第一章计划",
        content="章节目标 冲突 结果 " + ("计划" * 320),
        source_chain_id=None,
        created_by="test",
        chapter_number=1,
        room_stage="stage2_outline",
    )
    services.artifact_service.save_artifact(
        project_id=project_id,
        kind="director_notes",
        title="第一章导演笔记",
        content="场景 角色 重点 " + ("笔记" * 220),
        source_chain_id=None,
        created_by="test",
        chapter_number=1,
        room_stage="stage3_director",
    )


def prepare_stage1_review_pending(client: TestClient, project_id: str) -> str:
    studio = client.app.state.studio
    services = studio.backend.services

    services.canon_service.publish_entry(
        project_id=project_id,
        category="world",
        title="已确认世界设定",
        content="世界规则已经确认。",
    )
    services.canon_service.approve_all(project_id)
    services.artifact_service.save_artifact(
        project_id=project_id,
        kind="outline",
        title="故事大纲",
        content="题材 世界 主角 剧情 " + ("设定" * 600),
        source_chain_id=None,
        created_by="test",
        room_stage="stage1_world",
    )

    item = services.acceptance_checklist_service.current_item_for_room(project_id, "stage1_world")
    assert item is not None
    services.acceptance_checklist_service.save_result(
        item_id=item.item_id,
        result_type="outline",
        title="阶段一大纲结果",
        summary="大纲已补齐，可进入复核。",
        content="阶段一大纲已补齐，可进入复核。",
        linked_artifact_id=services.artifact_service.load_latest_artifact(project_id, "outline").artifact_id,
    )
    services.acceptance_checklist_service.review_result(
        item.item_id,
        review_score=82,
        review_passed=True,
        review_reason="结构与质量已达阈值。",
        review_gaps=[],
    )
    return item.item_id


def prepare_stage1_result_without_review(client: TestClient, project_id: str) -> str:
    studio = client.app.state.studio
    services = studio.backend.services

    services.canon_service.publish_entry(
        project_id=project_id,
        category="world",
        title="已确认世界设定",
        content="世界规则已经确认。",
    )
    services.canon_service.approve_all(project_id)
    services.artifact_service.save_artifact(
        project_id=project_id,
        kind="outline",
        title="故事大纲",
        content="题材 世界 主角 剧情 " + ("设定" * 600),
        source_chain_id=None,
        created_by="test",
        room_stage="stage1_world",
    )

    item = services.acceptance_checklist_service.current_item_for_room(project_id, "stage1_world")
    assert item is not None
    services.acceptance_checklist_service.save_result(
        item_id=item.item_id,
        result_type="outline",
        title="阶段一大纲结果",
        summary="大纲已补齐，可进入复核。",
        content="阶段一大纲已补齐，可进入复核。",
        linked_artifact_id=services.artifact_service.load_latest_artifact(project_id, "outline").artifact_id,
    )
    return item.item_id


def prepare_stage1_room_completed_without_item_review(client: TestClient, project_id: str) -> list[str]:
    studio = client.app.state.studio
    services = studio.backend.services

    services.canon_service.publish_entry(
        project_id=project_id,
        category="world",
        title="已确认世界设定",
        content="世界规则已经确认。",
    )
    services.canon_service.approve_all(project_id)
    outline = services.artifact_service.save_artifact(
        project_id=project_id,
        kind="outline",
        title="故事大纲",
        content="题材 世界 主角 冲突 " + ("设定" * 600),
        source_chain_id=None,
        created_by="test",
        room_stage="stage1_world",
    )

    completed_item_ids: list[str] = []
    for item in services.acceptance_checklist_service.list_items_by_room(
        project_id,
        "stage1_world",
        include_archived=False,
    ):
        if item.status in {"completed", "archived"}:
            continue
        if not item.latest_result_id:
            services.acceptance_checklist_service.save_result(
                item_id=item.item_id,
                result_type="outline",
                title=f"{item.title} 结果",
                summary="当前讨论项结果已经收口，可进入频道复核。",
                content="当前讨论项结果已经收口，可进入频道复核。",
                linked_artifact_id=outline.artifact_id,
            )
        services.acceptance_checklist_service.complete_item(item.item_id, require_passing_review=False)
        completed_item_ids.append(item.item_id)
    return completed_item_ids


def mark_channel_post_review_passed(client: TestClient, post_id: str, *, summary: str, content: str):
    studio = client.app.state.studio
    post = studio.backend.services.channel_post_service.get_post(post_id)
    assert post is not None
    assert post.acceptance_item_id
    saved = studio.backend.services.acceptance_checklist_service.save_result(
        item_id=post.acceptance_item_id,
        result_type="proposal_summary",
        title=post.title,
        summary=summary,
        content=content,
        source_chain_id=post.current_chain_id,
    )
    reviewed = studio.backend.services.acceptance_checklist_service.review_result(
        post.acceptance_item_id,
        review_score=91,
        review_passed=True,
        review_reason="The post is ready to be published into public materials.",
        review_gaps=[],
    )
    assert saved.result_id
    assert reviewed.review_passed is True


def create_channel_post_for_test(
    client: TestClient,
    project_id: str,
    *,
    room_stage: str = "stage1_world",
    domain: str = "world_rule",
    title: str = "World Rule Proposal",
    motivation: str = "Clarify the upstream rule before downstream work continues.",
    status: str = "discussing",
) -> dict:
    response = client.post(
        f"/api/projects/{project_id}/channel-posts",
        json={
            "room_stage": room_stage,
            "domain": domain,
            "title": title,
            "proposer_name": "user",
            "motivation": motivation,
            "impact_scope": "stage1_world, public_materials",
            "alternatives": "Keep the current draft ambiguous.",
            "risks": "Downstream rooms may make conflicting assumptions.",
            "existing_coverage": "Not yet landed in canon.",
            "status": status,
        },
    )
    assert response.status_code == 200
    return response.json()


def request_channel_post_review_for_test(client: TestClient, project_id: str, post_id: str) -> dict:
    response = client.post(
        f"/api/projects/{project_id}/channel-posts/{post_id}/review-request",
        json={"note": "Route this post through the normal review flow."},
    )
    assert response.status_code == 200
    return response.json()


def publish_channel_post_for_test(
    client: TestClient,
    project_id: str,
    post_id: str,
    *,
    material_title: str = "Public Material",
    material_content: str = "This is the currently effective version of the material.",
    impacts: list[dict] | None = None,
) -> dict:
    response = client.post(
        f"/api/projects/{project_id}/channel-posts/{post_id}/publish",
        json={
            "material_title": material_title,
            "material_content": material_content,
            "impacts": impacts or [],
        },
    )
    assert response.status_code == 200
    return response.json()


def create_published_channel_post_for_test(
    client: TestClient,
    project_id: str,
    *,
    title: str = "World Rule Proposal",
    material_title: str = "World Rule Material",
    material_content: str = "Only the emperor can open the gate network.",
    impacts: list[dict] | None = None,
) -> dict:
    created = create_channel_post_for_test(client, project_id, title=title)
    post_id = created["post"]["post_id"]
    request_channel_post_review_for_test(client, project_id, post_id)
    mark_channel_post_review_passed(
        client,
        post_id,
        summary="The proposed rule is stable enough for publication.",
        content=material_content,
    )
    return publish_channel_post_for_test(
        client,
        project_id,
        post_id,
        material_title=material_title,
        material_content=material_content,
        impacts=impacts,
    )


def test_channel_post_snapshot_uses_independent_chain_and_does_not_mix_room_conversation(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        room_chain_id = snapshot["chain_id"]

        created = create_channel_post_for_test(client, project_id, title="Post-specific discussion")
        post = created["post"]
        post_snapshot = created["snapshot"]

        assert post_snapshot["current_post"]["post_id"] == post["post_id"]
        assert post_snapshot["chain_id"] == post["current_chain_id"]
        assert post_snapshot["chain_id"] != room_chain_id

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "Keep this discussion inside the post thread only.",
                "chain_id": post_snapshot["chain_id"],
                "room_stage": "stage1_world",
                "post_id": post["post_id"],
            },
        )
        assert response.status_code == 200
        post_chat_snapshot = response.json()["snapshot"]
        post_conversation = "\n".join(item["content"] for item in post_chat_snapshot["conversation"])
        assert "Keep this discussion inside the post thread only." in post_conversation
        assert post_chat_snapshot["current_post"]["post_id"] == post["post_id"]

        room_snapshot = client.get(f"/api/projects/{project_id}").json()["snapshot"]
        room_conversation = "\n".join(item["content"] for item in room_snapshot["conversation"])
        assert "Keep this discussion inside the post thread only." not in room_conversation
        assert room_snapshot["current_post"] is None


def test_truncate_chat_history_rewinds_room_chain_after_selected_message(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        first = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "First room message.",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert first.status_code == 200
        first_snapshot = first.json()["snapshot"]
        rewind_packet_id = first_snapshot["conversation"][-1]["packet_id"]

        second = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "Second room message.",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert second.status_code == 200
        second_snapshot = second.json()["snapshot"]
        assert any("Second room message." in item["content"] for item in second_snapshot["conversation"])

        truncated = client.post(
            f"/api/projects/{project_id}/chat-history/truncate",
            json={
                "packet_id": rewind_packet_id,
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert truncated.status_code == 200
        payload = truncated.json()
        assert payload["deleted_packet_count"] == 2
        conversation = payload["snapshot"]["conversation"]
        assert len(conversation) == 2
        assert any("First room message." in item["content"] for item in conversation)
        assert all("Second room message." not in item["content"] for item in conversation)


def test_truncate_chat_history_only_rewinds_selected_post_chain(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        room_chain_id = snapshot["chain_id"]

        room_reply = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "Room message should stay.",
                "chain_id": room_chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert room_reply.status_code == 200

        created = create_channel_post_for_test(client, project_id, title="Post rewind target")
        post = created["post"]
        post_chain_id = created["snapshot"]["chain_id"]

        first_post_reply = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "First post message.",
                "chain_id": post_chain_id,
                "room_stage": "stage1_world",
                "post_id": post["post_id"],
            },
        )
        assert first_post_reply.status_code == 200
        first_post_snapshot = first_post_reply.json()["snapshot"]
        rewind_packet_id = first_post_snapshot["conversation"][-1]["packet_id"]

        second_post_reply = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "Second post message.",
                "chain_id": post_chain_id,
                "room_stage": "stage1_world",
                "post_id": post["post_id"],
            },
        )
        assert second_post_reply.status_code == 200

        truncated = client.post(
            f"/api/projects/{project_id}/chat-history/truncate",
            json={
                "packet_id": rewind_packet_id,
                "chain_id": post_chain_id,
                "room_stage": "stage1_world",
                "post_id": post["post_id"],
            },
        )
        assert truncated.status_code == 200
        payload = truncated.json()
        assert payload["deleted_packet_count"] == 2
        post_conversation = payload["snapshot"]["conversation"]
        assert any("First post message." in item["content"] for item in post_conversation)
        assert all("Second post message." not in item["content"] for item in post_conversation)

        room_snapshot = client.get(f"/api/projects/{project_id}").json()["snapshot"]
        room_conversation = "\n".join(item["content"] for item in room_snapshot["conversation"])
        assert "Room message should stay." in room_conversation
        assert "First post message." not in room_conversation
        assert "Second post message." not in room_conversation


def test_truncate_chat_history_rewinds_across_visible_rollover_chains(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        room = studio.backend.services.room_service.get_room_by_stage(project_id, "stage1_world")
        assert room is not None

        chain_old = "truncate-old-visible-chain"
        chain_mid = "truncate-mid-visible-chain"
        chain_new = "truncate-new-visible-chain"
        studio.backend.services.room_thread_service.switch_chain(
            room,
            current_chain_id=chain_new,
            previous_chain_id=chain_mid,
            metadata={"updated_by": "test"},
        )

        base_time = datetime.now()
        manager = session.runtime.workspace.info_manager
        _save_manual_packet(
            manager,
            packet_id="truncate-old-msg",
            sender_id="user",
            chain_id=chain_old,
            content="Old visible message.",
            at=base_time,
        )
        _save_manual_packet(
            manager,
            packet_id="truncate-mid-summary",
            sender_id="world_spirit_agent",
            chain_id=chain_mid,
            content="Mid rollover summary.",
            at=base_time + timedelta(seconds=1),
            metadata={"rollover_from_chain": chain_old, "rollover_summary": True},
        )
        _save_manual_packet(
            manager,
            packet_id="truncate-mid-msg",
            sender_id="world_spirit_agent",
            chain_id=chain_mid,
            content="Middle visible message.",
            at=base_time + timedelta(seconds=2),
        )
        _save_manual_packet(
            manager,
            packet_id="truncate-new-summary",
            sender_id="world_spirit_agent",
            chain_id=chain_new,
            content="New rollover summary.",
            at=base_time + timedelta(seconds=3),
            metadata={"rollover_from_chain": chain_mid, "rollover_summary": True},
        )
        _save_manual_packet(
            manager,
            packet_id="truncate-new-msg",
            sender_id="world_spirit_agent",
            chain_id=chain_new,
            content="Newest visible message.",
            at=base_time + timedelta(seconds=4),
        )

        workflow = studio._workflow(project_id)
        studio.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage="stage1_world",
        )

        truncated = client.post(
            f"/api/projects/{project_id}/chat-history/truncate",
            json={
                "packet_id": "truncate-mid-msg",
                "chain_id": chain_mid,
                "room_stage": "stage1_world",
            },
        )
        assert truncated.status_code == 200
        payload = truncated.json()
        assert payload["deleted_packet_count"] == 2
        conversation = payload["snapshot"]["conversation"]
        conversation_text = "\n".join(item["content"] for item in conversation)
        assert "Old visible message." in conversation_text
        assert "Middle visible message." in conversation_text
        assert "Newest visible message." not in conversation_text


def test_truncate_chat_history_can_remove_selected_message_inclusive(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        room = studio.backend.services.room_service.get_room_by_stage(project_id, "stage1_world")
        assert room is not None

        chain_old = "truncate-inclusive-old-chain"
        chain_mid = "truncate-inclusive-mid-chain"
        chain_new = "truncate-inclusive-new-chain"
        studio.backend.services.room_thread_service.switch_chain(
            room,
            current_chain_id=chain_new,
            previous_chain_id=chain_mid,
            metadata={"updated_by": "test"},
        )

        base_time = datetime.now()
        manager = session.runtime.workspace.info_manager
        _save_manual_packet(
            manager,
            packet_id="truncate-inclusive-old-msg",
            sender_id="user",
            chain_id=chain_old,
            content="Old visible message.",
            at=base_time,
        )
        _save_manual_packet(
            manager,
            packet_id="truncate-inclusive-mid-summary",
            sender_id="world_spirit_agent",
            chain_id=chain_mid,
            content="Mid rollover summary.",
            at=base_time + timedelta(seconds=1),
            metadata={"rollover_from_chain": chain_old, "rollover_summary": True},
        )
        _save_manual_packet(
            manager,
            packet_id="truncate-inclusive-mid-msg",
            sender_id="world_spirit_agent",
            chain_id=chain_mid,
            content="Middle visible message.",
            at=base_time + timedelta(seconds=2),
        )
        _save_manual_packet(
            manager,
            packet_id="truncate-inclusive-new-summary",
            sender_id="world_spirit_agent",
            chain_id=chain_new,
            content="New rollover summary.",
            at=base_time + timedelta(seconds=3),
            metadata={"rollover_from_chain": chain_mid, "rollover_summary": True},
        )
        _save_manual_packet(
            manager,
            packet_id="truncate-inclusive-new-msg",
            sender_id="world_spirit_agent",
            chain_id=chain_new,
            content="Newest visible message.",
            at=base_time + timedelta(seconds=4),
        )

        workflow = studio._workflow(project_id)
        studio.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage="stage1_world",
        )

        truncated = client.post(
            f"/api/projects/{project_id}/chat-history/truncate",
            json={
                "packet_id": "truncate-inclusive-mid-msg",
                "chain_id": chain_mid,
                "room_stage": "stage1_world",
                "inclusive": True,
            },
        )
        assert truncated.status_code == 200
        payload = truncated.json()
        assert payload["deleted_packet_count"] == 3
        conversation = payload["snapshot"]["conversation"]
        conversation_text = "\n".join(item["content"] for item in conversation)
        assert "Old visible message." in conversation_text
        assert "Middle visible message." not in conversation_text
        assert "Newest visible message." not in conversation_text


def test_regenerate_chat_reply_reuses_previous_user_message_without_duplicating_it(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        first = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "Please answer once.",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert first.status_code == 200
        first_snapshot = first.json()["snapshot"]
        original_reply_packet_id = first_snapshot["conversation"][-1]["packet_id"]

        regenerated = client.post(
            f"/api/projects/{project_id}/chat-regenerate",
            json={
                "packet_id": original_reply_packet_id,
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert regenerated.status_code == 200
        payload = regenerated.json()
        conversation = payload["snapshot"]["conversation"]
        assert len(conversation) == 2
        assert [item["role"] for item in conversation] == ["user", "assistant"]
        assert conversation[0]["content"] == "Please answer once."
        assert conversation[1]["packet_id"] != original_reply_packet_id
        assert payload["regenerated_from_packet_id"] == original_reply_packet_id


def test_regenerate_chat_reply_can_start_from_selected_user_message(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        first = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "Please answer from this user step.",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert first.status_code == 200
        first_snapshot = first.json()["snapshot"]
        original_user_packet_id = first_snapshot["conversation"][0]["packet_id"]
        original_reply_packet_id = first_snapshot["conversation"][1]["packet_id"]

        regenerated = client.post(
            f"/api/projects/{project_id}/chat-regenerate",
            json={
                "packet_id": original_user_packet_id,
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert regenerated.status_code == 200
        payload = regenerated.json()
        conversation = payload["snapshot"]["conversation"]
        assert len(conversation) == 2
        assert [item["role"] for item in conversation] == ["user", "assistant"]
        assert conversation[0]["packet_id"] == original_user_packet_id
        assert conversation[1]["packet_id"] != original_reply_packet_id
        assert conversation[0]["content"] == "Please answer from this user step."
        assert payload["regenerated_from_packet_id"] == original_user_packet_id


def test_truncate_chat_history_rejects_packet_from_other_chain(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        room_chain_id = snapshot["chain_id"]

        created = create_channel_post_for_test(client, project_id, title="Post mismatch target")
        post = created["post"]
        post_chain_id = created["snapshot"]["chain_id"]

        post_reply = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "This packet belongs to the post chain.",
                "chain_id": post_chain_id,
                "room_stage": "stage1_world",
                "post_id": post["post_id"],
            },
        )
        assert post_reply.status_code == 200
        post_packet_id = post_reply.json()["snapshot"]["conversation"][-1]["packet_id"]

        mismatch = client.post(
            f"/api/projects/{project_id}/chat-history/truncate",
            json={
                "packet_id": post_packet_id,
                "chain_id": room_chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert mismatch.status_code == 400
        assert mismatch.json()["detail"] == "Selected message does not belong to the specified chat chain."


def test_channel_post_review_request_auto_creates_custom_acceptance_item(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        created = create_channel_post_for_test(client, project_id, title="Review me")
        post_id = created["post"]["post_id"]

        review_requested = request_channel_post_review_for_test(client, project_id, post_id)
        post = review_requested["post"]
        assert post["status"] == "review_pending"
        assert post["acceptance_item_id"]

        acceptance_items = review_requested["snapshot"]["acceptance_items_by_room"]["stage1_world"]
        linked_item = next(item for item in acceptance_items if item["item_id"] == post["acceptance_item_id"])
        assert linked_item["source_type"] == "custom"
        assert linked_item["status"] == "pending"
        assert review_requested["snapshot"]["current_post"]["acceptance_item_id"] == linked_item["item_id"]


def test_channel_post_publish_requires_passing_review(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        created = create_channel_post_for_test(client, project_id, title="Needs review first")
        post_id = created["post"]["post_id"]
        request_channel_post_review_for_test(client, project_id, post_id)

        response = client.post(
            f"/api/projects/{project_id}/channel-posts/{post_id}/publish",
            json={
                "material_title": "Should fail",
                "material_content": "This content should not publish yet.",
                "impacts": [],
            },
        )
        assert response.status_code == 400
        assert response.json()["detail"] in {
            "Linked acceptance item has no latest review result.",
            "Channel post can only be published after review passed.",
        }


def test_channel_post_publish_creates_public_material_and_impacts(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        created = create_channel_post_for_test(client, project_id, title="Imperial Gate Rule")
        post_id = created["post"]["post_id"]
        request_channel_post_review_for_test(client, project_id, post_id)
        mark_channel_post_review_passed(
            client,
            post_id,
            summary="The imperial gate rule is stable enough for publication.",
            content="Only the emperor can activate the gate network.",
        )

        published = publish_channel_post_for_test(
            client,
            project_id,
            post_id,
            material_title="Imperial Gate Rule",
            material_content="Only the emperor can activate the gate network.",
            impacts=[
                {
                    "target_type": "channel_post",
                    "target_id": post_id,
                    "impact_action": "review_needed",
                    "note": "The original proposal thread should be reviewed for consistency notes.",
                },
                {
                    "target_type": "chapter",
                    "target_id": "chapter-1",
                    "impact_action": "add_rationale_patch",
                    "note": "A later chapter may need a rationale patch instead of a rewrite.",
                },
            ],
        )

        post = published["post"]
        material = published["material"]
        revision = published["revision"]
        impacts = published["impacts"]
        snapshot = published["snapshot"]

        assert post["status"] == "published"
        assert post["published_material_id"] == material["material_id"]
        assert material["status"] == "active"
        assert material["active_revision_id"] == revision["revision_id"]
        assert material["current_version"] == 1
        assert revision["status"] == "active"
        assert len(impacts) == 2
        assert {impact["status"] for impact in impacts} == {"open"}

        material_snapshot = next(
            item for item in snapshot["public_materials"] if item["material_id"] == material["material_id"]
        )
        assert material_snapshot["active_revision"]["revision_id"] == revision["revision_id"]
        assert material_snapshot["impact_count"] == 2
        assert material_snapshot["open_impact_count"] == 2

        linked_item = next(
            item
            for item in snapshot["acceptance_items_by_room"]["stage1_world"]
            if item["item_id"] == post["acceptance_item_id"]
        )
        assert linked_item["status"] == "completed"


def test_resolving_material_impact_updates_material_snapshot(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        published = create_published_channel_post_for_test(
            client,
            project_id,
            title="Resolve one impact",
            impacts=[
                {
                    "target_type": "artifact",
                    "target_id": "artifact-1",
                    "impact_action": "rewrite_target",
                    "note": "This artifact needs a rewrite once the rule is live.",
                }
            ],
        )
        material_id = published["material"]["material_id"]
        impact_id = published["impacts"][0]["impact_id"]

        resolved = client.post(
            f"/api/projects/{project_id}/public-materials/{material_id}/impacts/{impact_id}/resolve",
            json={"resolution_note": "The dependent artifact has already been updated."},
        )
        assert resolved.status_code == 200
        payload = resolved.json()
        assert payload["impact"]["status"] == "resolved"
        assert payload["impact"]["resolved_at"]

        material_snapshot = next(
            item for item in payload["snapshot"]["public_materials"] if item["material_id"] == material_id
        )
        resolved_impact = next(item for item in material_snapshot["impacts"] if item["impact_id"] == impact_id)
        assert resolved_impact["status"] == "resolved"
        assert material_snapshot["open_impact_count"] == 0


def test_channel_post_objection_publish_supersedes_previous_revision(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        initial = create_published_channel_post_for_test(
            client,
            project_id,
            title="Old Rule",
            material_title="Imperial Gate Rule",
            material_content="Only the emperor can activate the gate network.",
        )
        original_post_id = initial["post"]["post_id"]
        material_id = initial["material"]["material_id"]
        original_revision_id = initial["revision"]["revision_id"]

        objection = client.post(
            f"/api/projects/{project_id}/channel-posts/{original_post_id}/objections",
            json={
                "proposer_name": "user",
                "motivation": "The empress should also be able to activate the gate network.",
                "impact_scope": "canon, chapter-1",
                "alternatives": "Keep the emperor-only version.",
                "risks": "This changes the power balance of the opening chapters.",
                "existing_coverage": "Already hinted at in the opening outline.",
            },
        )
        assert objection.status_code == 200
        objection_post = objection.json()["post"]
        objection_snapshot = objection.json()["snapshot"]

        original_post_snapshot = next(
            item
            for item in objection_snapshot["channel_posts_by_room"]["stage1_world"]
            if item["post_id"] == original_post_id
        )
        disputed_material = next(
            item for item in objection_snapshot["public_materials"] if item["material_id"] == material_id
        )
        assert objection_post["relation_type"] == "objection"
        assert objection_post["parent_post_id"] == original_post_id
        assert objection_post["source_material_id"] == material_id
        assert original_post_snapshot["status"] == "disputed"
        assert disputed_material["status"] == "disputed"
        assert disputed_material["active_revision"]["status"] == "disputed"

        request_channel_post_review_for_test(client, project_id, objection_post["post_id"])
        mark_channel_post_review_passed(
            client,
            objection_post["post_id"],
            summary="The objection is valid and should replace the previous material version.",
            content="Only the emperor and the empress can activate the gate network.",
        )
        updated = publish_channel_post_for_test(
            client,
            project_id,
            objection_post["post_id"],
            material_title="Imperial Gate Rule",
            material_content="Only the emperor and the empress can activate the gate network.",
        )

        assert updated["material"]["material_id"] == material_id
        assert updated["material"]["current_version"] == 2
        assert updated["revision"]["version"] == 2
        assert updated["revision"]["status"] == "active"

        material_snapshot = next(
            item for item in updated["snapshot"]["public_materials"] if item["material_id"] == material_id
        )
        revision_statuses = {item["revision_id"]: item["status"] for item in material_snapshot["revisions"]}
        assert revision_statuses[original_revision_id] == "superseded"
        assert revision_statuses[updated["revision"]["revision_id"]] == "active"


def test_closing_objection_restores_original_material_and_archives_objection_review_item(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        initial = create_published_channel_post_for_test(
            client,
            project_id,
            title="Closeable Rule",
            material_title="Closeable Rule",
            material_content="Only the emperor can activate the gate network.",
        )
        original_post_id = initial["post"]["post_id"]
        material_id = initial["material"]["material_id"]
        active_revision_id = initial["revision"]["revision_id"]

        objection = client.post(
            f"/api/projects/{project_id}/channel-posts/{original_post_id}/objections",
            json={
                "proposer_name": "user",
                "motivation": "The objection turns out to be a local misunderstanding.",
            },
        )
        assert objection.status_code == 200
        objection_post_id = objection.json()["post"]["post_id"]

        review_requested = request_channel_post_review_for_test(client, project_id, objection_post_id)
        objection_item_id = review_requested["post"]["acceptance_item_id"]
        assert objection_item_id

        closed = client.post(
            f"/api/projects/{project_id}/channel-posts/{objection_post_id}/close",
            json={"resolution_note": "The original material is still correct after discussion."},
        )
        assert closed.status_code == 200
        payload = closed.json()

        assert payload["post"]["status"] == "closed"
        assert payload["original_post"]["post_id"] == original_post_id
        assert payload["original_post"]["status"] == "published"
        assert payload["material"]["material_id"] == material_id
        assert payload["material"]["status"] == "active"
        assert payload["active_revision"]["revision_id"] == active_revision_id
        assert payload["active_revision"]["status"] == "active"

        current_post = payload["snapshot"]["current_post"]
        assert current_post["post_id"] == objection_post_id
        assert current_post["status"] == "closed"
        restored_material = next(
            item for item in payload["snapshot"]["public_materials"] if item["material_id"] == material_id
        )
        assert restored_material["status"] == "active"
        assert restored_material["active_revision"]["status"] == "active"

        objection_item = next(
            item
            for item in payload["snapshot"]["acceptance_items_by_room"]["stage1_world"]
            if item["item_id"] == objection_item_id
        )
        assert objection_item["status"] == "archived"


def test_health_is_error_without_runtime_provider_config(tmp_path: Path):
    app = create_app(AppConfig.from_data_dir(tmp_path / "agentworld-data"))
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["status"] == "error"
        assert health["config_valid"] is False
        assert health["provider"] == "openai"
        assert health["model"] is None
        assert "API_KEY" in (health["error"] or "")


def test_live_only_api_endpoints_work_with_fake_llm_factory(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["status"] == "ok"
        assert health["config_valid"] is True
        assert health["provider"] == "openai"
        assert health["model"] == "test-openai-compatible"

        root_response = client.get("/")
        assert root_response.status_code == 200
        assert "AgentWorld Studio" in root_response.text

        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        assert snapshot["provider"] == "openai"
        assert snapshot["model"] == "test-openai-compatible"
        assert snapshot["current_room"]["stage"] == "stage1_world"

        chat_response = client.post(
            f"/api/projects/{project_id}/chat",
            json={"message": "请给我当前阶段的推进建议。", "chain_id": chain_id},
        )
        assert chat_response.status_code == 200
        chat_payload = chat_response.json()
        assert chat_payload["reply"]
        assert chat_payload["snapshot"]["project"]["project_id"] == project_id

        projects_response = client.get("/api/projects")
        assert projects_response.status_code == 200
        assert len(projects_response.json()["projects"]) == 1

        reload_response = client.post("/api/runtime/reload", json={})
        assert reload_response.status_code == 200
        assert reload_response.json()["status"] == "ok"


def test_request_acceptance_review_endpoint_runs_reviewer_and_updates_item(tmp_path: Path):
    app = build_acceptance_review_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        item_id = prepare_stage1_result_without_review(client, project_id)

        response = client.post(
            f"/api/projects/{project_id}/acceptance-items/{item_id}/review-request",
            json={"note": "请给出一次正式复核。"},
        )
        assert response.status_code == 200
        payload = response.json()
        reviewed_item = next(
            item for item in payload["snapshot"]["acceptance_items_by_room"]["stage1_world"] if item["item_id"] == item_id
        )
        assert payload["reply"]
        assert reviewed_item["latest_result"]["review_passed"] is True
        assert reviewed_item["latest_result"]["review_score"] == 88

        studio = client.app.state.studio
        thread = studio.backend.services.room_thread_service.get_by_stage(project_id, "stage1_world")
        assert thread is not None
        session = studio._get_or_create_session(project_id)
        reviewer_packets = [
            packet
            for packet in get_chain_packets(session.runtime.workspace, thread.current_chain_id)
            if str(packet.sender_id).startswith("acceptance_reviewer_agent")
        ]
        assert reviewer_packets


def test_update_review_policy_endpoint_returns_snapshot_with_review_policy(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        response = client.post(
            f"/api/projects/{project_id}/review-policy",
            json={"granularity": "per_item", "trigger": "auto"},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["review_policy"] == {"granularity": "per_item", "trigger": "auto"}
        assert payload["snapshot"]["workflow"]["review_policy"] == {"granularity": "per_item", "trigger": "auto"}


def test_update_review_policy_endpoint_accepts_per_room(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        response = client.post(
            f"/api/projects/{project_id}/review-policy",
            json={"granularity": "per_room", "trigger": "manual"},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["review_policy"] == {"granularity": "per_room", "trigger": "manual"}
        assert payload["snapshot"]["workflow"]["review_policy"] == {"granularity": "per_room", "trigger": "manual"}


def test_request_room_stage_review_endpoint_runs_reviewer_and_updates_room_review(tmp_path: Path):
    app = build_room_stage_review_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        policy_response = client.post(
            f"/api/projects/{project_id}/review-policy",
            json={"granularity": "per_room", "trigger": "manual"},
        )
        assert policy_response.status_code == 200

        completed_item_ids = prepare_stage1_room_completed_without_item_review(client, project_id)
        assert completed_item_ids

        response = client.post(
            f"/api/projects/{project_id}/rooms/stage1_world/review-request",
            json={"note": "请复核当前频道是否可以交接。"},
        )
        assert response.status_code == 200
        payload = response.json()
        review = payload["snapshot"]["workflow"]["room_stage_reviews"]["stage1_world"]
        assert payload["reply"]
        assert review["review_passed"] is True
        assert review["review_score"] == 91
        assert review["review_source"] == "acceptance_reviewer_agent"
        assert review["is_current"] is True
        assert review["basis"]["reviewable"] is True

        studio = client.app.state.studio
        thread = studio.backend.services.room_thread_service.get_by_stage(project_id, "stage1_world")
        assert thread is not None
        session = studio._get_or_create_session(project_id)
        reviewer_packets = [
            packet
            for packet in get_chain_packets(session.runtime.workspace, thread.current_chain_id)
            if str(packet.sender_id).startswith("acceptance_reviewer_agent")
        ]
        assert reviewer_packets


def test_chat_mention_routes_to_acceptance_reviewer_agent(tmp_path: Path):
    app = build_acceptance_review_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        item_id = prepare_stage1_result_without_review(client, project_id)

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "@复核 请复核当前阶段结果。",
                "chain_id": snapshot["chain_id"],
                "room_stage": "stage1_world",
                "acceptance_item_id": item_id,
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert "复核" in payload["reply"]
        reviewed_item = next(
            item for item in payload["snapshot"]["acceptance_items_by_room"]["stage1_world"] if item["item_id"] == item_id
        )
        assert reviewed_item["latest_result"]["review_passed"] is True


def test_auto_per_item_review_runs_after_owner_saves_result(tmp_path: Path):
    app = build_acceptance_review_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        item_id = snapshot["acceptance_summary_by_room"]["stage1_world"]["current_item_id"]
        assert item_id

        policy_response = client.post(
            f"/api/projects/{project_id}/review-policy",
            json={"granularity": "per_item", "trigger": "auto"},
        )
        assert policy_response.status_code == 200

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "请先产出这一阶段的正式结果。",
                "chain_id": snapshot["chain_id"],
                "room_stage": "stage1_world",
                "acceptance_item_id": item_id,
            },
        )
        assert response.status_code == 200
        payload = response.json()
        reviewed_item = next(
            item for item in payload["snapshot"]["acceptance_items_by_room"]["stage1_world"] if item["item_id"] == item_id
        )
        assert reviewed_item["status"] == "review_pending"
        assert reviewed_item["latest_result"]["review_passed"] is True
        assert reviewed_item["latest_result"]["review_score"] == 88


def test_manual_review_policy_does_not_auto_review_after_owner_saves_result(tmp_path: Path):
    app = build_acceptance_review_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        item_id = snapshot["acceptance_summary_by_room"]["stage1_world"]["current_item_id"]
        assert item_id

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "请先产出这一阶段的正式结果。",
                "chain_id": snapshot["chain_id"],
                "room_stage": "stage1_world",
                "acceptance_item_id": item_id,
            },
        )
        assert response.status_code == 200
        payload = response.json()
        reviewed_item = next(
            item for item in payload["snapshot"]["acceptance_items_by_room"]["stage1_world"] if item["item_id"] == item_id
        )
        assert reviewed_item["status"] == "review_pending"
        assert reviewed_item["latest_result"]["review_passed"] is None


def test_complete_acceptance_item_allows_completion_under_per_room_policy_without_item_review(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        policy_response = client.post(
            f"/api/projects/{project_id}/review-policy",
            json={"granularity": "per_room", "trigger": "manual"},
        )
        assert policy_response.status_code == 200

        item_id = prepare_stage1_result_without_review(client, project_id)
        processor = session.runtime.workspace.get_processor("complete_acceptance_item")
        assert processor is not None

        response = processor.core_process(
            InfoPacket(
                id="complete-per-room-item",
                sender_id="world_spirit_agent_runtimeid",
                parent_id="complete-per-room-item-parent",
                chain_id=snapshot["chain_id"],
                content={"item_id": item_id},
                type=PacketType.CALL,
                timestamp=datetime.now(),
                _metadata={"acceptance_item_id": item_id},
            )
        )

        assert response.content["status"] == "completed"
        item = studio.backend.services.acceptance_checklist_service.get_item(item_id)
        assert item is not None
        assert item.status == "completed"


def test_advance_story_stage_uses_room_review_under_per_room_policy(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        policy_response = client.post(
            f"/api/projects/{project_id}/review-policy",
            json={"granularity": "per_room", "trigger": "manual"},
        )
        assert policy_response.status_code == 200

        completed_item_ids = prepare_stage1_room_completed_without_item_review(client, project_id)
        assert completed_item_ids

        review_processor = session.runtime.workspace.get_processor("review_room_stage")
        assert review_processor is not None
        review_response = review_processor.core_process(
            InfoPacket(
                id="stage1-room-review",
                sender_id="acceptance_reviewer_agent_runtimeid",
                parent_id="stage1-room-review-parent",
                chain_id=snapshot["chain_id"],
                content={
                    "room_stage": "stage1_world",
                    "review_score": 87,
                    "review_passed": True,
                    "review_reason": "当前频道已经完整收口，可以交接。",
                    "review_gaps": [],
                },
                type=PacketType.CALL,
                timestamp=datetime.now(),
            )
        )
        assert review_response.content["review_passed"] is True

        advance_processor = session.runtime.workspace.get_processor("advance_story_stage")
        assert advance_processor is not None
        advance_response = advance_processor.core_process(
            InfoPacket(
                id="advance-stage-with-room-review",
                sender_id="world_spirit_agent_runtimeid",
                parent_id="advance-stage-with-room-review-parent",
                chain_id=snapshot["chain_id"],
                content={
                    "current_stage": "stage1_world",
                    "target_stage": "stage2_outline",
                    "reason": "推进到大纲频道。",
                    "quality_score": 0,
                    "quality_reason": "per_room 下应忽略这里的 owner 评分",
                },
                type=PacketType.CALL,
                timestamp=datetime.now(),
            )
        )

        assert advance_response.content["allowed"] is True
        assert advance_response.content["to_stage"] == "stage2_outline"
        assert advance_response.content["review_policy"] == {"granularity": "per_room", "trigger": "manual"}
        assert advance_response.content["review_score"] == 87
        assert advance_response.content["review_passed"] is True
        assert advance_response.content["review_source"] == "acceptance_reviewer_agent"
        assert advance_response.content["quality_score"] == 87
        assert advance_response.content["quality_reason"] == "当前频道已经完整收口，可以交接。"


def test_cancel_confirmed_canon_entry_updates_snapshot(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio

        entry = studio.backend.services.canon_service.publish_entry(
            project_id=project_id,
            category="world",
            title="第一条设定",
            content="世界观的基础规则。",
        )
        studio.backend.services.canon_service.approve_all(project_id)

        response = client.post(f"/api/projects/{project_id}/canon/{entry.canon_id}/cancel")
        assert response.status_code == 200
        payload = response.json()
        assert payload["canon_entry"]["status"] == "proposed"
        assert payload["snapshot"]["workflow"]["approved_canon"] == 0
        assert payload["snapshot"]["workflow"]["proposed_canon"] == 1


def test_acceptance_item_crud_and_reorder(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        created = client.post(
            f"/api/projects/{project_id}/acceptance-items",
            json={
                "room_stage": "stage1_world",
                "title": "补充世界观冲突主线",
                "supplemental_content": "需要明确主角与核心势力的冲突来源。",
                "expected_result": "输出可落地的大纲级冲突说明。",
                "discussion_direction": "先明确冲突双方，再明确代价。",
                "acceptance_criteria": ["必须点明双方目标", "必须说明失败代价"],
            },
        )
        assert created.status_code == 200
        snapshot = created.json()["snapshot"]
        custom_items = [
            item
            for item in snapshot["acceptance_items_by_room"]["stage1_world"]
            if item["source_type"] == "custom"
        ]
        assert len(custom_items) == 1
        first_item = custom_items[0]
        assert first_item["title"] == "补充世界观冲突主线"
        assert first_item["expected_result"] == "输出可落地的大纲级冲突说明。"

        updated = client.patch(
            f"/api/projects/{project_id}/acceptance-items/{first_item['item_id']}",
            json={
                "title": "补充世界观冲突主线（更新）",
                "discussion_direction": "先明确冲突双方，再确认冲突升级节点。",
            },
        )
        assert updated.status_code == 200
        snapshot = updated.json()["snapshot"]
        updated_item = next(
            item
            for item in snapshot["acceptance_items_by_room"]["stage1_world"]
            if item["item_id"] == first_item["item_id"]
        )
        assert updated_item["title"] == "补充世界观冲突主线（更新）"
        assert "冲突升级节点" in updated_item["discussion_direction"]

        second_created = client.post(
            f"/api/projects/{project_id}/acceptance-items",
            json={
                "room_stage": "stage1_world",
                "title": "补充世界规则边界",
                "acceptance_criteria": ["必须说明至少一条不可突破规则"],
            },
        )
        assert second_created.status_code == 200
        snapshot = second_created.json()["snapshot"]
        pending_custom_ids = [
            item["item_id"]
            for item in snapshot["acceptance_items_by_room"]["stage1_world"]
            if item["source_type"] == "custom" and item["status"] == "pending"
        ]
        assert len(pending_custom_ids) == 2

        reordered = client.post(
            f"/api/projects/{project_id}/acceptance-items/reorder",
            json={
                "room_stage": "stage1_world",
                "item_ids": list(reversed(pending_custom_ids)),
            },
        )
        assert reordered.status_code == 200
        snapshot = reordered.json()["snapshot"]
        reordered_pending_custom_ids = [
            item["item_id"]
            for item in snapshot["acceptance_items_by_room"]["stage1_world"]
            if item["source_type"] == "custom" and item["status"] == "pending"
        ]
        assert reordered_pending_custom_ids[:2] == list(reversed(pending_custom_ids))

        deleted = client.delete(f"/api/projects/{project_id}/acceptance-items/{first_item['item_id']}")
        assert deleted.status_code == 200
        snapshot = deleted.json()["snapshot"]
        remaining_custom_ids = {
            item["item_id"]
            for item in snapshot["acceptance_items_by_room"]["stage1_world"]
            if item["source_type"] == "custom"
        }
        assert first_item["item_id"] not in remaining_custom_ids


def test_room_reorder_persists_in_snapshot(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        created = client.post(
            f"/api/projects/{project_id}/rooms",
            json={
                "title": "资料频道",
                "description": "专门整理史料、设定补充和参考信息。",
            },
        )
        assert created.status_code == 200
        snapshot = created.json()["snapshot"]
        custom_room = next(room for room in snapshot["rooms"] if room["stage"].startswith("custom_"))
        reordered_room_ids = [custom_room["room_id"]] + [
            room["room_id"] for room in snapshot["rooms"] if room["room_id"] != custom_room["room_id"]
        ]

        reordered = client.post(
            f"/api/projects/{project_id}/rooms/reorder",
            json={"room_ids": reordered_room_ids},
        )
        assert reordered.status_code == 200
        snapshot = reordered.json()["snapshot"]
        assert snapshot["rooms"][0]["room_id"] == custom_room["room_id"]
        assert snapshot["project_acceptance_summary"]["room_order"][0] == custom_room["stage"]

        refreshed = client.get(f"/api/projects/{project_id}")
        assert refreshed.status_code == 200
        refreshed_snapshot = refreshed.json()["snapshot"]
        assert refreshed_snapshot["rooms"][0]["room_id"] == custom_room["room_id"]
        assert refreshed_snapshot["project_acceptance_summary"]["room_order"][0] == custom_room["stage"]


def test_auto_run_job_is_persisted_and_pollable(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        created = client.post(
            f"/api/projects/{project_id}/auto-run-jobs",
            json={"max_steps": 2, "stop_stage": "ready_for_outline", "timeout": 30},
        )
        assert created.status_code == 200
        job = created.json()
        assert job["status"] in {"running", "completed"}

        for _ in range(60):
            polled = client.get(f"/api/auto-run-jobs/{job['job_id']}")
            assert polled.status_code == 200
            job = polled.json()
            if job["status"] in {"completed", "failed"}:
                break
            time.sleep(0.05)

        assert job["status"] == "completed"
        assert isinstance(job["steps"], list)
        assert "snapshot" in job
        assert job["snapshot"]["project"]["project_id"] == project_id
        assert "metrics" in job["payload"]
        assert job["payload"]["metrics"]["steps_total"] == len(job["steps"])
        assert len({step["step_id"] for step in job["steps"]}) == len(job["steps"])
        for step in job["steps"]:
            assert step["stage_before"]
            assert step["stage_after"]
            assert step["duration_ms"] >= 0
            assert step["instruction_source"] in {"proxy", "fallback"}


def test_auto_run_uses_user_proxy_agent_for_instruction(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        response = client.post(
            f"/api/projects/{project_id}/auto-run",
            json={"max_steps": 1, "stop_stage": "ready_for_outline", "timeout": 30},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["steps"], "auto-run should produce at least one step"

        instruction = payload["steps"][0]["instruction"]
        assert isinstance(instruction, str) and instruction.strip()
        assert "user_proxy_agent" in instruction
        assert payload["steps"][0]["step_id"]


def test_auto_run_ignores_blank_history_messages(tmp_path: Path):
    app = build_non_empty_history_guard_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        session.runtime.workspace.info_manager.save(
            InfoPacket(
                id="blank-history-message",
                sender_id="user",
                parent_id=None,
                chain_id=chain_id,
                content="   ",
                type=PacketType.NORMAL,
                timestamp=datetime.now(),
            )
        )

        response = client.post(
            f"/api/projects/{project_id}/auto-run",
            json={"max_steps": 1, "stop_stage": "ready_for_outline", "timeout": 30},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["steps"], "auto-run should still succeed when history contains blank packets"


def test_auto_run_ignores_stale_error_packets_in_chain(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        session.runtime.workspace.info_manager.save(
            InfoPacket(
                id="stale-error-packet",
                sender_id="user_proxy_agent_old_runtime",
                parent_id="older-request-packet",
                chain_id=chain_id,
                content={"error": "old failure", "original_id": "older-request-packet"},
                type=PacketType.ERROR,
                timestamp=datetime.now(),
            )
        )

        response = client.post(
            f"/api/projects/{project_id}/auto-run",
            json={"max_steps": 1, "stop_stage": "ready_for_outline", "timeout": 30},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["steps"], "auto-run should ignore stale error packets and continue"


def test_autopilot_instruction_prefers_workflow_target_room_over_first_pending_room(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio

        prepare_project_for_ready_for_chapter(client, project_id)

        workflow = studio._workflow(project_id)
        acceptance_state = studio.backend.services.build_acceptance_snapshot(project_id)
        target_item_id = acceptance_state["summary_by_room"]["stage3_director"]["current_item_id"]
        target_item = next(
            item for item in acceptance_state["items_by_room"]["stage3_director"] if item["item_id"] == target_item_id
        )

        assert workflow.stage == "ready_for_chapter"
        assert acceptance_state["project_summary"]["current_room_stage"] == "stage1_world"

        room_stage, acceptance_item_id, instruction = studio._build_autopilot_instruction_v3(project_id, workflow)

        assert room_stage == "stage3_director"
        assert acceptance_item_id == target_item_id
        assert target_item["title"] in instruction


def test_auto_run_targets_workflow_room_stage_when_upstream_acceptance_is_pending(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio

        prepare_project_for_ready_for_chapter(client, project_id)
        acceptance_state = studio.backend.services.build_acceptance_snapshot(project_id)
        target_item_id = acceptance_state["summary_by_room"]["stage3_director"]["current_item_id"]

        response = client.post(
            f"/api/projects/{project_id}/auto-run",
            json={"max_steps": 1, "stop_stage": "draft_available", "timeout": 30},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["steps"], "auto-run should still produce a stage-targeted step"

        step = payload["steps"][0]
        assert step["room_stage"] == "stage3_director"
        assert step["owner_agent"] == "director_agent"
        assert step["acceptance_item_id"] == target_item_id
        assert payload["snapshot"]["current_room"]["stage"] == "stage3_director"


def test_auto_run_job_pause_endpoint_returns_job_state(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        created = client.post(
            f"/api/projects/{project_id}/auto-run-jobs",
            json={"max_steps": 6, "stop_stage": "draft_available", "timeout": 60},
        )
        assert created.status_code == 200
        job = created.json()

        paused = client.post(f"/api/auto-run-jobs/{job['job_id']}/pause")
        assert paused.status_code == 200
        payload = paused.json()
        assert payload["job_id"] == job["job_id"]
        assert payload["status"] in {"running", "paused", "completed", "failed"}
        assert payload.get("payload", {}).get("pause_requested") in {True, False, None}

        for _ in range(80):
            polled = client.get(f"/api/auto-run-jobs/{job['job_id']}")
            assert polled.status_code == 200
            payload = polled.json()
            if payload["status"] in {"paused", "completed", "failed"}:
                break
            time.sleep(0.05)


def test_snapshot_workflow_includes_stage_and_chapter_gates(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        workflow = snapshot["workflow"]

        assert workflow["next_chapter_number"] == 1
        assert set(workflow["stage_gate"]) >= {"allowed", "rules_passed", "quality_passed", "threshold", "checks", "missing_items"}
        assert set(workflow["chapter_gate"]) >= {"allowed", "required", "missing", "target_chapter_number", "fallback_used"}
        assert workflow["chapter_gate"]["target_chapter_number"] == 1


def test_snapshot_includes_room_specific_workflows(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        services = studio.backend.services

        services.canon_service.publish_entry(
            project_id=project_id,
            category="world",
            title="已确认世界设定",
            content="世界规则已经确认。",
        )
        services.canon_service.approve_all(project_id)
        services.artifact_service.save_artifact(
            project_id=project_id,
            kind="outline",
            title="故事大纲",
            content="题材 世界 主角 剧情 " + ("设定" * 600),
            source_chain_id=None,
            created_by="test",
            room_stage="stage1_world",
        )

        workflow = studio._workflow(project_id)
        services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage="stage2_outline",
            metadata={
                "room_stage_reviews": {
                    "stage1_world": {
                        "quality_score": 85,
                        "quality_reason": "大纲已通过频道检查。",
                    }
                }
            },
        )

        latest_snapshot = studio.get_snapshot(project_id, room_stage="stage2_outline")
        room_workflows = latest_snapshot["room_workflows"]

        assert room_workflows["stage1_world"]["stage_gate"]["checks"][0]["key"].startswith("outline.")
        assert room_workflows["stage2_outline"]["stage_gate"]["checks"][0]["key"].startswith("chapter_plan.")
        assert room_workflows["stage3_director"]["stage_gate"]["checks"][0]["key"].startswith("director_notes.")
        assert latest_snapshot["workflow"]["room_gate_summary"]["completed"] == 1
        assert latest_snapshot["workflow"]["room_gate_summary"]["pending_stages"] == [
            "stage2_outline",
            "stage3_director",
        ]


def test_compute_workflow_does_not_auto_advance_past_incomplete_room(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        services = studio.backend.services

        prepare_project_for_ready_for_chapter(client, project_id)
        custom_item = services.acceptance_checklist_service.create_custom_item(
            project_id=project_id,
            room_stage="stage1_world",
            title="需要先回应上游设定追问",
            supplemental_content="用户刚补充了新的设定质疑。",
            expected_result="先给出回应，再决定是否推进。",
            discussion_direction="继续留在 stage1_world 收口这一轮讨论。",
            acceptance_criteria=["回应用户补充，并形成新的阶段结论。"],
        )
        outline = services.artifact_service.load_latest_artifact(project_id, "outline")
        assert outline is not None
        services.acceptance_checklist_service.save_result(
            item_id=custom_item.item_id,
            result_type="outline_note",
            title=custom_item.title,
            summary="已形成一版回应草稿，等待本轮复核。",
            content="已形成一版回应草稿，等待本轮复核。",
            linked_artifact_id=outline.artifact_id,
        )
        services.acceptance_checklist_service.review_result(
            custom_item.item_id,
            review_score=82,
            review_passed=True,
            review_reason="结果可复核，但当前房间还需要先完成这条收口。",
            review_gaps=[],
        )

        workflow = services.compute_workflow(project_id)
        persisted = services.workflow_state_service.get(project_id)
        latest_snapshot = studio.get_snapshot(project_id)

        assert workflow.stage == "ready_for_chapter"
        assert persisted is not None
        assert persisted.active_room_stage == "stage1_world"
        assert latest_snapshot["workflow"]["stage"] == "ready_for_chapter"
        assert latest_snapshot["current_room"]["stage"] == "stage1_world"
        assert latest_snapshot["acceptance_summary_by_room"]["stage1_world"]["is_completed"] is False


def test_advance_story_stage_requires_current_acceptance_item_to_be_completed(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        item_id = prepare_stage1_review_pending(client, project_id)

        processor = session.runtime.workspace.get_processor("advance_story_stage")
        assert processor is not None

        blocked_response = processor.core_process(
            InfoPacket(
                id="advance-stage-blocked",
                sender_id="world_spirit_agent_runtimeid",
                parent_id="advance-stage-blocked-parent",
                chain_id=snapshot["chain_id"],
                content={
                    "current_stage": "stage1_world",
                    "target_stage": "stage2_outline",
                    "reason": "阶段一可交付。",
                    "quality_score": 82,
                    "quality_reason": "结构与质量已达阈值。",
                },
                type=PacketType.CALL,
                timestamp=datetime.now(),
                _metadata={"acceptance_item_id": item_id},
            )
        )

        assert blocked_response.content["allowed"] is False
        acceptance_check = next(
            check for check in blocked_response.content["checks"] if check["key"] == "acceptance.current_item_completed"
        )
        assert acceptance_check["passed"] is False

        outline = studio.backend.services.artifact_service.load_latest_artifact(project_id, "outline")
        assert outline is not None
        for item in studio.backend.services.acceptance_checklist_service.list_items_by_room(
            project_id,
            "stage1_world",
            include_archived=False,
        ):
            if item.status in {"completed", "archived"}:
                continue
            if not item.latest_result_id:
                studio.backend.services.acceptance_checklist_service.save_result(
                    item_id=item.item_id,
                    result_type="outline",
                    title=item.title,
                    summary="阶段一结果已补齐。",
                    content="阶段一结果已补齐。",
                    linked_artifact_id=outline.artifact_id,
                )
            latest_result = studio.backend.services.acceptance_checklist_service.list_results(item.item_id)[0]
            if latest_result.review_passed is not True:
                studio.backend.services.acceptance_checklist_service.review_result(
                    item.item_id,
                    review_score=82,
                    review_passed=True,
                    review_reason="结构与质量已达阈值。",
                    review_gaps=[],
                )
            studio.backend.services.acceptance_checklist_service.complete_item(item.item_id)

        allowed_response = processor.core_process(
            InfoPacket(
                id="advance-stage-allowed",
                sender_id="world_spirit_agent_runtimeid",
                parent_id="advance-stage-allowed-parent",
                chain_id=snapshot["chain_id"],
                content={
                    "current_stage": "stage1_world",
                    "target_stage": "stage2_outline",
                    "reason": "阶段一可交付。",
                    "quality_score": 82,
                    "quality_reason": "结构与质量已达阈值。",
                },
                type=PacketType.CALL,
                timestamp=datetime.now(),
                _metadata={"acceptance_item_id": item_id},
            )
        )

        assert allowed_response.content["allowed"] is True
        assert allowed_response.content["to_stage"] == "stage2_outline"


def test_next_chapter_requires_all_room_checklists_to_pass(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        services = studio.backend.services

        services.canon_service.publish_entry(
            project_id=project_id,
            category="world",
            title="已确认世界设定",
            content="世界规则已经确认。",
        )
        services.canon_service.approve_all(project_id)
        services.artifact_service.save_artifact(
            project_id=project_id,
            kind="outline",
            title="故事大纲",
            content="题材 世界 主角 剧情 " + ("设定" * 600),
            source_chain_id=None,
            created_by="test",
            room_stage="stage1_world",
        )
        services.artifact_service.save_artifact(
            project_id=project_id,
            kind="chapter_plan",
            title="第一章计划",
            content="章节目标 冲突 结果 " + ("计划" * 320),
            source_chain_id=None,
            created_by="test",
            room_stage="stage2_outline",
        )
        services.artifact_service.save_artifact(
            project_id=project_id,
            kind="director_notes",
            title="第一章导演笔记",
            content="场景 角色 重点 " + ("笔记" * 220),
            source_chain_id=None,
            created_by="test",
            room_stage="stage3_director",
        )

        workflow = studio._workflow(project_id)
        services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage="stage3_director",
            metadata={
                "room_stage_reviews": {
                    "stage1_world": {
                        "quality_score": 88,
                        "quality_reason": "大纲频道已通过。",
                    },
                    "stage2_outline": {
                        "quality_score": 82,
                        "quality_reason": "细纲频道已通过。",
                    },
                }
            },
        )

        response = client.post(f"/api/projects/{project_id}/next-chapter")
        assert response.status_code == 200
        payload = response.json()

        assert "推进清单" in payload["reply"]
        assert payload["room_gate_summary"]["pending_stages"] == ["stage3_director"]
        assert payload["snapshot"]["current_room"]["stage"] == "stage3_director"
        assert payload["snapshot"]["workflow"]["can_generate_chapter"] is False


def test_next_chapter_endpoint_returns_gate_reason_when_outline_missing(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        response = client.post(f"/api/projects/{project_id}/next-chapter")
        assert response.status_code == 200
        payload = response.json()
        assert "reply" in payload
        assert "outline" in payload["reply"]
        assert payload["chapter_gate"]["missing"][0] == "outline"
        assert payload["snapshot"]["workflow"]["chapter_gate"]["missing"][0] == "outline"


def test_novelize_chapter_endpoint_saves_script_and_novel_draft(tmp_path: Path):
    app = build_novelize_chapter_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        services = studio.backend.services

        draft = services.artifact_service.save_artifact(
            project_id=project_id,
            kind="chapter_draft",
            title="第一章旧稿",
            content="场景：书院门口\n项羽：先生，你真能改命吗？",
            source_chain_id=None,
            created_by="chapter_writer_agent",
            chapter_number=1,
            volume_number=1,
            room_stage="stage3_director",
        )
        chapter = services.chapter_sequence_service.record_artifact(
            project_id,
            draft,
            chapter_number=1,
            chapter_title="第一章 霸王问策",
            volume_number=1,
        )
        assert chapter is not None

        response = client.post(f"/api/projects/{project_id}/chapters/{chapter.chapter_id}/novelize")
        assert response.status_code == 200
        payload = response.json()

        current_chapter = next(item for item in payload["snapshot"]["chapters"] if item["chapter_id"] == chapter.chapter_id)
        script_artifacts = [
            item
            for item in payload["snapshot"]["artifacts"]
            if item["kind"] == "chapter_script" and item["chapter_number"] == 1
        ]
        draft_artifacts = [
            item
            for item in payload["snapshot"]["artifacts"]
            if item["kind"] == "chapter_draft" and item["chapter_number"] == 1
        ]

        assert len(script_artifacts) == 1
        assert len(draft_artifacts) == 2
        assert current_chapter["metadata"]["script_artifact_id"] == script_artifacts[0]["artifact_id"]
        assert draft_artifacts[-1]["version"] == 2
        assert "晨雾还未散尽" in draft_artifacts[-1]["content"]


def test_novelize_chapter_endpoint_accepts_legacy_draft_without_volume_number(tmp_path: Path):
    app = build_novelize_chapter_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        services = studio.backend.services

        legacy_draft = services.artifact_service.save_artifact(
            project_id=project_id,
            kind="chapter_draft",
            title="legacy draft",
            content="[11:00 lab]\n\"We are back underground.\"",
            source_chain_id=None,
            created_by="chapter_writer_agent",
            chapter_number=1,
            volume_number=None,
            room_stage="stage3_director",
        )
        chapter = services.chapter_sequence_service.record_artifact(
            project_id,
            legacy_draft,
            chapter_number=1,
            chapter_title="Legacy Chapter 1",
            volume_number=1,
        )
        assert chapter is not None
        assert chapter.volume_number == 1
        assert legacy_draft.volume_number is None

        response = client.post(f"/api/projects/{project_id}/chapters/{chapter.chapter_id}/novelize")
        assert response.status_code == 200
        payload = response.json()

        current_chapter = next(item for item in payload["snapshot"]["chapters"] if item["chapter_id"] == chapter.chapter_id)
        script_artifacts = [
            item
            for item in payload["snapshot"]["artifacts"]
            if item["kind"] == "chapter_script" and item["chapter_number"] == 1
        ]
        draft_artifacts = [
            item
            for item in payload["snapshot"]["artifacts"]
            if item["kind"] == "chapter_draft" and item["chapter_number"] == 1
        ]

        assert len(script_artifacts) == 1
        assert len(draft_artifacts) == 2
        assert current_chapter["metadata"]["script_artifact_id"] == script_artifacts[0]["artifact_id"]
        assert draft_artifacts[-1]["volume_number"] == 1


def test_save_artifact_processor_defaults_volume_number_to_one_when_omitted(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        processor = session.runtime.workspace.get_processor("save_artifact")
        assert processor is not None

        response_packet = processor.core_process(
            InfoPacket(
                id="save-artifact-default-volume",
                sender_id="chapter_writer_agent_runtimeid",
                parent_id="save-artifact-default-volume-parent",
                chain_id=snapshot["chain_id"],
                content={
                    "kind": "chapter_draft",
                    "title": "draft without volume",
                    "content": "A test draft body.",
                    "chapter_number": 1,
                    "chapter_title": "Chapter One",
                    "room_stage": "stage3_director",
                },
                type=PacketType.CALL,
                timestamp=datetime.now(),
            )
        )

        payload = response_packet.content
        assert payload["volume_number"] == 1
        assert payload["metadata"]["volume_number"] == 1
        assert payload["chapter"] is not None
        assert payload["chapter"]["volume_number"] == 1

        saved = studio.backend.services.artifact_service.load_latest_artifact(
            project_id,
            "chapter_draft",
            chapter_number=1,
            volume_number=1,
        )
        assert saved is not None
        assert saved.volume_number == 1


def test_complete_acceptance_item_requires_fresh_review_after_new_feedback(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        item_id = prepare_stage1_review_pending(client, project_id)

        review_processor = session.runtime.workspace.get_processor("review_acceptance_result")
        complete_processor = session.runtime.workspace.get_processor("complete_acceptance_item")
        assert review_processor is not None
        assert complete_processor is not None

        stale_packet = InfoPacket(
            id="complete-acceptance-stale",
            sender_id="world_spirit_agent_runtimeid",
            parent_id="complete-acceptance-stale-parent",
            chain_id=snapshot["chain_id"],
            content={"item_id": item_id},
            type=PacketType.CALL,
            timestamp=datetime.now(),
            _metadata={
                "acceptance_item_id": item_id,
                "acceptance_requires_review_refresh": True,
            },
        )

        with pytest.raises(ValueError, match="重新调用 review_acceptance_result"):
            complete_processor.core_process(stale_packet)

        review_packet = stale_packet.create_child(
            sender_id="world_spirit_agent_runtimeid",
            content={
                "item_id": item_id,
                "review_score": 84,
                "review_passed": True,
                "review_reason": "已经吸收本轮反馈并重新复核。",
                "review_gaps": [],
            },
            packet_type=PacketType.CALL,
        )
        review_response = review_processor.core_process(review_packet)
        followup_packet = review_response.create_child(
            sender_id="world_spirit_agent_runtimeid",
            content={"item_id": item_id},
            packet_type=PacketType.CALL,
        )
        completed_response = complete_processor.core_process(followup_packet)

        assert completed_response.content["status"] == "completed"
        assert completed_response.content["item_id"] == item_id


def test_room_chat_does_not_bind_current_acceptance_item_by_default(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]
        studio = client.app.state.studio

        current_item = studio.backend.services.acceptance_checklist_service.current_item_for_room(project_id, "stage1_world")
        assert current_item is not None
        starting_status = current_item.status

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "先普通讨论一下这个频道接下来该怎么推进。",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["acceptance_item_id"] is None
        user_item = next(item for item in reversed(payload["snapshot"]["conversation"]) if item["role"] == "user")
        assistant_item = next(item for item in reversed(payload["snapshot"]["conversation"]) if item["role"] == "assistant")
        assert user_item["acceptance_item_id"] is None
        assert assistant_item["acceptance_item_id"] is None

        current_item_after = studio.backend.services.acceptance_checklist_service.current_item_for_room(project_id, "stage1_world")
        assert current_item_after is not None
        assert current_item_after.item_id == current_item.item_id
        assert current_item_after.status == starting_status


def test_room_chat_can_bind_explicit_acceptance_item(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]
        studio = client.app.state.studio

        current_item = studio.backend.services.acceptance_checklist_service.current_item_for_room(project_id, "stage1_world")
        assert current_item is not None

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "请围绕当前验收项继续补齐需要交付的结果。",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
                "acceptance_item_id": current_item.item_id,
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["acceptance_item_id"] == current_item.item_id
        user_item = next(item for item in reversed(payload["snapshot"]["conversation"]) if item["role"] == "user")
        assert user_item["acceptance_item_id"] == current_item.item_id

        current_item_after = studio.backend.services.acceptance_checklist_service.current_item_for_room(project_id, "stage1_world")
        assert current_item_after is not None
        assert current_item_after.item_id == current_item.item_id
        assert current_item_after.status == "discussing"


def test_post_chat_still_uses_linked_acceptance_item_without_explicit_acceptance_id(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        created = create_channel_post_for_test(client, project_id, title="帖子链继续讨论")
        review_requested = request_channel_post_review_for_test(client, project_id, created["post"]["post_id"])
        post = review_requested["post"]
        post_snapshot = review_requested["snapshot"]
        assert post["acceptance_item_id"]

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "继续在帖子里补充这个提案的边界和风险。",
                "chain_id": post_snapshot["chain_id"],
                "room_stage": "stage1_world",
                "post_id": post["post_id"],
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["acceptance_item_id"] == post["acceptance_item_id"]
        user_item = next(item for item in reversed(payload["snapshot"]["conversation"]) if item["role"] == "user")
        assert user_item["acceptance_item_id"] == post["acceptance_item_id"]


def test_chat_stream_emits_job_update_and_complete_events(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        events: list[tuple[str, dict]] = []
        current_event = "message"

        with client.stream(
            "POST",
            f"/api/projects/{project_id}/chat-stream",
            json={"message": "请继续推进。", "chain_id": chain_id},
        ) as response:
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")

            for raw_line in response.iter_lines():
                if not raw_line:
                    continue
                line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
                if line.startswith("event:"):
                    current_event = line.split(":", 1)[1].strip()
                    continue
                if not line.startswith("data:"):
                    continue

                payload = json.loads(line.split(":", 1)[1].strip())
                events.append((current_event, payload))
                if current_event in {"complete", "error"}:
                    break

        event_names = [name for name, _ in events]
        assert "job" in event_names
        assert "update" in event_names
        assert "complete" in event_names

        complete_payload = next(payload for name, payload in events if name == "complete")
        assert "snapshot" in complete_payload
        assert complete_payload["snapshot"]["project"]["project_id"] == project_id
        assert complete_payload["snapshot"]["stream_preview"] == []


def test_chat_stream_direct_mention_to_specialist_completes_with_real_reply(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        created_agent = client.post(
            f"/api/projects/{project_id}/agents",
            json={
                "name": "trad_xuanhuan_strategist_agent",
                "label": "Trad Strategist",
                "description": "traditional strategist",
                "kind": "specialist",
            },
        )
        assert created_agent.status_code == 200
        agent_id = created_agent.json()["agent"]["agent_id"]

        invited = client.post(
            f"/api/projects/{project_id}/rooms/stage1_world/invite",
            json={"agent_id": agent_id},
        )
        assert invited.status_code == 200
        assert invited.json()["invited"] is True

        events: list[tuple[str, dict]] = []
        current_event = "message"

        with client.stream(
            "POST",
            f"/api/projects/{project_id}/chat-stream",
            json={
                "message": "@trad_xuanhuan_strategist_agent please answer directly",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        ) as response:
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")

            for raw_line in response.iter_lines():
                if not raw_line:
                    continue
                line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
                if line.startswith("event:"):
                    current_event = line.split(":", 1)[1].strip()
                    continue
                if not line.startswith("data:"):
                    continue

                payload = json.loads(line.split(":", 1)[1].strip())
                events.append((current_event, payload))
                if current_event in {"complete", "error"}:
                    break

        event_names = [name for name, _ in events]
        assert "job" in event_names
        assert "update" in event_names
        assert "complete" in event_names

        complete_payload = next(payload for name, payload in events if name == "complete")
        assistant_messages = [
            item for item in complete_payload["snapshot"]["conversation"] if item["role"] == "assistant"
        ]
        assert len(assistant_messages) == 1
        assert assistant_messages[0]["sender"].startswith("trad_xuanhuan_strategist_agent")
        assert assistant_messages[0]["content"].startswith("[trad_xuanhuan_strategist_agent]")
        assert complete_payload["snapshot"]["stream_preview"] == []


def test_chat_job_marks_running_job_failed_after_total_runtime_cap(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]
        studio = client.app.state.studio

        job = studio.backend.services.background_job_service.upsert(
            job_id="job-stuck-runtime-cap",
            project_id=project_id,
            kind="chat",
            chain_id=chain_id,
            status="running",
            payload={
                "message": "stuck job",
                "timeout": 60.0,
                "room_stage": "stage1_world",
                "post_id": None,
                "acceptance_item_id": None,
            },
            steps=[],
        )

        with studio.backend.database.lock:
            studio.backend.database.connection.execute(
                "UPDATE background_jobs SET created_at = ?, updated_at = ? WHERE job_id = ?",
                (
                    (datetime.now() - timedelta(seconds=400)).isoformat(),
                    datetime.now().isoformat(),
                    job.job_id,
                ),
            )
            studio.backend.database.connection.commit()

        response = client.get(f"/api/chat-jobs/{job.job_id}")
        assert response.status_code == 200
        payload = response.json()

        assert payload["status"] == "failed"
        assert "maximum runtime" in payload["error"]


def test_chat_preserves_visible_reply_when_followup_hits_empty_reply(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]
        studio = client.app.state.studio

        def fail_followup(**kwargs):
            raise RuntimeError("智能体返回了空回复。")

        monkeypatch.setattr(studio, "_follow_agent_mentions", fail_followup)

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "请一句话说明当前还缺什么。",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["reply"].startswith("[world_spirit_agent]")
        assert payload["snapshot"]["conversation"][-1]["role"] == "assistant"


def test_chat_stream_emits_terminal_error_when_stream_generator_crashes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]
        studio = client.app.state.studio
        now = datetime.now().isoformat()

        initial_job = {
            "job_id": "job-stream-crash",
            "project_id": project_id,
            "chain_id": chain_id,
            "status": "running",
            "payload": {"message": "hello"},
            "created_at": now,
            "updated_at": now,
        }
        preview_payload = {
            "job_id": initial_job["job_id"],
            "project_id": project_id,
            "chain_id": chain_id,
            "status": "running",
            "error": None,
            "message": "hello",
            "created_at": now,
            "updated_at": now,
            "preview": {
                "conversation": [],
                "activity": [],
                "stream_preview": [],
            },
        }
        stream_calls = {"count": 0}

        def fake_create_chat_job(**kwargs):
            return dict(initial_job)

        def fake_get_chat_job_stream_payload(job_id: str, include_snapshot: bool = False):
            stream_calls["count"] += 1
            if stream_calls["count"] == 1:
                return dict(preview_payload)
            raise RuntimeError("stream payload exploded")

        monkeypatch.setattr(studio, "create_chat_job", fake_create_chat_job)
        monkeypatch.setattr(studio, "get_chat_job_stream_payload", fake_get_chat_job_stream_payload)

        events: list[tuple[str, dict]] = []
        current_event = "message"

        with client.stream(
            "POST",
            f"/api/projects/{project_id}/chat-stream",
            json={"message": "hello", "chain_id": chain_id},
        ) as response:
            assert response.status_code == 200

            for raw_line in response.iter_lines():
                if not raw_line:
                    continue
                line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
                if line.startswith("event:"):
                    current_event = line.split(":", 1)[1].strip()
                    continue
                if not line.startswith("data:"):
                    continue
                payload = json.loads(line.split(":", 1)[1].strip())
                events.append((current_event, payload))
                if current_event == "error":
                    break

        assert [name for name, _ in events] == ["job", "error"]
        error_payload = events[-1][1]
        assert error_payload["status"] == "failed"
        assert "stream payload exploded" in error_payload["error"]


def test_chat_regenerate_stream_emits_complete_event(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        first = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "Please answer from this user step.",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert first.status_code == 200
        first_payload = first.json()
        user_packet_id = first_payload["snapshot"]["conversation"][0]["packet_id"]

        events: list[tuple[str, dict]] = []
        current_event = "message"

        with client.stream(
            "POST",
            f"/api/projects/{project_id}/chat-regenerate-stream",
            json={
                "packet_id": user_packet_id,
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        ) as response:
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")

            for raw_line in response.iter_lines():
                if not raw_line:
                    continue
                line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
                if line.startswith("event:"):
                    current_event = line.split(":", 1)[1].strip()
                    continue
                if not line.startswith("data:"):
                    continue

                payload = json.loads(line.split(":", 1)[1].strip())
                events.append((current_event, payload))
                if current_event in {"complete", "error"}:
                    break

        event_names = [name for name, _ in events]
        assert "job" in event_names
        assert "complete" in event_names

        complete_payload = next(payload for name, payload in events if name == "complete")
        assert complete_payload["snapshot"]["project"]["project_id"] == project_id
        assert complete_payload["snapshot"]["conversation"][0]["packet_id"] == user_packet_id
        assert len(complete_payload["snapshot"]["conversation"]) == 2


def test_wait_for_next_normal_packet_fails_fast_on_new_empty_reply_packet(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)
        manager = session.runtime.workspace.info_manager
        previous_count = count_normal_packets(session.runtime, chain_id, ["world_spirit_agent"])
        previous_packet_ids = {
            packet.id for packet in session.runtime.workspace.info_manager.query(chain_id=chain_id)
        }

        def emit_empty_reply():
            time.sleep(0.15)
            _save_manual_packet(
                manager,
                packet_id="empty-world-reply",
                sender_id="world_spirit_agent",
                chain_id=chain_id,
                content="",
                at=datetime.now(),
            )

        worker = threading.Thread(target=emit_empty_reply, daemon=True)
        worker.start()

        with pytest.raises(RuntimeError, match="智能体返回了空回复"):
            wait_for_next_normal_packet(
                session.runtime,
                chain_id,
                previous_count=previous_count,
                timeout=0.6,
                sender_prefixes=["world_spirit_agent"],
                existing_packet_ids=previous_packet_ids,
            )


def test_wait_for_next_normal_packet_extends_total_timeout_when_chain_is_active(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)
        manager = session.runtime.workspace.info_manager
        previous_count = count_normal_packets(session.runtime, chain_id, ["world_spirit_agent"])

        def emit_active_packets():
            time.sleep(0.35)
            _save_manual_packet(
                manager,
                packet_id="world-call-1",
                sender_id="world_spirit_agent_runtime",
                chain_id=chain_id,
                content='{"tool_name":"character_strategist_agent"}',
                at=datetime.now(),
                packet_type=PacketType.CALL,
            )
            time.sleep(0.95)
            _save_manual_packet(
                manager,
                packet_id="specialist-response-1",
                sender_id="character_strategist_agent_runtime",
                chain_id=chain_id,
                content="专家已返回要点。",
                at=datetime.now(),
                packet_type=PacketType.RESPONSE,
                metadata={"tool_name": "character_strategist_agent"},
            )
            time.sleep(0.9)
            _save_manual_packet(
                manager,
                packet_id="world-final-reply",
                sender_id="world_spirit_agent_runtime",
                chain_id=chain_id,
                content="世界主理的最终回复。",
                at=datetime.now(),
            )

        worker = threading.Thread(target=emit_active_packets, daemon=True)
        worker.start()

        packet = wait_for_next_normal_packet(
            session.runtime,
            chain_id,
            previous_count=previous_count,
            timeout=1.0,
            sender_prefixes=["world_spirit_agent"],
            max_total_timeout=2.0,
        )

        worker.join(timeout=1.0)
        assert packet.id == "world-final-reply"
        assert packet.content == "世界主理的最终回复。"

def test_wait_for_next_normal_packet_waits_past_idle_timeout_for_terminal_reply(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)
        manager = session.runtime.workspace.info_manager
        previous_count = count_normal_packets(session.runtime, chain_id, ["world_spirit_agent"])

        def emit_late_normal_reply():
            time.sleep(0.7)
            _save_manual_packet(
                manager,
                packet_id="world-late-reply",
                sender_id="world_spirit_agent_runtime",
                chain_id=chain_id,
                content="杩欐槸瓒呰繃 idle timeout 浣嗕粛鍦ㄦ€荤瓑寰呬笂闄愬唴鐨勬甯稿洖澶嶃€?",
                at=datetime.now(),
            )

        worker = threading.Thread(target=emit_late_normal_reply, daemon=True)
        worker.start()

        packet = wait_for_next_normal_packet(
            session.runtime,
            chain_id,
            previous_count=previous_count,
            timeout=0.4,
            sender_prefixes=["world_spirit_agent"],
            max_total_timeout=1.2,
            allow_terminal_response=True,
        )

        worker.join(timeout=1.0)
        assert packet.id == "world-late-reply"
        assert packet.content == "杩欐槸瓒呰繃 idle timeout 浣嗕粛鍦ㄦ€荤瓑寰呬笂闄愬唴鐨勬甯稿洖澶嶃€?"


def test_infer_tool_execution_metadata_prefers_save_production_doc_for_outline_commit(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio

        metadata = studio._infer_tool_execution_metadata(
            "按你倾向的 A 方案，先整理成正式大纲草案，保存当前讨论结果并发起复核。"
        )

        assert metadata == {
            "force_tool_choice_required": True,
            "explicit_tool_action": True,
            "preferred_tool_name": "save_production_doc",
        }


def test_infer_tool_execution_metadata_does_not_force_when_message_allows_blocker_fallback(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio

        metadata = studio._infer_tool_execution_metadata(
            "不要继续讨论，请直接调用 save_acceptance_result 保存当前讨论结果；如果现在还不能保存，就明确说缺什么。"
        )

        assert metadata == {}


def test_wait_for_next_normal_packet_can_fallback_to_terminal_tool_response(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)
        manager = session.runtime.workspace.info_manager
        previous_count = count_normal_packets(session.runtime, chain_id, ["world_spirit_agent"])

        def emit_terminal_tool_response():
            time.sleep(0.35)
            _save_manual_packet(
                manager,
                packet_id="save-production-doc-response",
                sender_id="save_production_doc_runtime",
                chain_id=chain_id,
                content='{"document_id":"doc-1","doc_type":"chapter_plan","title":"Chapter 1 Plan"}',
                at=datetime.now(),
                packet_type=PacketType.RESPONSE,
                metadata={
                    "tool_name": "save_production_doc",
                    "requester": "world_spirit_agent_runtime",
                },
            )

        worker = threading.Thread(target=emit_terminal_tool_response, daemon=True)
        worker.start()

        packet = wait_for_next_normal_packet(
            session.runtime,
            chain_id,
            previous_count=previous_count,
            timeout=0.6,
            sender_prefixes=["world_spirit_agent"],
            max_total_timeout=0.8,
            existing_packet_ids=set(),
            allow_terminal_response=True,
        )

        worker.join(timeout=1.0)
        assert packet.id == "save-production-doc-response"
        assert packet.type == PacketType.RESPONSE
        assert packet.get_metadata("tool_name") == "save_production_doc"


def test_explicit_outline_commit_request_prefers_save_production_doc_and_then_saves_acceptance_result(tmp_path: Path):
    app = build_tool_choice_execution_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "Create a formal outline draft, save the current result, and request review.",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["reply"] == "正式大纲已落库，当前讨论结果也已保存，接下来可以进入复核。"

        world_calls = [
            entry
            for entry in ToolChoiceExecutionLLM.call_log
            if entry["agent_name"] == "world_spirit_agent"
        ]
        assert len(world_calls) >= 2
        assert world_calls[0]["tool_choice"] == {"type": "function", "function": {"name": "save_production_doc"}}

        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)
        packets = session.runtime.workspace.info_manager.query()

        tool_call_names = [
            str(packet.get_metadata("tool_name") or "")
            for packet in packets
            if packet.type == PacketType.CALL
        ]
        assert "save_production_doc" in tool_call_names
        assert "save_acceptance_result" in tool_call_names

        tool_response_names = [
            str(packet.get_metadata("tool_name") or "")
            for packet in packets
            if packet.type == PacketType.RESPONSE
        ]
        assert "save_production_doc" in tool_response_names
        assert "save_acceptance_result" in tool_response_names

        acceptance_items = payload["snapshot"]["acceptance_items_by_room"]["stage1_world"]
        current_item = next(
            item
            for item in acceptance_items
            if isinstance(item.get("latest_result"), dict)
            and item["latest_result"].get("title") == "阶段一正式大纲结果"
        )
        assert current_item["latest_result"]["title"] == "阶段一正式大纲结果"
        assert current_item["latest_result"]["summary"] == "正式大纲草案已经形成并写入内容网络，可进入复核。"


def _save_manual_packet(
    manager,
    *,
    packet_id: str,
    sender_id: str,
    chain_id: str,
    content: str,
    at: datetime,
    packet_type: PacketType = PacketType.NORMAL,
    parent_id: str | None = None,
    metadata: dict | None = None,
) -> None:
    packet = InfoPacket(
        id=packet_id,
        sender_id=sender_id,
        parent_id=parent_id,
        chain_id=chain_id,
        content=content,
        type=packet_type,
        timestamp=at,
    )
    for key, value in (metadata or {}).items():
        packet.add_metadata(key, value)
    manager.save(packet)


def _append_sink_packet(
    sink,
    *,
    packet_id: str,
    sender_id: str,
    chain_id: str,
    content: str,
    at: datetime,
    packet_type: PacketType = PacketType.NORMAL,
    parent_id: str | None = None,
    metadata: dict | None = None,
) -> None:
    packet = InfoPacket(
        id=packet_id,
        sender_id=sender_id,
        parent_id=parent_id,
        chain_id=chain_id,
        content=content,
        type=packet_type,
        timestamp=at,
    )
    for key, value in (metadata or {}).items():
        packet.add_metadata(key, value)
    sink.packets.append(packet)


def test_snapshot_conversation_uses_agent_response_content_instead_of_request_display_content(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)
        manager = session.runtime.workspace.info_manager
        base_time = datetime.now()

        _save_manual_packet(
            manager,
            packet_id="user-request-packet",
            sender_id="user",
            chain_id=chain_id,
            content="<<ROOM_CONTEXT>> project_title=测试\n\n你的@似乎没有生效？重新试试？",
            at=base_time,
            metadata={
                "target_processor": "world_spirit_agent",
                "display_content": "你的@似乎没有生效？重新试试？",
            },
        )
        _save_manual_packet(
            manager,
            packet_id="specialist-response-visible",
            sender_id="character_strategist_agent_runtime",
            chain_id=chain_id,
            content="这是角色策略师的真实回复。",
            at=base_time + timedelta(milliseconds=100),
            packet_type=PacketType.RESPONSE,
            metadata={
                "tool_name": "character_strategist_agent",
                "requester": "world_spirit_agent_runtime",
                "display_content": "你的@似乎没有生效？重新试试？",
            },
        )

        latest_snapshot = studio.get_snapshot(project_id, room_stage="stage1_world", chain_id=chain_id)
        response_item = next(
            item for item in latest_snapshot["conversation"] if item["packet_id"] == "specialist-response-visible"
        )

        assert response_item["role"] == "assistant"
        assert response_item["content"] == "这是角色策略师的真实回复。"


def test_snapshot_stream_preview_only_keeps_unfinished_sender(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        room = studio.backend.services.room_service.get_room_by_stage(project_id, "stage1_world")
        assert room is not None

        chain_id = "chain-stream-preview-regression"
        studio.backend.services.room_thread_service.switch_chain(
            room,
            current_chain_id=chain_id,
            previous_chain_id=None,
            metadata={"updated_by": "test"},
        )

        base_time = datetime.now()
        _append_sink_packet(
            session.runtime.sink,
            packet_id="stream-closed-1",
            sender_id="world_spirit_agent_runtimeid",
            chain_id=chain_id,
            content="这是一段",
            packet_type=PacketType.STREAM,
            at=base_time,
        )
        _append_sink_packet(
            session.runtime.sink,
            packet_id="stream-closed-2",
            sender_id="world_spirit_agent_runtimeid",
            chain_id=chain_id,
            content="已经结束的流式内容。",
            packet_type=PacketType.STREAM,
            at=base_time + timedelta(milliseconds=50),
        )
        _append_sink_packet(
            session.runtime.sink,
            packet_id="stream-closed-final",
            sender_id="world_spirit_agent_runtimeid",
            chain_id=chain_id,
            content="这是一条已经正式落地的最终回复。",
            packet_type=PacketType.NORMAL,
            at=base_time + timedelta(milliseconds=100),
        )
        _append_sink_packet(
            session.runtime.sink,
            packet_id="stream-active-1",
            sender_id="outline_agent_runtimeid",
            chain_id=chain_id,
            content="仍在",
            packet_type=PacketType.STREAM,
            at=base_time + timedelta(milliseconds=150),
        )
        _append_sink_packet(
            session.runtime.sink,
            packet_id="stream-active-2",
            sender_id="outline_agent_runtimeid",
            chain_id=chain_id,
            content="持续生成中",
            packet_type=PacketType.STREAM,
            at=base_time + timedelta(milliseconds=200),
        )

        workflow = studio._workflow(project_id)
        studio.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage="stage1_world",
        )
        latest_snapshot = studio.get_snapshot(project_id, room_stage="stage1_world", chain_id=chain_id)

        assert len(latest_snapshot["stream_preview"]) == 1
        assert latest_snapshot["stream_preview"][0]["sender"] == "outline_agent_runtimeid"
        assert latest_snapshot["stream_preview"][0]["content"] == "仍在持续生成中"


def test_chat_with_previous_chain_id_keeps_current_room_chain(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio

        room = studio.backend.services.room_service.get_room_by_stage(project_id, "stage1_world")
        assert room is not None
        thread = studio.backend.services.room_thread_service.get_by_stage(project_id, "stage1_world")
        assert thread is not None

        current_chain_id = thread.current_chain_id
        stale_previous_chain_id = "stale-chain-id-for-regression"
        studio.backend.services.room_thread_service.switch_chain(
            room,
            current_chain_id=current_chain_id,
            previous_chain_id=stale_previous_chain_id,
            metadata={"updated_by": "test"},
        )

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "请继续推进当前频道讨论。",
                "room_stage": "stage1_world",
                "chain_id": stale_previous_chain_id,
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["chain_id"] == current_chain_id
        assert payload["snapshot"]["current_room"]["chain_id"] == current_chain_id

        updated_thread = studio.backend.services.room_thread_service.get_by_stage(project_id, "stage1_world")
        assert updated_thread is not None
        assert updated_thread.current_chain_id == current_chain_id


def test_chat_can_route_mid_sentence_mentions_to_room_member_and_preserve_user_message(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        created_agent = client.post(
            f"/api/projects/{project_id}/agents",
            json={
                "name": "historical_consultant_agent",
                "label": "历史顾问",
                "description": "负责历史资料校验与制度考据。",
                "kind": "specialist",
            },
        )
        assert created_agent.status_code == 200
        agent_id = created_agent.json()["agent"]["agent_id"]

        invited = client.post(
            f"/api/projects/{project_id}/rooms/stage1_world/invite",
            json={"agent_id": agent_id},
        )
        assert invited.status_code == 200
        assert invited.json()["invited"] is True

        original_message = "历史顾问有哪些工具可调用？ @historical_consultant_agent"
        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": original_message,
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["reply"].startswith("[historical_consultant_agent]")
        user_messages = [
            item["content"]
            for item in payload["snapshot"]["conversation"]
            if item["role"] == "user"
        ]
        assert original_message in user_messages


def test_chat_direct_mention_to_specialist_uses_actual_reply_content(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        created_agent = client.post(
            f"/api/projects/{project_id}/agents",
            json={
                "name": "trad_xuanhuan_strategist_agent",
                "label": "Trad Strategist",
                "description": "traditional strategist",
                "kind": "specialist",
            },
        )
        assert created_agent.status_code == 200
        agent_id = created_agent.json()["agent"]["agent_id"]

        invited = client.post(
            f"/api/projects/{project_id}/rooms/stage1_world/invite",
            json={"agent_id": agent_id},
        )
        assert invited.status_code == 200
        assert invited.json()["invited"] is True

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "@trad_xuanhuan_strategist_agent please answer directly",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assistant_messages = [item for item in payload["snapshot"]["conversation"] if item["role"] == "assistant"]
        assert len(assistant_messages) == 1
        assert assistant_messages[0]["sender"].startswith("trad_xuanhuan_strategist_agent")
        assert assistant_messages[0]["content"] == payload["reply"]
        assert assistant_messages[0]["content"].startswith("[trad_xuanhuan_strategist_agent]")
        assert payload["snapshot"]["current_room"]["latest_activity_preview"].startswith(
            "[trad_xuanhuan_strategist_agent]"
        )


def test_chat_with_unmatched_mentions_still_routes_to_owner_and_preserves_user_message(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        original_message = "刚才@他的时候没有反馈，重新拉@他们做下事。"
        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": original_message,
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["reply"].startswith("[world_spirit_agent]")
        user_messages = [
            item["content"]
            for item in payload["snapshot"]["conversation"]
            if item["role"] == "user"
        ]
        assert original_message in user_messages


def test_owner_leading_mention_is_relayed_to_existing_room_member(tmp_path: Path):
    app = build_scripted_test_app(
        tmp_path,
        {
            "world_spirit_agent": "@historical_consultant_agent 请列出你当前可调用的工具，并说明你会先查什么。",
            "historical_consultant_agent": "我是历史顾问，当前会先查询设定、角色和历史记录，再给出可执行建议。",
        },
    )

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        created_agent = client.post(
            f"/api/projects/{project_id}/agents",
            json={
                "name": "historical_consultant_agent",
                "label": "历史顾问",
                "description": "负责历史资料校验与制度考据。",
                "kind": "specialist",
            },
        )
        assert created_agent.status_code == 200
        agent_id = created_agent.json()["agent"]["agent_id"]

        invited = client.post(
            f"/api/projects/{project_id}/rooms/stage1_world/invite",
            json={"agent_id": agent_id},
        )
        assert invited.status_code == 200
        assert invited.json()["invited"] is True

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "请让历史顾问说明一下他现在能做什么。",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["reply"] == "我是历史顾问，当前会先查询设定、角色和历史记录，再给出可执行建议。"
        assistant_messages = [
            item["content"]
            for item in payload["snapshot"]["conversation"]
            if item["role"] == "assistant"
        ]
        assert "@historical_consultant_agent 请列出你当前可调用的工具，并说明你会先查什么。" in assistant_messages
        assert assistant_messages.count("@historical_consultant_agent 请列出你当前可调用的工具，并说明你会先查什么。") == 1


def test_owner_intro_then_mention_is_relayed_to_existing_room_member(tmp_path: Path):
    app = build_scripted_test_app(
        tmp_path,
        {
            "world_spirit_agent": "人齐了。\n@historical_consultant_agent 请列出你当前可调用的工具，并说明你会先查什么。",
            "historical_consultant_agent": "我是历史顾问，当前会先查询设定、角色和历史记录，再给出可执行建议。",
        },
    )

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        created_agent = client.post(
            f"/api/projects/{project_id}/agents",
            json={
                "name": "historical_consultant_agent",
                "label": "历史顾问",
                "description": "负责历史资料校验与制度考据。",
                "kind": "specialist",
            },
        )
        assert created_agent.status_code == 200
        agent_id = created_agent.json()["agent"]["agent_id"]

        invited = client.post(
            f"/api/projects/{project_id}/rooms/stage1_world/invite",
            json={"agent_id": agent_id},
        )
        assert invited.status_code == 200
        assert invited.json()["invited"] is True

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "请让历史顾问说明一下他现在能做什么。",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        owner_message = "人齐了。\n@historical_consultant_agent 请列出你当前可调用的工具，并说明你会先查什么。"
        assert payload["reply"] == "我是历史顾问，当前会先查询设定、角色和历史记录，再给出可执行建议。"
        assistant_messages = [
            item["content"]
            for item in payload["snapshot"]["conversation"]
            if item["role"] == "assistant"
        ]
        assert owner_message in assistant_messages
        assert "我是历史顾问，当前会先查询设定、角色和历史记录，再给出可执行建议。" in assistant_messages


def test_owner_can_relay_multiple_mentions_from_contiguous_directive_block(tmp_path: Path):
    app = build_scripted_test_app(
        tmp_path,
        {
            "world_spirit_agent": (
                "人齐了。\n"
                "@character_strategist_agent\n"
                "@historical_consultant_agent\n"
                "请分别从人物策略与历史制度两方面，各指出当前设定最危险的一处问题。"
            ),
            "character_strategist_agent": "我是人物策略顾问，当前最危险的问题是主角动机还不够锋利，后续很难持续推高选择压力。",
            "historical_consultant_agent": "我是历史顾问，当前最危险的问题是时代制度边界还没钉死，后续情节容易越写越飘。",
        },
    )

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        created_character = client.post(
            f"/api/projects/{project_id}/agents",
            json={
                "name": "character_strategist_agent",
                "label": "人物策略顾问",
                "description": "负责角色动机、关系弧线和人物决策压力。",
                "kind": "specialist",
            },
        )
        assert created_character.status_code == 200
        character_agent_id = created_character.json()["agent"]["agent_id"]

        created_historical = client.post(
            f"/api/projects/{project_id}/agents",
            json={
                "name": "historical_consultant_agent",
                "label": "历史顾问",
                "description": "负责历史资料校验与制度考据。",
                "kind": "specialist",
            },
        )
        assert created_historical.status_code == 200
        historical_agent_id = created_historical.json()["agent"]["agent_id"]

        for agent_id in [character_agent_id, historical_agent_id]:
            invited = client.post(
                f"/api/projects/{project_id}/rooms/stage1_world/invite",
                json={"agent_id": agent_id},
            )
            assert invited.status_code == 200
            assert invited.json()["invited"] is True

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "请把这轮设定风险分别交给人物和历史顾问看一下。",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assistant_messages = [
            item["content"]
            for item in payload["snapshot"]["conversation"]
            if item["role"] == "assistant"
        ]
        assert payload["reply"] == "我是历史顾问，当前最危险的问题是时代制度边界还没钉死，后续情节容易越写越飘。"
        assert (
            "人齐了。\n@character_strategist_agent\n@historical_consultant_agent\n"
            "请分别从人物策略与历史制度两方面，各指出当前设定最危险的一处问题。"
            in assistant_messages
        )
        assert "我是人物策略顾问，当前最危险的问题是主角动机还不够锋利，后续很难持续推高选择压力。" in assistant_messages
        assert "我是历史顾问，当前最危险的问题是时代制度边界还没钉死，后续情节容易越写越飘。" in assistant_messages


def test_owner_can_relay_to_specialist_created_during_same_request(tmp_path: Path):
    app = build_ensure_specialist_relay_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "请先找历史顾问一起补齐这轮世界设定。",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["reply"] == "我是历史顾问，我会先核对制度边界、时代顺序与人物关系，再给出三条不可违背的历史约束。"
        assistant_messages = [
            item["content"]
            for item in payload["snapshot"]["conversation"]
            if item["role"] == "assistant"
        ]
        assert "@historical_consultant_agent 请先给出三条历史约束，再说明你会优先核对哪些设定。" in assistant_messages
        assert payload["snapshot"]["current_room"]["stage"] == "stage1_world"


def test_owner_can_relay_to_agent_created_via_create_project_agent_in_same_request(tmp_path: Path):
    app = build_create_project_agent_relay_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "找一个更懂传统玄幻的人一起看看当前设定。",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert (
            payload["reply"]
            == "我是传统玄幻策略师。当前最该补的一刀，是先明确主角为什么必须被卷进天铸，而不是任何人都能顶替。"
        )
        assistant_messages = [
            item["content"]
            for item in payload["snapshot"]["conversation"]
            if item["role"] == "assistant"
        ]
        assert "@trad_xuanhuan_strategist_agent 请从传统玄幻爽点和毒点的角度，直接说当前设定最该补哪一刀。" in assistant_messages


def test_regenerate_chat_reply_reuses_existing_project_agent_created_by_original_reply(tmp_path: Path):
    app = build_create_project_agent_relay_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        first = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "Please bring in a specialist and answer again from that user step.",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert first.status_code == 200
        first_payload = first.json()
        original_user_packet_id = first_payload["snapshot"]["conversation"][0]["packet_id"]

        regenerated = client.post(
            f"/api/projects/{project_id}/chat-regenerate",
            json={
                "packet_id": original_user_packet_id,
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert regenerated.status_code == 200
        regenerated_payload = regenerated.json()
        assert regenerated_payload["reply"]

        agents_response = client.get(f"/api/projects/{project_id}/agents")
        assert agents_response.status_code == 200
        trad_agents = [
            agent
            for agent in agents_response.json()["agents"]
            if agent["name"] == "trad_xuanhuan_strategist_agent"
        ]
        assert len(trad_agents) == 1

        room_members = [
            agent
            for agent in regenerated_payload["snapshot"]["room_members"]
            if agent["name"] == "trad_xuanhuan_strategist_agent"
        ]
        assert len(room_members) == 1


def test_duplicate_room_invite_is_idempotent(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        created_agent = client.post(
            f"/api/projects/{project_id}/agents",
            json={
                "name": "historical_consultant_agent",
                "label": "历史顾问",
                "description": "负责历史资料校验与制度考据。",
                "kind": "specialist",
            },
        )
        assert created_agent.status_code == 200
        agent_id = created_agent.json()["agent"]["agent_id"]

        first_invite = client.post(
            f"/api/projects/{project_id}/rooms/stage1_world/invite",
            json={"agent_id": agent_id},
        )
        assert first_invite.status_code == 200
        assert first_invite.json()["invited"] is True
        assert first_invite.json()["already_member"] is False

        second_invite = client.post(
            f"/api/projects/{project_id}/rooms/stage1_world/invite",
            json={"agent_id": agent_id},
        )
        assert second_invite.status_code == 200
        second_payload = second_invite.json()
        assert second_payload["invited"] is False
        assert second_payload["already_member"] is True

        members = [
            agent
            for agent in second_payload["snapshot"]["room_members"]
            if agent["name"] == "historical_consultant_agent"
        ]
        assert len(members) == 1


def test_chat_can_route_chinese_label_mentions_to_room_member(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        created_agent = client.post(
            f"/api/projects/{project_id}/agents",
            json={
                "name": "historical_consultant_agent",
                "label": "\u5386\u53f2\u987e\u95ee",
                "description": "\u8d1f\u8d23\u5386\u53f2\u8d44\u6599\u6821\u9a8c\u4e0e\u5236\u5ea6\u8003\u636e\u3002",
                "kind": "specialist",
            },
        )
        assert created_agent.status_code == 200
        agent_id = created_agent.json()["agent"]["agent_id"]

        invited = client.post(
            f"/api/projects/{project_id}/rooms/stage1_world/invite",
            json={"agent_id": agent_id},
        )
        assert invited.status_code == 200
        assert invited.json()["invited"] is True

        original_message = "\u5386\u53f2\u987e\u95ee\u6709\u54ea\u4e9b\u5de5\u5177\u53ef\u8c03\u7528\uff1f @\u5386\u53f2\u987e\u95ee"
        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": original_message,
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["reply"].startswith("[historical_consultant_agent]")
        user_messages = [item["content"] for item in payload["snapshot"]["conversation"] if item["role"] == "user"]
        assert original_message in user_messages


def test_owner_chinese_label_mention_is_relayed_to_existing_room_member(tmp_path: Path):
    app = build_scripted_test_app(
        tmp_path,
        {
            "world_spirit_agent": "@\u5386\u53f2\u987e\u95ee \u8bf7\u5217\u51fa\u4f60\u5f53\u524d\u53ef\u8c03\u7528\u7684\u5de5\u5177\uff0c\u5e76\u8bf4\u660e\u4f60\u4f1a\u5148\u67e5\u4ec0\u4e48\u3002",
            "historical_consultant_agent": "\u6211\u662f\u5386\u53f2\u987e\u95ee\uff0c\u5f53\u524d\u4f1a\u5148\u67e5\u8be2\u8bbe\u5b9a\u3001\u89d2\u8272\u548c\u5386\u53f2\u8bb0\u5f55\uff0c\u518d\u7ed9\u51fa\u53ef\u6267\u884c\u5efa\u8bae\u3002",
        },
    )

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        created_agent = client.post(
            f"/api/projects/{project_id}/agents",
            json={
                "name": "historical_consultant_agent",
                "label": "\u5386\u53f2\u987e\u95ee",
                "description": "\u8d1f\u8d23\u5386\u53f2\u8d44\u6599\u6821\u9a8c\u4e0e\u5236\u5ea6\u8003\u636e\u3002",
                "kind": "specialist",
            },
        )
        assert created_agent.status_code == 200
        agent_id = created_agent.json()["agent"]["agent_id"]

        invited = client.post(
            f"/api/projects/{project_id}/rooms/stage1_world/invite",
            json={"agent_id": agent_id},
        )
        assert invited.status_code == 200
        assert invited.json()["invited"] is True

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "\u8bf7\u8ba9\u5386\u53f2\u987e\u95ee\u8bf4\u660e\u4e00\u4e0b\u4ed6\u73b0\u5728\u80fd\u505a\u4ec0\u4e48\u3002",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        delegated_message = "@\u5386\u53f2\u987e\u95ee \u8bf7\u5217\u51fa\u4f60\u5f53\u524d\u53ef\u8c03\u7528\u7684\u5de5\u5177\uff0c\u5e76\u8bf4\u660e\u4f60\u4f1a\u5148\u67e5\u4ec0\u4e48\u3002"
        assert (
            payload["reply"]
            == "\u6211\u662f\u5386\u53f2\u987e\u95ee\uff0c\u5f53\u524d\u4f1a\u5148\u67e5\u8be2\u8bbe\u5b9a\u3001\u89d2\u8272\u548c\u5386\u53f2\u8bb0\u5f55\uff0c\u518d\u7ed9\u51fa\u53ef\u6267\u884c\u5efa\u8bae\u3002"
        )
        assistant_messages = [item["content"] for item in payload["snapshot"]["conversation"] if item["role"] == "assistant"]
        assert delegated_message in assistant_messages


def test_rollover_handoff_is_not_used_as_visible_reply_or_break_mention_followup(tmp_path: Path):
    app = build_scripted_test_app(
        tmp_path,
        {
            "world_spirit_agent": "@历史顾问 请说明你当前能做什么。",
            "historical_consultant_agent": "我是历史顾问，会先核对设定、角色与历史记录，再给出建议。",
        },
    )

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        created_agent = client.post(
            f"/api/projects/{project_id}/agents",
            json={
                "name": "historical_consultant_agent",
                "label": "历史顾问",
                "description": "负责历史资料校验与制度考据。",
                "kind": "specialist",
            },
        )
        assert created_agent.status_code == 200
        agent_id = created_agent.json()["agent"]["agent_id"]

        invited = client.post(
            f"/api/projects/{project_id}/rooms/stage1_world/invite",
            json={"agent_id": agent_id},
        )
        assert invited.status_code == 200

        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)
        long_block = "设定背景补充。" * 600
        for index in range(5):
            packet = InfoPacket(
                id=f"prefill-{index}",
                sender_id="user",
                parent_id=None,
                chain_id=chain_id,
                content=f"{index}:{long_block}",
                type=PacketType.NORMAL,
                timestamp=datetime.now() + timedelta(milliseconds=index),
            )
            session.runtime.workspace.info_manager.save(packet)

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "请让历史顾问说明一下他现在能做什么。",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["reply"] == "我是历史顾问，会先核对设定、角色与历史记录，再给出建议。"
        conversation_texts = [item["content"] for item in payload["snapshot"]["conversation"]]
        assert "@历史顾问 请说明你当前能做什么。" in conversation_texts
        assert "我是历史顾问，会先核对设定、角色与历史记录，再给出建议。" in conversation_texts
        assert not any("[Rollover] Continue on chain" in item for item in conversation_texts)


def test_tool_responses_are_not_duplicated_in_workspace_or_activity(tmp_path: Path):
    app = build_tool_calling_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "请先检查当前有哪些可用协作者。",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["reply"] == "工具已完成。"

        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)
        packets = session.runtime.workspace.info_manager.get_by_chain_id(chain_id)
        tool_responses = [
            packet
            for packet in packets
            if packet.type == PacketType.RESPONSE and packet.get_metadata("tool_name") == "list_project_agents"
        ]
        assert len(tool_responses) == 1

        activity_hits = [item for item in payload["snapshot"]["activity"] if item["content"] == "list_project_agents completed"]
        assert len(activity_hits) == 1


def test_snapshot_hides_user_proxy_planning_reply_but_keeps_actual_user_proxy_message(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        room = studio.backend.services.room_service.get_room_by_stage(project_id, "stage1_world")
        assert room is not None
        chain_id = "chain-user-proxy-filter"
        studio.backend.services.room_thread_service.switch_chain(
            room,
            current_chain_id=chain_id,
            previous_chain_id=None,
            metadata={"updated_by": "test"},
        )

        now = datetime.now()
        planning_parent = InfoPacket(
            id="planning-parent",
            sender_id="autopilot_orchestrator",
            parent_id=None,
            chain_id=chain_id,
            content={"mode": "all", "request": "你是 user_proxy_agent，请生成一条推进请求。"},
            type=PacketType.NORMAL,
            timestamp=now,
        )
        session.runtime.workspace.info_manager.save(planning_parent)

        planning_reply = InfoPacket(
            id="planning-reply",
            sender_id="user_proxy_agent_runtimeid",
            parent_id="planning-parent",
            chain_id=chain_id,
            content="这是规划阶段的代办建议，不应显示在聊天区。",
            type=PacketType.NORMAL,
            timestamp=now + timedelta(seconds=1),
        )
        session.runtime.workspace.info_manager.save(planning_reply)

        actual_user_proxy_message = InfoPacket(
            id="actual-user-proxy-msg",
            sender_id="user_proxy_agent_runtimeid",
            parent_id=None,
            chain_id=chain_id,
            content="这是实际发送给频道主的用户代办请求，应显示在聊天区。",
            type=PacketType.NORMAL,
            timestamp=now + timedelta(seconds=2),
        )
        session.runtime.workspace.info_manager.save(actual_user_proxy_message)

        workflow = studio._workflow(project_id)
        studio.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage="stage1_world",
        )
        latest_snapshot = studio.get_snapshot(project_id, room_stage="stage1_world")
        conversation_text = "\n".join(item["content"] for item in latest_snapshot["conversation"])

        assert "这是规划阶段的代办建议，不应显示在聊天区。" not in conversation_text
        assert "这是实际发送给频道主的用户代办请求，应显示在聊天区。" in conversation_text


def test_snapshot_conversation_includes_outline_artifact_content(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        room = studio.backend.services.room_service.get_room_by_stage(project_id, "stage1_world")
        assert room is not None
        chain_id = "chain-outline-artifact-visible"
        studio.backend.services.room_thread_service.switch_chain(
            room,
            current_chain_id=chain_id,
            previous_chain_id=None,
            metadata={"updated_by": "test"},
        )

        response_packet = InfoPacket(
            id="save-artifact-response",
            sender_id="save_artifact_runtimeid",
            parent_id="save-artifact-call",
            chain_id=chain_id,
            content={
                "kind": "outline",
                "title": "三幕九转总纲",
                "content": "第一幕：立势。第二幕：反转。第三幕：收束。",
            },
            type=PacketType.RESPONSE,
            timestamp=datetime.now(),
            _metadata={"tool_name": "save_artifact", "requester": "world_spirit_agent_runtimeid"},
        )
        session.runtime.workspace.info_manager.save(response_packet)

        workflow = studio._workflow(project_id)
        studio.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage="stage1_world",
        )
        latest_snapshot = studio.get_snapshot(project_id, room_stage="stage1_world")
        conversation_text = "\n".join(item["content"] for item in latest_snapshot["conversation"])

        assert "三幕九转总纲" in conversation_text
        assert "第一幕：立势。第二幕：反转。第三幕：收束。" in conversation_text


def test_snapshot_conversation_includes_non_outline_artifact_content(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        room = studio.backend.services.room_service.get_room_by_stage(project_id, "stage1_world")
        assert room is not None
        chain_id = "chain-chapter-brief-visible"
        studio.backend.services.room_thread_service.switch_chain(
            room,
            current_chain_id=chain_id,
            previous_chain_id=None,
            metadata={"updated_by": "test"},
        )

        response_packet = InfoPacket(
            id="save-brief-response",
            sender_id="save_artifact_runtimeid",
            parent_id="save-brief-call",
            chain_id=chain_id,
            content={
                "kind": "chapter_brief",
                "title": "Chapter 1 Brief",
                "content": "Set up the duel, reveal the hidden debt, and end on the broken gate clue.",
            },
            type=PacketType.RESPONSE,
            timestamp=datetime.now(),
            _metadata={"tool_name": "save_artifact", "requester": "world_spirit_agent_runtimeid"},
        )
        session.runtime.workspace.info_manager.save(response_packet)

        workflow = studio._workflow(project_id)
        studio.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage="stage1_world",
        )
        latest_snapshot = studio.get_snapshot(project_id, room_stage="stage1_world")
        conversation_text = "\n".join(item["content"] for item in latest_snapshot["conversation"])

        assert "Chapter 1 Brief" in conversation_text
        assert "Set up the duel, reveal the hidden debt, and end on the broken gate clue." in conversation_text


def test_snapshot_conversation_keeps_refs_but_hides_trace_blocks(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        room = studio.backend.services.room_service.get_room_by_stage(project_id, "stage1_world")
        assert room is not None
        chain_id = "chain-source-refs-visible"
        studio.backend.services.room_thread_service.switch_chain(
            room,
            current_chain_id=chain_id,
            previous_chain_id=None,
            metadata={"updated_by": "test"},
        )

        packet = InfoPacket(
            id="assistant-source-refs-visible",
            sender_id="world_spirit_agent_runtimeid",
            parent_id=None,
            chain_id=chain_id,
            content=(
                "这是频道总结。"
                "\n\n[[REFS]]\n"
                "- skill:novel_channel_workflow/stage_outputs#world_packet\n"
                "- prompt_pack:tool_memory/owner_workflow_tools#handoff_gate\n"
                "[[/REFS]]\n\n"
                "[[TRACE]]\n"
                "- internal:tool_memory/read_skill_before_handoff\n"
                "[[/TRACE]]"
            ),
            type=PacketType.NORMAL,
            timestamp=datetime.now(),
        )
        session.runtime.workspace.info_manager.save(packet)

        workflow = studio._workflow(project_id)
        studio.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage="stage1_world",
        )
        latest_snapshot = studio.get_snapshot(project_id, room_stage="stage1_world")
        conversation_text = "\n".join(item["content"] for item in latest_snapshot["conversation"])

        assert "这是频道总结。" in conversation_text
        assert "[[REFS]]" in conversation_text
        assert "novel_channel_workflow/stage_outputs#world_packet" in conversation_text
        assert "tool_memory/owner_workflow_tools#handoff_gate" in conversation_text
        assert "[[TRACE]]" not in conversation_text
        assert "read_skill_before_handoff" not in conversation_text


def test_snapshot_stream_preview_hides_trace_blocks(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        room = studio.backend.services.room_service.get_room_by_stage(project_id, "stage1_world")
        assert room is not None
        chain_id = "chain-stream-source-refs-visible"
        studio.backend.services.room_thread_service.switch_chain(
            room,
            current_chain_id=chain_id,
            previous_chain_id=None,
            metadata={"updated_by": "test"},
        )

        session.runtime.sink.packets.append(
            InfoPacket(
                id="stream-source-refs-visible",
                sender_id="world_spirit_agent_runtimeid",
                parent_id=None,
                chain_id=chain_id,
                content="正在整理阶段总结。\n\n[[TRACE]]\n- internal:tool_memory/tmp_hint",
                type=PacketType.STREAM,
                timestamp=datetime.now(),
            )
        )

        workflow = studio._workflow(project_id)
        studio.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage="stage1_world",
        )
        latest_snapshot = studio.get_snapshot(project_id, room_stage="stage1_world")

        assert latest_snapshot["stream_preview"]
        assert latest_snapshot["stream_preview"][0]["sender"] == "world_spirit_agent_runtimeid"
        assert "正在整理阶段总结。" in latest_snapshot["stream_preview"][0]["content"]
        assert "[[TRACE]]" not in latest_snapshot["stream_preview"][0]["content"]
        assert "tmp_hint" not in latest_snapshot["stream_preview"][0]["content"]


def test_snapshot_conversation_includes_stage_tool_results(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        room = studio.backend.services.room_service.get_room_by_stage(project_id, "stage1_world")
        assert room is not None
        chain_id = "chain-stage-results-visible"
        studio.backend.services.room_thread_service.switch_chain(
            room,
            current_chain_id=chain_id,
            previous_chain_id=None,
            metadata={"updated_by": "test"},
        )

        base_time = datetime.now()
        packets = [
            InfoPacket(
                id="publish-canon-response",
                sender_id="publish_canon_runtimeid",
                parent_id="publish-canon-call",
                chain_id=chain_id,
                content={
                    "category": "world",
                    "title": "Moon Archive Access",
                    "content": "Only crowned heirs may enter the moon archive.",
                    "status": "proposed",
                },
                type=PacketType.RESPONSE,
                timestamp=base_time,
                _metadata={"tool_name": "publish_canon", "requester": "world_spirit_agent_runtimeid"},
            ),
            InfoPacket(
                id="save-acceptance-result-response",
                sender_id="save_acceptance_result_runtimeid",
                parent_id="save-acceptance-result-call",
                chain_id=chain_id,
                content={
                    "result_type": "artifact",
                    "title": "World Phase Packet",
                    "summary": "World packet saved for downstream rooms.",
                    "content": "The world packet now includes the rules, factions, and central conflict ladder.",
                },
                type=PacketType.RESPONSE,
                timestamp=base_time + timedelta(seconds=1),
                _metadata={"tool_name": "save_acceptance_result", "requester": "world_spirit_agent_runtimeid"},
            ),
            InfoPacket(
                id="review-acceptance-result-response",
                sender_id="review_acceptance_result_runtimeid",
                parent_id="review-acceptance-result-call",
                chain_id=chain_id,
                content={
                    "title": "World Phase Review",
                    "review_score": 91,
                    "review_passed": True,
                    "review_reason": "The phase output is consistent and ready for the next stage.",
                    "review_gaps": [],
                },
                type=PacketType.RESPONSE,
                timestamp=base_time + timedelta(seconds=2),
                _metadata={"tool_name": "review_acceptance_result", "requester": "acceptance_reviewer_agent_runtimeid"},
            ),
            InfoPacket(
                id="complete-acceptance-item-response",
                sender_id="complete_acceptance_item_runtimeid",
                parent_id="complete-acceptance-item-call",
                chain_id=chain_id,
                content={
                    "title": "World Phase Closure",
                    "latest_result": {
                        "summary": "World rules and core conflict are now stable.",
                        "review_score": 91,
                        "review_passed": True,
                        "review_reason": "The phase output is consistent and ready for the next stage.",
                    },
                },
                type=PacketType.RESPONSE,
                timestamp=base_time + timedelta(seconds=3),
                _metadata={"tool_name": "complete_acceptance_item", "requester": "world_spirit_agent_runtimeid"},
            ),
            InfoPacket(
                id="approve-canon-response",
                sender_id="approve_canon_runtimeid",
                parent_id="approve-canon-call",
                chain_id=chain_id,
                content={"approved_count": 2},
                type=PacketType.RESPONSE,
                timestamp=base_time + timedelta(seconds=4),
                _metadata={"tool_name": "approve_canon", "requester": "world_spirit_agent_runtimeid"},
            ),
        ]
        for packet in packets:
            session.runtime.workspace.info_manager.save(packet)

        workflow = studio._workflow(project_id)
        studio.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage="stage1_world",
        )
        latest_snapshot = studio.get_snapshot(project_id, room_stage="stage1_world")
        conversation_text = "\n".join(item["content"] for item in latest_snapshot["conversation"])

        assert "Moon Archive Access" in conversation_text
        assert "Only crowned heirs may enter the moon archive." in conversation_text
        assert "World Phase Packet" in conversation_text
        assert "The world packet now includes the rules, factions, and central conflict ladder." in conversation_text
        assert "World Phase Review" in conversation_text
        assert "The phase output is consistent and ready for the next stage." in conversation_text
        assert "World Phase Closure" in conversation_text
        assert "World rules and core conflict are now stable." in conversation_text
        assert "2 条待确认设定" in conversation_text


def test_snapshot_conversation_includes_content_network_tool_results(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        room = studio.backend.services.room_service.get_room_by_stage(project_id, "stage1_world")
        assert room is not None
        chain_id = "chain-content-network-visible"
        studio.backend.services.room_thread_service.switch_chain(
            room,
            current_chain_id=chain_id,
            previous_chain_id=None,
            metadata={"updated_by": "test"},
        )

        response_packet = InfoPacket(
            id="save-production-doc-response",
            sender_id="save_production_doc_runtimeid",
            parent_id="save-production-doc-call",
            chain_id=chain_id,
            content={
                "document_id": "content-doc-1",
                "doc_type": "chapter_plan",
                "title": "Chapter 1 Plan",
                "current_revision": {
                    "raw_content": "Open with the broken gate clue, then escalate the debt pressure.",
                },
                "legacy_projection": {
                    "artifact": {
                        "artifact_id": "artifact-9",
                        "title": "Chapter 1 Plan",
                    }
                },
            },
            type=PacketType.RESPONSE,
            timestamp=datetime.now(),
            _metadata={"tool_name": "save_production_doc", "requester": "world_spirit_agent_runtimeid"},
        )
        session.runtime.workspace.info_manager.save(response_packet)

        workflow = studio._workflow(project_id)
        studio.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage="stage1_world",
        )
        latest_snapshot = studio.get_snapshot(project_id, room_stage="stage1_world")
        conversation_text = "\n".join(item["content"] for item in latest_snapshot["conversation"])

        assert "Chapter 1 Plan" in conversation_text
        assert "Open with the broken gate clue, then escalate the debt pressure." in conversation_text
        assert "content-doc-1" in conversation_text
        assert "artifact-9" in conversation_text


def test_snapshot_includes_rollover_ancestor_chains(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        session = studio._get_or_create_session(project_id)

        room = studio.backend.services.room_service.get_room_by_stage(project_id, "stage1_world")
        assert room is not None

        chain_old = "chain-old-regression"
        chain_mid = "chain-mid-regression"
        chain_new = "chain-new-regression"
        studio.backend.services.room_thread_service.switch_chain(
            room,
            current_chain_id=chain_new,
            previous_chain_id=chain_mid,
            metadata={"updated_by": "test"},
        )

        base_time = datetime.now()
        manager = session.runtime.workspace.info_manager
        _save_manual_packet(
            manager,
            packet_id="manual-old-msg",
            sender_id="user",
            chain_id=chain_old,
            content="旧链消息：楚军主线设定",
            at=base_time,
        )
        _save_manual_packet(
            manager,
            packet_id="manual-mid-summary",
            sender_id="world_spirit_agent",
            chain_id=chain_mid,
            content="中链摘要",
            at=base_time + timedelta(seconds=1),
            metadata={"rollover_from_chain": chain_old, "rollover_summary": True},
        )
        _save_manual_packet(
            manager,
            packet_id="manual-mid-msg",
            sender_id="world_spirit_agent",
            chain_id=chain_mid,
            content="中链消息：补充人物关系",
            at=base_time + timedelta(seconds=2),
        )
        _save_manual_packet(
            manager,
            packet_id="manual-new-summary",
            sender_id="world_spirit_agent",
            chain_id=chain_new,
            content="新链摘要",
            at=base_time + timedelta(seconds=3),
            metadata={"rollover_from_chain": chain_mid, "rollover_summary": True},
        )
        _save_manual_packet(
            manager,
            packet_id="manual-new-msg",
            sender_id="world_spirit_agent",
            chain_id=chain_new,
            content="新链消息：推进章节冲突",
            at=base_time + timedelta(seconds=4),
        )

        workflow = studio._workflow(project_id)
        studio.backend.services.workflow_state_service.upsert(
            project_id,
            workflow,
            active_room_stage="stage1_world",
        )
        latest_snapshot = studio.get_snapshot(project_id, room_stage="stage1_world")

        conversation_text = "\n".join(item["content"] for item in latest_snapshot["conversation"])
        assert "旧链消息：楚军主线设定" in conversation_text
        assert "中链消息：补充人物关系" in conversation_text
        assert "新链消息：推进章节冲突" in conversation_text
def _current_room_owner(snapshot: dict) -> dict:
    owner_id = snapshot["current_room"]["owner_agent_id"]
    return next(agent for agent in snapshot["room_members"] if agent["agent_id"] == owner_id)


def _registered_owner_tool_names(runtime, agent_name: str) -> set[str]:
    agent = runtime.workspace.get_agent(agent_name)
    assert agent is not None

    owner_tool_names = (
        set(owner_tool_permissions_for("world_spirit_agent"))
        | set(owner_tool_permissions_for("outline_agent"))
        | set(owner_tool_permissions_for("director_agent"))
    )
    return {target.name for target in agent._call_targets if target.name in owner_tool_names}


def test_owner_runtime_tool_targets_are_narrowed_by_owner_role(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        runtime = app.state.studio._build_runtime(project_id)
        try:
            world_tools = _registered_owner_tool_names(runtime, "world_spirit_agent")
            outline_tools = _registered_owner_tool_names(runtime, "outline_agent")
            director_tools = _registered_owner_tool_names(runtime, "director_agent")

            assert world_tools == set(owner_tool_permissions_for("world_spirit_agent"))
            assert outline_tools == set(owner_tool_permissions_for("outline_agent"))
            assert director_tools == set(owner_tool_permissions_for("director_agent"))

            assert "approve_canon" in world_tools
            assert "approve_canon" not in outline_tools
            assert "approve_canon" not in director_tools
        finally:
            runtime.workspace.close()


def test_creative_agents_do_not_force_tool_choice_on_first_turn(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        created_specialist = client.post(
            f"/api/projects/{project_id}/agents",
            json={
                "name": "historical_consultant_agent",
                "label": "历史顾问",
                "description": "负责历史资料校验与制度考据。",
                "kind": "specialist",
            },
        )
        assert created_specialist.status_code == 200

        created_owner = client.post(
            f"/api/projects/{project_id}/agents",
            json={
                "name": "plot_architect_agent",
                "label": "剧情架构师",
                "description": "负责大型剧情结构、阶段目标与冲突推进。",
                "kind": "owner",
            },
        )
        assert created_owner.status_code == 200

        runtime = app.state.studio._build_runtime(project_id)
        try:
            assert runtime.workspace.get_agent("world_spirit_agent").force_tool_choice_on_first_turn is False
            assert runtime.workspace.get_agent("outline_agent").force_tool_choice_on_first_turn is False
            assert runtime.workspace.get_agent("director_agent").force_tool_choice_on_first_turn is False
            assert runtime.workspace.get_agent("chapter_writer_agent").force_tool_choice_on_first_turn is False
            assert runtime.workspace.get_agent("historical_consultant_agent").force_tool_choice_on_first_turn is False
            assert runtime.workspace.get_agent("plot_architect_agent").force_tool_choice_on_first_turn is False
            assert runtime.workspace.get_agent("acceptance_reviewer_agent").force_tool_choice_on_first_turn is True
        finally:
            runtime.workspace.close()


def test_snapshot_agent_permissions_are_structured_and_stage_specific(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        stage1_owner = _current_room_owner(snapshot)
        stage1_permissions = stage1_owner["permissions"]
        assert stage1_owner["name"] == "world_spirit_agent"
        assert isinstance(stage1_permissions["readable_resources"], list)
        assert isinstance(stage1_permissions["writable_resources"], list)
        assert stage1_permissions["readable_resources"]
        assert stage1_permissions["writable_resources"]

        readable_resource = stage1_permissions["readable_resources"][0]
        writable_resource = stage1_permissions["writable_resources"][0]
        assert isinstance(readable_resource, dict)
        assert isinstance(writable_resource, dict)
        assert {"key", "label", "description", "scope", "resource_kind", "supports_detail"} <= set(readable_resource)
        assert {"key", "label", "description", "scope", "resource_kind", "supports_detail"} <= set(writable_resource)
        assert any(resource["detail_key"] == "canon_entries" for resource in stage1_permissions["readable_resources"])
        assert any(resource["detail_key"] == "artifacts" for resource in stage1_permissions["writable_resources"])
        assert "approve_canon" in stage1_permissions["tool_permissions"]
        assert "list_skills" in stage1_permissions["tool_permissions"]
        assert "read_skill" in stage1_permissions["tool_permissions"]
        assert isinstance(stage1_permissions["tool_details"], list)
        assert [detail["name"] for detail in stage1_permissions["tool_details"]] == stage1_permissions["tool_permissions"]
        publish_canon_detail = next(
            detail for detail in stage1_permissions["tool_details"] if detail["name"] == "publish_canon"
        )
        assert publish_canon_detail["description"]
        assert publish_canon_detail["parameters"]["type"] == "object"
        assert {"category", "title", "content"} <= set(publish_canon_detail["parameters"]["properties"])
        assert publish_canon_detail["parameters"]["properties"]["category"]["enum"] == [
            "world",
            "rule",
            "faction",
            "character",
            "location",
            "history",
            "artifact",
            "theme",
            "other",
        ]
        query_canon_detail = next(detail for detail in stage1_permissions["tool_details"] if detail["name"] == "query_canon")
        assert query_canon_detail["parameters"]["properties"]["status"]["enum"] == ["proposed", "approved"]
        assert query_canon_detail["parameters"]["properties"]["category"]["enum"] == [
            "world",
            "rule",
            "faction",
            "character",
            "location",
            "history",
            "artifact",
            "theme",
            "other",
        ]
        save_artifact_detail = next(detail for detail in stage1_permissions["tool_details"] if detail["name"] == "save_artifact")
        assert save_artifact_detail["parameters"]["properties"]["kind"]["enum"] == [
            "outline",
            "chapter_plan",
            "director_notes",
            "chapter_brief",
            "chapter_script",
            "chapter_draft",
        ]
        assert save_artifact_detail["parameters"]["properties"]["room_stage"]["enum"] == [
            "stage1_world",
            "stage2_outline",
            "stage3_director",
        ]
        read_skill_detail = next(detail for detail in stage1_permissions["tool_details"] if detail["name"] == "read_skill")
        assert "novel_channel_workflow" in read_skill_detail["description"]
        assert "script_to_novel_conversion" in read_skill_detail["description"]
        assert "skill_name/filename" in read_skill_detail["parameters"]["properties"]["name"]["description"]
        assert stage1_permissions["permission_note"]

        activated = client.post(
            f"/api/projects/{project_id}/activate-room",
            json={"stage": "stage2_outline"},
        )
        assert activated.status_code == 200
        stage2_snapshot = activated.json()["snapshot"]

        stage2_owner = _current_room_owner(stage2_snapshot)
        stage2_permissions = stage2_owner["permissions"]
        assert stage2_owner["name"] == "outline_agent"
        assert "approve_canon" not in stage2_permissions["tool_permissions"]
        assert "publish_canon" in stage2_permissions["tool_permissions"]
        assert [detail["name"] for detail in stage2_permissions["tool_details"]] == stage2_permissions["tool_permissions"]
        assert stage1_permissions["tool_permissions"] != stage2_permissions["tool_permissions"]


def test_snapshot_owner_prompt_and_permissions_are_stage_specific(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        stage1_owner = _current_room_owner(snapshot)
        stage1_prompt = stage1_owner["effective_system_prompt"]
        assert stage1_prompt
        assert stage1_prompt == stage1_prompt.strip()
        assert "approve_canon" in stage1_prompt
        assert "[Prompt Packs]" in stage1_prompt
        assert "Source Refs Protocol" in stage1_prompt
        assert "{owner_coordination_guide}" not in stage1_prompt
        assert "{owner_staffing_guide}" not in stage1_prompt
        assert "{{" not in stage1_prompt
        assert "}}" not in stage1_prompt
        assert stage1_owner["permissions"]["tool_permissions"] == owner_tool_permissions_for(stage1_owner["name"])
        assert any(item["name"] == "source_refs_protocol" for item in stage1_owner["prompt_packs"])

        activated = client.post(
            f"/api/projects/{project_id}/activate-room",
            json={"stage": "stage2_outline"},
        )
        assert activated.status_code == 200
        stage2_snapshot = activated.json()["snapshot"]
        stage2_owner = _current_room_owner(stage2_snapshot)
        stage2_prompt = stage2_owner["effective_system_prompt"]
        assert stage2_prompt
        assert "chapter_plan" in stage2_prompt
        assert "approve_canon" not in stage2_prompt
        assert "{owner_coordination_guide}" not in stage2_prompt
        assert "{owner_staffing_guide}" not in stage2_prompt
        assert stage2_owner["permissions"]["tool_permissions"] == owner_tool_permissions_for(stage2_owner["name"])
        assert stage1_prompt != stage2_prompt

        activated = client.post(
            f"/api/projects/{project_id}/activate-room",
            json={"stage": "stage3_director"},
        )
        assert activated.status_code == 200
        stage3_snapshot = activated.json()["snapshot"]
        stage3_owner = _current_room_owner(stage3_snapshot)
        stage3_prompt = stage3_owner["effective_system_prompt"]
        assert stage3_prompt
        assert "review_story_state" in stage3_prompt
        assert "chapter_writer_agent" in stage3_prompt
        assert "{owner_coordination_guide}" not in stage3_prompt
        assert "{owner_staffing_guide}" not in stage3_prompt
        assert stage3_owner["permissions"]["tool_permissions"] == owner_tool_permissions_for(stage3_owner["name"])
        assert stage3_prompt != stage2_prompt


def test_snapshot_owner_exposes_prompt_patch_and_governance_signals(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        studio = client.app.state.studio
        services = studio.backend.services

        owner = services.agent_registry_service.get_agent_by_name(project_id, "world_spirit_agent")
        assert owner is not None

        governance_signals = {
            "source": "runtime_history",
            "target_agent_name": "world_spirit_agent",
            "target_room_stages": ["stage1_world"],
            "packet_scan_count": 12,
            "relevant_packet_count": 5,
            "tool_calls": {
                "list_project_agents": 1,
                "ensure_specialist_agent": 2,
                "create_project_agent": 0,
                "invite_agent_to_room": 1,
            },
            "negative_outcomes": {
                "review_rejected": 1,
                "stage_advance_blocked": 1,
                "rollback_received_total": 2,
                "rollback_received_open": 1,
            },
        }
        services.agent_evaluation_service.review_agent(
            project_id=project_id,
            agent_id=owner.agent_id,
            score=76,
            strengths="Keeps stage boundaries visible.",
            weaknesses="Still under-uses staffing on multi-domain requests.",
            recommendations="Check existing collaborators before answering long requests alone.",
            metadata={"governance_signals": governance_signals},
        )
        services.agent_evaluation_service.review_agent(
            project_id=project_id,
            agent_id=owner.agent_id,
            score=71,
            strengths="Still keeps stage boundaries visible.",
            weaknesses="Still delays staffing on multi-domain requests.",
            recommendations="Make staffing decisions explicit before answering alone.",
            metadata={"governance_signals": governance_signals},
        )
        services.agent_evaluation_service.optimize_agent(
            project_id=project_id,
            agent_id=owner.agent_id,
            extra_guidance="Keep staffing decisions visible in the room.",
            governance_signals=governance_signals,
        )

        latest_snapshot = studio.get_snapshot(project_id, room_stage="stage1_world")
        stage1_owner = _current_room_owner(latest_snapshot)

        assert stage1_owner["prompt_patch"]
        assert "[Project Prompt Patch]" in stage1_owner["prompt_patch"]
        assert "Keep staffing decisions visible in the room." in stage1_owner["prompt_patch"]
        assert stage1_owner["prompt_patch_source"] == "agent_optimizer_layer"
        assert stage1_owner["prompt_patch_updated_at"]
        assert stage1_owner["optimizer_report"]["optimizer_type"] == "independent_rule_layer_v1"
        assert stage1_owner["optimizer_report"]["low_score_summary"]["low_score_count"] == 2
        assert stage1_owner["optimizer_report"]["recommendations_by_target"]["code"]
        assert stage1_owner["optimizer_report"]["execution_summary"]["applied_layers"] == ["project_patch"]
        assert any(
            proposal["layer"] == "project_patch" and proposal["status"] == "applied"
            for proposal in stage1_owner["optimizer_report"]["layer_proposals"]
        )
        assert any(
            proposal["layer"] == "code" and proposal["status"] == "review_required"
            for proposal in stage1_owner["optimizer_report"]["layer_proposals"]
        )
        assert stage1_owner["optimizer_report_source"] == "agent_optimizer_layer"
        assert stage1_owner["optimizer_report_updated_at"]
        assert stage1_owner["governance_signals"]["tool_calls"]["ensure_specialist_agent"] == 2
        assert stage1_owner["governance_signals"]["negative_outcomes"]["rollback_received_total"] == 2
        assert stage1_owner["governance_signals"]["target_room_stages"] == ["stage1_world"]
        assert stage1_owner["governance_signals_updated_at"]
        assert "[Project Prompt Patch]" in stage1_owner["effective_system_prompt"]


def test_agent_experience_packs_can_be_listed_and_applied(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        owner = _current_room_owner(snapshot)

        available = client.get("/api/runtime/experience-packs")
        assert available.status_code == 200
        available_payload = available.json()["experience_packs"]
        available_names = {item["name"] for item in available_payload}
        assert "owner_collaboration_first" in available_names
        assert "structured_methodology_checklist" in available_names

        updated = client.post(
            f"/api/projects/{project_id}/agents/{owner['agent_id']}/experience-packs",
            json={
                "pack_names": ["owner_collaboration_first", "structured_methodology_checklist"],
                "replace": True,
                "source": "manual_curator",
            },
        )
        assert updated.status_code == 200
        updated_snapshot = updated.json()["snapshot"]
        updated_owner = _current_room_owner(updated_snapshot)

        assert updated_owner["experience_pack_source"] == "manual_curator"
        assert updated_owner["experience_pack_updated_at"]
        assert [item["name"] for item in updated_owner["experience_packs"]] == [
            "owner_collaboration_first",
            "structured_methodology_checklist",
        ]
        assert "Collaboration First" in updated_owner["effective_system_prompt"]
        assert "Structured Methodology Checklist" in updated_owner["effective_system_prompt"]
        assert "[Experience Packs]" in updated_owner["effective_system_prompt"]


def test_agent_experience_pack_proposal_can_be_reviewed_and_applied(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        owner = _current_room_owner(snapshot)
        studio = client.app.state.studio
        services = studio.backend.services

        services.agent_evaluation_service.review_agent(
            project_id=project_id,
            agent_id=owner["agent_id"],
            score=73,
            strengths="Keeps the room aligned.",
            weaknesses="Still lacks a clear methodology checklist for these tasks.",
            recommendations="Add reusable knowledge and checklist guidance before the next run.",
        )
        services.agent_evaluation_service.review_agent(
            project_id=project_id,
            agent_id=owner["agent_id"],
            score=69,
            strengths="Still keeps the room aligned.",
            weaknesses="The task still misses reusable experience and method prompts.",
            recommendations="Extract the repeated heuristic into a durable knowledge pack instead of another one-off note.",
        )

        optimized = client.post(
            f"/api/projects/{project_id}/agents/{owner['agent_id']}/optimize",
            json={"extra_guidance": ""},
        )
        assert optimized.status_code == 200
        optimized_snapshot = optimized.json()["snapshot"]
        optimized_owner = _current_room_owner(optimized_snapshot)
        pending_reviews = optimized_owner["experience_pack_reviews"]
        assert len(pending_reviews) == 1
        proposal_id = pending_reviews[0]["proposal_id"]
        assert pending_reviews[0]["status"] == "pending_review"
        assert pending_reviews[0]["suggested_pack_names"] == ["structured_methodology_checklist"]

        reviewed = client.post(
            f"/api/projects/{project_id}/agents/{owner['agent_id']}/experience-pack-proposals/{proposal_id}/review",
            json={
                "decision": "apply",
                "pack_names": ["structured_methodology_checklist"],
                "note": "Approved reusable methodology guidance.",
                "source": "experience_pack_curator",
            },
        )
        assert reviewed.status_code == 200
        reviewed_snapshot = reviewed.json()["snapshot"]
        reviewed_owner = _current_room_owner(reviewed_snapshot)
        assert reviewed_owner["experience_pack_source"] == "experience_pack_curator"
        assert [item["name"] for item in reviewed_owner["experience_packs"]] == ["structured_methodology_checklist"]
        assert reviewed_owner["experience_pack_reviews"][0]["status"] == "applied"
        assert reviewed_owner["optimizer_report"]["execution_summary"]["applied_layers"] == [
            "project_patch",
            "experience_pack",
        ]
        experience_layer = next(
            item
            for item in reviewed_owner["optimizer_report"]["layer_proposals"]
            if item["layer"] == "experience_pack"
        )
        assert experience_layer["status"] == "applied"
        assert experience_layer["review_status"] == "applied"
        assert "Structured Methodology Checklist" in reviewed_owner["effective_system_prompt"]


def test_agent_base_prompt_proposal_can_be_reviewed_and_applied(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        owner = _current_room_owner(snapshot)
        studio = client.app.state.studio
        services = studio.backend.services

        services.agent_evaluation_service.review_agent(
            project_id=project_id,
            agent_id=owner["agent_id"],
            score=74,
            strengths="Keeps the room active.",
            weaknesses="The current prompt still blurs role boundaries.",
            recommendations="Review the system prompt and tighten the stable instruction order.",
        )
        services.agent_evaluation_service.review_agent(
            project_id=project_id,
            agent_id=owner["agent_id"],
            score=70,
            strengths="Still keeps the room active.",
            weaknesses="The prompt wording still lets the owner drift across role boundaries.",
            recommendations="Audit the base prompt instead of only appending more temporary instructions.",
        )

        optimized = client.post(
            f"/api/projects/{project_id}/agents/{owner['agent_id']}/optimize",
            json={"extra_guidance": ""},
        )
        assert optimized.status_code == 200
        optimized_snapshot = optimized.json()["snapshot"]
        optimized_owner = _current_room_owner(optimized_snapshot)
        pending_reviews = optimized_owner["base_prompt_reviews"]
        assert len(pending_reviews) == 1
        proposal_id = pending_reviews[0]["proposal_id"]
        assert pending_reviews[0]["status"] == "pending_review"
        assert pending_reviews[0]["suggested_prompt_lines"]

        reviewed = client.post(
            f"/api/projects/{project_id}/agents/{owner['agent_id']}/base-prompt-proposals/{proposal_id}/review",
            json={
                "decision": "apply",
                "prompt_lines": ["Keep the stable role contract explicit before applying project-level adjustments."],
                "note": "Approved a stable base-layer reminder for prompt order.",
                "source": "base_prompt_curator",
            },
        )
        assert reviewed.status_code == 200
        reviewed_snapshot = reviewed.json()["snapshot"]
        reviewed_owner = _current_room_owner(reviewed_snapshot)
        assert reviewed_owner["base_prompt_supplement_source"] == "base_prompt_curator"
        assert reviewed_owner["base_prompt_supplement_updated_at"]
        assert "[Base Prompt Supplement]" in reviewed_owner["base_prompt_supplement"]
        assert reviewed_owner["base_prompt_reviews"][0]["status"] == "applied"
        assert reviewed_owner["optimizer_report"]["execution_summary"]["applied_layers"] == [
            "project_patch",
            "base_prompt_review",
        ]
        base_prompt_layer = next(
            item
            for item in reviewed_owner["optimizer_report"]["layer_proposals"]
            if item["layer"] == "base_prompt_review"
        )
        assert base_prompt_layer["status"] == "applied"
        assert base_prompt_layer["review_status"] == "applied"
        assert "Keep the stable role contract explicit before applying project-level adjustments." in reviewed_owner[
            "effective_system_prompt"
        ]


def test_room_stage_snapshot_query_is_read_only(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        assert snapshot["current_room"]["stage"] == "stage1_world"

        preview = client.get(f"/api/projects/{project_id}?room_stage=stage3_director")
        assert preview.status_code == 200
        preview_snapshot = preview.json()["snapshot"]
        assert preview_snapshot["current_room"]["stage"] == "stage3_director"

        refreshed = client.get(f"/api/projects/{project_id}")
        assert refreshed.status_code == 200
        refreshed_snapshot = refreshed.json()["snapshot"]
        assert refreshed_snapshot["current_room"]["stage"] == "stage1_world"


def test_hard_rollback_request_focuses_upstream_room_and_generates_acceptance_item(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        created_item = client.post(
            f"/api/projects/{project_id}/acceptance-items",
            json={
                "room_stage": "stage3_director",
                "title": "Director pass found a world gap",
                "supplemental_content": "Director feedback depends on a missing world rule.",
                "expected_result": "Clarify the upstream world rule before continuing.",
                "discussion_direction": "Send this back to the world room.",
                "acceptance_criteria": ["World rule must be explicit."],
            },
        )
        assert created_item.status_code == 200
        source_item_id = created_item.json()["item"]["item_id"]

        response = client.post(
            f"/api/projects/{project_id}/rollback-requests",
            json={
                "source_room_stage": "stage3_director",
                "target_room_stage": "stage1_world",
                "severity": "hard",
                "reason": "World rules are still ambiguous.",
                "expected_fix": "Define the missing rule and update the canon-facing guidance.",
                "source_acceptance_item_id": source_item_id,
                "source_chain_id": chain_id,
            },
        )
        assert response.status_code == 200
        payload = response.json()
        rollback_request = payload["rollback_request"]

        assert rollback_request["severity"] == "hard"
        assert rollback_request["status"] == "open"
        assert rollback_request["source_room_stage"] == "stage3_director"
        assert rollback_request["target_room_stage"] == "stage1_world"
        assert rollback_request["target_acceptance_item_id"]

        snapshot = payload["snapshot"]
        assert snapshot["current_room"]["stage"] == "stage1_world"
        assert snapshot["rollback_summary"]["blocking_target_room_stage"] == "stage1_world"
        assert snapshot["workflow"]["rollback_summary"]["open_hard"] == 1
        assert snapshot["workflow"]["can_generate_chapter"] is False

        rollback_items = [
            item
            for item in snapshot["acceptance_items_by_room"]["stage1_world"]
            if item["item_id"] == rollback_request["target_acceptance_item_id"]
        ]
        assert len(rollback_items) == 1
        assert rollback_items[0]["source_type"] == "rollback"
        assert rollback_items[0]["status"] == "pending"
        assert rollback_items[0]["is_current"] is True

        activate = client.post(
            f"/api/projects/{project_id}/activate-room",
            json={"stage": "stage3_director"},
        )
        assert activate.status_code == 200
        assert activate.json()["blocked_by_rollback"] is True
        assert activate.json()["stage"] == "stage1_world"

        latest = client.get(f"/api/projects/{project_id}")
        assert latest.status_code == 200
        assert latest.json()["snapshot"]["current_room"]["stage"] == "stage1_world"


def test_resolving_hard_rollback_unblocks_focus_and_archives_generated_item(tmp_path: Path):
    app = build_live_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]

        created_item = client.post(
            f"/api/projects/{project_id}/acceptance-items",
            json={
                "room_stage": "stage3_director",
                "title": "Director pass found another gap",
                "supplemental_content": "The upstream room needs another pass.",
                "expected_result": "Add the missing world constraint.",
                "discussion_direction": "Pause the director room until upstream is fixed.",
                "acceptance_criteria": ["Constraint is documented."],
            },
        )
        assert created_item.status_code == 200
        source_item_id = created_item.json()["item"]["item_id"]

        created_rollback = client.post(
            f"/api/projects/{project_id}/rollback-requests",
            json={
                "source_room_stage": "stage3_director",
                "target_room_stage": "stage1_world",
                "severity": "hard",
                "reason": "The upstream rule is still missing.",
                "expected_fix": "Document the rule and align the upstream checklist.",
                "source_acceptance_item_id": source_item_id,
            },
        )
        assert created_rollback.status_code == 200
        rollback_request = created_rollback.json()["rollback_request"]

        resolved = client.post(
            f"/api/projects/{project_id}/rollback-requests/{rollback_request['rollback_id']}/resolve",
            json={"resolution_note": "Upstream fix was accepted."},
        )
        assert resolved.status_code == 200
        payload = resolved.json()

        assert payload["rollback_request"]["status"] == "resolved"
        assert payload["rollback_request"]["resolution_note"] == "Upstream fix was accepted."
        assert payload["snapshot"]["current_room"]["stage"] == "stage3_director"
        assert payload["snapshot"]["rollback_summary"]["open_hard"] == 0
        assert payload["snapshot"]["workflow"]["rollback_summary"]["blocking_target_room_stage"] is None

        rollback_items = [
            item
            for item in payload["snapshot"]["acceptance_items_by_room"]["stage1_world"]
            if item["item_id"] == rollback_request["target_acceptance_item_id"]
        ]
        assert len(rollback_items) == 1
        assert rollback_items[0]["status"] == "archived"

        latest = client.get(f"/api/projects/{project_id}")
        assert latest.status_code == 200
        assert latest.json()["snapshot"]["current_room"]["stage"] == "stage3_director"


def test_completing_rollback_item_via_tool_call_auto_resolves_and_returns_focus_downstream(tmp_path: Path):
    app = build_complete_rollback_item_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        created_item = client.post(
            f"/api/projects/{project_id}/acceptance-items",
            json={
                "room_stage": "stage3_director",
                "title": "Director found an upstream world issue",
                "supplemental_content": "The world rule is still incomplete.",
                "expected_result": "Clarify the upstream rule.",
                "discussion_direction": "Send it back to stage1_world.",
                "acceptance_criteria": ["The upstream rule is explicit."],
            },
        )
        assert created_item.status_code == 200
        source_item_id = created_item.json()["item"]["item_id"]

        created_rollback = client.post(
            f"/api/projects/{project_id}/rollback-requests",
            json={
                "source_room_stage": "stage3_director",
                "target_room_stage": "stage1_world",
                "severity": "hard",
                "reason": "The upstream world rule is missing.",
                "expected_fix": "Document the missing world rule.",
                "source_acceptance_item_id": source_item_id,
            },
        )
        assert created_rollback.status_code == 200
        rollback_request = created_rollback.json()["rollback_request"]
        rollback_item_id = rollback_request["target_acceptance_item_id"]

        studio = client.app.state.studio
        saved = studio.backend.services.acceptance_checklist_service.save_result(
            item_id=rollback_item_id,
            result_type="note",
            title="Upstream fix",
            summary="The missing world rule is now explicit.",
            content="The upstream world rule has been documented and aligned with the current guidance.",
        )
        reviewed = studio.backend.services.acceptance_checklist_service.review_result(
            rollback_item_id,
            review_score=92,
            review_passed=True,
            review_reason="The upstream fix now satisfies the rollback requirement.",
            review_gaps=[],
        )
        assert saved.result_id
        assert reviewed.review_passed is True

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "请直接完结这条上游返工项。",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
                "acceptance_item_id": rollback_item_id,
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["reply"] == "上游修复项已完成，可以回到下游继续。"
        assert payload["snapshot"]["current_room"]["stage"] == "stage3_director"
        assert payload["snapshot"]["rollback_summary"]["open_hard"] == 0
        assert payload["snapshot"]["workflow"]["rollback_summary"]["blocking_target_room_stage"] is None

        rollback_items = [
            item
            for item in payload["snapshot"]["acceptance_items_by_room"]["stage1_world"]
            if item["item_id"] == rollback_item_id
        ]
        assert len(rollback_items) == 1
        assert rollback_items[0]["status"] == "archived"


def test_creating_rollback_request_via_tool_call_links_current_acceptance_item_and_refocuses_upstream(tmp_path: Path):
    app = build_create_rollback_request_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        created_item = client.post(
            f"/api/projects/{project_id}/acceptance-items",
            json={
                "room_stage": "stage3_director",
                "title": "Director found an upstream gap",
                "supplemental_content": "A required world rule is still missing.",
                "expected_result": "Send the issue back to stage1_world.",
                "discussion_direction": "Block downstream work until the world rule is explicit.",
                "acceptance_criteria": ["The world rule is documented upstream."],
            },
        )
        assert created_item.status_code == 200
        source_item_id = created_item.json()["item"]["item_id"]

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": "Please create a hard rollback request for the missing world rule.",
                "chain_id": chain_id,
                "room_stage": "stage3_director",
                "acceptance_item_id": source_item_id,
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["reply"] == "Rollback request created. Resume upstream fixes first."
        assert payload["snapshot"]["current_room"]["stage"] == "stage1_world"
        assert payload["snapshot"]["rollback_summary"]["open_hard"] == 1
        assert payload["snapshot"]["workflow"]["rollback_summary"]["blocking_target_room_stage"] == "stage1_world"

        rollback_requests = payload["snapshot"]["rollback_requests"]
        assert len(rollback_requests) == 1
        rollback_request = rollback_requests[0]
        assert rollback_request["status"] == "open"
        assert rollback_request["severity"] == "hard"
        assert rollback_request["source_room_stage"] == "stage3_director"
        assert rollback_request["target_room_stage"] == "stage1_world"
        assert rollback_request["source_acceptance_item_id"] == source_item_id
        assert rollback_request["target_acceptance_item_id"]

        rollback_items = [
            item
            for item in payload["snapshot"]["acceptance_items_by_room"]["stage1_world"]
            if item["item_id"] == rollback_request["target_acceptance_item_id"]
        ]
        assert len(rollback_items) == 1
        assert rollback_items[0]["source_type"] == "rollback"
        assert rollback_items[0]["status"] == "pending"


def test_resolving_rollback_request_via_tool_call_resumes_source_room(tmp_path: Path):
    app = build_resolve_rollback_request_test_app(tmp_path)

    with TestClient(app) as client:
        snapshot = create_project(client)
        project_id = snapshot["project"]["project_id"]
        chain_id = snapshot["chain_id"]

        created_item = client.post(
            f"/api/projects/{project_id}/acceptance-items",
            json={
                "room_stage": "stage3_director",
                "title": "Director found another upstream gap",
                "supplemental_content": "The world-stage requirement is incomplete.",
                "expected_result": "Close the rollback after upstream acceptance.",
                "discussion_direction": "Return to stage3_director after the rollback is resolved.",
                "acceptance_criteria": ["The upstream rule is accepted and the rollback is closed."],
            },
        )
        assert created_item.status_code == 200
        source_item_id = created_item.json()["item"]["item_id"]

        created_rollback = client.post(
            f"/api/projects/{project_id}/rollback-requests",
            json={
                "source_room_stage": "stage3_director",
                "target_room_stage": "stage1_world",
                "severity": "hard",
                "reason": "The upstream world rule is still incomplete.",
                "expected_fix": "Document the missing world rule.",
                "source_acceptance_item_id": source_item_id,
            },
        )
        assert created_rollback.status_code == 200
        rollback_request = created_rollback.json()["rollback_request"]

        response = client.post(
            f"/api/projects/{project_id}/chat",
            json={
                "message": f"Please resolve rollback_id={rollback_request['rollback_id']} after the accepted upstream fix.",
                "chain_id": chain_id,
                "room_stage": "stage1_world",
            },
        )
        assert response.status_code == 200
        payload = response.json()

        assert payload["reply"] == "Rollback resolved. Downstream work can continue."
        assert payload["snapshot"]["current_room"]["stage"] == "stage3_director"
        assert payload["snapshot"]["rollback_summary"]["open_hard"] == 0
        assert payload["snapshot"]["workflow"]["rollback_summary"]["blocking_target_room_stage"] is None

        rollback_requests = payload["snapshot"]["rollback_requests"]
        assert len(rollback_requests) == 1
        assert rollback_requests[0]["rollback_id"] == rollback_request["rollback_id"]
        assert rollback_requests[0]["status"] == "resolved"
        assert rollback_requests[0]["resolution_note"] == "The upstream fix has been accepted."

        rollback_items = [
            item
            for item in payload["snapshot"]["acceptance_items_by_room"]["stage1_world"]
            if item["item_id"] == rollback_request["target_acceptance_item_id"]
        ]
        assert len(rollback_items) == 1
        assert rollback_items[0]["status"] == "archived"
