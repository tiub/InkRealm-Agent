import type { AgentPermissionProfile, AgentToolDetail, AgentToolSchemaNode } from "@/lib/types";

const TOOL_DESCRIPTION_MAP: Record<string, string> = {
  query_canon: "查询项目中的设定条目，适合先核对世界观、规则、人物或历史共识。",
  load_latest_artifact: "读取某类最新产物，例如故事大纲、章节细纲、导演笔记、章节筹备、剧本稿或小说正文。",
  save_artifact: "保存新的项目产物，例如故事大纲、章节细纲、导演笔记、章节筹备、剧本稿或小说正文。",
  save_acceptance_result: "保存当前讨论项的阶段交付结果，并可挂到设定或产物上。",
  summarize_project_state: "汇总当前项目状态，包括 workflow、章节、角色、伏笔和一致性摘要。",
  query_character_profiles: "查询角色档案，查看角色定位、状态和摘要。",
  upsert_character_profile: "新建或更新角色档案，让角色资料随着创作过程持续维护。",
  query_foreshadows: "查询已登记的伏笔、悬念和承诺线索。",
  resolve_foreshadow: "将某条伏笔标记为已回收、已解决或已关闭。",
  review_story_state: "检查当前故事状态与连续性风险，帮助发现结构或设定问题。",
  query_history: "查看频道或项目内的历史消息与上下文记录。",
  publish_canon: "把讨论结果登记成设定条目，并进入待确认状态。",
  approve_canon: "确认设定条目，使其成为项目内已确认共识。",
  publish_foreshadow: "登记新的伏笔、承诺或悬念线索。",
  review_acceptance_result: "对阶段交付结果进行结构化复核，判断是否通过并指出缺口。",
  complete_acceptance_item: "完成当前讨论项，表示该项已具备继续推进的条件。",
  create_rollback_request: "创建回退请求，把当前阶段的问题正式挂到上游修补链路。",
  resolve_rollback_request: "关闭或解决回退请求。",
  list_project_agents: "查看项目内已有的 agent 与协作者，优先复用现成角色。",
  create_project_agent: "创建新的项目协作者，用于补足当前缺失的专项能力。",
  ensure_specialist_agent: "根据任务复杂度评估是否需要专项协作者，并在需要时自动补齐。",
  review_project_agent: "评估某个项目 agent 的表现、协作情况和适配度。",
  optimize_project_agent: "根据评估结果优化 agent 的职责、提示词或经验补充。",
  invite_agent_to_room: "把现有 agent 邀请进当前频道参与协作。",
  list_project_rooms: "查看项目内所有频道和房间。",
  advance_story_stage: "判断当前阶段是否完成，并尝试推进到下一创作阶段。",
};

const GENERAL_DESCRIPTION_TRANSLATIONS: Record<string, string> = {
  "query canon entries for the current novel project.":
    "查询当前小说项目中的设定条目。",
  "optional status filter.": "可选的状态筛选条件。",
  "optional category filter.": "可选的分类筛选条件。",
  "maximum number of canon entries to return.": "最多返回多少条设定条目。",
  "optional text query.": "可选的文本查询关键词。",
  "optional room stage to focus on.": "可选，聚焦查看的频道阶段。",
  "target room stage.": "目标频道阶段。",
  "the actual task request or discussion prompt.": "实际任务请求或讨论提示。",
  "estimated output size.": "预估输出长度。",
  "force staffing below threshold.": "即使未达到阈值，也强制补充专项 agent。",
  "optional acceptance item id. defaults to the current discussion item.":
    "可选的讨论项/验收项 ID；默认使用当前讨论绑定的讨论项。",
  "optional linked canon id.": "可选，关联的设定条目 ID。",
  "optional linked artifact id.": "可选，关联的产物 ID。",
  "structured score from 0 to 100.": "0 到 100 的结构化评分。",
};

