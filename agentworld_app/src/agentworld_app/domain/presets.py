from __future__ import annotations

import re
from typing import Optional

from .models import NovelProject


def scoped_agent_id(project_id: str, logical_name: str) -> str:
    return f"{project_id}::{logical_name}"


def slugify(value: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "_", value.strip().lower())
    normalized = normalized.strip("_")
    return normalized or "room"


BUILTIN_AGENT_SPECS = [
    {
        "name": "world_spirit_agent",
        "label": "世界主理",
        "description": "负责世界设定、核心命题与大纲准备的阶段一 owner agent。",
        "kind": "owner",
    },
    {
        "name": "outline_agent",
        "label": "细纲主理",
        "description": "负责大纲拆解、章节计划与结构推进的阶段二 owner agent。",
        "kind": "owner",
    },
    {
        "name": "director_agent",
        "label": "导演",
        "description": "负责章节调度、专家协作、director notes 与交接 writer 的阶段三 owner agent。",
        "kind": "owner",
    },
    {
        "name": "chapter_writer_agent",
        "label": "章节写手",
        "description": "负责 chapter brief、chapter_script、chapter_draft 与角色/伏笔状态更新的 specialist。",
        "kind": "specialist",
    },
    {
        "name": "agent_reviewer_agent",
        "label": "Agent 评审",
        "description": "评估项目内 agent 表现并沉淀优化建议的服务型 agent。",
        "kind": "meta",
    },
    {
        "name": "agent_optimizer_agent",
        "label": "Agent 进化师",
        "description": "根据最新评估结果优化 agent 提示词和职责的服务型 agent。",
        "kind": "meta",
    },
    {
        "name": "user_proxy_agent",
        "label": "用户代办",
        "description": "自动推进场景中的系统身份，用于表达当前用户目标和约束。",
        "kind": "meta",
    },
    {
        "name": "acceptance_reviewer_agent",
        "label": "验收复核员",
        "description": "围绕当前验收项做结构化评分、缺口说明和完结前复核的共享 reviewer agent。",
        "kind": "meta",
    },
]


DEFAULT_ROOM_SPECS = [
    {
        "stage": "stage1_world",
        "title": "大纲",
        "description": "围绕世界观、历史背景、核心冲突和大纲方向展开讨论。",
        "owner_agent_name": "world_spirit_agent",
    },
    {
        "stage": "stage2_outline",
        "title": "细纲",
        "description": "围绕卷章拆解、章节计划、角色线和细纲推进展开讨论。",
        "owner_agent_name": "outline_agent",
    },
    {
        "stage": "stage3_director",
        "title": "章节",
        "description": "围绕章节调度、导演讨论、执行准备和写作交接展开讨论。",
        "owner_agent_name": "director_agent",
    },
]


SPECIALIST_LIBRARY = {
    "historical_consultant": {
        "name": "historical_consultant",
        "label": "历史顾问",
        "description": "负责历史考据、人物关系、制度背景与时代边界校验。",
        "prompt_file": "specialists/historical_consultant.md",
        "kind": "specialist",
    },
    "faction_designer": {
        "name": "faction_designer",
        "label": "势力设定师",
        "description": "负责国家、宗门、军团、派系和组织生态设定。",
        "prompt_file": "specialists/faction_designer.md",
        "kind": "specialist",
    },
    "location_designer": {
        "name": "location_designer",
        "label": "地理设定师",
        "description": "负责地理、地点、城市、路线和空间关系设定。",
        "prompt_file": "specialists/location_designer.md",
        "kind": "specialist",
    },
    "character_strategist": {
        "name": "character_strategist",
        "label": "角色策略师",
        "description": "负责角色弧线、关系张力和人物行为一致性。",
        "prompt_file": "specialists/character_strategist.md",
        "kind": "specialist",
    },
}


SPECIALIST_KEYWORDS = {
    "historical_consultant": ["历史", "史实", "朝代", "古代", "楚汉", "战国", "三国", "考据"],
    "faction_designer": ["势力", "国家", "王朝", "宗门", "门派", "诸侯", "帝国", "军团"],
    "location_designer": ["地理", "地点", "地图", "城池", "州郡", "路线", "地形", "位置"],
    "character_strategist": ["角色", "人物", "关系", "人设", "弧光", "主角", "配角"],
}


HIGH_OUTPUT_HINTS = ["长篇", "大纲", "细纲", "章节", "正文", "完整", "详细", "规划", "设定", "展开"]


def estimate_request_complexity(text: str, expected_output_chars: Optional[int] = None) -> int:
    normalized = text.strip()
    score = 20
    if normalized:
        score += min(25, len(normalized) // 12)
    if expected_output_chars:
        score += min(35, max(0, expected_output_chars // 120))
    if any(token in normalized for token in HIGH_OUTPUT_HINTS):
        score += 15
    return min(score, 100)


def detect_specialties(project: Optional[NovelProject], request: str) -> list[str]:
    corpus = " ".join(
        part
        for part in [
            request,
            project.genre if project else "",
            project.premise if project else "",
            project.title if project else "",
        ]
        if part
    )
    detected: list[str] = []
    for specialty, keywords in SPECIALIST_KEYWORDS.items():
        if any(keyword in corpus for keyword in keywords):
            detected.append(specialty)
    return detected
