from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re
from typing import Any, Callable, cast

from agentflow import (
    Agent,
    AllModelPlugin,
    BaseLLM,
    ContextRolloverPlugin,
    HistoryQueryProcessor,
    InfoManager,
    LLMConfig,
    SkillCatalogProcessor,
    SkillReadProcessor,
    ReasoningFilterPlugin,
    build_llm_from_config,
    load_env_values,
)

from ..domain.models import AgentProfile
from .base_prompt_supplements import extract_base_prompt_supplement
from .experience_packs import extract_experience_pack_refs, render_experience_pack_layer
from .prompt_packs import extract_prompt_pack_refs, render_prompt_pack_layer
from .prompt_patches import compose_prompt, extract_prompt_patch
from .prompt_loader import (
    configure_prompt_dir_override,
    resolve_builtin_prompt,
    resolve_registered_owner_prompt,
    resolve_registered_specialist_prompt,
)
from .skills import runtime_skill_roots

SPECIALIST_TOOL_PERMISSIONS = [
    "read_skill",
    "query_content_documents",
    "read_content_document",
    "query_related_content",
    "save_entity_doc",
    "save_state_sheet",
    "save_production_doc",
    "publish_consensus_doc",
    "query_canon",
    "load_latest_artifact",
    "save_artifact",
    "save_acceptance_result",
    "summarize_project_state",
    "query_character_profiles",
    "upsert_character_profile",
    "query_foreshadows",
    "resolve_foreshadow",
    "review_story_state",
    "query_history",
    "query_discussion",
]

OWNER_TOOL_PERMISSIONS = SPECIALIST_TOOL_PERMISSIONS + [
    "publish_canon",
    "approve_canon",
    "publish_foreshadow",
    "review_acceptance_result",
    "complete_acceptance_item",
    "create_rollback_request",
    "resolve_rollback_request",
    "list_project_agents",
    "create_project_agent",
    "ensure_specialist_agent",
    "review_project_agent",
    "optimize_project_agent",
    "invite_agent_to_room",
    "list_project_rooms",
    "advance_story_stage",
    "convene_discussion",
    "invite_specialist",
    "conclude_discussion",
]

STRUCTURED_READABLE_RESOURCES = [
    {
        "key": "canon_entries",
        "label": "项目设定（Canon）",
        "description": "查看当前项目内已确认与待确认的设定条目。",
        "scope": "project",
        "resource_kind": "canon",
        "supports_detail": True,
        "detail_key": "canon_entries",
    },
    {
        "key": "artifacts",
        "label": "项目产物（Artifacts）",
        "description": "查看大纲、章节计划、导演笔记、章节 brief、剧本稿与小说正文等产物。",
        "scope": "project",
        "resource_kind": "artifact",
        "supports_detail": True,
        "detail_key": "artifacts",
    },
    {
        "key": "characters",
        "label": "角色档案",
        "description": "查看角色定位、摘要、状态与最近维护结果。",
        "scope": "project",
        "resource_kind": "character",
        "supports_detail": True,
        "detail_key": "characters",
    },
    {
        "key": "foreshadows",
        "label": "伏笔状态",
        "description": "查看项目内伏笔与回收状态，避免推进中断线。",
        "scope": "project",
        "resource_kind": "foreshadow",
        "supports_detail": True,
        "detail_key": "foreshadows",
    },
    {
        "key": "history",
        "label": "历史记录",
        "description": "查看频道与项目内的近期活动、消息与链路来源。",
        "scope": "project",
        "resource_kind": "history",
        "supports_detail": True,
        "detail_key": "history",
    },
    {
        "key": "workflow",
        "label": "工作流摘要",
        "description": "查看 workflow、推荐动作、章节 gate 与频道推进状态。",
        "scope": "project",
        "resource_kind": "workflow",
        "supports_detail": True,
        "detail_key": "workflow",
    },
]

