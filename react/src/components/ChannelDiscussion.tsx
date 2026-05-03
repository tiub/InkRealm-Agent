import {
  Archive,
  ArrowUpRight,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  CircleAlert,
  GripVertical,
  LoaderCircle,
  ListTodo,
  MessageSquareQuote,
  MessageSquare,
  PencilLine,
  Plus,
  RefreshCcw,
  RotateCcw,
  Send,
  Sparkles,
  Trash2,
  Undo2,
  UserPlus,
  WandSparkles,
  Wrench,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type ChangeEvent,
  type DragEvent,
  type KeyboardEvent,
  type SyntheticEvent,
} from "react";
import { toast } from "sonner";

import {
  archiveAcceptanceItem,
  createAcceptanceItem,
  createAgent,
  cancelCanonEntry,
  createRoom,
  deleteAcceptanceItem,
  fetchProjectSnapshot,
  generateNextChapter,
  inviteAgentToRoom,
  listExperiencePacks,
  requestAcceptanceReview,
  requestRoomStageReview,
  reorderAcceptanceItems,
  reorderRooms,
  reviewAgentBasePromptProposal,
  reviewAgentExperiencePackProposal,
  reopenAcceptanceItem,
  restoreAcceptanceItem,
  updateReviewPolicy,
  updateAgentExperiencePacks,
  updateAcceptanceItem,
} from "@/lib/api";
import { describeToolPermission, findAgentToolDetail, resolveAgentToolDetails, summarizeToolSchemaType } from "@/lib/agent-tools";
import { useConversationController } from "@/hooks/use-conversation-controller";
import {
  buildRoomRollbackBadge,
  compareRollbackRequests,
  resolveRollbackRelationLabel,
  resolveRollbackRouteLabel,
  resolveRollbackSeverityLabel,
  resolveRollbackStatusLabel,
} from "@/lib/rollback-ui";
import { filterPersistedStreamPreviewItems } from "@/lib/stream-preview";
import { artifactDisplayName, formatDate } from "@/lib/story";
import type {
  AgentExperiencePack,
  AgentBasePromptReview,
  AgentExperiencePackReview,
  AgentGovernanceSignals,
  AgentOptimizerExecutionSummary,
  AgentOptimizerIssueFamily,
  AgentOptimizerLayerProposal,
  AgentOptimizerRecommendation,
  AgentOptimizerReport,
  AgentPermissionProfile,
  AgentPermissionResource,
  AgentProfile,
  AcceptanceItem,
  AcceptanceRoomSummary,
  ArtifactRecord,
  CanonEntry,
  AutoRunJobResponse,
  CreateAgentInput,
  CreateAcceptanceItemInput,
  ProjectAcceptanceSummary,
  ProjectSnapshot,
  RoomStageReviewRecord,
  ReviewPolicy,
  RollbackRequest,
  RollbackSummary,
  Room,
  UpdateAcceptanceItemInput,
  WorkflowState,
} from "@/lib/types";
import { cn } from "@/lib/utils";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "./ui/alert-dialog";
import { Avatar, AvatarFallback } from "./ui/avatar";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Checkbox } from "./ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "./ui/dialog";
import { Input } from "./ui/input";
import { ScrollArea } from "./ui/scroll-area";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./ui/tabs";
import { Textarea } from "./ui/textarea";
import { Tooltip, TooltipContent, TooltipTrigger } from "./ui/tooltip";
import { ToolParameterList } from "./ToolParameterList";

interface ChannelDiscussionProps {
  projectId: string;
  snapshot: ProjectSnapshot;
  autoRunJob?: AutoRunJobResponse | null;
  onSnapshotChange: (snapshot: ProjectSnapshot) => void;
  onActivateRoom: (stage: string) => Promise<void>;
  isRoomSwitching: boolean;
}

type SidebarTab = "details" | "members" | "canon" | "activity";
type DragTarget = "left" | "right" | null;

interface ExpandableTextProps {
  content: string;
  collapsedHeightClassName?: string;
  contentClassName?: string;
  buttonClassName?: string;
  defaultExpanded?: boolean;
}

interface ThinkingAwareContentProps {
  content: string;
  collapsedHeightClassName?: string;
  contentClassName?: string;
  buttonClassName?: string;
  defaultExpanded?: boolean;
  thinkingLabel?: string;
}

type FeedItem =
  | {
      id: string;
      type: "message";
      role: "user" | "assistant";
      label: string;
      content: string;
      packetId?: string;
      chainId?: string;
      acceptanceItemId?: string | null;
      timestamp: string;
    }
  | {
      id: string;
      type: "event";
      label: string;
      content: string;
      acceptanceItemId?: string | null;
      timestamp: string;
      kind: string;
      toolName?: string | null;
      signal?: string | null;
      structuredContent?: unknown;
    }
  | {
      id: string;
      type: "stream";
      label: string;
      content: string;
    };

type TimedFeedItem = Extract<FeedItem, { type: "message" | "event" }>;

interface RollbackTarget {
  packetId: string;
  chainId: string | null;
  label: string;
  timestamp: string;
  content: string;
}

interface ComposerMentionState {
  start: number;
  end: number;
  query: string;
}

type AgentProfileDetailSection =
  | "overview"
  | "prompt"
  | "base_prompt"
  | "prompt_patch"
  | "experience"
  | "optimizer"
  | "governance"
  | "tools"
  | "delegations"
  | "readable"
  | "writable"
  | "files";

type AgentProfileDetailView =
  | { kind: "section"; id: AgentProfileDetailSection }
  | { kind: "tool"; id: string }
  | { kind: "delegation"; id: string }
  | { kind: "readable"; id: string }
  | { kind: "writable"; id: string };

type AgentProfileNavGroup = "tools" | "delegations" | "readable" | "writable";

interface MentionableAgent {
  agent_id: string;
  name: string;
  label: string;
  description: string;
  mentionText: string;
  searchTokens: string[];
}

const ROOM_SEEN_STORAGE_KEY = "agentworld:room-seen";
const LOW_SIGNAL_EVENT_KINDS = new Set(["call", "response"]);
const ALWAYS_EXPAND_EVENT_KINDS = new Set(["interrupt"]);
const FEED_EVENT_KINDS = new Set(["error", "interrupt", "response"]);
const FEED_EVENT_KEYWORDS = [
  "已入库设定",
  "已确认设定",
  "已保存产物",
  "闃舵鎺ㄨ繘",
  "角色档案已更新",
  "已登记伏笔",
  "浼忕瑪鐘舵€佸凡鏇存柊",
  "已邀请协作者",
  "已创建协作者",
  "鍗忎綔璇勪及",
  "Hard rollback",
  "Soft rollback",
  "Rollback resolved",
];

const GATE_ACTION_LABELS: Record<string, string> = {
  outline: "生成大纲",
  chapter_plan: "生成章节计划",
  director_notes: "生成导演笔记",
};

const THINKING_BLOCK_RE = /<think>([\s\S]*?)<\/think>|\[reasoning\]([\s\S]*?)\[\/reasoning\]/gi;

const MENTION_BOUNDARY_RE = /[\s([{（【「『"'“‘,，。！？；、:：/\\-]/;

function fallbackPermissionResource(
  key: string,
  label: string,
  description: string,
  resourceKind = "generic",
  detailKey?: string | null
): AgentPermissionResource {
  return {
    key,
    label,
    description,
    scope: "project",
    resource_kind: resourceKind,
    supports_detail: Boolean(detailKey),
    detail_key: detailKey ?? null,
  };
}

function gateActionKey(item: string): string | null {
  if (item === "outline" || item.startsWith("outline.")) {
    return "outline";
  }
  if (item === "chapter_plan" || item.startsWith("chapter_plan.")) {
    return "chapter_plan";
  }
  if (item === "director_notes" || item.startsWith("director_notes.")) {
    return "director_notes";
  }
  return null;
}

function gateItemLabel(item: string): string {
  const actionKey = gateActionKey(item);
  if (!actionKey) {
    return item;
  }
  if (item === actionKey) {
    return GATE_ACTION_LABELS[actionKey];
  }
  return item.replace(`${actionKey}.`, `${GATE_ACTION_LABELS[actionKey]} / `).replaceAll(".", " / ");
}

const FALLBACK_AGENT_PERMISSIONS: AgentPermissionProfile = {
  tool_permissions: [],
  delegation_permissions: [],
  readable_resources: [
    fallbackPermissionResource(
      "project_resources",
      "项目资料",
      "可读取项目内设定、产物、角色、伏笔与历史记录等结构化资料。",
      "generic",
      "workflow"
    ),
  ],
  writable_resources: [
    fallbackPermissionResource(
      "project_writes",
      "项目写入",
      "可在权限范围内写入设定、产物、角色与伏笔等结构化内容。",
      "generic",
      "artifacts"
    ),
  ],
  file_access_scope: ["当前未开放本地文件系统读写能力。"],
};

const EMPTY_PERMISSION_ITEMS: string[] = [];
const EMPTY_PERMISSION_RESOURCES: AgentPermissionResource[] = [];

const AGENT_KIND_LABELS: Record<string, string> = {
  owner: "负责人",
  specialist: "专项",
  meta: "流程",
  reviewer: "评审",
  optimizer: "优化",
};

const AGENT_SOURCE_LABELS: Record<string, string> = {
  builtin: "内置",
  project: "项目",
  user_created: "用户创建",
};

const AGENT_STATUS_LABELS: Record<string, string> = {
  active: "启用",
  inactive: "停用",
  paused: "暂停",
  disabled: "禁用",
  archived: "归档",
  pending: "待启用",
};

const RESOURCE_SCOPE_LABELS: Record<string, string> = {
  project: "项目级",
  room: "房间级",
  workflow: "流程级",
  generic: "通用",
};

const RESOURCE_KIND_LABELS: Record<string, string> = {
  canon: "设定",
  artifact: "产物",
  character: "角色",
  foreshadow: "伏笔",
  workflow: "流程",
  chapter: "章节",
  generic: "通用",
};

const DEFAULT_AGENT_PROFILE_DETAIL_VIEW: AgentProfileDetailView = { kind: "section", id: "overview" };
const DEFAULT_AGENT_PROFILE_NAV_OPEN: Record<AgentProfileNavGroup, boolean> = {
  tools: true,
  delegations: true,
  readable: true,
  writable: true,
};

function describeDelegationPermission(target: string): string {
  if (target === "项目内 specialist 协作者") {
    return "可委托项目内的专项协作者处理细分问题，例如历史、设定、人物或写作执行。";
  }
  if (target.endsWith("_agent")) {
    return `可把部分任务委托给 ${target}，由对应角色继续处理。`;
  }
  return `可把部分任务委托给 ${target}。`;
}

function localizeAgentKind(kind: string): string {
  return AGENT_KIND_LABELS[kind] ?? kind;
}

function localizeAgentSource(source: string): string {
  return AGENT_SOURCE_LABELS[source] ?? source;
}

function localizeAgentStatus(status: string): string {
  return AGENT_STATUS_LABELS[status] ?? status;
}

function localizeResourceScope(scope: string): string {
  return RESOURCE_SCOPE_LABELS[scope] ?? scope;
}

function localizeResourceKind(kind: string): string {
  return RESOURCE_KIND_LABELS[kind] ?? kind;
}

function findResourceByKey(resources: AgentPermissionResource[], key: string): AgentPermissionResource | null {
  return resources.find((resource) => resource.key === key) ?? null;
}

function resolveAgentPromptPreview(agent: AgentProfile | null): string {
  if (!agent) {
    return "";
  }
  return agent.effective_system_prompt?.trim() || agent.system_prompt?.trim() || "当前还没有可展示的提示词内容。";
}

function HoverHintBadge({
  label,
  description,
  className = "",
}: {
  label: string;
  description: string;
  className?: string;
}) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Badge variant="outline" className={className}>
          {label}
        </Badge>
      </TooltipTrigger>
      <TooltipContent sideOffset={6} className="max-w-[320px] px-3 py-2 text-xs leading-5">
        {description}
      </TooltipContent>
    </Tooltip>
  );
}

function buildAgentName(label: string) {
  const normalized = label
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  return `${normalized || `specialist_${Date.now()}`}_agent`;
}

function sanitizeConversationMessage(content: string): string {
  const normalized = content.trim();
  if (!normalized.startsWith("<<ROOM_CONTEXT>>")) {
    return stripInlineToolTelemetry(normalized);
  }
  for (const separator of ["\n\n", "\n"]) {
    const index = normalized.indexOf(separator);
    if (index < 0) {
      continue;
    }
    const stripped = normalized.slice(index + separator.length).trim();
    if (stripped) {
      return stripInlineToolTelemetry(stripped);
    }
  }
  return "";
}

function stripInlineToolTelemetry(content: string): string {
  if (!content.includes("[Tool ")) {
    return content;
  }
  const cutIndex = content.search(/\[Tool (?:Call|Result|Error)\]/);
  if (cutIndex > 0) {
    const before = content.slice(0, cutIndex).trim();
    if (before) {
      return before;
    }
  }

  const directNarrative = content
    .replace(/\[Tool Call\][\s\S]*/g, "")
    .replace(/\[Tool Result\][\s\S]*/g, "")
    .replace(/\[Tool Error\][\s\S]*/g, "")
    .trim();
  if (directNarrative) {
    return directNarrative;
  }

  const jsonishNarrative = content.replace(/\{[\s\S]*\}/g, "").trim();
  return jsonishNarrative || content;
}

function stripRoomContextEnvelope(content: string): string {
  const normalized = content.trimStart();
  if (!normalized.startsWith("<<ROOM_CONTEXT>>")) {
    return content;
  }
  for (const separator of ["\n\n", "\n"]) {
    const index = normalized.indexOf(separator);
    if (index < 0) {
      continue;
    }
    return normalized.slice(index + separator.length);
  }
  return "";
}

function sanitizeStreamPreviewContent(content: string): string {
  const withoutContext = stripRoomContextEnvelope(content);
  return stripInlineToolTelemetry(withoutContext).replace(/^\s+/, "");
}

function hasStableStreamingEnding(content: string): boolean {
  if (!content) {
    return false;
  }
  return /[\s\n\r，。！？；：、,.!?;:)\]】》」』"`]$/.test(content);
}

function buildStableStreamingContent(content: string): string {
  const normalized = content.replace(/\r\n/g, "\n");
  if (!normalized.trim()) {
    return "";
  }
  if (hasStableStreamingEnding(normalized)) {
    return normalized;
  }

  let lastBoundary = -1;
  const boundaryPattern = /[\s\n\r，。！？；：、,.!?;:)\]】》」』"`]/g;
  let match = boundaryPattern.exec(normalized);
  while (match) {
    lastBoundary = match.index;
    match = boundaryPattern.exec(normalized);
  }

  if (lastBoundary < 0) {
    return normalized.length <= 24 ? normalized : "";
  }

  const stablePrefix = normalized.slice(0, lastBoundary + 1);
  const unstableTail = normalized.slice(lastBoundary + 1);
  if (unstableTail.length > 24) {
    return normalized;
  }
  return stablePrefix.trimEnd();
}

function splitThinkingSegments(content: string): Array<{ kind: "text" | "thinking"; content: string }> {
  const segments: Array<{ kind: "text" | "thinking"; content: string }> = [];
  let lastIndex = 0;
  let match = THINKING_BLOCK_RE.exec(content);

  while (match) {
    const start = match.index;
    const end = THINKING_BLOCK_RE.lastIndex;
    const textBefore = content.slice(lastIndex, start);
    if (textBefore.trim()) {
      segments.push({ kind: "text", content: textBefore.trim() });
    }

    const thinkingContent = (match[1] ?? match[2] ?? "").trim();
    if (thinkingContent) {
      segments.push({ kind: "thinking", content: thinkingContent });
    }

    lastIndex = end;
    match = THINKING_BLOCK_RE.exec(content);
  }

  const trailingText = content.slice(lastIndex);
  if (trailingText.trim()) {
    segments.push({ kind: "text", content: trailingText.trim() });
  }

  THINKING_BLOCK_RE.lastIndex = 0;

  if (!segments.length && content.trim()) {
    return [{ kind: "text", content: content.trim() }];
  }

  return segments;
}

function shouldShowActivityInFeed(item: { kind: string; content: string; signal?: string | null }): boolean {
  return item.kind === "call" || item.kind === "response" || item.kind === "error" || item.kind === "interrupt";
}

function normalizeStructuredPayload(value: unknown): unknown {
  if (typeof value !== "string") {
    return value;
  }
  const trimmed = value.trim();
  if (!trimmed) {
    return "";
  }
  if ((trimmed.startsWith("{") && trimmed.endsWith("}")) || (trimmed.startsWith("[") && trimmed.endsWith("]"))) {
    try {
      return JSON.parse(trimmed);
    } catch {
      return trimmed;
    }
  }
  return trimmed;
}

function stringifyStructuredPayload(value: unknown): string {
  const normalized = normalizeStructuredPayload(value);
  if (normalized == null) {
    return "";
  }
  if (typeof normalized === "string") {
    return normalized;
  }
  try {
    return JSON.stringify(normalized, null, 2);
  } catch {
    return String(normalized);
  }
}

function readStructuredString(value: unknown): string | null {
  if (typeof value === "string" || typeof value === "number") {
    const normalized = String(value).trim();
    return normalized || null;
  }
  return null;
}

type EventLocationHint = {
  label: string;
  detail: string;
};

function buildContentDocumentLocationHint(payload: Record<string, unknown>): EventLocationHint | null {
  const documentId = readStructuredString(payload.document_id);
  if (!documentId) {
    return null;
  }

  const family = readStructuredString(payload.family);
  const docType = readStructuredString(payload.doc_type);
  const revisionId = readStructuredString(payload.current_revision_id);
  const legacyProjection =
    payload.legacy_projection && typeof payload.legacy_projection === "object" && !Array.isArray(payload.legacy_projection)
      ? (payload.legacy_projection as Record<string, unknown>)
      : null;
  const projectedArtifact =
    legacyProjection?.artifact && typeof legacyProjection.artifact === "object" && !Array.isArray(legacyProjection.artifact)
      ? (legacyProjection.artifact as Record<string, unknown>)
      : null;
  const projectedArtifactId = readStructuredString(projectedArtifact?.artifact_id);
  const parts = [
    "已写入统一内容网络",
    family || docType ? `${family ?? "document"} / ${docType ?? "unknown"}` : null,
    `文档 ID：${documentId}`,
    revisionId ? `当前版本：${revisionId}` : null,
    projectedArtifactId ? `兼容投影产物：${projectedArtifactId}` : null,
  ].filter(Boolean);

  return {
    label: "内容文档",
    detail: `${parts.join("，")}。`,
  };
}

function deriveEventLocationHints(item: ActivityFeedItem, payload: unknown): EventLocationHint[] {
  const normalizedPayload =
    payload && typeof payload === "object" && !Array.isArray(payload) ? (payload as Record<string, unknown>) : null;
  const hints: EventLocationHint[] = [];
  const acceptanceItemId =
    readStructuredString(normalizedPayload?.item_id) ??
    readStructuredString(normalizedPayload?.acceptance_item_id) ??
    item.acceptanceItemId ??
    null;
  const resultId =
    readStructuredString(normalizedPayload?.result_id) ?? readStructuredString(normalizedPayload?.latest_result_id);
  const canonId =
    readStructuredString(normalizedPayload?.linked_canon_id) ?? readStructuredString(normalizedPayload?.canon_id);
  const artifactId =
    readStructuredString(normalizedPayload?.linked_artifact_id) ?? readStructuredString(normalizedPayload?.artifact_id);
  const activeRoomStage = readStructuredString(normalizedPayload?.active_room_stage);
  const toolName = item.toolName ?? null;

  if (normalizedPayload && toolName && ["save_entity_doc", "save_state_sheet", "save_production_doc", "publish_consensus_doc"].includes(toolName)) {
    const contentDocHint = buildContentDocumentLocationHint(normalizedPayload);
    if (contentDocHint) {
      hints.push(contentDocHint);
    }
  }

  if (toolName === "complete_acceptance_item") {
    if (acceptanceItemId) {
      hints.push({
        label: "讨论项状态",
        detail: `当前讨论项已完成，讨论项 ID：${acceptanceItemId}。`,
      });
    }
    if (activeRoomStage) {
      hints.push({
        label: "频道焦点",
        detail: `流程焦点已切到 ${activeRoomStage}，可在左侧频道列表进入对应频道。`,
      });
    }
    return hints;
  }

  if (toolName === "review_acceptance_result" && (acceptanceItemId || resultId)) {
    hints.push({
      label: "评审结果",
      detail: `已把当前讨论项的评审结果写入验收流${acceptanceItemId ? `，讨论项 ID：${acceptanceItemId}` : ""}${
        resultId ? `，结果 ID：${resultId}` : ""
      }。`,
    });
  } else if (toolName === "save_acceptance_result" && (acceptanceItemId || resultId)) {
    hints.push({
      label: "阶段交付",
      detail: `已把本次阶段交付挂到当前讨论项${acceptanceItemId ? `，讨论项 ID：${acceptanceItemId}` : ""}${
        resultId ? `，结果 ID：${resultId}` : ""
      }。`,
    });
    hints.push({
      label: "讨论项",
      detail: `可在右侧“讨论项 / 验收项”查看${acceptanceItemId ? `，讨论项 ID：${acceptanceItemId}` : ""}${
        resultId ? `，结果 ID：${resultId}` : ""
      }。`,
    });
  } else if (acceptanceItemId || resultId) {
    hints.push({
      label: "讨论项",
      detail: `可在右侧“讨论项 / 验收项”查看${acceptanceItemId ? `，讨论项 ID：${acceptanceItemId}` : ""}${
        resultId ? `，结果 ID：${resultId}` : ""
      }。`,
    });
  }

  if (canonId) {
    hints.push({
      label: "设定资料",
      detail: `可在右侧“设定资料”查看，设定 ID：${canonId}。`,
    });
  }
  if (artifactId) {
    hints.push({
      label: "产物",
      detail: `可在右侧“产物”查看，产物 ID：${artifactId}。`,
    });
  }
  if (activeRoomStage) {
    hints.push({
      label: "频道焦点",
      detail: `流程焦点已切到 ${activeRoomStage}，可在左侧频道列表进入对应频道。`,
    });
  }
  return hints;
}

function formatStructuredValueInline(value: unknown): string {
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

function StructuredPayloadView({ value }: { value: unknown }) {
  const normalized = normalizeStructuredPayload(value);

  if (normalized == null || (typeof normalized === "string" && !normalized.trim())) {
    return <div className="text-[11px] text-muted-foreground">没有更多详细数据。</div>;
  }

  if (normalized && typeof normalized === "object" && !Array.isArray(normalized)) {
    return (
      <div className="space-y-2">
        {Object.entries(normalized as Record<string, unknown>).map(([key, entryValue]) => {
          const nested = Array.isArray(entryValue) || (entryValue !== null && typeof entryValue === "object");
          return (
            <div key={key} className="rounded-2xl border border-border/70 bg-white/80 px-3 py-2.5">
              <div className="text-[11px] font-medium uppercase tracking-[0.16em] text-muted-foreground">{key}</div>
              {nested ? (
                <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-words text-xs leading-6 text-foreground">
                  {stringifyStructuredPayload(entryValue)}
                </pre>
              ) : (
                <div className="mt-2 text-sm leading-6 text-foreground">{formatStructuredValueInline(entryValue)}</div>
              )}
            </div>
          );
        })}
      </div>
    );
  }

  return (
    <pre className="overflow-x-auto whitespace-pre-wrap break-words text-xs leading-6 text-foreground">
      {stringifyStructuredPayload(normalized)}
    </pre>
  );
}

function initials(label: string): string {
  const normalized = label.trim();
  if (!normalized) {
    return "A";
  }
  if (/[\u4e00-\u9fff]/.test(normalized)) {
    return normalized.slice(0, 1).toUpperCase();
  }
  return normalized
    .split(/\s+/)
    .map((item) => item.slice(0, 1))
    .join("")
    .slice(0, 2)
    .toUpperCase();
}

function normalizePermissionResource(
  resource: AgentPermissionResource | string,
  index: number,
  fallbackPrefix: string
): AgentPermissionResource {
  if (typeof resource === "string") {
    return fallbackPermissionResource(
      `${fallbackPrefix}_${index}`,
      resource,
      resource,
      "generic",
      null
    );
  }
  return {
    key: resource.key,
    label: resource.label,
    description: resource.description,
    scope: resource.scope,
    resource_kind: resource.resource_kind,
    supports_detail: Boolean(resource.supports_detail),
    detail_key: resource.detail_key ?? resource.key,
  };
}

function resolveAgentPermissions(agent: AgentProfile | null): AgentPermissionProfile {
  if (!agent?.permissions) {
    return FALLBACK_AGENT_PERMISSIONS;
  }
  return {
    ...FALLBACK_AGENT_PERMISSIONS,
    ...agent.permissions,
    tool_permissions: agent.permissions.tool_permissions ?? [],
    tool_details: agent.permissions.tool_details ?? [],
    delegation_permissions: agent.permissions.delegation_permissions ?? [],
    readable_resources: (agent.permissions.readable_resources ?? []).map((resource, index) =>
      normalizePermissionResource(resource, index, "readable")
    ),
    writable_resources: (agent.permissions.writable_resources ?? []).map((resource, index) =>
      normalizePermissionResource(resource, index, "writable")
    ),
    file_access_scope: agent.permissions.file_access_scope ?? [],
  };
}

function readAgentMetadataValue(agent: AgentProfile | null, key: string): unknown {
  if (!agent?.metadata || typeof agent.metadata !== "object") {
    return null;
  }
  return agent.metadata[key];
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function normalizeGovernanceCountMap(value: unknown): Record<string, number> {
  if (!isRecord(value)) {
    return {};
  }
  return Object.fromEntries(
    Object.entries(value)
      .map(([key, raw]) => [key, Number(raw)])
      .filter((entry): entry is [string, number] => Number.isFinite(entry[1]))
  );
}

function normalizeOptimizerRecommendations(value: unknown): AgentOptimizerRecommendation[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.flatMap((item) => {
    if (!isRecord(item) || typeof item.summary !== "string") {
      return [];
    }
    const target = item.target;
    if (target !== "agent" && target !== "code" && target !== "human") {
      return [];
    }
    const priority = item.priority;
    return [
      {
        target,
        priority: priority === "high" || priority === "medium" || priority === "low" ? priority : "medium",
        family: typeof item.family === "string" ? item.family : undefined,
        family_label: typeof item.family_label === "string" ? item.family_label : undefined,
        summary: item.summary,
        rationale: typeof item.rationale === "string" ? item.rationale : undefined,
        repeat_count: typeof item.repeat_count === "number" ? item.repeat_count : undefined,
        average_score: typeof item.average_score === "number" ? item.average_score : undefined,
        candidate_prompt_line:
          typeof item.candidate_prompt_line === "string" ? item.candidate_prompt_line : undefined,
      },
    ];
  });
}

function normalizeOptimizerIssueFamilies(value: unknown): AgentOptimizerIssueFamily[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.flatMap((item) => {
    if (!isRecord(item) || typeof item.family !== "string" || typeof item.label !== "string") {
      return [];
    }
    const evidence = Array.isArray(item.evidence)
      ? item.evidence.flatMap((entry) => {
          if (!isRecord(entry) || typeof entry.evaluation_id !== "string" || typeof entry.score !== "number") {
            return [];
          }
          return [
            {
              evaluation_id: entry.evaluation_id,
              score: entry.score,
              created_at: typeof entry.created_at === "string" ? entry.created_at : "",
              weaknesses_excerpt:
                typeof entry.weaknesses_excerpt === "string" ? entry.weaknesses_excerpt : undefined,
              recommendations_excerpt:
                typeof entry.recommendations_excerpt === "string" ? entry.recommendations_excerpt : undefined,
            },
          ];
        })
      : [];
    return [
      {
        family: item.family,
        label: item.label,
        repeat_count: typeof item.repeat_count === "number" ? item.repeat_count : 0,
        average_score: typeof item.average_score === "number" ? item.average_score : undefined,
        severity: typeof item.severity === "string" ? item.severity : undefined,
        evidence,
        recommendations: normalizeOptimizerRecommendations(item.recommendations),
      },
    ];
  });
}

function normalizeStringArray(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.filter((item): item is string => typeof item === "string" && item.trim().length > 0);
}

function sameStringList(left: string[], right: string[]): boolean {
  return left.length === right.length && left.every((item, index) => item === right[index]);
}

function normalizeOptimizerLayerProposals(value: unknown): AgentOptimizerLayerProposal[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.flatMap((item) => {
    if (!isRecord(item) || typeof item.layer !== "string" || typeof item.summary !== "string") {
      return [];
    }
    return [
      {
        layer: item.layer,
        mode: typeof item.mode === "string" ? item.mode : undefined,
        status: typeof item.status === "string" ? item.status : undefined,
        summary: item.summary,
        reason: typeof item.reason === "string" ? item.reason : undefined,
        source_families: normalizeStringArray(item.source_families),
        source_family_labels: normalizeStringArray(item.source_family_labels),
        recommendation_summaries: normalizeStringArray(item.recommendation_summaries),
        candidate_prompt_lines: normalizeStringArray(item.candidate_prompt_lines),
        extra_guidance: typeof item.extra_guidance === "string" ? item.extra_guidance : undefined,
        hold_reason: typeof item.hold_reason === "string" ? item.hold_reason : undefined,
        applied_at: typeof item.applied_at === "string" ? item.applied_at : undefined,
        applied_artifact: typeof item.applied_artifact === "string" ? item.applied_artifact : undefined,
        review_proposal_id: typeof item.review_proposal_id === "string" ? item.review_proposal_id : undefined,
        review_status: typeof item.review_status === "string" ? item.review_status : undefined,
        suggested_pack_names: normalizeStringArray(item.suggested_pack_names),
        selected_pack_names: normalizeStringArray(item.selected_pack_names),
        selected_prompt_lines: normalizeStringArray(item.selected_prompt_lines),
        applied_prompt_lines: normalizeStringArray(item.applied_prompt_lines),
        applied_patch_text: typeof item.applied_patch_text === "string" ? item.applied_patch_text : undefined,
      },
    ];
  });
}

function normalizeOptimizerExecutionSummary(value: unknown): AgentOptimizerExecutionSummary | undefined {
  if (!isRecord(value)) {
    return undefined;
  }
  return {
    executor_type: typeof value.executor_type === "string" ? value.executor_type : undefined,
    auto_apply_layers_supported: normalizeStringArray(value.auto_apply_layers_supported),
    applied_layers: normalizeStringArray(value.applied_layers),
    held_layers: normalizeStringArray(value.held_layers),
    review_required_layers: normalizeStringArray(value.review_required_layers),
  };
}

function normalizeAgentExperiencePacks(value: unknown): AgentExperiencePack[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.flatMap((item) => {
    if (!isRecord(item) || typeof item.name !== "string" || typeof item.title !== "string") {
      return [];
    }
    return [
      {
        name: item.name,
        title: item.title,
        description: typeof item.description === "string" ? item.description : undefined,
        content: typeof item.content === "string" ? item.content : undefined,
        source: typeof item.source === "string" ? item.source : undefined,
      },
    ];
  });
}

function normalizeAgentExperiencePackReviews(value: unknown): AgentExperiencePackReview[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.flatMap((item) => {
    if (!isRecord(item) || typeof item.proposal_id !== "string" || typeof item.status !== "string") {
      return [];
    }
    if (item.status !== "pending_review" && item.status !== "applied" && item.status !== "rejected") {
      return [];
    }
    return [
      {
        proposal_id: item.proposal_id,
        layer: typeof item.layer === "string" ? item.layer : undefined,
        status: item.status,
        summary: typeof item.summary === "string" ? item.summary : "",
        reason: typeof item.reason === "string" ? item.reason : undefined,
        source_families: normalizeStringArray(item.source_families),
        source_family_labels: normalizeStringArray(item.source_family_labels),
        recommendation_summaries: normalizeStringArray(item.recommendation_summaries),
        suggested_pack_names: normalizeStringArray(item.suggested_pack_names),
        selected_pack_names: normalizeStringArray(item.selected_pack_names),
        applied_pack_names: normalizeStringArray(item.applied_pack_names),
        created_at: typeof item.created_at === "string" ? item.created_at : undefined,
        updated_at: typeof item.updated_at === "string" ? item.updated_at : undefined,
        optimized_at: typeof item.optimized_at === "string" ? item.optimized_at : undefined,
        reviewed_at: typeof item.reviewed_at === "string" ? item.reviewed_at : undefined,
        optimizer_source: typeof item.optimizer_source === "string" ? item.optimizer_source : undefined,
        review_source: typeof item.review_source === "string" ? item.review_source : undefined,
        review_note: typeof item.review_note === "string" ? item.review_note : undefined,
      },
    ];
  });
}

function normalizeAgentBasePromptReviews(value: unknown): AgentBasePromptReview[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.flatMap((item) => {
    if (!isRecord(item) || typeof item.proposal_id !== "string" || typeof item.status !== "string") {
      return [];
    }
    if (item.status !== "pending_review" && item.status !== "applied" && item.status !== "rejected") {
      return [];
    }
    return [
      {
        proposal_id: item.proposal_id,
        layer: typeof item.layer === "string" ? item.layer : undefined,
        status: item.status,
        summary: typeof item.summary === "string" ? item.summary : "",
        reason: typeof item.reason === "string" ? item.reason : undefined,
        source_families: normalizeStringArray(item.source_families),
        source_family_labels: normalizeStringArray(item.source_family_labels),
        recommendation_summaries: normalizeStringArray(item.recommendation_summaries),
        suggested_prompt_lines: normalizeStringArray(item.suggested_prompt_lines),
        selected_prompt_lines: normalizeStringArray(item.selected_prompt_lines),
        applied_prompt_lines: normalizeStringArray(item.applied_prompt_lines),
        applied_patch_text: typeof item.applied_patch_text === "string" ? item.applied_patch_text : undefined,
        created_at: typeof item.created_at === "string" ? item.created_at : undefined,
        updated_at: typeof item.updated_at === "string" ? item.updated_at : undefined,
        optimized_at: typeof item.optimized_at === "string" ? item.optimized_at : undefined,
        reviewed_at: typeof item.reviewed_at === "string" ? item.reviewed_at : undefined,
        optimizer_source: typeof item.optimizer_source === "string" ? item.optimizer_source : undefined,
        review_source: typeof item.review_source === "string" ? item.review_source : undefined,
        review_note: typeof item.review_note === "string" ? item.review_note : undefined,
      },
    ];
  });
}

function resolveAgentBasePromptSupplement(agent: AgentProfile | null): {
  text: string | null;
  source: string | null;
  updatedAt: string | null;
} {
  const metadataPatch = readAgentMetadataValue(agent, "base_prompt_supplement");
  const metadataSource = readAgentMetadataValue(agent, "base_prompt_supplement_source");
  const metadataUpdatedAt = readAgentMetadataValue(agent, "base_prompt_supplement_updated_at");
  return {
    text:
      typeof agent?.base_prompt_supplement === "string"
        ? agent.base_prompt_supplement
        : typeof metadataPatch === "string"
          ? metadataPatch
          : null,
    source:
      typeof agent?.base_prompt_supplement_source === "string"
        ? agent.base_prompt_supplement_source
        : typeof metadataSource === "string"
          ? metadataSource
          : null,
    updatedAt:
      typeof agent?.base_prompt_supplement_updated_at === "string"
        ? agent.base_prompt_supplement_updated_at
        : typeof metadataUpdatedAt === "string"
          ? metadataUpdatedAt
          : null,
  };
}

function resolveAgentPromptPatch(agent: AgentProfile | null): {
  text: string | null;
  source: string | null;
  updatedAt: string | null;
} {
  const metadataPatch = readAgentMetadataValue(agent, "prompt_patch");
  const metadataSource = readAgentMetadataValue(agent, "prompt_patch_source");
  const metadataUpdatedAt = readAgentMetadataValue(agent, "prompt_patch_updated_at");
  return {
    text:
      typeof agent?.prompt_patch === "string"
        ? agent.prompt_patch
        : typeof metadataPatch === "string"
          ? metadataPatch
          : null,
    source:
      typeof agent?.prompt_patch_source === "string"
        ? agent.prompt_patch_source
        : typeof metadataSource === "string"
          ? metadataSource
          : null,
    updatedAt:
      typeof agent?.prompt_patch_updated_at === "string"
        ? agent.prompt_patch_updated_at
        : typeof metadataUpdatedAt === "string"
          ? metadataUpdatedAt
          : null,
  };
}

function resolveAgentExperiencePacks(agent: AgentProfile | null): {
  packs: AgentExperiencePack[];
  source: string | null;
  updatedAt: string | null;
} {
  const metadataSource = readAgentMetadataValue(agent, "experience_pack_source");
  const metadataUpdatedAt = readAgentMetadataValue(agent, "experience_pack_updated_at");
  return {
    packs: normalizeAgentExperiencePacks(agent?.experience_packs),
    source:
      typeof agent?.experience_pack_source === "string"
        ? agent.experience_pack_source
        : typeof metadataSource === "string"
          ? metadataSource
          : null,
    updatedAt:
      typeof agent?.experience_pack_updated_at === "string"
        ? agent.experience_pack_updated_at
        : typeof metadataUpdatedAt === "string"
          ? metadataUpdatedAt
          : null,
  };
}

function resolveAgentExperiencePackReviews(agent: AgentProfile | null): AgentExperiencePackReview[] {
  const metadataValue = readAgentMetadataValue(agent, "experience_pack_reviews");
  return normalizeAgentExperiencePackReviews(agent?.experience_pack_reviews ?? metadataValue);
}

function resolveAgentBasePromptReviews(agent: AgentProfile | null): AgentBasePromptReview[] {
  const metadataValue = readAgentMetadataValue(agent, "base_prompt_reviews");
  return normalizeAgentBasePromptReviews(agent?.base_prompt_reviews ?? metadataValue);
}

function resolveAgentOptimizerReport(agent: AgentProfile | null): {
  report: AgentOptimizerReport | null;
  source: string | null;
  updatedAt: string | null;
} {
  const metadataReport = readAgentMetadataValue(agent, "optimizer_report");
  const metadataSource = readAgentMetadataValue(agent, "optimizer_report_source");
  const metadataUpdatedAt = readAgentMetadataValue(agent, "optimizer_report_updated_at");
  const rawReport =
    agent?.optimizer_report && typeof agent.optimizer_report === "object"
      ? agent.optimizer_report
      : isRecord(metadataReport)
        ? metadataReport
        : null;
  const source =
    typeof agent?.optimizer_report_source === "string"
      ? agent.optimizer_report_source
      : typeof metadataSource === "string"
        ? metadataSource
        : null;
  const updatedAt =
    typeof agent?.optimizer_report_updated_at === "string"
      ? agent.optimizer_report_updated_at
      : typeof metadataUpdatedAt === "string"
        ? metadataUpdatedAt
        : null;
  if (!rawReport) {
    return { report: null, source, updatedAt };
  }
  const inputSummary = isRecord(rawReport.input_summary) ? rawReport.input_summary : null;
  const lowScoreSummary = isRecord(rawReport.low_score_summary) ? rawReport.low_score_summary : null;
  const latestEvaluation = isRecord(rawReport.latest_evaluation) ? rawReport.latest_evaluation : null;
  const recommendationTargets = isRecord(rawReport.recommendations_by_target) ? rawReport.recommendations_by_target : null;
  const executionSummary = normalizeOptimizerExecutionSummary(rawReport.execution_summary);
  return {
    source,
    updatedAt,
    report: {
      optimizer_type: typeof rawReport.optimizer_type === "string" ? rawReport.optimizer_type : undefined,
      optimized_at: typeof rawReport.optimized_at === "string" ? rawReport.optimized_at : undefined,
      agent_id: typeof rawReport.agent_id === "string" ? rawReport.agent_id : undefined,
      agent_name: typeof rawReport.agent_name === "string" ? rawReport.agent_name : undefined,
      prompt_patch_status:
        typeof rawReport.prompt_patch_status === "string" ? rawReport.prompt_patch_status : undefined,
      hold_reason: typeof rawReport.hold_reason === "string" ? rawReport.hold_reason : undefined,
      input_summary: inputSummary
        ? {
            current_prompt_chars:
              typeof inputSummary.current_prompt_chars === "number" ? inputSummary.current_prompt_chars : undefined,
            current_prompt_hash:
              typeof inputSummary.current_prompt_hash === "string" ? inputSummary.current_prompt_hash : undefined,
            current_prompt_preview:
              typeof inputSummary.current_prompt_preview === "string"
                ? inputSummary.current_prompt_preview
                : undefined,
            evaluation_window_size:
              typeof inputSummary.evaluation_window_size === "number"
                ? inputSummary.evaluation_window_size
                : undefined,
            governance_signal_present:
              typeof inputSummary.governance_signal_present === "boolean"
                ? inputSummary.governance_signal_present
                : undefined,
          }
        : undefined,
      low_score_summary: lowScoreSummary
        ? {
            window_evaluation_count:
              typeof lowScoreSummary.window_evaluation_count === "number"
                ? lowScoreSummary.window_evaluation_count
                : undefined,
            low_score_count:
              typeof lowScoreSummary.low_score_count === "number" ? lowScoreSummary.low_score_count : undefined,
            repeated_family_count:
              typeof lowScoreSummary.repeated_family_count === "number"
                ? lowScoreSummary.repeated_family_count
                : undefined,
            average_low_score:
              typeof lowScoreSummary.average_low_score === "number" ? lowScoreSummary.average_low_score : undefined,
            latest_low_score:
              typeof lowScoreSummary.latest_low_score === "number" ? lowScoreSummary.latest_low_score : undefined,
            low_score_threshold:
              typeof lowScoreSummary.low_score_threshold === "number"
                ? lowScoreSummary.low_score_threshold
                : undefined,
            repeat_threshold:
              typeof lowScoreSummary.repeat_threshold === "number" ? lowScoreSummary.repeat_threshold : undefined,
          }
        : undefined,
      latest_evaluation: latestEvaluation
        ? {
            evaluation_id:
              typeof latestEvaluation.evaluation_id === "string" ? latestEvaluation.evaluation_id : undefined,
            score: typeof latestEvaluation.score === "number" ? latestEvaluation.score : undefined,
            strengths_excerpt:
              typeof latestEvaluation.strengths_excerpt === "string"
                ? latestEvaluation.strengths_excerpt
                : undefined,
            weaknesses_excerpt:
              typeof latestEvaluation.weaknesses_excerpt === "string"
                ? latestEvaluation.weaknesses_excerpt
                : undefined,
            recommendations_excerpt:
              typeof latestEvaluation.recommendations_excerpt === "string"
                ? latestEvaluation.recommendations_excerpt
                : undefined,
          }
        : undefined,
      issue_families: normalizeOptimizerIssueFamilies(rawReport.issue_families),
      recommendations_by_target: {
        agent: normalizeOptimizerRecommendations(recommendationTargets?.agent),
        code: normalizeOptimizerRecommendations(recommendationTargets?.code),
        human: normalizeOptimizerRecommendations(recommendationTargets?.human),
      },
      layer_proposals: normalizeOptimizerLayerProposals(rawReport.layer_proposals),
      execution_summary: executionSummary,
      selected_prompt_lines: Array.isArray(rawReport.selected_prompt_lines)
        ? rawReport.selected_prompt_lines.filter((item): item is string => typeof item === "string")
        : [],
      extra_guidance: typeof rawReport.extra_guidance === "string" ? rawReport.extra_guidance : undefined,
    },
  };
}

function resolveAgentGovernanceSignals(agent: AgentProfile | null): AgentGovernanceSignals | null {
  const candidate = agent?.governance_signals ?? readAgentMetadataValue(agent, "last_governance_signals");
  if (!isRecord(candidate)) {
    return null;
  }
  return {
    source: typeof candidate.source === "string" ? candidate.source : undefined,
    target_agent_name: typeof candidate.target_agent_name === "string" ? candidate.target_agent_name : undefined,
    target_room_stages: Array.isArray(candidate.target_room_stages)
      ? candidate.target_room_stages.filter((item): item is string => typeof item === "string")
      : [],
    packet_scan_count: typeof candidate.packet_scan_count === "number" ? candidate.packet_scan_count : undefined,
    relevant_packet_count:
      typeof candidate.relevant_packet_count === "number" ? candidate.relevant_packet_count : undefined,
    tool_calls: normalizeGovernanceCountMap(candidate.tool_calls),
    negative_outcomes: normalizeGovernanceCountMap(candidate.negative_outcomes),
  };
}

const GOVERNANCE_TOOL_LABELS: Record<string, string> = {
  list_project_agents: "查看现有协作者",
  ensure_specialist_agent: "补专用协作者",
  create_project_agent: "新建协作者",
  invite_agent_to_room: "邀请进频道",
};

const GOVERNANCE_OUTCOME_LABELS: Record<string, string> = {
  review_rejected: "review 未通过",
  stage_advance_blocked: "阶段推进被拦",
  rollback_received_total: "收到 rollback",
  rollback_received_open: "当前未收口 rollback",
};

const OPTIMIZER_TARGET_LABELS: Record<AgentOptimizerRecommendation["target"], string> = {
  agent: "建议推 Agent 优化",
  code: "建议推代码优化",
  human: "建议推人来优化",
};

const OPTIMIZER_LAYER_LABELS: Record<string, string> = {
  project_patch: "项目 Patch",
  experience_pack: "经验包 / 方法论",
  base_prompt_review: "基础 Prompt 复核",
  code: "代码改造",
  human: "人工处理",
};

const OPTIMIZER_LAYER_MODE_LABELS: Record<string, string> = {
  auto_apply: "自动执行候选",
  review_required: "需要复核",
};

const OPTIMIZER_LAYER_STATUS_LABELS: Record<string, string> = {
  applied: "已执行",
  held: "暂缓",
  rejected: "已驳回",
  review_required: "待复核",
  pending: "待处理",
};

const EXPERIENCE_PACK_REVIEW_STATUS_LABELS: Record<AgentExperiencePackReview["status"], string> = {
  pending_review: "待审核",
  applied: "已应用",
  rejected: "已驳回",
};

const BASE_PROMPT_REVIEW_STATUS_LABELS: Record<AgentBasePromptReview["status"], string> = {
  pending_review: "待审核",
  applied: "已应用",
  rejected: "已驳回",
};

type DetailItem =
  | {
      kind: "artifact";
      title: string;
      subtitle: string;
      status: string;
      content: string;
    }
  | {
      kind: "canon";
      title: string;
      subtitle: string;
      status: string;
      content: string;
      canonId: string;
      category: string;
      version: number;
      canCancel: boolean;
    }
  | {
      kind: "acceptance";
      item: AcceptanceItem;
      roomTitle: string;
      roomStage: string;
    }
  | {
      kind: "rollback";
      request: RollbackRequest;
    };

type AcceptanceEditorState = {
  mode: "create" | "edit";
  itemId: string | null;
  roomStage: string;
  title: string;
  supplementalContent: string;
  expectedResult: string;
  discussionDirection: string;
  criteriaText: string;
};

const ACCEPTANCE_STATUS_META: Record<
  AcceptanceItem["status"],
  {
    label: string;
    badgeClassName: string;
    cardClassName: string;
  }
> = {
  pending: {
    label: "待讨论",
    badgeClassName: "border-slate-300 bg-slate-50 text-slate-700",
    cardClassName: "border-slate-200 bg-white hover:border-primary/35",
  },
  discussing: {
    label: "当前讨论",
    badgeClassName: "border-blue-300 bg-blue-50 text-blue-700",
    cardClassName: "border-blue-200 bg-blue-50/60 hover:border-blue-300",
  },
  review_pending: {
      label: "待复核",
    badgeClassName: "border-amber-300 bg-amber-50 text-amber-700",
    cardClassName: "border-amber-200 bg-amber-50/70 hover:border-amber-300",
  },
  completed: {
    label: "已完成",
    badgeClassName: "border-emerald-300 bg-emerald-50 text-emerald-700",
    cardClassName: "border-emerald-200 bg-emerald-50/70 hover:border-emerald-300",
  },
  archived: {
    label: "已归档",
    badgeClassName: "border-zinc-300 bg-zinc-50 text-zinc-600",
    cardClassName: "border-zinc-200 bg-zinc-50/80 hover:border-zinc-300",
  },
};

const EMPTY_ROLLBACK_SUMMARY: RollbackSummary = {
  total: 0,
  open_total: 0,
  open_hard: 0,
  open_soft: 0,
  blocking_room_stages: [],
  blocking_target_room_stage: null,
};
const EMPTY_ACCEPTANCE_ITEMS_BY_ROOM: Record<string, AcceptanceItem[]> = {};
const EMPTY_ACCEPTANCE_SUMMARY_BY_ROOM: Record<string, AcceptanceRoomSummary> = {};
const EMPTY_ACCEPTANCE_ITEMS: AcceptanceItem[] = [];
const EMPTY_ROLLBACK_REQUESTS: RollbackRequest[] = [];
const EMPTY_AGENT_BASE_PROMPT_REVIEWS: AgentBasePromptReview[] = [];
const EMPTY_AGENT_EXPERIENCE_REVIEWS: AgentExperiencePackReview[] = [];
const DEFAULT_REVIEW_POLICY: ReviewPolicy = {
  granularity: "per_item",
  trigger: "manual",
};

function AgentAvatar({
  label,
  onClick,
}: {
  label: string;
  onClick?: () => void;
}) {
  const avatar = (
    <Avatar className="size-8 border border-border/70 bg-white">
      <AvatarFallback className="bg-transparent text-[11px] font-semibold text-primary">{initials(label)}</AvatarFallback>
    </Avatar>
  );

  if (!onClick) {
    return avatar;
  }

  return (
    <button className="rounded-full transition hover:scale-[1.02]" onClick={onClick} type="button">
      {avatar}
    </button>
  );
}

function truncateInline(text: string, limit = 120): string {
  const normalized = text.replace(/\s+/g, " ").trim();
  if (normalized.length <= limit) {
    return normalized;
  }
  return `${normalized.slice(0, limit).trimEnd()}...`;
}

function compactEventHeadline(label: string, kind: string, content: string): string {
  const normalized = content.trim();
  if (!normalized) {
    return `${label} 路 ${kind}`;
  }
  const firstLine = normalized.split("\n")[0] ?? normalized;
  return truncateInline(firstLine, 90);
}

type ActivityFeedItem = Extract<FeedItem, { type: "event" }>;

function resolveEventIcon(item: ActivityFeedItem) {
  if (item.kind === "error" || item.signal === "error") {
    return CircleAlert;
  }
  if (item.toolName === "create_project_agent" || item.toolName === "invite_agent_to_room") {
    return UserPlus;
  }
  return Wrench;
}

function EventCard({
  item,
  acceptanceTitle,
  expanded,
  onToggle,
  compact = false,
}: {
  item: ActivityFeedItem;
  acceptanceTitle?: string | null;
  expanded: boolean;
  onToggle: () => void;
  compact?: boolean;
}) {
  const headline = compactEventHeadline(item.label, item.kind, item.content);
  const payload = normalizeStructuredPayload(item.structuredContent);
  const locationHints = deriveEventLocationHints(item, payload);
  const hasPayload =
    payload != null &&
    (!(typeof payload === "string") || payload.trim().length > 0) &&
    (!(Array.isArray(payload)) || payload.length > 0) &&
    (!(payload && typeof payload === "object" && !Array.isArray(payload)) ||
      Object.keys(payload as Record<string, unknown>).length > 0);
  const fallbackText = item.content.trim() && item.content.trim() !== headline ? item.content.trim() : "";
  const isAlwaysExpand = ALWAYS_EXPAND_EVENT_KINDS.has(item.kind);
  const canExpand = (hasPayload || Boolean(fallbackText) || locationHints.length > 0) && !isAlwaysExpand;
  const Icon = resolveEventIcon(item);
  const compactMode = compact || item.signal === "low" || LOW_SIGNAL_EVENT_KINDS.has(item.kind);

  return (
    <div className="flex justify-center">
      <div
        className={
          compactMode
            ? "flex w-full max-w-[92%] items-start gap-2 rounded-2xl border border-border/70 bg-white/78 px-3 py-2.5"
            : "flex w-full max-w-[92%] items-start gap-3 rounded-[20px] border border-dashed border-border bg-accent/35 px-4 py-3"
        }
      >
        <div
          className={
            compactMode
              ? "mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-2xl bg-accent/55 text-primary"
              : "mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-2xl bg-white text-primary"
          }
        >
          <Icon className={compactMode ? "size-3.5" : "size-4"} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0 space-y-1">
              <div className={compactMode ? "text-xs font-medium text-foreground" : "text-sm font-medium text-foreground"}>
                {headline}
              </div>
              <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
                {item.toolName ? <Badge variant="outline">{item.toolName}</Badge> : <Badge variant="outline">{item.kind}</Badge>}
                <span>{item.label}</span>
                <span>{formatDate(item.timestamp)}</span>
                {acceptanceTitle ? <Badge variant="outline">{acceptanceTitle}</Badge> : null}
              </div>
            </div>
            {canExpand ? (
              <button
                className="inline-flex shrink-0 items-center gap-1 rounded-full border border-border/80 bg-white/80 px-2 py-1 text-[11px] text-muted-foreground transition hover:border-primary/35 hover:text-foreground"
                onClick={onToggle}
                type="button"
              >
                {expanded ? <ChevronUp className="size-3.5" /> : <ChevronDown className="size-3.5" />}
                {expanded ? "收起" : "展开"}
              </button>
            ) : null}
          </div>
          {expanded ? (
            <div className="mt-3 space-y-3">
              {locationHints.length ? (
                <div className="space-y-2">
                  {locationHints.map((hint) => (
                    <div key={`${hint.label}-${hint.detail}`} className="rounded-2xl border border-primary/15 bg-primary/5 px-3 py-2.5">
                      <div className="text-[11px] font-medium uppercase tracking-[0.16em] text-primary/70">{hint.label}</div>
                      <div className="mt-1 text-xs leading-6 text-foreground">{hint.detail}</div>
                    </div>
                  ))}
                </div>
              ) : null}
              {hasPayload ? <StructuredPayloadView value={payload} /> : null}
              {fallbackText ? (
                <div className="whitespace-pre-wrap break-words rounded-2xl border border-dashed border-border bg-background/70 px-3 py-2.5 text-xs leading-6 text-muted-foreground">
                  {fallbackText}
                </div>
              ) : null}
            </div>
          ) : !compactMode && fallbackText ? (
            <div className="mt-2 text-sm leading-6 text-muted-foreground">{truncateInline(fallbackText, 140)}</div>
          ) : null}
        </div>
      </div>
    </div>
  );
}

type StructuredMessageSummary = {
  title: string;
  highlights: string[];
  details: string;
};

function extractNumberField(raw: string, key: string): string | null {
  const pattern = new RegExp(`['"]${key}['"]\\s*:\\s*([0-9]+(?:\\.[0-9]+)?)`, "i");
  const match = raw.match(pattern);
  return match?.[1] ?? null;
}

function extractBooleanField(raw: string, key: string): boolean | null {
  const pattern = new RegExp(`['"]${key}['"]\\s*:\\s*(True|False|true|false)`, "i");
  const match = raw.match(pattern);
  if (!match?.[1]) {
    return null;
  }
  return match[1].toLowerCase() === "true";
}

function extractListSection(raw: string, key: string): string | null {
  const pattern = new RegExp(`['"]${key}['"]\\s*:\\s*\\[([\\s\\S]*?)\\]`, "i");
  const match = raw.match(pattern);
  return match?.[1] ?? null;
}

function extractQuotedValues(raw: string): string[] {
  const values: string[] = [];
  const pattern = /['"]([^'"]+)['"]/g;
  let match = pattern.exec(raw);
  while (match) {
    const value = match[1]?.trim();
    if (value) {
      values.push(value);
    }
    match = pattern.exec(raw);
  }
  return values;
}

function prettyLooseObject(raw: string): string {
  const normalized = raw.trim();
  if (!normalized) {
    return normalized;
  }
  try {
    return JSON.stringify(JSON.parse(normalized), null, 2);
  } catch {
    return normalized
      .replace(/^\{\s*/, "{\n")
      .replace(/\s*\}$/, "\n}")
      .replace(/,\s*(['"])/g, ",\n$1");
  }
}

function buildStructuredMessageSummary(content: string): StructuredMessageSummary | null {
  const raw = content.trim();
  if (!raw.startsWith("{")) {
    return null;
  }
  if (!/complexity_score|threshold_hit|created_agents|invited_agents|specialties/i.test(raw)) {
    return null;
  }

  const highlights: string[] = [];
  const complexity = extractNumberField(raw, "complexity_score");
  if (complexity) {
    highlights.push(`复杂度 ${complexity}`);
  }

  const thresholdHit = extractBooleanField(raw, "threshold_hit");
  if (thresholdHit !== null) {
    highlights.push(thresholdHit ? "触发协作" : "未触发协作");
  }

  const specialtiesSection = extractListSection(raw, "specialties");
  if (specialtiesSection) {
    const specialties = Array.from(new Set(extractQuotedValues(specialtiesSection))).slice(0, 3);
    if (specialties.length) {
      highlights.push(`专长: ${specialties.join(", ")}`);
    }
  }

  const createdSection = extractListSection(raw, "created_agents");
  if (createdSection) {
    const createdCount = (createdSection.match(/['"]agent_id['"]\s*:/g) ?? []).length;
    highlights.push(`新建 ${createdCount}`);
  }

  const invitedSection = extractListSection(raw, "invited_agents");
  if (invitedSection) {
    const invitedCount = (invitedSection.match(/['"]agent_id['"]\s*:/g) ?? []).length;
    highlights.push(`邀请 ${invitedCount}`);
  }

  if (!highlights.length) {
    return null;
  }

  return {
    title: "协作调度摘要",
    highlights,
    details: prettyLooseObject(raw),
  };
}

const stageSuggestions: Record<string, string[]> = {
  stage1_world: [
    "请先梳理这个故事的世界设定和核心冲突。",
    "我想写历史穿越题材，请先给出三个方向不同的设定提案。",
    "请补全主角与核心势力之间的关系设定。",
  ],
  stage2_outline: [
    "请把故事拆成三幕结构，再展开卷纲和章节推进。",
    "请围绕当前主线转折，给出主线和三条副线。",
    "把第一卷的细纲拆到章节级。",
  ],
  stage3_director: [
    "请继续推进当前目标章节，并兼顾伏笔与角色状态。",
    "请把这一章的冲突再推高一些，但不要破坏设定可信度。",
    "请重写这一章，让主角的策略更聪明。",
  ],
};

const stageNames: Record<string, string> = {
  stage1_world: "大纲频道",
  stage2_outline: "细纲频道",
  stage3_director: "章节频道",
};

function resolveRoomStageLabel(stage: string): string {
  return stageNames[stage] ?? stage;
}

function resolveAcceptanceSourceLabel(sourceType: AcceptanceItem["source_type"]): string {
  if (sourceType === "system") {
    return "系统项";
  }
  if (sourceType === "rollback") {
    return "回退项";
  }
  return "自定义项";
}

function canRequestAcceptanceReview(item: AcceptanceItem): boolean {
  return Boolean(item.latest_result_id);
}

function canRequestRoomStageReview(summary: AcceptanceRoomSummary | null | undefined): boolean {
  return Boolean(summary && summary.total > 0 && summary.open_items === 0);
}

function resolveRoomStageReviewMeta(
  review: RoomStageReviewRecord | null | undefined,
  summary: AcceptanceRoomSummary | null | undefined
): { label: string; description: string } {
  if (!summary || summary.total === 0) {
    return { label: "暂无频道复核", description: "当前频道还没有可复核的讨论项。" };
  }
  if (!canRequestRoomStageReview(summary)) {
    return {
      label: "未到频道复核",
      description: `当前还有 ${summary.open_items} 个未完成讨论项，先把频道内讨论项收口。`,
    };
  }
  if (!review) {
    return { label: "待频道复核", description: "当前频道讨论项已收口，但还没有 reviewer 的频道级复核结果。" };
  }
  if (review.is_current === false || review.status === "stale") {
    return { label: "频道复核已失效", description: "频道内容在复核后又发生了变化，需要重新发起频道复核。" };
  }
  if (review.review_passed === true) {
    return { label: "频道复核通过", description: "reviewer 已确认当前频道可以作为交接结果。" };
  }
  if (review.review_passed === false) {
    return { label: "频道复核未通过", description: "reviewer 已给出频道级缺口，需要补齐后再复核。" };
  }
  return { label: "频道复核待定", description: "频道级复核已触发，但当前还没有明确结论。" };
}

function moveItem<T>(items: T[], fromId: string, toId: string, getId: (item: T) => string): T[] {
  if (fromId === toId) {
    return items;
  }
  const next = [...items];
  const fromIndex = next.findIndex((item) => getId(item) === fromId);
  const toIndex = next.findIndex((item) => getId(item) === toId);
  if (fromIndex < 0 || toIndex < 0) {
    return items;
  }
  const [moved] = next.splice(fromIndex, 1);
  next.splice(toIndex, 0, moved);
  return next;
}

function formatAcceptanceCriteria(criteria: unknown[]): string[] {
  return criteria
    .map((entry) => {
      if (typeof entry === "string") {
        return entry.trim();
      }
      if (!entry || typeof entry !== "object") {
        return "";
      }
      const parts: string[] = [];
      const category = String((entry as { category?: unknown }).category ?? "").trim();
      const expected = (entry as { expected?: unknown }).expected;
      const action = String((entry as { action?: unknown }).action ?? "").trim();
      if (category) {
        parts.push(`类型：${category}`);
      }
      if (expected !== undefined && expected !== null && `${expected}`.trim()) {
        if (Array.isArray(expected)) {
          parts.push(`要求：${expected.map((item) => String(item)).join("、")}`);
        } else if (typeof expected === "object") {
          parts.push(`要求：${JSON.stringify(expected, null, 2)}`);
        } else {
          parts.push(`要求：${String(expected).trim()}`);
        }
      }
      if (action) {
        parts.push(`动作：${action}`);
      }
      return parts.join(" · ");
    })
    .filter(Boolean);
}

function criteriaTextFromItem(item: AcceptanceItem): string {
  return formatAcceptanceCriteria(item.acceptance_criteria).join("\n");
}

function buildAcceptanceHoverSummary(item: AcceptanceItem): string {
  const latestSummary = item.latest_result?.summary?.trim();
  if (latestSummary) {
    return latestSummary;
  }
  if (item.expected_result.trim()) {
    return item.expected_result.trim();
  }
  if (item.supplemental_content.trim()) {
    return item.supplemental_content.trim();
  }
  return item.title;
}

function stringifyDetailValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "暂无";
  }
  if (typeof value === "string") {
    return value.trim() || "暂无";
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  if (Array.isArray(value)) {
    return value.length ? value.map((item) => stringifyDetailValue(item)).join("、") : "暂无";
  }
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function getAcceptanceStatusLabel(item: AcceptanceItem): string {
  if (item.status === "review_pending" && item.review_passed) {
    return "复核通过";
  }
  return ACCEPTANCE_STATUS_META[item.status].label;
}

function getAcceptanceCardClassName(item: AcceptanceItem): string {
  if (item.status === "review_pending" && item.review_passed) {
    return ACCEPTANCE_STATUS_META.completed.cardClassName;
  }
  return ACCEPTANCE_STATUS_META[item.status].cardClassName;
}

function buildRoomRecommendedAction(
  roomStage: string,
  workflow: WorkflowState,
  rooms: Room[],
  roomSummary?: AcceptanceRoomSummary | null,
  projectSummary?: ProjectAcceptanceSummary | null,
  currentItem?: AcceptanceItem | null
): string {
  if (currentItem) {
    if (currentItem.status === "review_pending") {
      if (currentItem.review_passed) {
        return `「${currentItem.title}」已复核通过，等待进入下一项或推进阶段。`;
      }
      return `当前先收口「${currentItem.title}」的复核结论，reviewer 通过后才能进入下一项。`;
    }
    return `当前优先围绕「${currentItem.title}」推进讨论，先产出满足要求的阶段结果。`;
  }

  if (!roomSummary || roomSummary.total === 0) {
    return roomStage.startsWith("custom_")
      ? "这个频道还没有推进清单，可以先添加一个自定义讨论项。"
      : "当前频道暂无可见清单项，可以先补充阶段要求或继续查看公共资料。";
  }

  if (roomSummary.is_completed) {
    if (projectSummary && !projectSummary.all_rooms_completed) {
      const nextStage = projectSummary.pending_room_stages.find((stage) => stage !== roomStage);
      if (nextStage) {
        const nextRoomLabel = rooms.find((room) => room.stage === nextStage)?.title ?? resolveRoomStageLabel(nextStage);
        return `当前频道验收已完成，下一步必须推进 ${nextRoomLabel}。`;
      }
    }
    if (workflow.can_generate_chapter) {
      return `全部频道验收已完成，可以生成第 ${workflow.chapter_gate.target_chapter_number} 章。`;
    }
    return "当前频道验收已完成，但章节硬前置仍未全部满足，请继续补齐后续阶段。";
  }

  if (roomSummary.review_pending > 0) {
    return `当前频道有 ${roomSummary.review_pending} 个结果待复核，复核通过后才能往下走。`;
  }

  if (roomSummary.pending > 0) {
    return `当前频道还有 ${roomSummary.pending} 个待讨论项，用户可以先拖动排序再推进。`;
  }

  return "当前频道仍有未完结项，请继续补齐结果并完成复核。";
}

function buildChecklistSummary(
  stageLabel: string,
  roomSummary?: AcceptanceRoomSummary | null,
  projectSummary?: ProjectAcceptanceSummary | null,
  currentItem?: AcceptanceItem | null
): string {
  const roomStatus = roomSummary
    ? `${roomSummary.open_items} 项未完结，已完成 ${roomSummary.completed} 项`
    : `${stageLabel} 暂无清单`;
  const currentStatus = currentItem
    ? `${ACCEPTANCE_STATUS_META[currentItem.status].label}：${currentItem.title}`
    : roomSummary?.is_completed
      ? "本频道已完成"
      : "等待进入下一项";
  const overallStatus = projectSummary
    ? `整体 ${projectSummary.completed_rooms}/${projectSummary.total_rooms} 频道完成`
    : "";
  return [currentStatus, roomStatus, overallStatus].filter(Boolean).join(" · ");
}

function ExpandableText({
  content,
  collapsedHeightClassName = "max-h-[12rem]",
  contentClassName = "",
  buttonClassName = "",
  defaultExpanded = false,
}: ExpandableTextProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const normalized = content.trim();
  const shouldCollapse = normalized.length > 220 || normalized.split("\n").length > 5;

  if (!normalized) {
    return null;
  }

  return (
    <div className="space-y-2">
      <div
        className={`${contentClassName} ${
          shouldCollapse && !expanded ? `${collapsedHeightClassName} overflow-hidden` : ""
        }`}
      >
        {normalized}
      </div>
      {shouldCollapse ? (
        <button
          className={`inline-flex items-center gap-1 rounded-full border border-border/80 bg-white/80 px-2.5 py-1 text-[11px] text-muted-foreground transition hover:border-primary/35 hover:text-foreground ${buttonClassName}`}
          onClick={() => setExpanded((value) => !value)}
          type="button"
        >
          {expanded ? <ChevronUp className="size-3.5" /> : <ChevronDown className="size-3.5" />}
          {expanded ? "收起" : "展开"}
        </button>
      ) : null}
    </div>
  );
}

function ThinkingAwareContent({
  content,
  collapsedHeightClassName = "max-h-[12rem]",
  contentClassName = "",
  buttonClassName = "",
  defaultExpanded = false,
  thinkingLabel = "Thinking",
}: ThinkingAwareContentProps) {
  const segments = splitThinkingSegments(content);

  if (!segments.length) {
    return null;
  }

  if (!segments.some((segment) => segment.kind === "thinking")) {
    return (
      <ExpandableText
        content={content}
        collapsedHeightClassName={collapsedHeightClassName}
        contentClassName={contentClassName}
        buttonClassName={buttonClassName}
        defaultExpanded={defaultExpanded}
      />
    );
  }

  return (
    <div className="space-y-3">
      {segments.map((segment, index) =>
        segment.kind === "thinking" ? (
          <div key={`thinking-${index}`} className="rounded-2xl border border-border/70 bg-accent/25 px-3 py-3">
            <div className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted-foreground">
              {thinkingLabel}
            </div>
            <div className="mt-2">
              <ExpandableText
                content={segment.content}
                collapsedHeightClassName="max-h-[8rem]"
                contentClassName="whitespace-pre-wrap break-words text-[12px] leading-6 text-muted-foreground"
                buttonClassName="bg-white"
                defaultExpanded={defaultExpanded}
              />
            </div>
          </div>
        ) : (
          <ExpandableText
            key={`text-${index}`}
            content={segment.content}
            collapsedHeightClassName={collapsedHeightClassName}
            contentClassName={contentClassName}
            buttonClassName={buttonClassName}
            defaultExpanded={defaultExpanded}
          />
        )
      )}
    </div>
  );
}

function readRoomSeenMap(projectId: string): Record<string, string> {
  if (typeof window === "undefined") {
    return {};
  }
  try {
    const raw = window.localStorage.getItem(`${ROOM_SEEN_STORAGE_KEY}:${projectId}`);
    if (!raw) {
      return {};
    }
    return JSON.parse(raw) as Record<string, string>;
  } catch {
    return {};
  }
}

function saveRoomSeenMap(projectId: string, payload: Record<string, string>) {
  if (typeof window === "undefined") {
    return;
  }
  window.localStorage.setItem(`${ROOM_SEEN_STORAGE_KEY}:${projectId}`, JSON.stringify(payload));
}

function normalizeMentionToken(value: string): string {
  return value.replace(/\s+/g, "").trim();
}

function buildPreferredMention(label: string, fallbackName: string): string {
  const normalizedLabel = normalizeMentionToken(label);
  if (normalizedLabel) {
    return `@${normalizedLabel}`;
  }
  return `@${fallbackName.replace(/_agent$/i, "")}`;
}

function extractComposerMentionState(text: string, cursor: number): ComposerMentionState | null {
  const safeCursor = Math.max(0, Math.min(cursor, text.length));
  const prefix = text.slice(0, safeCursor);
  const atIndex = prefix.lastIndexOf("@");
  if (atIndex < 0) {
    return null;
  }
  const previousChar = atIndex > 0 ? prefix[atIndex - 1] : "";
  if (previousChar && !MENTION_BOUNDARY_RE.test(previousChar)) {
    return null;
  }
  const query = prefix.slice(atIndex + 1);
  if (!query || /[\s@]/.test(query)) {
    return query === "" ? { start: atIndex, end: safeCursor, query } : null;
  }
  return {
    start: atIndex,
    end: safeCursor,
    query,
  };
}

function isScrollViewportNearBottom(element: HTMLElement, threshold = 72): boolean {
  const remaining = element.scrollHeight - element.clientHeight - element.scrollTop;
  return remaining <= threshold;
}

const ChannelDiscussion = ({
  projectId,
  snapshot: incomingSnapshot,
  autoRunJob,
  onSnapshotChange,
  onActivateRoom,
  isRoomSwitching,
}: ChannelDiscussionProps) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);
  const conversationScrollAreaRef = useRef<HTMLDivElement | null>(null);
  const conversationScrollViewportRef = useRef<HTMLElement | null>(null);
  const shouldStickConversationToBottomRef = useRef(true);
  const [composerCursor, setComposerCursor] = useState(0);
  const [activeMentionIndex, setActiveMentionIndex] = useState(0);
  const [dismissedMentionKey, setDismissedMentionKey] = useState<string | null>(null);
  const [pendingRollbackTarget, setPendingRollbackTarget] = useState<RollbackTarget | null>(null);
  const [pendingRegenerateTarget, setPendingRegenerateTarget] = useState<RollbackTarget | null>(null);
  const [rollbackInclusive, setRollbackInclusive] = useState(false);
  const [roomDialogOpen, setRoomDialogOpen] = useState(false);
  const [agentDialogOpen, setAgentDialogOpen] = useState(false);
  const [newRoomTitle, setNewRoomTitle] = useState("");
  const [newRoomDescription, setNewRoomDescription] = useState("");
  const [newAgentLabel, setNewAgentLabel] = useState("");
  const [newAgentDescription, setNewAgentDescription] = useState("");
  const [autoInviteAgent, setAutoInviteAgent] = useState(true);
  const [isMutatingRoom, setIsMutatingRoom] = useState(false);
  const [isMutatingAgent, setIsMutatingAgent] = useState(false);
  const [agentProfileOpen, setAgentProfileOpen] = useState(false);
  const [selectedAgent, setSelectedAgent] = useState<AgentProfile | null>(null);
  const [agentProfileDetailView, setAgentProfileDetailView] = useState<AgentProfileDetailView>(
    DEFAULT_AGENT_PROFILE_DETAIL_VIEW
  );
  const [agentProfileNavOpen, setAgentProfileNavOpen] = useState<Record<AgentProfileNavGroup, boolean>>(
    DEFAULT_AGENT_PROFILE_NAV_OPEN
  );
  const [availableExperiencePacks, setAvailableExperiencePacks] = useState<AgentExperiencePack[]>([]);
  const [basePromptReviewSelections, setBasePromptReviewSelections] = useState<Record<string, string[]>>({});
  const [selectedExperiencePackNames, setSelectedExperiencePackNames] = useState<string[]>([]);
  const [experienceReviewSelections, setExperienceReviewSelections] = useState<Record<string, string[]>>({});
  const [reviewingBasePromptProposalId, setReviewingBasePromptProposalId] = useState<string | null>(null);
  const [isExperiencePackLoading, setIsExperiencePackLoading] = useState(false);
  const [isExperiencePackSaving, setIsExperiencePackSaving] = useState(false);
  const [reviewingExperienceProposalId, setReviewingExperienceProposalId] = useState<string | null>(null);
  const [experiencePackLoadError, setExperiencePackLoadError] = useState<string | null>(null);
  const [detailDialogOpen, setDetailDialogOpen] = useState(false);
  const [selectedDetail, setSelectedDetail] = useState<DetailItem | null>(null);
  const [acceptanceEditorOpen, setAcceptanceEditorOpen] = useState(false);
  const [acceptanceEditor, setAcceptanceEditor] = useState<AcceptanceEditorState | null>(null);
  const [isMutatingAcceptance, setIsMutatingAcceptance] = useState(false);
  const [requestingReviewItemId, setRequestingReviewItemId] = useState<string | null>(null);
  const [requestingRoomReviewStage, setRequestingRoomReviewStage] = useState<string | null>(null);
  const [isUpdatingReviewPolicy, setIsUpdatingReviewPolicy] = useState(false);
  const [sidebarTab, setSidebarTab] = useState<SidebarTab>("details");
  const [leftWidth, setLeftWidth] = useState(320);
  const [rightWidth, setRightWidth] = useState(540);
  const [dragging, setDragging] = useState<DragTarget>(null);
  const [draggingRoomId, setDraggingRoomId] = useState<string | null>(null);
  const [roomDropTargetId, setRoomDropTargetId] = useState<string | null>(null);
  const [draggingAcceptanceItemId, setDraggingAcceptanceItemId] = useState<string | null>(null);
  const [acceptanceDropTargetId, setAcceptanceDropTargetId] = useState<string | null>(null);
  const [roomSeenMap, setRoomSeenMap] = useState<Record<string, string>>(() => readRoomSeenMap(projectId));
  const [expandedEventIds, setExpandedEventIds] = useState<Record<string, boolean>>({});
  const [checklistExpanded, setChecklistExpanded] = useState(false);

  const currentRoom = incomingSnapshot.current_room;
  const {
    draft: message,
    setDraft: setMessage,
    isSending,
    streamPreview,
    send,
    rollback,
    regenerate,
    quote,
    isRollingBack: isTruncatingHistory,
    isRegenerating: isRegeneratingReply,
  } = useConversationController({
    projectId,
    roomStage: currentRoom?.stage ?? "",
    chainId: incomingSnapshot.chain_id ?? currentRoom?.chain_id ?? "",
    fetchLatestSnapshot: () => fetchProjectSnapshot(projectId, currentRoom?.stage ?? "", null),
    onSnapshotChange,
  });
  const activeConversation = streamPreview?.conversation ?? incomingSnapshot.conversation;
  const activeActivity = streamPreview?.activity ?? incomingSnapshot.activity;
  const regeneratablePacketIds = useMemo(() => {
    const packetIds = new Set<string>();
    let latestUserPacketId: string | null = null;
    for (const item of activeConversation) {
      if (item.role === "user") {
        latestUserPacketId = item.packet_id ?? null;
        continue;
      }
      if (item.role === "assistant" && latestUserPacketId) {
        packetIds.add(latestUserPacketId);
      }
    }
    return packetIds;
  }, [activeConversation]);
  const activeStreamPreview = useMemo(
    () => {
      const normalizedItems = (streamPreview?.stream_preview ?? incomingSnapshot.stream_preview).map((item) => ({
        ...item,
        content: buildStableStreamingContent(sanitizeStreamPreviewContent(item.content)),
      }));
      return filterPersistedStreamPreviewItems(normalizedItems, activeConversation);
    },
    [activeConversation, incomingSnapshot.stream_preview, streamPreview?.stream_preview]
  );
  const pendingStreamLabel = currentRoom?.owner_agent_label ?? "频道主";

  const approvedCanon = useMemo(
    () =>
      incomingSnapshot.canon_entries
        .filter((entry) => entry.status === "approved")
        .slice(-8)
        .reverse(),
    [incomingSnapshot.canon_entries]
  );
  const proposedCanon = useMemo(
    () =>
      incomingSnapshot.canon_entries
        .filter((entry) => entry.status === "proposed")
        .slice(-8)
        .reverse(),
    [incomingSnapshot.canon_entries]
  );

  const owner = incomingSnapshot.room_members.find((agent) => agent.agent_id === currentRoom?.owner_agent_id);
  const collaborators = incomingSnapshot.room_members.filter((agent) => agent.agent_id !== currentRoom?.owner_agent_id);
  const mentionableAgents = useMemo<MentionableAgent[]>(
    () =>
      incomingSnapshot.room_members.map((agent) => {
        const mentionText = buildPreferredMention(agent.label, agent.name);
        const searchTokens = Array.from(
          new Set([
            normalizeMentionToken(agent.label).toLowerCase(),
            normalizeMentionToken(agent.name).toLowerCase(),
            normalizeMentionToken(mentionText.slice(1)).toLowerCase(),
          ].filter(Boolean))
        );
        return {
          agent_id: agent.agent_id,
          name: agent.name,
          label: agent.label,
          description: agent.description,
          mentionText,
          searchTokens,
        };
      }),
    [incomingSnapshot.room_members]
  );
  const composerMentionState = useMemo(
    () => extractComposerMentionState(message, composerCursor),
    [composerCursor, message]
  );
  const composerMentionKey = composerMentionState ? `${composerMentionState.start}:${composerMentionState.query}` : null;
  const mentionSuggestions = useMemo(() => {
    if (!composerMentionState) {
      return [];
    }
    const normalizedQuery = normalizeMentionToken(composerMentionState.query).toLowerCase();
    return mentionableAgents
      .filter((agent) => {
        if (!normalizedQuery) {
          return true;
        }
        return agent.searchTokens.some((token) => token.includes(normalizedQuery));
      })
      .sort((left, right) => {
        if (left.agent_id === currentRoom?.owner_agent_id) {
          return -1;
        }
        if (right.agent_id === currentRoom?.owner_agent_id) {
          return 1;
        }
        return left.label.localeCompare(right.label, "zh-CN");
      });
  }, [composerMentionState, currentRoom?.owner_agent_id, mentionableAgents]);
  const mentionSuggestionsOpen =
    mentionSuggestions.length > 0 && composerMentionState !== null && composerMentionKey !== dismissedMentionKey;
  const roomStage = currentRoom?.stage ?? incomingSnapshot.rooms[0]?.stage ?? "stage1_world";
  const roomWorkflowMap = incomingSnapshot.room_workflows ?? {};
  const currentRoomWorkflow = roomWorkflowMap[roomStage] ?? incomingSnapshot.workflow;
  const roomScopedWorkflow = useMemo(
    () => ({
      ...incomingSnapshot.workflow,
      ...currentRoomWorkflow,
      stage: incomingSnapshot.workflow.stage,
      recommended_action: incomingSnapshot.workflow.recommended_action,
      chapter_gate: {
        ...currentRoomWorkflow.chapter_gate,
        allowed: incomingSnapshot.workflow.can_generate_chapter,
      },
      room_gate_summary: incomingSnapshot.workflow.room_gate_summary,
      blocking_room_stages: incomingSnapshot.workflow.blocking_room_stages,
      can_confirm: roomStage === "stage1_world" ? incomingSnapshot.workflow.can_confirm : false,
      can_generate_outline: roomStage === "stage1_world" ? incomingSnapshot.workflow.can_generate_outline : false,
      can_generate_chapter: incomingSnapshot.workflow.can_generate_chapter,
    }),
    [currentRoomWorkflow, incomingSnapshot.workflow, roomStage]
  );
  const snapshot = useMemo(
    () => ({
      ...incomingSnapshot,
      workflow: roomScopedWorkflow,
    }),
    [incomingSnapshot, roomScopedWorkflow]
  );
  const acceptanceItemsByRoom = snapshot.acceptance_items_by_room ?? EMPTY_ACCEPTANCE_ITEMS_BY_ROOM;
  const acceptanceSummaryByRoom = snapshot.acceptance_summary_by_room ?? EMPTY_ACCEPTANCE_SUMMARY_BY_ROOM;
  const projectAcceptanceSummary = snapshot.project_acceptance_summary;
  const rollbackRequests = snapshot.rollback_requests ?? EMPTY_ROLLBACK_REQUESTS;
  const rollbackSummary = snapshot.rollback_summary ?? snapshot.workflow.rollback_summary ?? EMPTY_ROLLBACK_SUMMARY;
  const roomAcceptanceItems = acceptanceItemsByRoom[roomStage] ?? EMPTY_ACCEPTANCE_ITEMS;
  const roomAcceptanceSummary = acceptanceSummaryByRoom[roomStage];
  const roomTitleByStage = useMemo(
    () =>
      snapshot.rooms.reduce<Record<string, string>>((accumulator, room) => {
        accumulator[room.stage] = room.title;
        return accumulator;
      }, {}),
    [snapshot.rooms]
  );
  const acceptanceItemMap = useMemo(
    () =>
      Object.values(acceptanceItemsByRoom)
        .flat()
        .reduce<Record<string, AcceptanceItem>>((accumulator, item) => {
          accumulator[item.item_id] = item;
          return accumulator;
        }, {}),
    [acceptanceItemsByRoom]
  );
  const openRollbackRequests = useMemo(
    () => rollbackRequests.filter((request) => request.status === "open").sort(compareRollbackRequests),
    [rollbackRequests]
  );
  const roomIncomingRollbackRequests = useMemo(
    () => openRollbackRequests.filter((request) => request.target_room_stage === roomStage),
    [openRollbackRequests, roomStage]
  );
  const roomOutgoingRollbackRequests = useMemo(
    () => openRollbackRequests.filter((request) => request.source_room_stage === roomStage),
    [openRollbackRequests, roomStage]
  );
  const resolvedRollbackRequests = useMemo(
    () =>
      rollbackRequests
        .filter((request) => request.status === "resolved")
        .sort((left, right) => right.updated_at.localeCompare(left.updated_at)),
    [rollbackRequests]
  );
  const roomRelevantRollbackRequests = useMemo(() => {
    const relevant = openRollbackRequests.filter(
      (request) => request.target_room_stage === roomStage || request.source_room_stage === roomStage
    );
    return relevant.length ? relevant : openRollbackRequests.slice(0, 2);
  }, [openRollbackRequests, roomStage]);
  const recentResolvedRollbackRequests = useMemo(() => {
    const relevant = resolvedRollbackRequests.filter(
      (request) => request.target_room_stage === roomStage || request.source_room_stage === roomStage
    );
    return (relevant.length ? relevant : resolvedRollbackRequests).slice(0, 3);
  }, [resolvedRollbackRequests, roomStage]);
  const rollbackHeadline = useMemo(() => {
    if (!rollbackSummary.open_total) {
      return "当前没有打开的回退请求。";
    }
    if (roomIncomingRollbackRequests.length) {
      return `当前频道有 ${roomIncomingRollbackRequests.length} 个回退请求待修补。`;
    }
    if (roomOutgoingRollbackRequests.length) {
      return `当前频道有 ${roomOutgoingRollbackRequests.length} 个回退请求正在等待上游修复。`;
    }
    return `项目当前有 ${rollbackSummary.open_total} 个打开的回退请求。`;
  }, [rollbackSummary.open_total, roomIncomingRollbackRequests.length, roomOutgoingRollbackRequests.length]);
  const rollbackSupportText = useMemo(() => {
    if (!rollbackSummary.open_total) {
      return "当前项目没有额外的跨频道回退阻塞。";
    }
    if (rollbackSummary.blocking_target_room_stage) {
      return `当前焦点会优先回到 ${
        roomTitleByStage[rollbackSummary.blocking_target_room_stage] ??
        resolveRoomStageLabel(rollbackSummary.blocking_target_room_stage)
      }，直到硬回退收口。`;
    }
    return "当前存在软回退或非阻塞回退请求，可继续查看关联频道和讨论项。";
  }, [rollbackSummary.blocking_target_room_stage, rollbackSummary.open_total, roomTitleByStage]);
  const currentAcceptanceItem =
    roomAcceptanceItems.find((item) => item.item_id === roomAcceptanceSummary?.current_item_id) ??
    roomAcceptanceItems.find((item) => item.is_current) ??
    roomAcceptanceItems.find((item) => item.status === "discussing" || item.status === "review_pending") ??
    null;
  const reviewPolicy = snapshot.workflow.review_policy ?? DEFAULT_REVIEW_POLICY;
  const currentRoomStageReview = snapshot.workflow.room_stage_reviews?.[roomStage] ?? null;
  const currentRoomStageReviewMeta = resolveRoomStageReviewMeta(currentRoomStageReview, roomAcceptanceSummary);
  const activeComposerAcceptanceItemId = currentAcceptanceItem?.item_id ?? roomAcceptanceSummary?.current_item_id ?? null;
  const currentAcceptanceItems = useMemo(
    () => {
      if (currentAcceptanceItem) {
        return roomAcceptanceItems.filter((item) => item.item_id === currentAcceptanceItem.item_id);
      }
      return roomAcceptanceItems.filter(
        (item) => item.status === "discussing" || item.status === "review_pending"
      );
    },
    [currentAcceptanceItem, roomAcceptanceItems]
  );
  const pendingAcceptanceItems = useMemo(
    () => roomAcceptanceItems.filter((item) => item.status === "pending"),
    [roomAcceptanceItems]
  );
  const completedAcceptanceItems = useMemo(
    () => roomAcceptanceItems.filter((item) => item.status === "completed"),
    [roomAcceptanceItems]
  );
  const archivedAcceptanceItems = useMemo(
    () => roomAcceptanceItems.filter((item) => item.status === "archived"),
    [roomAcceptanceItems]
  );
  const roomAcceptanceStatuses = useMemo(
    () =>
      snapshot.rooms.map((room) => ({
        room,
        summary: acceptanceSummaryByRoom[room.stage],
        currentItem:
          (acceptanceItemsByRoom[room.stage] ?? []).find(
            (item) => item.item_id === acceptanceSummaryByRoom[room.stage]?.current_item_id
          ) ??
          (acceptanceItemsByRoom[room.stage] ?? []).find((item) => item.is_current) ??
          null,
      })),
    [acceptanceItemsByRoom, acceptanceSummaryByRoom, snapshot.rooms]
  );
  const selectedAgentPermissions = selectedAgent ? resolveAgentPermissions(selectedAgent) : FALLBACK_AGENT_PERMISSIONS;
  const selectedToolDetails = useMemo(
    () => resolveAgentToolDetails(selectedAgentPermissions),
    [selectedAgentPermissions]
  );
  const selectedToolPermissions = useMemo(
    () => selectedToolDetails.map((detail) => detail.name),
    [selectedToolDetails]
  );
  const selectedToolDetail =
    agentProfileDetailView.kind === "tool" ? findAgentToolDetail(selectedToolDetails, agentProfileDetailView.id) : null;
  const selectedDelegationPermissions = selectedAgentPermissions.delegation_permissions ?? EMPTY_PERMISSION_ITEMS;
  const selectedReadableResources = selectedAgentPermissions.readable_resources ?? EMPTY_PERMISSION_RESOURCES;
  const selectedWritableResources = selectedAgentPermissions.writable_resources ?? EMPTY_PERMISSION_RESOURCES;
  const selectedReadableResource =
    agentProfileDetailView.kind === "readable"
      ? findResourceByKey(selectedReadableResources, agentProfileDetailView.id)
      : null;
  const selectedWritableResource =
    agentProfileDetailView.kind === "writable"
      ? findResourceByKey(selectedWritableResources, agentProfileDetailView.id)
      : null;
  const selectedAgentBasePrompt = selectedAgent
    ? resolveAgentBasePromptSupplement(selectedAgent)
    : { text: null, source: null, updatedAt: null };
  const selectedAgentBasePromptReviews = useMemo(
    () => (selectedAgent ? resolveAgentBasePromptReviews(selectedAgent) : EMPTY_AGENT_BASE_PROMPT_REVIEWS),
    [selectedAgent]
  );
  const selectedAgentPromptPatch = selectedAgent
    ? resolveAgentPromptPatch(selectedAgent)
    : { text: null, source: null, updatedAt: null };
  const selectedAgentExperience = selectedAgent
    ? resolveAgentExperiencePacks(selectedAgent)
    : { packs: [], source: null, updatedAt: null };
  const selectedAgentExperienceReviews = useMemo(
    () => (selectedAgent ? resolveAgentExperiencePackReviews(selectedAgent) : EMPTY_AGENT_EXPERIENCE_REVIEWS),
    [selectedAgent]
  );
  const selectedAgentExperienceNames = selectedAgentExperience.packs.map((pack) => pack.name);
  const hasPendingExperiencePackChanges = !sameStringList(
    selectedExperiencePackNames,
    selectedAgentExperienceNames
  );
  const selectedAgentOptimizer = selectedAgent
    ? resolveAgentOptimizerReport(selectedAgent)
    : { report: null, source: null, updatedAt: null };
  const selectedAgentOptimizerAgentItems = selectedAgentOptimizer.report?.recommendations_by_target?.agent ?? [];
  const selectedAgentOptimizerCodeItems = selectedAgentOptimizer.report?.recommendations_by_target?.code ?? [];
  const selectedAgentOptimizerHumanItems = selectedAgentOptimizer.report?.recommendations_by_target?.human ?? [];
  const selectedAgentOptimizerLayerProposals = selectedAgentOptimizer.report?.layer_proposals ?? [];
  const selectedAgentOptimizerIssueFamilies = selectedAgentOptimizer.report?.issue_families ?? [];
  const availableExperiencePackByName = useMemo(
    () => Object.fromEntries(availableExperiencePacks.map((pack) => [pack.name, pack])),
    [availableExperiencePacks]
  );
  const pendingExperiencePackReviews = useMemo(
    () => selectedAgentExperienceReviews.filter((item) => item.status === "pending_review"),
    [selectedAgentExperienceReviews]
  );
  const selectedAgentGovernanceSignals = selectedAgent ? resolveAgentGovernanceSignals(selectedAgent) : null;
  const selectedAgentGovernanceUpdatedAt =
    typeof selectedAgent?.governance_signals_updated_at === "string"
      ? selectedAgent.governance_signals_updated_at
      : typeof readAgentMetadataValue(selectedAgent, "last_governance_signals_at") === "string"
        ? (readAgentMetadataValue(selectedAgent, "last_governance_signals_at") as string)
        : null;
  const selectedAgentGovernanceToolEntries = useMemo(
    () => Object.entries(selectedAgentGovernanceSignals?.tool_calls ?? {}).filter((entry) => entry[1] > 0),
    [selectedAgentGovernanceSignals]
  );
  const selectedAgentGovernanceOutcomeEntries = useMemo(
    () => Object.entries(selectedAgentGovernanceSignals?.negative_outcomes ?? {}).filter((entry) => entry[1] > 0),
    [selectedAgentGovernanceSignals]
  );
  const promptSuggestions = stageSuggestions[roomStage] ?? stageSuggestions.stage1_world;
  const stageLabel = stageNames[roomStage] ?? roomStage;
  const recommendedAction = buildRoomRecommendedAction(
    roomStage,
    roomScopedWorkflow,
    incomingSnapshot.rooms,
    roomAcceptanceSummary,
    projectAcceptanceSummary,
    currentAcceptanceItem
  );
  const checklistSummary = buildChecklistSummary(
    stageLabel,
    roomAcceptanceSummary,
    projectAcceptanceSummary,
    currentAcceptanceItem
  );
  const checklistStatusText = projectAcceptanceSummary
    ? `${projectAcceptanceSummary.completed_rooms}/${projectAcceptanceSummary.total_rooms} 频道完成`
    : `目标第 ${snapshot.workflow.chapter_gate.target_chapter_number} 章`;
  const roomAutoRunSteps = useMemo(
    () =>
      (autoRunJob?.steps ?? [])
        .filter((step) => step.room_stage === roomStage)
        .slice(-4),
    [autoRunJob, roomStage]
  );
  const autoRunTraceVisible = Boolean(autoRunJob) && roomAutoRunSteps.length > 0;
  const roomSharedArtifacts = useMemo(
    () =>
      snapshot.artifacts
        .filter((artifact) => {
          if (artifact.room_stage && artifact.room_stage === roomStage) {
            return true;
          }
          if (!artifact.room_stage) {
            return ["outline", "chapter_plan", "director_notes"].includes(artifact.kind);
          }
          return false;
        })
        .slice(-8)
        .reverse(),
    [roomStage, snapshot.artifacts]
  );
  const visiblePublicMaterials = useMemo(
    () => (snapshot.public_materials ?? []).filter((material) => material.status !== "archived"),
    [snapshot.public_materials]
  );
  const latestCanonForRoom = useMemo(
    () => [...proposedCanon, ...approvedCanon].slice(0, 8),
    [approvedCanon, proposedCanon]
  );
  const checklistActionKeys = useMemo(
    () =>
      Array.from(
        new Set(
          currentRoomWorkflow.stage_gate.missing_items
            .map(gateActionKey)
            .filter((item): item is "outline" | "chapter_plan" | "director_notes" => Boolean(item))
        )
      ),
    [currentRoomWorkflow.stage_gate.missing_items]
  );
  const canTriggerNextChapter = snapshot.workflow.can_generate_chapter;
  const selectedAcceptanceDetail = selectedDetail?.kind === "acceptance" ? selectedDetail : null;
  const selectedRollbackDetail = selectedDetail?.kind === "rollback" ? selectedDetail.request : null;
  const selectedAcceptanceArtifact = useMemo(() => {
    const artifactId = selectedAcceptanceDetail?.item.latest_result?.linked_artifact_id;
    if (!artifactId) {
      return null;
    }
    return snapshot.artifacts.find((artifact) => artifact.artifact_id === artifactId) ?? null;
  }, [selectedAcceptanceDetail, snapshot.artifacts]);
  const selectedAcceptanceCanon = useMemo(() => {
    const canonId = selectedAcceptanceDetail?.item.latest_result?.linked_canon_id;
    if (!canonId) {
      return null;
    }
    return snapshot.canon_entries.find((entry) => entry.canon_id === canonId) ?? null;
  }, [selectedAcceptanceDetail, snapshot.canon_entries]);
  const selectedAcceptanceChapter = useMemo(() => {
    const chapterId = selectedAcceptanceDetail?.item.latest_result?.linked_chapter_id;
    if (!chapterId) {
      return null;
    }
    return snapshot.chapters.find((chapter) => chapter.chapter_id === chapterId) ?? null;
  }, [selectedAcceptanceDetail, snapshot.chapters]);
  const selectedRollbackSourceAcceptance = useMemo(() => {
    const itemId = selectedRollbackDetail?.source_acceptance_item_id;
    if (!itemId) {
      return null;
    }
    return acceptanceItemMap[itemId] ?? null;
  }, [acceptanceItemMap, selectedRollbackDetail]);
  const selectedRollbackTargetAcceptance = useMemo(() => {
    const itemId = selectedRollbackDetail?.target_acceptance_item_id;
    if (!itemId) {
      return null;
    }
    return acceptanceItemMap[itemId] ?? null;
  }, [acceptanceItemMap, selectedRollbackDetail]);
  const resolveConversationViewport = useCallback(() => {
    const currentViewport = conversationScrollViewportRef.current;
    if (currentViewport && conversationScrollAreaRef.current?.contains(currentViewport)) {
      return currentViewport;
    }
    const nextViewport =
      conversationScrollAreaRef.current?.querySelector<HTMLElement>('[data-slot="scroll-area-viewport"]') ?? null;
    conversationScrollViewportRef.current = nextViewport;
    return nextViewport;
  }, []);
  const scrollConversationToBottom = useCallback(
    (behavior: ScrollBehavior = "auto") => {
      const viewport = resolveConversationViewport();
      if (!viewport) {
        return;
      }
      viewport.scrollTo({
        top: viewport.scrollHeight,
        behavior,
      });
    },
    [resolveConversationViewport]
  );

  useEffect(() => {
    if (!agentProfileOpen || !selectedAgent) {
      return;
    }
    const nextSelectedAgent =
      incomingSnapshot.room_members.find((agent) => agent.agent_id === selectedAgent.agent_id) ?? null;
    if (!nextSelectedAgent) {
      setSelectedAgent(null);
      return;
    }
    if (nextSelectedAgent !== selectedAgent) {
      setSelectedAgent(nextSelectedAgent);
    }
  }, [agentProfileOpen, incomingSnapshot.room_members, selectedAgent]);

  useEffect(() => {
    if (!agentProfileOpen || !selectedAgent) {
      return;
    }
    if (agentProfileDetailView.kind === "tool" && !selectedToolDetail) {
      setAgentProfileDetailView({ kind: "section", id: "tools" });
      return;
    }
    if (
      agentProfileDetailView.kind === "delegation" &&
      !selectedDelegationPermissions.includes(agentProfileDetailView.id)
    ) {
      setAgentProfileDetailView({ kind: "section", id: "delegations" });
      return;
    }
    if (agentProfileDetailView.kind === "readable" && !selectedReadableResource) {
      setAgentProfileDetailView({ kind: "section", id: "readable" });
      return;
    }
    if (agentProfileDetailView.kind === "writable" && !selectedWritableResource) {
      setAgentProfileDetailView({ kind: "section", id: "writable" });
    }
  }, [
    agentProfileDetailView,
    agentProfileOpen,
    selectedAgent,
    selectedDelegationPermissions,
    selectedReadableResource,
    selectedToolDetail,
    selectedWritableResource,
  ]);

  useEffect(() => {
    if (!agentProfileOpen || !selectedAgent) {
      setBasePromptReviewSelections({});
      setSelectedExperiencePackNames([]);
      return;
    }
    setSelectedExperiencePackNames(resolveAgentExperiencePacks(selectedAgent).packs.map((pack) => pack.name));
  }, [agentProfileOpen, selectedAgent]);

  useEffect(() => {
    if (!agentProfileOpen || !selectedAgent) {
      setBasePromptReviewSelections({});
      return;
    }
    const reviews = resolveAgentBasePromptReviews(selectedAgent);
    setBasePromptReviewSelections((current) => {
      const next: Record<string, string[]> = {};
      for (const review of reviews) {
        const currentSelection = current[review.proposal_id] ?? [];
        next[review.proposal_id] =
          currentSelection.length > 0
            ? currentSelection
            : review.selected_prompt_lines?.length
              ? review.selected_prompt_lines
              : review.suggested_prompt_lines ?? [];
      }
      return next;
    });
  }, [agentProfileOpen, selectedAgent]);

  useEffect(() => {
    if (!agentProfileOpen || !selectedAgent) {
      setExperienceReviewSelections({});
      return;
    }
    const reviews = resolveAgentExperiencePackReviews(selectedAgent);
    setExperienceReviewSelections((current) => {
      const next: Record<string, string[]> = {};
      for (const review of reviews) {
        const currentSelection = current[review.proposal_id] ?? [];
        next[review.proposal_id] =
          currentSelection.length > 0
            ? currentSelection
            : review.selected_pack_names?.length
              ? review.selected_pack_names
              : review.suggested_pack_names ?? [];
      }
      return next;
    });
  }, [agentProfileOpen, selectedAgent]);

  useEffect(() => {
    if (!agentProfileOpen || !selectedAgent) {
      setAvailableExperiencePacks([]);
      setExperiencePackLoadError(null);
      setIsExperiencePackLoading(false);
      return;
    }
    let cancelled = false;
    setIsExperiencePackLoading(true);
    setExperiencePackLoadError(null);
    void (async () => {
      try {
        const packs = await listExperiencePacks();
        if (cancelled) {
          return;
        }
        setAvailableExperiencePacks(Array.isArray(packs) ? packs : []);
      } catch (error) {
        if (cancelled) {
          return;
        }
        setAvailableExperiencePacks([]);
        setExperiencePackLoadError(error instanceof Error ? error.message : "加载经验包失败。");
      } finally {
        if (!cancelled) {
          setIsExperiencePackLoading(false);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [agentProfileOpen, selectedAgent]);

  const feed = useMemo<FeedItem[]>(() => {
    const messageItems: TimedFeedItem[] = activeConversation
      .map((item, index) => ({
        id: `${item.role}-${item.timestamp}-${index}`,
        type: "message" as const,
        role: item.role,
        label: item.label,
        content: sanitizeConversationMessage(item.content),
        packetId: item.packet_id,
        chainId: item.chain_id,
        acceptanceItemId: item.acceptance_item_id,
        timestamp: item.timestamp,
      }))
      .filter((item) => item.content.trim().length > 0);

    const eventItems: TimedFeedItem[] = activeActivity
      .filter((item) => shouldShowActivityInFeed(item))
      .map((item) => ({
        id: item.id,
        type: "event",
        label: item.label,
        content: item.content,
        acceptanceItemId: item.acceptance_item_id,
        timestamp: item.timestamp,
        kind: item.kind,
        toolName: item.tool_name,
        signal: item.signal,
        structuredContent: item.structured_content,
      }));

    const merged: TimedFeedItem[] = [...messageItems, ...eventItems].sort((left, right) =>
      left.timestamp.localeCompare(right.timestamp)
    );

    const shouldShowPendingStreamPlaceholder = isSending && streamPreview === null && activeStreamPreview.length === 0;
    const streamItems: FeedItem[] = activeStreamPreview.length
      ? activeStreamPreview.map((item, index) => ({
          id: `stream-${item.sender}-${index}`,
          type: "stream" as const,
          label: item.label,
          content: item.content,
        }))
      : shouldShowPendingStreamPlaceholder
        ? [
            {
              id: `stream-pending-${roomStage}`,
              type: "stream" as const,
              label: pendingStreamLabel,
              content: "",
            },
          ]
        : [];

    return [...merged, ...streamItems];
  }, [activeActivity, activeConversation, activeStreamPreview, isSending, pendingStreamLabel, roomStage, streamPreview]);
  const conversationScrollSignature = useMemo(() => {
    const lastFeedItem = feed[feed.length - 1];
    const lastAutoRunStep = roomAutoRunSteps[roomAutoRunSteps.length - 1];
    return [
      roomStage,
      feed.length,
      lastFeedItem?.id ?? "empty",
      lastFeedItem?.type ?? "none",
      lastFeedItem?.content.length ?? 0,
      lastFeedItem?.content.slice(-24) ?? "",
      autoRunTraceVisible ? roomAutoRunSteps.length : 0,
      lastAutoRunStep?.step_id ?? "",
      autoRunJob?.status ?? "",
    ].join("|");
  }, [autoRunJob?.status, autoRunTraceVisible, feed, roomAutoRunSteps, roomStage]);

  useEffect(() => {
    setRoomSeenMap(readRoomSeenMap(projectId));
  }, [projectId]);

  useEffect(() => {
    const viewport = resolveConversationViewport();
    if (!viewport) {
      return;
    }

    const handleScroll = () => {
      shouldStickConversationToBottomRef.current = isScrollViewportNearBottom(viewport);
    };

    handleScroll();
    viewport.addEventListener("scroll", handleScroll, { passive: true });
    return () => {
      viewport.removeEventListener("scroll", handleScroll);
    };
  }, [resolveConversationViewport, roomStage]);

  useEffect(() => {
    shouldStickConversationToBottomRef.current = true;
    const rafId = window.requestAnimationFrame(() => {
      scrollConversationToBottom("auto");
    });
    return () => {
      window.cancelAnimationFrame(rafId);
    };
  }, [projectId, roomStage, scrollConversationToBottom]);

  useEffect(() => {
    if (!shouldStickConversationToBottomRef.current) {
      return;
    }
    const rafId = window.requestAnimationFrame(() => {
      scrollConversationToBottom("auto");
    });
    return () => {
      window.cancelAnimationFrame(rafId);
    };
  }, [conversationScrollSignature, scrollConversationToBottom]);

  useEffect(() => {
    setChecklistExpanded(false);
  }, [roomStage]);

  useEffect(() => {
    setActiveMentionIndex((current) => {
      if (!mentionSuggestions.length) {
        return 0;
      }
      return Math.min(current, mentionSuggestions.length - 1);
    });
  }, [mentionSuggestions.length]);

  useEffect(() => {
    if (!currentRoom?.stage || !currentRoom.latest_activity_at) {
      return;
    }
    setRoomSeenMap((current) => {
      if (current[currentRoom.stage] === currentRoom.latest_activity_at) {
        return current;
      }
      const next = { ...current, [currentRoom.stage]: currentRoom.latest_activity_at };
      saveRoomSeenMap(projectId, next);
      return next;
    });
  }, [projectId, currentRoom?.latest_activity_at, currentRoom?.stage]);

  useEffect(() => {
    if (!dragging) {
      return;
    }

    const handleMove = (event: MouseEvent) => {
      const rect = containerRef.current?.getBoundingClientRect();
      if (!rect) {
        return;
      }
      if (dragging === "left") {
        setLeftWidth(Math.min(440, Math.max(280, event.clientX - rect.left)));
      } else {
        setRightWidth(Math.min(760, Math.max(420, rect.right - event.clientX)));
      }
    };

    const handleUp = () => setDragging(null);
    window.addEventListener("mousemove", handleMove);
    window.addEventListener("mouseup", handleUp);
    return () => {
      window.removeEventListener("mousemove", handleMove);
      window.removeEventListener("mouseup", handleUp);
    };
  }, [dragging]);

  function handleComposerChange(event: ChangeEvent<HTMLTextAreaElement>) {
    setMessage(event.target.value);
    setComposerCursor(event.target.selectionStart ?? event.target.value.length);
    setDismissedMentionKey(null);
  }

  function handleComposerSelectionChange(event: SyntheticEvent<HTMLTextAreaElement>) {
    setComposerCursor(event.currentTarget.selectionStart ?? event.currentTarget.value.length);
    setDismissedMentionKey(null);
  }

  function applyMentionSuggestion(agent: MentionableAgent) {
    if (!composerMentionState) {
      return;
    }
    const before = message.slice(0, composerMentionState.start);
    const after = message.slice(composerMentionState.end);
    const suffix = after
      ? /^[\s，。！？；、：:,.!?;]/.test(after)
        ? ""
        : " "
      : " ";
    const nextMessage = `${before}${agent.mentionText}${suffix}${after}`;
    const nextCursor = before.length + agent.mentionText.length + suffix.length;
    setMessage(nextMessage);
    setComposerCursor(nextCursor);
    setActiveMentionIndex(0);
    setDismissedMentionKey(null);
    window.requestAnimationFrame(() => {
      composerRef.current?.focus();
      composerRef.current?.setSelectionRange(nextCursor, nextCursor);
    });
  }

  async function handleSend(customMessage?: string, acceptanceItemId?: string | null) {
    const nextMessage = (customMessage ?? message).trim();
    if (!nextMessage || !currentRoom) {
      return;
    }
    const resolvedAcceptanceItemId = acceptanceItemId === undefined ? activeComposerAcceptanceItemId : acceptanceItemId;
    const restoreDraftOnError = !customMessage;
    if (restoreDraftOnError) {
      setComposerCursor(0);
    }

    shouldStickConversationToBottomRef.current = true;
    window.requestAnimationFrame(() => {
      scrollConversationToBottom("smooth");
    });
    const sendStatus = await send({
      message: nextMessage,
      acceptanceItemId: resolvedAcceptanceItemId,
      restoreDraftOnError,
    });
    if (sendStatus === "failed_not_persisted" && restoreDraftOnError) {
      setComposerCursor(nextMessage.length);
    }
  }

  function handleRequestRollback(
    packetId: string,
    chainId: string | null | undefined,
    label: string,
    timestamp: string,
    content: string
  ) {
    setRollbackInclusive(false);
    setPendingRollbackTarget({
      packetId,
      chainId: chainId ?? incomingSnapshot.chain_id,
      label,
      timestamp,
      content,
    });
  }

  function handleRequestRegenerate(
    packetId: string,
    chainId: string | null | undefined,
    label: string,
    timestamp: string,
    content: string
  ) {
    setPendingRegenerateTarget({
      packetId,
      chainId: chainId ?? incomingSnapshot.chain_id,
      label,
      timestamp,
      content,
    });
  }

  async function handleTruncateConversation() {
    if (!currentRoom || isTruncatingHistory || !pendingRollbackTarget) {
      return;
    }

    const rollbackTarget = pendingRollbackTarget;
    const includeSelected = rollbackInclusive;
    const result = await rollback({
      packetId: rollbackTarget.packetId,
      chainId: rollbackTarget.chainId ?? incomingSnapshot.chain_id,
      inclusive: includeSelected,
    });
    if (result) {
      setPendingRollbackTarget(null);
      setRollbackInclusive(false);
    }
  }

  async function handleRegenerateConversation() {
    if (!currentRoom || isRegeneratingReply || !pendingRegenerateTarget) {
      return;
    }

    const regenerateTarget = pendingRegenerateTarget;
    setPendingRegenerateTarget(null);
    const result = await regenerate({
      packetId: regenerateTarget.packetId,
      chainId: regenerateTarget.chainId ?? incomingSnapshot.chain_id,
    });
    if (!result) {
      return;
    }
  }

  function handleQuoteConversationMessage(label: string, timestamp: string, content: string) {
    const nextMessage = quote({ label, timestamp, content });
    setComposerCursor(nextMessage.length);
    setDismissedMentionKey(null);
    window.requestAnimationFrame(() => {
      composerRef.current?.focus();
      composerRef.current?.setSelectionRange(nextMessage.length, nextMessage.length);
    });
  }

  async function handleCreateRoom() {
    if (!newRoomTitle.trim()) {
      return;
    }
    setIsMutatingRoom(true);
    try {
      const nextSnapshot = await createRoom(projectId, {
        title: newRoomTitle.trim(),
        description: newRoomDescription.trim(),
      });
      onSnapshotChange(nextSnapshot);
      setRoomDialogOpen(false);
      setNewRoomTitle("");
      setNewRoomDescription("");
      toast.success("新频道已创建。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "创建频道失败。");
    } finally {
      setIsMutatingRoom(false);
    }
  }

  async function handleCreateAgent() {
    if (!newAgentLabel.trim() || !newAgentDescription.trim()) {
      return;
    }
    setIsMutatingAgent(true);
    try {
      const payload: CreateAgentInput = {
        name: buildAgentName(newAgentLabel),
        label: newAgentLabel.trim(),
        description: newAgentDescription.trim(),
        kind: "specialist",
      };
      let nextSnapshot = await createAgent(projectId, payload);
      if (autoInviteAgent && currentRoom) {
        const createdAgent = nextSnapshot.invitable_agents.find((agent) => agent.label === payload.label);
        if (createdAgent) {
          nextSnapshot = await inviteAgentToRoom(projectId, currentRoom.stage, createdAgent.agent_id);
        }
      }
      onSnapshotChange(nextSnapshot);
      setAgentDialogOpen(false);
      setNewAgentLabel("");
      setNewAgentDescription("");
      setAutoInviteAgent(true);
      toast.success("新协作者已创建。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "创建协作者失败。");
    } finally {
      setIsMutatingAgent(false);
    }
  }

  async function handleInviteAgent(agentId: string) {
    if (!currentRoom) {
      return;
    }
    try {
      const nextSnapshot = await inviteAgentToRoom(projectId, currentRoom.stage, agentId);
      onSnapshotChange(nextSnapshot);
      toast.success("协作者已加入频道。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "邀请失败。");
    }
  }

  function handleOpenAgentProfile(agent: AgentProfile) {
    setSelectedAgent(agent);
    setAgentProfileDetailView(DEFAULT_AGENT_PROFILE_DETAIL_VIEW);
    setAgentProfileNavOpen({ ...DEFAULT_AGENT_PROFILE_NAV_OPEN });
    setAgentProfileOpen(true);
  }

  function handleToggleExperiencePack(packName: string) {
    setSelectedExperiencePackNames((current) =>
      current.includes(packName) ? current.filter((item) => item !== packName) : [...current, packName]
    );
  }

  async function handleSaveExperiencePacks() {
    if (!selectedAgent) {
      return;
    }
    setIsExperiencePackSaving(true);
    try {
      const nextSnapshot = await updateAgentExperiencePacks(projectId, selectedAgent.agent_id, {
        packNames: selectedExperiencePackNames,
        replace: true,
        source: "manual_curator",
      });
      onSnapshotChange(nextSnapshot);
      toast.success(selectedExperiencePackNames.length ? "经验包已更新。" : "经验包已清空。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "保存经验包失败。");
    } finally {
      setIsExperiencePackSaving(false);
    }
  }

  function handleToggleBasePromptReviewLine(proposalId: string, promptLine: string) {
    setBasePromptReviewSelections((current) => {
      const selected = current[proposalId] ?? [];
      return {
        ...current,
        [proposalId]: selected.includes(promptLine)
          ? selected.filter((item) => item !== promptLine)
          : [...selected, promptLine],
      };
    });
  }

  function handleToggleExperienceReviewPack(proposalId: string, packName: string) {
    setExperienceReviewSelections((current) => {
      const selected = current[proposalId] ?? [];
      return {
        ...current,
        [proposalId]: selected.includes(packName)
          ? selected.filter((item) => item !== packName)
          : [...selected, packName],
      };
    });
  }

  async function handleReviewBasePromptProposal(
    review: AgentBasePromptReview,
    decision: "apply" | "reject"
  ) {
    if (!selectedAgent) {
      return;
    }
    setReviewingBasePromptProposalId(review.proposal_id);
    try {
      const nextSnapshot = await reviewAgentBasePromptProposal(
        projectId,
        selectedAgent.agent_id,
        review.proposal_id,
        {
          decision,
          promptLines:
            decision === "apply"
              ? basePromptReviewSelections[review.proposal_id] ?? review.suggested_prompt_lines ?? []
              : [],
          source: "manual_curator",
        }
      );
      onSnapshotChange(nextSnapshot);
      toast.success(decision === "apply" ? "基础 Prompt 提案已审核并应用。" : "基础 Prompt 提案已驳回。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "处理基础 Prompt 提案失败。");
    } finally {
      setReviewingBasePromptProposalId(null);
    }
  }

  async function handleReviewExperienceProposal(
    review: AgentExperiencePackReview,
    decision: "apply" | "reject"
  ) {
    if (!selectedAgent) {
      return;
    }
    setReviewingExperienceProposalId(review.proposal_id);
    try {
      const nextSnapshot = await reviewAgentExperiencePackProposal(
        projectId,
        selectedAgent.agent_id,
        review.proposal_id,
        {
          decision,
          packNames:
            decision === "apply"
              ? experienceReviewSelections[review.proposal_id] ?? review.suggested_pack_names ?? []
              : [],
          source: "manual_curator",
        }
      );
      onSnapshotChange(nextSnapshot);
      toast.success(decision === "apply" ? "经验包提案已审核并应用。" : "经验包提案已驳回。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "处理经验包提案失败。");
    } finally {
      setReviewingExperienceProposalId(null);
    }
  }

  function handleToggleAgentProfileNavGroup(group: AgentProfileNavGroup) {
    setAgentProfileNavOpen((current) => ({
      ...current,
      [group]: !current[group],
    }));
  }

  const isAgentProfileSectionSelected = (section: AgentProfileDetailSection) =>
    agentProfileDetailView.kind === "section" && agentProfileDetailView.id === section;
  const isAgentToolSelected = (tool: string) =>
    agentProfileDetailView.kind === "tool" && agentProfileDetailView.id === tool;
  const isAgentDelegationSelected = (item: string) =>
    agentProfileDetailView.kind === "delegation" && agentProfileDetailView.id === item;
  const isAgentReadableSelected = (key: string) =>
    agentProfileDetailView.kind === "readable" && agentProfileDetailView.id === key;
  const isAgentWritableSelected = (key: string) =>
    agentProfileDetailView.kind === "writable" && agentProfileDetailView.id === key;
  const agentNavItemClass = (active: boolean, nested = false) =>
    [
      "w-full rounded-[18px] border text-left transition",
      nested ? "px-3 py-2.5 text-sm" : "px-3 py-3 text-sm font-medium",
      active
        ? "border-foreground bg-accent/45 text-foreground shadow-sm"
        : "border-border bg-white text-muted-foreground hover:border-foreground/25 hover:bg-accent/15 hover:text-foreground",
    ].join(" ");

  function renderPermissionResourceCard(resource: AgentPermissionResource, tone: "read" | "write") {
    const isActive =
      tone === "read" ? isAgentReadableSelected(resource.key) : isAgentWritableSelected(resource.key);
    const content = (
      <>
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="text-sm font-medium text-foreground">{resource.label}</div>
            <div className="mt-1 text-xs leading-5 text-muted-foreground">{resource.description}</div>
          </div>
          <div className="flex shrink-0 flex-wrap justify-end gap-1.5">
            <Badge variant="outline">{tone === "read" ? "可读" : "可写"}</Badge>
            <Badge variant="outline">{localizeResourceScope(resource.scope)}</Badge>
          </div>
        </div>
        <div className="mt-2 flex flex-wrap gap-1.5">
          <Badge variant="outline">{localizeResourceKind(resource.resource_kind)}</Badge>
          <span className={cn("text-[11px]", resource.supports_detail ? "text-primary" : "text-muted-foreground")}>
            {resource.supports_detail ? "点击查看当前详情" : "当前仅展示权限说明"}
          </span>
        </div>
      </>
    );

    if (!resource.supports_detail) {
      return (
        <div key={resource.key} className="rounded-2xl border border-border bg-accent/20 px-3 py-3">
          {content}
        </div>
      );
    }

    return (
      <button
        key={resource.key}
        type="button"
        onClick={() =>
          setAgentProfileDetailView({ kind: tone === "read" ? "readable" : "writable", id: resource.key })
        }
        className={cn(
          "w-full rounded-2xl border px-3 py-3 text-left transition hover:border-primary/35 hover:bg-primary/5 hover:shadow-sm",
          isActive ? "border-primary/45 bg-primary/5 shadow-sm" : "border-border bg-accent/20"
        )}
      >
        {content}
      </button>
    );
  }

  function renderAgentResourceDetail(
    selectedResource: AgentPermissionResource | null =
      agentProfileDetailView.kind === "readable"
        ? selectedReadableResource
        : agentProfileDetailView.kind === "writable"
          ? selectedWritableResource
          : null,
    emptyText = "选择一项资料后，这里会显示当前项目里的具体内容、最近结果和可跳转入口。"
  ) {
    if (!selectedResource) {
      return (
        <div className="rounded-[22px] border border-dashed border-border p-5 text-sm leading-7 text-muted-foreground">
          {emptyText}
        </div>
      );
    }

    const detailKey = selectedResource.detail_key ?? selectedResource.key;
    const panelHeader = (
      <div className="rounded-[20px] border border-border bg-accent/20 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="text-sm font-semibold text-foreground">{selectedResource.label}</div>
            <div className="mt-1 text-sm leading-6 text-muted-foreground">{selectedResource.description}</div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Badge variant="outline">{localizeResourceScope(selectedResource.scope)}</Badge>
            <Badge variant="outline">{localizeResourceKind(selectedResource.resource_kind)}</Badge>
            <Badge variant="outline">{selectedResource.supports_detail ? "可查看详情" : "权限说明"}</Badge>
          </div>
        </div>
      </div>
    );

    if (detailKey === "canon_entries") {
      const entries = [...snapshot.canon_entries].slice(-8).reverse();
      const approvedCount = snapshot.canon_entries.filter((entry) => entry.status === "approved").length;
      const proposedCount = snapshot.canon_entries.filter((entry) => entry.status === "proposed").length;
      return (
        <div className="space-y-4">
          {panelHeader}
          <div className="flex flex-wrap gap-2">
            <Badge variant="outline">已确认 {approvedCount}</Badge>
            <Badge variant="outline">待确认 {proposedCount}</Badge>
            <Badge variant="outline">总数 {snapshot.canon_entries.length}</Badge>
          </div>
          <div className="space-y-3">
            {entries.length ? (
              entries.map((entry) => (
                <button
                  key={entry.canon_id}
                  type="button"
                  onClick={() => handleOpenCanonDetail(entry, entry.status === "approved")}
                  className="w-full rounded-[20px] border border-border bg-white p-4 text-left transition hover:border-primary/35 hover:shadow-sm"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="min-w-0 text-sm font-medium text-foreground">{entry.title}</div>
                    <div className="flex flex-wrap gap-2">
                      <Badge variant="outline">{entry.category}</Badge>
                      <Badge variant="outline">{entry.status === "approved" ? "已确认" : "待确认"}</Badge>
                    </div>
                  </div>
                  <div className="mt-2 text-xs leading-6 text-muted-foreground">{truncateInline(entry.content, 180)}</div>
                </button>
              ))
            ) : (
              <div className="rounded-[20px] border border-dashed border-border p-5 text-sm text-muted-foreground">
                当前还没有设定条目。
              </div>
            )}
          </div>
        </div>
      );
    }

    if (detailKey === "artifacts") {
      const artifacts = [...snapshot.artifacts].slice(-8).reverse();
      return (
        <div className="space-y-4">
          {panelHeader}
          <div className="flex flex-wrap gap-2">
            <Badge variant="outline">产物总数 {snapshot.artifacts.length}</Badge>
            <Badge variant="outline">当前频道 {snapshot.artifacts.filter((artifact) => artifact.room_stage === roomStage).length}</Badge>
          </div>
          <div className="space-y-3">
            {artifacts.length ? (
              artifacts.map((artifact) => (
                <button
                  key={artifact.artifact_id}
                  type="button"
                  onClick={() => handleOpenArtifactDetail(artifact)}
                  className="w-full rounded-[20px] border border-border bg-white p-4 text-left transition hover:border-primary/35 hover:shadow-sm"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="min-w-0 text-sm font-medium text-foreground">{artifact.title}</div>
                    <div className="flex flex-wrap gap-2">
                      <Badge variant="outline">{artifactDisplayName(artifact.kind)}</Badge>
                      {artifact.room_stage ? <Badge variant="outline">{resolveRoomStageLabel(artifact.room_stage)}</Badge> : null}
                    </div>
                  </div>
                  <div className="mt-2 text-xs leading-6 text-muted-foreground">{truncateInline(artifact.content, 180)}</div>
                </button>
              ))
            ) : (
              <div className="rounded-[20px] border border-dashed border-border p-5 text-sm text-muted-foreground">
                当前还没有项目产物。
              </div>
            )}
          </div>
        </div>
      );
    }

    if (detailKey === "characters") {
      const characters = [...snapshot.characters].slice(-8).reverse();
      return (
        <div className="space-y-4">
          {panelHeader}
          <div className="flex flex-wrap gap-2">
            <Badge variant="outline">角色档案 {snapshot.characters.length}</Badge>
          </div>
          <div className="space-y-3">
            {characters.length ? (
              characters.map((character) => (
                <div key={character.character_id} className="rounded-[20px] border border-border bg-white p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-sm font-medium text-foreground">{character.name}</div>
                    <div className="flex flex-wrap gap-2">
                      {character.role ? <Badge variant="outline">{character.role}</Badge> : null}
                      <Badge variant="outline">{character.status}</Badge>
                    </div>
                  </div>
                  <div className="mt-2 text-xs leading-6 text-muted-foreground">{character.summary.trim() || "暂无角色摘要。"}</div>
                </div>
              ))
            ) : (
              <div className="rounded-[20px] border border-dashed border-border p-5 text-sm text-muted-foreground">
                当前还没有角色档案。
              </div>
            )}
          </div>
        </div>
      );
    }

    if (detailKey === "foreshadows") {
      const foreshadows = [...snapshot.foreshadows].slice(-8).reverse();
      return (
        <div className="space-y-4">
          {panelHeader}
          <div className="flex flex-wrap gap-2">
            <Badge variant="outline">伏笔总数 {snapshot.foreshadows.length}</Badge>
            <Badge variant="outline">未回收 {snapshot.foreshadows.filter((item) => item.status !== "resolved").length}</Badge>
          </div>
          <div className="space-y-3">
            {foreshadows.length ? (
              foreshadows.map((item) => (
                <div key={item.foreshadow_id} className="rounded-[20px] border border-border bg-white p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-sm font-medium text-foreground">{item.title}</div>
                    <Badge variant="outline">{item.status}</Badge>
                  </div>
                  <div className="mt-2 text-xs leading-6 text-muted-foreground">埋设：{item.setup.trim() || "暂无"}</div>
                  <div className="mt-1 text-xs leading-6 text-muted-foreground">计划回收：{item.payoff_target.trim() || "暂无"}</div>
                </div>
              ))
            ) : (
              <div className="rounded-[20px] border border-dashed border-border p-5 text-sm text-muted-foreground">
                当前还没有伏笔记录。
              </div>
            )}
          </div>
        </div>
      );
    }

    if (detailKey === "history") {
      const recentActivity = [...snapshot.activity].slice(-10).reverse();
      return (
        <div className="space-y-4">
          {panelHeader}
          <div className="flex flex-wrap gap-2">
            <Badge variant="outline">活动记录 {snapshot.activity.length}</Badge>
            <Badge variant="outline">当前对话 {snapshot.conversation.length}</Badge>
          </div>
          <div className="space-y-3">
            {recentActivity.length ? (
              recentActivity.map((item) => (
                <div key={item.id} className="rounded-[20px] border border-border bg-white p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-sm font-medium text-foreground">{compactEventHeadline(item.label, item.kind, item.content)}</div>
                    <div className="flex flex-wrap gap-2">
                      <Badge variant="outline">{item.kind}</Badge>
                      <Badge variant="outline">{formatDate(item.timestamp)}</Badge>
                    </div>
                  </div>
                  <div className="mt-2 text-xs leading-6 text-muted-foreground">
                    {item.content.trim() ? truncateInline(item.content, 180) : "当前活动没有额外文本内容。"}
                  </div>
                </div>
              ))
            ) : (
              <div className="rounded-[20px] border border-dashed border-border p-5 text-sm text-muted-foreground">
                当前还没有可展示的历史活动。
              </div>
            )}
          </div>
        </div>
      );
    }

    if (detailKey === "workflow") {
      const missingItems = currentRoomWorkflow.stage_gate.missing_items ?? [];
      return (
        <div className="space-y-4">
          {panelHeader}
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <div className="rounded-[20px] border border-border bg-white p-4">
              <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">当前阶段</div>
              <div className="mt-2 text-lg font-semibold text-foreground">{snapshot.workflow.stage}</div>
              <div className="mt-2 text-sm leading-6 text-muted-foreground">{snapshot.workflow.recommended_action}</div>
            </div>
            <div className="rounded-[20px] border border-border bg-white p-4">
              <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">频道推进</div>
              <div className="mt-2 text-lg font-semibold text-foreground">
                {roomAcceptanceSummary?.is_completed ? "当前频道已完成" : `${roomAcceptanceSummary?.open_items ?? 0} 项未完结`}
              </div>
              <div className="mt-2 text-sm leading-6 text-muted-foreground">
                {projectAcceptanceSummary
                  ? `项目进度 ${projectAcceptanceSummary.completed_rooms}/${projectAcceptanceSummary.total_rooms} 频道完成`
                  : "当前没有项目级频道进度摘要。"}
              </div>
            </div>
            <div className="rounded-[20px] border border-border bg-white p-4">
              <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">当前讨论项</div>
              <div className="mt-2 text-sm font-medium text-foreground">{currentAcceptanceItem?.title ?? "暂无当前讨论项"}</div>
              <div className="mt-2 text-sm leading-6 text-muted-foreground">
                {currentAcceptanceItem
                  ? ACCEPTANCE_STATUS_META[currentAcceptanceItem.status].label
                  : "当前频道还没有正在进行的阶段验收项。"}
              </div>
            </div>
            <div className="rounded-[20px] border border-border bg-white p-4">
              <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">回退状态</div>
              <div className="mt-2 text-lg font-semibold text-foreground">
                {rollbackSummary.open_total ? `${rollbackSummary.open_total} 个打开中` : "当前无回退"}
              </div>
              <div className="mt-2 text-sm leading-6 text-muted-foreground">
                {rollbackSummary.open_hard
                  ? `其中 ${rollbackSummary.open_hard} 个硬回退会阻塞推进，${rollbackSummary.open_soft} 个为软回退。`
                  : rollbackSummary.open_soft
                    ? `当前有 ${rollbackSummary.open_soft} 个软回退请求，不会直接阻塞推进。`
                    : "当前项目没有打开的回退请求。"}
              </div>
            </div>
          </div>
          <div className="rounded-[20px] border border-border bg-white p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="text-sm font-medium text-foreground">当前 Gate 缺口</div>
              <Badge variant="outline">missing {missingItems.length}</Badge>
            </div>
            <div className="mt-3 space-y-2">
              {missingItems.length ? (
                missingItems.map((item) => (
                  <div key={item} className="rounded-2xl border border-border bg-accent/15 px-3 py-2 text-sm leading-6 text-foreground">
                    {gateItemLabel(item)}
                  </div>
                ))
              ) : (
                <div className="rounded-2xl border border-border bg-accent/15 px-3 py-2 text-sm leading-6 text-muted-foreground">
                  当前频道的 stage gate 没有缺失项。
                </div>
              )}
            </div>
          </div>
          {rollbackSummary.open_total ? (
            <div className="rounded-[20px] border border-border bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="text-sm font-medium text-foreground">打开中的回退请求</div>
                <Badge variant="outline">open {rollbackSummary.open_total}</Badge>
              </div>
              <div className="mt-3 space-y-2">
                {roomRelevantRollbackRequests.map((request) => (
                  <div key={request.rollback_id} className="rounded-2xl border border-border bg-accent/15 px-3 py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="outline">{request.severity === "hard" ? "硬回退" : "软回退"}</Badge>
                      <Badge variant="outline">{resolveRollbackRelationLabel(request, roomStage)}</Badge>
                    </div>
                    <div className="mt-2 text-sm font-medium text-foreground">
                      {resolveRollbackRouteLabel(request, roomTitleByStage, resolveRoomStageLabel)}
                    </div>
                    <div className="mt-1 text-xs leading-5 text-muted-foreground">{request.reason}</div>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      );
    }

    return (
      <div className="space-y-4">
        {panelHeader}
        <div className="rounded-[20px] border border-dashed border-border p-5 text-sm leading-7 text-muted-foreground">
          当前这项资源还没有专门的详情视图，但权限边界已经可见，后续可以继续补更细的跳转或明细。
        </div>
      </div>
    );
  }

  function renderAgentProfileDetailContent() {
    if (!selectedAgent) {
      return null;
    }

    if (agentProfileDetailView.kind === "section") {
      switch (agentProfileDetailView.id) {
        case "overview":
          return (
            <div className="space-y-5">
              <div className="rounded-[24px] border border-border bg-gradient-to-br from-white via-white to-accent/30 p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-2xl font-semibold tracking-tight text-foreground">{selectedAgent.label}</div>
                    <div className="mt-1 text-sm text-muted-foreground">
                      {selectedAgent.name} / {localizeAgentKind(selectedAgent.kind)} /{" "}
                      {localizeAgentSource(selectedAgent.source)}
                    </div>
                  </div>
                  <Badge variant="outline">{localizeAgentStatus(selectedAgent.status)}</Badge>
                </div>
                <div className="mt-4 text-sm leading-7 text-foreground">
                  {selectedAgent.description || "当前还没有配置说明。"}
                </div>
              </div>

              <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {[
                  { label: "工具数", value: selectedToolPermissions.length },
                  { label: "委托目标", value: selectedDelegationPermissions.length },
                  { label: "可读资料数", value: selectedReadableResources.length },
                  { label: "可写资料数", value: selectedWritableResources.length },
                  {
                    label: "待审基础规则",
                    value: selectedAgentBasePromptReviews.filter((review) => review.status === "pending_review").length,
                  },
                  { label: "待审经验包", value: pendingExperiencePackReviews.length },
                ].map((item) => (
                  <div key={item.label} className="rounded-[20px] border border-border bg-white p-4 shadow-sm">
                    <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">{item.label}</div>
                    <div className="mt-3 text-3xl font-semibold tracking-tight text-foreground">{item.value}</div>
                  </div>
                ))}
              </div>

              <div className="grid gap-4 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)]">
                <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                  <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">提示词预览</div>
                  <div className="mt-3 max-h-[32vh] overflow-auto whitespace-pre-wrap break-words rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                    {resolveAgentPromptPreview(selectedAgent)}
                  </div>
                </div>

                <div className="space-y-4">
                  <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                    <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">权限说明</div>
                    <div className="mt-3 text-sm leading-7 text-muted-foreground">
                      {selectedAgentPermissions.permission_note || "当前没有额外的权限说明。"}
                    </div>
                  </div>
                  <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                    <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">资料详情</div>
                    <div className="mt-3 text-sm leading-7 text-muted-foreground">
                      左侧的可读资料和可写资料都可以点开查看当前项目里的具体内容、最近结果和跳转入口。
                    </div>
                  </div>
                  <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                    <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">文件访问范围</div>
                    <div className="mt-3 space-y-2">
                      {selectedAgentPermissions.file_access_scope.length ? (
                        selectedAgentPermissions.file_access_scope.map((scope) => (
                          <div
                            key={scope}
                            className="rounded-[16px] border border-border bg-accent/10 px-3 py-2 text-sm leading-6 text-foreground"
                          >
                            {scope}
                          </div>
                        ))
                      ) : (
                        <div className="text-sm text-muted-foreground">当前没有记录文件访问范围。</div>
                      )}
                    </div>
                  </div>
                </div>
          </div>
            </div>
          );
        case "prompt":
          return (
            <div className="space-y-4">
              <div>
                <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">提示词</div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">{selectedAgent.label}</div>
                <div className="mt-1 text-sm text-muted-foreground">当前频道内该智能体生效的提示词内容。</div>
              </div>
              <div className="rounded-[24px] border border-border bg-white p-4 shadow-sm">
                <div className="max-h-[56vh] overflow-auto whitespace-pre-wrap break-words rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                  {resolveAgentPromptPreview(selectedAgent)}
                </div>
              </div>
            </div>
          );
        case "base_prompt":
          return (
            <div className="space-y-4">
              <div>
                <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">基础 Prompt 复核层</div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">角色级稳定规则</div>
                <div className="mt-1 text-sm text-muted-foreground">
                  optimizer 可以提出建议，但真正进入基础层仍然要经过人工审核。
                </div>
              </div>
              <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">当前状态</div>
                  <div className="flex flex-wrap gap-2">
                    {selectedAgentBasePrompt.source ? (
                      <Badge variant="outline">{selectedAgentBasePrompt.source}</Badge>
                    ) : null}
                    {selectedAgentBasePrompt.updatedAt ? (
                      <Badge variant="outline">{formatDate(selectedAgentBasePrompt.updatedAt)}</Badge>
                    ) : null}
                  </div>
                </div>
                {selectedAgentBasePromptReviews.length ? (
                  <div className="mt-3 space-y-3 rounded-2xl border border-border bg-accent/15 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <div className="text-sm font-medium text-foreground">待审核提案</div>
                        <div className="mt-1 text-xs leading-5 text-muted-foreground">
                          optimizer 认为这类问题已经上升到基础 Prompt 层，但真正落地仍需要 curator 人工审核。
                        </div>
                      </div>
                      <Badge variant="outline">{selectedAgentBasePromptReviews.length} 条</Badge>
                    </div>
                    {selectedAgentBasePromptReviews.map((review) => {
                      const selectedLines =
                        basePromptReviewSelections[review.proposal_id] ??
                        review.selected_prompt_lines ??
                        review.suggested_prompt_lines ??
                        [];
                      const isPending = review.status === "pending_review";
                      const displayedLines =
                        review.status === "applied"
                          ? review.applied_prompt_lines ?? []
                          : review.status === "rejected"
                            ? review.selected_prompt_lines ?? []
                            : selectedLines;
                      return (
                        <div key={review.proposal_id} className="rounded-2xl border border-border bg-white p-3">
                          <div className="flex flex-wrap gap-2">
                            <Badge variant="outline">{BASE_PROMPT_REVIEW_STATUS_LABELS[review.status]}</Badge>
                            {review.optimizer_source ? <Badge variant="outline">{review.optimizer_source}</Badge> : null}
                            {review.updated_at ? <Badge variant="outline">{formatDate(review.updated_at)}</Badge> : null}
                          </div>
                          <div className="mt-2 text-sm leading-6 text-foreground">{review.summary}</div>
                          {review.reason ? (
                            <div className="mt-2 text-xs leading-5 text-muted-foreground">{review.reason}</div>
                          ) : null}
                          {review.source_family_labels?.length ? (
                            <div className="mt-2 flex flex-wrap gap-2">
                              {review.source_family_labels.map((label) => (
                                <Badge key={label} variant="outline">
                                  {label}
                                </Badge>
                              ))}
                            </div>
                          ) : null}
                          {review.recommendation_summaries?.length ? (
                            <div className="mt-2 space-y-1 text-xs leading-5 text-muted-foreground">
                              {review.recommendation_summaries.map((summary) => (
                                <div key={summary}>- {summary}</div>
                              ))}
                            </div>
                          ) : null}
                          {isPending && review.suggested_prompt_lines?.length ? (
                            <div className="mt-3 grid gap-2">
                              {review.suggested_prompt_lines.map((line) => {
                                const isSelected = selectedLines.includes(line);
                                return (
                                  <button
                                    key={`${review.proposal_id}-${line}`}
                                    type="button"
                                    aria-pressed={isSelected}
                                    onClick={() => handleToggleBasePromptReviewLine(review.proposal_id, line)}
                                    className={cn(
                                      "rounded-2xl border px-3 py-3 text-left text-sm leading-6 transition",
                                      isSelected
                                        ? "border-primary bg-primary/5 shadow-sm"
                                        : "border-border bg-accent/10 hover:border-primary/35"
                                    )}
                                  >
                                    <div className="flex items-start justify-between gap-3">
                                      <div className="min-w-0 text-foreground">{line}</div>
                                      <Badge variant="outline">{isSelected ? "已选" : "可选"}</Badge>
                                    </div>
                                  </button>
                                );
                              })}
                            </div>
                          ) : displayedLines.length ? (
                            <div className="mt-3 space-y-2">
                              {displayedLines.map((line) => (
                                <div
                                  key={`${review.proposal_id}-${line}`}
                                  className="rounded-2xl border border-border bg-accent/15 px-3 py-3 text-sm leading-6 text-foreground"
                                >
                                  {line}
                                </div>
                              ))}
                            </div>
                          ) : null}
                          {isPending ? (
                            <div className="mt-3 flex flex-wrap gap-2">
                              <Button
                                type="button"
                                variant="outline"
                                className="h-8 rounded-full px-3 text-xs"
                                disabled={reviewingBasePromptProposalId === review.proposal_id}
                                onClick={() => {
                                  void handleReviewBasePromptProposal(review, "reject");
                                }}
                              >
                                驳回提案
                              </Button>
                              <Button
                                type="button"
                                className="h-8 rounded-full px-3 text-xs"
                                disabled={
                                  reviewingBasePromptProposalId === review.proposal_id || selectedLines.length === 0
                                }
                                onClick={() => {
                                  void handleReviewBasePromptProposal(review, "apply");
                                }}
                              >
                                {reviewingBasePromptProposalId === review.proposal_id ? "处理中..." : "审核并应用"}
                              </Button>
                            </div>
                          ) : null}
                          {review.review_note ? (
                            <div className="mt-2 text-xs leading-5 text-muted-foreground">{review.review_note}</div>
                          ) : null}
                        </div>
                      );
                    })}
                  </div>
                ) : null}
                <div className="mt-3 max-h-[28vh] overflow-auto whitespace-pre-wrap break-words rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                  {selectedAgentBasePrompt.text?.trim() ||
                    "当前还没有人工应用的基础 Prompt 补充。这层适合沉淀稳定的角色级规则，但仍保持人工审核。"}
                </div>
              </div>
            </div>
          );
        case "prompt_patch":
          return (
            <div className="space-y-4">
              <div>
                <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">项目级补丁说明</div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">当前项目对该角色的补丁</div>
                <div className="mt-1 text-sm text-muted-foreground">
                  这层更偏项目局部优化，不直接覆盖基础 Prompt 的稳定规则。
                </div>
              </div>
              <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">补丁内容</div>
                  <div className="flex flex-wrap gap-2">
                    {selectedAgentPromptPatch.source ? <Badge variant="outline">{selectedAgentPromptPatch.source}</Badge> : null}
                    {selectedAgentPromptPatch.updatedAt ? (
                      <Badge variant="outline">{formatDate(selectedAgentPromptPatch.updatedAt)}</Badge>
                    ) : null}
                  </div>
                </div>
                <div className="mt-3 max-h-[52vh] overflow-auto whitespace-pre-wrap break-words rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                  {selectedAgentPromptPatch.text?.trim() || "当前还没有记录项目级优化补丁。"}
                </div>
              </div>
            </div>
          );
        case "experience":
          return (
            <div className="space-y-4">
              <div>
                <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">经验层 / 方法论</div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">可复用经验与人工策展</div>
                <div className="mt-1 text-sm text-muted-foreground">
                  这里承载方法论、checklist、few-shot 经验，以及 optimizer 推上来的经验包层提案。
                </div>
              </div>
              <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">当前状态</div>
                  <div className="flex flex-wrap gap-2">
                    {selectedAgentExperience.source ? <Badge variant="outline">{selectedAgentExperience.source}</Badge> : null}
                    {selectedAgentExperience.updatedAt ? (
                      <Badge variant="outline">{formatDate(selectedAgentExperience.updatedAt)}</Badge>
                    ) : null}
                  </div>
                </div>
                {selectedAgentExperienceReviews.length ? (
                  <div className="mt-3 space-y-3 rounded-2xl border border-border bg-accent/15 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <div className="text-sm font-medium text-foreground">待审核提案</div>
                        <div className="mt-1 text-xs leading-5 text-muted-foreground">
                          optimizer 已经把这类问题提升为经验包层提案。这里是 curator 的审核与应用入口。
                        </div>
                      </div>
                      <Badge variant="outline">{selectedAgentExperienceReviews.length} 条</Badge>
                    </div>
                    {selectedAgentExperienceReviews.map((review) => {
                      const selectedNames =
                        experienceReviewSelections[review.proposal_id] ??
                        review.selected_pack_names ??
                        review.suggested_pack_names ??
                        [];
                      const isPending = review.status === "pending_review";
                      const displayedNames =
                        review.status === "applied"
                          ? review.applied_pack_names ?? []
                          : review.status === "rejected"
                            ? review.selected_pack_names ?? []
                            : selectedNames;
                      return (
                        <div key={review.proposal_id} className="rounded-2xl border border-border bg-white p-3">
                          <div className="flex flex-wrap gap-2">
                            <Badge variant="outline">{EXPERIENCE_PACK_REVIEW_STATUS_LABELS[review.status]}</Badge>
                            {review.optimizer_source ? <Badge variant="outline">{review.optimizer_source}</Badge> : null}
                            {review.updated_at ? <Badge variant="outline">{formatDate(review.updated_at)}</Badge> : null}
                          </div>
                          <div className="mt-2 text-sm leading-6 text-foreground">{review.summary}</div>
                          {review.reason ? (
                            <div className="mt-2 text-xs leading-5 text-muted-foreground">{review.reason}</div>
                          ) : null}
                          {review.source_family_labels?.length ? (
                            <div className="mt-2 flex flex-wrap gap-2">
                              {review.source_family_labels.map((label) => (
                                <Badge key={label} variant="outline">
                                  {label}
                                </Badge>
                              ))}
                            </div>
                          ) : null}
                          {review.recommendation_summaries?.length ? (
                            <div className="mt-2 space-y-1 text-xs leading-5 text-muted-foreground">
                              {review.recommendation_summaries.map((summary) => (
                                <div key={summary}>- {summary}</div>
                              ))}
                            </div>
                          ) : null}
                          {review.suggested_pack_names?.length ? (
                            <div className="mt-3 flex flex-wrap gap-2">
                              {review.suggested_pack_names.map((name) => (
                                <Badge key={name} variant="outline">
                                  建议：{availableExperiencePackByName[name]?.title ?? name}
                                </Badge>
                              ))}
                            </div>
                          ) : null}
                          {isPending ? (
                            <>
                              {isExperiencePackLoading ? (
                                <div className="mt-3 rounded-2xl border border-border bg-accent/15 px-4 py-3 text-sm leading-6 text-muted-foreground">
                                  正在加载可选经验包...
                                </div>
                              ) : availableExperiencePacks.length ? (
                                <div className="mt-3 grid gap-2 md:grid-cols-2">
                                  {availableExperiencePacks.map((pack) => {
                                    const isSelected = selectedNames.includes(pack.name);
                                    return (
                                      <button
                                        key={`${review.proposal_id}-${pack.name}`}
                                        type="button"
                                        aria-pressed={isSelected}
                                        onClick={() => handleToggleExperienceReviewPack(review.proposal_id, pack.name)}
                                        className={cn(
                                          "rounded-2xl border px-3 py-3 text-left transition",
                                          isSelected
                                            ? "border-primary bg-primary/5 shadow-sm"
                                            : "border-border bg-accent/10 hover:border-primary/35"
                                        )}
                                      >
                                        <div className="flex items-start justify-between gap-2">
                                          <div className="min-w-0">
                                            <div className="text-sm font-medium text-foreground">{pack.title}</div>
                                            <div className="mt-1 text-[11px] leading-5 text-muted-foreground">
                                              {pack.name}
                                            </div>
                                          </div>
                                          <Badge variant="outline">{isSelected ? "已选" : "可选"}</Badge>
                                        </div>
                                      </button>
                                    );
                                  })}
                                </div>
                              ) : null}
                              <div className="mt-3 flex flex-wrap gap-2">
                                <Button
                                  type="button"
                                  variant="outline"
                                  className="h-8 rounded-full px-3 text-xs"
                                  disabled={reviewingExperienceProposalId === review.proposal_id}
                                  onClick={() => {
                                    void handleReviewExperienceProposal(review, "reject");
                                  }}
                                >
                                  驳回提案
                                </Button>
                                <Button
                                  type="button"
                                  className="h-8 rounded-full px-3 text-xs"
                                  disabled={
                                    reviewingExperienceProposalId === review.proposal_id || selectedNames.length === 0
                                  }
                                  onClick={() => {
                                    void handleReviewExperienceProposal(review, "apply");
                                  }}
                                >
                                  {reviewingExperienceProposalId === review.proposal_id ? "处理中..." : "审核并应用"}
                                </Button>
                              </div>
                            </>
                          ) : displayedNames.length ? (
                            <div className="mt-3 flex flex-wrap gap-2">
                              {displayedNames.map((name) => (
                                <Badge key={`${review.proposal_id}-${name}`} variant="outline">
                                  {availableExperiencePackByName[name]?.title ?? name}
                                </Badge>
                              ))}
                            </div>
                          ) : null}
                          {review.review_note ? (
                            <div className="mt-2 text-xs leading-5 text-muted-foreground">{review.review_note}</div>
                          ) : null}
                        </div>
                      );
                    })}
                  </div>
                ) : null}
                <div className="mt-3 rounded-2xl border border-dashed border-border bg-white p-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="text-sm font-medium text-foreground">人工挂载</div>
                      <div className="mt-1 text-xs leading-5 text-muted-foreground">
                        选择需要启用的经验包。保存时会覆盖当前挂载集合，便于后续人工策展和治理。
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {hasPendingExperiencePackChanges ? <Badge variant="outline">未保存选择</Badge> : null}
                      <Button
                        type="button"
                        variant="outline"
                        className="h-8 rounded-full px-3 text-xs"
                        disabled={!selectedExperiencePackNames.length || isExperiencePackSaving}
                        onClick={() => setSelectedExperiencePackNames([])}
                      >
                        清空
                      </Button>
                      <Button
                        type="button"
                        className="h-8 rounded-full px-3 text-xs"
                        disabled={
                          isExperiencePackLoading ||
                          isExperiencePackSaving ||
                          !selectedAgent ||
                          !hasPendingExperiencePackChanges
                        }
                        onClick={() => {
                          void handleSaveExperiencePacks();
                        }}
                      >
                        {isExperiencePackSaving ? "保存中..." : "保存到 Agent"}
                      </Button>
                    </div>
                  </div>
                  {isExperiencePackLoading ? (
                    <div className="mt-3 rounded-2xl border border-border bg-accent/15 px-4 py-3 text-sm leading-6 text-muted-foreground">
                      正在加载可用经验包...
                    </div>
                  ) : experiencePackLoadError ? (
                    <div className="mt-3 rounded-2xl border border-destructive/20 bg-destructive/5 px-4 py-3 text-sm leading-6 text-destructive">
                      {experiencePackLoadError}
                    </div>
                  ) : availableExperiencePacks.length ? (
                    <div className="mt-3 grid gap-2 md:grid-cols-2">
                      {availableExperiencePacks.map((pack) => {
                        const isSelected = selectedExperiencePackNames.includes(pack.name);
                        return (
                          <button
                            key={pack.name}
                            type="button"
                            aria-pressed={isSelected}
                            onClick={() => handleToggleExperiencePack(pack.name)}
                            className={cn(
                              "rounded-2xl border px-3 py-3 text-left transition",
                              isSelected
                                ? "border-primary bg-primary/5 shadow-sm"
                                : "border-border bg-accent/10 hover:border-primary/35"
                            )}
                          >
                            <div className="flex items-start justify-between gap-2">
                              <div className="min-w-0">
                                <div className="text-sm font-medium text-foreground">{pack.title}</div>
                                <div className="mt-1 text-[11px] leading-5 text-muted-foreground">{pack.name}</div>
                              </div>
                              <div className="flex shrink-0 flex-wrap justify-end gap-1.5">
                                <Badge variant="outline">{isSelected ? "已启用" : "可启用"}</Badge>
                                {pack.source ? <Badge variant="outline">{pack.source}</Badge> : null}
                              </div>
                            </div>
                            {pack.description ? (
                              <div className="mt-2 text-xs leading-5 text-muted-foreground">{pack.description}</div>
                            ) : null}
                          </button>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="mt-3 rounded-2xl border border-border bg-accent/15 px-4 py-3 text-sm leading-6 text-muted-foreground">
                      当前运行时还没有可用经验包。
                    </div>
                  )}
                </div>
                {selectedAgentExperience.packs.length ? (
                  <div className="mt-3 space-y-3">
                    <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">当前生效内容</div>
                    {selectedAgentExperience.packs.map((pack) => (
                      <div key={pack.name} className="rounded-2xl border border-border bg-accent/15 p-3">
                        <div className="flex flex-wrap gap-2">
                          <Badge variant="outline">{pack.title}</Badge>
                          <Badge variant="outline">{pack.name}</Badge>
                          {pack.source ? <Badge variant="outline">{pack.source}</Badge> : null}
                        </div>
                        {pack.description ? (
                          <div className="mt-2 text-sm leading-6 text-muted-foreground">{pack.description}</div>
                        ) : null}
                        {pack.content?.trim() ? (
                          <div className="mt-2 max-h-[18vh] overflow-auto whitespace-pre-wrap break-words rounded-2xl border border-border bg-white p-3 text-sm leading-6 text-foreground">
                            {pack.content}
                          </div>
                        ) : null}
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="mt-4 rounded-2xl border border-border bg-accent/15 px-4 py-3 text-sm leading-6 text-muted-foreground">
                    当前还没有启用经验包。后续这层适合承载可复用的方法论、checklist 和 few-shot 经验。
                  </div>
                )}
              </div>
            </div>
          );
        case "optimizer":
          return (
            <div className="space-y-4">
              <div>
                <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">优化报告摘要</div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">优化路由与问题聚类</div>
                <div className="mt-1 text-sm text-muted-foreground">
                  这里不是直接改 Prompt，而是先判断问题该落到哪一层，再给出 agent / code / human 的建议。
                </div>
              </div>
              <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">报告摘要</div>
                  <div className="flex flex-wrap gap-2">
                    {selectedAgentOptimizer.source ? <Badge variant="outline">{selectedAgentOptimizer.source}</Badge> : null}
                    {selectedAgentOptimizer.updatedAt ? (
                      <Badge variant="outline">{formatDate(selectedAgentOptimizer.updatedAt)}</Badge>
                    ) : null}
                  </div>
                </div>
                <div className="mt-3 flex flex-wrap gap-2">
                  {selectedAgentOptimizer.report?.optimizer_type ? (
                    <Badge variant="outline">{selectedAgentOptimizer.report.optimizer_type}</Badge>
                  ) : null}
                  {typeof selectedAgentOptimizer.report?.low_score_summary?.low_score_count === "number" ? (
                    <Badge variant="outline">
                      低分评估 {selectedAgentOptimizer.report.low_score_summary.low_score_count}
                    </Badge>
                  ) : null}
                  {typeof selectedAgentOptimizer.report?.low_score_summary?.repeated_family_count === "number" ? (
                    <Badge variant="outline">
                      重复问题族 {selectedAgentOptimizer.report.low_score_summary.repeated_family_count}
                    </Badge>
                  ) : null}
                  {selectedAgentOptimizer.report?.prompt_patch_status ? (
                    <Badge variant="outline">Patch {selectedAgentOptimizer.report.prompt_patch_status}</Badge>
                  ) : null}
                </div>
                {selectedAgentOptimizer.report?.hold_reason ? (
                  <div className="mt-3 rounded-2xl border border-border bg-accent/15 px-4 py-3 text-sm leading-6 text-muted-foreground">
                    {selectedAgentOptimizer.report.hold_reason}
                  </div>
                ) : null}
                <div className="mt-3 space-y-2 rounded-2xl border border-border bg-accent/15 p-3">
                  <div className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted-foreground">
                    建议改动层级
                  </div>
                  {selectedAgentOptimizerLayerProposals.length ? (
                    <div className="space-y-2">
                      {selectedAgentOptimizerLayerProposals.map((proposal, index) => (
                        <div key={`${proposal.layer}-${index}`} className="rounded-2xl border border-border bg-white px-3 py-3">
                          <div className="flex flex-wrap gap-2">
                            <Badge variant="outline">{OPTIMIZER_LAYER_LABELS[proposal.layer] ?? proposal.layer}</Badge>
                            {proposal.status ? (
                              <Badge variant="outline">
                                {OPTIMIZER_LAYER_STATUS_LABELS[proposal.status] ?? proposal.status}
                              </Badge>
                            ) : null}
                            {proposal.mode ? (
                              <Badge variant="outline">
                                {OPTIMIZER_LAYER_MODE_LABELS[proposal.mode] ?? proposal.mode}
                              </Badge>
                            ) : null}
                          </div>
                          <div className="mt-2 text-sm leading-6 text-foreground">{proposal.summary}</div>
                          {proposal.reason ? (
                            <div className="mt-2 text-xs leading-5 text-muted-foreground">{proposal.reason}</div>
                          ) : null}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <span className="text-xs text-muted-foreground">当前还没有明确的层级路由建议。</span>
                  )}
                </div>
                {([
                  ["agent", selectedAgentOptimizerAgentItems],
                  ["code", selectedAgentOptimizerCodeItems],
                  ["human", selectedAgentOptimizerHumanItems],
                ] as const).map(([target, items]) => (
                  <div key={target} className="mt-3 space-y-2 rounded-2xl border border-border bg-accent/15 p-3">
                    <div className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted-foreground">
                      {OPTIMIZER_TARGET_LABELS[target]}
                    </div>
                    {items.length ? (
                      <div className="space-y-2">
                        {items.map((item, index) => (
                          <div key={`${target}-${index}`} className="rounded-2xl border border-border bg-white px-3 py-3">
                            <div className="flex flex-wrap gap-2">
                              <Badge variant="outline">{item.priority}</Badge>
                              {item.family_label ? <Badge variant="outline">{item.family_label}</Badge> : null}
                              {typeof item.repeat_count === "number" ? (
                                <Badge variant="outline">重复 {item.repeat_count}</Badge>
                              ) : null}
                            </div>
                            <div className="mt-2 text-sm leading-6 text-foreground">{item.summary}</div>
                            {item.rationale ? (
                              <div className="mt-2 text-xs leading-5 text-muted-foreground">{item.rationale}</div>
                            ) : null}
                          </div>
                        ))}
                      </div>
                    ) : (
                      <span className="text-xs text-muted-foreground">当前还没有该路由的优化建议。</span>
                    )}
                  </div>
                ))}
                <div className="mt-3 space-y-2 rounded-2xl border border-border bg-accent/15 p-3">
                  <div className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted-foreground">
                    重复低分问题族
                  </div>
                  {selectedAgentOptimizerIssueFamilies.length ? (
                    <div className="space-y-2">
                      {selectedAgentOptimizerIssueFamilies.map((family) => (
                        <div key={family.family} className="rounded-2xl border border-border bg-white px-3 py-3">
                          <div className="flex flex-wrap gap-2">
                            <Badge variant="outline">{family.label}</Badge>
                            <Badge variant="outline">重复 {family.repeat_count}</Badge>
                            {typeof family.average_score === "number" ? (
                              <Badge variant="outline">均分 {family.average_score}</Badge>
                            ) : null}
                          </div>
                          {family.evidence?.length ? (
                            <div className="mt-2 space-y-2">
                              {family.evidence.map((entry) => (
                                <div
                                  key={entry.evaluation_id}
                                  className="rounded-2xl border border-border bg-accent/20 px-3 py-2 text-xs leading-5 text-muted-foreground"
                                >
                                  <div>score {entry.score}</div>
                                  {entry.weaknesses_excerpt ? <div>{entry.weaknesses_excerpt}</div> : null}
                                  {entry.recommendations_excerpt ? <div>{entry.recommendations_excerpt}</div> : null}
                                </div>
                              ))}
                            </div>
                          ) : null}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <span className="text-xs text-muted-foreground">当前还没有达到晋升阈值的重复低分问题。</span>
                  )}
                </div>
              </div>
            </div>
          );
        case "governance":
          return (
            <div className="space-y-4">
              <div>
                <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">治理信号摘要</div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">运行中的协作与风险侧写</div>
                <div className="mt-1 text-sm text-muted-foreground">
                  这里展示真实协作过程里采到的动作与风险信号，帮助判断问题是否属于行为层而不只是文案层。
                </div>
              </div>
              <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">信号摘要</div>
                  <div className="flex flex-wrap gap-2">
                    {selectedAgentGovernanceSignals?.source ? (
                      <Badge variant="outline">{selectedAgentGovernanceSignals.source}</Badge>
                    ) : null}
                    {selectedAgentGovernanceUpdatedAt ? (
                      <Badge variant="outline">{formatDate(selectedAgentGovernanceUpdatedAt)}</Badge>
                    ) : null}
                  </div>
                </div>
                {selectedAgentGovernanceSignals ? (
                  <div className="mt-3 space-y-3">
                    <div className="flex flex-wrap gap-2">
                      {selectedAgentGovernanceSignals.target_room_stages?.length ? (
                        selectedAgentGovernanceSignals.target_room_stages.map((stage) => (
                          <Badge key={stage} variant="outline">
                            {stageNames[stage] ?? stage}
                          </Badge>
                        ))
                      ) : (
                        <span className="text-xs text-muted-foreground">当前还没有绑定的治理频道信号。</span>
                      )}
                    </div>
                    <div className="space-y-2 rounded-2xl border border-border bg-accent/15 p-3">
                      <div className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted-foreground">
                        协作动作
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {selectedAgentGovernanceToolEntries.length ? (
                          selectedAgentGovernanceToolEntries.map(([tool, count]) => (
                            <Badge key={tool} variant="outline">
                              {(GOVERNANCE_TOOL_LABELS[tool] ?? tool) + ` ${count}`}
                            </Badge>
                          ))
                        ) : (
                          <span className="text-xs text-muted-foreground">当前还没有采到显式协作动作。</span>
                        )}
                      </div>
                    </div>
                    <div className="space-y-2 rounded-2xl border border-border bg-accent/15 p-3">
                      <div className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted-foreground">
                        风险结果
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {selectedAgentGovernanceOutcomeEntries.length ? (
                          selectedAgentGovernanceOutcomeEntries.map(([key, count]) => (
                            <Badge key={key} variant="outline">
                              {(GOVERNANCE_OUTCOME_LABELS[key] ?? key) + ` ${count}`}
                            </Badge>
                          ))
                        ) : (
                          <span className="text-xs text-muted-foreground">当前还没有采到负向治理结果。</span>
                        )}
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
                      {typeof selectedAgentGovernanceSignals.packet_scan_count === "number" ? (
                        <Badge variant="outline">扫描包 {selectedAgentGovernanceSignals.packet_scan_count}</Badge>
                      ) : null}
                      {typeof selectedAgentGovernanceSignals.relevant_packet_count === "number" ? (
                        <Badge variant="outline">相关包 {selectedAgentGovernanceSignals.relevant_packet_count}</Badge>
                      ) : null}
                    </div>
                  </div>
                ) : (
                  <div className="mt-3 rounded-2xl border border-border bg-accent/15 px-4 py-3 text-sm leading-6 text-muted-foreground">
                    当前还没有记录这位 Agent 的协作治理信号。
                  </div>
                )}
              </div>
            </div>
          );
        case "tools":
          return (
            <div className="space-y-4">
              <div>
                <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">工具权限</div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">
                  可用工具 {selectedToolPermissions.length} 项
                </div>
                <div className="mt-1 text-sm text-muted-foreground">从左侧选择具体工具，右侧查看它的用途、参数和必填项。</div>
              </div>
              <div className="grid gap-3 lg:grid-cols-2">
                {selectedToolDetails.length ? (
                  selectedToolDetails.map((tool) => {
                    const parameterCount = Object.keys(tool.parameters.properties ?? {}).length;
                    const requiredCount = tool.parameters.required?.length ?? 0;
                    return (
                    <button
                      key={tool.name}
                      type="button"
                      onClick={() => setAgentProfileDetailView({ kind: "tool", id: tool.name })}
                      className="rounded-[20px] border border-border bg-white p-4 text-left shadow-sm transition hover:border-foreground/25 hover:bg-accent/10"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <div className="text-sm font-semibold text-foreground">{tool.name}</div>
                        <Badge variant="outline">{parameterCount} 个参数</Badge>
                        <Badge variant="outline">{requiredCount} 个必填</Badge>
                      </div>
                      <div className="mt-2 text-sm leading-6 text-muted-foreground">
                        {tool.description || describeToolPermission(tool.name)}
                      </div>
                    </button>
                    );
                  })
                ) : (
                  <div className="text-sm text-muted-foreground">当前没有记录工具权限。</div>
                )}
              </div>
            </div>
          );
        case "delegations":
          return (
            <div className="space-y-4">
              <div>
                <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">委托权限</div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">
                  可委托对象 {selectedDelegationPermissions.length} 项
                </div>
                <div className="mt-1 text-sm text-muted-foreground">
                  这些规则决定该智能体在什么情况下可以把任务继续委托给谁。
                </div>
              </div>
              <div className="space-y-3">
                {selectedDelegationPermissions.length ? (
                  selectedDelegationPermissions.map((item) => (
                    <button
                      key={item}
                      type="button"
                      onClick={() => setAgentProfileDetailView({ kind: "delegation", id: item })}
                      className="w-full rounded-[20px] border border-border bg-white p-4 text-left shadow-sm transition hover:border-foreground/25 hover:bg-accent/10"
                    >
                      <div className="text-sm font-semibold text-foreground">{item}</div>
                      <div className="mt-2 text-sm leading-6 text-muted-foreground">
                        {describeDelegationPermission(item)}
                      </div>
                    </button>
                  ))
                ) : (
                  <div className="text-sm text-muted-foreground">当前没有记录委托权限。</div>
                )}
              </div>
            </div>
          );
        case "readable":
          return (
            <div className="space-y-4">
              <div>
                <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">可读资料清单</div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">
                  可读资料 {selectedReadableResources.length} 项
                </div>
                <div className="mt-1 text-sm text-muted-foreground">从左侧选择资料项，右侧查看范围、类型和用途。</div>
              </div>
              <div className="space-y-3">
                {selectedReadableResources.length ? (
                  selectedReadableResources.map((resource) => (
                    <button
                      key={resource.key}
                      type="button"
                      onClick={() => setAgentProfileDetailView({ kind: "readable", id: resource.key })}
                      className="w-full rounded-[20px] border border-border bg-white p-4 text-left shadow-sm transition hover:border-foreground/25 hover:bg-accent/10"
                    >
                      <div className="text-sm font-semibold text-foreground">{resource.label}</div>
                      <div className="mt-1 text-xs text-muted-foreground">
                        {localizeResourceScope(resource.scope)} / {localizeResourceKind(resource.resource_kind)}
                      </div>
                      <div className="mt-2 text-sm leading-6 text-muted-foreground">{resource.description}</div>
                    </button>
                  ))
                ) : (
                  <div className="text-sm text-muted-foreground">当前没有记录可读资料。</div>
                )}
              </div>
            </div>
          );
        case "writable":
          return (
            <div className="space-y-4">
              <div>
                <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">可写资料清单</div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">
                  可写资料 {selectedWritableResources.length} 项
                </div>
                <div className="mt-1 text-sm text-muted-foreground">从左侧选择资料项，右侧查看该智能体允许写入什么。</div>
              </div>
              <div className="space-y-3">
                {selectedWritableResources.length ? (
                  selectedWritableResources.map((resource) => (
                    <button
                      key={resource.key}
                      type="button"
                      onClick={() => setAgentProfileDetailView({ kind: "writable", id: resource.key })}
                      className="w-full rounded-[20px] border border-border bg-white p-4 text-left shadow-sm transition hover:border-foreground/25 hover:bg-accent/10"
                    >
                      <div className="text-sm font-semibold text-foreground">{resource.label}</div>
                      <div className="mt-1 text-xs text-muted-foreground">
                        {localizeResourceScope(resource.scope)} / {localizeResourceKind(resource.resource_kind)}
                      </div>
                      <div className="mt-2 text-sm leading-6 text-muted-foreground">{resource.description}</div>
                    </button>
                  ))
                ) : (
                  <div className="text-sm text-muted-foreground">当前没有记录可写资料。</div>
                )}
              </div>
            </div>
          );
        case "files":
          return (
            <div className="space-y-4">
              <div>
                <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">文件访问范围</div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">本地文件与权限边界</div>
                <div className="mt-1 text-sm text-muted-foreground">这里展示该智能体当前声明的文件访问说明与额外权限备注。</div>
              </div>
              <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">权限说明</div>
                <div className="mt-3 text-sm leading-7 text-muted-foreground">
                  {selectedAgentPermissions.permission_note || "当前没有额外的权限说明。"}
                </div>
              </div>
              <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">文件访问条目</div>
                <div className="mt-3 space-y-2">
                  {selectedAgentPermissions.file_access_scope.length ? (
                    selectedAgentPermissions.file_access_scope.map((item) => (
                      <div key={item} className="rounded-2xl border border-border bg-accent/20 px-3 py-2 text-sm leading-6 text-foreground">
                        {item}
                      </div>
                    ))
                  ) : (
                    <div className="text-sm text-muted-foreground">当前没有记录文件访问范围。</div>
                  )}
                </div>
              </div>
            </div>
          );
      }
    }

    if (agentProfileDetailView.kind === "tool" && selectedToolDetail) {
      const parameterCount = Object.keys(selectedToolDetail.parameters.properties ?? {}).length;
      const requiredCount = (selectedToolDetail.parameters.required ?? []).length;
      const enumParameterCount = Object.values(selectedToolDetail.parameters.properties ?? {}).filter(
        (schema) => Array.isArray(schema.enum) && schema.enum.length > 0
      ).length;
      return (
        <div className="space-y-4">
          <div>
            <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">工具详情</div>
            <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">{selectedToolDetail.name}</div>
            <div className="mt-1 text-sm text-muted-foreground">这里展示该工具的用途、参数结构和调用约束。</div>
          </div>
          <div className="rounded-[24px] border border-border bg-white p-5 shadow-sm">
            <div className="space-y-4">
              <div className="text-sm leading-7 text-foreground">
                {selectedToolDetail.description || describeToolPermission(selectedToolDetail.name)}
              </div>
              <div className="flex flex-wrap gap-2">
                <Badge variant="outline">参数容器 {summarizeToolSchemaType(selectedToolDetail.parameters)}</Badge>
                <Badge variant="outline">参数 {parameterCount} 项</Badge>
                <Badge variant="outline">必填 {requiredCount} 项</Badge>
                {enumParameterCount ? <Badge variant="outline">可选分类 {enumParameterCount} 项</Badge> : null}
              </div>
            </div>
          </div>
          <div className="rounded-[24px] border border-border bg-white p-5 shadow-sm">
            <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">参数列表</div>
            <ToolParameterList toolName={selectedToolDetail.name} parameters={selectedToolDetail.parameters} />
          </div>
        </div>
      );
    }

    if (agentProfileDetailView.kind === "delegation") {
      return (
        <div className="space-y-4">
          <div>
            <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">委托详情</div>
            <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">{agentProfileDetailView.id}</div>
          </div>
          <div className="rounded-[24px] border border-border bg-white p-5 shadow-sm">
            <div className="text-sm leading-7 text-foreground">{describeDelegationPermission(agentProfileDetailView.id)}</div>
          </div>
        </div>
      );
    }

    if (agentProfileDetailView.kind === "readable") {
      return renderAgentResourceDetail(selectedReadableResource);
    }

    if (agentProfileDetailView.kind === "writable") {
      return renderAgentResourceDetail(selectedWritableResource);
    }

    return <div className="text-sm text-muted-foreground">当前选中的条目已经不存在。</div>;
  }

  function handleOpenArtifactDetail(artifact: ArtifactRecord) {
    setSelectedDetail({
      kind: "artifact",
      title: artifact.title,
      subtitle: artifactDisplayName(artifact.kind),
      status: artifact.room_stage ?? artifact.kind,
      content: artifact.content,
    });
    setDetailDialogOpen(true);
  }

  function handleOpenCanonDetail(entry: CanonEntry, canCancel = false) {
    setSelectedDetail({
      kind: "canon",
      title: entry.title,
      subtitle: entry.category,
      status: entry.status,
      content: entry.content,
      canonId: entry.canon_id,
      category: entry.category,
      version: entry.version,
      canCancel,
    });
    setDetailDialogOpen(true);
  }

  function handleOpenAcceptanceDetail(item: AcceptanceItem) {
    const room = snapshot.rooms.find((candidate) => candidate.stage === item.room_stage);
    setSelectedDetail({
      kind: "acceptance",
      item,
      roomTitle: room?.title ?? resolveRoomStageLabel(item.room_stage),
      roomStage: item.room_stage,
    });
    setDetailDialogOpen(true);
  }

  function handleOpenRollbackDetail(request: RollbackRequest) {
    setSelectedDetail({
      kind: "rollback",
      request,
    });
    setDetailDialogOpen(true);
  }

  function handleOpenAcceptanceDetailById(itemId: string | null | undefined) {
    if (!itemId) {
      return;
    }
    const item = acceptanceItemMap[itemId];
    if (!item) {
      toast.error("未找到关联讨论项。");
      return;
    }
    handleOpenAcceptanceDetail(item);
  }

  async function handleJumpToAcceptanceById(itemId: string | null | undefined) {
    if (!itemId) {
      return;
    }
    const item = acceptanceItemMap[itemId];
    if (!item) {
      toast.error("未找到关联讨论项。");
      return;
    }
    await handleJumpToAcceptanceDiscussion(item);
  }

  async function handleJumpToRoomStage(stage: string) {
    setDetailDialogOpen(false);
    setSelectedDetail(null);
    if (currentRoom?.stage !== stage) {
      await onActivateRoom(stage);
    }
  }

  function openAcceptanceEditor(item?: AcceptanceItem) {
    const nextState: AcceptanceEditorState = {
      mode: item ? "edit" : "create",
      itemId: item?.item_id ?? null,
      roomStage: item?.room_stage ?? roomStage,
      title: item?.title ?? "",
      supplementalContent: item?.supplemental_content ?? "",
      expectedResult: item?.expected_result ?? "",
      discussionDirection: item?.discussion_direction ?? "",
      criteriaText: item ? criteriaTextFromItem(item) : "",
    };
    if (item) {
      setDetailDialogOpen(false);
      setSelectedDetail(null);
    }
    setAcceptanceEditor(nextState);
    setAcceptanceEditorOpen(true);
  }

  function closeAcceptanceEditor() {
    setAcceptanceEditorOpen(false);
    setAcceptanceEditor(null);
  }

  function updateAcceptanceEditorField<Key extends keyof AcceptanceEditorState>(
    key: Key,
    value: AcceptanceEditorState[Key]
  ) {
    setAcceptanceEditor((current) => (current ? { ...current, [key]: value } : current));
  }

  async function handleSubmitAcceptanceEditor() {
    if (!acceptanceEditor) {
      return;
    }
    const title = acceptanceEditor.title.trim();
    if (!title) {
      toast.error("请先填写讨论项标题。");
      return;
    }
    const criteria = acceptanceEditor.criteriaText
      .split(/\r?\n/)
      .map((entry) => entry.trim())
      .filter(Boolean);
    setIsMutatingAcceptance(true);
    try {
      let nextSnapshot: ProjectSnapshot;
      if (acceptanceEditor.mode === "create") {
        const payload: CreateAcceptanceItemInput = {
          room_stage: acceptanceEditor.roomStage,
          title,
          supplemental_content: acceptanceEditor.supplementalContent.trim(),
          expected_result: acceptanceEditor.expectedResult.trim(),
          discussion_direction: acceptanceEditor.discussionDirection.trim(),
          acceptance_criteria: criteria,
        };
        nextSnapshot = await createAcceptanceItem(projectId, payload);
      } else {
        const payload: UpdateAcceptanceItemInput = {
          title,
          supplemental_content: acceptanceEditor.supplementalContent.trim(),
          expected_result: acceptanceEditor.expectedResult.trim(),
          discussion_direction: acceptanceEditor.discussionDirection.trim(),
          acceptance_criteria: criteria,
        };
        nextSnapshot = await updateAcceptanceItem(projectId, acceptanceEditor.itemId ?? "", payload);
      }
      onSnapshotChange(nextSnapshot);
      setChecklistExpanded(true);
      closeAcceptanceEditor();
      toast.success(acceptanceEditor.mode === "create" ? "讨论项已创建。" : "讨论项已更新。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "保存讨论项失败。");
    } finally {
      setIsMutatingAcceptance(false);
    }
  }

  function closeAcceptanceDetailIfNeeded(itemId: string) {
    if (selectedDetail?.kind === "acceptance" && selectedDetail.item.item_id === itemId) {
      setDetailDialogOpen(false);
      setSelectedDetail(null);
    }
  }

  async function handleArchiveAcceptance(item: AcceptanceItem) {
    try {
      const nextSnapshot = await archiveAcceptanceItem(projectId, item.item_id);
      onSnapshotChange(nextSnapshot);
      closeAcceptanceDetailIfNeeded(item.item_id);
      toast.success("讨论项已归档。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "归档失败。");
    }
  }

  async function handleRestoreAcceptance(item: AcceptanceItem) {
    try {
      const nextSnapshot = await restoreAcceptanceItem(projectId, item.item_id);
      onSnapshotChange(nextSnapshot);
      closeAcceptanceDetailIfNeeded(item.item_id);
      toast.success("讨论项已恢复。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "恢复失败。");
    }
  }

  async function handleDeleteAcceptance(item: AcceptanceItem) {
    if (typeof window !== "undefined" && !window.confirm(`确认删除「${item.title}」吗？未讨论项才允许彻底删除。`)) {
      return;
    }
    try {
      const nextSnapshot = await deleteAcceptanceItem(projectId, item.item_id);
      onSnapshotChange(nextSnapshot);
      closeAcceptanceDetailIfNeeded(item.item_id);
      toast.success("讨论项已删除。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "删除失败。");
    }
  }

  async function handleReopenAcceptance(item: AcceptanceItem) {
    try {
      const nextSnapshot = await reopenAcceptanceItem(projectId, item.item_id);
      onSnapshotChange(nextSnapshot);
      closeAcceptanceDetailIfNeeded(item.item_id);
      toast.success("讨论项已重新打开。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "重开失败。");
    }
  }

  async function handleRequestAcceptanceReview(item: AcceptanceItem) {
    if (!canRequestAcceptanceReview(item)) {
      toast.error("先产出阶段结果后才能发起复核。");
      return;
    }
    setRequestingReviewItemId(item.item_id);
    try {
      const nextSnapshot = await requestAcceptanceReview(projectId, item.item_id);
      onSnapshotChange(nextSnapshot);
      toast.success(item.latest_result?.review_passed === false ? "已重新发起复核。" : "已发起复核。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "发起复核失败。");
    } finally {
      setRequestingReviewItemId(null);
    }
  }

  async function handleRequestRoomStageReview() {
    if (!canRequestRoomStageReview(roomAcceptanceSummary)) {
      toast.error("当前频道还有未完成讨论项，不能发起频道复核。");
      return;
    }
    setRequestingRoomReviewStage(roomStage);
    try {
      const nextSnapshot = await requestRoomStageReview(projectId, roomStage);
      onSnapshotChange(nextSnapshot);
      toast.success(currentRoomStageReview?.review_passed === false ? "已重新发起频道复核。" : "已发起频道复核。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "发起频道复核失败。");
    } finally {
      setRequestingRoomReviewStage(null);
    }
  }

  async function handleUpdateReviewPolicyGranularity(granularity: ReviewPolicy["granularity"]) {
    if (isUpdatingReviewPolicy || reviewPolicy.granularity === granularity) {
      return;
    }
    setIsUpdatingReviewPolicy(true);
    try {
      const nextSnapshot = await updateReviewPolicy(projectId, {
        granularity,
        trigger: reviewPolicy.trigger,
      });
      onSnapshotChange(nextSnapshot);
      toast.success(granularity === "per_room" ? "已切换为频道复核模式。" : "已切换为逐项复核模式。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "更新复核策略失败。");
    } finally {
      setIsUpdatingReviewPolicy(false);
    }
  }

  async function handleUpdateReviewPolicyTrigger(trigger: ReviewPolicy["trigger"]) {
    if (isUpdatingReviewPolicy || reviewPolicy.trigger === trigger) {
      return;
    }
    setIsUpdatingReviewPolicy(true);
    try {
      const nextSnapshot = await updateReviewPolicy(projectId, {
        granularity: reviewPolicy.granularity,
        trigger,
      });
      onSnapshotChange(nextSnapshot);
      const modeLabel = reviewPolicy.granularity === "per_room" ? "频道复核" : "逐项复核";
      toast.success(trigger === "auto" ? `已切换为自动${modeLabel}。` : `已切换为手动${modeLabel}。`);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "更新复核策略失败。");
    } finally {
      setIsUpdatingReviewPolicy(false);
    }
  }

  async function handleJumpToAcceptanceDiscussion(item: AcceptanceItem) {
    setChecklistExpanded(true);
    setDetailDialogOpen(false);
    setSelectedDetail(null);
    if (currentRoom?.stage !== item.room_stage) {
      await onActivateRoom(item.room_stage);
    }
  }

  async function handleRoomDrop(targetRoomId: string) {
    if (!draggingRoomId || draggingRoomId === targetRoomId) {
      setDraggingRoomId(null);
      setRoomDropTargetId(null);
      return;
    }
    try {
      const nextRoomIds = moveItem(snapshot.rooms, draggingRoomId, targetRoomId, (room) => room.room_id).map(
        (room) => room.room_id
      );
      const nextSnapshot = await reorderRooms(projectId, nextRoomIds);
      onSnapshotChange(nextSnapshot);
      toast.success("频道顺序已更新。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "频道排序失败。");
    } finally {
      setDraggingRoomId(null);
      setRoomDropTargetId(null);
    }
  }

  async function handlePendingItemDrop(targetItemId: string) {
    if (!draggingAcceptanceItemId || draggingAcceptanceItemId === targetItemId) {
      setDraggingAcceptanceItemId(null);
      setAcceptanceDropTargetId(null);
      return;
    }
    try {
      const nextPendingIds = moveItem(
        pendingAcceptanceItems,
        draggingAcceptanceItemId,
        targetItemId,
        (item) => item.item_id
      ).map((item) => item.item_id);
      const nextSnapshot = await reorderAcceptanceItems(projectId, roomStage, nextPendingIds);
      onSnapshotChange(nextSnapshot);
      toast.success("待讨论顺序已更新。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "讨论项排序失败。");
    } finally {
      setDraggingAcceptanceItemId(null);
      setAcceptanceDropTargetId(null);
    }
  }

  async function handleCancelCanon(canonId: string) {
    try {
      const nextSnapshot = await cancelCanonEntry(projectId, canonId);
      onSnapshotChange(nextSnapshot);
      toast.success("已取消确认设定。");
      setDetailDialogOpen(false);
      setSelectedDetail(null);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "取消确认失败。");
    }
  }

  const checklistTargetChapterNumber = snapshot.project_acceptance_summary?.target_chapter_number ?? snapshot.workflow.chapter_gate.target_chapter_number;

  async function handleGenerateNextChapter() {
    try {
      const nextSnapshot = await generateNextChapter(projectId);
      onSnapshotChange(nextSnapshot);
      toast.success("下一章任务已推进。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "生成下一章失败。");
    }
  }

  async function handleChecklistAction(action: "outline" | "chapter_plan" | "director_notes" | "generate_next_chapter") {
    if (action === "outline") {
      await handleSend("请基于当前已确认设定，生成一份正式故事大纲。", activeComposerAcceptanceItemId);
      return;
    }
    if (action === "chapter_plan") {
      await handleSend(
        `请基于当前最新大纲、已确认设定与已完成章节进展，显式产出第 ${checklistTargetChapterNumber} 章的 chapter plan，并补齐章节目标、核心冲突、推进结果与质量结论。`,
        activeComposerAcceptanceItemId
      );
      return;
    }
    if (action === "director_notes") {
      await handleSend(
        `请基于当前最新状态，为第 ${checklistTargetChapterNumber} 章显式产出 director notes，并补齐叙事视角、节奏重点、写作约束与质量结论。`,
        activeComposerAcceptanceItemId
      );
      return;
    }
    await handleGenerateNextChapter();
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    const nativeEvent = event.nativeEvent as unknown as { isComposing?: boolean };
    if (nativeEvent.isComposing || event.keyCode === 229) {
      return;
    }
    if (mentionSuggestionsOpen) {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setActiveMentionIndex((current) => (current + 1) % mentionSuggestions.length);
        return;
      }
      if (event.key === "ArrowUp") {
        event.preventDefault();
        setActiveMentionIndex((current) => (current - 1 + mentionSuggestions.length) % mentionSuggestions.length);
        return;
      }
      if ((event.key === "Enter" || event.key === "Tab") && !event.shiftKey) {
        event.preventDefault();
        const nextAgent = mentionSuggestions[activeMentionIndex] ?? mentionSuggestions[0];
        if (nextAgent) {
          applyMentionSuggestion(nextAgent);
        }
        return;
      }
      if (event.key === "Escape") {
        event.preventDefault();
        setDismissedMentionKey(composerMentionKey);
        return;
      }
    }
    if (event.key !== "Enter" || event.shiftKey) {
      return;
    }
    event.preventDefault();
    if (!isSending && message.trim()) {
      void handleSend();
    }
  }

  return (
    <div
      ref={containerRef}
      className="grid min-h-0 gap-2 max-xl:auto-rows-max max-xl:h-auto xl:h-full xl:grid-cols-[var(--left-width)_8px_minmax(0,1fr)_8px_var(--right-width)] xl:grid-rows-1"
      style={
        {
          "--left-width": `${leftWidth}px`,
          "--right-width": `${rightWidth}px`,
        } as CSSProperties
      }
    >
      <aside className="panel-border flex min-h-0 max-xl:min-h-[11rem] max-xl:max-h-[16rem] flex-col overflow-hidden rounded-[20px] bg-white xl:h-full">
        <div className="flex items-center justify-between border-b border-border px-3 py-2.5">
          <div>
            <div className="text-xs font-semibold tracking-[0.14em] text-muted-foreground">频道</div>
            <div className="mt-0.5 text-[11px] text-muted-foreground">不同阶段与职责分工的讨论空间</div>
          </div>
          <Button size="icon" variant="outline" onClick={() => setRoomDialogOpen(true)}>
            <Plus className="size-4" />
          </Button>
        </div>

        <ScrollArea className="flex-1 px-2.5 py-2.5">
          <div className="space-y-2">
            {snapshot.rooms.map((room) => {
              const active = room.stage === currentRoom?.stage;
              const seenAt = roomSeenMap[room.stage];
              const hasUnread = !active && !!room.latest_activity_at && room.latest_activity_at !== seenAt;
              const summary = acceptanceSummaryByRoom[room.stage];
              const roomRollbackBadge = buildRoomRollbackBadge(room.stage, openRollbackRequests);
              const currentItem =
                (acceptanceItemsByRoom[room.stage] ?? []).find((item) => item.item_id === summary?.current_item_id) ??
                (acceptanceItemsByRoom[room.stage] ?? []).find((item) => item.is_current) ??
                null;

              return (
                <div
                  key={room.room_id}
                  className={cn(
                    "rounded-[16px] border transition",
                    roomDropTargetId === room.room_id && draggingRoomId !== room.room_id
                      ? "border-primary/70 ring-2 ring-primary/20"
                      : "border-transparent"
                  )}
                  draggable
                  onDragEnd={() => {
                    setDraggingRoomId(null);
                    setRoomDropTargetId(null);
                  }}
                  onDragOver={(event: DragEvent<HTMLDivElement>) => {
                    event.preventDefault();
                    if (draggingRoomId && draggingRoomId !== room.room_id) {
                      setRoomDropTargetId(room.room_id);
                    }
                  }}
                  onDragStart={(event: DragEvent<HTMLDivElement>) => {
                    event.dataTransfer.effectAllowed = "move";
                    setDraggingRoomId(room.room_id);
                  }}
                  onDrop={(event: DragEvent<HTMLDivElement>) => {
                    event.preventDefault();
                    void handleRoomDrop(room.room_id);
                  }}
                >
                  <button
                    className={`w-full rounded-[16px] border px-3 py-2.5 text-left transition ${
                      active
                        ? "border-primary bg-primary text-primary-foreground shadow-sm"
                        : "border-border bg-accent/30 hover:border-primary/30 hover:bg-white"
                    }`}
                    onClick={() => onActivateRoom(room.stage)}
                    type="button"
                    title={`${room.title} · ${room.description}`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex min-w-0 items-start gap-2.5">
                        <span
                          className={`mt-0.5 inline-flex rounded-full border px-1.5 py-1 ${
                            active ? "border-primary-foreground/25 text-primary-foreground/80" : "border-border text-muted-foreground"
                          }`}
                          title="拖动调整频道顺序"
                        >
                          <GripVertical className="size-3.5" />
                        </span>
                        <div className="min-w-0">
                          <div className="text-[10px] uppercase tracking-[0.14em] opacity-80">
                            {stageNames[room.stage] ?? room.stage}
                          </div>
                          <div className="mt-1.5 line-clamp-1 text-sm font-semibold">{room.title}</div>
                        </div>
                      </div>
                    <div
                      className={cn(
                        "inline-flex flex-col items-end gap-1",
                        active ? "text-primary-foreground/80" : "text-muted-foreground"
                      )}
                    >
                      {hasUnread ? (
                        <span className="inline-flex items-center gap-1">
                          <span className="rounded-full bg-primary/15 px-1.5 py-0.5 text-[10px] font-medium text-primary">
                            新
                          </span>
                          <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-primary" />
                        </span>
                      ) : null}
                      {roomRollbackBadge ? (
                        <Badge
                          variant="outline"
                          className={cn(
                            "text-[10px]",
                            active ? "border-primary-foreground/30 text-primary-foreground" : roomRollbackBadge.className
                          )}
                        >
                          {roomRollbackBadge.label}
                        </Badge>
                      ) : null}
                      {summary ? (
                        <Badge
                          variant="outline"
                          className={cn(
                            "text-[10px]",
                            summary.is_completed
                              ? active
                                ? "border-primary-foreground/30 text-primary-foreground"
                                : "border-emerald-300 bg-emerald-50 text-emerald-700"
                              : active
                                ? "border-primary-foreground/30 text-primary-foreground"
                                : "border-border bg-white text-muted-foreground"
                          )}
                        >
                          {summary.completed}/{summary.total}
                        </Badge>
                      ) : null}
                    </div>
                    </div>
                    <div
                      className={`mt-1.5 line-clamp-2 text-[11px] leading-5 ${
                        active ? "text-primary-foreground/80" : "text-muted-foreground"
                      }`}
                      title={room.description}
                    >
                      {room.description}
                    </div>
                    {summary ? (
                      <div className={`mt-2 text-[10px] leading-4 ${active ? "text-primary-foreground/75" : "text-muted-foreground/90"}`}>
                        {currentItem ? `${ACCEPTANCE_STATUS_META[currentItem.status].label}：${currentItem.title}` : summary.is_completed ? "本频道清单已完成" : "当前暂无进行中的讨论项"}
                      </div>
                    ) : null}
                    {room.latest_activity_preview ? (
                      <div
                        className={`mt-1 line-clamp-1 text-[10px] leading-4 ${
                          active ? "text-primary-foreground/75" : "text-muted-foreground/90"
                        }`}
                        title={room.latest_activity_preview}
                      >
                        {room.latest_activity_preview}
                      </div>
                    ) : null}
                  </button>
                </div>
              );
            })}
          </div>
        </ScrollArea>
      </aside>

      <div
        className="hidden cursor-col-resize rounded-full bg-border/60 transition hover:bg-primary/35 xl:block"
        onMouseDown={() => setDragging("left")}
      />

      <section className="panel-border min-h-0 overflow-hidden rounded-[26px] bg-white max-xl:min-h-[40rem] xl:h-full">
        <div className="flex min-h-0 flex-col xl:h-full">
          <div className="shrink-0 border-b border-border px-4 py-3">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline">{stageLabel}</Badge>
                  <Badge variant="outline">{snapshot.workflow.stage}</Badge>
                  <Badge variant="outline">{snapshot.model}</Badge>
                  {isRoomSwitching ? <Badge variant="outline">切换中</Badge> : null}
                </div>
                <div>
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <ListTodo className="size-4 text-primary" />
                    频道任务
                  </div>
                  <h2 className="text-xl font-semibold">{currentRoom?.title}</h2>
                  <p className="mt-1 max-w-3xl text-sm leading-6 text-muted-foreground">
                    {currentRoom?.description}
                  </p>
                </div>
              </div>

              <div className="grid min-w-[248px] gap-2 sm:grid-cols-2">
                <div className="rounded-[18px] border border-border bg-accent/35 px-3 py-2.5">
                  <div className="text-xs text-muted-foreground">频道主</div>
                  <div className="mt-1.5 font-medium">{owner?.label ?? currentRoom?.owner_agent_label}</div>
                </div>
                <div className="rounded-[18px] border border-border bg-accent/35 px-3 py-2.5">
                  <div className="text-xs text-muted-foreground">当前建议</div>
                  <div className="mt-1.5 text-sm leading-6">{recommendedAction}</div>
                </div>
              </div>
            </div>

            <div className="mt-3 flex flex-wrap gap-2">
              {roomStage === "stage1_world" && snapshot.workflow.can_confirm ? (
                <Button
                  variant="outline"
                  onClick={() => handleSend("我确认这些设定，请继续生成故事大纲。", activeComposerAcceptanceItemId)}
                >
                  <WandSparkles className="mr-2 size-4" />
                  确认设定并继续大纲
                </Button>
              ) : null}
              {roomStage === "stage1_world" && checklistActionKeys.includes("outline") ? (
                <Button variant="outline" onClick={() => setMessage("请基于当前已确认设定，生成一份正式故事大纲。")}>
                  插入：生成大纲
                </Button>
              ) : null}
              {roomStage === "stage2_outline" && checklistActionKeys.includes("chapter_plan") ? (
                <Button variant="outline" onClick={() => handleChecklistAction("chapter_plan")}>
                  生成 chapter plan
                </Button>
              ) : null}
              {roomStage === "stage3_director" && checklistActionKeys.includes("director_notes") ? (
                <Button variant="outline" onClick={() => handleChecklistAction("director_notes")}>
                  生成 director notes
                </Button>
              ) : null}
              {canTriggerNextChapter ? (
                <Button variant="outline" onClick={handleGenerateNextChapter}>
                  生成下一章
                </Button>
              ) : null}
            </div>

            {rollbackSummary.open_total ? (
              <div
                className={cn(
                  "mt-4 overflow-hidden rounded-[20px] border px-4 py-3",
                  rollbackSummary.open_hard ? "border-amber-200 bg-amber-50/70" : "border-sky-200 bg-sky-50/70"
                )}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 text-sm font-medium text-foreground">
                      <CircleAlert className={cn("size-4", rollbackSummary.open_hard ? "text-amber-700" : "text-sky-700")} />
                      <span>{rollbackHeadline}</span>
                    </div>
                    <div className="mt-1 text-xs leading-5 text-muted-foreground">{rollbackSupportText}</div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Badge variant="outline">打开 {rollbackSummary.open_total}</Badge>
                    <Badge variant="outline">硬回退 {rollbackSummary.open_hard}</Badge>
                    <Badge variant="outline">软回退 {rollbackSummary.open_soft}</Badge>
                    {rollbackSummary.blocking_target_room_stage ? (
                      <Badge variant="outline">
                        当前焦点{" "}
                        {roomTitleByStage[rollbackSummary.blocking_target_room_stage] ??
                          resolveRoomStageLabel(rollbackSummary.blocking_target_room_stage)}
                      </Badge>
                    ) : null}
                  </div>
                </div>

                <div className="mt-3 grid gap-2 lg:grid-cols-2">
                  {roomRelevantRollbackRequests.map((request) => (
                    <div key={request.rollback_id} className="rounded-2xl border border-white/80 bg-white/80 px-3 py-3 shadow-sm">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant="outline">{resolveRollbackSeverityLabel(request.severity)}</Badge>
                        <Badge variant="outline">{resolveRollbackRelationLabel(request, roomStage)}</Badge>
                        <Badge variant="outline">{resolveRollbackStatusLabel(request.status)}</Badge>
                      </div>
                      <div className="mt-2 text-sm font-medium text-foreground">
                        {resolveRollbackRouteLabel(request, roomTitleByStage, resolveRoomStageLabel)}
                      </div>
                      <div className="mt-1 text-xs leading-5 text-muted-foreground">{request.reason}</div>
                      {request.expected_fix.trim() ? (
                        <div className="mt-2 rounded-xl border border-border/70 bg-accent/20 px-3 py-2 text-xs leading-5 text-muted-foreground">
                          期望补齐：{request.expected_fix}
                        </div>
                      ) : null}
                      <div className="mt-3 flex flex-wrap gap-2">
                        {request.source_acceptance_item_id ? (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => handleOpenAcceptanceDetailById(request.source_acceptance_item_id)}
                          >
                            来源讨论项
                          </Button>
                        ) : null}
                        {request.target_acceptance_item_id ? (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => handleOpenAcceptanceDetailById(request.target_acceptance_item_id)}
                          >
                            修复讨论项
                          </Button>
                        ) : null}
                        <Button size="sm" variant="outline" onClick={() => handleOpenRollbackDetail(request)}>
                          查看回退详情
                        </Button>
                        {request.target_acceptance_item_id ? (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => void handleJumpToAcceptanceById(request.target_acceptance_item_id)}
                          >
                            <ArrowUpRight className="mr-1.5 size-3.5" />
                            去修复现场
                          </Button>
                        ) : (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => void handleJumpToRoomStage(request.target_room_stage)}
                          >
                            <ArrowUpRight className="mr-1.5 size-3.5" />
                            跳到修补频道
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>

                {recentResolvedRollbackRequests.length ? (
                  <div className="mt-4 rounded-2xl border border-white/80 bg-white/70 px-3 py-3">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="text-xs font-medium text-muted-foreground">最近已解决的回退</div>
                      <Badge variant="outline">resolved {recentResolvedRollbackRequests.length}</Badge>
                    </div>
                    <div className="mt-3 grid gap-2 lg:grid-cols-2">
                      {recentResolvedRollbackRequests.map((request) => (
                        <button
                          key={`resolved-${request.rollback_id}`}
                          className="rounded-2xl border border-border bg-white px-3 py-3 text-left transition hover:border-primary/35 hover:shadow-sm"
                          onClick={() => handleOpenRollbackDetail(request)}
                          type="button"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge variant="outline">{resolveRollbackSeverityLabel(request.severity)}</Badge>
                            <Badge variant="outline" className="border-emerald-300 bg-emerald-50 text-emerald-700">
                              {resolveRollbackStatusLabel(request.status)}
                            </Badge>
                          </div>
                          <div className="mt-2 text-sm font-medium text-foreground">
                            {resolveRollbackRouteLabel(request, roomTitleByStage, resolveRoomStageLabel)}
                          </div>
                          <div className="mt-1 text-xs leading-5 text-muted-foreground">{request.resolution_note?.trim() || request.reason}</div>
                        </button>
                      ))}
                    </div>
                  </div>
                ) : null}
              </div>
            ) : recentResolvedRollbackRequests.length ? (
              <div className="mt-4 rounded-[20px] border border-emerald-200 bg-emerald-50/70 px-4 py-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 text-sm font-medium text-foreground">
                      <CheckCircle2 className="size-4 text-emerald-700" />
                      <span>当前没有打开的回退请求，最近有已解决记录。</span>
                    </div>
                    <div className="mt-1 text-xs leading-5 text-muted-foreground">
                      可以点开查看最近修复链路和对应的讨论项。
                    </div>
                  </div>
                  <Badge variant="outline">resolved {recentResolvedRollbackRequests.length}</Badge>
                </div>
                <div className="mt-3 grid gap-2 lg:grid-cols-2">
                  {recentResolvedRollbackRequests.map((request) => (
                    <button
                      key={`resolved-only-${request.rollback_id}`}
                      className="rounded-2xl border border-white/80 bg-white/85 px-3 py-3 text-left transition hover:border-primary/35 hover:shadow-sm"
                      onClick={() => handleOpenRollbackDetail(request)}
                      type="button"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant="outline">{resolveRollbackSeverityLabel(request.severity)}</Badge>
                        <Badge variant="outline" className="border-emerald-300 bg-emerald-50 text-emerald-700">
                          {resolveRollbackStatusLabel(request.status)}
                        </Badge>
                      </div>
                      <div className="mt-2 text-sm font-medium text-foreground">
                        {resolveRollbackRouteLabel(request, roomTitleByStage, resolveRoomStageLabel)}
                      </div>
                      <div className="mt-1 text-xs leading-5 text-muted-foreground">{request.resolution_note?.trim() || request.reason}</div>
                    </button>
                  ))}
                </div>
              </div>
            ) : null}

            <div className="mt-4 overflow-hidden rounded-[20px] border border-border bg-accent/20">
              <button
                className="flex w-full items-center gap-3 px-4 py-3 text-left transition hover:bg-white/60"
                onClick={() => setChecklistExpanded((value) => !value)}
                type="button"
              >
                <ListTodo className="size-4 shrink-0 text-primary" />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <span>推进清单</span>
                    <Badge variant="outline" className="hidden sm:inline-flex">
                      {stageLabel}
                    </Badge>
                  </div>
                  <div className="mt-1 line-clamp-1 text-xs text-muted-foreground">{checklistSummary}</div>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <Badge variant="outline" className="hidden sm:inline-flex">
                    {checklistStatusText}
                  </Badge>
                  {checklistExpanded ? (
                    <ChevronUp className="size-4 text-muted-foreground" />
                  ) : (
                    <ChevronDown className="size-4 text-muted-foreground" />
                  )}
                </div>
              </button>

              {checklistExpanded ? (
                <div className="border-t border-border px-4 pb-4 pt-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap gap-2">
                      <Badge variant="outline">
                        当前频道 {roomAcceptanceSummary?.is_completed ? "已完成" : `${roomAcceptanceSummary?.open_items ?? 0} 项未完结`}
                      </Badge>
                      <Badge variant="outline">
                        Stage Gate {snapshot.workflow.stage_gate.allowed ? "通过" : "待补齐"}
                      </Badge>
                      <Badge variant="outline">
                        Chapter Gate {snapshot.workflow.chapter_gate.allowed ? "通过" : "未通过"}
                      </Badge>
                      <Badge variant="outline">目标章节 {snapshot.workflow.chapter_gate.target_chapter_number}</Badge>
                    </div>
                    <Button size="sm" variant="outline" onClick={() => openAcceptanceEditor()}>
                      <Plus className="mr-1.5 size-3.5" />
                      新增讨论项
                    </Button>
                  </div>

                  <div className="mt-3 rounded-2xl border border-border bg-white px-3 py-3">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0 flex-1">
                        <div className="text-xs font-medium text-muted-foreground">复核策略</div>
                        <div className="mt-1 text-sm font-medium text-foreground">
                          {reviewPolicy.granularity === "per_room"
                            ? reviewPolicy.trigger === "auto"
                              ? "自动频道复核"
                              : "手动频道复核"
                            : reviewPolicy.trigger === "auto"
                              ? "自动逐项复核"
                              : "手动逐项复核"}
                        </div>
                        <div className="mt-1 text-xs leading-5 text-muted-foreground">
                          {reviewPolicy.granularity === "per_room"
                            ? "频道复核模式下，讨论项可以先收口；当前频道讨论项全部完成后，再由 reviewer 做频道级交接复核。手动模式下可点按钮或 `@复核`；自动模式下会在频道可复核时自动拉 reviewer。"
                            : "逐项复核模式下，讨论项结果先过 reviewer，再继续收口。手动模式下可点按钮或 `@复核`；自动模式下 owner 产出阶段结果后会自动拉 reviewer。"}
                        </div>
                      </div>
                      <Badge variant="outline">{reviewPolicy.granularity === "per_room" ? "频道复核" : "逐项复核"}</Badge>
                    </div>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        variant={reviewPolicy.granularity === "per_item" ? "default" : "outline"}
                        disabled={isUpdatingReviewPolicy}
                        onClick={() => void handleUpdateReviewPolicyGranularity("per_item")}
                      >
                        逐项复核
                      </Button>
                      <Button
                        size="sm"
                        variant={reviewPolicy.granularity === "per_room" ? "default" : "outline"}
                        disabled={isUpdatingReviewPolicy}
                        onClick={() => void handleUpdateReviewPolicyGranularity("per_room")}
                      >
                        频道复核
                      </Button>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        variant={reviewPolicy.trigger === "manual" ? "default" : "outline"}
                        disabled={isUpdatingReviewPolicy}
                        onClick={() => void handleUpdateReviewPolicyTrigger("manual")}
                      >
                        {isUpdatingReviewPolicy && reviewPolicy.trigger !== "manual" ? (
                          <LoaderCircle className="mr-1.5 size-3.5 animate-spin" />
                        ) : null}
                        手动复核
                      </Button>
                      <Button
                        size="sm"
                        variant={reviewPolicy.trigger === "auto" ? "default" : "outline"}
                        disabled={isUpdatingReviewPolicy}
                        onClick={() => void handleUpdateReviewPolicyTrigger("auto")}
                      >
                        {isUpdatingReviewPolicy && reviewPolicy.trigger !== "auto" ? (
                          <LoaderCircle className="mr-1.5 size-3.5 animate-spin" />
                        ) : null}
                        {reviewPolicy.granularity === "per_room" ? "自动频道复核" : "自动逐项复核"}
                      </Button>
                    </div>
                    {reviewPolicy.granularity === "per_room" ? (
                      <div className="mt-3 rounded-2xl border border-border bg-accent/15 px-3 py-3">
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="min-w-0 flex-1">
                            <div className="text-xs font-medium text-muted-foreground">当前频道复核状态</div>
                            <div className="mt-1 text-sm font-medium text-foreground">{currentRoomStageReviewMeta.label}</div>
                            <div className="mt-1 text-xs leading-5 text-muted-foreground">
                              {currentRoomStageReviewMeta.description}
                            </div>
                            {currentRoomStageReview?.review_reason ? (
                              <div className="mt-2 text-xs leading-5 text-muted-foreground">
                                reviewer 说明：{currentRoomStageReview.review_reason}
                              </div>
                            ) : null}
                          </div>
                          <div className="flex flex-wrap gap-2">
                            <Badge variant="outline">
                              {canRequestRoomStageReview(roomAcceptanceSummary) ? "可发起频道复核" : "尚未可复核"}
                            </Badge>
                            {currentRoomStageReview?.review_score != null ? (
                              <Badge variant="outline">评审 {currentRoomStageReview.review_score}</Badge>
                            ) : null}
                          </div>
                        </div>
                        <div className="mt-3 flex flex-wrap gap-2">
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={
                              requestingRoomReviewStage === roomStage || !canRequestRoomStageReview(roomAcceptanceSummary)
                            }
                            onClick={() => void handleRequestRoomStageReview()}
                            title={
                              canRequestRoomStageReview(roomAcceptanceSummary)
                                ? undefined
                                : "先完成当前频道内全部讨论项后才能发起频道复核"
                            }
                          >
                            {requestingRoomReviewStage === roomStage ? (
                              <LoaderCircle className="mr-1.5 size-3.5 animate-spin" />
                            ) : null}
                            {currentRoomStageReview?.review_passed === false ? "重新发起频道复核" : "发起频道复核"}
                          </Button>
                        </div>
                      </div>
                    ) : null}
                  </div>

                  <div className="mt-3 grid gap-2 md:grid-cols-3">
                    {roomAcceptanceStatuses.map(({ room, summary, currentItem }) => (
                      <div
                        key={room.room_id}
                        className={cn(
                          "rounded-2xl border px-3 py-3 text-xs",
                          summary?.is_completed
                            ? "border-emerald-200 bg-emerald-50/70 text-emerald-900"
                            : "border-amber-200 bg-amber-50/80 text-amber-900"
                        )}
                      >
                        <div className="text-[10px] uppercase tracking-[0.14em] opacity-75">
                          {resolveRoomStageLabel(room.stage)}
                        </div>
                        <div className="mt-1 font-medium">{room.title}</div>
                        <div className="mt-1 text-muted-foreground">
                          {summary ? `${summary.completed}/${summary.total} 已完成 · ${summary.open_items} 未完结` : "暂无清单"}
                        </div>
                        <div className="mt-1 line-clamp-1 text-[11px] opacity-80">
                          {currentItem ? `${ACCEPTANCE_STATUS_META[currentItem.status].label}：${currentItem.title}` : summary?.is_completed ? "该频道已收口" : "待补充讨论项"}
                        </div>
                      </div>
                    ))}
                  </div>

                  <ScrollArea className="mt-3 h-[30rem] max-h-[60vh] pr-1">
                    <div className="space-y-3 pb-1">
                      <div className="rounded-2xl border border-border bg-white px-3 py-3">
                        <div className="flex items-center justify-between gap-3">
                          <div className="text-xs font-medium text-muted-foreground">当前讨论</div>
                          {currentAcceptanceItem ? (
                            <Badge
                              variant="outline"
                              className={cn("text-[11px]", ACCEPTANCE_STATUS_META[currentAcceptanceItem.status].badgeClassName)}
                            >
                              {ACCEPTANCE_STATUS_META[currentAcceptanceItem.status].label}
                            </Badge>
                          ) : null}
                        </div>
                        {currentAcceptanceItems.length ? (
                          <div className="mt-2 space-y-2">
                            {currentAcceptanceItems.map((item) => (
                              <div
                                key={item.item_id}
                                className={cn(
                                  "rounded-2xl border px-3 py-3",
getAcceptanceCardClassName(item)
                                )}
                              >
                                <div className="flex flex-wrap items-start justify-between gap-3">
                                  <div className="min-w-0 flex-1">
                                    <button
                                      className="w-full text-left"
                                      onClick={() => handleOpenAcceptanceDetail(item)}
                                      type="button"
                                    >
                                      <div className="flex flex-wrap items-center gap-2">
                                        <div className="font-medium">{item.title}</div>
                                        <Badge variant="outline">{resolveAcceptanceSourceLabel(item.source_type)}</Badge>
                                        {item.system_check ? (
                                          <Badge variant="outline">{item.system_check.category}</Badge>
                                        ) : null}
                                      </div>
                                      {item.supplemental_content.trim() ? (
                                        <div className="mt-1 text-xs leading-5 text-muted-foreground">
                                          {truncateInline(item.supplemental_content, 160)}
                                        </div>
                                      ) : null}
                                      {item.latest_result?.summary ? (
                                        <div className="mt-2 rounded-xl border border-border/70 bg-white/80 px-3 py-2 text-xs leading-5 text-muted-foreground">
                                          结果摘要：{item.latest_result.summary}
                                        </div>
                                      ) : null}
                                    </button>
                                  </div>
                                  <div className="flex flex-wrap gap-2">
                                    <Button size="sm" variant="outline" onClick={() => handleOpenAcceptanceDetail(item)}>
                                      查看详情
                                    </Button>
                                    {reviewPolicy.granularity === "per_item" ? (
                                      <Button
                                        size="sm"
                                        variant="outline"
                                        disabled={requestingReviewItemId === item.item_id || !canRequestAcceptanceReview(item)}
                                        onClick={() => void handleRequestAcceptanceReview(item)}
                                        title={canRequestAcceptanceReview(item) ? undefined : "先产出阶段结果后才能发起复核"}
                                      >
                                        {requestingReviewItemId === item.item_id ? (
                                          <LoaderCircle className="mr-1.5 size-3.5 animate-spin" />
                                        ) : null}
                                        {item.latest_result?.review_passed === false ? "重新复核" : "发起复核"}
                                      </Button>
                                    ) : (
                                      <div className="flex items-center rounded-full border border-border bg-white/80 px-3 py-1 text-[11px] text-muted-foreground">
                                        频道复核模式下，本项会在全部讨论项完成后统一复核
                                      </div>
                                    )}
                                    {item.can_edit ? (
                                      <Button size="sm" variant="outline" onClick={() => openAcceptanceEditor(item)}>
                                        <PencilLine className="mr-1.5 size-3.5" />
                                        编辑
                                      </Button>
                                    ) : null}
                                    {item.can_archive ? (
                                      <Button size="sm" variant="outline" onClick={() => handleArchiveAcceptance(item)}>
                                        <Archive className="mr-1.5 size-3.5" />
                                        归档
                                      </Button>
                                    ) : null}
                                  </div>
                                </div>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div className="mt-2 text-xs leading-5 text-muted-foreground">
                            {roomAcceptanceSummary?.is_completed
                              ? "当前频道的推进清单已经完成。"
                              : "当前还没有进入讨论中的清单项，系统会按顺序选取首个未完成项。"}
                          </div>
                        )}
                      </div>

                      <div className="rounded-2xl border border-border bg-white px-3 py-3">
                        <div className="flex items-center justify-between gap-3">
                          <div className="text-xs font-medium text-muted-foreground">待讨论</div>
                          <div className="text-[11px] text-muted-foreground">支持拖动排序，决定 AI 先讨论哪一项</div>
                        </div>
                        {pendingAcceptanceItems.length ? (
                          <div className="mt-2 space-y-2">
                            {pendingAcceptanceItems.map((item) => (
                              <div
                                key={item.item_id}
                                className={cn(
                                  "rounded-2xl border transition",
                                  acceptanceDropTargetId === item.item_id && draggingAcceptanceItemId !== item.item_id
                                    ? "border-primary/70 ring-2 ring-primary/20"
                                    : "border-transparent"
                                )}
                                draggable
                                onDragEnd={() => {
                                  setDraggingAcceptanceItemId(null);
                                  setAcceptanceDropTargetId(null);
                                }}
                                onDragOver={(event: DragEvent<HTMLDivElement>) => {
                                  event.preventDefault();
                                  if (draggingAcceptanceItemId && draggingAcceptanceItemId !== item.item_id) {
                                    setAcceptanceDropTargetId(item.item_id);
                                  }
                                }}
                                onDragStart={(event: DragEvent<HTMLDivElement>) => {
                                  event.dataTransfer.effectAllowed = "move";
                                  setDraggingAcceptanceItemId(item.item_id);
                                }}
                                onDrop={(event: DragEvent<HTMLDivElement>) => {
                                  event.preventDefault();
                                  void handlePendingItemDrop(item.item_id);
                                }}
                              >
                                <div className={cn("flex items-start gap-3 rounded-2xl border px-3 py-3", ACCEPTANCE_STATUS_META.pending.cardClassName)}>
                                  <span className="mt-0.5 inline-flex rounded-full border border-border px-1.5 py-1 text-muted-foreground" title="拖动调整讨论顺序">
                                    <GripVertical className="size-3.5" />
                                  </span>
                                  <button className="min-w-0 flex-1 text-left" onClick={() => handleOpenAcceptanceDetail(item)} type="button" title={buildAcceptanceHoverSummary(item)}>
                                    <div className="flex flex-wrap items-center gap-2">
                                      <div className="font-medium">{item.title}</div>
                                      <Badge variant="outline">{resolveAcceptanceSourceLabel(item.source_type)}</Badge>
                                    </div>
                                    {item.expected_result.trim() ? (
                                      <div className="mt-1 text-xs leading-5 text-muted-foreground">
                                        期望结果：{truncateInline(item.expected_result, 160)}
                                      </div>
                                    ) : item.supplemental_content.trim() ? (
                                      <div className="mt-1 text-xs leading-5 text-muted-foreground">
                                        {truncateInline(item.supplemental_content, 160)}
                                      </div>
                                    ) : null}
                                  </button>
                                  <div className="flex flex-wrap gap-2">
                                    <Button size="sm" variant="outline" onClick={() => handleOpenAcceptanceDetail(item)}>
                                      详情
                                    </Button>
                                    {item.can_edit ? (
                                      <Button size="sm" variant="outline" onClick={() => openAcceptanceEditor(item)}>
                                        编辑
                                      </Button>
                                    ) : null}
                                    {item.can_archive ? (
                                      <Button size="sm" variant="outline" onClick={() => handleArchiveAcceptance(item)}>
                                        归档
                                      </Button>
                                    ) : null}
                                    {item.can_delete ? (
                                      <Button size="sm" variant="outline" onClick={() => handleDeleteAcceptance(item)}>
                                        <Trash2 className="mr-1.5 size-3.5" />
                                        删除
                                      </Button>
                                    ) : null}
                                  </div>
                                </div>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div className="mt-2 text-xs leading-5 text-muted-foreground">
                            当前频道没有待讨论项。
                          </div>
                        )}
                      </div>

                      <div className="rounded-2xl border border-border bg-white px-3 py-3">
                        <div className="flex items-center justify-between gap-3">
                          <div className="text-xs font-medium text-muted-foreground">已完成</div>
                          <div className="text-[11px] text-muted-foreground">可点击查看结果、评审与来源详情</div>
                        </div>
                        {completedAcceptanceItems.length ? (
                          <div className="mt-2 grid gap-2 md:grid-cols-2">
                            {completedAcceptanceItems.map((item) => (
                              <button
                                key={item.item_id}
                                className={cn(
                                  "rounded-2xl border px-3 py-3 text-left transition",
                                  ACCEPTANCE_STATUS_META.completed.cardClassName
                                )}
                                onClick={() => handleOpenAcceptanceDetail(item)}
                                title={buildAcceptanceHoverSummary(item)}
                                type="button"
                              >
                                <div className="flex items-start justify-between gap-3">
                                  <div className="min-w-0">
                                    <div className="flex flex-wrap items-center gap-2">
                                      <div className="font-medium">{item.title}</div>
                                      <Badge variant="outline">{resolveAcceptanceSourceLabel(item.source_type)}</Badge>
                                    </div>
                                    <div className="mt-1 line-clamp-2 text-xs leading-5 text-muted-foreground">
                                      {buildAcceptanceHoverSummary(item)}
                                    </div>
                                  </div>
                                  <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-emerald-700" />
                                </div>
                                <div className="mt-2 flex flex-wrap gap-2">
                                  {item.latest_result?.review_score !== null && item.latest_result?.review_score !== undefined ? (
                                    <Badge variant="outline">评审 {item.latest_result.review_score}</Badge>
                                  ) : null}
                                  {item.can_edit ? (
                                    <Badge variant="outline">可重开</Badge>
                                  ) : null}
                                </div>
                              </button>
                            ))}
                          </div>
                        ) : (
                          <div className="mt-2 text-xs leading-5 text-muted-foreground">
                            当前还没有已完成的清单项。
                          </div>
                        )}
                      </div>

                      <div className="rounded-2xl border border-border bg-white px-3 py-3">
                        <div className="flex items-center justify-between gap-3">
                          <div className="text-xs font-medium text-muted-foreground">已归档</div>
                          <div className="text-[11px] text-muted-foreground">已隐藏、不再参与自动推进</div>
                        </div>
                        {archivedAcceptanceItems.length ? (
                          <div className="mt-2 space-y-2">
                            {archivedAcceptanceItems.map((item) => (
                              <div
                                key={item.item_id}
                                className={cn(
                                  "flex flex-wrap items-start justify-between gap-3 rounded-2xl border px-3 py-3",
                                  ACCEPTANCE_STATUS_META.archived.cardClassName
                                )}
                              >
                                <button className="min-w-0 flex-1 text-left" onClick={() => handleOpenAcceptanceDetail(item)} type="button">
                                  <div className="font-medium">{item.title}</div>
                                  <div className="mt-1 text-xs leading-5 text-muted-foreground">
                                    {buildAcceptanceHoverSummary(item)}
                                  </div>
                                </button>
                                <div className="flex flex-wrap gap-2">
                                  <Button size="sm" variant="outline" onClick={() => handleRestoreAcceptance(item)}>
                                    <RotateCcw className="mr-1.5 size-3.5" />
                                    恢复
                                  </Button>
                                </div>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div className="mt-2 text-xs leading-5 text-muted-foreground">
                            当前没有归档项。
                          </div>
                        )}
                      </div>

                      {snapshot.workflow.chapter_gate.missing.length ? (
                        <div className="rounded-2xl border border-dashed border-border bg-white px-3 py-3">
                          <div className="text-xs font-medium text-muted-foreground">生成下一章前仍缺少</div>
                          <div className="mt-2 flex flex-wrap gap-2">
                            {snapshot.workflow.chapter_gate.missing.map((item) => (
                              <Badge key={item} variant="outline">
                                {gateItemLabel(item)}
                              </Badge>
                            ))}
                          </div>
                          <div className="mt-2 text-xs leading-5 text-muted-foreground">
                            必须先补齐这些阶段前置，才能继续生成目标章节。
                          </div>
                        </div>
                      ) : null}

                      <div className="rounded-2xl border border-dashed border-border bg-white px-3 py-3">
                        <div className="text-xs font-medium text-muted-foreground">当前频道 Gate 检查</div>
                        {snapshot.workflow.stage_gate.checks.length ? (
                          <div className="mt-2 space-y-2">
                            {snapshot.workflow.stage_gate.checks.map((check) => (
                              <div
                                key={check.key}
                                className={`rounded-2xl border px-3 py-2 text-sm ${
                                  check.passed ? "border-emerald-200 bg-emerald-50/70" : "border-amber-200 bg-amber-50/80"
                                }`}
                              >
                                <div className="flex items-start justify-between gap-3">
                                  <div className="min-w-0">
                                    <div className="flex items-center gap-2 font-medium">
                                      {check.passed ? (
                                        <CheckCircle2 className="size-4 text-emerald-700" />
                                      ) : (
                                        <CircleAlert className="size-4 text-amber-700" />
                                      )}
                                      <span>{check.label}</span>
                                    </div>
                                    <div className="mt-1 text-xs leading-5 text-muted-foreground">{check.reason}</div>
                                  </div>
                                  <Badge variant="outline">{check.category}</Badge>
                                </div>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div className="mt-2 text-xs leading-5 text-muted-foreground">当前频道暂无系统 Gate 细项。</div>
                        )}
                      </div>
                    </div>
                  </ScrollArea>

                  <div className="mt-3 flex flex-wrap gap-2">
                    {checklistActionKeys.map((actionKey) => (
                      <Button key={actionKey} size="sm" variant="outline" onClick={() => handleChecklistAction(actionKey)}>
                        {GATE_ACTION_LABELS[actionKey]}
                      </Button>
                    ))}
                    {canTriggerNextChapter ? (
                      <Button size="sm" variant="outline" onClick={() => handleChecklistAction("generate_next_chapter")}>
                        生成下一章
                      </Button>
                    ) : null}
                  </div>
                </div>
              ) : null}
            </div>
          </div>

            <div className="grid min-h-0 overflow-hidden max-xl:grid-rows-[24rem_auto] xl:flex-1 xl:grid-rows-[minmax(0,1fr)_auto]">
              <div ref={conversationScrollAreaRef} className="h-full min-h-0">
                <ScrollArea className="h-full min-h-0 px-4 py-4">
              {feed.length || autoRunTraceVisible ? (
                <div className="space-y-5 pb-4">
                  {autoRunTraceVisible ? (
                    <div className="rounded-[18px] border border-primary/20 bg-primary/5 px-4 py-3">
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <Badge variant="outline">自动推进记录</Badge>
                        <span className="text-muted-foreground">
                          {autoRunJob?.status === "running" ? "进行中" : "最近流程"}
                        </span>
                      </div>
                        <div className="mt-2 space-y-2">
                        {roomAutoRunSteps.map((step) => {
                          const stepAcceptanceItem = step.acceptance_item_id
                            ? acceptanceItemMap[step.acceptance_item_id]
                            : null;
                          return (
                            <div key={step.step_id} className="rounded-xl border border-border bg-white px-3 py-2">
                              <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
                                <span>
                                  {step.room_stage} → {step.workflow_stage}
                                </span>
                                {stepAcceptanceItem ? (
                                  <Badge variant="outline">{stepAcceptanceItem.title}</Badge>
                                ) : null}
                              </div>
                              <div className="mt-1 text-xs leading-5 text-foreground">
                                指令：{truncateInline(step.instruction, 90)}
                              </div>
                              <div className="mt-1 text-xs leading-5 text-muted-foreground">
                                回复：{truncateInline(step.reply, 140)}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  ) : null}
                  {feed.map((item) => {
                    if (item.type === "message") {
                      const isUser = item.role === "user";
                      const canRegenerate = isUser && Boolean(item.packetId) && regeneratablePacketIds.has(item.packetId);
                      const structuredSummary = !isUser ? buildStructuredMessageSummary(item.content) : null;
                      const messageAcceptanceItem = item.acceptanceItemId ? acceptanceItemMap[item.acceptanceItemId] : null;
                      return (
                        <div key={item.id} className={`group/message flex ${isUser ? "justify-end" : "justify-start"}`}>
                          <div className={`flex max-w-[88%] flex-col gap-2 ${isUser ? "items-end" : "items-start"}`}>
                            <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                              <span>{item.label}</span>
                              <span>{formatDate(item.timestamp)}</span>
                              {messageAcceptanceItem ? (
                                <Badge variant="outline" className="bg-white/80">
                                  {messageAcceptanceItem.title}
                                </Badge>
                              ) : null}
                            </div>
                            <div
                              className={`rounded-[24px] px-5 py-4 text-sm leading-7 ${
                                isUser
                                  ? "bg-primary text-primary-foreground"
                                  : "border border-border bg-message text-foreground"
                              }`}
                            >
                              {structuredSummary ? (
                                <div className="space-y-3">
                                  <div className="rounded-2xl border border-border/70 bg-white/70 px-3 py-2.5">
                                    <div className="text-[11px] font-medium text-foreground">{structuredSummary.title}</div>
                                    <div className="mt-2 flex flex-wrap gap-1.5">
                                      {structuredSummary.highlights.map((entry) => (
                                        <Badge key={entry} variant="outline" className="bg-white/80 text-[11px]">
                                          {entry}
                                        </Badge>
                                      ))}
                                    </div>
                                  </div>
                                  <details className="rounded-2xl border border-dashed border-border bg-accent/25 px-3 py-2">
                                    <summary className="cursor-pointer list-none text-xs text-muted-foreground">
                                      查看详细原始内容
                                    </summary>
                                    <pre className="mt-2 whitespace-pre-wrap break-words text-[11px] leading-5 text-muted-foreground">
                                      {structuredSummary.details}
                                    </pre>
                                  </details>
                                </div>
                              ) : isUser ? (
                                <div className="whitespace-pre-wrap break-words">{item.content}</div>
                              ) : (
                                <ThinkingAwareContent
                                  content={item.content}
                                  collapsedHeightClassName="max-h-[9rem]"
                                  contentClassName="whitespace-pre-wrap break-words"
                                  defaultExpanded
                                />
                              )}
                            </div>
                            {item.packetId ? (
                              <div
                                className={`flex items-center gap-1 px-1 text-muted-foreground opacity-100 transition md:pointer-events-none md:translate-y-1 md:opacity-0 md:group-hover/message:pointer-events-auto md:group-hover/message:translate-y-0 md:group-hover/message:opacity-100 md:group-focus-within/message:pointer-events-auto md:group-focus-within/message:translate-y-0 md:group-focus-within/message:opacity-100 ${
                                  isUser ? "justify-end" : "justify-start"
                                }`}
                              >
                                <Button
                                  type="button"
                                  variant="ghost"
                                  size="icon"
                                  title="引用这条消息"
                                  aria-label="引用这条消息"
                                  className="h-8 w-8 rounded-full border border-border/70 bg-background/90 backdrop-blur hover:bg-accent"
                                  onClick={() => handleQuoteConversationMessage(item.label, item.timestamp, item.content)}
                                >
                                  <MessageSquareQuote className="size-4" />
                                </Button>
                                {canRegenerate ? (
                                  <Button
                                    type="button"
                                    variant="ghost"
                                    size="icon"
                                    title="从这里重新回答"
                                    aria-label="从这里重新回答"
                                    className="h-8 w-8 rounded-full border border-border/70 bg-background/90 backdrop-blur hover:bg-accent"
                                    disabled={isSending || isTruncatingHistory || isRegeneratingReply}
                                    onClick={() => {
                                      handleRequestRegenerate(
                                        item.packetId as string,
                                        item.chainId ?? null,
                                        item.label,
                                        item.timestamp,
                                        item.content
                                      );
                                    }}
                                  >
                                    <RefreshCcw className="size-4" />
                                  </Button>
                                ) : null}
                                <Button
                                  type="button"
                                  variant="ghost"
                                  size="icon"
                                  title="回退到这里"
                                  aria-label="回退到这里"
                                  className="h-8 w-8 rounded-full border border-border/70 bg-background/90 backdrop-blur hover:bg-accent"
                                  disabled={isSending || isTruncatingHistory || isRegeneratingReply}
                                  onClick={() => {
                                    handleRequestRollback(
                                      item.packetId as string,
                                      item.chainId ?? null,
                                      item.label,
                                      item.timestamp,
                                      item.content
                                    );
                                  }}
                                >
                                  <Undo2 className="size-4" />
                                </Button>
                              </div>
                            ) : null}
                          </div>
                        </div>
                      );
                    }

                    if (item.type === "event") {
                      const expanded = ALWAYS_EXPAND_EVENT_KINDS.has(item.kind) || Boolean(expandedEventIds[item.id]);
                      const eventAcceptanceItem = item.acceptanceItemId ? acceptanceItemMap[item.acceptanceItemId] : null;

                      return (
                        <EventCard
                          key={item.id}
                          item={item}
                          acceptanceTitle={eventAcceptanceItem?.title ?? null}
                          expanded={expanded}
                          onToggle={() =>
                            setExpandedEventIds((current) => ({
                              ...current,
                              [item.id]: !current[item.id],
                            }))
                          }
                          compact={item.signal === "low"}
                        />
                      );
                    }

                    return (
                      <div key={item.id} className="flex justify-start">
                        <div className="max-w-[88%] rounded-[24px] border border-dashed border-primary/30 bg-primary/5 px-5 py-4 text-sm leading-7 text-foreground">
                          <div className="mb-2 flex items-center gap-2 text-xs text-muted-foreground">
                            <LoaderCircle className="size-3.5 animate-spin text-primary" />
                            {item.label} 正在整理回复
                          </div>
                          {item.content.trim() ? (
                            <ThinkingAwareContent
                              content={item.content}
                              collapsedHeightClassName="max-h-[9rem]"
                              contentClassName="whitespace-pre-wrap break-words"
                              thinkingLabel="Thinking"
                              defaultExpanded
                            />
                          ) : (
                            <div className="text-xs text-muted-foreground">正在生成内容...</div>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="flex h-full min-h-[340px] flex-col items-center justify-center gap-4 text-center">
                  <MessageSquare className="size-10 text-muted-foreground/40" />
                  <div>
                    <div className="text-lg font-medium">从这个频道开始讨论</div>
                    <p className="mt-2 max-w-2xl text-sm leading-7 text-muted-foreground">
                      这里会像真实协作房间一样展示用户发言、频道主回复、协作者加入、工具调用和阶段推进动作。
                    </p>
                  </div>
                </div>
              )}
                </ScrollArea>
              </div>

            <div className="shrink-0 border-t border-border px-4 py-3">
              <div className="mb-3 flex flex-wrap gap-2">
                {promptSuggestions.map((suggestion) => (
                  <button
                    key={suggestion}
                    className="rounded-full border border-border bg-accent/50 px-3 py-1.5 text-xs text-muted-foreground transition hover:border-primary/35 hover:text-foreground"
                    onClick={() => setMessage(suggestion)}
                    type="button"
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
              <div className="relative rounded-[24px] border border-border bg-input px-4 py-4">
                {currentAcceptanceItem ? (
                  <div className="mb-3 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                    <Badge
                      variant="outline"
                      className={cn("bg-white/80", ACCEPTANCE_STATUS_META[currentAcceptanceItem.status].badgeClassName)}
                    >
                      {ACCEPTANCE_STATUS_META[currentAcceptanceItem.status].label}
                    </Badge>
                    <span>当前会绑定到讨论项「{currentAcceptanceItem.title}」</span>
                  </div>
                ) : null}
                {mentionSuggestionsOpen ? (
                  <div className="absolute inset-x-4 bottom-full z-20 mb-3 rounded-[20px] border border-border bg-white p-2 shadow-lg">
                    <div className="px-2 pb-2 text-[11px] text-muted-foreground">选择当前频道成员或复核员，支持直接使用中文名 `@`</div>
                    <div className="space-y-1">
                      {mentionSuggestions.map((agent, index) => {
                        const isActive = index === activeMentionIndex;
                        const isOwnerAgent = agent.agent_id === currentRoom?.owner_agent_id;
                        return (
                          <button
                            key={agent.agent_id}
                            type="button"
                            onMouseDown={(event) => {
                              event.preventDefault();
                              applyMentionSuggestion(agent);
                            }}
                            className={cn(
                              "flex w-full items-start justify-between gap-3 rounded-2xl px-3 py-2 text-left transition",
                              isActive ? "bg-primary/10 text-foreground" : "hover:bg-accent/60"
                            )}
                          >
                            <div className="min-w-0 flex-1">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="text-sm font-medium">{agent.label}</span>
                                {isOwnerAgent ? <Badge variant="outline">频道主</Badge> : null}
                                <Badge variant="outline">{agent.mentionText}</Badge>
                              </div>
                              <div className="mt-1 text-[11px] leading-5 text-muted-foreground">{agent.description}</div>
                            </div>
                            <div className="shrink-0 text-[11px] text-muted-foreground">{agent.name}</div>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ) : null}
                <Textarea
                  ref={composerRef}
                  rows={3}
                  value={message}
                  onChange={handleComposerChange}
                  onSelect={handleComposerSelectionChange}
                  onClick={handleComposerSelectionChange}
                  onKeyUp={handleComposerSelectionChange}
                  onBlur={() => setDismissedMentionKey(composerMentionKey)}
                  onKeyDown={handleComposerKeyDown}
                  placeholder={`直接对 ${currentRoom?.owner_agent_label ?? "频道主"} 说你的创作需求；输入 @ 可选择当前频道成员或复核员，支持中文名提及。`}
                  className="border-0 bg-transparent p-0 shadow-none focus-visible:ring-0"
                />
                <div className="mt-4 flex items-center justify-between gap-3">
                  <div className="text-xs text-muted-foreground">
                    回车发送，Shift + 回车换行。输入 `@` 可点名当前频道成员或 `@复核`，消息会默认写入当前频道的当前讨论项，并保留独立上下文与链路来源。
                  </div>
                  <Button disabled={isSending || isRegeneratingReply || !message.trim()} onClick={() => handleSend()}>
                    {isSending ? (
                      <>
                        <LoaderCircle className="mr-2 size-4 animate-spin" />
                        发送中
                      </>
                    ) : (
                      <>
                        <Send className="mr-2 size-4" />
                        发送
                      </>
                    )}
                  </Button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <div
        className="hidden cursor-col-resize rounded-full bg-border/60 transition hover:bg-primary/35 xl:block"
        onMouseDown={() => setDragging("right")}
      />

      <aside className="panel-border flex min-h-0 max-xl:min-h-[11rem] max-xl:max-h-[18rem] flex-col overflow-hidden rounded-[20px] bg-white xl:h-full">
        <Tabs
          value={sidebarTab}
          onValueChange={(value) => setSidebarTab(value as SidebarTab)}
          className="flex h-full min-h-0 flex-col overflow-hidden"
        >
          <div className="border-b border-border px-3 py-2.5">
            <div className="mb-2">
              <div className="text-xs font-semibold tracking-[0.14em] text-muted-foreground">频道信息</div>
              <div className="mt-0.5 text-[11px] text-muted-foreground">按需切换查看成员、设定和活动</div>
            </div>
            <TabsList className="grid h-8 w-full grid-cols-4 min-w-0 bg-accent/60">
              <TabsTrigger className="text-[11px]" value="details">频道</TabsTrigger>
              <TabsTrigger className="text-[11px]" value="members">Agent</TabsTrigger>
              <TabsTrigger className="text-[11px]" value="canon">设定</TabsTrigger>
              <TabsTrigger className="text-[11px]" value="activity">活动</TabsTrigger>
            </TabsList>
          </div>
          <TabsContent value="details" className="min-h-0 flex-1 overflow-hidden">
            <ScrollArea className="h-full px-3 py-3">
              <div className="space-y-3">
                <div className="rounded-[16px] border border-border bg-accent/40 p-3">
                  <div className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground">频道主</div>
                  <div className="mt-2 flex items-start gap-2.5">
                    <AgentAvatar
                      label={owner?.label ?? currentRoom?.owner_agent_label ?? "频道主"}
                      onClick={() => owner && handleOpenAgentProfile(owner)}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="text-sm font-medium">{owner?.label ?? currentRoom?.owner_agent_label}</div>
                      <ExpandableText
                        content={owner?.description ?? "负责当前频道的对话推进、任务调度与协作协调。"}
                        collapsedHeightClassName="max-h-[3.5rem]"
                        contentClassName="mt-1 text-[11px] leading-5 text-muted-foreground"
                      />
                    </div>
                  </div>
                </div>

                <div className="rounded-[16px] border border-border bg-white p-3">
                  <div className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground">工作流状态</div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <Badge variant="outline">{snapshot.workflow.stage}</Badge>
                    <Badge variant="outline">已确认 {snapshot.workflow.approved_canon}</Badge>
                    <Badge variant="outline">待确认 {snapshot.workflow.proposed_canon}</Badge>
                  </div>
                  <div className="mt-2 text-xs leading-5 text-muted-foreground">
                    {snapshot.workflow.recommended_action}
                  </div>
                </div>

                <div className="rounded-[16px] border border-border bg-white p-3">
                  <div className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground">回退状态</div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <Badge variant="outline">打开 {rollbackSummary.open_total}</Badge>
                    <Badge variant="outline">硬回退 {rollbackSummary.open_hard}</Badge>
                    <Badge variant="outline">软回退 {rollbackSummary.open_soft}</Badge>
                  </div>
                  <div className="mt-2 text-xs leading-5 text-muted-foreground">{rollbackHeadline}</div>
                  {rollbackSummary.blocking_target_room_stage ? (
                    <div className="mt-2 rounded-xl border border-border/70 bg-accent/20 px-3 py-2 text-[11px] leading-5 text-muted-foreground">
                      当前焦点频道：
                      {roomTitleByStage[rollbackSummary.blocking_target_room_stage] ??
                        resolveRoomStageLabel(rollbackSummary.blocking_target_room_stage)}
                    </div>
                  ) : null}
                </div>

                <div className="rounded-[16px] border border-border bg-white p-3">
                  <div className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground">可快速执行</div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {snapshot.workflow.can_confirm ? (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleSend("我确认这些设定，请继续生成故事大纲。", activeComposerAcceptanceItemId)}
                      >
                        确认设定
                      </Button>
                    ) : null}
                    {snapshot.workflow.can_generate_chapter ? (
                      <Button size="sm" variant="outline" onClick={handleGenerateNextChapter}>
                        下一章
                      </Button>
                    ) : null}
                    <Button size="sm" variant="outline" onClick={() => setAgentDialogOpen(true)}>
                      <Sparkles className="mr-2 size-4" />
                      创建协作者
                    </Button>
                  </div>
                </div>
              </div>
            </ScrollArea>
          </TabsContent>

          <TabsContent value="members" className="min-h-0 flex-1 overflow-hidden">
            <ScrollArea className="h-full px-3 py-3">
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">当前成员</div>
                  <Button size="sm" variant="outline" onClick={() => setAgentDialogOpen(true)}>
                    <Sparkles className="mr-1.5 size-3.5" />
                    新建
                  </Button>
                </div>

                <div className="rounded-[14px] border border-border bg-accent/35 px-3 py-2.5">
                  <div className="flex items-start gap-2">
                    <AgentAvatar
                      label={owner?.label ?? currentRoom?.owner_agent_label ?? "频道主"}
                      onClick={() => owner && handleOpenAgentProfile(owner)}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="text-[10px] text-muted-foreground">频道主</div>
                      <div className="mt-1 text-sm font-medium">{owner?.label ?? currentRoom?.owner_agent_label}</div>
                      <div className="mt-1 line-clamp-2 text-[11px] leading-5 text-muted-foreground">
                        {owner?.description ?? "负责当前频道讨论、节奏推进、协作者协调与写作执行。"}
                      </div>
                    </div>
                  </div>
                </div>

                {collaborators.length ? (
                  collaborators.map((agent) => (
                    <div key={agent.agent_id} className="rounded-[14px] border border-border bg-white px-3 py-2.5">
                      <div className="flex items-start gap-2">
                        <AgentAvatar label={agent.label} onClick={() => handleOpenAgentProfile(agent)} />
                        <div className="min-w-0 flex-1">
                          <div className="text-sm font-medium">{agent.label}</div>
                          <div className="mt-1 line-clamp-2 text-[11px] leading-5 text-muted-foreground">
                            {agent.description}
                          </div>
                        </div>
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="rounded-[14px] border border-dashed border-border p-3 text-xs text-muted-foreground">
                    当前频道还没有额外协作者，频道主会在需要时创建或邀请。
                  </div>
                )}

                <div className="pt-1 text-xs font-semibold tracking-[0.12em] text-muted-foreground">可邀请协作者</div>
                {snapshot.invitable_agents.length ? (
                  snapshot.invitable_agents.map((agent) => (
                    <div key={agent.agent_id} className="rounded-[14px] border border-border bg-accent/35 px-3 py-2.5">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0 flex-1">
                          <div className="flex items-start gap-2">
                            <AgentAvatar label={agent.label} onClick={() => handleOpenAgentProfile(agent)} />
                            <div className="min-w-0">
                              <div className="text-sm font-medium">{agent.label}</div>
                              <div className="mt-1 line-clamp-2 text-[11px] leading-5 text-muted-foreground">
                                {agent.description}
                              </div>
                            </div>
                          </div>
                        </div>
                        <Button size="sm" variant="outline" onClick={() => handleInviteAgent(agent.agent_id)}>
                          <UserPlus className="mr-1.5 size-3.5" />
                          邀请
                        </Button>
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="rounded-[14px] border border-dashed border-border p-3 text-xs text-muted-foreground">
                    暂无额外可邀请协作者。
                  </div>
                )}
              </div>
            </ScrollArea>
          </TabsContent>
          <TabsContent value="canon" className="min-h-0 flex-1 overflow-hidden">
            <ScrollArea className="h-full px-4 py-4">
              <div className="space-y-3">
                <div className="rounded-[20px] border border-border bg-white p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">频道资料概览</div>
                    <div className="flex flex-wrap gap-2">
                      <Badge variant="outline">频道产物 {roomSharedArtifacts.length}</Badge>
                      <Badge variant="outline">公共资料 {visiblePublicMaterials.length}</Badge>
                    </div>
                  </div>
                  <div className="mt-2 text-xs leading-5 text-muted-foreground">
                    这里展示的是当前频道可直接读取的产物和设定池。真正的公共资料会进入顶部“公共资料”页，不会和频道产物混成一层。
                  </div>
                  <div className="mt-3 grid gap-3 md:grid-cols-2">
                    <div className="rounded-[16px] border border-border bg-accent/30 p-3">
                      <div className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground">本频道产物</div>
                      <div className="mt-2 space-y-2">
                        {roomSharedArtifacts.length ? (
                          roomSharedArtifacts.map((artifact) => (
                            <button
                              key={artifact.artifact_id}
                              className="w-full rounded-2xl border border-border bg-white px-3 py-2 text-left transition hover:border-primary/35 hover:shadow-sm"
                              onClick={() => handleOpenArtifactDetail(artifact)}
                              type="button"
                              title={artifact.content}
                            >
                              <div className="flex items-center justify-between gap-2">
                                <div className="min-w-0 text-sm font-medium">{artifact.title}</div>
                                <Badge variant="outline">{artifactDisplayName(artifact.kind)}</Badge>
                              </div>
                              <div className="mt-1 line-clamp-2 text-[11px] leading-5 text-muted-foreground">
                                {truncateInline(artifact.content, 120)}
                              </div>
                            </button>
                          ))
                        ) : (
                          <div className="rounded-2xl border border-dashed border-border px-3 py-4 text-xs text-muted-foreground">
                            当前频道还没有可共享的产物。
                          </div>
                        )}
                      </div>
                    </div>
                    <div className="rounded-[16px] border border-border bg-accent/30 p-3">
                      <div className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground">当前设定池</div>
                      <div className="mt-2 space-y-2">
                        {latestCanonForRoom.length ? (
                          latestCanonForRoom.map((entry) => (
                            <button
                              key={entry.canon_id}
                              className="w-full rounded-2xl border border-border bg-white px-3 py-2 text-left transition hover:border-primary/35 hover:shadow-sm"
                              onClick={() => handleOpenCanonDetail(entry)}
                              type="button"
                              title={entry.content}
                            >
                              <div className="flex items-center justify-between gap-2">
                                <div className="min-w-0 text-sm font-medium">{entry.title}</div>
                                <Badge variant="outline">{entry.status === "approved" ? "已确认" : "待确认"}</Badge>
                              </div>
                              <div className="mt-1 line-clamp-2 text-[11px] leading-5 text-muted-foreground">
                                {truncateInline(entry.content, 120)}
                              </div>
                            </button>
                          ))
                        ) : (
                          <div className="rounded-2xl border border-dashed border-border px-3 py-4 text-xs text-muted-foreground">
                            当前频道还没有设定入库。
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                  {!visiblePublicMaterials.length ? (
                    <div className="mt-3 rounded-[16px] border border-dashed border-border bg-accent/10 px-3 py-3 text-xs leading-5 text-muted-foreground">
                      当前公共资料区为空，但这不代表频道内没有大纲、章节计划或导演笔记；这些频道产物仍会参与当前阶段推进。
                    </div>
                  ) : null}
                </div>

                <div className="text-sm font-medium">当前已确认设定</div>
                {approvedCanon.length ? (
                  approvedCanon.map((entry) => (
                    <div key={entry.canon_id} className="rounded-[22px] border border-border bg-white p-4">
                      <div className="flex items-start justify-between gap-3">
                        <button
                          className="min-w-0 flex-1 text-left"
                          onClick={() => handleOpenCanonDetail(entry, true)}
                          type="button"
                          title={entry.content}
                        >
                          <div className="flex flex-wrap gap-2">
                            <Badge variant="outline">{entry.category}</Badge>
                            <Badge variant="outline">v{entry.version}</Badge>
                          </div>
                          <div className="mt-3 line-clamp-1 font-medium">{entry.title}</div>
                          <div className="mt-2 line-clamp-3 text-xs leading-6 text-muted-foreground">
                            {truncateInline(entry.content, 220)}
                          </div>
                        </button>
                        <Button size="sm" variant="outline" onClick={() => handleCancelCanon(entry.canon_id)}>
                          取消确认
                        </Button>
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="rounded-[22px] border border-dashed border-border p-4 text-sm text-muted-foreground">
                    还没有已确认设定。
                  </div>
                )}
              </div>
            </ScrollArea>
          </TabsContent>

          <TabsContent value="activity" className="min-h-0 flex-1 overflow-hidden">
            <ScrollArea className="h-full px-4 py-4">
              <div className="space-y-3">
                <div className="text-sm font-medium">最近活动</div>
                {activeActivity.length ? (
                  activeActivity
                    .slice(-12)
                    .reverse()
                    .map((item) => {
                      const expanded = ALWAYS_EXPAND_EVENT_KINDS.has(item.kind) || Boolean(expandedEventIds[item.id]);
                      const eventAcceptanceItem = item.acceptance_item_id ? acceptanceItemMap[item.acceptance_item_id] : null;
                      return (
                        <EventCard
                          key={item.id}
                          item={{
                            id: item.id,
                            type: "event",
                            label: item.label,
                            content: item.content,
                            acceptanceItemId: item.acceptance_item_id,
                            timestamp: item.timestamp,
                            kind: item.kind,
                            toolName: item.tool_name,
                            signal: item.signal,
                            structuredContent: item.structured_content,
                          }}
                          acceptanceTitle={eventAcceptanceItem?.title ?? null}
                          expanded={expanded}
                          onToggle={() =>
                            setExpandedEventIds((current) => ({
                              ...current,
                              [item.id]: !current[item.id],
                            }))
                          }
                          compact={item.signal === "low"}
                        />
                      );
                    })
                ) : (
                  <div className="rounded-[22px] border border-dashed border-border p-4 text-sm text-muted-foreground">
                    这个频道还没有新的活动记录。
                  </div>
                )}
              </div>
            </ScrollArea>
          </TabsContent>
        </Tabs>
      </aside>

      <Dialog open={roomDialogOpen} onOpenChange={setRoomDialogOpen}>
        <DialogContent className="max-w-lg bg-white">
          <DialogHeader>
            <DialogTitle>新建频道</DialogTitle>
            <DialogDescription className="sr-only">
              填写频道名称和说明，创建一个新的讨论频道。
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div className="space-y-2">
              <label className="text-sm font-medium">频道名称</label>
              <Input
                value={newRoomTitle}
                onChange={(event) => setNewRoomTitle(event.target.value)}
                placeholder="例如：雁门关重构"
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">频道说明</label>
              <Textarea
                rows={4}
                value={newRoomDescription}
                onChange={(event) => setNewRoomDescription(event.target.value)}
                placeholder="这个频道要讨论什么，负责哪一段任务推进？"
              />
            </div>
            <div className="flex justify-end gap-3">
              <Button variant="outline" onClick={() => setRoomDialogOpen(false)}>
                取消
              </Button>
              <Button onClick={handleCreateRoom} disabled={isMutatingRoom || !newRoomTitle.trim()}>
                {isMutatingRoom ? "创建中..." : "创建频道"}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={agentDialogOpen} onOpenChange={setAgentDialogOpen}>
        <DialogContent className="max-h-[92vh] w-[96vw] overflow-hidden bg-white sm:max-w-[1320px]">
          <DialogHeader>
            <DialogTitle>创建一个新的协作者</DialogTitle>
            <DialogDescription className="sr-only">
              填写显示名称和职责说明，创建新的协作者并可选择自动邀请到当前频道。
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4">
            <div className="space-y-2">
              <label className="text-sm font-medium">显示名称</label>
              <Input
                value={newAgentLabel}
                onChange={(event) => setNewAgentLabel(event.target.value)}
                placeholder="例如：楚汉历史顾问"
              />
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">职责说明</label>
              <Textarea
                rows={4}
                value={newAgentDescription}
                onChange={(event) => setNewAgentDescription(event.target.value)}
                placeholder="说明这个协作者擅长处理什么问题。"
              />
            </div>
            <label className="flex items-center gap-3 rounded-2xl border border-border px-4 py-3 text-sm">
              <input
                checked={autoInviteAgent}
                onChange={(event) => setAutoInviteAgent(event.target.checked)}
                type="checkbox"
              />
              创建后自动邀请到当前频道
            </label>
            <div className="flex justify-end gap-3">
              <Button variant="outline" onClick={() => setAgentDialogOpen(false)}>
                取消
              </Button>
              <Button
                onClick={handleCreateAgent}
                disabled={isMutatingAgent || !newAgentLabel.trim() || !newAgentDescription.trim()}
              >
                {isMutatingAgent ? "创建中..." : "创建协作者"}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog
        open={agentProfileOpen}
        onOpenChange={(open) => {
          setAgentProfileOpen(open);
          if (!open) {
            setSelectedAgent(null);
            setAgentProfileDetailView(DEFAULT_AGENT_PROFILE_DETAIL_VIEW);
            setAgentProfileNavOpen({ ...DEFAULT_AGENT_PROFILE_NAV_OPEN });
          }
        }}
      >
        <DialogContent className="max-h-[92vh] overflow-hidden bg-white sm:max-w-6xl">
          <DialogHeader>
            <DialogTitle>
              <span className="sr-only">Agent 详情</span>
              <span aria-hidden="true">智能体详情</span>
            </DialogTitle>
            <DialogDescription>左侧选择目录或具体条目，右侧查看对应详情。</DialogDescription>
          </DialogHeader>
          {selectedAgent ? (
            <>
              <div className="grid min-h-0 gap-4 lg:grid-cols-[280px_minmax(0,1fr)]">
                <aside className="min-h-0 rounded-[24px] border border-border bg-accent/10">
                  <ScrollArea className="h-[72vh] px-4 py-4">
                    <div className="space-y-4">
                      <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                        <div className="flex items-start gap-3">
                          <Avatar className="size-12 border border-border/70 bg-white shadow-sm">
                            <AvatarFallback className="bg-transparent text-sm font-semibold text-primary">
                              {initials(selectedAgent.label)}
                            </AvatarFallback>
                          </Avatar>
                          <div className="min-w-0">
                            <div className="text-lg font-semibold text-foreground">{selectedAgent.label}</div>
                            <div className="mt-1 text-sm text-muted-foreground">
                              {selectedAgent.name} / {localizeAgentKind(selectedAgent.kind)}
                            </div>
                            <div className="mt-3 flex flex-wrap gap-2">
                              <Badge variant="outline">{localizeAgentSource(selectedAgent.source)}</Badge>
                              <Badge variant="outline">{localizeAgentStatus(selectedAgent.status)}</Badge>
                            </div>
                          </div>
                        </div>
                      </div>

                      <div className="space-y-2">
                        {[
                          ["overview", "概览"],
                          ["prompt", "提示词"],
                          ["base_prompt", "基础 Prompt 复核"],
                          ["prompt_patch", "项目优化补丁"],
                          ["experience", "经验包 / 方法论"],
                          ["optimizer", "独立优化层报告"],
                          ["governance", "协作治理信号"],
                          ["files", "文件访问范围"],
                        ].map(([sectionId, label]) => (
                          <button
                            key={sectionId}
                            type="button"
                            onClick={() =>
                              setAgentProfileDetailView({
                                kind: "section",
                                id: sectionId as AgentProfileDetailSection,
                              })
                            }
                            className={agentNavItemClass(
                              isAgentProfileSectionSelected(sectionId as AgentProfileDetailSection)
                            )}
                          >
                            {label}
                          </button>
                        ))}
                      </div>

                      {[
                        {
                          group: "tools" as const,
                          section: "tools" as const,
                          label: "工具",
                          count: selectedToolPermissions.length,
                          items: selectedToolPermissions.map((tool) => ({
                            key: tool,
                            label: tool,
                            active: isAgentToolSelected(tool),
                            onClick: () => setAgentProfileDetailView({ kind: "tool", id: tool }),
                          })),
                        },
                        {
                          group: "delegations" as const,
                          section: "delegations" as const,
                          label: "委托",
                          count: selectedDelegationPermissions.length,
                          items: selectedDelegationPermissions.map((item) => ({
                            key: item,
                            label: item,
                            active: isAgentDelegationSelected(item),
                            onClick: () => setAgentProfileDetailView({ kind: "delegation", id: item }),
                          })),
                        },
                        {
                          group: "readable" as const,
                          section: "readable" as const,
                          label: "可读资料",
                          count: selectedReadableResources.length,
                          items: selectedReadableResources.map((resource) => ({
                            key: resource.key,
                            label: resource.label,
                            active: isAgentReadableSelected(resource.key),
                            onClick: () => setAgentProfileDetailView({ kind: "readable", id: resource.key }),
                          })),
                        },
                        {
                          group: "writable" as const,
                          section: "writable" as const,
                          label: "可写资料",
                          count: selectedWritableResources.length,
                          items: selectedWritableResources.map((resource) => ({
                            key: resource.key,
                            label: resource.label,
                            active: isAgentWritableSelected(resource.key),
                            onClick: () => setAgentProfileDetailView({ kind: "writable", id: resource.key }),
                          })),
                        },
                      ].map((section) => (
                        <div key={section.group} className="rounded-[22px] border border-border bg-white p-3 shadow-sm">
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => {
                                setAgentProfileDetailView({ kind: "section", id: section.section });
                                setAgentProfileNavOpen((current) => ({ ...current, [section.group]: true }));
                              }}
                              className={`${agentNavItemClass(
                                isAgentProfileSectionSelected(section.section)
                              )} flex items-center justify-between`}
                            >
                              <span>{section.label}</span>
                              <span className="text-xs text-muted-foreground">{section.count}</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => handleToggleAgentProfileNavGroup(section.group)}
                              className="rounded-full border border-border bg-background p-1.5 text-muted-foreground transition hover:border-foreground/25 hover:text-foreground"
                            >
                              {agentProfileNavOpen[section.group] ? (
                                <ChevronDown className="size-4" />
                              ) : (
                                <ChevronRight className="size-4" />
                              )}
                            </button>
                          </div>
                          {agentProfileNavOpen[section.group] ? (
                            <div className="mt-3 space-y-2">
                              {section.items.length ? (
                                section.items.map((item) => (
                                  <button
                                    key={item.key}
                                    type="button"
                                    onClick={item.onClick}
                                    className={agentNavItemClass(item.active, true)}
                                  >
                                    {item.label}
                                  </button>
                                ))
                              ) : (
                                <div className="rounded-[16px] border border-dashed border-border px-3 py-3 text-xs leading-5 text-muted-foreground">
                                  该分组下暂无条目。
                                </div>
                              )}
                            </div>
                          ) : null}
                        </div>
                      ))}
                    </div>
                  </ScrollArea>
                </aside>

                <section className="min-h-0 rounded-[24px] border border-border bg-background">
                  <ScrollArea className="h-[72vh] px-5 py-5">{renderAgentProfileDetailContent()}</ScrollArea>
                </section>
              </div>

              {false ? (
                <div className="max-h-[82vh] space-y-4 overflow-auto pr-1">
              <div className="flex items-start gap-4 rounded-[24px] border border-border bg-gradient-to-br from-white via-white to-accent/30 p-5">
                <Avatar className="size-16 border border-border/70 bg-white shadow-sm">
                  <AvatarFallback className="bg-transparent text-base font-semibold text-primary">
                    {initials(selectedAgent.label)}
                  </AvatarFallback>
                </Avatar>
                <div className="min-w-0 flex-1">
                  <div className="text-2xl font-semibold tracking-tight">{selectedAgent.label}</div>
                  <div className="mt-1 max-w-4xl text-sm leading-6 text-muted-foreground">{selectedAgent.description}</div>
                  <div className="mt-4 flex flex-wrap gap-2">
                    <Badge variant="outline">{selectedAgent.kind}</Badge>
                    <Badge variant="outline">{selectedAgent.source}</Badge>
                    <Badge variant="outline">{selectedAgent.name}</Badge>
                    <Badge variant="outline">{selectedAgent.status}</Badge>
                  </div>
                </div>
              </div>

              <div className="grid gap-4 xl:grid-cols-[1.25fr_0.95fr]">
                <div className="space-y-4">
                  <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                    <div className="flex items-center justify-between gap-3">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">系统提示词</div>
                      <Badge variant="outline">完整可复制</Badge>
                    </div>
                    <div className="mt-3 max-h-[38vh] overflow-auto whitespace-pre-wrap break-words rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                      {selectedAgent.effective_system_prompt?.trim() || selectedAgent.system_prompt?.trim() || "暂无提示词。"}
                    </div>
                  </div>

                  <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">基础 Prompt 复核层</div>
                      <div className="flex flex-wrap gap-2">
                        {selectedAgentBasePrompt.source ? (
                          <Badge variant="outline">{selectedAgentBasePrompt.source}</Badge>
                        ) : null}
                        {selectedAgentBasePrompt.updatedAt ? (
                          <Badge variant="outline">{formatDate(selectedAgentBasePrompt.updatedAt)}</Badge>
                        ) : null}
                      </div>
                    </div>
                    {selectedAgentBasePromptReviews.length ? (
                      <div className="mt-3 space-y-3 rounded-2xl border border-border bg-accent/15 p-3">
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <div>
                            <div className="text-sm font-medium text-foreground">待审核提案</div>
                            <div className="mt-1 text-xs leading-5 text-muted-foreground">
                              optimizer 认为这类问题已经上升到基础 Prompt 层，但真正落地仍需要 curator 人工审核。
                            </div>
                          </div>
                          <Badge variant="outline">{selectedAgentBasePromptReviews.length} 条</Badge>
                        </div>
                        {selectedAgentBasePromptReviews.map((review) => {
                          const selectedLines =
                            basePromptReviewSelections[review.proposal_id] ??
                            review.selected_prompt_lines ??
                            review.suggested_prompt_lines ??
                            [];
                          const isPending = review.status === "pending_review";
                          const displayedLines =
                            review.status === "applied"
                              ? review.applied_prompt_lines ?? []
                              : review.status === "rejected"
                                ? review.selected_prompt_lines ?? []
                                : selectedLines;
                          return (
                            <div key={review.proposal_id} className="rounded-2xl border border-border bg-white p-3">
                              <div className="flex flex-wrap gap-2">
                                <Badge variant="outline">{BASE_PROMPT_REVIEW_STATUS_LABELS[review.status]}</Badge>
                                {review.optimizer_source ? <Badge variant="outline">{review.optimizer_source}</Badge> : null}
                                {review.updated_at ? <Badge variant="outline">{formatDate(review.updated_at)}</Badge> : null}
                              </div>
                              <div className="mt-2 text-sm leading-6 text-foreground">{review.summary}</div>
                              {review.reason ? (
                                <div className="mt-2 text-xs leading-5 text-muted-foreground">{review.reason}</div>
                              ) : null}
                              {review.source_family_labels?.length ? (
                                <div className="mt-2 flex flex-wrap gap-2">
                                  {review.source_family_labels.map((label) => (
                                    <Badge key={label} variant="outline">
                                      {label}
                                    </Badge>
                                  ))}
                                </div>
                              ) : null}
                              {review.recommendation_summaries?.length ? (
                                <div className="mt-2 space-y-1 text-xs leading-5 text-muted-foreground">
                                  {review.recommendation_summaries.map((summary) => (
                                    <div key={summary}>- {summary}</div>
                                  ))}
                                </div>
                              ) : null}
                              {isPending && review.suggested_prompt_lines?.length ? (
                                <div className="mt-3 grid gap-2">
                                  {review.suggested_prompt_lines.map((line) => {
                                    const isSelected = selectedLines.includes(line);
                                    return (
                                      <button
                                        key={`${review.proposal_id}-${line}`}
                                        type="button"
                                        aria-pressed={isSelected}
                                        onClick={() => handleToggleBasePromptReviewLine(review.proposal_id, line)}
                                        className={cn(
                                          "rounded-2xl border px-3 py-3 text-left text-sm leading-6 transition",
                                          isSelected
                                            ? "border-primary bg-primary/5 shadow-sm"
                                            : "border-border bg-accent/10 hover:border-primary/35"
                                        )}
                                      >
                                        <div className="flex items-start justify-between gap-3">
                                          <div className="min-w-0 text-foreground">{line}</div>
                                          <Badge variant="outline">{isSelected ? "已选" : "可选"}</Badge>
                                        </div>
                                      </button>
                                    );
                                  })}
                                </div>
                              ) : displayedLines.length ? (
                                <div className="mt-3 space-y-2">
                                  {displayedLines.map((line) => (
                                    <div
                                      key={`${review.proposal_id}-${line}`}
                                      className="rounded-2xl border border-border bg-accent/15 px-3 py-3 text-sm leading-6 text-foreground"
                                    >
                                      {line}
                                    </div>
                                  ))}
                                </div>
                              ) : null}
                              {isPending ? (
                                <div className="mt-3 flex flex-wrap gap-2">
                                  <Button
                                    type="button"
                                    variant="outline"
                                    className="h-8 rounded-full px-3 text-xs"
                                    disabled={reviewingBasePromptProposalId === review.proposal_id}
                                    onClick={() => {
                                      void handleReviewBasePromptProposal(review, "reject");
                                    }}
                                  >
                                    驳回提案
                                  </Button>
                                  <Button
                                    type="button"
                                    className="h-8 rounded-full px-3 text-xs"
                                    disabled={
                                      reviewingBasePromptProposalId === review.proposal_id || selectedLines.length === 0
                                    }
                                    onClick={() => {
                                      void handleReviewBasePromptProposal(review, "apply");
                                    }}
                                  >
                                    {reviewingBasePromptProposalId === review.proposal_id ? "处理中..." : "审核并应用"}
                                  </Button>
                                </div>
                              ) : null}
                              {review.review_note ? (
                                <div className="mt-2 text-xs leading-5 text-muted-foreground">{review.review_note}</div>
                              ) : null}
                            </div>
                          );
                        })}
                      </div>
                    ) : null}
                    <div className="mt-3 max-h-[20vh] overflow-auto whitespace-pre-wrap break-words rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                      {selectedAgentBasePrompt.text?.trim() ||
                        "当前还没有人工应用的基础 Prompt 补充。这层适合沉淀稳定的角色级规则，但仍保持人工审核。"}
                    </div>
                  </div>

                  <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">项目优化补丁</div>
                      <div className="flex flex-wrap gap-2">
                        {selectedAgentPromptPatch.source ? (
                          <Badge variant="outline">{selectedAgentPromptPatch.source}</Badge>
                        ) : null}
                        {selectedAgentPromptPatch.updatedAt ? (
                          <Badge variant="outline">{formatDate(selectedAgentPromptPatch.updatedAt)}</Badge>
                        ) : null}
                      </div>
                    </div>
                    <div className="mt-3 max-h-[20vh] overflow-auto whitespace-pre-wrap break-words rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                      {selectedAgentPromptPatch.text?.trim() || "当前还没有记录项目级优化补丁。"}
                    </div>
                  </div>

                  <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">经验包 / 方法论</div>
                      <div className="flex flex-wrap gap-2">
                        {selectedAgentExperience.source ? (
                          <Badge variant="outline">{selectedAgentExperience.source}</Badge>
                        ) : null}
                        {selectedAgentExperience.updatedAt ? (
                          <Badge variant="outline">{formatDate(selectedAgentExperience.updatedAt)}</Badge>
                        ) : null}
                      </div>
                    </div>
                    {selectedAgentExperienceReviews.length ? (
                      <div className="mt-3 space-y-3 rounded-2xl border border-border bg-accent/15 p-3">
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <div>
                            <div className="text-sm font-medium text-foreground">待审核提案</div>
                            <div className="mt-1 text-xs leading-5 text-muted-foreground">
                              optimizer 已经把这类问题提升为经验包层提案。这里是 curator 的审核与应用入口。
                            </div>
                          </div>
                          <Badge variant="outline">{selectedAgentExperienceReviews.length} 条</Badge>
                        </div>
                        {selectedAgentExperienceReviews.map((review) => {
                          const selectedNames =
                            experienceReviewSelections[review.proposal_id] ??
                            review.selected_pack_names ??
                            review.suggested_pack_names ??
                            [];
                          const isPending = review.status === "pending_review";
                          const displayedNames =
                            review.status === "applied"
                              ? review.applied_pack_names ?? []
                              : review.status === "rejected"
                                ? review.selected_pack_names ?? []
                                : selectedNames;
                          return (
                            <div key={review.proposal_id} className="rounded-2xl border border-border bg-white p-3">
                              <div className="flex flex-wrap gap-2">
                                <Badge variant="outline">
                                  {EXPERIENCE_PACK_REVIEW_STATUS_LABELS[review.status]}
                                </Badge>
                                {review.optimizer_source ? <Badge variant="outline">{review.optimizer_source}</Badge> : null}
                                {review.updated_at ? <Badge variant="outline">{formatDate(review.updated_at)}</Badge> : null}
                              </div>
                              <div className="mt-2 text-sm leading-6 text-foreground">{review.summary}</div>
                              {review.reason ? (
                                <div className="mt-2 text-xs leading-5 text-muted-foreground">{review.reason}</div>
                              ) : null}
                              {review.source_family_labels?.length ? (
                                <div className="mt-2 flex flex-wrap gap-2">
                                  {review.source_family_labels.map((label) => (
                                    <Badge key={label} variant="outline">
                                      {label}
                                    </Badge>
                                  ))}
                                </div>
                              ) : null}
                              {review.recommendation_summaries?.length ? (
                                <div className="mt-2 space-y-1 text-xs leading-5 text-muted-foreground">
                                  {review.recommendation_summaries.map((summary) => (
                                    <div key={summary}>- {summary}</div>
                                  ))}
                                </div>
                              ) : null}
                              {review.suggested_pack_names?.length ? (
                                <div className="mt-3 flex flex-wrap gap-2">
                                  {review.suggested_pack_names.map((name) => (
                                    <Badge key={name} variant="outline">
                                      建议：{availableExperiencePackByName[name]?.title ?? name}
                                    </Badge>
                                  ))}
                                </div>
                              ) : null}
                              {isPending ? (
                                <>
                                  {isExperiencePackLoading ? (
                                    <div className="mt-3 rounded-2xl border border-border bg-accent/15 px-4 py-3 text-sm leading-6 text-muted-foreground">
                                      正在加载可选经验包...
                                    </div>
                                  ) : availableExperiencePacks.length ? (
                                    <div className="mt-3 grid gap-2 md:grid-cols-2">
                                      {availableExperiencePacks.map((pack) => {
                                        const isSelected = selectedNames.includes(pack.name);
                                        return (
                                          <button
                                            key={`${review.proposal_id}-${pack.name}`}
                                            type="button"
                                            aria-pressed={isSelected}
                                            onClick={() => handleToggleExperienceReviewPack(review.proposal_id, pack.name)}
                                            className={cn(
                                              "rounded-2xl border px-3 py-3 text-left transition",
                                              isSelected
                                                ? "border-primary bg-primary/5 shadow-sm"
                                                : "border-border bg-accent/10 hover:border-primary/35"
                                            )}
                                          >
                                            <div className="flex items-start justify-between gap-2">
                                              <div className="min-w-0">
                                                <div className="text-sm font-medium text-foreground">{pack.title}</div>
                                                <div className="mt-1 text-[11px] leading-5 text-muted-foreground">
                                                  {pack.name}
                                                </div>
                                              </div>
                                              <Badge variant="outline">{isSelected ? "已选" : "可选"}</Badge>
                                            </div>
                                          </button>
                                        );
                                      })}
                                    </div>
                                  ) : null}
                                  <div className="mt-3 flex flex-wrap gap-2">
                                    <Button
                                      type="button"
                                      variant="outline"
                                      className="h-8 rounded-full px-3 text-xs"
                                      disabled={reviewingExperienceProposalId === review.proposal_id}
                                      onClick={() => {
                                        void handleReviewExperienceProposal(review, "reject");
                                      }}
                                    >
                                      驳回提案
                                    </Button>
                                    <Button
                                      type="button"
                                      className="h-8 rounded-full px-3 text-xs"
                                      disabled={
                                        reviewingExperienceProposalId === review.proposal_id ||
                                        selectedNames.length === 0
                                      }
                                      onClick={() => {
                                        void handleReviewExperienceProposal(review, "apply");
                                      }}
                                    >
                                      {reviewingExperienceProposalId === review.proposal_id ? "处理中..." : "审核并应用"}
                                    </Button>
                                  </div>
                                </>
                              ) : displayedNames.length ? (
                                <div className="mt-3 flex flex-wrap gap-2">
                                  {displayedNames.map((name) => (
                                    <Badge key={`${review.proposal_id}-${name}`} variant="outline">
                                      {availableExperiencePackByName[name]?.title ?? name}
                                    </Badge>
                                  ))}
                                </div>
                              ) : null}
                              {review.review_note ? (
                                <div className="mt-2 text-xs leading-5 text-muted-foreground">{review.review_note}</div>
                              ) : null}
                            </div>
                          );
                        })}
                      </div>
                    ) : null}
                    <div className="mt-3 rounded-2xl border border-dashed border-border bg-white p-3">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                          <div className="text-sm font-medium text-foreground">人工挂载</div>
                          <div className="mt-1 text-xs leading-5 text-muted-foreground">
                            选择需要启用的经验包。保存时会覆盖当前挂载集合，便于后续人工策展和治理。
                          </div>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          {hasPendingExperiencePackChanges ? <Badge variant="outline">未保存选择</Badge> : null}
                          <Button
                            type="button"
                            variant="outline"
                            className="h-8 rounded-full px-3 text-xs"
                            disabled={!selectedExperiencePackNames.length || isExperiencePackSaving}
                            onClick={() => setSelectedExperiencePackNames([])}
                          >
                            清空
                          </Button>
                          <Button
                            type="button"
                            className="h-8 rounded-full px-3 text-xs"
                            disabled={
                              isExperiencePackLoading ||
                              isExperiencePackSaving ||
                              !selectedAgent ||
                              !hasPendingExperiencePackChanges
                            }
                            onClick={() => {
                              void handleSaveExperiencePacks();
                            }}
                          >
                            {isExperiencePackSaving ? "保存中..." : "保存到 Agent"}
                          </Button>
                        </div>
                      </div>
                      {isExperiencePackLoading ? (
                        <div className="mt-3 rounded-2xl border border-border bg-accent/15 px-4 py-3 text-sm leading-6 text-muted-foreground">
                          正在加载可用经验包...
                        </div>
                      ) : experiencePackLoadError ? (
                        <div className="mt-3 rounded-2xl border border-destructive/20 bg-destructive/5 px-4 py-3 text-sm leading-6 text-destructive">
                          {experiencePackLoadError}
                        </div>
                      ) : availableExperiencePacks.length ? (
                        <div className="mt-3 grid gap-2 md:grid-cols-2">
                          {availableExperiencePacks.map((pack) => {
                            const isSelected = selectedExperiencePackNames.includes(pack.name);
                            return (
                              <button
                                key={pack.name}
                                type="button"
                                aria-pressed={isSelected}
                                onClick={() => handleToggleExperiencePack(pack.name)}
                                className={cn(
                                  "rounded-2xl border px-3 py-3 text-left transition",
                                  isSelected
                                    ? "border-primary bg-primary/5 shadow-sm"
                                    : "border-border bg-accent/10 hover:border-primary/35"
                                )}
                              >
                                <div className="flex items-start justify-between gap-2">
                                  <div className="min-w-0">
                                    <div className="text-sm font-medium text-foreground">{pack.title}</div>
                                    <div className="mt-1 text-[11px] leading-5 text-muted-foreground">{pack.name}</div>
                                  </div>
                                  <div className="flex shrink-0 flex-wrap justify-end gap-1.5">
                                    <Badge variant="outline">{isSelected ? "已启用" : "可启用"}</Badge>
                                    {pack.source ? <Badge variant="outline">{pack.source}</Badge> : null}
                                  </div>
                                </div>
                                {pack.description ? (
                                  <div className="mt-2 text-xs leading-5 text-muted-foreground">{pack.description}</div>
                                ) : null}
                              </button>
                            );
                          })}
                        </div>
                      ) : (
                        <div className="mt-3 rounded-2xl border border-border bg-accent/15 px-4 py-3 text-sm leading-6 text-muted-foreground">
                          当前运行时还没有可用经验包。
                        </div>
                      )}
                    </div>
                    {selectedAgentExperience.packs.length ? (
                      <div className="mt-3 space-y-3">
                        <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">当前生效内容</div>
                        {selectedAgentExperience.packs.map((pack) => (
                          <div key={pack.name} className="rounded-2xl border border-border bg-accent/15 p-3">
                            <div className="flex flex-wrap gap-2">
                              <Badge variant="outline">{pack.title}</Badge>
                              <Badge variant="outline">{pack.name}</Badge>
                              {pack.source ? <Badge variant="outline">{pack.source}</Badge> : null}
                            </div>
                            {pack.description ? (
                              <div className="mt-2 text-sm leading-6 text-muted-foreground">{pack.description}</div>
                            ) : null}
                            {pack.content?.trim() ? (
                              <div className="mt-2 max-h-[18vh] overflow-auto whitespace-pre-wrap break-words rounded-2xl border border-border bg-white p-3 text-sm leading-6 text-foreground">
                                {pack.content}
                              </div>
                            ) : null}
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="mt-4 rounded-2xl border border-border bg-accent/15 px-4 py-3 text-sm leading-6 text-muted-foreground">
                        当前还没有启用经验包。后续这层适合承载可复用的方法论、checklist 和 few-shot 经验。
                      </div>
                    )}
                  </div>

                  <div className="grid gap-4 md:grid-cols-2">
                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">可访问资料</div>
                      <div className="mt-3 space-y-2 text-sm leading-6 text-muted-foreground">
                        {selectedAgentPermissions.readable_resources.map((item) =>
                          renderPermissionResourceCard(item, "read")
                        )}
                      </div>
                    </div>

                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">写入范围</div>
                      <div className="mt-3 space-y-2 text-sm leading-6 text-muted-foreground">
                        {selectedAgentPermissions.writable_resources.map((item) =>
                          renderPermissionResourceCard(item, "write")
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">资料详情</div>
                        <div className="mt-1 text-sm text-muted-foreground">
                          点击上面的资源卡，可以查看当前项目里这类资料的最新内容和可跳转入口。
                        </div>
                      </div>
                      {selectedAgentPermissions.permission_note ? (
                        <Badge variant="outline" className="max-w-[360px] whitespace-normal text-left leading-5">
                          {selectedAgentPermissions.permission_note}
                        </Badge>
                      ) : null}
                    </div>
                    <div className="mt-4">{renderAgentResourceDetail()}</div>
                  </div>
                </div>

                <div className="space-y-4">
                  <div className="rounded-[22px] border border-border bg-white p-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">独立优化层报告</div>
                      <div className="flex flex-wrap gap-2">
                        {selectedAgentOptimizer.source ? <Badge variant="outline">{selectedAgentOptimizer.source}</Badge> : null}
                        {selectedAgentOptimizer.updatedAt ? (
                          <Badge variant="outline">{formatDate(selectedAgentOptimizer.updatedAt)}</Badge>
                        ) : null}
                      </div>
                    </div>
                    {selectedAgentOptimizer.report ? (
                      <div className="mt-3 space-y-3">
                        <div className="flex flex-wrap gap-2">
                          {selectedAgentOptimizer.report.optimizer_type ? (
                            <Badge variant="outline">{selectedAgentOptimizer.report.optimizer_type}</Badge>
                          ) : null}
                          {typeof selectedAgentOptimizer.report.low_score_summary?.low_score_count === "number" ? (
                            <Badge variant="outline">
                              低分评估 {selectedAgentOptimizer.report.low_score_summary.low_score_count}
                            </Badge>
                          ) : null}
                          {typeof selectedAgentOptimizer.report.low_score_summary?.repeated_family_count === "number" ? (
                            <Badge variant="outline">
                              重复问题族 {selectedAgentOptimizer.report.low_score_summary.repeated_family_count}
                            </Badge>
                          ) : null}
                          {selectedAgentOptimizer.report.prompt_patch_status ? (
                            <Badge variant="outline">Patch {selectedAgentOptimizer.report.prompt_patch_status}</Badge>
                          ) : null}
                          {typeof selectedAgentOptimizer.report.input_summary?.current_prompt_chars === "number" ? (
                            <Badge variant="outline">
                              Prompt {selectedAgentOptimizer.report.input_summary.current_prompt_chars} chars
                            </Badge>
                          ) : null}
                        </div>

                        {selectedAgentOptimizer.report.hold_reason ? (
                          <div className="rounded-2xl border border-border bg-accent/15 px-4 py-3 text-sm leading-6 text-muted-foreground">
                            {selectedAgentOptimizer.report.hold_reason}
                          </div>
                        ) : null}

                        <div className="space-y-2 rounded-2xl border border-border bg-accent/15 p-3">
                          <div className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted-foreground">
                            建议改动层级
                          </div>
                          {selectedAgentOptimizerLayerProposals.length ? (
                            <div className="space-y-2">
                              {selectedAgentOptimizerLayerProposals.map((proposal, index) => (
                                <div
                                  key={`${proposal.layer}-${index}`}
                                  className="rounded-2xl border border-border bg-white px-3 py-3"
                                >
                                  <div className="flex flex-wrap gap-2">
                                    <Badge variant="outline">
                                      {OPTIMIZER_LAYER_LABELS[proposal.layer] ?? proposal.layer}
                                    </Badge>
                                    {proposal.status ? (
                                      <Badge variant="outline">
                                        {OPTIMIZER_LAYER_STATUS_LABELS[proposal.status] ?? proposal.status}
                                      </Badge>
                                    ) : null}
                                    {proposal.mode ? (
                                      <Badge variant="outline">
                                        {OPTIMIZER_LAYER_MODE_LABELS[proposal.mode] ?? proposal.mode}
                                      </Badge>
                                    ) : null}
                                    {proposal.applied_at ? (
                                      <Badge variant="outline">{formatDate(proposal.applied_at)}</Badge>
                                    ) : null}
                                  </div>
                                  <div className="mt-2 text-sm leading-6 text-foreground">{proposal.summary}</div>
                                  {proposal.reason ? (
                                    <div className="mt-2 text-xs leading-5 text-muted-foreground">{proposal.reason}</div>
                                  ) : null}
                                  {proposal.hold_reason ? (
                                    <div className="mt-2 text-xs leading-5 text-muted-foreground">
                                      {proposal.hold_reason}
                                    </div>
                                  ) : null}
                                  {proposal.source_family_labels?.length ? (
                                    <div className="mt-2 flex flex-wrap gap-2">
                                      {proposal.source_family_labels.map((label) => (
                                        <Badge key={label} variant="outline">
                                          {label}
                                        </Badge>
                                      ))}
                                    </div>
                                  ) : null}
                                  {proposal.recommendation_summaries?.length ? (
                                    <div className="mt-2 space-y-1 text-xs leading-5 text-muted-foreground">
                                      {proposal.recommendation_summaries.map((summary) => (
                                        <div key={summary}>- {summary}</div>
                                      ))}
                                    </div>
                                  ) : null}
                                </div>
                              ))}
                            </div>
                          ) : (
                            <span className="text-xs text-muted-foreground">当前还没有明确的层级路由建议。</span>
                          )}
                        </div>

                        {([
                          ["agent", selectedAgentOptimizerAgentItems],
                          ["code", selectedAgentOptimizerCodeItems],
                          ["human", selectedAgentOptimizerHumanItems],
                        ] as const).map(([target, items]) => (
                          <div key={target} className="space-y-2 rounded-2xl border border-border bg-accent/15 p-3">
                            <div className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted-foreground">
                              {OPTIMIZER_TARGET_LABELS[target]}
                            </div>
                            {items.length ? (
                              <div className="space-y-2">
                                {items.map((item, index) => (
                                  <div key={`${target}-${index}`} className="rounded-2xl border border-border bg-white px-3 py-3">
                                    <div className="flex flex-wrap gap-2">
                                      <Badge variant="outline">{item.priority}</Badge>
                                      {item.family_label ? <Badge variant="outline">{item.family_label}</Badge> : null}
                                      {typeof item.repeat_count === "number" ? (
                                        <Badge variant="outline">重复 {item.repeat_count}</Badge>
                                      ) : null}
                                    </div>
                                    <div className="mt-2 text-sm leading-6 text-foreground">{item.summary}</div>
                                    {item.rationale ? (
                                      <div className="mt-2 text-xs leading-5 text-muted-foreground">{item.rationale}</div>
                                    ) : null}
                                  </div>
                                ))}
                              </div>
                            ) : (
                              <span className="text-xs text-muted-foreground">当前还没有该路由的优化建议。</span>
                            )}
                          </div>
                        ))}

                        <div className="space-y-2 rounded-2xl border border-border bg-accent/15 p-3">
                          <div className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted-foreground">
                            重复低分问题族
                          </div>
                          {selectedAgentOptimizerIssueFamilies.length ? (
                            <div className="space-y-2">
                              {selectedAgentOptimizerIssueFamilies.map((family) => (
                                <div key={family.family} className="rounded-2xl border border-border bg-white px-3 py-3">
                                  <div className="flex flex-wrap gap-2">
                                    <Badge variant="outline">{family.label}</Badge>
                                    <Badge variant="outline">重复 {family.repeat_count}</Badge>
                                    {typeof family.average_score === "number" ? (
                                      <Badge variant="outline">均分 {family.average_score}</Badge>
                                    ) : null}
                                    {family.severity ? <Badge variant="outline">{family.severity}</Badge> : null}
                                  </div>
                                  {family.evidence?.length ? (
                                    <div className="mt-2 space-y-2">
                                      {family.evidence.map((entry) => (
                                        <div
                                          key={entry.evaluation_id}
                                          className="rounded-2xl border border-border bg-accent/20 px-3 py-2 text-xs leading-5 text-muted-foreground"
                                        >
                                          <div>score {entry.score}</div>
                                          {entry.weaknesses_excerpt ? <div>{entry.weaknesses_excerpt}</div> : null}
                                          {entry.recommendations_excerpt ? <div>{entry.recommendations_excerpt}</div> : null}
                                        </div>
                                      ))}
                                    </div>
                                  ) : null}
                                </div>
                              ))}
                            </div>
                          ) : (
                            <span className="text-xs text-muted-foreground">当前还没有达到晋升阈值的重复低分问题。</span>
                          )}
                        </div>
                      </div>
                    ) : (
                      <div className="mt-3 rounded-2xl border border-border bg-accent/15 px-4 py-3 text-sm leading-6 text-muted-foreground">
                        当前还没有记录这位 Agent 的独立优化层报告。
                      </div>
                    )}
                  </div>

                  <div className="rounded-[22px] border border-border bg-white p-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">协作治理信号</div>
                      <div className="flex flex-wrap gap-2">
                        {selectedAgentGovernanceSignals?.source ? (
                          <Badge variant="outline">{selectedAgentGovernanceSignals.source}</Badge>
                        ) : null}
                        {selectedAgentGovernanceUpdatedAt ? (
                          <Badge variant="outline">{formatDate(selectedAgentGovernanceUpdatedAt)}</Badge>
                        ) : null}
                      </div>
                    </div>
                    {selectedAgentGovernanceSignals ? (
                      <div className="mt-3 space-y-3">
                        <div className="flex flex-wrap gap-2">
                          {selectedAgentGovernanceSignals.target_room_stages?.length ? (
                            selectedAgentGovernanceSignals.target_room_stages.map((stage) => (
                              <Badge key={stage} variant="outline">
                                {stageNames[stage] ?? stage}
                              </Badge>
                            ))
                          ) : (
                            <span className="text-xs text-muted-foreground">当前还没有绑定的治理频道信号。</span>
                          )}
                        </div>
                        <div className="space-y-2 rounded-2xl border border-border bg-accent/15 p-3">
                          <div className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted-foreground">
                            协作动作
                          </div>
                          <div className="flex flex-wrap gap-2">
                            {selectedAgentGovernanceToolEntries.length ? (
                              selectedAgentGovernanceToolEntries.map(([tool, count]) => (
                                <Badge key={tool} variant="outline">
                                  {(GOVERNANCE_TOOL_LABELS[tool] ?? tool) + ` ${count}`}
                                </Badge>
                              ))
                            ) : (
                              <span className="text-xs text-muted-foreground">当前还没有采到显式协作动作。</span>
                            )}
                          </div>
                        </div>
                        <div className="space-y-2 rounded-2xl border border-border bg-accent/15 p-3">
                          <div className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted-foreground">
                            风险结果
                          </div>
                          <div className="flex flex-wrap gap-2">
                            {selectedAgentGovernanceOutcomeEntries.length ? (
                              selectedAgentGovernanceOutcomeEntries.map(([key, count]) => (
                                <Badge key={key} variant="outline">
                                  {(GOVERNANCE_OUTCOME_LABELS[key] ?? key) + ` ${count}`}
                                </Badge>
                              ))
                            ) : (
                              <span className="text-xs text-muted-foreground">当前还没有采到负向治理结果。</span>
                            )}
                          </div>
                        </div>
                        <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
                          {typeof selectedAgentGovernanceSignals.packet_scan_count === "number" ? (
                            <Badge variant="outline">扫描包 {selectedAgentGovernanceSignals.packet_scan_count}</Badge>
                          ) : null}
                          {typeof selectedAgentGovernanceSignals.relevant_packet_count === "number" ? (
                            <Badge variant="outline">相关包 {selectedAgentGovernanceSignals.relevant_packet_count}</Badge>
                          ) : null}
                        </div>
                      </div>
                    ) : (
                      <div className="mt-3 rounded-2xl border border-border bg-accent/15 px-4 py-3 text-sm leading-6 text-muted-foreground">
                        当前还没有记录这位 Agent 的协作治理信号。
                      </div>
                    )}
                  </div>

                  <div className="rounded-[22px] border border-border bg-white p-4">
                    <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">可调用工具</div>
                    <div className="mt-3 flex flex-wrap gap-2">
                      {selectedAgentPermissions.tool_permissions.length ? (
                        selectedAgentPermissions.tool_permissions.map((tool) => (
                          <HoverHintBadge
                            key={tool}
                            label={tool}
                            description={describeToolPermission(tool)}
                            className="bg-accent/20 px-3 py-1 text-xs"
                          />
                        ))
                      ) : (
                        <span className="text-xs text-muted-foreground">暂无显式工具权限</span>
                      )}
                    </div>
                  </div>

                  <div className="rounded-[22px] border border-border bg-white p-4">
                    <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">可协作对象</div>
                    <div className="mt-3 flex flex-wrap gap-2">
                      {selectedAgentPermissions.delegation_permissions.length ? (
                        selectedAgentPermissions.delegation_permissions.map((item) => (
                          <HoverHintBadge
                            key={item}
                            label={item}
                            description={describeDelegationPermission(item)}
                            className="bg-accent/20 px-3 py-1 text-xs"
                          />
                        ))
                      ) : (
                        <span className="text-xs text-muted-foreground">暂无明确委托权限</span>
                      )}
                    </div>
                  </div>

                  <div className="rounded-[22px] border border-border bg-white p-4">
                    <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">文件访问说明</div>
                    <div className="mt-3 space-y-2 text-sm leading-6 text-muted-foreground">
                      {selectedAgentPermissions.file_access_scope.map((item) => (
                        <div key={item} className="rounded-2xl border border-border bg-accent/20 px-3 py-2">
                          {item}
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </div>
              ) : null}
            </>
          ) : null}
        </DialogContent>
      </Dialog>

      <Dialog
        open={acceptanceEditorOpen}
        onOpenChange={(open) => {
          setAcceptanceEditorOpen(open);
          if (!open) {
            setAcceptanceEditor(null);
          }
        }}
      >
        <DialogContent className="max-h-[92vh] w-[94vw] overflow-hidden bg-white sm:max-w-[880px]">
          <DialogHeader>
            <DialogTitle>{acceptanceEditor?.mode === "edit" ? "编辑讨论项" : "新增讨论项"}</DialogTitle>
            <DialogDescription className="sr-only">
              创建或编辑当前频道的讨论项、讨论方向和验收标准。
            </DialogDescription>
          </DialogHeader>
          {acceptanceEditor ? (
            <div className="max-h-[78vh] space-y-4 overflow-auto pr-1">
              <div className="rounded-[20px] border border-border bg-accent/25 px-4 py-3 text-sm text-muted-foreground">
                当前频道：{snapshot.rooms.find((room) => room.stage === acceptanceEditor.roomStage)?.title ?? resolveRoomStageLabel(acceptanceEditor.roomStage)}
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">讨论项标题</label>
                <Input
                  value={acceptanceEditor.title}
                  onChange={(event) => updateAcceptanceEditorField("title", event.target.value)}
                  placeholder="例如：第一卷的冲突主线需要稳定落地"
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">补充内容</label>
                <Textarea
                  rows={4}
                  value={acceptanceEditor.supplementalContent}
                  onChange={(event) => updateAcceptanceEditorField("supplementalContent", event.target.value)}
                  placeholder="补充背景、上下文或限制条件。"
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">期望结果</label>
                <Textarea
                  rows={4}
                  value={acceptanceEditor.expectedResult}
                  onChange={(event) => updateAcceptanceEditorField("expectedResult", event.target.value)}
                  placeholder="希望最终写出什么结果，验收后应该留下什么产物。"
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">讨论方向</label>
                <Textarea
                  rows={4}
                  value={acceptanceEditor.discussionDirection}
                  onChange={(event) => updateAcceptanceEditorField("discussionDirection", event.target.value)}
                  placeholder="告诉 AI 讨论时应该优先关注什么、从什么角度推进。"
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">验收标准</label>
                <Textarea
                  rows={6}
                  value={acceptanceEditor.criteriaText}
                  onChange={(event) => updateAcceptanceEditorField("criteriaText", event.target.value)}
                  placeholder={"每行一条验收标准\n例如：必须明确主角的阶段目标\n例如：至少给出两个可执行冲突节点"}
                />
              </div>
              <div className="flex justify-end gap-3">
                <Button variant="outline" onClick={closeAcceptanceEditor}>
                  取消
                </Button>
                <Button onClick={handleSubmitAcceptanceEditor} disabled={isMutatingAcceptance || !acceptanceEditor.title.trim()}>
                  {isMutatingAcceptance ? "保存中..." : acceptanceEditor.mode === "edit" ? "保存修改" : "创建讨论项"}
                </Button>
              </div>
            </div>
          ) : null}
        </DialogContent>
      </Dialog>

      <Dialog
        open={detailDialogOpen}
        onOpenChange={(open) => {
          setDetailDialogOpen(open);
          if (!open) {
            setSelectedDetail(null);
          }
        }}
      >
        <DialogContent className="max-h-[90vh] w-[94vw] overflow-hidden bg-white sm:max-w-[1120px]">
          <DialogHeader>
            <DialogTitle>
              {selectedDetail?.kind === "artifact"
                ? "产物详情"
                : selectedDetail?.kind === "canon"
                  ? "设定详情"
                  : selectedDetail?.kind === "rollback"
                    ? "回退详情"
                    : "推进清单详情"}
            </DialogTitle>
            <DialogDescription className="sr-only">
              查看当前选中产物、设定、回退请求或推进清单项的详细信息和可用操作。
            </DialogDescription>
          </DialogHeader>
          {selectedDetail ? (
            selectedDetail.kind === "acceptance" ? (
              <div className="max-h-[80vh] space-y-4 overflow-auto pr-1">
                <div className="rounded-[24px] border border-border bg-accent/25 p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">
                        {selectedDetail.roomTitle}
                      </div>
                      <div className="mt-2 text-2xl font-semibold tracking-tight">{selectedDetail.item.title}</div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Badge
                        variant="outline"
                        className={cn(
                          "text-[11px]",
                          ACCEPTANCE_STATUS_META[selectedDetail.item.status].badgeClassName
                        )}
                      >
                        {ACCEPTANCE_STATUS_META[selectedDetail.item.status].label}
                      </Badge>
                      <Badge variant="outline">
                        {resolveAcceptanceSourceLabel(selectedDetail.item.source_type)}
                      </Badge>
                    </div>
                  </div>
                  <div className="mt-4 flex flex-wrap gap-2">
                    <Button size="sm" variant="outline" onClick={() => handleJumpToAcceptanceDiscussion(selectedDetail.item)}>
                      <ArrowUpRight className="mr-1.5 size-3.5" />
                      跳回讨论区
                    </Button>
                    {reviewPolicy.granularity === "per_item" ? (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={
                          requestingReviewItemId === selectedDetail.item.item_id ||
                          !canRequestAcceptanceReview(selectedDetail.item)
                        }
                        onClick={() => void handleRequestAcceptanceReview(selectedDetail.item)}
                        title={
                          canRequestAcceptanceReview(selectedDetail.item)
                            ? undefined
                            : "先产出阶段结果后才能发起复核"
                        }
                      >
                        {requestingReviewItemId === selectedDetail.item.item_id ? (
                          <LoaderCircle className="mr-1.5 size-3.5 animate-spin" />
                        ) : null}
                        {selectedDetail.item.latest_result?.review_passed === false ? "重新复核" : "发起复核"}
                      </Button>
                    ) : (
                      <div className="flex items-center rounded-full border border-border bg-accent/15 px-3 py-1 text-[11px] text-muted-foreground">
                        当前是频道复核模式，本项会跟随频道统一复核
                      </div>
                    )}
                    {selectedDetail.item.can_edit && selectedDetail.item.status !== "archived" ? (
                      <Button size="sm" variant="outline" onClick={() => openAcceptanceEditor(selectedDetail.item)}>
                        <PencilLine className="mr-1.5 size-3.5" />
                        编辑
                      </Button>
                    ) : null}
                    {selectedDetail.item.can_edit && selectedDetail.item.status === "completed" ? (
                      <Button size="sm" variant="outline" onClick={() => handleReopenAcceptance(selectedDetail.item)}>
                        <RotateCcw className="mr-1.5 size-3.5" />
                        重开讨论项
                      </Button>
                    ) : null}
                    {selectedDetail.item.can_archive && selectedDetail.item.status !== "archived" ? (
                      <Button size="sm" variant="outline" onClick={() => handleArchiveAcceptance(selectedDetail.item)}>
                        <Archive className="mr-1.5 size-3.5" />
                        归档
                      </Button>
                    ) : null}
                    {selectedDetail.item.status === "archived" ? (
                      <Button size="sm" variant="outline" onClick={() => handleRestoreAcceptance(selectedDetail.item)}>
                        <RotateCcw className="mr-1.5 size-3.5" />
                        恢复
                      </Button>
                    ) : null}
                    {selectedDetail.item.can_delete ? (
                      <Button size="sm" variant="outline" onClick={() => handleDeleteAcceptance(selectedDetail.item)}>
                        <Trash2 className="mr-1.5 size-3.5" />
                        删除
                      </Button>
                    ) : null}
                  </div>
                </div>

                <div className="grid gap-4 xl:grid-cols-[1.08fr_0.92fr]">
                  <div className="space-y-4">
                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">原始要求</div>
                      <div className="mt-3 whitespace-pre-wrap break-words rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                        {selectedDetail.item.title}
                      </div>
                    </div>

                    <div className="grid gap-4 md:grid-cols-2">
                      <div className="rounded-[22px] border border-border bg-white p-4">
                        <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">补充内容</div>
                        <div className="mt-3 whitespace-pre-wrap break-words rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                          {selectedDetail.item.supplemental_content.trim() || "暂无"}
                        </div>
                      </div>

                      <div className="rounded-[22px] border border-border bg-white p-4">
                        <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">期望结果</div>
                        <div className="mt-3 whitespace-pre-wrap break-words rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                          {selectedDetail.item.expected_result.trim() || "暂无"}
                        </div>
                      </div>
                    </div>

                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">讨论方向</div>
                      <div className="mt-3 whitespace-pre-wrap break-words rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                        {selectedDetail.item.discussion_direction.trim() || "暂无"}
                      </div>
                    </div>

                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">验收标准</div>
                      <div className="mt-3 space-y-2">
                        {formatAcceptanceCriteria(selectedDetail.item.acceptance_criteria).length ? (
                          formatAcceptanceCriteria(selectedDetail.item.acceptance_criteria).map((entry) => (
                            <div key={entry} className="rounded-2xl border border-border bg-accent/15 px-3 py-2 text-sm leading-6 text-foreground">
                              {entry}
                            </div>
                          ))
                        ) : (
                          <div className="rounded-2xl border border-border bg-accent/15 px-3 py-2 text-sm leading-6 text-muted-foreground">
                            暂无明确验收标准。
                          </div>
                        )}
                      </div>
                    </div>

                    {selectedDetail.item.system_check ? (
                      <div className="rounded-[22px] border border-border bg-white p-4">
                        <div className="flex flex-wrap items-center gap-2">
                          <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">系统 Gate 映射</div>
                          <Badge variant="outline">{selectedDetail.item.system_check.category}</Badge>
                        </div>
                        <div className="mt-3 grid gap-3 md:grid-cols-3">
                          <div className="rounded-2xl border border-border bg-accent/15 p-3">
                            <div className="text-[11px] text-muted-foreground">reason</div>
                            <div className="mt-1 whitespace-pre-wrap break-words text-sm leading-6 text-foreground">
                              {stringifyDetailValue(selectedDetail.item.system_check.reason)}
                            </div>
                          </div>
                          <div className="rounded-2xl border border-border bg-accent/15 p-3">
                            <div className="text-[11px] text-muted-foreground">expected</div>
                            <div className="mt-1 whitespace-pre-wrap break-words text-sm leading-6 text-foreground">
                              {stringifyDetailValue(selectedDetail.item.system_check.expected)}
                            </div>
                          </div>
                          <div className="rounded-2xl border border-border bg-accent/15 p-3">
                            <div className="text-[11px] text-muted-foreground">actual</div>
                            <div className="mt-1 whitespace-pre-wrap break-words text-sm leading-6 text-foreground">
                              {stringifyDetailValue(selectedDetail.item.system_check.actual)}
                            </div>
                          </div>
                        </div>
                      </div>
                    ) : null}
                  </div>

                  <div className="space-y-4">
                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">最终结果摘要</div>
                      <div className="mt-3 whitespace-pre-wrap break-words rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                        {selectedDetail.item.latest_result?.summary?.trim() || "当前还没有最终结果摘要。"}
                      </div>
                    </div>

                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">完整结果</div>
                      <div className="mt-3 rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                        {selectedDetail.item.latest_result?.content?.trim() ? (
                          <ExpandableText
                            content={selectedDetail.item.latest_result.content}
                            collapsedHeightClassName="max-h-[20rem]"
                            contentClassName="whitespace-pre-wrap break-words"
                          />
                        ) : (
                          "当前还没有结构化结果。"
                        )}
                      </div>
                    </div>

                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">评审结果</div>
                      <div className="mt-3 space-y-3">
                        <div className="flex flex-wrap gap-2">
                          {selectedDetail.item.latest_result?.review_score !== null &&
                          selectedDetail.item.latest_result?.review_score !== undefined ? (
                            <Badge variant="outline">评分 {selectedDetail.item.latest_result.review_score}</Badge>
                          ) : (
                            <Badge variant="outline">暂无评分</Badge>
                          )}
                          {selectedDetail.item.latest_result?.review_passed === true ? (
                            <Badge variant="outline" className="border-emerald-300 bg-emerald-50 text-emerald-700">
                              已通过
                            </Badge>
                          ) : selectedDetail.item.latest_result?.review_passed === false ? (
                            <Badge variant="outline" className="border-amber-300 bg-amber-50 text-amber-700">
                              未通过
                            </Badge>
                          ) : (
                            <Badge variant="outline">待复核</Badge>
                          )}
                        </div>
                        <div className="rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                          {selectedDetail.item.latest_result?.review_reason?.trim() || "暂无 reviewer 说明。"}
                        </div>
                        <div>
                          <div className="text-[11px] text-muted-foreground">评审缺口</div>
                          <div className="mt-2 space-y-2">
                            {(selectedDetail.item.latest_result?.review_gaps ?? []).length ? (
                              (selectedDetail.item.latest_result?.review_gaps ?? []).map((gap, index) => (
                                <div
                                  key={`${selectedDetail.item.item_id}-gap-${index}`}
                                  className="rounded-2xl border border-border bg-accent/15 px-3 py-2 text-sm leading-6 text-foreground"
                                >
                                  {stringifyDetailValue(gap)}
                                </div>
                              ))
                            ) : (
                              <div className="rounded-2xl border border-border bg-accent/15 px-3 py-2 text-sm leading-6 text-muted-foreground">
                                当前没有记录评审缺口。
                              </div>
                            )}
                          </div>
                        </div>
                      </div>
                    </div>

                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">关联跳转</div>
                      <div className="mt-3 flex flex-wrap gap-2">
                        {selectedAcceptanceArtifact ? (
                          <Button size="sm" variant="outline" onClick={() => handleOpenArtifactDetail(selectedAcceptanceArtifact)}>
                            打开关联产物
                          </Button>
                        ) : null}
                        {selectedAcceptanceCanon ? (
                          <Button size="sm" variant="outline" onClick={() => handleOpenCanonDetail(selectedAcceptanceCanon)}>
                            打开关联设定
                          </Button>
                        ) : null}
                        {selectedAcceptanceChapter ? (
                          <Badge variant="outline">
                            关联章节 第 {selectedAcceptanceChapter.chapter_number} 章 · {selectedAcceptanceChapter.title}
                          </Badge>
                        ) : null}
                        {!selectedAcceptanceArtifact && !selectedAcceptanceCanon && !selectedAcceptanceChapter ? (
                          <div className="text-sm text-muted-foreground">当前结果还没有关联到设定、产物或章节。</div>
                        ) : null}
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            ) : selectedDetail.kind === "rollback" ? (
              <div className="max-h-[80vh] space-y-4 overflow-auto pr-1">
                <div className="rounded-[24px] border border-border bg-accent/25 p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">
                        {resolveRollbackRouteLabel(selectedDetail.request, roomTitleByStage, resolveRoomStageLabel)}
                      </div>
                      <div className="mt-2 text-2xl font-semibold tracking-tight">
                        {resolveRollbackRelationLabel(selectedDetail.request, roomStage)}
                      </div>
                      <div className="mt-3 text-sm leading-7 text-muted-foreground">{selectedDetail.request.reason}</div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Badge variant="outline">{resolveRollbackSeverityLabel(selectedDetail.request.severity)}</Badge>
                      <Badge variant="outline">{resolveRollbackStatusLabel(selectedDetail.request.status)}</Badge>
                    </div>
                  </div>
                  <div className="mt-4 flex flex-wrap gap-2">
                    <Button size="sm" variant="outline" onClick={() => void handleJumpToRoomStage(selectedDetail.request.target_room_stage)}>
                      <ArrowUpRight className="mr-1.5 size-3.5" />
                      跳到修补频道
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => void handleJumpToRoomStage(selectedDetail.request.source_room_stage)}>
                      <ArrowUpRight className="mr-1.5 size-3.5" />
                      回到发起频道
                    </Button>
                    {selectedDetail.request.source_acceptance_item_id ? (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleOpenAcceptanceDetailById(selectedDetail.request.source_acceptance_item_id)}
                      >
                        查看来源讨论项
                      </Button>
                    ) : null}
                    {selectedDetail.request.target_acceptance_item_id ? (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleOpenAcceptanceDetailById(selectedDetail.request.target_acceptance_item_id)}
                      >
                        查看修补讨论项
                      </Button>
                    ) : null}
                  </div>
                </div>

                <div className="grid gap-4 xl:grid-cols-[1.02fr_0.98fr]">
                  <div className="space-y-4">
                    <div className="grid gap-4 md:grid-cols-2">
                      <div className="rounded-[22px] border border-border bg-white p-4">
                        <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">发起频道</div>
                        <div className="mt-3 rounded-2xl border border-border bg-accent/15 p-4">
                          <div className="text-sm font-medium text-foreground">
                            {roomTitleByStage[selectedDetail.request.source_room_stage] ??
                              resolveRoomStageLabel(selectedDetail.request.source_room_stage)}
                          </div>
                          <div className="mt-2 text-xs leading-5 text-muted-foreground">
                            这个频道发现了问题，并把修补请求打回上游。
                          </div>
                          <div className="mt-3">
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => void handleJumpToRoomStage(selectedDetail.request.source_room_stage)}
                            >
                              前往发起频道
                            </Button>
                          </div>
                        </div>
                      </div>

                      <div className="rounded-[22px] border border-border bg-white p-4">
                        <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">修补频道</div>
                        <div className="mt-3 rounded-2xl border border-border bg-accent/15 p-4">
                          <div className="text-sm font-medium text-foreground">
                            {roomTitleByStage[selectedDetail.request.target_room_stage] ??
                              resolveRoomStageLabel(selectedDetail.request.target_room_stage)}
                          </div>
                          <div className="mt-2 text-xs leading-5 text-muted-foreground">
                            这个频道需要补齐内容，处理完成后下游才能继续顺畅推进。
                          </div>
                          <div className="mt-3">
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => void handleJumpToRoomStage(selectedDetail.request.target_room_stage)}
                            >
                              前往修补频道
                            </Button>
                          </div>
                        </div>
                      </div>
                    </div>

                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">问题说明</div>
                      <div className="mt-3 rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                        <ExpandableText
                          content={selectedDetail.request.reason}
                          collapsedHeightClassName="max-h-[16rem]"
                          contentClassName="whitespace-pre-wrap break-words"
                        />
                      </div>
                    </div>

                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">期望修补结果</div>
                      <div className="mt-3 rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                        <ExpandableText
                          content={selectedDetail.request.expected_fix.trim() || "暂无明确修补要求。"}
                          collapsedHeightClassName="max-h-[16rem]"
                          contentClassName="whitespace-pre-wrap break-words"
                        />
                      </div>
                    </div>

                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">处理结果说明</div>
                      <div className="mt-3 rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                        <ExpandableText
                          content={selectedDetail.request.resolution_note?.trim() || "当前还没有填写处理结果说明。"}
                          collapsedHeightClassName="max-h-[14rem]"
                          contentClassName="whitespace-pre-wrap break-words"
                        />
                      </div>
                    </div>
                  </div>

                  <div className="space-y-4">
                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">时间线</div>
                      <div className="mt-3 grid gap-3 md:grid-cols-3">
                        <div className="rounded-2xl border border-border bg-accent/15 p-3">
                          <div className="text-[11px] text-muted-foreground">创建时间</div>
                          <div className="mt-1 text-sm leading-6 text-foreground">
                            {formatDate(selectedDetail.request.created_at)}
                          </div>
                        </div>
                        <div className="rounded-2xl border border-border bg-accent/15 p-3">
                          <div className="text-[11px] text-muted-foreground">最近更新</div>
                          <div className="mt-1 text-sm leading-6 text-foreground">
                            {formatDate(selectedDetail.request.updated_at)}
                          </div>
                        </div>
                        <div className="rounded-2xl border border-border bg-accent/15 p-3">
                          <div className="text-[11px] text-muted-foreground">解决时间</div>
                          <div className="mt-1 text-sm leading-6 text-foreground">
                            {selectedDetail.request.resolved_at ? formatDate(selectedDetail.request.resolved_at) : "尚未解决"}
                          </div>
                        </div>
                      </div>
                    </div>

                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">关联讨论项</div>
                      <div className="mt-3 space-y-3">
                        <div className="rounded-2xl border border-border bg-accent/15 p-4">
                          <div className="flex flex-wrap items-start justify-between gap-3">
                            <div className="min-w-0">
                              <div className="text-[11px] text-muted-foreground">来源讨论项</div>
                              <div className="mt-1 text-sm leading-6 text-foreground">
                                {selectedRollbackSourceAcceptance?.title ??
                                  (selectedDetail.request.source_acceptance_item_id
                                    ? `讨论项 ${selectedDetail.request.source_acceptance_item_id}`
                                    : "暂无关联来源讨论项")}
                              </div>
                            </div>
                            <div className="flex flex-wrap gap-2">
                              {selectedDetail.request.source_acceptance_item_id ? (
                                <>
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() => handleOpenAcceptanceDetailById(selectedDetail.request.source_acceptance_item_id)}
                                  >
                                    查看详情
                                  </Button>
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() => void handleJumpToAcceptanceById(selectedDetail.request.source_acceptance_item_id)}
                                  >
                                    跳到讨论
                                  </Button>
                                </>
                              ) : null}
                            </div>
                          </div>
                        </div>

                        <div className="rounded-2xl border border-border bg-accent/15 p-4">
                          <div className="flex flex-wrap items-start justify-between gap-3">
                            <div className="min-w-0">
                              <div className="text-[11px] text-muted-foreground">修补讨论项</div>
                              <div className="mt-1 text-sm leading-6 text-foreground">
                                {selectedRollbackTargetAcceptance?.title ??
                                  (selectedDetail.request.target_acceptance_item_id
                                    ? `讨论项 ${selectedDetail.request.target_acceptance_item_id}`
                                    : "暂无关联修补讨论项")}
                              </div>
                            </div>
                            <div className="flex flex-wrap gap-2">
                              {selectedDetail.request.target_acceptance_item_id ? (
                                <>
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() => handleOpenAcceptanceDetailById(selectedDetail.request.target_acceptance_item_id)}
                                  >
                                    查看详情
                                  </Button>
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    onClick={() => void handleJumpToAcceptanceById(selectedDetail.request.target_acceptance_item_id)}
                                  >
                                    跳到讨论
                                  </Button>
                                </>
                              ) : null}
                            </div>
                          </div>
                        </div>
                      </div>
                    </div>

                    <div className="rounded-[22px] border border-border bg-white p-4">
                      <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">链路信息</div>
                      <div className="mt-3 grid gap-3 md:grid-cols-2">
                        <div className="rounded-2xl border border-border bg-accent/15 p-3">
                          <div className="text-[11px] text-muted-foreground">source_chain_id</div>
                          <div className="mt-1 break-all text-sm leading-6 text-foreground">
                            {selectedDetail.request.source_chain_id ?? "暂无"}
                          </div>
                        </div>
                        <div className="rounded-2xl border border-border bg-accent/15 p-3">
                          <div className="text-[11px] text-muted-foreground">source_packet_id</div>
                          <div className="mt-1 break-all text-sm leading-6 text-foreground">
                            {selectedDetail.request.source_packet_id ?? "暂无"}
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div className="max-h-[80vh] space-y-4 overflow-auto pr-1">
                <div className="rounded-[24px] border border-border bg-accent/25 p-5">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">
                        {selectedDetail.subtitle}
                      </div>
                      <div className="mt-2 text-2xl font-semibold tracking-tight">{selectedDetail.title}</div>
                    </div>
                    <Badge variant="outline">{selectedDetail.status}</Badge>
                  </div>
                  {selectedDetail.kind === "canon" ? (
                    <div className="mt-4 flex flex-wrap gap-2">
                      <Badge variant="outline">{selectedDetail.category}</Badge>
                      <Badge variant="outline">v{selectedDetail.version}</Badge>
                    </div>
                  ) : null}
                </div>

                <div className="rounded-[22px] border border-border bg-white p-4">
                  <div className="flex items-center justify-between gap-3">
                    <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">完整内容</div>
                    {selectedDetail.kind === "canon" && selectedDetail.canCancel ? (
                      <Button size="sm" variant="outline" onClick={() => handleCancelCanon(selectedDetail.canonId)}>
                        取消确认
                      </Button>
                    ) : null}
                  </div>
                  <div className="mt-3 whitespace-pre-wrap break-words rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                    {selectedDetail.content}
                  </div>
                </div>
              </div>
            )
          ) : null}
        </DialogContent>
      </Dialog>

      <AlertDialog
        open={Boolean(pendingRegenerateTarget)}
        onOpenChange={(open) => {
          if (!open && !isRegeneratingReply) {
            setPendingRegenerateTarget(null);
          }
        }}
      >
        <AlertDialogContent className="border-border bg-white sm:max-w-[520px]">
          <AlertDialogHeader className="space-y-3 text-left">
            <AlertDialogTitle className="text-xl font-semibold">确认从这条用户消息重新回答？</AlertDialogTitle>
            <AlertDialogDescription className="text-sm leading-7 text-muted-foreground">
              这会删除这条用户消息之后的内容，并基于这条用户消息重新生成后续回答。
            </AlertDialogDescription>
          </AlertDialogHeader>
          <div className="rounded-[22px] border border-border bg-accent/18 p-4">
            <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">目标用户消息</div>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              <span className="font-medium text-foreground">{pendingRegenerateTarget?.label ?? "当前消息"}</span>
              <span>{pendingRegenerateTarget ? formatDate(pendingRegenerateTarget.timestamp) : ""}</span>
            </div>
            <div className="mt-3 line-clamp-4 whitespace-pre-wrap break-words text-sm leading-6 text-foreground">
              {pendingRegenerateTarget?.content ?? ""}
            </div>
          </div>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={isRegeneratingReply}>取消</AlertDialogCancel>
            <AlertDialogAction
              className="bg-foreground text-background hover:bg-foreground/90"
              onClick={(event) => {
                event.preventDefault();
                void handleRegenerateConversation();
              }}
              disabled={isRegeneratingReply}
            >
              {isRegeneratingReply ? <LoaderCircle className="size-4 animate-spin" /> : <RefreshCcw className="size-4" />}
              确认重新回答
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <AlertDialog
        open={Boolean(pendingRollbackTarget)}
        onOpenChange={(open) => {
          if (!open && !isTruncatingHistory) {
            setPendingRollbackTarget(null);
            setRollbackInclusive(false);
          }
        }}
      >
        <AlertDialogContent className="border-border bg-white sm:max-w-[520px]">
          <AlertDialogHeader className="space-y-3 text-left">
            <AlertDialogTitle className="text-xl font-semibold">确认回退这段对话？</AlertDialogTitle>
            <AlertDialogDescription className="text-sm leading-7 text-muted-foreground">
              {rollbackInclusive
                ? "这会删除当前选中的这条消息，以及它后面的聊天内容。"
                : "这会保留当前选中的这条消息，只删除它后面的聊天内容。"}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <div className="rounded-[22px] border border-border bg-accent/18 p-4">
            <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">回退锚点</div>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              <span className="font-medium text-foreground">{pendingRollbackTarget?.label ?? "当前消息"}</span>
              <span>{pendingRollbackTarget ? formatDate(pendingRollbackTarget.timestamp) : ""}</span>
            </div>
            <div className="mt-3 line-clamp-4 whitespace-pre-wrap break-words text-sm leading-6 text-foreground">
              {pendingRollbackTarget?.content ?? ""}
            </div>
          </div>
          <label
            htmlFor="channel-rollback-inclusive"
            className="flex cursor-pointer items-start gap-3 rounded-[20px] border border-border bg-background px-4 py-3"
          >
            <Checkbox
              id="channel-rollback-inclusive"
              checked={rollbackInclusive}
              onCheckedChange={(checked) => setRollbackInclusive(checked === true)}
              disabled={isTruncatingHistory}
              className="mt-0.5"
            />
            <div className="space-y-1">
              <div className="text-sm font-medium text-foreground">连这条消息一起删除</div>
              <div className="text-xs leading-6 text-muted-foreground">
                打开后，会把当前选中的消息本身也一起回退掉。
              </div>
            </div>
          </label>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={isTruncatingHistory}>取消</AlertDialogCancel>
            <AlertDialogAction
              className="bg-foreground text-background hover:bg-foreground/90"
              onClick={(event) => {
                event.preventDefault();
                void handleTruncateConversation();
              }}
              disabled={isTruncatingHistory}
            >
              {isTruncatingHistory ? <LoaderCircle className="size-4 animate-spin" /> : <Undo2 className="size-4" />}
              确认回退
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
};

export default ChannelDiscussion;

