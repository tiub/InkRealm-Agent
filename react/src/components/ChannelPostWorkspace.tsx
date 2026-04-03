import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import {
  ChevronDown,
  ChevronRight,
  Filter,
  FileText,
  LoaderCircle,
  MessageSquarePlus,
  MessageSquareQuote,
  RefreshCcw,
  RotateCcw,
  Send,
  ShieldCheck,
  Sparkles,
  Undo2,
} from "lucide-react";
import { toast } from "sonner";

import {
  closeChannelPost,
  createChannelPost,
  createChannelPostObjection,
  fetchProjectSnapshot,
  publishChannelPost,
  regenerateChatReply,
  requestChannelPostReview,
  streamChat,
  truncateChatHistory,
} from "@/lib/api";
import { formatDate } from "@/lib/story";
import type {
  AcceptanceItem,
  AgentPermissionResource,
  AgentProfile,
  ChannelPost,
  ChatJobPreview,
  ProjectSnapshot,
  PublicMaterial,
} from "@/lib/types";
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
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Checkbox } from "./ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "./ui/dialog";
import { Input } from "./ui/input";
import { ScrollArea } from "./ui/scroll-area";
import { Textarea } from "./ui/textarea";

interface ChannelPostWorkspaceProps {
  projectId: string;
  snapshot: ProjectSnapshot;
  onSnapshotChange: (snapshot: ProjectSnapshot) => void;
  onActivateRoom: (stage: string) => Promise<void>;
  onSelectPost: (postId: string | null) => void;
  isRoomSwitching: boolean;
}

const POST_DOMAIN_LABELS: Record<ChannelPost["domain"], string> = {
  world_rule: "世界规则/设定",
  character: "角色",
  main_plot: "主线剧情",
  chapter: "单章节",
  foreshadow: "伏笔",
  constraint_message: "约束消息",
};

const POST_STATUS_LABELS: Record<ChannelPost["status"], string> = {
  proposed: "待成帖",
  discussing: "讨论中",
  review_pending: "待评审",
  published: "已发布",
  disputed: "有异议",
  closed: "已关闭",
  archived: "已归档",
};

const MATERIAL_STATUS_LABELS: Record<PublicMaterial["status"], string> = {
  active: "生效中",
  disputed: "有异议",
  superseded: "已替代",
  archived: "已归档",
};

const EMPTY_POSTS: ChannelPost[] = [];
const EMPTY_ROOM_MEMBERS: AgentProfile[] = [];
const EMPTY_PERMISSION_ITEMS: string[] = [];
const EMPTY_PERMISSION_RESOURCES: AgentPermissionResource[] = [];

type AgentDetailSection = "overview" | "prompt" | "tools" | "delegations" | "readable" | "writable";
type AgentDetailView =
  | { kind: "section"; id: AgentDetailSection }
  | { kind: "tool"; id: string }
  | { kind: "delegation"; id: string }
  | { kind: "readable"; id: string }
  | { kind: "writable"; id: string };
type AgentDetailNavGroup = "tools" | "delegations" | "readable" | "writable";

const DEFAULT_AGENT_DETAIL_VIEW: AgentDetailView = { kind: "section", id: "overview" };
const DEFAULT_AGENT_NAV_OPEN: Record<AgentDetailNavGroup, boolean> = {
  tools: true,
  delegations: true,
  readable: true,
  writable: true,
};

const TOOL_DESCRIPTION_MAP: Record<string, string> = {
  query_canon: "查询项目中的设定条目，适合先核对世界规则、事实和既有共识后再继续行动。",
  load_latest_artifact: "读取项目里某类最新产物，例如大纲笔记、brief、草稿或导演笔记。",
  save_artifact: "把新的或更新后的产物写回项目工作区。",
  summarize_project_state: "汇总当前项目状态，包括当前流程、章节、角色、伏笔和一致性摘要。",
  query_character_profiles: "查看当前角色档案、角色定位和状态摘要。",
  upsert_character_profile: "随着创作推进新建或更新角色档案。",
  query_foreshadows: "检查已登记的伏笔、悬念和未回收线索。",
  resolve_foreshadow: "把某条伏笔或悬念线索标记为已回收或已解决。",
  review_story_state: "审查整体故事状态，发现连续性问题、结构风险或逻辑漂移。",
  query_history: "读取房间或项目历史消息，让智能体能基于真实上下文继续协作。",
  publish_canon: "把讨论结果登记进设定体系，并进入后续确认流程。",
  approve_canon: "确认设定条目，使其成为项目内已确认的共识。",
  publish_foreshadow: "登记新的伏笔、承诺或悬念线索。",
  list_project_agents: "查看项目内已有智能体与协作者，优先复用现有角色。",
  create_project_agent: "当当前协作者列表缺少能力时，创建新的项目智能体。",
  ensure_specialist_agent: "判断是否需要专项智能体，并在合适时自动补齐。",
  review_project_agent: "评估某个项目智能体的表现与角色适配度。",
  optimize_project_agent: "结合评估结果和治理信号触发智能体优化。",
  invite_agent_to_room: "把已有智能体邀请进当前房间直接参与协作。",
  list_project_rooms: "查看项目内房间与频道，用于后续分工和路由。",
  advance_story_stage: "当阶段条件满足时，尝试把当前流程推进到下一阶段。",
};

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
};

function describeToolPermission(tool: string): string {
  return TOOL_DESCRIPTION_MAP[tool] ?? `项目工具：${tool}。用于读取、维护或推进当前项目状态。`;
}

function describeDelegationPermission(target: string): string {
  if (target === "项目内 specialist 协作者") {
    return "当任务需要更窄的专项能力时，该智能体可以把部分工作委托给项目内专项协作者。";
  }
  if (target.endsWith("_agent")) {
    return `当 ${target} 更适合继续处理时，该智能体可以把部分任务委托给它。`;
  }
  return `该智能体可以把部分工作委托给 ${target}。`;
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
  return (
    agent.effective_system_prompt?.trim() ||
    agent.system_prompt?.trim() ||
    "当前还没有可展示的提示词内容。"
  );
}

function buildQuotedReplyDraft(label: string, timestamp: string, content: string, existingMessage: string): string {
  const normalizedContent = content.trim().replace(/\n{3,}/g, "\n\n");
  const excerpt = normalizedContent.length > 280 ? `${normalizedContent.slice(0, 280).trimEnd()}...` : normalizedContent;
  const quotedLines = excerpt
    .split("\n")
    .map((line) => `> ${line}`)
    .join("\n");
  const quoteBlock = `引用消息（${label}，${formatDate(timestamp)}）\n${quotedLines}\n\n请围绕这条消息继续：`;
  const trimmedExisting = existingMessage.trim();
  if (!trimmedExisting) {
    return quoteBlock;
  }
  return `${trimmedExisting}\n\n${quoteBlock}`;
}

function buildMaterialDraft(post: ChannelPost): string {
  return [
    `# ${post.title}`,
    "",
    "## 提出原因/动机",
    post.motivation || "待补充",
    "",
    "## 目标影响范围",
    post.impact_scope || "待补充",
    "",
    "## 替代方案",
    post.alternatives || "待补充",
    "",
    "## 风险/疑点",
    post.risks || "待补充",
    "",
    "## 既有正文/设定落点",
    post.existing_coverage || "待补充",
  ].join("\n");
}

function truncateInline(text: string, limit = 140): string {
  const normalized = text.replace(/\s+/g, " ").trim();
  if (normalized.length <= limit) {
    return normalized;
  }
  return `${normalized.slice(0, limit).trimEnd()}...`;
}

function relationTypeLabel(relationType: string): string {
  if (relationType === "objection") {
    return "异议帖子";
  }
  if (relationType === "derived") {
    return "派生帖子";
  }
  return "议题帖子";
}

function materialStatusLabel(status: PublicMaterial["status"]): string {
  return MATERIAL_STATUS_LABELS[status] ?? status;
}

function summarizeReviewState(review: AcceptanceItem | null): { label: string; detail: string } {
  if (!review) {
    return {
      label: "未发起",
      detail: "发布到公共资料前，需要先经过评审流。",
    };
  }
  if (review.latest_result?.review_passed === true) {
    return {
      label: "已通过",
      detail: review.latest_result.review_reason?.trim() || "当前帖子已经通过评审，可以进入发布步骤。",
    };
  }
  if (review.latest_result?.review_passed === false) {
    return {
      label: "未通过",
      detail: review.latest_result.review_reason?.trim() || "评审认为当前结论还需要继续讨论或补充。",
    };
  }
  return {
    label: "待结论",
    detail: "已经发起评审，等待 reviewer 给出最终结论。",
  };
}

function reviewStateForPost(snapshot: ProjectSnapshot, post: ChannelPost | null): AcceptanceItem | null {
  if (!post?.acceptance_item_id) {
    return null;
  }
  const items = snapshot.acceptance_items_by_room[post.room_stage] ?? [];
  return items.find((item) => item.item_id === post.acceptance_item_id) ?? null;
}

interface RollbackTarget {
  packetId: string;
  chainId: string | null;
  label: string;
  timestamp: string;
  content: string;
}