STRUCTURED_WRITABLE_RESOURCES = [
    {
        "key": "canon_write",
        "label": "设定条目写入",
        "description": "可新增、更新并在权限范围内确认设定条目。",
        "scope": "project",
        "resource_kind": "canon",
        "supports_detail": True,
        "detail_key": "canon_entries",
    },
    {
        "key": "artifact_write",
        "label": "项目产物写入",
        "description": "可写入 outline、chapter plan、director notes、chapter brief、chapter script 与 chapter draft。",
        "scope": "project",
        "resource_kind": "artifact",
        "supports_detail": True,
        "detail_key": "artifacts",
    },
    {
        "key": "character_write",
        "label": "角色档案写入",
        "description": "可创建或更新角色档案，维护角色摘要与状态。",
        "scope": "project",
        "resource_kind": "character",
        "supports_detail": True,
        "detail_key": "characters",
    },
    {
        "key": "foreshadow_write",
        "label": "伏笔状态写入",
        "description": "可登记新的伏笔，并维护伏笔推进与回收状态。",
        "scope": "project",
        "resource_kind": "foreshadow",
        "supports_detail": True,
        "detail_key": "foreshadows",
    },
]

BASE_OWNER_TOOL_PERMISSIONS = SPECIALIST_TOOL_PERMISSIONS + [
    "list_skills",
    "publish_canon",
    "publish_foreshadow",
    "review_acceptance_result",
    "complete_acceptance_item",
    "create_rollback_request",
    "resolve_rollback_request",
    "list_project_agents",
    "create_project_agent",
    "ensure_specialist_agent",
    "invite_agent_to_room",
    "list_project_rooms",
    "advance_story_stage",
    "convene_discussion",
    "invite_specialist",
    "conclude_discussion",
]

WORLD_OWNER_TOOL_PERMISSIONS = BASE_OWNER_TOOL_PERMISSIONS + ["approve_canon"]
OUTLINE_OWNER_TOOL_PERMISSIONS = list(BASE_OWNER_TOOL_PERMISSIONS)
DIRECTOR_OWNER_TOOL_PERMISSIONS = list(BASE_OWNER_TOOL_PERMISSIONS)


def owner_tool_permissions_for(agent_name: str | None) -> list[str]:
    if agent_name == "world_spirit_agent":
        return list(WORLD_OWNER_TOOL_PERMISSIONS)
    if agent_name == "outline_agent":
        return list(OUTLINE_OWNER_TOOL_PERMISSIONS)
    if agent_name == "director_agent":
        return list(DIRECTOR_OWNER_TOOL_PERMISSIONS)
    return list(BASE_OWNER_TOOL_PERMISSIONS)


def _merge_unique_names(*groups: list[str] | tuple[str, ...]) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    for group in groups:
        for item in group:
            normalized = str(item or "").strip()
            if not normalized or normalized in seen:
                continue
            merged.append(normalized)
            seen.add(normalized)
    return merged


def default_prompt_pack_refs_for_profile(profile: AgentProfile) -> list[str]:
    if profile.name == "user_proxy_agent":
        return []

    refs = ["source_refs_protocol"]
    if profile.kind == "owner":
        refs.append("content_network_routing")
        refs.append("tool_memory/owner_workflow_tools")
        refs.append("hosted_discussion_protocol")
    elif profile.name == "chapter_writer_agent":
        refs.append("content_network_routing")
        refs.append("tool_memory/chapter_writer_tools")
        refs.append("hosted_discussion_protocol")
    elif profile.name == "acceptance_reviewer_agent":
        refs.append("content_network_routing")
        refs.append("tool_memory/acceptance_reviewer_tools")
    elif profile.kind == "specialist":
        refs.append("specialist_collaboration_protocol")
    return refs


def _schema_to_tool_detail(tool_name: str, schema: dict[str, Any] | None) -> dict[str, Any]:
    function_block = schema.get("function") if isinstance(schema, dict) else None
    parameters = function_block.get("parameters") if isinstance(function_block, dict) else None
    return {
        "name": str(function_block.get("name") or tool_name) if isinstance(function_block, dict) else tool_name,
        "description": str(function_block.get("description") or "").strip() if isinstance(function_block, dict) else "",
        "parameters": parameters if isinstance(parameters, dict) else {"type": "object", "properties": {}},
    }


