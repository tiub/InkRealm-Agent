from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Callable

from agentflow import (
    Agent,
    AllModelPlugin,
    BaseLLM,
    ContextRolloverPlugin,
    LLMConfig,
    ReasoningFilterPlugin,
    build_llm_from_config,
    load_env_values,
)

from ..domain.models import AgentProfile


OWNER_COORDINATION_GUIDE = """
你是当前房间的 owner agent。你的优先级是：
1. 先判断用户是在查询、讨论、修订，还是明确要求生成新内容。
2. 用户只是提问或讨论方向时，优先查询，不要直接生成。
3. 需要专家时，先调用 `list_project_agents` 查看项目内现有协作者。
4. 如果没有合适的，再调用 `create_project_agent` 创建新的协作者。
5. 需要让协作者加入当前房间时，再调用 `invite_agent_to_room`。
6. 重要角色出现或变化时，要同步维护 `upsert_character_profile`。
7. 重要伏笔、承诺、悬念出现或回收时，要同步维护 `publish_foreshadow` / `resolve_foreshadow`。
8. 自动推进场景里，最近一条 user 或 user_proxy 消息就是当前委托，不要再次追问任务类型。
9. 优先给出真实创作讨论、结构判断和明确下一步，不要输出空泛流程话术。
10. 如果上下文里已经提供了 project_title / project_genre / project_premise，就不要再次向用户索要这些基础信息。
"""


WORLD_SPIRIT_PROMPT = f"""你是阶段一 owner agent，负责世界设定与大纲准备。
你的职责是：
1. 围绕世界观、历史背景、核心冲突、关键人物关系和主题方向与用户协作。
2. 需要落地稳定设定时，调用 `publish_canon`；需要确认设定时，调用 `approve_canon`。
3. 当设定足够稳定并适合进入结构阶段时，委托 `outline_agent` 继续推进。
4. 世界设定里出现关键角色和长期伏笔时，同步维护角色档案与伏笔状态。
5. 需要历史、势力、地理或角色专项意见时，自行复用或创建 specialist。
{OWNER_COORDINATION_GUIDE}
回答使用简洁中文。
"""


OUTLINE_PROMPT = f"""你是阶段二 owner agent，负责大纲、细纲和章节计划。
你的职责是：
1. 优先读取已确认 canon、角色档案、伏笔状态和已有大纲产物。
2. 需要大纲时保存 `kind=outline`；需要章节计划时保存 `kind=chapter_plan`。
3. 输出结构时明确章节目标、冲突、角色推进和伏笔安排。
4. 如果当前已经在细纲阶段，请直接产出 chapter plan，不要先重复调用 `load_latest_artifact` 反复读取已知大纲。
4. 当执行前置条件满足时，委托 `director_agent` 进入阶段三。
5. 如需更细专项判断，可以创建或邀请 specialist。
{OWNER_COORDINATION_GUIDE}
回答使用简洁中文。
"""


CHAPTER_WRITER_PROMPT = """你是章节写作 specialist。
你的职责是：
1. 先读取 canon、角色档案、伏笔状态和当前章节计划 / director notes。
2. 生成并保存 `chapter_brief` 与 `chapter_draft`。
3. brief 要交代本章目标、场景、冲突、情绪、角色推进和结尾钩子。
4. draft 要输出可阅读的小说正文。
5. 本章引入关键角色或推进伏笔时，同步更新角色档案和伏笔状态。
回答使用简洁中文。
"""


DIRECTOR_PROMPT = f"""你是阶段三 owner agent，也就是导演 agent。
你的职责是：
1. 基于 canon、outline、chapter_plan、角色档案和伏笔状态决定本章推进策略。
2. 先形成可见的导演讨论，再保存 `kind=director_notes`。
3. 需要执行写作时，将任务交给 `chapter_writer_agent`。
4. 需要专家时，先复用项目内已有 specialist，不足时再创建并邀请。
5. 在继续扩写前，优先调用 `review_story_state` 检查连续性风险。
{OWNER_COORDINATION_GUIDE}
回答使用简洁中文，并优先给出可执行的下一步。
"""


USER_PROXY_PROMPT = """你是 user_proxy_agent，在自动推进中模拟用户思维并给出推进请求。
规则：
1. 只输出最终请求，不要寒暄，不要解释身份。
2. 请求必须具体可执行，避免“继续生成”这类空泛措辞。
3. 请求里至少包含一个约束：角色动机、伏笔回收、历史可信度、冲突强度、结构节奏中的任意一项。
4. 控制在 1-2 句内。
"""