const ChannelPostWorkspace = ({
  projectId,
  snapshot,
  onSnapshotChange,
  onActivateRoom,
  onSelectPost,
  isRoomSwitching,
}: ChannelPostWorkspaceProps) => {
  const composerRef = useRef<HTMLTextAreaElement | null>(null);
  const conversationScrollAreaRef = useRef<HTMLDivElement | null>(null);
  const conversationScrollViewportRef = useRef<HTMLElement | null>(null);
  const currentRoom = snapshot.current_room;
  const currentRoomStage = currentRoom?.stage ?? snapshot.rooms[0]?.stage ?? "stage1_world";
  const currentPost = snapshot.current_post ?? null;
  const roomPosts = snapshot.channel_posts_by_room?.[currentRoomStage] ?? EMPTY_POSTS;
  const allPosts = useMemo(() => Object.values(snapshot.channel_posts_by_room ?? {}).flat(), [snapshot.channel_posts_by_room]);
  const roomMembers = snapshot.room_members ?? EMPTY_ROOM_MEMBERS;
  const ownerAgent = roomMembers.find((agent) => agent.agent_id === currentRoom?.owner_agent_id) ?? roomMembers[0] ?? null;
  const sourceMaterial = currentPost?.source_material_id
    ? snapshot.public_materials.find((material) => material.material_id === currentPost.source_material_id) ?? null
    : null;
  const publishedMaterial = currentPost?.published_material_id
    ? snapshot.public_materials.find((material) => material.material_id === currentPost.published_material_id) ?? null
    : null;
  const linkedMaterial = currentPost
    ? snapshot.public_materials.find((material) => material.material_id === (currentPost.published_material_id ?? currentPost.source_material_id))
    : null;
  const linkedReview = reviewStateForPost(snapshot, currentPost);
  const parentPost = currentPost?.parent_post_id ? allPosts.find((post) => post.post_id === currentPost.parent_post_id) ?? null : null;

  const [domainFilter, setDomainFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [message, setMessage] = useState("");
  const [sending, setSending] = useState(false);
  const [isTruncatingHistory, setIsTruncatingHistory] = useState(false);
  const [streamPreview, setStreamPreview] = useState<ChatJobPreview | null>(null);

  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newDomain, setNewDomain] = useState<ChannelPost["domain"]>("world_rule");
  const [newTitle, setNewTitle] = useState("");
  const [newMotivation, setNewMotivation] = useState("");
  const [newImpactScope, setNewImpactScope] = useState("");
  const [newAlternatives, setNewAlternatives] = useState("");
  const [newRisks, setNewRisks] = useState("");
  const [newExistingCoverage, setNewExistingCoverage] = useState("");
  const [busyAction, setBusyAction] = useState<string | null>(null);

  const [publishTitle, setPublishTitle] = useState("");
  const [publishContent, setPublishContent] = useState("");
  const [objectionReason, setObjectionReason] = useState("");
  const [objectionCloseNote, setObjectionCloseNote] = useState("");
  const [publishDialogOpen, setPublishDialogOpen] = useState(false);
  const [objectionDialogOpen, setObjectionDialogOpen] = useState(false);
  const [closeObjectionDialogOpen, setCloseObjectionDialogOpen] = useState(false);
  const [selectedAgentId, setSelectedAgentId] = useState<string | null>(null);
  const [agentDetailsOpen, setAgentDetailsOpen] = useState(false);
  const [agentDetailView, setAgentDetailView] = useState<AgentDetailView>(DEFAULT_AGENT_DETAIL_VIEW);
  const [agentNavOpen, setAgentNavOpen] = useState<Record<AgentDetailNavGroup, boolean>>(DEFAULT_AGENT_NAV_OPEN);
  const [pendingRollbackTarget, setPendingRollbackTarget] = useState<RollbackTarget | null>(null);
  const [pendingRegenerateTarget, setPendingRegenerateTarget] = useState<RollbackTarget | null>(null);
  const [rollbackInclusive, setRollbackInclusive] = useState(false);
  const [isRegeneratingReply, setIsRegeneratingReply] = useState(false);
  const activeConversation = streamPreview?.conversation ?? snapshot.conversation;
  const activeStreamPreview = useMemo(
    () =>
      (streamPreview?.stream_preview ?? snapshot.stream_preview).filter((item) => item.content.trim() || item.label.trim()),
    [snapshot.stream_preview, streamPreview?.stream_preview]
  );
  const conversationSignature = useMemo(() => {
    const lastMessage = activeConversation[activeConversation.length - 1];
    const lastStreamItem = activeStreamPreview[activeStreamPreview.length - 1];
    return [
      activeConversation.length,
      lastMessage?.packet_id ?? "",
      lastMessage?.timestamp ?? "",
      activeStreamPreview.length,
      lastStreamItem?.sender ?? "",
      lastStreamItem?.updated_at ?? "",
      lastStreamItem?.content.length ?? 0,
    ].join("|");
  }, [activeConversation, activeStreamPreview]);
  const regeneratablePacketIds = useMemo(() => {
    const packetIds = new Set<string>();
    let seenUserMessage = false;
    for (const item of activeConversation) {
      if (!item.packet_id) {
        continue;
      }
      if (item.role === "user") {
        seenUserMessage = true;
        continue;
      }
      if (item.role === "assistant" && seenUserMessage) {
        packetIds.add(item.packet_id);
      }
    }
    return packetIds;
  }, [activeConversation]);

  useEffect(() => {
    if (!roomMembers.length) {
      setSelectedAgentId(null);
      setAgentDetailsOpen(false);
      setAgentDetailView(DEFAULT_AGENT_DETAIL_VIEW);
      return;
    }
    if (selectedAgentId && !roomMembers.some((agent) => agent.agent_id === selectedAgentId)) {
      setSelectedAgentId(ownerAgent?.agent_id ?? roomMembers[0]?.agent_id ?? null);
      setAgentDetailView(DEFAULT_AGENT_DETAIL_VIEW);
    }
  }, [ownerAgent?.agent_id, roomMembers, selectedAgentId]);

  useEffect(() => {
    if (!currentPost) {
      setPublishTitle("");
      setPublishContent("");
      setObjectionReason("");
      setObjectionCloseNote("");
      setPublishDialogOpen(false);
      setObjectionDialogOpen(false);
      setCloseObjectionDialogOpen(false);
      return;
    }
    setPublishTitle(currentPost.title);
    setPublishContent(buildMaterialDraft(currentPost));
    setObjectionReason("");
    setObjectionCloseNote("");
    setPublishDialogOpen(false);
    setObjectionDialogOpen(false);
    setCloseObjectionDialogOpen(false);
  }, [currentPost]);

  useEffect(() => {
    const currentViewport = conversationScrollViewportRef.current;
    if (currentViewport && conversationScrollAreaRef.current?.contains(currentViewport)) {
      return;
    }
    const nextViewport =
      conversationScrollAreaRef.current?.querySelector<HTMLElement>('[data-slot="scroll-area-viewport"]') ?? null;
    conversationScrollViewportRef.current = nextViewport;
  }, [currentRoomStage, currentPost?.post_id]);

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

  const scrollConversationToBottom = useCallback(() => {
    const viewport = resolveConversationViewport();
    if (!viewport) {
      return;
    }
    viewport.scrollTo({
      top: viewport.scrollHeight,
      behavior: "auto",
    });
  }, [resolveConversationViewport]);

  useEffect(() => {
    const rafId = window.requestAnimationFrame(() => {
      scrollConversationToBottom();
    });
    return () => {
      window.cancelAnimationFrame(rafId);
    };
  }, [
    currentPost?.post_id,
    currentRoomStage,
    scrollConversationToBottom,
    conversationSignature,
  ]);

  const filteredPosts = useMemo(() => {
    return roomPosts.filter((post) => {
      if (domainFilter !== "all" && post.domain !== domainFilter) {
        return false;
      }
      if (statusFilter !== "all" && post.status !== statusFilter) {
        return false;
      }
      return true;
    });
  }, [domainFilter, roomPosts, statusFilter]);
  useEffect(() => {
    if (!currentPost && roomPosts.length) {
      onSelectPost(roomPosts[0].post_id);
    }
  }, [currentPost, onSelectPost, roomPosts]);
  const roomAcceptanceItems = snapshot.acceptance_items_by_room[currentRoomStage] ?? [];
  const publishedPostCount = roomPosts.filter((post) => post.status === "published").length;
  const reviewPendingPostCount = roomPosts.filter((post) => post.status === "review_pending").length;
  const completedAcceptanceCount = roomAcceptanceItems.filter((item) => item.status === "completed").length;
  const openAcceptanceCount = roomAcceptanceItems.filter((item) => item.status !== "completed" && item.status !== "archived").length;
  const selectedAgent = selectedAgentId ? roomMembers.find((agent) => agent.agent_id === selectedAgentId) ?? null : null;
  const collaboratorCount = Math.max(roomMembers.length - (ownerAgent ? 1 : 0), 0);
  const currentPostMessageCount = currentPost ? activeConversation.length + activeStreamPreview.length : 0;
  const currentPostParticipantLabels = useMemo(() => {
    if (!currentPost) {
      return [];
    }
    const labels = new Set<string>();
    if (currentPost.proposer_name.trim()) {
      labels.add(currentPost.proposer_name.trim());
    }
    for (const item of activeConversation) {
      if (item.label.trim()) {
        labels.add(item.label.trim());
      }
    }
    for (const item of activeStreamPreview) {
      if (item.label.trim()) {
        labels.add(item.label.trim());
      }
    }
    return Array.from(labels);
  }, [activeConversation, activeStreamPreview, currentPost]);
  const currentPostParticipantSet = useMemo(() => new Set(currentPostParticipantLabels), [currentPostParticipantLabels]);
  const currentPostParticipationSummary = `${currentPostParticipantLabels.length} 位参与者 · ${currentPostMessageCount} 条消息`;
  const currentPostParticipantAgentIds = useMemo(() => {
    const ids = new Set<string>();
    for (const agent of roomMembers) {
      if (currentPostParticipantSet.has(agent.label) || currentPostParticipantSet.has(agent.name)) {
        ids.add(agent.agent_id);
      }
    }
    return ids;
  }, [currentPostParticipantSet, roomMembers]);
  const currentPostOtherParticipants = useMemo(
    () =>
      currentPostParticipantLabels.filter(
        (label) => !roomMembers.some((agent) => agent.label === label || agent.name === label)
      ),
    [currentPostParticipantLabels, roomMembers]
  );
  const reviewSummary = useMemo(() => summarizeReviewState(linkedReview), [linkedReview]);
  const reviewPassed = linkedReview?.latest_result?.review_passed === true;
  const publishActionLabel = linkedMaterial ? "更新公共资料" : "发布到公共资料";
  const selectedToolPermissions = selectedAgent?.permissions?.tool_permissions ?? EMPTY_PERMISSION_ITEMS;
  const selectedDelegationPermissions = selectedAgent?.permissions?.delegation_permissions ?? EMPTY_PERMISSION_ITEMS;
  const selectedReadableResources = selectedAgent?.permissions?.readable_resources ?? EMPTY_PERMISSION_RESOURCES;
  const selectedWritableResources = selectedAgent?.permissions?.writable_resources ?? EMPTY_PERMISSION_RESOURCES;
  const selectedReadableResource =
    agentDetailView.kind === "readable" ? findResourceByKey(selectedReadableResources, agentDetailView.id) : null;
  const selectedWritableResource =
    agentDetailView.kind === "writable" ? findResourceByKey(selectedWritableResources, agentDetailView.id) : null;

  useEffect(() => {
    if (!agentDetailsOpen || !selectedAgent) {
      return;
    }
    if (agentDetailView.kind === "tool" && !selectedToolPermissions.includes(agentDetailView.id)) {
      setAgentDetailView({ kind: "section", id: "tools" });
      return;
    }
    if (agentDetailView.kind === "delegation" && !selectedDelegationPermissions.includes(agentDetailView.id)) {
      setAgentDetailView({ kind: "section", id: "delegations" });
      return;
    }
    if (agentDetailView.kind === "readable" && !selectedReadableResource) {
      setAgentDetailView({ kind: "section", id: "readable" });
      return;
    }
    if (agentDetailView.kind === "writable" && !selectedWritableResource) {
      setAgentDetailView({ kind: "section", id: "writable" });
    }
  }, [
    agentDetailView,
    agentDetailsOpen,
    selectedAgent,
    selectedDelegationPermissions,
    selectedReadableResource,
    selectedToolPermissions,
    selectedWritableResource,
  ]);

  const handleOpenAgentDetails = (agentId: string) => {
    setSelectedAgentId(agentId);
    setAgentDetailView(DEFAULT_AGENT_DETAIL_VIEW);
    setAgentNavOpen({ ...DEFAULT_AGENT_NAV_OPEN });
    setAgentDetailsOpen(true);
  };

  const handleToggleAgentNavGroup = (group: AgentDetailNavGroup) => {
    setAgentNavOpen((current) => ({
      ...current,
      [group]: !current[group],
    }));
  };

  const isAgentSectionSelected = (section: AgentDetailSection) =>
    agentDetailView.kind === "section" && agentDetailView.id === section;
  const isAgentToolSelected = (tool: string) => agentDetailView.kind === "tool" && agentDetailView.id === tool;
  const isAgentDelegationSelected = (item: string) => agentDetailView.kind === "delegation" && agentDetailView.id === item;
  const isAgentReadableSelected = (key: string) => agentDetailView.kind === "readable" && agentDetailView.id === key;
  const isAgentWritableSelected = (key: string) => agentDetailView.kind === "writable" && agentDetailView.id === key;
  const agentNavItemClass = (active: boolean, nested = false) =>
    [
      "w-full rounded-[18px] border text-left transition",
      nested ? "px-3 py-2.5 text-sm" : "px-3 py-3 text-sm font-medium",
      active ? "border-foreground bg-accent/45 text-foreground shadow-sm" : "border-border bg-white text-muted-foreground hover:border-foreground/25 hover:bg-accent/15 hover:text-foreground",
    ].join(" ");

  const renderAgentDetailContent = () => {
    if (!selectedAgent) {
      return null;
    }

    if (agentDetailView.kind === "section") {
      switch (agentDetailView.id) {
        case "overview":
          return (
            <div className="space-y-5">
              <div className="rounded-[24px] border border-border bg-gradient-to-br from-white via-white to-accent/30 p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="text-2xl font-semibold tracking-tight text-foreground">{selectedAgent.label}</div>
                      <div className="mt-1 text-sm text-muted-foreground">
                        {selectedAgent.name} / {localizeAgentKind(selectedAgent.kind)} / {localizeAgentSource(selectedAgent.source)}
                      </div>
                    </div>
                    <Badge variant="outline">{localizeAgentStatus(selectedAgent.status)}</Badge>
                  </div>
                  <div className="mt-4 text-sm leading-7 text-foreground">
                    {selectedAgent.description || "当前还没有配置说明。"}
                  </div>
                </div>

              <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                {[
                  { label: "工具数", value: selectedToolPermissions.length },
                  { label: "委托目标", value: selectedDelegationPermissions.length },
                  { label: "可读资料", value: selectedReadableResources.length },
                  { label: "可写资料", value: selectedWritableResources.length },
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
                      {selectedAgent.permissions?.permission_note || "当前没有额外的权限说明。"}
                    </div>
                  </div>
                  <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                    <div className="text-xs font-semibold tracking-[0.12em] text-muted-foreground">文件访问范围</div>
                    <div className="mt-3 space-y-2">
                      {(selectedAgent.permissions?.file_access_scope ?? []).length ? (
                        (selectedAgent.permissions?.file_access_scope ?? []).map((scope) => (
                          <div key={scope} className="rounded-[16px] border border-border bg-accent/10 px-3 py-2 text-sm leading-6 text-foreground">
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
                <div className="mt-1 text-sm text-muted-foreground">当前房间内该智能体生效的提示词内容。</div>
              </div>
              <div className="rounded-[24px] border border-border bg-white p-4 shadow-sm">
                <div className="max-h-[56vh] overflow-auto whitespace-pre-wrap break-words rounded-2xl border border-border bg-accent/15 p-4 text-sm leading-7 text-foreground">
                  {resolveAgentPromptPreview(selectedAgent)}
                </div>
              </div>
            </div>
          );
        case "tools":
          return (
            <div className="space-y-4">
              <div>
                <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">工具权限</div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">可用工具 {selectedToolPermissions.length} 项</div>
                <div className="mt-1 text-sm text-muted-foreground">从左侧选择具体工具，右侧查看它的用途与说明。</div>
              </div>
              <div className="grid gap-3 lg:grid-cols-2">
                {selectedToolPermissions.length ? (
                  selectedToolPermissions.map((tool) => (
                    <button
                      key={tool}
                      type="button"
                      onClick={() => setAgentDetailView({ kind: "tool", id: tool })}
                      className="rounded-[20px] border border-border bg-white p-4 text-left shadow-sm transition hover:border-foreground/25 hover:bg-accent/10"
                    >
                      <div className="text-sm font-semibold text-foreground">{tool}</div>
                      <div className="mt-2 text-sm leading-6 text-muted-foreground">{describeToolPermission(tool)}</div>
                    </button>
                  ))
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
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">可委托对象 {selectedDelegationPermissions.length} 项</div>
                <div className="mt-1 text-sm text-muted-foreground">这些规则决定该智能体在什么情况下可以把任务继续委托给谁。</div>
              </div>
              <div className="space-y-3">
                {selectedDelegationPermissions.length ? (
                  selectedDelegationPermissions.map((item) => (
                    <button
                      key={item}
                      type="button"
                      onClick={() => setAgentDetailView({ kind: "delegation", id: item })}
                      className="w-full rounded-[20px] border border-border bg-white p-4 text-left shadow-sm transition hover:border-foreground/25 hover:bg-accent/10"
                    >
                      <div className="text-sm font-semibold text-foreground">{item}</div>
                      <div className="mt-2 text-sm leading-6 text-muted-foreground">{describeDelegationPermission(item)}</div>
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
                <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">可读资料</div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">可读资料 {selectedReadableResources.length} 项</div>
                <div className="mt-1 text-sm text-muted-foreground">从左侧选择资料项，右侧查看范围、类型和用途。</div>
              </div>
              <div className="space-y-3">
                {selectedReadableResources.length ? (
                  selectedReadableResources.map((resource) => (
                    <button
                      key={resource.key}
                      type="button"
                      onClick={() => setAgentDetailView({ kind: "readable", id: resource.key })}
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
                <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">可写资料</div>
                <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">可写资料 {selectedWritableResources.length} 项</div>
                <div className="mt-1 text-sm text-muted-foreground">从左侧选择资料项，右侧查看该智能体允许写入什么。</div>
              </div>
              <div className="space-y-3">
                {selectedWritableResources.length ? (
                  selectedWritableResources.map((resource) => (
                    <button
                      key={resource.key}
                      type="button"
                      onClick={() => setAgentDetailView({ kind: "writable", id: resource.key })}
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
      }
    }

    if (agentDetailView.kind === "tool") {
      return (
        <div className="space-y-4">
          <div>
            <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">工具详情</div>
            <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">{agentDetailView.id}</div>
            <div className="mt-1 text-sm text-muted-foreground">这是该智能体具备的一项具体工具能力。</div>
          </div>
          <div className="rounded-[24px] border border-border bg-white p-5 shadow-sm">
            <div className="text-sm leading-7 text-foreground">{describeToolPermission(agentDetailView.id)}</div>
          </div>
        </div>
      );
    }

    if (agentDetailView.kind === "delegation") {
      return (
        <div className="space-y-4">
          <div>
            <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">委托详情</div>
            <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">{agentDetailView.id}</div>
            <div className="mt-1 text-sm text-muted-foreground">这是该智能体当前可委托的一个具体目标。</div>
          </div>
          <div className="rounded-[24px] border border-border bg-white p-5 shadow-sm">
            <div className="text-sm leading-7 text-foreground">{describeDelegationPermission(agentDetailView.id)}</div>
          </div>
        </div>
      );
    }

    if (agentDetailView.kind === "readable" && selectedReadableResource) {
      return (
        <div className="space-y-4">
          <div>
            <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">可读资料详情</div>
            <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">{selectedReadableResource.label}</div>
            <div className="mt-1 text-sm text-muted-foreground">
              {localizeResourceScope(selectedReadableResource.scope)} / {localizeResourceKind(selectedReadableResource.resource_kind)}
            </div>
          </div>
          <div className="rounded-[24px] border border-border bg-white p-5 shadow-sm">
            <div className="space-y-4">
              <div className="text-sm leading-7 text-foreground">{selectedReadableResource.description}</div>
              <div className="flex flex-wrap gap-2">
                <Badge variant="outline">{localizeResourceScope(selectedReadableResource.scope)}</Badge>
                <Badge variant="outline">{localizeResourceKind(selectedReadableResource.resource_kind)}</Badge>
                <Badge variant="outline">{selectedReadableResource.supports_detail ? "可查看详情" : "仅摘要"}</Badge>
              </div>
            </div>
          </div>
        </div>
      );
    }

    if (agentDetailView.kind === "writable" && selectedWritableResource) {
      return (
        <div className="space-y-4">
          <div>
            <div className="text-xs uppercase tracking-[0.12em] text-muted-foreground">可写资料详情</div>
            <div className="mt-2 text-2xl font-semibold tracking-tight text-foreground">{selectedWritableResource.label}</div>
            <div className="mt-1 text-sm text-muted-foreground">
              {localizeResourceScope(selectedWritableResource.scope)} / {localizeResourceKind(selectedWritableResource.resource_kind)}
            </div>
          </div>
          <div className="rounded-[24px] border border-border bg-white p-5 shadow-sm">
            <div className="space-y-4">
              <div className="text-sm leading-7 text-foreground">{selectedWritableResource.description}</div>
              <div className="flex flex-wrap gap-2">
                <Badge variant="outline">{localizeResourceScope(selectedWritableResource.scope)}</Badge>
                <Badge variant="outline">{localizeResourceKind(selectedWritableResource.resource_kind)}</Badge>
                <Badge variant="outline">{selectedWritableResource.supports_detail ? "可查看详情" : "仅摘要"}</Badge>
              </div>
            </div>
          </div>
        </div>
      );
    }

    return (
      <div className="text-sm text-muted-foreground">
        当前选中的条目已经不存在。
      </div>
    );
  };

  const handleCreatePost = async () => {
    if (!newTitle.trim()) {
      toast.error("请先填写帖子标题。");
      return;
    }
    try {
      setBusyAction("create");
      const next = await createChannelPost(projectId, {
        room_stage: currentRoomStage,
        domain: newDomain,
        title: newTitle,
        proposer_name: "user",
        motivation: newMotivation,
        impact_scope: newImpactScope,
        alternatives: newAlternatives,
        risks: newRisks,
        existing_coverage: newExistingCoverage,
        status: newMotivation.trim() ? "discussing" : "proposed",
      });
      onSnapshotChange(next);
      if (next.current_post?.post_id) {
        onSelectPost(next.current_post.post_id);
      }
      setShowCreateForm(false);
      setNewTitle("");
      setNewMotivation("");
      setNewImpactScope("");
      setNewAlternatives("");
      setNewRisks("");
      setNewExistingCoverage("");
      toast.success("帖子已创建。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "创建帖子失败。");
    } finally {
      setBusyAction(null);
    }
  };
  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    const nativeEvent = event.nativeEvent as unknown as { isComposing?: boolean };
    if (nativeEvent.isComposing || event.keyCode === 229) {
      return;
    }
    if (event.key !== "Enter" || event.shiftKey) {
      return;
    }
    event.preventDefault();
    if (!sending && message.trim()) {
      void handleSendMessage();
    }
  }

  const handleSendMessage = async () => {
    const draftMessage = message;
    const trimmed = draftMessage.trim();
    if (!trimmed || sending) {
      return;
    }
    if (!currentPost) {
      toast.error("请先选中一条帖子，再继续在它的专属链里讨论。");
      return;
    }
    let didSyncSnapshot = false;
    let streamErrorMessage: string | null = null;
    try {
      setSending(true);
      setStreamPreview(null);
      setMessage("");
      await streamChat(
        projectId,
        {
          message: trimmed,
          chain_id: snapshot.chain_id,
          room_stage: currentRoomStage,
          post_id: currentPost?.post_id ?? undefined,
        },
        {
          onUpdate: (payload) => {
            if (payload.preview) {
              setStreamPreview(payload.preview);
            }
          },
          onComplete: (payload) => {
            if (payload.snapshot) {
              onSnapshotChange(payload.snapshot);
              didSyncSnapshot = true;
            }
            setStreamPreview(null);
          },
          onError: (payload) => {
            if (payload.snapshot) {
              onSnapshotChange(payload.snapshot);
              didSyncSnapshot = true;
            }
            setStreamPreview(null);
            streamErrorMessage = payload.error || "发送消息失败。";
            toast.error(payload.error || "发送消息失败。");
          },
        }
      );
      if (streamErrorMessage) {
        throw new Error(streamErrorMessage);
      }
      if (!didSyncSnapshot) {
        try {
          const latestSnapshot = await fetchProjectSnapshot(projectId, currentRoomStage, currentPost?.post_id ?? null);
          onSnapshotChange(latestSnapshot);
        } catch {
          // Ignore fallback sync failures; the stream request itself already completed.
        }
      }
    } catch (error) {
      if (!didSyncSnapshot) {
        setMessage(draftMessage);
      }
      if (!streamErrorMessage) {
        toast.error(error instanceof Error ? error.message : "发送消息失败。");
      }
    } finally {
      setStreamPreview(null);
      setSending(false);
    }
  };

  const handleRequestRollback = (
    packetId: string,
    chainId: string | null | undefined,
    label: string,
    timestamp: string,
    content: string
  ) => {
    setRollbackInclusive(false);
    setPendingRollbackTarget({
      packetId,
      chainId: chainId ?? snapshot.chain_id,
      label,
      timestamp,
      content,
    });
  };

  const handleRequestRegenerate = (
    packetId: string,
    chainId: string | null | undefined,
    label: string,
    timestamp: string,
    content: string
  ) => {
    setPendingRegenerateTarget({
      packetId,
      chainId: chainId ?? snapshot.chain_id,
      label,
      timestamp,
      content,
    });
  };

  const handleTruncateMessage = async () => {
    if (isTruncatingHistory || !pendingRollbackTarget) {
      return;
    }

    try {
      setIsTruncatingHistory(true);
      setStreamPreview(null);
      const rollbackTarget = pendingRollbackTarget;
      const includeSelected = rollbackInclusive;
      const result = await truncateChatHistory(projectId, {
        packet_id: rollbackTarget.packetId,
        chain_id: rollbackTarget.chainId ?? snapshot.chain_id,
        room_stage: currentRoomStage,
        post_id: currentPost?.post_id ?? null,
        ...(includeSelected ? { inclusive: true } : {}),
      });
      let nextSnapshot = result.snapshot;
      try {
        const refreshedSnapshot = await fetchProjectSnapshot(projectId, currentRoomStage, currentPost?.post_id ?? null);
        if (refreshedSnapshot) {
          nextSnapshot = refreshedSnapshot;
        }
      } catch {
        // Fall back to the mutation response snapshot when refresh fails.
      }
      onSnapshotChange(nextSnapshot);
      onSelectPost(nextSnapshot.current_post?.post_id ?? null);
      setPendingRollbackTarget(null);
      setRollbackInclusive(false);
      toast.success(
        result.deleted_packet_count > 0
          ? includeSelected
            ? `已回退，删除了包含当前消息在内的 ${result.deleted_packet_count} 条消息。`
            : `已回退，删除了 ${result.deleted_packet_count} 条后续消息。`
          : "这里已经是当前链尾了。"
      );
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "回退聊天失败。");
    } finally {
      setIsTruncatingHistory(false);
    }
  };

  const handleRegenerateMessage = async () => {
    if (isRegeneratingReply || !pendingRegenerateTarget) {
      return;
    }

    try {
      setIsRegeneratingReply(true);
      setStreamPreview(null);
      const regenerateTarget = pendingRegenerateTarget;
      const result = await regenerateChatReply(projectId, {
        packet_id: regenerateTarget.packetId,
        chain_id: regenerateTarget.chainId ?? snapshot.chain_id,
        room_stage: currentRoomStage,
        post_id: currentPost?.post_id ?? null,
      });
      let nextSnapshot = result.snapshot;
      try {
        const refreshedSnapshot = await fetchProjectSnapshot(projectId, currentRoomStage, currentPost?.post_id ?? null);
        if (refreshedSnapshot) {
          nextSnapshot = refreshedSnapshot;
        }
      } catch {
        // Fall back to the mutation response snapshot when refresh fails.
      }
      onSnapshotChange(nextSnapshot);
      onSelectPost(nextSnapshot.current_post?.post_id ?? null);
      setPendingRegenerateTarget(null);
      toast.success("已重新生成这条回复。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "重新生成回复失败。");
    } finally {
      setIsRegeneratingReply(false);
    }
  };

  const handleQuoteMessage = (label: string, timestamp: string, content: string) => {
    const nextMessage = buildQuotedReplyDraft(label, timestamp, content, message);
    setMessage(nextMessage);
    window.requestAnimationFrame(() => {
      composerRef.current?.focus();
      composerRef.current?.setSelectionRange(nextMessage.length, nextMessage.length);
    });
  };

  const handleReviewRequest = async () => {
    if (!currentPost) {
      return;
    }
    try {
      setBusyAction("review");
      const next = await requestChannelPostReview(projectId, currentPost.post_id);
      onSnapshotChange(next);
      toast.success("已发起帖子评审。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "发起评审失败。");
    } finally {
      setBusyAction(null);
    }
  };

  const handlePublish = async () => {
    if (!currentPost) {
      return;
    }
    if (!publishTitle.trim() || !publishContent.trim()) {
      toast.error("发布前请补全资料标题和内容。");
      return;
    }
    try {
      setBusyAction("publish");
      const next = await publishChannelPost(projectId, currentPost.post_id, {
        material_title: publishTitle,
        material_content: publishContent,
      });
      onSnapshotChange(next);
      setPublishDialogOpen(false);
      toast.success("公共资料已发布。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "发布失败。");
    } finally {
      setBusyAction(null);
    }
  };

  const handleObjection = async () => {
    if (!currentPost || !objectionReason.trim()) {
      toast.error("请先填写异议原因。");
      return;
    }
    try {
      setBusyAction("objection");
      const next = await createChannelPostObjection(projectId, currentPost.post_id, {
        proposer_name: "user",
        motivation: objectionReason,
      });
      onSnapshotChange(next);
      if (next.current_post?.post_id) {
        onSelectPost(next.current_post.post_id);
      }
      setObjectionDialogOpen(false);
      toast.success("已创建异议帖子。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "创建异议失败。");
    } finally {
      setBusyAction(null);
    }
  };

  const handleCloseObjection = async () => {
    if (!currentPost) {
      return;
    }
    try {
      setBusyAction("close-objection");
      const next = await closeChannelPost(projectId, currentPost.post_id, {
        resolution_note: objectionCloseNote,
      });
      onSnapshotChange(next);
      setCloseObjectionDialogOpen(false);
      toast.success("已关闭异议帖子，并恢复当前生效的资料版本。");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "关闭异议帖子失败。");
    } finally {
      setBusyAction(null);
    }
  };

  return (
    <div className="grid h-full min-h-0 gap-3 xl:grid-cols-[280px_minmax(0,1fr)_360px]">
      <aside className="panel-border flex min-h-0 flex-col rounded-[24px] bg-white">
        <div className="border-b border-border px-4 py-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">帖子流</div>
              <div className="mt-1 text-sm font-semibold text-foreground">{currentRoom?.title ?? "当前频道"}</div>
              <div className="mt-1 text-xs leading-5 text-muted-foreground">每条帖子都是一条独立讨论链，用来沉淀某个单独议题的推进过程。</div>
            </div>
            <Button size="sm" variant="outline" onClick={() => setShowCreateForm((value) => !value)}>
              <MessageSquarePlus className="mr-1.5 size-3.5" />
              新建
            </Button>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {snapshot.rooms.map((room) => (
              <Button
                key={room.room_id}
                size="sm"
                variant={room.stage === currentRoomStage ? "default" : "outline"}
                disabled={isRoomSwitching}
                onClick={() => {
                  onSelectPost(null);
                  void onActivateRoom(room.stage);
                }}
              >
                {room.title}
              </Button>
            ))}
          </div>
          <div className="mt-4 grid grid-cols-2 gap-2 text-sm">
            <label className="space-y-1">
              <div className="flex items-center gap-1 text-xs text-muted-foreground">
                <Filter className="size-3.5" />
                领域
              </div>
              <select
                className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                value={domainFilter}
                onChange={(event) => setDomainFilter(event.target.value)}
              >
                <option value="all">全部</option>
                {Object.entries(POST_DOMAIN_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1">
              <div className="text-xs text-muted-foreground">状态</div>
              <select
                className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value)}
              >
                <option value="all">全部</option>
                {Object.entries(POST_STATUS_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>

        {showCreateForm ? (
          <div className="border-b border-border px-4 py-4">
            <div className="space-y-2">
              <Input value={newTitle} onChange={(event) => setNewTitle(event.target.value)} placeholder="帖子标题" />
              <select
                className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                value={newDomain}
                onChange={(event) => setNewDomain(event.target.value as ChannelPost["domain"])}
              >
                {Object.entries(POST_DOMAIN_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
              <Textarea
                rows={3}
                value={newMotivation}
                onChange={(event) => setNewMotivation(event.target.value)}
                placeholder="提出原因/动机"
              />
              <Textarea
                rows={2}
                value={newImpactScope}
                onChange={(event) => setNewImpactScope(event.target.value)}
                placeholder="目标影响范围"
              />
              <Textarea
                rows={2}
                value={newAlternatives}
                onChange={(event) => setNewAlternatives(event.target.value)}
                placeholder="替代方案"
              />
              <Textarea rows={2} value={newRisks} onChange={(event) => setNewRisks(event.target.value)} placeholder="风险/疑点" />
              <Textarea
                rows={2}
                value={newExistingCoverage}
                onChange={(event) => setNewExistingCoverage(event.target.value)}
                placeholder="是否已落到正文或既有设定"
              />
              <Button size="sm" className="w-full" onClick={() => void handleCreatePost()} disabled={busyAction === "create"}>
                创建帖子
              </Button>
            </div>
          </div>
        ) : null}

        <ScrollArea className="min-h-0 flex-1 px-3 py-3">
          <div className="space-y-2">
            {filteredPosts.length ? (
              filteredPosts.map((post) => {
                const selected = currentPost?.post_id === post.post_id;
                return (
                  <button
                    key={post.post_id}
                    type="button"
                    onClick={() => onSelectPost(post.post_id)}
                    className={`w-full rounded-[18px] border px-3 py-3 text-left transition ${
                      selected ? "border-primary bg-primary/8 shadow-sm" : "border-border bg-background hover:border-primary/35"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="truncate text-sm font-semibold text-foreground">{post.title}</div>
                        <div className="mt-1 flex flex-wrap gap-1">
                          <Badge variant="outline">{POST_DOMAIN_LABELS[post.domain]}</Badge>
                          <Badge variant="outline">{POST_STATUS_LABELS[post.status]}</Badge>
                          {post.relation_type === "objection" ? <Badge variant="outline">异议链</Badge> : null}
                        </div>
                      </div>
                      <div className="shrink-0 text-[11px] text-muted-foreground">{formatDate(post.updated_at)}</div>
                    </div>
                    <div className="mt-2 text-[11px] text-muted-foreground">
                      提出者 {post.proposer_name || "未知"} · {post.chain_aliases?.length ?? 1} 段链路
                    </div>
                    <div className="mt-2 line-clamp-2 text-xs leading-5 text-muted-foreground">
                      {post.latest_activity_preview || post.motivation || "暂时还没有新的讨论。"}
                    </div>
                  </button>
                );
              })
            ) : (
              <div className="rounded-[18px] border border-dashed border-border px-4 py-6 text-sm leading-6 text-muted-foreground">
                当前筛选下还没有帖子。
              </div>
            )}
          </div>
        </ScrollArea>
      </aside>

      <section className="panel-border flex min-h-0 flex-col rounded-[24px] bg-white">
        <div className="border-b border-border px-5 py-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">{currentPost ? "帖子详情" : "帖子流"}</div>
              <div className="mt-1 text-base font-semibold text-foreground">
                {currentPost ? currentPost.title : roomPosts.length ? "正在切换帖子..." : "当前频道暂无帖子"}
              </div>
            </div>
            {currentPost ? (
              <div className="flex flex-wrap gap-2">
                <Badge variant="outline">{POST_DOMAIN_LABELS[currentPost.domain]}</Badge>
                <Badge variant="outline">{POST_STATUS_LABELS[currentPost.status]}</Badge>
              </div>
            ) : (
              <Badge variant="outline">展示优先</Badge>
            )}
          </div>
        </div>

        <div ref={conversationScrollAreaRef} className="h-full min-h-0 flex-1">
          <ScrollArea className="h-full min-h-0 px-5 py-5">
            <div className="space-y-3">
              {currentPost ? (
                <>
                  <article className="rounded-[28px] border border-border bg-[linear-gradient(180deg,rgba(244,238,229,0.95),rgba(255,255,255,0.98))] p-5 shadow-sm">
                    <div className="flex flex-wrap items-start justify-between gap-4">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap gap-2">
                          <Badge variant="outline">{POST_DOMAIN_LABELS[currentPost.domain]}</Badge>
                          <Badge variant="outline">{POST_STATUS_LABELS[currentPost.status]}</Badge>
                          <Badge variant="outline">{relationTypeLabel(currentPost.relation_type)}</Badge>
                          {currentPost.acceptance_item_id ? <Badge variant="outline">已绑定评审</Badge> : null}
                          {linkedMaterial ? <Badge variant="outline">已挂公共资料</Badge> : null}
                        </div>
                        <h2 className="mt-3 text-xl font-semibold tracking-tight text-foreground">{currentPost.title}</h2>
                        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                          <span>提出者 {currentPost.proposer_name || "未知"}</span>
                          <span>{formatDate(currentPost.updated_at)}</span>
                          <span>{currentPostParticipationSummary}</span>
                        </div>
                      </div>
                      <div className="rounded-[20px] border border-border bg-white/90 px-4 py-3 text-right shadow-sm">
                        <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">当前链路</div>
                        <div className="mt-2 text-sm font-medium text-foreground">{currentPost.chain_aliases?.length ?? 1} 段</div>
                        <div className="mt-1 text-xs text-muted-foreground">
                          {linkedReview
                            ? linkedReview.latest_result?.review_passed === true
                              ? "评审已通过"
                              : linkedReview.latest_result?.review_passed === false
                                ? "评审未通过"
                                : "待评审结论"
                            : "尚未发起评审"}
                        </div>
                      </div>
                    </div>

                    <div className="mt-4 grid gap-3 md:grid-cols-4">
                      <div className="rounded-[20px] border border-border bg-white/90 p-4 shadow-sm">
                        <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">消息数</div>
                        <div className="mt-2 text-lg font-semibold text-foreground">{currentPostMessageCount}</div>
                        <div className="mt-1 text-xs text-muted-foreground">当前议题链里的对话和流式回复。</div>
                      </div>
                      <div className="rounded-[20px] border border-border bg-white/90 p-4 shadow-sm">
                        <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">参与者</div>
                        <div className="mt-2 text-lg font-semibold text-foreground">{currentPostParticipantLabels.length}</div>
                        <div className="mt-1 text-xs text-muted-foreground">已在这条链里出现过的用户或 agent。</div>
                      </div>
                      <div className="rounded-[20px] border border-border bg-white/90 p-4 shadow-sm">
                        <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">评审状态</div>
                        <div className="mt-2 text-sm font-semibold text-foreground">
                          {linkedReview
                            ? linkedReview.latest_result?.review_passed === true
                              ? "已通过"
                              : linkedReview.latest_result?.review_passed === false
                                ? "未通过"
                                : "待结论"
                            : "未发起"}
                        </div>
                        <div className="mt-1 text-xs text-muted-foreground">
                          {linkedReview?.title || "当前帖子还没有绑定评审项。"}
                        </div>
                      </div>
                      <div className="rounded-[20px] border border-border bg-white/90 p-4 shadow-sm">
                        <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">发布状态</div>
                        <div className="mt-2 text-sm font-semibold text-foreground">
                          {linkedMaterial ? `v${linkedMaterial.current_version} · ${linkedMaterial.status}` : "未发布"}
                        </div>
                        <div className="mt-1 text-xs text-muted-foreground">
                          {linkedMaterial ? linkedMaterial.title : "还没有同步到公共资料区。"}
                        </div>
                      </div>
                    </div>

                    <div className="mt-4 grid gap-3 md:grid-cols-2">
                      <div className="rounded-[22px] border border-border bg-white/90 p-4 shadow-sm">
                        <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">提出原因 / 动机</div>
                        <div className="mt-2 whitespace-pre-wrap text-sm leading-7 text-foreground">
                          {currentPost.motivation || "这条帖子还没有写明提出原因。"}
                        </div>
                      </div>
                      <div className="rounded-[22px] border border-border bg-white/90 p-4 shadow-sm">
                        <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">目标影响范围</div>
                        <div className="mt-2 whitespace-pre-wrap text-sm leading-7 text-foreground">
                          {currentPost.impact_scope || "暂未填写。"}
                        </div>
                      </div>
                      <div className="rounded-[22px] border border-border bg-white/90 p-4 shadow-sm">
                        <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">风险 / 疑点</div>
                        <div className="mt-2 whitespace-pre-wrap text-sm leading-7 text-foreground">
                          {currentPost.risks || "暂未填写。"}
                        </div>
                      </div>
                      <div className="rounded-[22px] border border-border bg-white/90 p-4 shadow-sm">
                        <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">替代方案与既有落点</div>
                        <div className="space-y-2">
                          <div className="mt-2 whitespace-pre-wrap text-sm leading-7 text-foreground">
                            {currentPost.alternatives || "替代方案暂未填写。"}
                          </div>
                          <div className="rounded-[18px] bg-accent/35 px-3 py-3 text-xs leading-6 text-muted-foreground">
                            既有正文/设定落点：{currentPost.existing_coverage || "暂未填写。"}
                          </div>
                        </div>
                      </div>
                    </div>
                  </article>

                  <div className="flex flex-wrap items-center justify-between gap-3 px-1 pt-1">
                    <div>
                      <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">讨论串</div>
                      <div className="mt-1 text-sm text-muted-foreground">下面是围绕这条帖子展开的单链讨论，不再混入频道主链。</div>
                    </div>
                    <Badge variant="outline">{currentPostParticipationSummary}</Badge>
                  </div>

                  {activeConversation.length || activeStreamPreview.length ? (
                    <>
                      {activeConversation.map((item) => {
                        const isUser = item.role === "user";
                        const canRegenerate = !isUser && Boolean(item.packet_id) && regeneratablePacketIds.has(item.packet_id);
                        return (
                          <div
                            key={item.packet_id ?? `${item.timestamp}-${item.label}`}
                            className={`group/message flex ${isUser ? "justify-end" : "justify-start"}`}
                          >
                            <div
                              className={`flex w-fit flex-col gap-2 ${
                                isUser ? "max-w-[68ch] items-end" : "max-w-[92ch] items-start"
                              }`}
                            >
                              <div
                                className={`w-fit rounded-[22px] px-4 py-3 ${
                                  isUser ? "bg-accent/55 shadow-sm" : "border border-border bg-background"
                                }`}
                              >
                                <div
                                  className={`flex items-center gap-3 text-xs text-muted-foreground ${
                                    isUser ? "justify-end" : "justify-between"
                                  }`}
                                >
                                  <span className={isUser ? "truncate text-right" : "truncate"}>{item.label}</span>
                                  <div className="flex shrink-0 items-center gap-2">
                                    <span>{formatDate(item.timestamp)}</span>
                                  </div>
                                </div>
                                <div className="mt-2 whitespace-pre-wrap break-words text-sm leading-7 text-foreground">
                                  {item.content}
                                </div>
                              </div>

                              {item.packet_id ? (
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
                                    onClick={() => handleQuoteMessage(item.label, item.timestamp, item.content)}
                                  >
                                    <MessageSquareQuote className="size-4" />
                                  </Button>
                                  {canRegenerate ? (
                                    <Button
                                      type="button"
                                      variant="ghost"
                                      size="icon"
                                      title="重新回答"
                                      aria-label="重新回答"
                                      className="h-8 w-8 rounded-full border border-border/70 bg-background/90 backdrop-blur hover:bg-accent"
                                      disabled={sending || isTruncatingHistory || isRegeneratingReply}
                                      onClick={() => {
                                        handleRequestRegenerate(
                                          item.packet_id as string,
                                          item.chain_id ?? null,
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
                                    disabled={sending || isTruncatingHistory || isRegeneratingReply}
                                    onClick={() => {
                                      handleRequestRollback(
                                        item.packet_id as string,
                                        item.chain_id ?? null,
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
                      })}
                      {activeStreamPreview.map((item, index) => (
                        <div key={`stream-${item.sender}-${item.updated_at ?? index}`} className="flex justify-start">
                          <div className="w-full max-w-[92ch] rounded-[22px] border border-dashed border-primary/30 bg-primary/5 px-4 py-3">
                            <div className="flex items-center gap-2 text-xs text-muted-foreground">
                              <LoaderCircle className="size-3.5 animate-spin text-primary" />
                              <span>{item.label || "当前回复"} 正在生成</span>
                            </div>
                            {item.content.trim() ? (
                              <div className="mt-2 whitespace-pre-wrap break-words text-sm leading-7 text-foreground">
                                {item.content}
                              </div>
                            ) : (
                              <div className="mt-2 text-xs text-muted-foreground">正在整理回复...</div>
                            )}
                          </div>
                        </div>
                      ))}
                    </>
                  ) : (
                    <div className="rounded-[22px] border border-dashed border-border px-5 py-10 text-center text-sm text-muted-foreground">
                      这条帖子还没有讨论消息。你可以在下方继续补充，让 agent 围绕这一个议题推进。
                    </div>
                  )}
                </>
              ) : (
                <div className="rounded-[22px] border border-dashed border-border px-5 py-10 text-center text-sm text-muted-foreground">
                  {roomPosts.length
                    ? "正在切换到该频道里最近活跃的帖子链..."
                    : "这个频道里还没有帖子。可以先新建一条议题，再围绕它展开专属讨论。"}
                </div>
              )}
            </div>
          </ScrollArea>
        </div>

        <div className="border-t border-border px-5 py-4">
          {currentPost ? (
            <div className="space-y-3">
              <Textarea
                ref={composerRef}
                rows={4}
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                onKeyDown={handleComposerKeyDown}
                placeholder="围绕当前帖子继续讨论..."
              />
              <div className="flex items-center justify-between gap-3">
                <div className="text-xs text-muted-foreground">
                  <div className="mb-1">回车发送，Shift + 回车换行。</div>
                  {`当前发送到帖子链：${currentPost.title}`}
                </div>
                <Button onClick={() => void handleSendMessage()} disabled={sending || isRegeneratingReply || !message.trim()}>
                  {sending ? <LoaderCircle className="mr-1.5 size-3.5 animate-spin" /> : <Send className="mr-1.5 size-3.5" />}
                  {sending ? "发送中..." : "发送"}
                </Button>
              </div>
            </div>
          ) : (
            <div className="rounded-[20px] border border-dashed border-border px-4 py-4 text-sm leading-6 text-muted-foreground">
              帖子页只展示帖子专属链，不直接承接频道主链聊天。请选择一条帖子后再继续讨论。
            </div>
          )}
        </div>
      </section>

      <aside className="panel-border min-h-0 rounded-[24px] bg-white">
        <ScrollArea className="h-full px-5 py-5">
          {currentPost ? (
            <div className="space-y-5">
              <div>
                <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">帖子元信息</div>
                <div className="mt-3 space-y-3 rounded-[24px] border border-border bg-background p-4">
                  {[
                    {
                      label: "所在频道",
                      value: currentRoom?.title ?? "当前频道",
                      detail: `${POST_DOMAIN_LABELS[currentPost.domain]} · ${POST_STATUS_LABELS[currentPost.status]}`,
                    },
                    {
                      label: "提出者",
                      value: currentPost.proposer_name || "未知",
                      detail: `创建于 ${formatDate(currentPost.created_at)}`,
                    },
                    {
                      label: "最后更新",
                      value: formatDate(currentPost.updated_at),
                      detail: `${currentPost.chain_aliases?.length ?? 1} 段链路`,
                    },
                    {
                      label: "资料关联",
                      value: linkedMaterial ? truncateInline(linkedMaterial.title, 28) : "尚未挂到公共资料",
                      detail: linkedMaterial
                        ? `${materialStatusLabel(linkedMaterial.status)} · v${linkedMaterial.current_version}`
                        : "当前仍是帖子内讨论态",
                    },
                  ].map((item) => (
                    <div key={item.label} className="rounded-[20px] border border-border bg-white px-4 py-3 shadow-sm">
                      <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">{item.label}</div>
                      <div className="mt-2 text-sm font-medium text-foreground">{item.value}</div>
                      <div className="mt-1 text-xs leading-5 text-muted-foreground">{item.detail}</div>
                    </div>
                  ))}

                  <div className="rounded-[20px] border border-border bg-accent/18 px-4 py-4">
                    <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">关联线索</div>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <Badge variant="outline">{relationTypeLabel(currentPost.relation_type)}</Badge>
                      <Badge variant="outline">{currentPost.acceptance_item_id ? "已绑定评审项" : "未绑定评审项"}</Badge>
                      {parentPost ? <Badge variant="outline">上游帖子：{truncateInline(parentPost.title, 18)}</Badge> : null}
                      {sourceMaterial ? <Badge variant="outline">来源资料：{truncateInline(sourceMaterial.title, 18)}</Badge> : null}
                      {publishedMaterial ? <Badge variant="outline">已发布版本：v{publishedMaterial.current_version}</Badge> : null}
                    </div>
                  </div>
                </div>
              </div>

              <div>
                <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">参与角色</div>
                <div className="mt-3 rounded-[24px] border border-border bg-background p-4">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="text-sm font-medium text-foreground">围绕这条帖子可参与推进的角色</div>
                      <div className="mt-1 text-xs leading-6 text-muted-foreground">
                        已实际发言的 agent {currentPostParticipantAgentIds.size} 个，频道内共 {roomMembers.length} 个角色。
                      </div>
                    </div>
                    <Badge variant="outline">{currentPostParticipationSummary}</Badge>
                  </div>

                  {roomMembers.length ? (
                    <div className="mt-4 space-y-2">
                      {roomMembers.map((agent) => {
                        const isSelected = agentDetailsOpen && agent.agent_id === selectedAgent?.agent_id;
                        const isOwner = agent.agent_id === ownerAgent?.agent_id;
                        const isParticipating = currentPostParticipantAgentIds.has(agent.agent_id);
                        return (
                          <button
                            key={agent.agent_id}
                            type="button"
                            onClick={() => handleOpenAgentDetails(agent.agent_id)}
                            className={`w-full rounded-[20px] border px-3 py-3 text-left transition ${
                              isSelected
                                ? "border-foreground bg-accent/55 shadow-sm"
                                : isParticipating
                                  ? "border-primary/35 bg-primary/6 hover:border-primary/45"
                                  : "border-border bg-white hover:border-foreground/30 hover:bg-accent/18"
                            }`}
                          >
                            <div className="flex items-start justify-between gap-3">
                              <div className="min-w-0">
                                <div className="truncate text-sm font-semibold text-foreground">{agent.label}</div>
                                <div className="mt-1 text-xs text-muted-foreground">
                                  {agent.name} / {localizeAgentKind(agent.kind)}
                                </div>
                              </div>
                              <div className="flex flex-wrap justify-end gap-1">
                                {isOwner ? <Badge variant="outline">负责人</Badge> : null}
                                {isParticipating ? <Badge variant="outline">已参与</Badge> : null}
                                <Badge variant="outline">{localizeAgentStatus(agent.status)}</Badge>
                              </div>
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="mt-4 rounded-[18px] border border-dashed border-border px-4 py-5 text-sm leading-6 text-muted-foreground">
                      当前频道还没有挂载任何智能体。
                    </div>
                  )}

                  {currentPostOtherParticipants.length ? (
                    <div className="mt-3 rounded-[20px] border border-border bg-white px-4 py-4">
                      <div className="text-[11px] uppercase tracking-[0.14em] text-muted-foreground">其他参与者</div>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {currentPostOtherParticipants.map((label) => (
                          <Badge key={label} variant="outline">
                            {label}
                          </Badge>
                        ))}
                      </div>
                    </div>
                  ) : null}
                </div>
              </div>

              <div>
                <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">评审与发布</div>
                <div className="mt-3 space-y-3">
                  <div className="rounded-[24px] border border-border bg-background p-4">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <div className="text-sm font-medium text-foreground">评审状态</div>
                        <div className="mt-1 text-xs leading-6 text-muted-foreground">
                          {linkedReview?.title || "当前帖子还没有绑定评审项。"}
                        </div>
                      </div>
                      <Badge variant="outline">{reviewSummary.label}</Badge>
                    </div>
                    <div className="mt-3 rounded-[18px] bg-accent/35 px-3 py-3 text-sm leading-6 text-foreground">
                      {reviewSummary.detail}
                    </div>
                    <Button
                      variant="outline"
                      className="mt-4 w-full"
                      onClick={() => void handleReviewRequest()}
                      disabled={busyAction === "review"}
                    >
                      <ShieldCheck className="mr-1.5 size-3.5" />
                      发起评审
                    </Button>
                  </div>

                  <div className="rounded-[24px] border border-border bg-background p-4">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <div className="text-sm font-medium text-foreground">公共资料</div>
                        <div className="mt-1 text-xs leading-6 text-muted-foreground">
                          {linkedMaterial
                            ? `${linkedMaterial.title} · v${linkedMaterial.current_version}`
                            : "当前帖子还没有同步到公共资料区。"}
                        </div>
                      </div>
                      <Badge variant="outline">{linkedMaterial ? materialStatusLabel(linkedMaterial.status) : "未发布"}</Badge>
                    </div>
                    <div className="mt-3 text-sm leading-6 text-muted-foreground">
                      {linkedMaterial
                        ? `影响项 ${linkedMaterial.impact_count ?? 0} 个，最近更新时间 ${formatDate(linkedMaterial.updated_at)}。`
                        : reviewPassed
                          ? "评审已经通过，可以整理成公共资料版本并发布。"
                          : "先通过评审，再把稳定结论发布到公共资料区。"}
                    </div>
                    <Button className="mt-4 w-full" onClick={() => setPublishDialogOpen(true)} disabled={!reviewPassed}>
                      <Sparkles className="mr-1.5 size-3.5" />
                      {publishActionLabel}
                    </Button>
                    {!reviewPassed ? (
                      <div className="mt-2 text-xs leading-6 text-muted-foreground">
                        只有 review passed 的帖子，才允许发布到公共资料区。
                      </div>
                    ) : null}
                  </div>
                </div>
              </div>

              <div>
                <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">操作区</div>
                <div className="mt-3 space-y-3 rounded-[24px] border border-border bg-background p-4">
                  {currentPost.relation_type === "objection" && !["published", "closed", "archived"].includes(currentPost.status) ? (
                    <div className="rounded-[20px] border border-border bg-white px-4 py-4">
                      <div className="text-sm font-medium text-foreground">关闭异议</div>
                      <div className="mt-1 text-xs leading-6 text-muted-foreground">
                        如果最终判断当前生效版本无需改动，可以记录原因并关闭这条异议帖子。
                      </div>
                      <Button
                        variant="outline"
                        className="mt-4 w-full"
                        aria-label={`close-post-${currentPost.post_id}`}
                        onClick={() => setCloseObjectionDialogOpen(true)}
                        disabled={busyAction === "close-objection"}
                      >
                        关闭异议并恢复当前版本
                      </Button>
                    </div>
                  ) : null}

                  {(currentPost.status === "published" || currentPost.status === "disputed") && currentPost.published_material_id ? (
                    <div className="rounded-[20px] border border-border bg-white px-4 py-4">
                      <div className="text-sm font-medium text-foreground">提出异议</div>
                      <div className="mt-1 text-xs leading-6 text-muted-foreground">
                        当你认为当前已发布结论仍有问题时，可以新建一条异议帖子，进入新的讨论链。
                      </div>
                      <Button
                        variant="outline"
                        className="mt-4 w-full"
                        onClick={() => setObjectionDialogOpen(true)}
                        disabled={busyAction === "objection"}
                      >
                        <FileText className="mr-1.5 size-3.5" />
                        新建异议帖子
                      </Button>
                    </div>
                  ) : null}

                  {currentPost.relation_type !== "objection" &&
                  !(currentPost.status === "published" || currentPost.status === "disputed") ? (
                    <div className="rounded-[20px] border border-dashed border-border px-4 py-5 text-sm leading-6 text-muted-foreground">
                      当前这条帖子暂时没有额外动作。通常先把讨论推进清楚，再发起评审或发布。
                    </div>
                  ) : null}
                </div>
              </div>
            </div>
          ) : (
            <div className="space-y-5">
              <div>
                <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">帖子流说明</div>
                <div className="mt-3 rounded-[24px] border border-border bg-accent/25 p-4 text-sm leading-7 text-foreground">
                  这里展示的是当前频道的帖子条目流。每条帖子都对应一条独立链路，适合沉淀某个设定、异议、章节议题或过程结论，而不是混回频道主链。
                </div>
              </div>

              <div>
                <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">频道协作者</div>
                <div className="mt-3 rounded-[24px] border border-border bg-background p-4">
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <div className="text-sm font-medium text-foreground">{currentRoom?.title ?? "当前频道"}</div>
                      <div className="mt-1 text-xs text-muted-foreground">
                        {ownerAgent ? `负责人：${ownerAgent.label}` : "当前还没有配置负责人智能体。"}
                      </div>
                    </div>
                    <Badge variant="outline">共 {roomMembers.length} 个</Badge>
                  </div>
                  <div className="mt-2 text-xs text-muted-foreground">
                    {collaboratorCount > 0 ? `当前频道内有 ${collaboratorCount} 个协作智能体。` : "当前频道里还没有协作智能体。"}
                  </div>
                  <div className="mt-1 text-xs text-muted-foreground">点击角色卡，可打开完整智能体详情弹窗。</div>

                  {roomMembers.length ? (
                    <div className="mt-4 space-y-2">
                      {roomMembers.map((agent) => {
                        const isSelected = agentDetailsOpen && agent.agent_id === selectedAgent?.agent_id;
                        const isOwner = agent.agent_id === ownerAgent?.agent_id;
                        return (
                          <button
                            key={agent.agent_id}
                            type="button"
                            onClick={() => handleOpenAgentDetails(agent.agent_id)}
                            className={`w-full rounded-[20px] border px-3 py-3 text-left transition ${
                              isSelected
                                ? "border-foreground bg-accent/50 shadow-sm"
                                : "border-border bg-white hover:border-foreground/30 hover:bg-accent/20"
                            }`}
                          >
                            <div className="flex items-start justify-between gap-3">
                              <div className="min-w-0">
                                <div className="truncate text-sm font-semibold text-foreground">{agent.label}</div>
                                <div className="mt-1 text-xs text-muted-foreground">
                                  {agent.name} / {localizeAgentKind(agent.kind)}
                                </div>
                              </div>
                              <div className="flex flex-wrap justify-end gap-1">
                                {isOwner ? <Badge variant="outline">负责人</Badge> : null}
                                <Badge variant="outline">{localizeAgentStatus(agent.status)}</Badge>
                              </div>
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="mt-4 rounded-[18px] border border-dashed border-border px-4 py-5 text-sm leading-6 text-muted-foreground">
                      当前频道还没有挂载任何智能体。
                    </div>
                  )}
                </div>
              </div>

              <div>
                <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">帖子概览</div>
                <div className="mt-3 rounded-[24px] border border-border bg-background p-4">
                  <div className="text-sm font-medium text-foreground">{currentRoom?.title ?? "当前频道"}</div>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Badge variant="outline">帖子 {roomPosts.length}</Badge>
                    <Badge variant="outline">已发布 {publishedPostCount}</Badge>
                    <Badge variant="outline">待评审 {reviewPendingPostCount}</Badge>
                    <Badge variant="outline">开放讨论项 {openAcceptanceCount}</Badge>
                    <Badge variant="outline">已完成讨论项 {completedAcceptanceCount}</Badge>
                  </div>
                </div>
              </div>

              <div>
                <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">最近帖子</div>
                <div className="mt-3 space-y-2 rounded-[24px] border border-border bg-background p-4">
                  {roomPosts.length ? (
                    roomPosts.slice(0, 5).map((post) => (
                      <button
                        key={post.post_id}
                        type="button"
                        onClick={() => onSelectPost(post.post_id)}
                        className="w-full rounded-[20px] border border-border bg-white px-3 py-3 text-left transition hover:border-primary/35 hover:bg-accent/10"
                      >
                        <div className="flex items-center justify-between gap-3">
                          <div className="min-w-0 text-sm font-medium text-foreground">{post.title}</div>
                          <Badge variant="outline">{POST_STATUS_LABELS[post.status]}</Badge>
                        </div>
                        <div className="mt-2 text-xs leading-6 text-muted-foreground">
                          {truncateInline(post.latest_activity_preview || post.motivation || "暂时还没有新的讨论。", 160)}
                        </div>
                      </button>
                    ))
                  ) : (
                    <div className="text-sm leading-6 text-muted-foreground">当前频道还没有帖子。可以先创建一个议题条目。</div>
                  )}
                </div>
              </div>
            </div>
          )}
        </ScrollArea>
      </aside>

      <Dialog open={publishDialogOpen && Boolean(currentPost)} onOpenChange={setPublishDialogOpen}>
        <DialogContent className="max-h-[92vh] overflow-hidden bg-white sm:max-w-3xl">
          <DialogHeader>
            <DialogTitle>{publishActionLabel}</DialogTitle>
            <DialogDescription>把这条帖子里已经稳定的结论整理成公共资料版本，供全项目默认检索。</DialogDescription>
          </DialogHeader>
          {currentPost ? (
            <div className="space-y-4">
              <div className="rounded-[22px] border border-border bg-accent/18 px-4 py-4">
                <div className="text-sm font-medium text-foreground">{currentPost.title}</div>
                <div className="mt-1 text-xs leading-6 text-muted-foreground">
                  {POST_DOMAIN_LABELS[currentPost.domain]} · {reviewSummary.label}
                </div>
              </div>
              <Input value={publishTitle} onChange={(event) => setPublishTitle(event.target.value)} placeholder="资料标题" />
              <Textarea
                rows={16}
                value={publishContent}
                onChange={(event) => setPublishContent(event.target.value)}
                placeholder="当前有效版本内容"
              />
              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => setPublishDialogOpen(false)} disabled={busyAction === "publish"}>
                  取消
                </Button>
                <Button onClick={() => void handlePublish()} disabled={busyAction === "publish"}>
                  {busyAction === "publish" ? <LoaderCircle className="mr-1.5 size-3.5 animate-spin" /> : <Sparkles className="mr-1.5 size-3.5" />}
                  {busyAction === "publish" ? "发布中..." : publishActionLabel}
                </Button>
              </div>
            </div>
          ) : null}
        </DialogContent>
      </Dialog>

      <Dialog open={objectionDialogOpen && Boolean(currentPost)} onOpenChange={setObjectionDialogOpen}>
        <DialogContent className="max-h-[92vh] overflow-hidden bg-white sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>新建异议帖子</DialogTitle>
            <DialogDescription>为当前已发布结论单独开一条异议链，把争议点和新的论据沉淀进去。</DialogDescription>
          </DialogHeader>
          {currentPost ? (
            <div className="space-y-4">
              <div className="rounded-[22px] border border-border bg-accent/18 px-4 py-4">
                <div className="text-sm font-medium text-foreground">{currentPost.title}</div>
                <div className="mt-1 text-xs leading-6 text-muted-foreground">
                  当前公共资料：{linkedMaterial ? `${linkedMaterial.title} · v${linkedMaterial.current_version}` : "尚未关联"}
                </div>
              </div>
              <Textarea
                rows={8}
                value={objectionReason}
                onChange={(event) => setObjectionReason(event.target.value)}
                placeholder="为什么要对当前已发布结论提出异议？请写清楚问题点、担忧和希望重新讨论的方向。"
              />
              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => setObjectionDialogOpen(false)} disabled={busyAction === "objection"}>
                  取消
                </Button>
                <Button variant="outline" onClick={() => void handleObjection()} disabled={busyAction === "objection"}>
                  {busyAction === "objection" ? <LoaderCircle className="mr-1.5 size-3.5 animate-spin" /> : <FileText className="mr-1.5 size-3.5" />}
                  {busyAction === "objection" ? "创建中..." : "创建异议帖子"}
                </Button>
              </div>
            </div>
          ) : null}
        </DialogContent>
      </Dialog>

      <Dialog open={closeObjectionDialogOpen && Boolean(currentPost)} onOpenChange={setCloseObjectionDialogOpen}>
        <DialogContent className="max-h-[92vh] overflow-hidden bg-white sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>关闭异议并恢复当前版本</DialogTitle>
            <DialogDescription>如果最终结论是不需要改正文或公共资料，可以在这里记录理由并结束这条异议链。</DialogDescription>
          </DialogHeader>
          {currentPost ? (
            <div className="space-y-4">
              <div className="rounded-[22px] border border-border bg-accent/18 px-4 py-4">
                <div className="text-sm font-medium text-foreground">{currentPost.title}</div>
                <div className="mt-1 text-xs leading-6 text-muted-foreground">
                  关闭后，会恢复当前生效的公共资料版本，并把这条异议帖子转为关闭态。
                </div>
              </div>
              <Textarea
                rows={8}
                value={objectionCloseNote}
                onChange={(event) => setObjectionCloseNote(event.target.value)}
                placeholder="如果讨论结论认为当前已发布版本无需改动，请在这里记录原因。"
              />
              <div className="flex justify-end gap-2">
                <Button
                  variant="outline"
                  onClick={() => setCloseObjectionDialogOpen(false)}
                  disabled={busyAction === "close-objection"}
                >
                  取消
                </Button>
                <Button
                  variant="outline"
                  aria-label={`close-post-${currentPost.post_id}`}
                  onClick={() => void handleCloseObjection()}
                  disabled={busyAction === "close-objection"}
                >
                  {busyAction === "close-objection" ? <LoaderCircle className="mr-1.5 size-3.5 animate-spin" /> : null}
                  {busyAction === "close-objection" ? "关闭中..." : "确认关闭异议"}
                </Button>
              </div>
            </div>
          ) : null}
        </DialogContent>
      </Dialog>

      <Dialog
        open={agentDetailsOpen && Boolean(selectedAgent)}
        onOpenChange={(open) => {
          setAgentDetailsOpen(open);
          if (!open) {
            setSelectedAgentId(null);
            setAgentDetailView(DEFAULT_AGENT_DETAIL_VIEW);
            setAgentNavOpen({ ...DEFAULT_AGENT_NAV_OPEN });
          }
        }}
      >
        <DialogContent className="max-h-[92vh] overflow-hidden bg-white sm:max-w-6xl">
          <DialogHeader>
            <DialogTitle>智能体详情</DialogTitle>
            <DialogDescription>左侧选择目录或具体条目，右侧查看对应详情。</DialogDescription>
          </DialogHeader>
          {selectedAgent ? (
            <div className="grid min-h-0 gap-4 lg:grid-cols-[280px_minmax(0,1fr)]">
              <aside className="min-h-0 rounded-[24px] border border-border bg-accent/10">
                <ScrollArea className="h-[72vh] px-4 py-4">
                  <div className="space-y-4">
                    <div className="rounded-[22px] border border-border bg-white p-4 shadow-sm">
                      <div className="text-lg font-semibold text-foreground">{selectedAgent.label}</div>
                      <div className="mt-1 text-sm text-muted-foreground">
                        {selectedAgent.name} / {localizeAgentKind(selectedAgent.kind)}
                      </div>
                      <div className="mt-3 flex flex-wrap gap-2">
                        <Badge variant="outline">{localizeAgentSource(selectedAgent.source)}</Badge>
                        <Badge variant="outline">{localizeAgentStatus(selectedAgent.status)}</Badge>
                      </div>
                    </div>

                    <div className="space-y-2">
                      <button
                        type="button"
                        aria-label="agent-detail-nav-overview"
                        onClick={() => setAgentDetailView({ kind: "section", id: "overview" })}
                        className={agentNavItemClass(isAgentSectionSelected("overview"))}
                      >
                        概览
                      </button>
                      <button
                        type="button"
                        aria-label="agent-detail-nav-prompt"
                        onClick={() => setAgentDetailView({ kind: "section", id: "prompt" })}
                        className={agentNavItemClass(isAgentSectionSelected("prompt"))}
                      >
                        提示词
                      </button>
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
                          onClick: () => setAgentDetailView({ kind: "tool", id: tool }),
                          ariaLabel: `agent-detail-nav-tool-${tool}`,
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
                          onClick: () => setAgentDetailView({ kind: "delegation", id: item }),
                          ariaLabel: `agent-detail-nav-delegation-${item}`,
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
                          onClick: () => setAgentDetailView({ kind: "readable", id: resource.key }),
                          ariaLabel: `agent-detail-nav-readable-${resource.key}`,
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
                          onClick: () => setAgentDetailView({ kind: "writable", id: resource.key }),
                          ariaLabel: `agent-detail-nav-writable-${resource.key}`,
                        })),
                      },
                    ].map((section) => (
                      <div key={section.group} className="rounded-[22px] border border-border bg-white p-3 shadow-sm">
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            aria-label={`agent-detail-section-${section.group}`}
                            onClick={() => {
                              setAgentDetailView({ kind: "section", id: section.section });
                              setAgentNavOpen((current) => ({ ...current, [section.group]: true }));
                            }}
                            className={`${agentNavItemClass(isAgentSectionSelected(section.section), false)} flex items-center justify-between`}
                          >
                            <span>{section.label}</span>
                            <span className="text-xs text-muted-foreground">{section.count}</span>
                          </button>
                          <button
                            type="button"
                            aria-label={`agent-detail-toggle-${section.group}`}
                            onClick={() => handleToggleAgentNavGroup(section.group)}
                            className="rounded-full border border-border bg-background p-1.5 text-muted-foreground transition hover:border-foreground/25 hover:text-foreground"
                          >
                            {agentNavOpen[section.group] ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}
                          </button>
                        </div>

                        {agentNavOpen[section.group] ? (
                          <div className="mt-3 space-y-2">
                            {section.items.length ? (
                              section.items.map((item) => (
                                <button
                                  key={item.key}
                                  type="button"
                                  aria-label={item.ariaLabel}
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
                <ScrollArea className="h-[72vh] px-5 py-5">
                  {renderAgentDetailContent()}
                </ScrollArea>
              </section>
            </div>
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
            <AlertDialogTitle className="text-xl font-semibold">确认重新生成这条回复？</AlertDialogTitle>
            <AlertDialogDescription className="text-sm leading-7 text-muted-foreground">
              这会删除当前选中的这条 AI 回复以及它后面的消息，然后基于上一条用户消息重新回答。
            </AlertDialogDescription>
          </AlertDialogHeader>
          <div className="rounded-[22px] border border-border bg-accent/18 p-4">
            <div className="text-xs uppercase tracking-[0.14em] text-muted-foreground">目标回复</div>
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
                void handleRegenerateMessage();
              }}
              disabled={isRegeneratingReply}
            >
              {isRegeneratingReply ? <LoaderCircle className="size-4 animate-spin" /> : <RefreshCcw className="size-4" />}
              确认重新生成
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
                ? currentPost
                  ? "这会删除当前帖子里选中的这条消息，以及它后面的聊天内容。"
                  : "这会删除当前频道里选中的这条消息，以及它后面的聊天内容。"
                : currentPost
                  ? "这会保留当前帖子里选中的这条消息，只删除它后面的聊天内容。"
                  : "这会保留当前频道里选中的这条消息，只删除它后面的聊天内容。"}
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
            htmlFor="post-rollback-inclusive"
            className="flex cursor-pointer items-start gap-3 rounded-[20px] border border-border bg-background px-4 py-3"
          >
            <Checkbox
              id="post-rollback-inclusive"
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
                void handleTruncateMessage();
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

export default ChannelPostWorkspace;