@lru_cache(maxsize=8)
def _tool_detail_catalog(skill_roots_key: tuple[str, ...]) -> dict[str, dict[str, Any]]:
    from .product_processors import (
        AdvanceStoryStageProcessor,
        ApproveCanonProcessor,
        CompleteAcceptanceItemProcessor,
        ConcludeDiscussionProcessor,
        ConveneDiscussionProcessor,
        CreateProjectAgentProcessor,
        CreateRollbackRequestProcessor,
        EnsureSpecialistAgentProcessor,
        InviteAgentToRoomProcessor,
        InviteSpecialistProcessor,
        ListProjectAgentsProcessor,
        ListProjectRoomsProcessor,
        LoadLatestArtifactProcessor,
        OptimizeProjectAgentProcessor,
        PublishConsensusDocProcessor,
        PublishCanonProcessor,
        PublishForeshadowProcessor,
        QueryContentDocumentsProcessor,
        QueryCanonProcessor,
        QueryCharacterProfilesProcessor,
        QueryDiscussionProcessor,
        QueryForeshadowsProcessor,
        QueryRelatedContentProcessor,
        ReadContentDocumentProcessor,
        ResolveForeshadowProcessor,
        ResolveRollbackRequestProcessor,
        ReviewAcceptanceResultProcessor,
        ReviewRoomStageProcessor,
        ReviewProjectAgentProcessor,
        ReviewStoryStateProcessor,
        SaveAcceptanceResultProcessor,
        SaveArtifactProcessor,
        SaveEntityDocProcessor,
        SaveProductionDocProcessor,
        SaveStateSheetProcessor,
        SummarizeProjectStateProcessor,
        UpsertCharacterProfileProcessor,
    )

    dummy_services = cast(Any, None)
    dummy_project_id = "__tool_catalog__"
    processors = [
        PublishCanonProcessor(dummy_services, dummy_project_id),
        QueryCanonProcessor(dummy_services, dummy_project_id),
        ApproveCanonProcessor(dummy_services, dummy_project_id),
        SkillCatalogProcessor(skill_roots=list(skill_roots_key)),
        SkillReadProcessor(skill_roots=list(skill_roots_key)),
        QueryContentDocumentsProcessor(dummy_services, dummy_project_id),
        ReadContentDocumentProcessor(dummy_services, dummy_project_id),
        QueryRelatedContentProcessor(dummy_services, dummy_project_id),
        SaveEntityDocProcessor(dummy_services, dummy_project_id),
        SaveStateSheetProcessor(dummy_services, dummy_project_id),
        SaveProductionDocProcessor(dummy_services, dummy_project_id),
        PublishConsensusDocProcessor(dummy_services, dummy_project_id),
        SaveArtifactProcessor(dummy_services, dummy_project_id),
        SaveAcceptanceResultProcessor(dummy_services, dummy_project_id),
        ReviewAcceptanceResultProcessor(dummy_services, dummy_project_id),
        ReviewRoomStageProcessor(dummy_services, dummy_project_id),
        CompleteAcceptanceItemProcessor(dummy_services, dummy_project_id),
        CreateRollbackRequestProcessor(dummy_services, dummy_project_id),
        ResolveRollbackRequestProcessor(dummy_services, dummy_project_id),
        LoadLatestArtifactProcessor(dummy_services, dummy_project_id),
        SummarizeProjectStateProcessor(dummy_services, dummy_project_id),
        UpsertCharacterProfileProcessor(dummy_services, dummy_project_id),
        QueryCharacterProfilesProcessor(dummy_services, dummy_project_id),
        PublishForeshadowProcessor(dummy_services, dummy_project_id),
        QueryForeshadowsProcessor(dummy_services, dummy_project_id),
        ResolveForeshadowProcessor(dummy_services, dummy_project_id),
        ListProjectAgentsProcessor(dummy_services, dummy_project_id),
        CreateProjectAgentProcessor(dummy_services, dummy_project_id),
        EnsureSpecialistAgentProcessor(dummy_services, dummy_project_id),
        ReviewProjectAgentProcessor(dummy_services, dummy_project_id),
        OptimizeProjectAgentProcessor(dummy_services, dummy_project_id),
        InviteAgentToRoomProcessor(dummy_services, dummy_project_id),
        ListProjectRoomsProcessor(dummy_services, dummy_project_id),
        ReviewStoryStateProcessor(dummy_services, dummy_project_id),
        AdvanceStoryStageProcessor(dummy_services, dummy_project_id),
        ConveneDiscussionProcessor(dummy_services, dummy_project_id),
        InviteSpecialistProcessor(dummy_services, dummy_project_id),
        ConcludeDiscussionProcessor(dummy_services, dummy_project_id),
        QueryDiscussionProcessor(dummy_services, dummy_project_id),
        HistoryQueryProcessor(manager=InfoManager()),
    ]
    catalog: dict[str, dict[str, Any]] = {}
    for processor in processors:
        schema = processor.get_schema()
        catalog[processor.name] = _schema_to_tool_detail(processor.name, schema)
    return catalog