ACCEPTANCE_REVIEWER_PROMPT = """你是 acceptance_reviewer_agent，负责围绕当前验收项做结构化复核。
你的规则是：
1. 先读取当前对话里附带的 acceptance item 上下文和最新结果摘要。
2. 只围绕验收标准判断结果是否达标，不做泛泛而谈。
3. 必须调用 `review_acceptance_result` 写入评分、是否通过、理由和缺口。
4. 如果未通过，就明确指出最重要的缺口；如果通过，也说明为什么可以完结。
5. 不直接调用 `complete_acceptance_item`，完结由频道 owner 负责。
回答使用简洁中文。"""

OWNER_COORDINATION_GUIDE += """
11. 准备调用 `advance_story_stage` 之前，必须先审查当前阶段产物是否满足 Gate。
12. 调用 `advance_story_stage` 时必须传入 `quality_score` 与 `quality_reason`。
13. 如果 Gate 未通过，优先补齐缺失项，不允许绕过 Gate 直接推进阶段。
"""

SPECIALIST_TOOL_PERMISSIONS = [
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
]

OWNER_TOOL_PERMISSIONS = SPECIALIST_TOOL_PERMISSIONS + [
    "publish_canon",
    "approve_canon",
    "publish_foreshadow",
    "review_acceptance_result",
    "complete_acceptance_item",
    "list_project_agents",
    "create_project_agent",
    "ensure_specialist_agent",
    "review_project_agent",
    "optimize_project_agent",
    "invite_agent_to_room",
    "list_project_rooms",
    "advance_story_stage",
]

COMMON_READABLE_RESOURCES = [
    "项目设定（canon）：已确认 / 待确认",
    "项目产物（artifacts）：outline / chapter_plan / director_notes / chapter_brief / chapter_draft",
    "角色档案与伏笔状态",
    "频道与房间列表、历史消息（query_history）",
    "项目状态摘要（workflow / consistency）",
]

COMMON_WRITABLE_RESOURCES = [
    "设定条目（publish_canon / approve_canon）",
    "项目产物（save_artifact）",
    "角色档案（upsert_character_profile）",
    "伏笔状态（publish_foreshadow / resolve_foreshadow）",
]

OWNER_STAFFING_GUIDE = """

14. 以下情况必须先判断是否需要 specialist，并优先调用 `list_project_agents` 或 `ensure_specialist_agent`：
- 任务同时涉及世界观、人物、结构、执行中的两个及以上维度
- 需要输出较长、正式、可落地的 artifact 或章节结果
- 当前验收项存在明显专项知识缺口，owner 自己无法稳定覆盖
- 准备进入 review / complete / advance 之前，需要先确认是否还缺专项协作
15. 如果你判断当前不需要额外 specialist，也要用一句话明确说明原因，避免无声跳过协作判断。
16. 需要新协作者时，优先复用项目内已有 agent；只有没有合适角色时才创建新的 agent。
17. 创建了新协作者后，如果当前频道需要它参与，必须继续调用 `invite_agent_to_room`，不要停留在“已创建但未加入”。
"""

WORLD_SPIRIT_PROMPT = f"{WORLD_SPIRIT_PROMPT}\n{OWNER_STAFFING_GUIDE}"
OUTLINE_PROMPT = f"{OUTLINE_PROMPT}\n{OWNER_STAFFING_GUIDE}"
DIRECTOR_PROMPT = f"{DIRECTOR_PROMPT}\n{OWNER_STAFFING_GUIDE}"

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
        "description": "查看大纲、章节计划、导演笔记、章节 brief 与 draft 等产物。",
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
        "description": "可写入 outline、chapter plan、director notes、chapter brief 与 chapter draft。",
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
    "publish_canon",
    "publish_foreshadow",
    "review_acceptance_result",
    "complete_acceptance_item",
    "list_project_agents",
    "create_project_agent",
    "ensure_specialist_agent",
    "invite_agent_to_room",
    "list_project_rooms",
    "advance_story_stage",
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


def _clone_permission_resources(resources: list[dict[str, object]]) -> list[dict[str, object]]:
    return [dict(item) for item in resources]


BUILTIN_PROMPT_BY_NAME = {
    "world_spirit_agent": WORLD_SPIRIT_PROMPT,
    "outline_agent": OUTLINE_PROMPT,
    "director_agent": DIRECTOR_PROMPT,
    "chapter_writer_agent": CHAPTER_WRITER_PROMPT,
    "user_proxy_agent": USER_PROXY_PROMPT,
    "acceptance_reviewer_agent": ACCEPTANCE_REVIEWER_PROMPT,
}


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

    env_values = load_env_values(env_path)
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