const GENERAL_PARAMETER_DESCRIPTION_MAP: Record<string, string> = {
  room_stage: "频道阶段；可选，用于限定本次工具调用聚焦的频道。",
  request: "实际任务请求或讨论提示。",
  expected_output_chars: "预估输出长度。",
  force: "即使未达到阈值，也强制补充专项 agent。",
  item_id: "讨论项/验收项 ID。",
  linked_canon_id: "可选，关联的设定条目 ID。",
  linked_artifact_id: "可选，关联的产物 ID。",
  review_score: "0 到 100 的结构化评分。",
  review_passed: "该结果是否通过评审或验收。",
  review_reason: "通过或未通过的原因说明。",
  review_gaps: "可选，待补项或缺口列表。",
  source_acceptance_item_id: "源讨论项 ID。",
  target_acceptance_item_id: "目标讨论项 ID。",
  status: "可选的状态筛选条件。",
  category: "可选的分类筛选条件。",
  limit: "最多返回多少条结果。",
  query: "可选的文本查询关键词。",
  kind: "产物或条目的类型。",
  title: "标题。",
  content: "正文内容。",
  summary: "摘要。",
  chapter_number: "关联章节号。",
  volume_number: "关联卷号。",
  metadata: "额外结构化元数据。",
  character_id: "角色 ID。",
  name: "名称。",
  role: "角色定位。",
  setup: "伏笔铺垫内容。",
  payoff_target: "预期回收点。",
};

const TOOL_PARAMETER_DESCRIPTION_MAP: Record<string, Record<string, string>> = {
  review_story_state: {
    room_stage: "可选，指定要复核的频道阶段。",
  },
  ensure_specialist_agent: {
    room_stage: "目标频道阶段。",
    request: "实际任务请求或讨论提示，会作为是否需要补充专项 agent 的判断依据。",
    expected_output_chars: "预估输出长度，用于评估是否值得补充专项 agent。",
    force: "即使未达到复杂度阈值，也强制补充专项 agent。",
  },
  query_canon: {
    status: "可选的设定状态筛选条件。",
    category: "可选的设定分类筛选条件。",
    limit: "最多返回多少条设定条目。",
  },
  query_history: {
    query: "用于匹配历史消息的关键词，可选。",
    limit: "最多返回多少条历史消息。",
  },
  save_artifact: {
    kind: "产物类型，例如故事大纲、章节细纲、导演笔记、章节筹备、剧本稿或小说正文。",
    title: "产物标题。",
    content: "产物正文内容。",
    chapter_number: "关联章节号，可选。",
    volume_number: "关联卷号，可选。",
    metadata: "额外结构化元数据，可选。",
  },
  save_acceptance_result: {
    item_id: "可选的讨论项/验收项 ID；默认使用当前讨论绑定的讨论项。",
    linked_canon_id: "可选，关联的设定条目 ID。",
    linked_artifact_id: "可选，关联的产物 ID。",
  },
  review_acceptance_result: {
    item_id: "可选的讨论项/验收项 ID；默认使用当前讨论绑定的讨论项。",
    review_score: "0 到 100 的结构化评分。",
    review_passed: "该阶段交付是否通过评审。",
    review_reason: "通过或未通过的原因说明。",
    review_gaps: "可选，列出待补项或缺口。",
  },
  complete_acceptance_item: {
    item_id: "可选的讨论项/验收项 ID；默认使用当前讨论绑定的讨论项。",
  },
  create_rollback_request: {
    source_acceptance_item_id: "源讨论项 ID；默认使用当前讨论绑定的讨论项。",
    target_acceptance_item_id: "目标讨论项 ID。",
    review_reason: "触发回退的原因说明。",
  },
};

const ROOM_STAGE_LABELS: Record<string, string> = {
  stage1_world: "阶段一·世界设定",
  stage2_outline: "阶段二·故事大纲",
  stage3_director: "阶段三·章节导演",
};

const CANON_CATEGORY_LABELS: Record<string, string> = {
  world: "世界",
  rule: "规则",
  faction: "势力",
  character: "角色",
  location: "地点",
  history: "历史",
  artifact: "物件",
  theme: "主题",
  other: "其他",
};

const CANON_STATUS_LABELS: Record<string, string> = {
  proposed: "待确认",
  approved: "已确认",
};

const ARTIFACT_KIND_LABELS: Record<string, string> = {
  outline: "故事大纲",
  chapter_plan: "章节细纲",
  director_notes: "导演笔记",
  chapter_brief: "章节筹备",
  chapter_script: "剧本稿",
  chapter_draft: "小说正文",
};

const RESULT_TYPE_LABELS: Record<string, string> = {
  note: "备注",
  canon: "设定",
  artifact: "产物",
  chapter: "章节",
  draft: "草稿",
  decision: "决策",
  review: "评审",
};

const ROLLBACK_SEVERITY_LABELS: Record<string, string> = {
  soft: "软回退",
  hard: "硬回退",
};

const CHARACTER_STATUS_LABELS: Record<string, string> = {
  active: "活跃",
  hidden: "隐藏",
  deceased: "死亡",
  uncertain: "存疑",
};

const FORESHADOW_STATUS_LABELS: Record<string, string> = {
  open: "待回收",
  paid_off: "已回收",
  revised: "已改写",
};