def _clone_permission_resources(resources: list[dict[str, object]]) -> list[dict[str, object]]:
    return [dict(item) for item in resources]
@dataclass
class AgentRuntimeConfig:
    llm_config: LLMConfig
    mode_label: str
    mode_source: str
    llm_factory: Callable[[str, LLMConfig], BaseLLM] | None = None


def _extract_model_candidates(env_path: Path | None, env_values: dict[str, str]) -> list[str]:
    explicit = env_values.get("MODEL_CANDIDATES") or env_values.get("MODEL_FALLBACKS")
    if explicit:
        values = [item.strip() for item in re.split(r"[,\s]+", explicit) if item.strip()]
        ordered: list[str] = []
        seen: set[str] = set()
        for item in [env_values.get("MODEL_ID"), *values]:
            if item and item not in seen:
                ordered.append(item)
                seen.add(item)
        return ordered

    if env_path and env_path.exists():
        text = env_path.read_text(encoding="utf-8")
        for line in text.splitlines():
            if not line.strip().startswith("MODEL_ID"):
                continue
            _, _, comment = line.partition("#")
            comment_values = [item.strip() for item in re.split(r"[,\s]+", comment) if item.strip()]
            ordered = []
            seen = set()
            for item in [env_values.get("MODEL_ID"), *comment_values]:
                if item and item not in seen:
                    ordered.append(item)
                    seen.add(item)
            return ordered

    primary = env_values.get("MODEL_ID")
    return [primary] if primary else []


def resolve_agent_runtime_config(
    *,
    env_path: Path | None = None,
    llm_factory: Callable[[str, LLMConfig], BaseLLM] | None = None,
) -> AgentRuntimeConfig:
    env_values = load_env_values(env_path)
    configure_prompt_dir_override(env_values.get("AGENTWORLD_PROMPT_DIR"))

    if llm_factory is not None:
        fake_config = LLMConfig(
            provider="openai",
            model="test-openai-compatible",
            api_key="test-key",
            base_url="http://test.invalid",
            temperature=0.0,
            max_tokens=1600,
        )
        return AgentRuntimeConfig(
            llm_config=fake_config,
            mode_label=f"provider:{fake_config.model}",
            mode_source="custom llm factory",
            llm_factory=llm_factory,
        )

    required = ["API_KEY", "BASE_URL", "MODEL_ID"]
    missing = [key for key in required if not env_values.get(key)]
    if missing:
        env_hint = f" Checked env file: {env_path}." if env_path is not None else ""
        raise ValueError(
            "Live runtime requires API_KEY / BASE_URL / MODEL_ID."
            f" Missing: {', '.join(missing)}.{env_hint}"
        )

    model_candidates = _extract_model_candidates(env_path, env_values)
    llm_config = LLMConfig(
        provider="openai",
        model=model_candidates[0],
        api_key=env_values["API_KEY"],
        base_url=env_values["BASE_URL"],
        temperature=0.0,
        max_tokens=1600,
        extra={
            "fallback_models": model_candidates[1:],
            "request_timeout": 45.0,
        },
    )
    return AgentRuntimeConfig(
        llm_config=llm_config,
        mode_label=f"provider:{llm_config.model}",
        mode_source=f"OpenAI-compatible model via {env_path or 'environment'}",
        llm_factory=None,
    )