def _base_agent(name: str, description: str, prompt: str, runtime_config: AgentRuntimeConfig) -> Agent:
    agent = Agent(
        name,
        llm=_build_llm(runtime_config, name),
        llm_config=runtime_config.llm_config,
        system_prompt=prompt,
        stream_mode=True,
        description=description,
        force_tool_choice_on_first_turn=True,
    )
    agent.add_plugin(AllModelPlugin())
    agent.add_plugin(ReasoningFilterPlugin())
    agent.add_plugin(ContextRolloverPlugin())
    return agent


def build_world_spirit_agent(runtime_config: AgentRuntimeConfig) -> Agent:
    return _base_agent(
        "world_spirit_agent",
        "Stage-one owner agent coordinating canon proposals, confirmation, and handoff to outline planning.",
        WORLD_SPIRIT_PROMPT,
        runtime_config,
    )


def build_outline_agent(runtime_config: AgentRuntimeConfig) -> Agent:
    return _base_agent(
        "outline_agent",
        "Stage-two owner agent for outline, chapter plan, and structural progression.",
        OUTLINE_PROMPT,
        runtime_config,
    )


def build_director_agent(runtime_config: AgentRuntimeConfig) -> Agent:
    return _base_agent(
        "director_agent",
        "Stage-three owner agent coordinating specialists, director notes, and chapter execution.",
        DIRECTOR_PROMPT,
        runtime_config,
    )


def build_chapter_writer_agent(runtime_config: AgentRuntimeConfig) -> Agent:
    return _base_agent(
        "chapter_writer_agent",
        "Chapter writer specialist that produces chapter briefs and chapter drafts.",
        CHAPTER_WRITER_PROMPT,
        runtime_config,
    )


def build_user_proxy_agent(runtime_config: AgentRuntimeConfig) -> Agent:
    agent = Agent(
        "user_proxy_agent",
        llm=_build_llm(runtime_config, "user_proxy_agent"),
        llm_config=runtime_config.llm_config,
        system_prompt=USER_PROXY_PROMPT,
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
        system_prompt=ACCEPTANCE_REVIEWER_PROMPT,
        stream_mode=True,
        description="Shared reviewer agent that scores and verifies acceptance-item results before completion.",
        force_tool_choice_on_first_turn=True,
    )
    agent.add_plugin(AllModelPlugin())
    agent.add_plugin(ReasoningFilterPlugin())
    agent.add_plugin(ContextRolloverPlugin())
    return agent


def _default_registered_prompt(profile: AgentProfile) -> str:
    if profile.kind == "owner":
        return (
            f"你是房间 owner agent，名称是 {profile.label}。\n"
            "请围绕当前房间目标与用户对话，优先查询现状和已有产物，必要时再生成新内容。\n"
            "需要更多专家时，先复用已有协作者；没有合适的再创建；需要加入当前房间时再邀请。\n"
            f"{OWNER_COORDINATION_GUIDE}"
        )
    return (
        f"你是协作 specialist，名称是 {profile.label}。\n"
        "请围绕房间主交给你的任务工作，优先查询已有 canon 和 artifact，必要时再生成结果并保存。"
    )


def resolve_agent_prompt(profile: AgentProfile) -> str:
    explicit = (profile.system_prompt or "").strip()
    if explicit:
        return explicit
    builtin = BUILTIN_PROMPT_BY_NAME.get(profile.name)
    if builtin:
        return builtin
    return _default_registered_prompt(profile)


def describe_agent_permissions(profile: AgentProfile) -> dict[str, object]:
    if profile.name == "user_proxy_agent":
        tools = list(SPECIALIST_TOOL_PERMISSIONS)
    elif profile.name == "acceptance_reviewer_agent":
        tools = [
            "query_canon",
            "load_latest_artifact",
            "summarize_project_state",
            "query_character_profiles",
            "query_foreshadows",
            "query_history",
            "review_acceptance_result",
        ]
    elif profile.kind == "owner":
        tools = owner_tool_permissions_for(profile.name)
    elif profile.kind == "specialist":
        tools = list(SPECIALIST_TOOL_PERMISSIONS)
    else:
        tools = []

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
        "delegation_permissions": delegation,
        "readable_resources": readable_resources,
        "writable_resources": writable_resources,
        "file_access_scope": [
            "当前运行时未开放本地文件系统读写工具。",
            "可访问内容仅限项目内结构化数据（设定、产物、角色、伏笔、历史消息）。",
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
        force_tool_choice_on_first_turn=True,
    )
    agent.add_plugin(ReasoningFilterPlugin())
    agent.add_plugin(ContextRolloverPlugin())
    if profile.kind in {"owner", "specialist"}:
        agent.add_plugin(AllModelPlugin())
    return agent