const PROJECT_AGENT_KIND_LABELS: Record<string, string> = {
  owner: "负责人",
  specialist: "专项协作者",
};

const TOOL_ENUM_LABEL_MAP: Record<string, Record<string, string>> = {
  "publish_canon.category": CANON_CATEGORY_LABELS,
  "query_canon.status": CANON_STATUS_LABELS,
  "query_canon.category": CANON_CATEGORY_LABELS,
  "save_artifact.kind": ARTIFACT_KIND_LABELS,
  "save_artifact.room_stage": ROOM_STAGE_LABELS,
  "save_acceptance_result.result_type": RESULT_TYPE_LABELS,
  "create_rollback_request.source_room_stage": ROOM_STAGE_LABELS,
  "create_rollback_request.target_room_stage": ROOM_STAGE_LABELS,
  "create_rollback_request.severity": ROLLBACK_SEVERITY_LABELS,
  "upsert_character_profile.status": CHARACTER_STATUS_LABELS,
  "publish_foreshadow.status": FORESHADOW_STATUS_LABELS,
  "query_foreshadows.status": FORESHADOW_STATUS_LABELS,
  "resolve_foreshadow.status": FORESHADOW_STATUS_LABELS,
  "load_latest_artifact.kind": ARTIFACT_KIND_LABELS,
  "advance_story_stage.current_stage": ROOM_STAGE_LABELS,
  "advance_story_stage.target_stage": ROOM_STAGE_LABELS,
  "list_project_agents.kind": PROJECT_AGENT_KIND_LABELS,
  "create_project_agent.kind": PROJECT_AGENT_KIND_LABELS,
  "create_project_agent.room_stage": ROOM_STAGE_LABELS,
  "invite_agent_to_room.room_stage": ROOM_STAGE_LABELS,
  "ensure_specialist_agent.room_stage": ROOM_STAGE_LABELS,
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function normalizeTextKey(value: string): string {
  return value.trim().replace(/\s+/g, " ").toLowerCase();
}

function localizeFreeText(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) {
    return "";
  }
  return GENERAL_DESCRIPTION_TRANSLATIONS[normalizeTextKey(trimmed)] ?? trimmed;
}

function localizeToolDescription(toolName: string, rawDescription: string): string {
  const trimmed = rawDescription.trim();
  if (TOOL_DESCRIPTION_MAP[toolName]) {
    return TOOL_DESCRIPTION_MAP[toolName];
  }
  return localizeFreeText(trimmed);
}

function localizeParameterDescription(toolName: string, path: string[], rawDescription: string): string {
  const trimmed = rawDescription.trim();
  const lastKey = path[path.length - 1] ?? "";
  const fullPath = path.join(".");
  const toolMap = TOOL_PARAMETER_DESCRIPTION_MAP[toolName];
  if (toolMap?.[fullPath]) {
    return toolMap[fullPath];
  }
  if (toolMap?.[lastKey]) {
    return toolMap[lastKey];
  }
  if (GENERAL_PARAMETER_DESCRIPTION_MAP[fullPath]) {
    return GENERAL_PARAMETER_DESCRIPTION_MAP[fullPath];
  }
  if (GENERAL_PARAMETER_DESCRIPTION_MAP[lastKey]) {
    return GENERAL_PARAMETER_DESCRIPTION_MAP[lastKey];
  }
  return localizeFreeText(trimmed);
}

function normalizeParameterPath(path: string | string[]): string {
  return Array.isArray(path) ? path.join(".") : path;
}

function resolveEnumLabelMap(toolName: string, parameterPath: string | string[]): Record<string, string> | null {
  const path = normalizeParameterPath(parameterPath);
  return TOOL_ENUM_LABEL_MAP[`${toolName}.${path}`] ?? null;
}

function cloneDefaultSchema(): AgentToolSchemaNode {
  return {
    type: "object",
    properties: {},
    required: [],
  };
}