def _build_llm(runtime_config: AgentRuntimeConfig, agent_name: str) -> BaseLLM:
    if runtime_config.llm_factory is not None:
        return runtime_config.llm_factory(agent_name, runtime_config.llm_config)
    return build_llm_from_config(runtime_config.llm_config)


def _base_agent(
    name: str,
    description: str,
    prompt: str,
    runtime_config: AgentRuntimeConfig,
    *,
    force_tool_choice_on_first_turn: bool = False,
) -> Agent:
    agent = Agent(
        name,
        llm=_build_llm(runtime_config, name),
        llm_config=runtime_config.llm_config,
        system_prompt=prompt,
        stream_mode=True,
        description=description,
        force_tool_choice_on_first_turn=force_tool_choice_on_first_turn,
    )
    agent.add_plugin(AllModelPlugin())
    agent.add_plugin(ReasoningFilterPlugin())
    agent.add_plugin(ContextRolloverPlugin())
    return agent


def _require_builtin_prompt(agent_name: str) -> str:
    prompt = resolve_builtin_prompt(agent_name)
    if prompt is None:
        raise ValueError(f"No builtin prompt configured for agent: {agent_name}")
    return prompt


def build_world_spirit_agent(runtime_config: AgentRuntimeConfig) -> Agent:
    return _base_agent(
        "world_spirit_agent",
        "Stage-one owner agent coordinating canon proposals, confirmation, and handoff to outline planning.",
        _require_builtin_prompt("world_spirit_agent"),
        runtime_config,
    )


def build_outline_agent(runtime_config: AgentRuntimeConfig) -> Agent:
    return _base_agent(
        "outline_agent",
        "Stage-two owner agent for outline, chapter plan, and structural progression.",
        _require_builtin_prompt("outline_agent"),
        runtime_config,
    )


def build_director_agent(runtime_config: AgentRuntimeConfig) -> Agent:
    return _base_agent(
        "director_agent",
        "Stage-three owner agent coordinating specialists, director notes, and chapter execution.",
        _require_builtin_prompt("director_agent"),
        runtime_config,
    )


def build_chapter_writer_agent(runtime_config: AgentRuntimeConfig) -> Agent:
    return _base_agent(
        "chapter_writer_agent",
        "Chapter writer specialist that produces chapter briefs, chapter scripts, and chapter drafts.",
        _require_builtin_prompt("chapter_writer_agent"),
        runtime_config,
    )


def build_user_proxy_agent(runtime_config: AgentRuntimeConfig) -> Agent:
    agent = Agent(
        "user_proxy_agent",
        llm=_build_llm(runtime_config, "user_proxy_agent"),
        llm_config=runtime_config.llm_config,
        system_prompt=_require_builtin_prompt("user_proxy_agent"),
        stream_mode=False,
        description="Simulates user intent and drafts concrete user-style requests during auto-run.",
        force_tool_choice_on_first_turn=False,
    )
    agent.add_plugin(AllModelPlugin())
    agent.add_plugin(ReasoningFilterPlugin())
    agent.add_plugin(ContextRolloverPlugin())
    return agent


def build_acceptance_reviewer_agent(runtime_config: AgentRuntimeConfig) -> Agent:
    agent = Agent(
        "acceptance_reviewer_agent",
        llm=_build_llm(runtime_config, "acceptance_reviewer_agent"),
        llm_config=runtime_config.llm_config,
        system_prompt=_require_builtin_prompt("acceptance_reviewer_agent"),
        stream_mode=True,
        description="Shared reviewer agent that scores and verifies acceptance-item results before completion.",
        force_tool_choice_on_first_turn=True,
    )
    agent.add_plugin(AllModelPlugin())
    agent.add_plugin(ReasoningFilterPlugin())
    agent.add_plugin(ContextRolloverPlugin())
    return agent


def resolve_agent_prompt(profile: AgentProfile) -> str:
    explicit = (profile.system_prompt or "").strip()
    if explicit:
        base_prompt = explicit
    else:
        builtin = resolve_builtin_prompt(profile.name)
        if builtin is not None:
            base_prompt = builtin
        elif profile.kind == "owner":
            base_prompt = resolve_registered_owner_prompt(profile.label)
        else:
            base_prompt = resolve_registered_specialist_prompt(profile.label)
    prompt_with_base_review = compose_prompt(base_prompt, extract_base_prompt_supplement(profile.metadata))
    prompt_with_prompt_packs = compose_prompt(
        prompt_with_base_review,
        render_prompt_pack_layer(
            _merge_unique_names(default_prompt_pack_refs_for_profile(profile), extract_prompt_pack_refs(profile.metadata))
        ),
    )
    prompt_with_experience = compose_prompt(
        prompt_with_prompt_packs,
        render_experience_pack_layer(extract_experience_pack_refs(profile.metadata)),
    )
    return compose_prompt(prompt_with_experience, extract_prompt_patch(profile.metadata))


def describe_agent_permissions(profile: AgentProfile) -> dict[str, object]:
    if profile.name == "user_proxy_agent":
        tools = list(SPECIALIST_TOOL_PERMISSIONS)
    elif profile.name == "acceptance_reviewer_agent":
        tools = [
            "query_content_documents",
            "read_content_document",
            "query_related_content",
            "query_canon",
            "load_latest_artifact",
            "summarize_project_state",
            "query_character_profiles",
            "query_foreshadows",
            "query_history",
            "review_acceptance_result",
            "review_room_stage",
        ]
    elif profile.kind == "owner":
        tools = owner_tool_permissions_for(profile.name)
    elif profile.kind == "specialist":
        tools = list(SPECIALIST_TOOL_PERMISSIONS)
    else:
        tools = []
    tool_detail_catalog = _tool_detail_catalog(tuple(runtime_skill_roots()))
    tool_details = [
        deepcopy(
            tool_detail_catalog.get(tool_name)
            or {
                "name": tool_name,
                "description": "",
                "parameters": {"type": "object", "properties": {}},
            }
        )
        for tool_name in tools
    ]

    if profile.name == "world_spirit_agent":
        delegation = ["outline_agent", "director_agent", "项目内 specialist 协作者"]
    elif profile.name == "outline_agent":
        delegation = ["director_agent", "项目内 specialist 协作者"]
    elif profile.name == "director_agent":
        delegation = ["chapter_writer_agent", "项目内 specialist 协作者"]
    elif profile.kind == "owner":
        delegation = ["outline_agent", "director_agent", "chapter_writer_agent", "项目内 specialist 协作者"]
    else:
        delegation = []

    if profile.kind in {"owner", "specialist"} or profile.name in {"user_proxy_agent", "acceptance_reviewer_agent"}:
        readable_resources = _clone_permission_resources(STRUCTURED_READABLE_RESOURCES)
        writable_resources = _clone_permission_resources(STRUCTURED_WRITABLE_RESOURCES)
    else:
        readable_resources = [
            {
                "key": "system_only",
                "label": "系统流程",
                "description": "仅参与系统服务流程，不直接参与频道创作执行。",
                "scope": "system",
                "resource_kind": "system",
                "supports_detail": False,
                "detail_key": None,
            }
        ]
        writable_resources = []

    return {
        "tool_permissions": tools,
        "tool_details": tool_details,
        "delegation_permissions": delegation,
        "readable_resources": readable_resources,
        "writable_resources": writable_resources,
        "file_access_scope": [
            "当前运行时未开放本地文件系统读写工具。",
            "可访问内容仅限项目内结构化数据（设定、产物、角色、伏笔、历史消息）以及受控 skill 资料库。",
        ],
        "permission_note": "以下为该 Agent 在当前项目运行时下的可调用能力范围。",
    }


def build_registered_agent(profile: AgentProfile, runtime_config: AgentRuntimeConfig) -> Agent:
    prompt = resolve_agent_prompt(profile)
    agent = Agent(
        profile.name,
        llm=_build_llm(runtime_config, profile.name),
        llm_config=runtime_config.llm_config,
        system_prompt=prompt,
        stream_mode=True,
        description=profile.description,
        force_tool_choice_on_first_turn=False,
    )
    agent.add_plugin(ReasoningFilterPlugin())
    agent.add_plugin(ContextRolloverPlugin())
    if profile.kind in {"owner", "specialist"}:
        agent.add_plugin(AllModelPlugin())
    return agent