function normalizeToolSchemaNode(value: unknown, toolName: string, path: string[] = []): AgentToolSchemaNode {
  if (!isRecord(value)) {
    return cloneDefaultSchema();
  }
  const normalized: AgentToolSchemaNode = {};
  if (typeof value.type === "string") {
    normalized.type = value.type;
  }
  if (typeof value.description === "string") {
    normalized.description = localizeParameterDescription(toolName, path, value.description);
  }
  if (Array.isArray(value.enum)) {
    normalized.enum = value.enum;
  }
  if (value.default !== undefined) {
    normalized.default = value.default;
  }
  if (Array.isArray(value.required)) {
    normalized.required = value.required.filter((item): item is string => typeof item === "string");
  }
  if (isRecord(value.properties)) {
    normalized.properties = Object.fromEntries(
      Object.entries(value.properties).map(([key, entry]) => [key, normalizeToolSchemaNode(entry, toolName, [...path, key])])
    );
  }
  if (Array.isArray(value.items)) {
    normalized.items = value.items.map((item) => normalizeToolSchemaNode(item, toolName, [...path, "[]"]));
  } else if (value.items !== undefined) {
    normalized.items = normalizeToolSchemaNode(value.items, toolName, [...path, "[]"]);
  }
  if (typeof value.additionalProperties === "boolean") {
    normalized.additionalProperties = value.additionalProperties;
  } else if (value.additionalProperties !== undefined) {
    normalized.additionalProperties = normalizeToolSchemaNode(value.additionalProperties, toolName, [...path, "*"]);
  }
  return normalized;
}

function normalizeToolDetail(value: unknown): AgentToolDetail | null {
  if (!isRecord(value)) {
    return null;
  }
  const rawName = value.name;
  if (typeof rawName !== "string" || !rawName.trim()) {
    return null;
  }
  const toolName = rawName.trim();
  return {
    name: toolName,
    description: localizeToolDescription(toolName, typeof value.description === "string" ? value.description : ""),
    parameters: normalizeToolSchemaNode(value.parameters, toolName),
  };
}

export function describeToolPermission(tool: string): string {
  return TOOL_DESCRIPTION_MAP[tool] ?? `项目内工具：${tool}。用于读取、维护或推进当前项目状态。`;
}

export function resolveAgentToolDetails(
  permissions: AgentPermissionProfile | null | undefined
): AgentToolDetail[] {
  const toolPermissions = Array.isArray(permissions?.tool_permissions) ? permissions.tool_permissions : [];
  const normalizedToolDetails = (Array.isArray(permissions?.tool_details) ? permissions.tool_details : [])
    .map((detail) => normalizeToolDetail(detail))
    .filter((detail): detail is AgentToolDetail => detail !== null);
  const detailByName = new Map(normalizedToolDetails.map((detail) => [detail.name, detail]));
  const orderedDetails = toolPermissions.map(
    (toolName) =>
      detailByName.get(toolName) ?? {
        name: toolName,
        description: describeToolPermission(toolName),
        parameters: cloneDefaultSchema(),
      }
  );
  const knownNames = new Set(orderedDetails.map((detail) => detail.name));
  for (const detail of normalizedToolDetails) {
    if (!knownNames.has(detail.name)) {
      orderedDetails.push(detail);
    }
  }
  return orderedDetails;
}

export function findAgentToolDetail(toolDetails: AgentToolDetail[], toolName: string): AgentToolDetail | null {
  return toolDetails.find((detail) => detail.name === toolName) ?? null;
}

export function summarizeToolSchemaType(schema: AgentToolSchemaNode | undefined): string {
  if (!schema) {
    return "未声明";
  }
  if (Array.isArray(schema.enum) && schema.enum.length > 0) {
    return `枚举(${schema.enum.length})`;
  }
  if (schema.type === "array") {
    if (Array.isArray(schema.items)) {
      return "联合数组";
    }
    if (schema.items && typeof schema.items === "object") {
      return `数组<${summarizeToolSchemaType(schema.items)}>`;
    }
    return "数组";
  }
  if (schema.type === "object" && schema.properties) {
    return "对象";
  }
  return schema.type || "未声明";
}

export function formatToolEnumValue(toolName: string, parameterPath: string | string[], value: unknown): string {
  const rawValue = typeof value === "string" || typeof value === "number" || typeof value === "boolean" ? String(value) : "";
  if (!rawValue) {
    return formatToolLiteralValue(value);
  }
  const labelMap = resolveEnumLabelMap(toolName, parameterPath);
  const label = labelMap?.[rawValue];
  return label ? `${rawValue} / ${label}` : rawValue;
}

export function formatToolLiteralValue(value: unknown): string {
  if (value == null) {
    return "空";
  }
  if (typeof value === "string") {
    const trimmed = value.trim();
    return trimmed || "空字符串";
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  if (Array.isArray(value)) {
    return value.length ? `${value.length} 项` : "空数组";
  }
  if (typeof value === "object") {
    const keys = Object.keys(value as Record<string, unknown>);
    return keys.length ? `${keys.length} 个字段` : "空对象";
  }
  return String(value);
}
